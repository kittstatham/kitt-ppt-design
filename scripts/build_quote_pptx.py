#!/usr/bin/env python3
"""Build compliant 16:9 OOXML closing-quote PPTX from a JSON spec using ONLY stdlib + Pillow.

Guarantees enforced on every generated slide:
  - Standard 16:9 slide size (12192000 x 6858000 EMU) with NO `type="screen4x3"` residue.
  - Explicit `<a:ea>`, `<a:latin>`, and `<a:cs>` font declarations on every text run.
  - Zero theme drop shadows (`<p:style>` omitted / effectRef not set to non-zero).
  - Safe text wrapping (`wrap="square"`) and safe margins (>= 6% horizontal, >= 8% vertical).
  - Automatic cover-crop + high-quality JPEG background optimization (keeps decks lightweight).
  - Automatic WCAG contrast measurement on the text zone; inserts an editable directional
    OOXML gradient scrim (`<a:gradFill>`) whenever background contrast is insufficient.
  - Dual-output support (`--emit-both`) to generate both the calligraphy-PNG deck and the
    fully text-editable fallback deck from a single JSON spec.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from PIL import Image, ImageOps

EMU_PER_INCH = 914400
SLIDE_W_IN = 13.3333333333
SLIDE_H_IN = 7.5
SLIDE_W_EMU = 12192000
SLIDE_H_EMU = 6858000

THEMES: Dict[str, Dict[str, str]] = {
    "golden-photo": {
        "title_color": "#F7F4ED",
        "subtitle_color": "#EFECE4",
        "accent_color": "#F4C486",
        "scrim_color": "#091322",
        "bg_fallback": "#091322",
    },
    "deep-blue": {
        "title_color": "#F5F8FF",
        "subtitle_color": "#DCE8FA",
        "accent_color": "#60A5FA",
        "scrim_color": "#071A42",
        "bg_fallback": "#071A42",
    },
    "ink-minimal": {
        "title_color": "#F5F5F0",
        "subtitle_color": "#E2E8F0",
        "accent_color": "#D97706",
        "scrim_color": "#0F172A",
        "bg_fallback": "#111827",
    },
    "ink-light": {
        "title_color": "#0F172A",
        "subtitle_color": "#334155",
        "accent_color": "#B45309",
        "scrim_color": "#F8FAFC",
        "bg_fallback": "#F8FAFC",
    },
}

DEFAULT_TITLE_FONT = "Hiragino Sans GB"
DEFAULT_BODY_FONT = "Hiragino Sans GB"


def in_to_emu(inches: float) -> int:
    return int(round(inches * EMU_PER_INCH))


def parse_hex(color: str) -> str:
    c = color.strip().lstrip("#").upper()
    if len(c) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    int(c, 16)
    return c


def hex_to_rgb(color: str) -> Tuple[int, int, int]:
    c = parse_hex(color)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def relative_luminance(rgb: Tuple[int, int, int]) -> float:
    def ch(v: int) -> float:
        s = v / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast_ratio(rgb1: Tuple[int, int, int], rgb2: Tuple[int, int, int]) -> float:
    l1 = relative_luminance(rgb1)
    l2 = relative_luminance(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def measure_region_contrast(
    bg_img: Image.Image,
    text_rgb: Tuple[int, int, int],
    box_in: Tuple[float, float, float, float],
) -> Tuple[float, float]:
    """Return (mean_contrast, worst_p90_contrast) inside box_in (x, y, w, h in inches)."""
    w, h = bg_img.size
    x0 = max(0, min(w - 1, int(round((box_in[0] / SLIDE_W_IN) * w))))
    y0 = max(0, min(h - 1, int(round((box_in[1] / SLIDE_H_IN) * h))))
    x1 = max(x0 + 1, min(w, int(round(((box_in[0] + box_in[2]) / SLIDE_W_IN) * w))))
    y1 = max(y0 + 1, min(h, int(round(((box_in[1] + box_in[3]) / SLIDE_H_IN) * h))))

    crop = bg_img.crop((x0, y0, x1, y1)).convert("RGB")
    crop.thumbnail((80, 80))
    pixels = list(crop.get_flattened_data()) if hasattr(crop, "get_flattened_data") else list(crop.getdata())
    if not pixels:
        return 21.0, 21.0

    ratios = [contrast_ratio(p, text_rgb) for p in pixels]
    ratios.sort()
    mean_cr = sum(ratios) / len(ratios)
    # 10th percentile represents the most challenging bright/dark patches in the text zone
    worst_p10 = ratios[max(0, int(len(ratios) * 0.10) - 1)]
    return mean_cr, worst_p10


def prepare_background_jpeg(
    bg_path: Path,
    target_size: Tuple[int, int] = (1920, 1080),
    quality: int = 90,
) -> Tuple[bytes, Image.Image]:
    im = Image.open(bg_path).convert("RGB")
    fitted = ImageOps.fit(im, target_size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    buf = io.BytesIO()
    fitted.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue(), fitted


def prepare_calligraphy_png(png_path: Path) -> Tuple[bytes, Tuple[int, int], Tuple[float, float, float, float]]:
    """Return (png_bytes, (w, h), (left_pad_frac, top_pad_frac, right_pad_frac, bottom_pad_frac))."""
    im = Image.open(png_path).convert("RGBA")
    w, h = im.size
    bbox = im.getchannel("A").getbbox()
    if bbox is not None:
        l_frac = bbox[0] / max(w, 1)
        t_frac = bbox[1] / max(h, 1)
        r_frac = (w - bbox[2]) / max(w, 1)
        b_frac = (h - bbox[3]) / max(h, 1)
    else:
        l_frac = t_frac = r_frac = b_frac = 0.0
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), (w, h), (l_frac, t_frac, r_frac, b_frac)


@dataclass
class LayoutGeom:
    accent: Optional[Tuple[float, float, float, float]]
    title_box: Tuple[float, float, float, float]
    subtitle_box: Tuple[float, float, float, float]
    inline_box: Optional[Tuple[float, float, float, float]]
    align: str  # "l", "r", "ctr"
    scrim_box: Tuple[float, float, float, float]
    scrim_angle_deg: float  # 0=L->R, 180=R->L, 270=B->T


def compute_layout(layout: str, slide: Dict[str, Any]) -> LayoutGeom:
    align = slide.get("align", "l")
    if layout == "left-stack":
        return LayoutGeom(
            accent=(0.85, 2.05, 0.45, 0.05),
            title_box=(0.85, 2.35, 5.80, 1.45),
            subtitle_box=(0.88, 4.05, 5.75, 0.95),
            inline_box=None,
            align=align,
            scrim_box=(0.0, 0.0, 8.20, 7.50),
            scrim_angle_deg=0.0,
        )
    if layout == "right-stack":
        return LayoutGeom(
            accent=(6.95, 2.05, 0.45, 0.05),
            title_box=(6.95, 2.35, 5.55, 1.45),
            subtitle_box=(6.98, 4.05, 5.50, 0.95),
            inline_box=None,
            align=align,
            scrim_box=(5.13, 0.0, 8.20, 7.50),
            scrim_angle_deg=180.0,
        )
    if layout == "left-tall":
        return LayoutGeom(
            accent=(0.85, 1.55, 0.45, 0.05),
            title_box=(0.85, 1.85, 5.90, 2.75),
            subtitle_box=(0.88, 4.82, 5.80, 0.95),
            inline_box=None,
            align=align,
            scrim_box=(0.0, 0.0, 8.40, 7.50),
            scrim_angle_deg=0.0,
        )
    if layout == "hybrid-inline":
        # Calligraphy keyword on left + sans continuation on same visual band + subtitle below
        return LayoutGeom(
            accent=(0.85, 2.25, 0.45, 0.05),
            title_box=(0.85, 2.52, 2.95, 1.45),
            inline_box=(3.88, 2.88, 4.60, 0.85),
            subtitle_box=(0.88, 4.30, 6.60, 0.85),
            align="l",
            scrim_box=(0.0, 0.0, 9.20, 7.50),
            scrim_angle_deg=0.0,
        )
    if layout == "bottom-band":
        eff_align = slide.get("align", "ctr")
        return LayoutGeom(
            accent=(6.44, 4.45, 0.45, 0.05) if eff_align == "ctr" else (0.85, 4.45, 0.45, 0.05),
            title_box=(1.10, 4.70, 11.13, 1.25),
            subtitle_box=(1.10, 6.02, 11.13, 0.72),
            inline_box=None,
            align=eff_align,
            scrim_box=(0.0, 3.30, 13.3333, 4.20),
            scrim_angle_deg=270.0,
        )
    raise ValueError(f"Unsupported layout: {layout!r}")


def xml_rect_scrim(
    shape_id: int,
    name: str,
    box_in: Tuple[float, float, float, float],
    color_hex: str,
    angle_deg: float,
    max_alpha_pct: int,
) -> str:
    x, y, w, h = [in_to_emu(v) for v in box_in]
    ang = int(round((angle_deg % 360) * 60000))
    a1 = max(0, min(100000, max_alpha_pct * 1000))
    a2 = int(round(a1 * 0.58))
    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{escape(name)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:gradFill rotWithShape="1"><a:gsLst>'
        f'<a:gs pos="0"><a:srgbClr val="{color_hex}"><a:alpha val="{a1}"/></a:srgbClr></a:gs>'
        f'<a:gs pos="55000"><a:srgbClr val="{color_hex}"><a:alpha val="{a2}"/></a:srgbClr></a:gs>'
        f'<a:gs pos="100000"><a:srgbClr val="{color_hex}"><a:alpha val="0"/></a:srgbClr></a:gs>'
        f'</a:gsLst><a:lin ang="{ang}" scaled="0"/></a:gradFill>'
        f'<a:ln><a:noFill/></a:ln>'
        f'</p:spPr>'
        f'<p:txBody><a:bodyPr rtlCol="0" anchor="ctr"/><a:lstStyle/><a:p/></p:txBody>'
        f'</p:sp>'
    )


def xml_accent_bar(
    shape_id: int,
    box_in: Tuple[float, float, float, float],
    color_hex: str,
) -> str:
    x, y, w, h = [in_to_emu(v) for v in box_in]
    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="强调线"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
        f'<a:ln><a:noFill/></a:ln>'
        f'</p:spPr>'
        f'<p:txBody><a:bodyPr rtlCol="0" anchor="ctr"/><a:lstStyle/><a:p/></p:txBody>'
        f'</p:sp>'
    )


def xml_textbox(
    shape_id: int,
    name: str,
    text: str,
    box_in: Tuple[float, float, float, float],
    font_name: str,
    font_size_pt: float,
    color_hex: str,
    bold: bool = False,
    align: str = "l",
    line_spacing_pct: int = 120000,
    char_spacing: int = 0,
    anchor: str = "ctr",
) -> str:
    x, y, w, h = [in_to_emu(v) for v in box_in]
    sz = int(round(font_size_pt * 100))
    b_val = "1" if bold else "0"
    spc_attr = f' spc="{char_spacing}"' if char_spacing else ""
    fn = escape(font_name)

    paragraphs = []
    for line in text.split("\n"):
        paragraphs.append(
            f'<a:p>'
            f'<a:pPr algn="{align}">'
            f'<a:lnSpc><a:spcPct val="{line_spacing_pct}"/></a:lnSpc>'
            f'<a:spcBef><a:spcPts val="0"/></a:spcBef>'
            f'<a:spcAft><a:spcPts val="0"/></a:spcAft>'
            f'</a:pPr>'
            f'<a:r>'
            f'<a:rPr lang="zh-CN" altLang="en-US" sz="{sz}" b="{b_val}"{spc_attr} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="{fn}"/>'
            f'<a:ea typeface="{fn}"/>'
            f'<a:cs typeface="{fn}"/>'
            f'</a:rPr>'
            f'<a:t>{escape(line)}</a:t>'
            f'</a:r>'
            f'</a:p>'
        )

    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{escape(name)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:noFill/>'
        f'</p:spPr>'
        f'<p:txBody>'
        f'<a:bodyPr wrap="square" lIns="0" rIns="0" tIns="0" bIns="0" anchor="{anchor}">'
        f'<a:noAutofit/>'
        f'</a:bodyPr>'
        f'<a:lstStyle/>'
        f'{"".join(paragraphs)}'
        f'</p:txBody>'
        f'</p:sp>'
    )


def xml_picture(
    shape_id: int,
    name: str,
    rel_id: str,
    box_in: Tuple[float, float, float, float],
    descr: str = "",
) -> str:
    x, y, w, h = [in_to_emu(v) for v in box_in]
    return (
        f'<p:pic>'
        f'<p:nvPicPr>'
        f'<p:cNvPr id="{shape_id}" name="{escape(name)}" descr="{escape(descr)}"/>'
        f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>'
        f'<p:nvPr/>'
        f'</p:nvPicPr>'
        f'<p:blipFill>'
        f'<a:blip r:embed="{rel_id}"/>'
        f'<a:stretch><a:fillRect/></a:stretch>'
        f'</p:blipFill>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'</p:spPr>'
        f'</p:pic>'
    )


def fit_box_preserve_aspect(
    box_in: Tuple[float, float, float, float],
    img_size: Tuple[int, int],
    align: str = "l",
    pad_fracs: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
) -> Tuple[float, float, float, float]:
    bx, by, bw, bh = box_in
    iw, ih = img_size
    aspect = iw / max(ih, 1)
    if bw / max(bh, 1e-6) > aspect:
        out_h = bh
        out_w = bh * aspect
    else:
        out_w = bw
        out_h = bw / aspect

    l_pad, _, r_pad, _ = pad_fracs
    if align == "ctr":
        ox = bx + (bw - out_w) / 2.0
    elif align == "r":
        # Optically align real ink right edge with box right edge, clamped to safe margin
        ox = min(SLIDE_W_IN - 0.74 - out_w, bx + (bw - out_w) + out_w * r_pad)
    else:
        # Optically align real ink left edge with box left edge, clamped to safe margin (>= 5.6%)
        ox = max(0.74, bx - out_w * l_pad)
    oy = by + (bh - out_h) / 2.0
    return ox, oy, out_w, out_h


def build_deck(
    spec: Dict[str, Any],
    base_dir: Path,
    output_path: Path,
    force_text_mode: bool = False,
) -> Dict[str, Any]:
    slides_spec = spec.get("slides", [])
    if not slides_spec:
        raise ValueError("Spec must contain at least one item in 'slides'")

    deck_theme = spec.get("theme", "golden-photo")
    deck_title_font = spec.get("title_font", DEFAULT_TITLE_FONT)
    deck_body_font = spec.get("body_font", DEFAULT_BODY_FONT)
    jpeg_quality = int(spec.get("jpeg_quality", 90))
    bg_size = tuple(spec.get("background_size", [1920, 1080]))

    media_files: Dict[str, bytes] = {}
    media_counter = 0
    slide_xmls: List[str] = []
    slide_rels_xmls: List[str] = []
    report_slides: List[Dict[str, Any]] = []

    def add_media(ext: str, data: bytes) -> str:
        nonlocal media_counter
        media_counter += 1
        fname = f"image{media_counter}.{ext}"
        media_files[f"ppt/media/{fname}"] = data
        return fname

    for idx, s in enumerate(slides_spec, start=1):
        theme_name = s.get("theme", deck_theme)
        palette = dict(THEMES.get(theme_name, THEMES["golden-photo"]))
        for k in ("title_color", "subtitle_color", "accent_color", "scrim_color", "bg_fallback"):
            if k in s:
                palette[k] = s[k]

        title_color = parse_hex(palette["title_color"])
        subtitle_color = parse_hex(palette["subtitle_color"])
        accent_color = parse_hex(palette["accent_color"])
        scrim_color = parse_hex(palette["scrim_color"])
        bg_fallback = parse_hex(palette["bg_fallback"])

        layout_name = s.get("layout", "left-stack")
        geom = compute_layout(layout_name, s)

        title_text = s.get("title", "")
        inline_text = s.get("inline_text", "")
        subtitle_text = s.get("subtitle", "")
        title_font = s.get("title_font", deck_title_font)
        body_font = s.get("body_font", deck_body_font)

        rels: List[Tuple[str, str, str]] = [
            (
                "rId1",
                "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout",
                "../slideLayouts/slideLayout1.xml",
            )
        ]
        next_rid = 2
        next_shape_id = 2
        shapes: List[str] = []

        bg_img_pil: Optional[Image.Image] = None
        if s.get("background"):
            bg_path = (base_dir / s["background"]).resolve()
            jpg_bytes, bg_img_pil = prepare_background_jpeg(bg_path, target_size=bg_size, quality=jpeg_quality)
            mname = add_media("jpg", jpg_bytes)
            rid = f"rId{next_rid}"
            next_rid += 1
            rels.append(
                (
                    rid,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
                    f"../media/{mname}",
                )
            )
            shapes.append(
                xml_picture(
                    next_shape_id,
                    "可替换背景图",
                    rid,
                    (0.0, 0.0, SLIDE_W_IN, SLIDE_H_IN),
                    descr=bg_path.name,
                )
            )
            next_shape_id += 1

        # Evaluate contrast and decide whether to insert editable gradient scrim
        scrim_mode = s.get("scrim", "auto")
        scrim_applied = False
        scrim_alpha = int(s.get("scrim_opacity", 74))
        measured_mean = None
        measured_p10 = None
        if bg_img_pil is not None:
            text_rgb = hex_to_rgb(subtitle_color)
            tx = min(geom.title_box[0], geom.subtitle_box[0])
            ty = min(geom.title_box[1], geom.subtitle_box[1])
            tx2 = max(geom.title_box[0] + geom.title_box[2], geom.subtitle_box[0] + geom.subtitle_box[2])
            ty2 = max(geom.title_box[1] + geom.title_box[3], geom.subtitle_box[1] + geom.subtitle_box[3])
            measured_mean, measured_p10 = measure_region_contrast(
                bg_img_pil, text_rgb, (tx, ty, tx2 - tx, ty2 - ty)
            )
            if scrim_mode == "on" or (scrim_mode == "auto" and (measured_mean < 4.8 or measured_p10 < 3.6)):
                scrim_applied = True
        elif scrim_mode == "on":
            scrim_applied = True

        if scrim_applied:
            shapes.append(
                xml_rect_scrim(
                    next_shape_id,
                    "可编辑渐变遮罩",
                    geom.scrim_box,
                    scrim_color,
                    geom.scrim_angle_deg,
                    scrim_alpha,
                )
            )
            next_shape_id += 1

        # Optional accent bar
        if s.get("show_accent", True) and geom.accent is not None:
            shapes.append(xml_accent_bar(next_shape_id, geom.accent, accent_color))
            next_shape_id += 1

        # Title: calligraphy PNG or editable text
        use_calligraphy = (not force_text_mode) and bool(s.get("calligraphy_image"))
        title_box = geom.title_box
        if use_calligraphy:
            cpath = (base_dir / s["calligraphy_image"]).resolve()
            png_bytes, img_size, pad_fracs = prepare_calligraphy_png(cpath)
            mname = add_media("png", png_bytes)
            rid = f"rId{next_rid}"
            next_rid += 1
            rels.append(
                (
                    rid,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
                    f"../media/{mname}",
                )
            )
            fitted_box = fit_box_preserve_aspect(title_box, img_size, align=geom.align, pad_fracs=pad_fracs)
            shapes.append(
                xml_picture(
                    next_shape_id,
                    f"书法字图片-{title_text.replace(chr(10), '')}",
                    rid,
                    fitted_box,
                    descr=title_text.replace("\n", ""),
                )
            )
            next_shape_id += 1
            # For hybrid-inline, anchor inline continuation smoothly next to fitted calligraphy width
            if layout_name == "hybrid-inline" and inline_text:
                inline_x = fitted_box[0] + fitted_box[2] + 0.22
                inline_w = max(2.8, min(6.2, SLIDE_W_IN - 0.85 - inline_x))
                geom.inline_box = (inline_x, fitted_box[1] + fitted_box[3] * 0.26, inline_w, 0.85)
        else:
            default_pt = 64 if "\n" not in title_text and len(title_text) <= 6 else 56
            title_pt = float(s.get("title_size", default_pt))
            shapes.append(
                xml_textbox(
                    next_shape_id,
                    "主标题",
                    title_text,
                    title_box,
                    font_name=title_font,
                    font_size_pt=title_pt,
                    color_hex=title_color,
                    bold=True,
                    align=geom.align,
                    line_spacing_pct=116000,
                    char_spacing=120,
                    anchor="ctr",
                )
            )
            next_shape_id += 1

        # Hybrid inline continuation text
        if layout_name == "hybrid-inline" and inline_text and geom.inline_box is not None:
            inline_pt = float(s.get("inline_size", 32))
            shapes.append(
                xml_textbox(
                    next_shape_id,
                    "主标题续句",
                    inline_text,
                    geom.inline_box,
                    font_name=body_font,
                    font_size_pt=inline_pt,
                    color_hex=title_color,
                    bold=False,
                    align="l",
                    line_spacing_pct=120000,
                    anchor="ctr",
                )
            )
            next_shape_id += 1

        # Subtitle
        if subtitle_text:
            sub_pt = float(s.get("subtitle_size", 22))
            shapes.append(
                xml_textbox(
                    next_shape_id,
                    "辅助句",
                    subtitle_text,
                    geom.subtitle_box,
                    font_name=body_font,
                    font_size_pt=sub_pt,
                    color_hex=subtitle_color,
                    bold=False,
                    align=geom.align,
                    line_spacing_pct=135000,
                    anchor="t",
                )
            )
            next_shape_id += 1

        bg_xml = (
            f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg_fallback}"/></a:solidFill>'
            f'<a:effectLst/></p:bgPr></p:bg>'
        )
        slide_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            f'<p:cSld>{bg_xml}<p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{"".join(shapes)}'
            '</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
            '</p:sld>'
        )
        slide_xmls.append(slide_xml)

        rel_items = "".join(
            f'<Relationship Id="{rid}" Type="{rtype}" Target="{target}"/>'
            for rid, rtype, target in rels
        )
        slide_rels_xmls.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{rel_items}</Relationships>'
        )

        report_slides.append(
            {
                "slide": idx,
                "layout": layout_name,
                "title": title_text,
                "mode": "calligraphy" if use_calligraphy else "editable-text",
                "scrim_applied": scrim_applied,
                "bg_contrast_mean": round(measured_mean, 2) if measured_mean is not None else None,
                "bg_contrast_p10": round(measured_p10, 2) if measured_p10 is not None else None,
            }
        )

    write_ooxml_package(
        output_path=output_path,
        slide_xmls=slide_xmls,
        slide_rels_xmls=slide_rels_xmls,
        media_files=media_files,
        deck_title=spec.get("deck_title", "PPT 结尾金句页"),
    )

    return {
        "output": str(output_path),
        "slides": len(slide_xmls),
        "file_bytes": output_path.stat().st_size,
        "details": report_slides,
    }


def write_ooxml_package(
    output_path: Path,
    slide_xmls: List[str],
    slide_rels_xmls: List[str],
    media_files: Dict[str, bytes],
    deck_title: str,
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = len(slide_xmls)

    slide_overrides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, n + 1)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Default Extension="jpg" ContentType="image/jpeg"/>'
        '<Default Extension="jpeg" ContentType="image/jpeg"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>'
        '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>'
        '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        f'{slide_overrides}'
        '</Types>'
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>'
    )

    sld_id_list = "".join(
        f'<p:sldId id="{255 + i}" r:id="rId{i + 4}"/>' for i in range(1, n + 1)
    )
    presentation_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'<p:sldIdLst>{sld_id_list}</p:sldIdLst>'
        f'<p:sldSz cx="{SLIDE_W_EMU}" cy="{SLIDE_H_EMU}"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        '</p:presentation>'
    )

    pres_slide_rels = "".join(
        f'<Relationship Id="rId{i + 4}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
        for i in range(1, n + 1)
    )
    presentation_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps" Target="presProps.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/viewProps" Target="viewProps.xml"/>'
        '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableStyles" Target="tableStyles.xml"/>'
        f'{pres_slide_rels}'
        '</Relationships>'
    )

    slide_master_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
        '<p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles>'
        '</p:sldMaster>'
    )

    slide_master_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>'
    )

    slide_layout_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:sldLayout>'
    )

    slide_layout_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>'
    )

    theme_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="ClosingQuoteTheme">'
        '<a:themeElements>'
        '<a:clrScheme name="ClosingQuote">'
        '<a:dk1><a:srgbClr val="091322"/></a:dk1>'
        '<a:lt1><a:srgbClr val="F7F4ED"/></a:lt1>'
        '<a:dk2><a:srgbClr val="071A42"/></a:dk2>'
        '<a:lt2><a:srgbClr val="EFECE4"/></a:lt2>'
        '<a:accent1><a:srgbClr val="F4C486"/></a:accent1>'
        '<a:accent2><a:srgbClr val="60A5FA"/></a:accent2>'
        '<a:accent3><a:srgbClr val="0B2F82"/></a:accent3>'
        '<a:accent4><a:srgbClr val="D97706"/></a:accent4>'
        '<a:accent5><a:srgbClr val="334155"/></a:accent5>'
        '<a:accent6><a:srgbClr val="94A3B8"/></a:accent6>'
        '<a:hlink><a:srgbClr val="60A5FA"/></a:hlink>'
        '<a:folHlink><a:srgbClr val="93C5FD"/></a:folHlink>'
        '</a:clrScheme>'
        '<a:fontScheme name="ClosingQuoteFonts">'
        '<a:majorFont><a:latin typeface="Hiragino Sans GB"/><a:ea typeface="Hiragino Sans GB"/><a:cs typeface="Hiragino Sans GB"/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Hiragino Sans GB"/><a:ea typeface="Hiragino Sans GB"/><a:cs typeface="Hiragino Sans GB"/></a:minorFont>'
        '</a:fontScheme>'
        '<a:fmtScheme name="ClosingQuoteFmt">'
        '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="28575"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
        '</a:fmtScheme>'
        '</a:themeElements>'
        '</a:theme>'
    )

    pres_props = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentationPr xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>'
    view_props = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:viewPr xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:normalViewPr/><p:slideViewPr/></p:viewPr>'
    table_styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>'

    core_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{escape(deck_title)}</dc:title>'
        '<dc:creator>ppt-end-quote-design</dc:creator>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        '</cp:coreProperties>'
    )
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        '<Application>ppt-end-quote-design</Application>'
        f'<Slides>{n}</Slides>'
        '<PresentationFormat>On-screen Show (16:9)</PresentationFormat>'
        '</Properties>'
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("docProps/core.xml", core_xml)
        z.writestr("docProps/app.xml", app_xml)
        z.writestr("ppt/presentation.xml", presentation_xml)
        z.writestr("ppt/_rels/presentation.xml.rels", presentation_rels)
        z.writestr("ppt/slideMasters/slideMaster1.xml", slide_master_xml)
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", slide_master_rels)
        z.writestr("ppt/slideLayouts/slideLayout1.xml", slide_layout_xml)
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", slide_layout_rels)
        z.writestr("ppt/theme/theme1.xml", theme_xml)
        z.writestr("ppt/presProps.xml", pres_props)
        z.writestr("ppt/viewProps.xml", view_props)
        z.writestr("ppt/tableStyles.xml", table_styles)
        for i, (sxml, rxml) in enumerate(zip(slide_xmls, slide_rels_xmls), start=1):
            z.writestr(f"ppt/slides/slide{i}.xml", sxml)
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", rxml)
        for mpath, mbytes in media_files.items():
            z.writestr(mpath, mbytes)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build compliant 16:9 closing-quote PPTX from JSON spec (stdlib + Pillow)."
    )
    parser.add_argument("spec", type=Path, help="Input JSON spec path")
    parser.add_argument("output", type=Path, help="Output PPTX path (calligraphy mode if images provided)")
    parser.add_argument(
        "--text-only",
        action="store_true",
        help="Force fully text-editable titles instead of calligraphy PNGs",
    )
    parser.add_argument(
        "--emit-both",
        type=Path,
        default=None,
        help="Also emit the fully text-editable fallback PPTX to this path",
    )
    args = parser.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    base_dir = args.spec.parent.resolve()

    outputs = [build_deck(spec, base_dir, args.output, force_text_mode=args.text_only)]
    if args.emit_both is not None:
        outputs.append(build_deck(spec, base_dir, args.emit_both, force_text_mode=True))

    print(json.dumps({"builds": outputs}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
