#!/usr/bin/env python3
"""Extract or repair crisp transparent calligraphy PNGs using only Python stdlib + Pillow.

Supports three input types (auto-detected by default):
  - dark-bg:      White/light brush calligraphy on pure black/dark background (recommended AI output)
  - light-bg:     Black/dark ink calligraphy on white/light background (auto-inverted)
  - alpha-repair: Existing RGBA calligraphy PNG with weak/hazy alpha or clipped borders

Pipeline:
  1. Extract raw intensity/alpha mask.
  2. Normalize levels: suppress background noise below `low`, stretch core strokes above `high` to 255
     so calligraphy looks crisp and solid instead of washed-out semi-transparent.
  3. Re-tint RGB uniformly to target color (default warm white #F7F4ED) to eliminate dark/grey halos
     and guarantee color-temperature consistency with body text.
  4. Trim excess margin and add uniform transparent padding so strokes never touch the image border.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Tuple

from PIL import Image


def parse_hex_color(value: str) -> Tuple[int, int, int]:
    s = value.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"Invalid hex color: {value!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def detect_mode(im: Image.Image) -> str:
    if "A" in im.getbands():
        alpha = im.getchannel("A")
        hist = alpha.histogram()
        total = im.width * im.height
        transparent_ratio = sum(hist[:16]) / max(total, 1)
        if transparent_ratio > 0.05:
            return "alpha-repair"

    gray = im.convert("L")
    w, h = gray.size
    sample_box = max(4, min(w, h) // 20)
    corners = [
        gray.crop((0, 0, sample_box, sample_box)),
        gray.crop((w - sample_box, 0, w, sample_box)),
        gray.crop((0, h - sample_box, sample_box, h)),
        gray.crop((w - sample_box, h - sample_box, w, h)),
    ]
    def _flat(img: Image.Image):
        return list(img.get_flattened_data()) if hasattr(img, "get_flattened_data") else list(img.getdata())

    avg_corner = sum(sum(_flat(c)) / (sample_box * sample_box) for c in corners) / 4.0
    return "dark-bg" if avg_corner < 128.0 else "light-bg"


def compute_auto_high(mask: Image.Image, low: int, fallback_high: int) -> int:
    hist = mask.histogram()
    non_bg = sum(hist[low + 1 :])
    if non_bg < 64:
        return fallback_high
    # Find 70th percentile of non-background pixels so core brush strokes reach full opacity
    target = int(non_bg * 0.70)
    acc = 0
    p70 = fallback_high
    for level in range(low + 1, 256):
        acc += hist[level]
        if acc >= target:
            p70 = level
            break
    return max(low + 32, min(fallback_high, p70))


def build_level_lut(low: int, high: int, gamma: float) -> list[int]:
    lut = []
    span = max(1, high - low)
    for i in range(256):
        if i <= low:
            lut.append(0)
        elif i >= high:
            lut.append(255)
        else:
            norm = (i - low) / span
            val = int(round((norm ** gamma) * 255))
            lut.append(max(0, min(255, val)))
    return lut


def extract_calligraphy(
    src_path: Path,
    dst_path: Path,
    mode: str = "auto",
    tint: str = "#F7F4ED",
    low: int | None = None,
    high: int | None = None,
    gamma: float = 0.85,
    pad_ratio: float = 0.06,
    min_pad: int = 20,
    max_width: int = 2400,
) -> dict:
    im = Image.open(src_path)
    resolved_mode = detect_mode(im) if mode == "auto" else mode

    if resolved_mode == "alpha-repair":
        raw_mask = im.convert("RGBA").getchannel("A")
        default_low = 14
        default_high = 185
    elif resolved_mode == "dark-bg":
        raw_mask = im.convert("L")
        default_low = 26
        default_high = 205
    elif resolved_mode == "light-bg":
        gray = im.convert("L")
        raw_mask = gray.point(lambda p: 255 - p)
        default_low = 26
        default_high = 205
    else:
        raise ValueError(f"Unsupported mode: {resolved_mode}")

    eff_low = default_low if low is None else low
    eff_high = compute_auto_high(raw_mask, eff_low, default_high) if high is None else high
    lut = build_level_lut(eff_low, eff_high, gamma)
    clean_alpha = raw_mask.point(lut)

    # Trim to ink bounding box
    bbox = clean_alpha.getbbox()
    if bbox is None:
        raise RuntimeError(f"No visible calligraphy strokes found in {src_path}")

    cropped_alpha = clean_alpha.crop(bbox)
    cw, ch = cropped_alpha.size

    # Downscale oversized outputs cleanly while preserving aspect ratio
    if max_width and cw > max_width:
        scale = max_width / cw
        cw = max_width
        ch = max(1, int(round(ch * scale)))
        cropped_alpha = cropped_alpha.resize((cw, ch), Image.Resampling.LANCZOS)

    pad = max(min_pad, int(round(max(cw, ch) * pad_ratio)))
    out_w = cw + pad * 2
    out_h = ch + pad * 2

    final_alpha = Image.new("L", (out_w, out_h), 0)
    final_alpha.paste(cropped_alpha, (pad, pad))

    r, g, b = parse_hex_color(tint)
    out = Image.new("RGBA", (out_w, out_h), (r, g, b, 0))
    out.putalpha(final_alpha)

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst_path, format="PNG", optimize=True)

    # Compute health metrics
    hist = final_alpha.histogram()
    non_zero = sum(hist[1:])
    solid = sum(hist[245:])
    px = final_alpha.load()
    border_hits = (
        sum(1 for x in range(out_w) if px[x, 0] > 0)
        + sum(1 for x in range(out_w) if px[x, out_h - 1] > 0)
        + sum(1 for y in range(out_h) if px[0, y] > 0)
        + sum(1 for y in range(out_h) if px[out_w - 1, y] > 0)
    )

    return {
        "source": str(src_path),
        "output": str(dst_path),
        "mode": resolved_mode,
        "levels": {"low": eff_low, "high": eff_high, "gamma": gamma},
        "tint": f"#{r:02X}{g:02X}{b:02X}",
        "size": [out_w, out_h],
        "padding_px": pad,
        "solid_stroke_ratio": round(solid / max(non_zero, 1), 4),
        "border_hits": border_hits,
        "file_bytes": dst_path.stat().st_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract or repair transparent calligraphy PNG (stdlib + Pillow only)."
    )
    parser.add_argument("input", type=Path, help="Input calligraphy image path")
    parser.add_argument("output", type=Path, help="Output RGBA PNG path")
    parser.add_argument(
        "--mode",
        choices=["auto", "dark-bg", "light-bg", "alpha-repair"],
        default="auto",
        help="Extraction mode (default: auto)",
    )
    parser.add_argument("--tint", default="#F7F4ED", help="Uniform ink hex color (default: #F7F4ED)")
    parser.add_argument("--low", type=int, default=None, help="Background cutoff threshold (0-255)")
    parser.add_argument("--high", type=int, default=None, help="Full-opacity threshold (0-255)")
    parser.add_argument("--gamma", type=float, default=0.85, help="Midtone brush gamma (default: 0.85)")
    parser.add_argument("--pad-ratio", type=float, default=0.06, help="Safe border padding ratio (default: 0.06)")
    parser.add_argument("--min-pad", type=int, default=20, help="Minimum safe border padding px (default: 20)")
    parser.add_argument("--max-width", type=int, default=2400, help="Max output width px (default: 2400)")
    args = parser.parse_args()

    result = extract_calligraphy(
        src_path=args.input,
        dst_path=args.output,
        mode=args.mode,
        tint=args.tint,
        low=args.low,
        high=args.high,
        gamma=args.gamma,
        pad_ratio=args.pad_ratio,
        min_pad=args.min_pad,
        max_width=args.max_width,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
