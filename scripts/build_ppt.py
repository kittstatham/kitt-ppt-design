#!/usr/bin/env python3
"""All-in-one 16:9 OOXML PPTX builder (stdlib + Pillow only) for kitt-ppt-design v3.5.0.

Enforces:
  - Strict capacity, math-consistency & schema validation (zero silent truncation or data-graphic mismatch).
  - Full XML escaping (text + attributes) and pre-write XML parse verification.
  - Real Pillow-measured pill/text width allocation, math-true chart scaling, and minimum card height checks.
  - Full backward compatibility with v2.0–v3.4 specs across all 25 native slide types.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import ImageFont

from ooxml_core import (
    DEFAULT_FONT,
    DEFAULT_LATIN_FONT,
    SLIDE_H_IN,
    SLIDE_W_IN,
    resolve_latin_font,
    set_active_latin_font,
    esc_attr,
    esc_text,
    hex_to_rgb,
    measure_region_contrast,
    parse_hex,
    prepare_background_jpeg,
    prepare_calligraphy_png,
    validate_enum,
    wrap_slide_xml,
    write_ooxml_package,
    xml_blue_shadow,
    xml_gradient_fill,
    xml_line,
    xml_picture,
    xml_pill_badge,
    xml_rich_textbox,
    xml_shape,
    xml_solid_fill,
    xml_textbox,
    xml_timing_stagger,
    xml_transition,
)
from builders_ext import EXT_BUILDERS

VALID_STYLES = {"light", "deep"}

_FONT_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)
_FONT_CACHE: Dict[int, Optional[ImageFont.FreeTypeFont]] = {}


def measure_text_width_in(text: str, font_size_pt: float) -> float:
    """Measure real rendered text width in inches via Pillow FreeType (+10% safety margin), with CJK-aware fallback."""
    if not text:
        return 0.0
    px_sz = max(8, int(round(font_size_pt)))
    if px_sz not in _FONT_CACHE:
        loaded: Optional[ImageFont.FreeTypeFont] = None
        for fp in _FONT_CANDIDATES:
            if Path(fp).exists():
                try:
                    loaded = ImageFont.truetype(fp, px_sz)
                    break
                except Exception:
                    continue
        _FONT_CACHE[px_sz] = loaded
    ft = _FONT_CACHE[px_sz]
    if ft is not None:
        try:
            bbox = ft.getbbox(text)
            w_pt = max(0, bbox[2] - bbox[0])
            return (w_pt / 72.0) * 1.10
        except Exception:
            pass
    # CJK-aware fallback when system font is unavailable
    em = font_size_pt / 72.0
    total = sum(em * 1.05 if ord(ch) > 127 else em * 0.60 for ch in text)
    return total * 1.10


def measure_pill_width_in(text: str, font_size_pt: float, min_w: float, max_w: float, pad_in: float = 0.36) -> float:
    """Compute pill width from real text measurement; raise ValueError if text overflows max_w."""
    req = measure_text_width_in(text, font_size_pt) + pad_in
    if req > max_w + 0.02:
        raise ValueError(f"Pill text {text!r} requires {req:.2f}\" (exceeds max {max_w:.2f}\"). Shorten badge text.")
    return max(min_w, min(max_w, req))


def format_unit_text(unit: str) -> str:
    """Unified unit spacing: no space before %, ‰, ×, ° or CJK units; single space before ASCII word units (e.g. ms, GB)."""
    u = unit.strip()
    if not u:
        return ""
    if u in ("%", "‰", "×", "°", "+") or not u.isascii():
        return u
    return f" {u}"


_NUM_TOKEN_RE = re.compile(r"[+-]?\d[\d,]*(?:\.\d+)?")


def validate_numeric_display_match(slide_idx: int, stype: str, field: str, numeric: float, display: Any) -> None:
    """Prevent silent data-vs-graphic divergence when both 'numeric' and display 'value' are provided."""
    if display is None:
        return
    s = str(display).strip()
    if not s:
        return
    m = _NUM_TOKEN_RE.search(s)
    if not m:
        return
    parsed = float(m.group(0).replace(",", ""))
    if abs(abs(parsed) - abs(float(numeric))) > max(0.05, abs(float(numeric)) * 0.02):
        raise ValueError(
            f"Slide {slide_idx} ({stype}): {field} display value {s!r} (parsed {parsed}) "
            f"does not match numeric={numeric}."
        )

BW = {
    "primary": "1D6EF5",
    "ink": "0F2A52",
    "muted": "3B5B8F",
    "sky_sub": "1E447A",
    "link": "1554B0",
    "surface": "FFFFFF",
    "tint": "E8F1FF",
    "line": "DBE7F7",
    "border_soft": "CFE0F7",
    "border_accent": "A5C7FA",
    "dash_line": "B8D3FA",
    "page_edge": "EEF4FD",
    "page_mid": "F7FAFD",
    "deep_start": "0B3EA8",
    "deep_mid": "1D6EF5",
    "deep_end": "4F9CFF",
    "deep_close_end": "3F8DFD",
    "success": "146A45",
    "success_bg": "E6F7EE",
    "warning": "895B11",
    "warning_bg": "FFF3E0",
    "danger": "B42335",
    "danger_bg": "FFECEC",
}

SEMANTIC_BADGES = {
    "blue": (BW["tint"], BW["link"], "B8D4FA"),
    "white": ("FFFFFF", BW["link"], "B8D4FA"),
    "success": (BW["success_bg"], BW["success"], "A7DFC2"),
    "warning": (BW["warning_bg"], BW["warning"], "F2CF9B"),
    "danger": (BW["danger_bg"], BW["danger"], "F5B8C0"),
}

ROLE_STYLES = {
    "core": {
        "stops": [(0, "FFFFFF", None), (55, "F7FAFF", None), (100, "ECF4FF", None)],
        "border": "A5C7FA",
        "title": "1554B0",
        "body": "0F2A52",
        "label": "总部 / 核心平台",
    },
    "partner": {
        "stops": [(0, "FFFEFC", None), (55, "FFF8EC", None), (100, "FFEFD6", None)],
        "border": "E8C389",
        "title": "895B11",
        "body": "5C3D0C",
        "label": "分支 / 协同方",
    },
    "support": {
        "stops": [(0, "F6F8FC", None), (55, "ECEFF6", None), (100, "E2E8F2", None)],
        "border": "B8C8DF",
        "title": "0F2A52",
        "body": "3B5B8F",
        "label": "基层 / 兜底方",
    },
}

QUOTE_THEMES = {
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

SATIN_CARD_STOPS = [(0, "FFFFFF", None), (60, "FAFCFF", None), (100, "EEF5FF", None)]
LIGHT_PAGE_BG = xml_gradient_fill([(0, "EEF4FD", None), (42, "F7FAFD", None), (100, "EEF4FD", None)], 90.0)
LIGHT_HERO_BG = xml_gradient_fill([(0, "DEEDFF", None), (62, "F0F7FF", None), (100, "FFFFFF", None)], 120.0)
DEEP_HERO_BG = xml_gradient_fill([(0, "0B3EA8", None), (55, "1D6EF5", None), (100, "4F9CFF", None)], 120.0)
DEEP_CLOSE_BG = xml_gradient_fill([(0, "0B3EA8", None), (60, "1D6EF5", None), (100, "3F8DFD", None)], 135.0)
LIGHT_CLOSE_BG = xml_gradient_fill([(0, "E1EEFF", None), (100, "FFFFFF", None)], 135.0)

COLUMN_GRADIENTS = [
    [(0, "A8CCFF", None), (15, "C7DFFF", None), (28, "E1EEFF", None), (66, "ECF4FF", None), (100, "E2EEFF", None)],
    [(0, "9EC6FF", None), (15, "C0DBFF", None), (28, "DEECFF", None), (66, "EAF3FF", None), (100, "DFECFF", None)],
    [(0, "ADD0FF", None), (15, "CBE1FF", None), (28, "E4F0FF", None), (66, "EEF5FF", None), (100, "E4F0FF", None)],
]


class ShapeSeq:
    def __init__(self, start: int = 2) -> None:
        self.val = start

    def next(self) -> int:
        v = self.val
        self.val += 1
        return v


def validate_slide_capacity(slide_idx: int, stype: str, slide: Dict[str, Any]) -> None:
    """Reject oversized arrays or mismatched matrix dimensions instead of silently truncating content."""
    def check_bounds(field: str, items: Any, min_len: int, max_len: int) -> None:
        if items is None:
            items = []
        if not isinstance(items, list):
            raise ValueError(f"Slide {slide_idx} ({stype}): '{field}' must be a list")
        if len(items) < min_len:
            raise ValueError(f"Slide {slide_idx} ({stype}): '{field}' must contain at least {min_len} item(s).")
        if len(items) > max_len:
            raise ValueError(
                f"Slide {slide_idx} ({stype}): '{field}' has {len(items)} items (max {max_len}). "
                "Split into multiple slides instead of truncating content."
            )

    if stype == "agenda":
        check_bounds("items", slide.get("items", []), 1, 4)
    elif stype == "kpi-cards":
        kpis = slide.get("kpis", [])
        points = slide.get("points", [])
        check_bounds("kpis", kpis, 0, 4)
        check_bounds("points", points, 0, 3)
        if not kpis and not points:
            raise ValueError(f"Slide {slide_idx} (kpi-cards): must provide at least one item in 'kpis' or 'points'.")
    elif stype == "compare-columns":
        cols = slide.get("columns", [])
        check_bounds("columns", cols, 1, 3)
        for ci, col in enumerate(cols, start=1):
            check_bounds(f"columns[{ci}].cards", col.get("cards", []), 1, 4)
    elif stype == "role-matrix":
        cols = slide.get("columns", [])
        rows = slide.get("rows", [])
        check_bounds("columns", cols, 1, 3)
        check_bounds("rows", rows, 1, 4)
        for ri, row in enumerate(rows, start=1):
            cells = row.get("cells", [])
            if len(cells) > len(cols):
                raise ValueError(
                    f"Slide {slide_idx} (role-matrix): rows[{ri}].cells has {len(cells)} cells "
                    f"but only {len(cols)} columns are declared."
                )
    elif stype == "timeline":
        check_bounds("steps", slide.get("steps", []), 1, 5)
    elif stype == "summary":
        check_bounds("actions", slide.get("actions", []), 1, 3)
    elif stype == "hero-metric":
        if not str(slide.get("value", "")).strip():
            raise ValueError(f"Slide {slide_idx} (hero-metric): 'value' must be non-empty.")
    elif stype == "statement":
        if not str(slide.get("title", "")).strip():
            raise ValueError(f"Slide {slide_idx} (statement): 'title' must be non-empty.")
    elif stype == "split-statement":
        if not str(slide.get("left_statement", slide.get("title", ""))).strip():
            raise ValueError(f"Slide {slide_idx} (split-statement): 'left_statement' must be non-empty.")
        check_bounds("items", slide.get("items", []), 1, 4)
    elif stype == "metric-ledger":
        check_bounds("rows", slide.get("rows", []), 1, 6)
    elif stype == "bento-grid":
        hero = slide.get("hero", {})
        if not isinstance(hero, dict) or not str(hero.get("value", "")).strip():
            raise ValueError(f"Slide {slide_idx} (bento-grid): 'hero.value' must be non-empty.")
        check_bounds("cards", slide.get("cards", []), 1, 3)
    elif stype == "contrast-split":
        for side in ("before", "after"):
            blk = slide.get(side, {})
            if not isinstance(blk, dict) or not str(blk.get("value", "")).strip():
                raise ValueError(f"Slide {slide_idx} (contrast-split): '{side}.value' must be non-empty.")
            check_bounds(f"{side}.points", blk.get("points", []), 1, 4)
    elif stype == "apple-section-divider":
        if not str(slide.get("title", "")).strip():
            raise ValueError(f"Slide {slide_idx} (apple-section-divider): 'title' must be non-empty.")
    elif stype == "apple-bar-chart":
        bars = slide.get("bars", [])
        check_bounds("bars", bars, 2, 6)
        hi_cnt = sum(1 for b in bars if b.get("highlight"))
        if hi_cnt > 1:
            raise ValueError(f"Slide {slide_idx} (apple-bar-chart): at most 1 bar may set highlight=true (got {hi_cnt}).")
        vals: List[float] = []
        for bi, b in enumerate(bars, start=1):
            v = b.get("numeric")
            if not isinstance(v, (int, float)) or v < 0:
                raise ValueError(f"Slide {slide_idx} (apple-bar-chart): bars[{bi}].numeric must be a number >= 0.")
            validate_numeric_display_match(slide_idx, stype, f"bars[{bi}]", float(v), b.get("value"))
            vals.append(float(v))
        if max(vals) <= 0:
            raise ValueError(f"Slide {slide_idx} (apple-bar-chart): all bar numeric values are 0; at least one positive value is required.")
    elif stype == "apple-bento-6":
        metrics = slide.get("metrics", [])
        check_bounds("metrics", metrics, 4, 4)
        trend = slide.get("trend", {})
        t_bars = trend.get("bars", []) if isinstance(trend, dict) else []
        check_bounds("trend.bars", t_bars, 2, 4)
        t_vals = []
        for ti, tb in enumerate(t_bars, start=1):
            v = tb.get("numeric")
            if not isinstance(v, (int, float)) or v < 0:
                raise ValueError(f"Slide {slide_idx} (apple-bento-6): trend.bars[{ti}].numeric must be >= 0.")
            validate_numeric_display_match(slide_idx, stype, f"trend.bars[{ti}]", float(v), tb.get("value"))
            t_vals.append(float(v))
        if max(t_vals) <= 0:
            raise ValueError(f"Slide {slide_idx} (apple-bento-6): trend.bars must contain at least one positive value.")
    elif stype == "apple-feature-open":
        check_bounds("features", slide.get("features", []), 2, 3)
    elif stype == "apple-spec-compare":
        dims = slide.get("dimensions", [])
        opts = slide.get("options", [])
        check_bounds("dimensions", dims, 2, 5)
        check_bounds("options", opts, 2, 3)
        rec_cnt = sum(1 for o in opts if o.get("recommended"))
        if rec_cnt > 1:
            raise ValueError(f"Slide {slide_idx} (apple-spec-compare): at most 1 option may set recommended=true (got {rec_cnt}).")
        for oi, o in enumerate(opts, start=1):
            specs = o.get("specs", [])
            if len(specs) != len(dims):
                raise ValueError(
                    f"Slide {slide_idx} (apple-spec-compare): options[{oi}].specs has {len(specs)} items "
                    f"but {len(dims)} dimensions are declared."
                )
    elif stype == "apple-stage-roadmap":
        stages = slide.get("stages", [])
        check_bounds("stages", stages, 3, 3)
        act_cnt = sum(1 for st in stages if st.get("active"))
        if act_cnt > 1:
            raise ValueError(f"Slide {slide_idx} (apple-stage-roadmap): at most 1 stage may set active=true (got {act_cnt}).")
        for si, st in enumerate(stages, start=1):
            check_bounds(f"stages[{si}].deliverables", st.get("deliverables", []), 1, 2)
    elif stype == "waterfall":
        steps = slide.get("steps", [])
        check_bounds("steps", steps, 3, 8)
        running = 0.0
        for si, st in enumerate(steps, start=1):
            v = st.get("numeric")
            kind = str(st.get("kind", "pos")).lower()
            if not isinstance(v, (int, float)):
                raise ValueError(f"Slide {slide_idx} (waterfall): steps[{si}].numeric must be a number.")
            validate_numeric_display_match(slide_idx, stype, f"steps[{si}]", float(v), st.get("value"))
            if kind not in ("total", "pos", "neg"):
                raise ValueError(f"Slide {slide_idx} (waterfall): steps[{si}].kind must be 'total', 'pos', or 'neg'.")
            if kind == "total":
                if si == 1:
                    if v < 0:
                        raise ValueError(f"Slide {slide_idx} (waterfall): starting total must be >= 0.")
                    running = float(v)
                else:
                    if abs(float(v) - running) > max(0.05, abs(running) * 0.005):
                        raise ValueError(
                            f"Slide {slide_idx} (waterfall): steps[{si}] total={v} does not match running sum={running:.2f}."
                        )
            else:
                running += float(v) if kind == "pos" else -abs(float(v))
    elif stype == "funnel":
        stages = slide.get("stages", [])
        check_bounds("stages", stages, 3, 6)
        prev_v: Optional[float] = None
        for si, st in enumerate(stages, start=1):
            v = st.get("numeric")
            if not isinstance(v, (int, float)) or v < 0:
                raise ValueError(f"Slide {slide_idx} (funnel): stages[{si}].numeric must be >= 0.")
            validate_numeric_display_match(slide_idx, stype, f"stages[{si}]", float(v), st.get("value"))
            if si == 1 and v <= 0:
                raise ValueError(f"Slide {slide_idx} (funnel): top stage numeric must be > 0.")
            if prev_v is not None and float(v) > prev_v:
                raise ValueError(f"Slide {slide_idx} (funnel): stages[{si}].numeric ({v}) exceeds previous stage ({prev_v}).")
            prev_v = float(v)
    elif stype == "quadrant":
        quads = slide.get("quadrants", [])
        check_bounds("quadrants", quads, 4, 4)
        hi_cnt = sum(1 for q in quads if q.get("highlight"))
        if hi_cnt > 1:
            raise ValueError(f"Slide {slide_idx} (quadrant): at most 1 quadrant may set highlight=true (got {hi_cnt}).")
        for qi, q in enumerate(quads, start=1):
            check_bounds(f"quadrants[{qi}].items", q.get("items", []), 1, 4)
    elif stype == "bullet":
        rows = slide.get("rows", [])
        check_bounds("rows", rows, 2, 5)
        for ri, row in enumerate(rows, start=1):
            act = row.get("actual")
            tgt = row.get("target")
            if not isinstance(act, (int, float)) or act < 0:
                raise ValueError(f"Slide {slide_idx} (bullet): rows[{ri}].actual must be >= 0.")
            if not isinstance(tgt, (int, float)) or tgt <= 0:
                raise ValueError(f"Slide {slide_idx} (bullet): rows[{ri}].target must be > 0.")
            validate_numeric_display_match(slide_idx, stype, f"rows[{ri}]", float(act), row.get("actual_text"))
    elif stype == "stacked-bar":
        series = slide.get("series", [])
        rows = slide.get("rows", [])
        check_bounds("series", series, 2, 4)
        check_bounds("rows", rows, 2, 5)
        for ri, row in enumerate(rows, start=1):
            vals = row.get("values", [])
            if len(vals) != len(series):
                raise ValueError(f"Slide {slide_idx} (stacked-bar): rows[{ri}].values length ({len(vals)}) != series ({len(series)}).")
            if any(not isinstance(x, (int, float)) or x < 0 for x in vals):
                raise ValueError(f"Slide {slide_idx} (stacked-bar): rows[{ri}].values must all be >= 0.")
            s_tot = sum(float(x) for x in vals)
            if abs(s_tot - 100.0) > 0.6:
                raise ValueError(f"Slide {slide_idx} (stacked-bar): rows[{ri}].values sum to {s_tot:.2f}% (must be 100%).")


def add_standard_header(
    shapes: List[str],
    seq: ShapeSeq,
    slide: Dict[str, Any],
    font: str,
    slide_no: int,
    total_slides: int,
    draw_divider: bool = True,
) -> float:
    kicker = slide.get("kicker", "")
    title = slide.get("title", "")
    lead = slide.get("lead", "")

    y_title = 0.62
    if kicker:
        k_w = max(1.3, min(3.4, len(kicker) * 0.16 + 0.55))
        shapes.append(
            xml_pill_badge(
                seq.next(),
                "页眉标签",
                kicker,
                (0.75, 0.56, k_w, 0.30),
                BW["tint"],
                BW["link"],
                "B8D4FA",
                font_name=font,
                font_size_pt=10.5,
            )
        )
        y_title = 0.96

    shapes.append(
        xml_textbox(
            seq.next(),
            "页面主标题",
            title,
            (0.75, y_title, 10.6, 0.52),
            font_name=font,
            font_size_pt=24.0,
            color_hex=BW["ink"],
            bold=True,
            anchor="ctr",
        )
    )

    shapes.append(
        xml_textbox(
            seq.next(),
            "页码",
            f"{slide_no:02d} / {total_slides:02d}",
            (11.45, 0.60, 1.13, 0.32),
            font_name=font,
            font_size_pt=11.0,
            color_hex=BW["muted"],
            bold=False,
            align="r",
            anchor="ctr",
        )
    )

    content_top = y_title + 0.58
    if lead:
        shapes.append(
            xml_textbox(
                seq.next(),
                "页面导语",
                lead,
                (0.75, content_top, 11.83, 0.42),
                font_name=font,
                font_size_pt=13.5,
                color_hex=BW["muted"],
                bold=False,
                anchor="t",
            )
        )
        content_top += 0.48
    elif draw_divider:
        shapes.append(
            xml_shape(
                seq.next(),
                "页眉分割线",
                (0.75, content_top + 0.04, 11.83, 0.015),
                prst="rect",
                radius_in=None,
                fill_xml=xml_solid_fill(BW["line"]),
            )
        )
        content_top += 0.22
    else:
        content_top += 0.14

    return content_top


def add_footer_note(shapes: List[str], seq: ShapeSeq, slide: Dict[str, Any], font: str, dark: bool = False) -> None:
    note = slide.get("footer", "")
    if not note:
        return
    col = "DCE8FA" if dark else BW["muted"]
    shapes.append(
        xml_textbox(
            seq.next(),
            "脚注",
            note,
            (0.75, 6.72, 11.83, 0.34),
            font_name=font,
            font_size_pt=10.5,
            color_hex=col,
            anchor="ctr",
        )
    )


def build_cover(
    slide: Dict[str, Any],
    style: str,
    font: str,
    base_dir: Optional[Path] = None,
    jpeg_quality: int = 90,
    bg_size: Tuple[int, int] = (1920, 1080),
    add_media: Optional[Callable[[str, bytes], str]] = None,
) -> Tuple[str, List[str], List[Tuple[str, str, str]], Dict[str, Any]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    rels: List[Tuple[str, str, str]] = [
        ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml")
    ]
    extra_meta: Dict[str, Any] = {}
    kicker = slide.get("kicker", "汇报方案")
    title = slide.get("title", "演示文稿标题")
    subtitle = slide.get("subtitle", "")
    takeaway = slide.get("takeaway", "")
    meta = slide.get("meta", "")

    if slide.get("background") and base_dir is not None and add_media is not None:
        # Cinematic widescreen photo cover (auto-adapts to bright light-blue or deep dark-blue photography)
        bg_path = (base_dir / slide["background"]).resolve()
        jpg_bytes, bg_img_pil = prepare_background_jpeg(bg_path, target_size=bg_size, quality=jpeg_quality)
        mname = add_media("jpg", jpg_bytes)
        rels.append(("rId2", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image", f"../media/{mname}"))

        # Detect whether left text zone is bright (light photo cover) or dark (deep photo cover)
        req_tone = str(slide.get("photo_tone", "auto")).lower()
        if req_tone in ("light", "dark"):
            is_light_photo = req_tone == "light"
        else:
            cr_dark, _ = measure_region_contrast(bg_img_pil, hex_to_rgb(BW["ink"]), (0.90, 1.35, 6.75, 5.20))
            cr_white, _ = measure_region_contrast(bg_img_pil, hex_to_rgb("FFFFFF"), (0.90, 1.35, 6.75, 5.20))
            is_light_photo = cr_dark >= cr_white

        bg = xml_solid_fill("EEF5FF" if is_light_photo else "071633")
        shapes.append(xml_picture(seq.next(), "可替换背景图", "rId2", (0.0, 0.0, SLIDE_W_IN, SLIDE_H_IN), descr=bg_path.name))

        kicker_col = BW["link"] if is_light_photo else "93C5FD"
        accent_col = BW["primary"] if is_light_photo else "60A5FA"
        title_col = BW["ink"] if is_light_photo else "FFFFFF"
        sub_col = BW["muted"] if is_light_photo else "DCE8FA"
        take_col = BW["ink"] if is_light_photo else "E6F0FF"
        meta_col = BW["ink"] if is_light_photo else "C8DCFA"
        scrim_col = "F4F9FF" if is_light_photo else "061329"

        scrim_mode = slide.get("scrim", "auto")
        measured_mean, measured_p10 = measure_region_contrast(bg_img_pil, hex_to_rgb(sub_col), (0.90, 1.35, 6.75, 5.20))
        scrim_applied = scrim_mode == "on" or (scrim_mode == "auto" and (measured_mean < 5.2 or measured_p10 < 4.2))
        if scrim_applied:
            scrim_alpha = int(slide.get("scrim_opacity", 82 if is_light_photo else 78))
            shapes.append(
                xml_shape(
                    seq.next(),
                    "可编辑渐变遮罩",
                    (0.0, 0.0, 8.60, SLIDE_H_IN),
                    prst="rect",
                    radius_in=None,
                    fill_xml=xml_gradient_fill(
                        [(0, scrim_col, scrim_alpha), (58, scrim_col, int(scrim_alpha * 0.56)), (100, scrim_col, 0)],
                        0.0,
                    ),
                )
            )

        if kicker:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "封面标签",
                    kicker,
                    (0.95, 1.48, 6.40, 0.34),
                    font_name=font,
                    font_size_pt=12.5,
                    color_hex=kicker_col,
                    bold=True,
                    char_spacing=110,
                    anchor="ctr",
                )
            )
        shapes.append(
            xml_shape(
                seq.next(),
                "封面装饰线",
                (0.95, 1.96, 0.56, 0.045),
                prst="rect",
                radius_in=None,
                fill_xml=xml_solid_fill(accent_col),
            )
        )
        title_lines = max(1, len(str(title).split("\n")))
        title_h = 0.96 if title_lines == 1 else 1.72
        shapes.append(
            xml_textbox(
                seq.next(),
                "封面主标题",
                title,
                (0.95, 2.22, 6.80, title_h),
                font_name=font,
                font_size_pt=46.0 if title_lines == 1 else 40.0,
                color_hex=title_col,
                bold=True,
                line_spacing_pct=116000,
                char_spacing=40,
                anchor="t",
            )
        )
        cur_y = 2.22 + title_h + 0.16
        if subtitle:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "封面副标题",
                    subtitle,
                    (0.95, cur_y, 6.50, 0.72),
                    font_name=font,
                    font_size_pt=17.5,
                    color_hex=sub_col,
                    line_spacing_pct=140000,
                    anchor="t",
                )
            )
            cur_y += 0.86
        if takeaway:
            shapes.append(
                xml_shape(
                    seq.next(),
                    "结论竖线",
                    (0.95, cur_y + 0.04, 0.045, 0.50),
                    prst="rect",
                    radius_in=None,
                    fill_xml=xml_solid_fill(accent_col, 90),
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "核心结论",
                    takeaway,
                    (1.16, cur_y, 6.85, 0.72),
                    font_name=font,
                    font_size_pt=13.5,
                    color_hex=take_col,
                    line_spacing_pct=142000,
                    anchor="t",
                )
            )
        if meta:
            meta_y = 5.76 if is_light_photo else 6.28
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "封面落款",
                    meta,
                    (0.95, meta_y, 6.60, 0.34),
                    font_name=font,
                    font_size_pt=12.0,
                    color_hex=meta_col,
                    char_spacing=40,
                    anchor="ctr",
                )
            )
        extra_meta = {
            "mode": "photo-cover-light" if is_light_photo else "photo-cover",
            "scrim_applied": scrim_applied,
            "bg_contrast_mean": round(measured_mean, 2),
            "bg_contrast_p10": round(measured_p10, 2),
        }
        return bg, shapes, rels, extra_meta

    if style == "deep":
        # Swiss-grid executive midnight-navy cover (zero floating circles, zero modal box-in-box)
        bg = xml_gradient_fill(
            [(0, "081430", None), (55, "0C204C", None), (100, "122F6B", None)],
            135.0,
        )
        # Subtle right-side architectural structural panel (flat, razor-clean matte navy, no circles)
        shapes.append(
            xml_shape(
                seq.next(),
                "右侧结构暗面",
                (9.55, 0.0, 3.7833, 7.50),
                prst="rect",
                radius_in=None,
                fill_xml=xml_solid_fill("163676", 28),
            )
        )
        # Top metadata bar (left kicker + right edition/date + razor-thin structural hairline)
        shapes.append(
            xml_textbox(
                seq.next(),
                "封面标签",
                kicker,
                (0.95, 0.68, 7.50, 0.34),
                font_name=font,
                font_size_pt=12.0,
                color_hex="93B4E8",
                bold=True,
                char_spacing=90,
                anchor="ctr",
            )
        )
        # Split meta right-aligned token if provided (e.g., "经营分析组 | 2026 Q4")
        top_right_tag = ""
        bottom_meta = meta
        if meta and "|" in meta:
            parts = [p.strip() for p in meta.split("|") if p.strip()]
            if len(parts) >= 2:
                top_right_tag = parts[1]
                bottom_meta = "  ·  ".join([parts[0]] + parts[2:])
        if top_right_tag:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "右上编号",
                    top_right_tag,
                    (9.55, 0.68, 2.83, 0.34),
                    font_name=font,
                    font_size_pt=12.0,
                    color_hex="93B4E8",
                    bold=False,
                    align="r",
                    char_spacing=90,
                    anchor="ctr",
                )
            )
        shapes.append(
            xml_shape(
                seq.next(),
                "顶部结构线",
                (0.95, 1.14, 11.43, 0.012),
                prst="rect",
                radius_in=None,
                fill_xml=xml_solid_fill("FFFFFF", 18),
            )
        )

        # Massive crisp white headline anchored to the Swiss grid with generous whitespace
        title_lines = max(1, len(str(title).split("\n")))
        title_h = 0.92 if title_lines == 1 else 1.68
        shapes.append(
            xml_textbox(
                seq.next(),
                "封面主标题",
                title,
                (0.95, 2.08, 8.25, title_h),
                font_name=font,
                font_size_pt=44.0 if title_lines == 1 else 38.0,
                color_hex="FFFFFF",
                bold=True,
                line_spacing_pct=116000,
                char_spacing=40,
                anchor="t",
            )
        )
        sub_y = 2.08 + title_h + 0.18
        if subtitle:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "封面副标题",
                    subtitle,
                    (0.95, sub_y, 8.10, 0.62),
                    font_name=font,
                    font_size_pt=17.5,
                    color_hex="C8DCFA",
                    anchor="t",
                )
            )

        # Bottom structural divider separating hero space from executive takeaway & attribution
        shapes.append(
            xml_shape(
                seq.next(),
                "底部结构线",
                (0.95, 5.18, 11.43, 0.012),
                prst="rect",
                radius_in=None,
                fill_xml=xml_solid_fill("FFFFFF", 18),
            )
        )

        if takeaway:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "结论眉标",
                    "KEY TAKEAWAY",
                    (0.95, 5.42, 4.0, 0.26),
                    font_name=font,
                    font_size_pt=10.0,
                    color_hex="7AA7E8",
                    bold=True,
                    char_spacing=120,
                    anchor="ctr",
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "核心结论",
                    takeaway,
                    (0.95, 5.74, 8.25, 0.92),
                    font_name=font,
                    font_size_pt=14.0,
                    color_hex="F2F7FF",
                    bold=False,
                    line_spacing_pct=136000,
                    anchor="t",
                )
            )

        if bottom_meta:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "元信息眉标",
                    "PREPARED BY",
                    (9.85, 5.42, 2.53, 0.26),
                    font_name=font,
                    font_size_pt=10.0,
                    color_hex="7AA7E8",
                    bold=True,
                    char_spacing=120,
                    anchor="ctr",
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "元信息",
                    bottom_meta,
                    (9.85, 5.74, 2.53, 0.72),
                    font_name=font,
                    font_size_pt=13.0,
                    color_hex="DCE8FA",
                    line_spacing_pct=135000,
                    anchor="t",
                )
            )
    else:
        bg = LIGHT_HERO_BG
        shapes.append(xml_shape(seq.next(), "浅蓝光晕", (8.60, 0.45, 4.10, 4.10), prst="ellipse", radius_in=None, fill_xml=xml_solid_fill("ABCFFF", 22)))
        shapes.append(
            xml_shape(seq.next(), "浅蓝白首屏面板", (0.75, 0.72, 11.83, 6.06), prst="roundRect", radius_in=0.28, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 155.0), line_xml=xml_line("C6DCFA", 1.15), effect_xml=xml_blue_shadow("1D6EF5", 9, 18, 4))
        )
        k_w = max(1.5, min(3.8, len(kicker) * 0.16 + 0.65))
        shapes.append(xml_pill_badge(seq.next(), "封面标签", kicker, (1.25, 1.25, k_w, 0.36), BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=11.5))
        shapes.append(xml_textbox(seq.next(), "封面主标题", title, (1.25, 1.92, 10.6, 1.45), font_name=font, font_size_pt=38.0, color_hex=BW["ink"], bold=True, line_spacing_pct=122000, char_spacing=60, anchor="t"))
        if subtitle:
            shapes.append(xml_textbox(seq.next(), "封面副标题", subtitle, (1.25, 3.55, 10.2, 0.78), font_name=font, font_size_pt=17.0, color_hex=BW["muted"], anchor="t"))
        if takeaway:
            shapes.append(xml_shape(seq.next(), "导语底框", (1.25, 4.55, 10.6, 0.98), prst="roundRect", radius_in=0.14, fill_xml=xml_solid_fill("E8F1FF"), line_xml=xml_line("C6DCFA", 0.9)))
            shapes.append(xml_shape(seq.next(), "导语强调线", (1.25, 4.67, 0.06, 0.74), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(BW["primary"])))
            shapes.append(xml_textbox(seq.next(), "核心结论", takeaway, (1.52, 4.70, 10.1, 0.68), font_name=font, font_size_pt=15.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
        if meta:
            shapes.append(xml_textbox(seq.next(), "元信息", meta, (1.25, 6.02, 10.6, 0.38), font_name=font, font_size_pt=12.5, color_hex=BW["muted"], anchor="ctr"))
    return bg, shapes, rels, extra_meta


def build_agenda(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)
    items = slide.get("items", [])
    n = max(1, len(items))
    gap = 0.24
    card_w = (11.83 - gap * (n - 1)) / n
    card_h = 4.35
    y0 = max(top + 0.12, 2.05)

    for idx, item in enumerate(items, start=1):
        cx = 0.75 + (idx - 1) * (card_w + gap)
        shapes.append(xml_shape(seq.next(), f"章节卡-{idx}", (cx, y0, card_w, card_h), prst="roundRect", radius_in=0.20, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5)))
        num_str = item.get("no", f"{idx:02d}")
        if style == "deep":
            shapes.append(xml_pill_badge(seq.next(), f"章节号-{idx}", num_str, (cx + 0.24, y0 + 0.28, 0.56, 0.44), BW["link"], "FFFFFF", font_name=font, font_size_pt=14.0))
        else:
            shapes.append(xml_textbox(seq.next(), f"章节号-{idx}", f"{num_str} /", (cx + 0.24, y0 + 0.26, 1.1, 0.44), font_name=font, font_size_pt=18.0, color_hex=BW["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"章节标题-{idx}", item.get("title", ""), (cx + 0.24, y0 + 0.92, card_w - 0.48, 0.85), font_name=font, font_size_pt=18.0, color_hex=BW["ink"], bold=True, anchor="t"))
        shapes.append(xml_textbox(seq.next(), f"章节说明-{idx}", item.get("desc", ""), (cx + 0.24, y0 + 1.88, card_w - 0.48, 1.95), font_name=font, font_size_pt=13.0, color_hex=BW["muted"], line_spacing_pct=140000, anchor="t"))
        if item.get("tag"):
            b_bg, b_fg, b_ln = SEMANTIC_BADGES.get(item.get("tag_tone", "blue"), SEMANTIC_BADGES["blue"])
            shapes.append(xml_pill_badge(seq.next(), f"章节标签-{idx}", item["tag"], (cx + 0.24, y0 + card_h - 0.56, min(card_w - 0.48, 1.85), 0.30), b_bg, b_fg, b_ln, font_name=font, font_size_pt=10.0))
    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_kpi_cards(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)
    kpis = slide.get("kpis", [])
    points = slide.get("points", [])
    y_cur = top + 0.08

    if kpis:
        n = len(kpis)
        gap = 0.22
        cw = (11.83 - gap * (n - 1)) / n
        ch = 2.02 if points else 3.20
        val_pt = 26.0 if n == 4 else 30.0
        for idx, k in enumerate(kpis, start=1):
            cx = 0.75 + (idx - 1) * (cw + gap)
            shapes.append(xml_shape(seq.next(), f"KPI卡-{idx}", (cx, y_cur, cw, ch), prst="roundRect", radius_in=0.18, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5)))
            if k.get("badge"):
                b_bg, b_fg, b_ln = SEMANTIC_BADGES.get(k.get("tone", "blue"), SEMANTIC_BADGES["blue"])
                bw = max(0.85, min(cw - 0.44, len(k["badge"]) * 0.14 + 0.38))
                shapes.append(xml_pill_badge(seq.next(), f"KPI标签-{idx}", k["badge"], (cx + 0.22, y_cur + 0.20, bw, 0.28), b_bg, b_fg, b_ln, font_name=font, font_size_pt=10.0))
            shapes.append(xml_textbox(seq.next(), f"KPI数值-{idx}", k.get("value", ""), (cx + 0.22, y_cur + 0.56, cw - 0.44, 0.62), font_name=font, font_size_pt=val_pt, color_hex=BW["link"], bold=True, anchor="ctr"))
            shapes.append(xml_textbox(seq.next(), f"KPI指标名-{idx}", k.get("label", ""), (cx + 0.22, y_cur + 1.24, cw - 0.44, 0.30), font_name=font, font_size_pt=13.0, color_hex=BW["ink"], bold=True, anchor="t"))
            if k.get("note"):
                shapes.append(xml_textbox(seq.next(), f"KPI说明-{idx}", k["note"], (cx + 0.22, y_cur + 1.56, cw - 0.44, 0.34), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], anchor="t"))
        y_cur += ch + 0.24

    if points:
        m = len(points)
        gap = 0.22
        pw = (11.83 - gap * (m - 1)) / m
        ph = max(1.85, 6.58 - y_cur)
        for idx, pt in enumerate(points, start=1):
            px = 0.75 + (idx - 1) * (pw + gap)
            shapes.append(xml_shape(seq.next(), f"要点卡-{idx}", (px, y_cur, pw, ph), prst="roundRect", radius_in=0.18, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.05), effect_xml=xml_blue_shadow("1D6EF5", 8, 12, 3.0)))
            shapes.append(xml_textbox(seq.next(), f"要点标题-{idx}", pt.get("title", ""), (px + 0.24, y_cur + 0.22, pw - 0.48, 0.38), font_name=font, font_size_pt=15.0, color_hex=BW["ink"], bold=True, anchor="t"))
            body = pt.get("body", "")
            if isinstance(body, list):
                body = "\n".join(f"• {line}" for line in body)
            shapes.append(xml_textbox(seq.next(), f"要点正文-{idx}", body, (px + 0.24, y_cur + 0.66, pw - 0.48, ph - 0.86), font_name=font, font_size_pt=12.5, color_hex=BW["muted"], line_spacing_pct=138000, anchor="t"))

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_compare_columns(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)

    cols = slide.get("columns", [])
    n = max(1, len(cols))
    gap = 0.26
    col_w = (11.83 - gap * (n - 1)) / n
    y0 = top + 0.08
    col_h = 6.56 - y0

    for idx, col in enumerate(cols):
        cx = 0.75 + idx * (col_w + gap)
        grad = COLUMN_GRADIENTS[idx % len(COLUMN_GRADIENTS)]
        shapes.append(xml_shape(seq.next(), f"重点列-{idx+1}", (cx, y0, col_w, col_h), prst="roundRect", radius_in=0.22, fill_xml=xml_gradient_fill(grad, 90.0), line_xml=xml_line("A7C8FA", 1.25), effect_xml=xml_blue_shadow("1D6EF5", 10, 16, 4.0)))

        # Compute badge width FIRST so column title never overlaps badge
        badge_reserve = 0.0
        if col.get("badge"):
            bw = max(1.00, min(col_w * 0.42, len(col["badge"]) * 0.14 + 0.42))
            badge_reserve = bw + 0.16
            shapes.append(
                xml_pill_badge(seq.next(), f"重点列胶囊-{idx+1}", col["badge"], (cx + col_w - bw - 0.24, y0 + 0.24, bw, 0.30), "FFFFFF", BW["link"], "B8D4FA", font_name=font, font_size_pt=10.5)
            )
        title_w = max(1.20, col_w - 0.50 - badge_reserve)
        title_pt = 16.5 if n == 3 else 18.5
        shapes.append(xml_textbox(seq.next(), f"重点列标题-{idx+1}", col.get("title", ""), (cx + 0.26, y0 + 0.22, title_w, 0.40), font_name=font, font_size_pt=title_pt, color_hex=BW["ink"], bold=True, anchor="ctr"))

        card_top = y0 + 0.78
        if col.get("condition"):
            shapes.append(xml_textbox(seq.next(), f"重点列条件-{idx+1}", col["condition"], (cx + 0.26, y0 + 0.66, col_w - 0.52, 0.42), font_name=font, font_size_pt=11.5, color_hex=BW["sky_sub"], anchor="t"))
            card_top = y0 + 1.16

        cards = col.get("cards", [])
        if cards:
            c_gap = 0.14
            avail_h = (y0 + col_h - 0.22) - card_top
            c_h = (avail_h - c_gap * (len(cards) - 1)) / len(cards)
            if c_h < 0.74:
                raise ValueError(
                    f"Slide {slide_no} (compare-columns): column {idx+1} has {len(cards)} cards leaving only "
                    f"{c_h:.2f}\" per card (<0.74\"). Reduce cards to <=3 or omit slide lead."
                )
            title_off = 0.10 if c_h < 0.90 else 0.14
            body_off = 0.38 if c_h < 0.90 else 0.45
            body_h = max(0.28, c_h - body_off - 0.08)
            for c_idx, card in enumerate(cards, start=1):
                cy = card_top + (c_idx - 1) * (c_h + c_gap)
                shapes.append(xml_shape(seq.next(), f"列{idx+1}子卡-{c_idx}", (cx + 0.22, cy, col_w - 0.44, c_h), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.05), effect_xml=xml_blue_shadow("1D6EF5", 8, 10, 2.5)))
                shapes.append(xml_textbox(seq.next(), f"列{idx+1}子卡标题-{c_idx}", card.get("title", ""), (cx + 0.38, cy + title_off, col_w - 0.76, 0.28), font_name=font, font_size_pt=13.0, color_hex=BW["link"], bold=True, anchor="t"))
                shapes.append(xml_textbox(seq.next(), f"列{idx+1}子卡正文-{c_idx}", card.get("body", ""), (cx + 0.38, cy + body_off, col_w - 0.76, body_h), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], line_spacing_pct=126000, anchor="t"))

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_role_matrix(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)
    fn_esc = esc_attr(font)

    legend = slide.get("legend", [
        {"role": "core", "label": "总部 / 核心平台"},
        {"role": "partner", "label": "分支 / 协同方"},
        {"role": "support", "label": "基层 / 兜底方"},
    ])
    lx = 0.75
    ly = top + 0.02
    for lg in legend:
        r_style = ROLE_STYLES.get(lg.get("role", "core"), ROLE_STYLES["core"])
        lbl = lg.get("label", r_style["label"])
        bw = max(1.45, len(lbl) * 0.14 + 0.55)
        shapes.append(
            xml_shape(
                seq.next(),
                f"图例-{lbl}",
                (lx, ly, bw, 0.30),
                prst="roundRect",
                radius_in=0.15,
                fill_xml=xml_gradient_fill(r_style["stops"], 160.0),
                line_xml=xml_line(r_style["border"], 1.0),
                tx_body_xml=(
                    f'<p:txBody><a:bodyPr wrap="square" lIns="36000" tIns="12000" rIns="36000" bIns="12000" anchor="ctr"><a:noAutofit/></a:bodyPr>'
                    f'<a:lstStyle/><a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="zh-CN" altLang="en-US" sz="1000" b="1" dirty="0">'
                    f'<a:solidFill><a:srgbClr val="{r_style["title"]}"/></a:solidFill>'
                    f'<a:latin typeface="{esc_attr(resolve_latin_font(font))}"/><a:ea typeface="{fn_esc}"/><a:cs typeface="{esc_attr(resolve_latin_font(font))}"/>'
                    f'</a:rPr><a:t>{esc_text(lbl)}</a:t></a:r></a:p></p:txBody>'
                ),
            )
        )
        lx += bw + 0.16

    col_headers = slide.get("columns", ["模式 A", "模式 B"])
    rows = slide.get("rows", [])
    n_cols = max(1, len(col_headers))
    dim_w = 1.75
    gap = 0.22
    cell_w = (11.83 - dim_w - gap * n_cols) / n_cols
    hdr_y = ly + 0.42

    for c_idx, ch_title in enumerate(col_headers):
        cx = 0.75 + dim_w + gap + c_idx * (cell_w + gap)
        shapes.append(xml_shape(seq.next(), f"矩阵列头-{c_idx+1}", (cx, hdr_y, cell_w, 0.40), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "E1EEFF", None), (100, "EEF5FF", None)], 135.0), line_xml=xml_line(BW["border_accent"], 1.0)))
        shapes.append(xml_textbox(seq.next(), f"矩阵列头字-{c_idx+1}", ch_title, (cx + 0.12, hdr_y + 0.04, cell_w - 0.24, 0.32), font_name=font, font_size_pt=13.5, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))

    row_top = hdr_y + 0.50
    n_rows = max(1, len(rows))
    r_gap = 0.14
    row_h = (6.58 - row_top - r_gap * (n_rows - 1)) / n_rows
    if row_h < 0.76:
        raise ValueError(
            f"Slide {slide_no} (role-matrix): {n_rows} rows leave only {row_h:.2f}\" per row (<0.76\"). "
            "Reduce rows to <=3 or omit slide lead."
        )

    for r_idx, row in enumerate(rows):
        ry = row_top + r_idx * (row_h + r_gap)
        if r_idx > 0:
            shapes.append(xml_shape(seq.next(), f"行虚线-{r_idx}", (0.75, ry - r_gap / 2.0, 11.83, 0.012), prst="rect", radius_in=None, fill_xml="<a:noFill/>", line_xml=xml_line(BW["dash_line"], 0.85, dash="sysDash")))
        shapes.append(xml_shape(seq.next(), f"维度-{r_idx+1}", (0.75, ry, dim_w, row_h), prst="roundRect", radius_in=0.14, fill_xml=xml_solid_fill("E8F1FF"), line_xml=xml_line("C6DCFA", 0.95)))
        shapes.append(xml_textbox(seq.next(), f"维度标题-{r_idx+1}", row.get("dimension", ""), (0.87, ry + 0.08, dim_w - 0.24, row_h - 0.16), font_name=font, font_size_pt=13.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))

        cells = row.get("cells", [])
        for c_idx in range(n_cols):
            cell = cells[c_idx] if c_idx < len(cells) else {}
            r_style = ROLE_STYLES.get(cell.get("role", "core"), ROLE_STYLES["core"])
            cx = 0.75 + dim_w + gap + c_idx * (cell_w + gap)
            shapes.append(xml_shape(seq.next(), f"单元-{r_idx+1}-{c_idx+1}", (cx, ry, cell_w, row_h), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill(r_style["stops"], 160.0), line_xml=xml_line(r_style["border"], 1.05), effect_xml=xml_blue_shadow("1D6EF5", 7, 10, 2.5)))
            c_title = cell.get("title", "")
            c_body = cell.get("body", "")
            if c_title:
                t_off = 0.08 if row_h < 0.92 else 0.12
                b_off = 0.36 if row_h < 0.92 else 0.42
                shapes.append(xml_textbox(seq.next(), f"单元标-{r_idx+1}-{c_idx+1}", c_title, (cx + 0.18, ry + t_off, cell_w - 0.36, 0.26), font_name=font, font_size_pt=12.0, color_hex=r_style["title"], bold=True, anchor="t"))
                shapes.append(xml_textbox(seq.next(), f"单元文-{r_idx+1}-{c_idx+1}", c_body, (cx + 0.18, ry + b_off, cell_w - 0.36, max(0.30, row_h - b_off - 0.06)), font_name=font, font_size_pt=10.5, color_hex=r_style["body"], line_spacing_pct=122000, anchor="t"))
            else:
                shapes.append(xml_textbox(seq.next(), f"单元文-{r_idx+1}-{c_idx+1}", c_body, (cx + 0.18, ry + 0.12, cell_w - 0.36, row_h - 0.24), font_name=font, font_size_pt=11.5, color_hex=r_style["body"], anchor="ctr"))

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_timeline(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)
    fn_esc = esc_attr(font)

    steps = slide.get("steps", [])
    n = max(1, len(steps))
    gap = 0.20 if n >= 4 else 0.24
    cw = (11.83 - gap * (n - 1)) / n
    rail_y = top + 0.44

    if n > 1:
        shapes.append(xml_shape(seq.next(), "流程连线", (0.75 + cw / 2.0, rail_y + 0.26, 11.83 - cw, 0.03), prst="rect", radius_in=None, fill_xml=xml_solid_fill("B8D4FA")))

    card_y = rail_y + 0.78
    card_h = 6.54 - card_y
    title_pt = 13.5 if n >= 5 else 15.0
    body_pt = 11.0 if n >= 5 else 12.0

    for idx, st in enumerate(steps, start=1):
        cx = 0.75 + (idx - 1) * (cw + gap)
        node_x = cx + cw / 2.0 - 0.28
        shapes.append(
            xml_shape(
                seq.next(),
                f"阶段徽章-{idx}",
                (node_x, rail_y, 0.56, 0.56),
                prst="ellipse",
                radius_in=None,
                fill_xml=xml_gradient_fill([(0, "1D6EF5", None), (100, "1554B0", None)], 135.0),
                line_xml=xml_line("FFFFFF", 1.8),
                effect_xml=xml_blue_shadow("1D6EF5", 16, 10, 3.0),
                tx_body_xml=(
                    f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
                    f'<a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="zh-CN" altLang="en-US" sz="1300" b="1" dirty="0">'
                    f'<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
                    f'<a:latin typeface="{esc_attr(resolve_latin_font(font))}"/><a:ea typeface="{fn_esc}"/><a:cs typeface="{esc_attr(resolve_latin_font(font))}"/>'
                    f'</a:rPr><a:t>{idx:02d}</a:t></a:r></a:p></p:txBody>'
                ),
            )
        )
        shapes.append(xml_shape(seq.next(), f"阶段卡-{idx}", (cx, card_y, cw, card_h), prst="roundRect", radius_in=0.18, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5)))
        if st.get("phase"):
            bw = max(0.90, min(cw - 0.36, len(st["phase"]) * 0.13 + 0.34))
            shapes.append(xml_pill_badge(seq.next(), f"阶段标-{idx}", st["phase"], (cx + 0.18, card_y + 0.22, bw, 0.28), BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=9.5))
        shapes.append(xml_textbox(seq.next(), f"阶段标题-{idx}", st.get("title", ""), (cx + 0.18, card_y + 0.62, cw - 0.36, 0.56), font_name=font, font_size_pt=title_pt, color_hex=BW["ink"], bold=True, anchor="t"))
        body = st.get("body", "")
        if isinstance(body, list):
            body = "\n".join(f"• {x}" for x in body)
        shapes.append(xml_textbox(seq.next(), f"阶段正文-{idx}", body, (cx + 0.18, card_y + 1.24, cw - 0.36, card_h - 1.46), font_name=font, font_size_pt=body_pt, color_hex=BW["muted"], line_spacing_pct=136000, anchor="t"))

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_summary(slide: Dict[str, Any], style: str, font: str) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    title = slide.get("title", "核心结论与下一步行动")
    lead = slide.get("lead", "")
    actions = slide.get("actions", [])

    if style == "deep":
        bg = DEEP_CLOSE_BG
        shapes.append(xml_shape(seq.next(), "收尾保护层", (0.75, 0.72, 11.83, 2.05), prst="roundRect", radius_in=0.22, fill_xml=xml_solid_fill("0F2A52", 58), line_xml=xml_line("FFFFFF", 0.9, alpha_pct=25)))
        shapes.append(xml_textbox(seq.next(), "收尾主标题", title, (1.10, 0.96, 11.1, 0.62), font_name=font, font_size_pt=28.0, color_hex="FFFFFF", bold=True, anchor="ctr"))
        if lead:
            shapes.append(xml_textbox(seq.next(), "收尾导语", lead, (1.10, 1.70, 11.1, 0.85), font_name=font, font_size_pt=14.5, color_hex="E8F1FF", anchor="t"))
        card_y, card_h = 3.12, 3.38
        n = max(1, len(actions))
        gap = 0.24
        cw = (11.83 - gap * (n - 1)) / n
        for idx, act in enumerate(actions, start=1):
            cx = 0.75 + (idx - 1) * (cw + gap)
            shapes.append(xml_shape(seq.next(), f"行动卡-{idx}", (cx, card_y, cw, card_h), prst="roundRect", radius_in=0.20, fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line("DBE7F7", 1.0), effect_xml=xml_blue_shadow("0B3EA8", 22, 18, 5.0)))
            shapes.append(xml_pill_badge(seq.next(), f"行动号-{idx}", act.get("tag", f"行动 0{idx}"), (cx + 0.24, card_y + 0.26, 1.35, 0.30), BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=10.5))
            shapes.append(xml_textbox(seq.next(), f"行动标题-{idx}", act.get("title", ""), (cx + 0.24, card_y + 0.74, cw - 0.48, 0.62), font_name=font, font_size_pt=16.5, color_hex=BW["ink"], bold=True, anchor="t"))
            shapes.append(xml_textbox(seq.next(), f"行动说明-{idx}", act.get("body", ""), (cx + 0.24, card_y + 1.46, cw - 0.48, 1.65), font_name=font, font_size_pt=13.0, color_hex=BW["muted"], line_spacing_pct=138000, anchor="t"))
        add_footer_note(shapes, seq, slide, font, dark=True)
    else:
        bg = LIGHT_CLOSE_BG
        shapes.append(xml_shape(seq.next(), "浅蓝收尾结论框", (0.75, 0.72, 11.83, 1.98), prst="roundRect", radius_in=0.22, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line("BBD6FB", 1.15), effect_xml=xml_blue_shadow("1D6EF5", 9, 16, 4.0)))
        shapes.append(xml_textbox(seq.next(), "收尾主标题", title, (1.10, 0.96, 11.1, 0.58), font_name=font, font_size_pt=26.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
        if lead:
            shapes.append(xml_textbox(seq.next(), "收尾导语", lead, (1.10, 1.64, 11.1, 0.84), font_name=font, font_size_pt=14.5, color_hex=BW["muted"], anchor="t"))
        card_y, card_h = 3.04, 3.44
        n = max(1, len(actions))
        gap = 0.24
        cw = (11.83 - gap * (n - 1)) / n
        for idx, act in enumerate(actions, start=1):
            cx = 0.75 + (idx - 1) * (cw + gap)
            shapes.append(xml_shape(seq.next(), f"行动卡-{idx}", (cx, card_y, cw, card_h), prst="roundRect", radius_in=0.20, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5)))
            shapes.append(xml_pill_badge(seq.next(), f"行动号-{idx}", act.get("tag", f"下一步 0{idx}"), (cx + 0.24, card_y + 0.26, 1.45, 0.30), BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=10.5))
            shapes.append(xml_textbox(seq.next(), f"行动标题-{idx}", act.get("title", ""), (cx + 0.24, card_y + 0.74, cw - 0.48, 0.62), font_name=font, font_size_pt=16.5, color_hex=BW["ink"], bold=True, anchor="t"))
            shapes.append(xml_textbox(seq.next(), f"行动说明-{idx}", act.get("body", ""), (cx + 0.24, card_y + 1.46, cw - 0.48, 1.68), font_name=font, font_size_pt=13.0, color_hex=BW["muted"], line_spacing_pct=138000, anchor="t"))
        add_footer_note(shapes, seq, slide, font, dark=False)
    return bg, shapes


def fit_calligraphy_optical(
    box_in: Tuple[float, float, float, float],
    img_size: Tuple[int, int],
    align: str,
    pad_fracs: Tuple[float, float, float, float],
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
        ox = min(SLIDE_W_IN - 0.74 - out_w, bx + (bw - out_w) + out_w * r_pad)
    else:
        ox = max(0.74, bx - out_w * l_pad)
    oy = by + (bh - out_h) / 2.0
    return ox, oy, out_w, out_h


def build_closing_quote(
    slide: Dict[str, Any],
    base_dir: Path,
    deck_theme: str,
    deck_title_font: str,
    deck_body_font: str,
    jpeg_quality: int,
    bg_size: Tuple[int, int],
    force_text_mode: bool,
    add_media,
) -> Tuple[str, List[str], List[Tuple[str, str, str]], Dict[str, Any]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    rels: List[Tuple[str, str, str]] = [
        ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml")
    ]
    next_rid = 2

    theme_name = slide.get("theme", deck_theme)
    if theme_name not in QUOTE_THEMES:
        raise ValueError(f"Unsupported closing-quote theme: {theme_name!r} (allowed: {sorted(QUOTE_THEMES)})")
    palette = dict(QUOTE_THEMES[theme_name])
    for k in ("title_color", "subtitle_color", "accent_color", "scrim_color", "bg_fallback"):
        if k in slide:
            palette[k] = slide[k]

    title_color = parse_hex(palette["title_color"])
    subtitle_color = parse_hex(palette["subtitle_color"])
    accent_color = parse_hex(palette["accent_color"])
    scrim_color = parse_hex(palette["scrim_color"])
    bg_fallback = parse_hex(palette["bg_fallback"])

    slide_title_font = slide.get("title_font", slide.get("font", deck_title_font))
    slide_body_font = slide.get("body_font", slide.get("font", deck_body_font))

    layout = slide.get("layout", "left-stack")
    align = slide.get("align", "ctr" if layout == "bottom-band" else "l")
    if layout == "left-stack":
        accent, title_box, sub_box, inline_box = (0.85, 2.05, 0.45, 0.05), (0.85, 2.35, 5.80, 1.45), (0.88, 4.05, 5.75, 0.95), None
        scrim_box, scrim_ang = (0.0, 0.0, 8.20, 7.50), 0.0
    elif layout == "right-stack":
        accent, title_box, sub_box, inline_box = (6.95, 2.05, 0.45, 0.05), (6.95, 2.35, 5.55, 1.45), (6.98, 4.05, 5.50, 0.95), None
        scrim_box, scrim_ang = (5.13, 0.0, 8.20, 7.50), 180.0
    elif layout == "left-tall":
        accent, title_box, sub_box, inline_box = (0.85, 1.55, 0.45, 0.05), (0.85, 1.85, 5.90, 2.75), (0.88, 4.82, 5.80, 0.95), None
        scrim_box, scrim_ang = (0.0, 0.0, 8.40, 7.50), 0.0
    elif layout == "hybrid-inline":
        accent, title_box, sub_box, inline_box = (0.85, 2.25, 0.45, 0.05), (0.85, 2.52, 2.95, 1.45), (0.88, 4.30, 6.60, 0.85), (3.88, 2.88, 4.60, 0.85)
        scrim_box, scrim_ang = (0.0, 0.0, 9.20, 7.50), 0.0
    elif layout == "bottom-band":
        accent = (6.44, 4.45, 0.45, 0.05) if align == "ctr" else (0.85, 4.45, 0.45, 0.05)
        title_box, sub_box, inline_box = (1.10, 4.70, 11.13, 1.25), (1.10, 6.02, 11.13, 0.72), None
        scrim_box, scrim_ang = (0.0, 3.30, 13.3333, 4.20), 270.0
    else:
        raise ValueError(f"Unsupported closing-quote layout: {layout!r}")

    bg_img_pil = None
    if slide.get("background"):
        bg_path = (base_dir / slide["background"]).resolve()
        jpg_bytes, bg_img_pil = prepare_background_jpeg(bg_path, target_size=bg_size, quality=jpeg_quality)
        mname = add_media("jpg", jpg_bytes)
        rid = f"rId{next_rid}"
        next_rid += 1
        rels.append((rid, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image", f"../media/{mname}"))
        shapes.append(xml_picture(seq.next(), "可替换背景图", rid, (0.0, 0.0, SLIDE_W_IN, SLIDE_H_IN), descr=bg_path.name))

    scrim_mode = slide.get("scrim", "auto")
    scrim_applied = False
    scrim_alpha = int(slide.get("scrim_opacity", 74))
    measured_mean = measured_p10 = None
    if bg_img_pil is not None:
        boxes_to_cover = [title_box, sub_box]
        if inline_box is not None and slide.get("inline_text"):
            boxes_to_cover.append(inline_box)
        tx = min(b[0] for b in boxes_to_cover)
        ty = min(b[1] for b in boxes_to_cover)
        tx2 = max(b[0] + b[2] for b in boxes_to_cover)
        ty2 = max(b[1] + b[3] for b in boxes_to_cover)
        measured_mean, measured_p10 = measure_region_contrast(bg_img_pil, hex_to_rgb(subtitle_color), (tx, ty, tx2 - tx, ty2 - ty))
        if scrim_mode == "on" or (scrim_mode == "auto" and (measured_mean < 4.8 or measured_p10 < 3.6)):
            scrim_applied = True
    elif scrim_mode == "on":
        scrim_applied = True

    if scrim_applied:
        shapes.append(
            xml_shape(
                seq.next(),
                "可编辑渐变遮罩",
                scrim_box,
                prst="rect",
                radius_in=None,
                fill_xml=xml_gradient_fill([(0, scrim_color, scrim_alpha), (55, scrim_color, int(scrim_alpha * 0.58)), (100, scrim_color, 0)], scrim_ang),
            )
        )

    if slide.get("show_accent", True):
        shapes.append(xml_shape(seq.next(), "强调线", accent, prst="rect", radius_in=None, fill_xml=xml_solid_fill(accent_color)))

    title_text = slide.get("title", "")
    inline_text = slide.get("inline_text", "")
    subtitle_text = slide.get("subtitle", "")
    use_calligraphy = (not force_text_mode) and bool(slide.get("calligraphy_image"))

    if use_calligraphy:
        cpath = (base_dir / slide["calligraphy_image"]).resolve()
        png_bytes, img_size, pad_fracs = prepare_calligraphy_png(cpath)
        mname = add_media("png", png_bytes)
        rid = f"rId{next_rid}"
        next_rid += 1
        rels.append((rid, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image", f"../media/{mname}"))
        fitted = fit_calligraphy_optical(title_box, img_size, align, pad_fracs)
        shapes.append(xml_picture(seq.next(), f"书法字图片-{title_text.replace(chr(10), '')}", rid, fitted, descr=title_text.replace("\n", "")))
        if layout == "hybrid-inline" and inline_text:
            ix = fitted[0] + fitted[2] + 0.22
            iw = max(2.8, min(6.2, SLIDE_W_IN - 0.85 - ix))
            inline_box = (ix, fitted[1] + fitted[3] * 0.26, iw, 0.85)
    else:
        default_pt = 64 if "\n" not in title_text and len(title_text) <= 6 else 56
        shapes.append(
            xml_textbox(seq.next(), "主标题", title_text, title_box, font_name=slide_title_font, font_size_pt=float(slide.get("title_size", default_pt)), color_hex=title_color, bold=True, align=align, line_spacing_pct=116000, char_spacing=120, anchor="ctr")
        )

    if layout == "hybrid-inline" and inline_text and inline_box is not None:
        shapes.append(xml_textbox(seq.next(), "主标题续句", inline_text, inline_box, font_name=slide_body_font, font_size_pt=float(slide.get("inline_size", 32)), color_hex=title_color, align="l", anchor="ctr"))

    if subtitle_text:
        shapes.append(xml_textbox(seq.next(), "辅助句", subtitle_text, sub_box, font_name=slide_body_font, font_size_pt=float(slide.get("subtitle_size", 22)), color_hex=subtitle_color, align=align, line_spacing_pct=135000, anchor="t"))

    meta = {
        "layout": layout,
        "theme": theme_name,
        "mode": "calligraphy" if use_calligraphy else "editable-text",
        "scrim_applied": scrim_applied,
        "bg_contrast_mean": round(measured_mean, 2) if measured_mean is not None else None,
        "bg_contrast_p10": round(measured_p10, 2) if measured_p10 is not None else None,
    }
    return xml_solid_fill(bg_fallback), shapes, rels, meta


def build_hero_metric(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Apple Keynote inspired single-focus giant metric slide (zero heavy cards, >=45% whitespace)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    is_deep = style == "deep"

    bg = (
        xml_gradient_fill([(0, "081430", None), (55, "0C204C", None), (100, "122F6B", None)], 135.0)
        if is_deep
        else LIGHT_PAGE_BG
    )
    kicker_col = "93B4E8" if is_deep else BW["link"]
    muted_col = "C8DCFA" if is_deep else BW["muted"]
    line_col = "FFFFFF" if is_deep else BW["line"]
    line_alpha = 18 if is_deep else 100
    num_col = "FFFFFF" if is_deep else BW["link"]
    unit_col = "93C5FD" if is_deep else BW["ink"]
    label_col = "F2F7FF" if is_deep else BW["ink"]

    kicker = slide.get("kicker", "")
    title = slide.get("title", "")
    value = str(slide.get("value", "")).strip()
    unit = str(slide.get("unit", "")).strip()
    metric_label = str(slide.get("metric_label") or slide.get("label", "")).strip()
    delta = str(slide.get("delta", "")).strip()
    context = str(slide.get("context", "")).strip()

    # Swiss top metadata strip (aligned to standard 0.75"-12.58" content frame)
    if kicker:
        shapes.append(
            xml_textbox(seq.next(), "页眉标签", kicker, (0.75, 0.60, 8.5, 0.32), font_name=font, font_size_pt=12.0, color_hex=kicker_col, bold=True, char_spacing=80, anchor="ctr")
        )
    shapes.append(
        xml_textbox(seq.next(), "页码", f"{slide_no:02d} / {total:02d}", (11.45, 0.60, 1.13, 0.32), font_name=font, font_size_pt=11.0, color_hex=muted_col, align="r", anchor="ctr")
    )
    shapes.append(
        xml_shape(seq.next(), "顶部结构线", (0.75, 1.04, 11.83, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(line_col, line_alpha))
    )

    if title:
        shapes.append(
            xml_textbox(seq.next(), "页面主标题", title, (0.75, 1.32, 11.83, 0.46), font_name=font, font_size_pt=20.0, color_hex=muted_col, bold=False, anchor="ctr")
        )

    # Single-paragraph rich text: giant 108pt figure + 46pt unit in one editable textbox
    num_pt = 108.0 if len(value) <= 5 else (88.0 if len(value) <= 8 else 72.0)
    unit_pt = round(num_pt * 0.44, 1)
    runs: List[Dict[str, object]] = [{"text": value, "size_pt": num_pt, "color_hex": num_col, "bold": True, "char_spacing": -100}]
    if unit:
        runs.append({"text": format_unit_text(unit), "size_pt": unit_pt, "color_hex": unit_col, "bold": True})
    shapes.append(
        xml_rich_textbox(seq.next(), "核心大数字", [runs], (0.75, 2.08, 11.83, 2.05), default_font=font, align="l", line_spacing_pct=105000, anchor="ctr")
    )

    # Metric label + optional delta badge on same visual band
    label_y = 4.24
    if metric_label:
        shapes.append(
            xml_textbox(seq.next(), "指标名称", metric_label, (0.75, label_y, 7.60, 0.46), font_name=font, font_size_pt=20.0, color_hex=label_col, bold=True, anchor="ctr")
        )
    if delta:
        if is_deep:
            b_bg, b_fg, b_ln = ("14356E", "93C5FD", "3B82F6")
        else:
            b_bg, b_fg, b_ln = SEMANTIC_BADGES.get(slide.get("delta_tone") or slide.get("tone", "success"), SEMANTIC_BADGES["success"])
        bw = max(1.40, min(3.40, len(delta) * 0.14 + 0.56))
        shapes.append(
            xml_pill_badge(seq.next(), "同比标签", delta, (12.38 - bw, label_y + 0.06, bw, 0.34), b_bg, b_fg, b_ln, font_name=font, font_size_pt=11.5)
        )

    # Bottom structural hairline + concise context
    shapes.append(
        xml_shape(seq.next(), "底部结构线", (0.95, 5.14, 11.43, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(line_col, line_alpha))
    )
    if context:
        shapes.append(
            xml_textbox(seq.next(), "口径说明", context, (0.95, 5.40, 11.43, 0.92), font_name=font, font_size_pt=14.5, color_hex=muted_col, line_spacing_pct=140000, anchor="t")
        )
    add_footer_note(shapes, seq, slide, font, dark=is_deep)
    return bg, shapes


def build_statement(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Card-free high-impact editorial statement / section thesis slide (supports keyword highlight)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    is_deep = style == "deep"

    bg = (
        xml_gradient_fill([(0, "081430", None), (55, "0C204C", None), (100, "122F6B", None)], 135.0)
        if is_deep
        else LIGHT_PAGE_BG
    )
    kicker_col = "93B4E8" if is_deep else BW["link"]
    muted_col = "C8DCFA" if is_deep else BW["muted"]
    line_col = "FFFFFF" if is_deep else BW["line"]
    line_alpha = 18 if is_deep else 100
    base_title_col = "FFFFFF" if is_deep else BW["ink"]
    hi_col = "60A5FA" if is_deep else BW["primary"]

    kicker = slide.get("kicker", "")
    title = str(slide.get("title", "")).strip()
    highlight = str(slide.get("highlight", "")).strip()
    subtitle = str(slide.get("subtitle") or slide.get("lead", "")).strip()

    if kicker:
        shapes.append(
            xml_textbox(seq.next(), "页眉标签", kicker, (0.75, 0.60, 8.5, 0.32), font_name=font, font_size_pt=12.0, color_hex=kicker_col, bold=True, char_spacing=80, anchor="ctr")
        )
    shapes.append(
        xml_textbox(seq.next(), "页码", f"{slide_no:02d} / {total:02d}", (11.45, 0.60, 1.13, 0.32), font_name=font, font_size_pt=11.0, color_hex=muted_col, align="r", anchor="ctr")
    )
    shapes.append(
        xml_shape(seq.next(), "顶部结构线", (0.75, 1.04, 11.83, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(line_col, line_alpha))
    )

    lines = title.split("\n")
    title_pt = 46.0 if len(lines) == 1 and len(title) <= 16 else (40.0 if len(lines) <= 2 else 34.0)
    para_runs: List[List[Dict[str, object]]] = []
    for ln in lines:
        if highlight and highlight in ln:
            parts = ln.split(highlight)
            row_r: List[Dict[str, object]] = []
            for p_i, seg in enumerate(parts):
                if seg:
                    row_r.append({"text": seg, "size_pt": title_pt, "color_hex": base_title_col, "bold": True, "char_spacing": 20})
                if p_i < len(parts) - 1:
                    row_r.append({"text": highlight, "size_pt": title_pt, "color_hex": hi_col, "bold": True, "char_spacing": 20})
            para_runs.append(row_r)
        else:
            para_runs.append([{"text": ln, "size_pt": title_pt, "color_hex": base_title_col, "bold": True, "char_spacing": 20}])

    title_h = 1.05 if len(lines) == 1 else (1.95 if len(lines) == 2 else 2.65)
    title_y = 2.25 if len(lines) <= 2 else 1.85
    shapes.append(
        xml_rich_textbox(seq.next(), "核心观点", para_runs, (0.95, title_y, 11.20, title_h), default_font=font, align="l", line_spacing_pct=124000, anchor="t", spc_aft_pt=6.0)
    )

    if subtitle:
        sub_y = title_y + title_h + 0.30
        shapes.append(
            xml_textbox(seq.next(), "观点阐释", subtitle, (0.95, sub_y, 9.80, 1.15), font_name=font, font_size_pt=17.0, color_hex=muted_col, line_spacing_pct=145000, anchor="t")
        )

    shapes.append(
        xml_shape(seq.next(), "底部结构线", (0.75, 6.26, 11.83, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(line_col, line_alpha))
    )
    add_footer_note(shapes, seq, slide, font, dark=is_deep)
    return bg, shapes


def build_split_statement(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Guizang S03 inspired card-free 2-column Swiss editorial split (left thesis + right numbered lines)."""
    seq = ShapeSeq()
    shapes: List[str] = []

    kicker = slide.get("kicker", "")
    if kicker:
        shapes.append(
            xml_textbox(seq.next(), "页眉标签", kicker, (0.75, 0.60, 8.5, 0.32), font_name=font, font_size_pt=12.0, color_hex=BW["link"], bold=True, char_spacing=80, anchor="ctr")
        )
    shapes.append(
        xml_textbox(seq.next(), "页码", f"{slide_no:02d} / {total:02d}", (11.45, 0.60, 1.13, 0.32), font_name=font, font_size_pt=11.0, color_hex=BW["muted"], align="r", anchor="ctr")
    )
    shapes.append(
        xml_shape(seq.next(), "顶部结构线", (0.75, 1.04, 11.83, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["line"]))
    )

    # Left column: strong thesis anchored with generous whitespace
    left_kicker = str(slide.get("left_kicker") or slide.get("left_eyebrow", "")).strip()
    left_stmt = str(slide.get("left_statement", slide.get("title", ""))).strip()
    left_note = str(slide.get("left_note", "")).strip()
    y_left = 1.48
    if left_kicker:
        shapes.append(
            xml_textbox(seq.next(), "左栏眉标", left_kicker, (0.75, y_left, 4.95, 0.30), font_name=font, font_size_pt=11.5, color_hex=BW["link"], bold=True, char_spacing=60, anchor="ctr")
        )
        y_left += 0.44
    stmt_pt = 30.0 if len(left_stmt) <= 22 else 25.0
    shapes.append(
        xml_textbox(seq.next(), "左栏主观点", left_stmt, (0.75, y_left, 4.95, 2.35), font_name=font, font_size_pt=stmt_pt, color_hex=BW["ink"], bold=True, line_spacing_pct=128000, anchor="t")
    )
    if left_note:
        shapes.append(
            xml_textbox(seq.next(), "左栏说明", left_note, (0.75, 4.75, 4.95, 1.45), font_name=font, font_size_pt=13.5, color_hex=BW["muted"], line_spacing_pct=142000, anchor="t")
        )

    # Vertical Swiss hairline divider
    shapes.append(
        xml_shape(seq.next(), "纵向分割线", (6.12, 1.38, 0.012, 5.05), prst="rect", radius_in=None, fill_xml=xml_solid_fill("C6DCFA"))
    )

    # Right column: 2-4 card-free numbered rows separated by razor-thin rules
    items = slide.get("items", [])
    n = max(1, len(items))
    y_start = 1.42
    total_h = 5.05
    row_h = total_h / n
    for idx, it in enumerate(items, start=1):
        ry = y_start + (idx - 1) * row_h
        if idx > 1:
            shapes.append(
                xml_shape(seq.next(), f"右栏横线-{idx}", (6.52, ry - 0.08, 5.96, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["line"]))
            )
        no_str = str(it.get("no", f"{idx:02d}"))
        shapes.append(
            xml_textbox(seq.next(), f"右栏编号-{idx}", f"{no_str} /", (6.52, ry + 0.08, 0.72, 0.36), font_name=font, font_size_pt=15.0, color_hex=BW["link"], bold=True, anchor="t")
        )
        shapes.append(
            xml_textbox(seq.next(), f"右栏标题-{idx}", str(it.get("title", "")), (7.30, ry + 0.06, 5.18, 0.38), font_name=font, font_size_pt=16.5, color_hex=BW["ink"], bold=True, anchor="t")
        )
        shapes.append(
            xml_textbox(seq.next(), f"右栏正文-{idx}", str(it.get("body", "")), (7.30, ry + 0.48, 5.18, max(0.45, row_h - 0.64)), font_name=font, font_size_pt=12.5, color_hex=BW["muted"], line_spacing_pct=136000, anchor="t")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_metric_ledger(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Guizang S20 inspired card-free vertical metric ledger (3-6 hairline-separated rows)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    rows = slide.get("rows", [])
    n = max(1, len(rows))
    y_start = top + 0.14
    avail_h = 6.50 - y_start
    row_h = avail_h / n
    if row_h < 0.72:
        raise ValueError(
            f"Slide {slide_no} (metric-ledger): {n} rows leave only {row_h:.2f}\" per row (<0.72\"). "
            "Reduce rows to <=5 or omit slide lead."
        )

    # Top accent rule framing the ledger
    shapes.append(
        xml_shape(seq.next(), "账单顶线", (0.75, y_start - 0.04, 11.83, 0.02), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["border_accent"]))
    )

    val_pt = 26.0 if n >= 5 else 30.0
    unit_pt = 13.0 if n >= 5 else 14.5
    for idx, row in enumerate(rows, start=1):
        ry = y_start + (idx - 1) * row_h
        if idx > 1:
            shapes.append(
                xml_shape(seq.next(), f"账单横线-{idx}", (0.75, ry, 11.83, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["line"]))
            )
        # Left: metric name + optional description
        desc = str(row.get("desc", "")).strip()
        if desc:
            shapes.append(
                xml_textbox(seq.next(), f"账单指标-{idx}", str(row.get("label", "")), (0.75, ry + row_h * 0.14, 5.55, 0.34), font_name=font, font_size_pt=15.0, color_hex=BW["ink"], bold=True, anchor="ctr")
            )
            shapes.append(
                xml_textbox(seq.next(), f"账单口径-{idx}", desc, (0.75, ry + row_h * 0.52, 5.55, max(0.28, row_h * 0.40)), font_name=font, font_size_pt=11.5, color_hex=BW["muted"], anchor="t")
            )
        else:
            shapes.append(
                xml_textbox(seq.next(), f"账单指标-{idx}", str(row.get("label", "")), (0.75, ry + 0.08, 5.55, row_h - 0.16), font_name=font, font_size_pt=16.0, color_hex=BW["ink"], bold=True, anchor="ctr")
            )

        # Middle: rich-text figure + unit (right-aligned)
        val_s = str(row.get("value", "")).strip()
        unit_s = str(row.get("unit", "")).strip()
        runs: List[Dict[str, object]] = [{"text": val_s, "size_pt": val_pt, "color_hex": BW["link"], "bold": True}]
        if unit_s:
            runs.append({"text": format_unit_text(unit_s), "size_pt": unit_pt, "color_hex": BW["ink"], "bold": True})
        shapes.append(
            xml_rich_textbox(seq.next(), f"账单数值-{idx}", [runs], (6.45, ry + 0.06, 3.55, row_h - 0.12), default_font=font, align="r", anchor="ctr")
        )

        # Right: semantic delta/status pill
        delta_s = str(row.get("delta", "")).strip()
        if delta_s:
            b_bg, b_fg, b_ln = SEMANTIC_BADGES.get(row.get("tone", "blue"), SEMANTIC_BADGES["blue"])
            bw = max(1.15, min(2.25, len(delta_s) * 0.13 + 0.46))
            shapes.append(
                xml_pill_badge(seq.next(), f"账单状态-{idx}", delta_s, (12.58 - bw, ry + (row_h - 0.30) / 2.0, bw, 0.30), b_bg, b_fg, b_ln, font_name=font, font_size_pt=10.5)
            )

    # Bottom hairline closing the ledger
    shapes.append(
        xml_shape(seq.next(), "账单底线", (0.75, y_start + avail_h, 11.83, 0.014), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["border_accent"]))
    )
    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_bento_grid(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Apple Bento Grid inspired asymmetric Blue-White data showcase (satin porcelain + 1 vibrant focal blue card + deep-ink anchor bar)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    grid_y = top + 0.06
    banner = slide.get("banner")
    has_banner = isinstance(banner, dict) and bool(str(banner.get("text", "")).strip())
    max_y = 6.56 if slide.get("footer") else 6.84
    grid_h = (max_y - grid_y - 0.98) if has_banner else (max_y - grid_y)
    if grid_h < 3.20:
        raise ValueError(f"Slide {slide_no} (bento-grid): insufficient vertical space ({grid_h:.2f}\"); omit lead or banner.")

    # 1. Left Hero Thesis Card (38% width)
    thesis = slide.get("thesis", {})
    lw = 4.35
    shapes.append(
        xml_shape(
            seq.next(),
            "Bento主卡",
            (0.75, grid_y, lw, grid_h),
            prst="roundRect",
            radius_in=0.22,
            fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
            line_xml=xml_line(BW["border_soft"], 1.1),
            effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5),
        )
    )
    t_eyebrow = str(thesis.get("eyebrow", "")).strip()
    t_cur_y = grid_y + 0.28
    if t_eyebrow:
        shapes.append(
            xml_textbox(seq.next(), "主卡眉标", t_eyebrow, (1.03, t_cur_y, lw - 0.56, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["link"], bold=True, char_spacing=80, anchor="ctr")
        )
        t_cur_y += 0.40
    t_title = str(thesis.get("title", "")).strip()
    t_muted = str(thesis.get("muted_line", "")).strip()
    para_runs: List[List[Dict[str, object]]] = []
    for ln in [x for x in t_title.split("\n") if x.strip()]:
        para_runs.append([{"text": ln, "size_pt": 26.0, "color_hex": BW["ink"], "bold": True}])
    if t_muted:
        para_runs.append([{"text": t_muted, "size_pt": 24.0, "color_hex": BW["muted"], "bold": True}])
    if para_runs:
        shapes.append(
            xml_rich_textbox(seq.next(), "主卡宣言", para_runs, (1.03, t_cur_y, lw - 0.56, 2.05), default_font=font, align="l", line_spacing_pct=124000, anchor="t", spc_aft_pt=4.0)
        )
    t_note = str(thesis.get("note", "")).strip()
    if t_note:
        shapes.append(
            xml_textbox(seq.next(), "主卡说明", t_note, (1.03, grid_y + grid_h - 0.86, lw - 0.56, 0.64), font_name=font, font_size_pt=11.5, color_hex=BW["muted"], line_spacing_pct=136000, anchor="b")
        )

    # 2. Middle Stacked Metric Cards (28% width, 1-3 stacked)
    cards = slide.get("cards", [])
    mx = 0.75 + lw + 0.22
    mw = 3.35
    n_cards = max(1, len(cards))
    c_gap = 0.20
    ch = (grid_h - c_gap * (n_cards - 1)) / n_cards
    for idx, cd in enumerate(cards, start=1):
        cy = grid_y + (idx - 1) * (ch + c_gap)
        shapes.append(
            xml_shape(
                seq.next(),
                f"Bento指标卡-{idx}",
                (mx, cy, mw, ch),
                prst="roundRect",
                radius_in=0.20,
                fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                line_xml=xml_line(BW["border_soft"], 1.1),
                effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5),
            )
        )
        c_val = str(cd.get("value", "")).strip()
        c_unit = str(cd.get("unit", "")).strip()
        c_lbl = str(cd.get("label", "")).strip()
        c_note = str(cd.get("note", "")).strip()
        pct = cd.get("pct")
        has_pct = isinstance(pct, (int, float)) and 0 <= pct <= 100
        if ch < 1.56 and c_note and has_pct:
            raise ValueError(
                f"Slide {slide_no} (bento-grid): 3 stacked cards leave {ch:.2f}\" per card, insufficient for both 'note' and 'pct' bar. "
                "Use <=2 cards or omit 'note' / 'pct'."
            )
        val_h = 0.44 if ch < 1.50 else 0.58
        lbl_y = cy + (0.56 if ch < 1.50 else 0.78)
        c_runs: List[Dict[str, object]] = [{"text": c_val, "size_pt": 32.0 if n_cards <= 2 else 22.0, "color_hex": BW["link"], "bold": True}]
        if c_unit:
            c_runs.append({"text": format_unit_text(c_unit), "size_pt": 14.5 if n_cards <= 2 else 12.0, "color_hex": BW["ink"], "bold": True})
        shapes.append(
            xml_rich_textbox(seq.next(), f"指标数值-{idx}", [c_runs], (mx + 0.24, cy + 0.12, mw - 0.48, val_h), default_font=font, align="l", anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"指标名称-{idx}", c_lbl, (mx + 0.24, lbl_y, mw - 0.48, 0.28), font_name=font, font_size_pt=12.5 if ch < 1.50 else 13.0, color_hex=BW["ink"], bold=True, anchor="ctr")
        )
        if c_note:
            note_y = lbl_y + 0.30
            shapes.append(
                xml_textbox(seq.next(), f"指标说明-{idx}", c_note, (mx + 0.24, note_y, mw - 0.48, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], anchor="ctr")
            )
        if has_pct:
            bar_w = mw - 0.48
            bar_y = cy + ch - 0.24
            fill_col = {"success": "146A45", "warning": "D97706", "blue": BW["primary"]}.get(cd.get("tone", "blue"), BW["primary"])
            shapes.append(xml_shape(seq.next(), f"进度轨-{idx}", (mx + 0.24, bar_y, bar_w, 0.08), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill("DCE8FA")))
            if float(pct) > 0:
                shapes.append(xml_shape(seq.next(), f"进度条-{idx}", (mx + 0.24, bar_y, bar_w * (float(pct) / 100.0), 0.08), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(fill_col)))

    # 3. Right Focal High-Saturation Blue Gradient Hero Card (32% width)
    hero = slide.get("hero", {})
    rx = mx + mw + 0.22
    rw = 12.58 - rx
    shapes.append(
        xml_shape(
            seq.next(),
            "Bento焦点卡",
            (rx, grid_y, rw, grid_h),
            prst="roundRect",
            radius_in=0.22,
            fill_xml=xml_gradient_fill([(0, "092B7A", None), (52, "1248B8", None), (100, "1D5ED6", None)], 135.0),
            line_xml=xml_line("60A5FA", 1.0, alpha_pct=55),
            effect_xml=xml_blue_shadow("1D6EF5", 20, 16, 4.5),
        )
    )
    h_badge = str(hero.get("badge", "")).strip()
    if h_badge:
        bw = max(1.20, min(rw - 0.60, len(h_badge) * 0.14 + 0.50))
        shapes.append(
            xml_pill_badge(seq.next(), "焦点标签", h_badge, (rx + (rw - bw) / 2.0, grid_y + 0.34, bw, 0.32), "0F2A52", "FFFFFF", "93C5FD", font_name=font, font_size_pt=10.5)
        )
    h_val = str(hero.get("value", "")).strip()
    h_unit = str(hero.get("unit", "")).strip()
    h_pt = 64.0 if len(h_val) <= 4 else 52.0
    h_runs: List[Dict[str, object]] = [{"text": h_val, "size_pt": h_pt, "color_hex": "FFFFFF", "bold": True, "char_spacing": -60}]
    if h_unit:
        h_runs.append({"text": format_unit_text(h_unit), "size_pt": round(h_pt * 0.42, 1), "color_hex": "E6F0FF", "bold": True})
    shapes.append(
        xml_rich_textbox(seq.next(), "焦点大数字", [h_runs], (rx + 0.24, grid_y + 1.02, rw - 0.48, 1.25), default_font=font, align="ctr", anchor="ctr")
    )
    h_lbl = str(hero.get("label", "")).strip()
    if h_lbl:
        shapes.append(
            xml_textbox(seq.next(), "焦点标题", h_lbl, (rx + 0.24, grid_y + 2.38, rw - 0.48, 0.44), font_name=font, font_size_pt=17.5, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr")
        )
    h_sub = str(hero.get("note", "")).strip()
    if h_sub:
        shapes.append(
            xml_textbox(seq.next(), "焦点说明", h_sub, (rx + 0.28, grid_y + 2.88, rw - 0.56, 0.72), font_name=font, font_size_pt=12.0, color_hex="E6F0FF", align="ctr", line_spacing_pct=138000, anchor="t")
        )

    # 4. Optional Bottom Soft Ice-Blue Conclusion Strip (keeps sole high-saturation focal on right royal-blue card)
    if has_banner:
        by = grid_y + grid_h + 0.22
        bh = 0.76
        shapes.append(
            xml_shape(
                seq.next(),
                "底部结论条",
                (0.75, by, 11.83, bh),
                prst="roundRect",
                radius_in=0.16,
                fill_xml=xml_solid_fill(BW["tint"]),
                line_xml=xml_line("B8D4FA", 1.05),
                effect_xml=xml_blue_shadow("1D6EF5", 7, 12, 3.0),
            )
        )
        b_text = str(banner.get("text", "")).strip()
        b_hi = str(banner.get("highlight", "")).strip()
        b_runs: List[Dict[str, object]] = []
        if b_hi and b_hi in b_text:
            parts = b_text.split(b_hi)
            for p_i, seg in enumerate(parts):
                if seg:
                    b_runs.append({"text": seg, "size_pt": 14.5, "color_hex": BW["ink"], "bold": True})
                if p_i < len(parts) - 1:
                    b_runs.append({"text": b_hi, "size_pt": 14.5, "color_hex": BW["link"], "bold": True})
        else:
            b_runs.append({"text": b_text, "size_pt": 14.5, "color_hex": BW["ink"], "bold": True})
        shapes.append(
            xml_rich_textbox(seq.next(), "底部结论文本", [b_runs], (1.05, by + 0.10, 11.23, bh - 0.20), default_font=font, align="l", anchor="ctr")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_contrast_split(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Light Blue-White Before/After high-contrast comparison (Keynote dramatic figure split, pure Light Blue-White palette)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    py = top + 0.10
    ph = (6.52 if slide.get("footer") else 6.80) - py
    if ph < 3.60:
        raise ValueError(f"Slide {slide_no} (contrast-split): insufficient vertical height ({ph:.2f}\"); omit lead or footer.")
    pw = 5.54
    left_x = 0.75
    right_x = 7.04
    fn_esc = esc_attr(font)

    before = slide.get("before", {})
    after = slide.get("after", {})

    # Left panel: muted cool slate-white porcelain (intentionally lower chroma)
    shapes.append(
        xml_shape(
            seq.next(),
            "对比左卡",
            (left_x, py, pw, ph),
            prst="roundRect",
            radius_in=0.22,
            fill_xml=xml_gradient_fill([(0, "FAFBFD", None), (60, "F2F5FA", None), (100, "E9EEF6", None)], 165.0),
            line_xml=xml_line("CBD7E8", 1.1),
            effect_xml=xml_blue_shadow("1D6EF5", 6, 12, 3.0),
        )
    )
    b_tag = str(before.get("tag", "改造前")).strip()
    bw_l = measure_pill_width_in(b_tag, 11.0, 1.15, pw - 0.68)
    shapes.append(xml_pill_badge(seq.next(), "左卡标签", b_tag, (left_x + 0.34, py + 0.30, bw_l, 0.32), "E6ECF5", "4A6288", "C6D3E5", font_name=font, font_size_pt=11.0))

    b_val = str(before.get("value", "")).strip()
    b_unit = str(before.get("unit", "")).strip()
    b_runs: List[Dict[str, object]] = [{"text": b_val, "size_pt": 64.0 if len(b_val) <= 4 else 52.0, "color_hex": "4A6288", "bold": True}]
    if b_unit:
        b_runs.append({"text": format_unit_text(b_unit), "size_pt": 24.0, "color_hex": "435B82", "bold": True})
    shapes.append(xml_rich_textbox(seq.next(), "左卡大数字", [b_runs], (left_x + 0.34, py + 0.82, pw - 0.68, 1.25), default_font=font, align="l", anchor="ctr"))

    b_sub = str(before.get("subtitle", "")).strip()
    if b_sub:
        shapes.append(xml_textbox(seq.next(), "左卡副标题", b_sub, (left_x + 0.34, py + 2.12, pw - 0.68, 0.38), font_name=font, font_size_pt=15.0, color_hex="3B5B8F", bold=True, anchor="ctr"))
    shapes.append(xml_shape(seq.next(), "左卡分割线", (left_x + 0.34, py + 2.62, pw - 0.68, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill("D2DDEC")))

    b_pts = before.get("points", [])
    b_body = "\n".join(f"• {p}" for p in b_pts)
    shapes.append(xml_textbox(seq.next(), "左卡要点", b_body, (left_x + 0.34, py + 2.82, pw - 0.68, ph - 3.04), font_name=font, font_size_pt=13.5, color_hex="4A6288", line_spacing_pct=158000, anchor="t"))

    # Center vertical hairline + crisp circular transition badge
    shapes.append(xml_shape(seq.next(), "对比中线", (6.66, py + 0.32, 0.012, ph - 0.64), prst="rect", radius_in=None, fill_xml=xml_solid_fill("B8D4FA")))
    shapes.append(
        xml_shape(
            seq.next(),
            "演进箭头徽章",
            (6.42, py + ph / 2.0 - 0.24, 0.48, 0.48),
            prst="ellipse",
            radius_in=None,
            fill_xml=xml_gradient_fill([(0, "1D6EF5", None), (100, "1554B0", None)], 135.0),
            line_xml=xml_line("FFFFFF", 2.0),
            effect_xml=xml_blue_shadow("1D6EF5", 16, 10, 3.0),
            tx_body_xml=(
                f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
                f'<a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="zh-CN" altLang="en-US" sz="1600" b="1" dirty="0">'
                f'<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
                f'<a:latin typeface="{esc_attr(resolve_latin_font(font))}"/><a:ea typeface="{fn_esc}"/><a:cs typeface="{esc_attr(resolve_latin_font(font))}"/>'
                f'</a:rPr><a:t>→</a:t></a:r></a:p></p:txBody>'
            ),
        )
    )

    # Right panel: luminous continuous Light-Blue satin highlight card
    shapes.append(
        xml_shape(
            seq.next(),
            "对比右卡",
            (right_x, py, pw, ph),
            prst="roundRect",
            radius_in=0.22,
            fill_xml=xml_gradient_fill([(0, "CBE2FF", None), (20, "DFEEFF", None), (55, "F0F6FF", None), (100, "FFFFFF", None)], 180.0),
            line_xml=xml_line("95C0FA", 1.25),
            effect_xml=xml_blue_shadow("1D6EF5", 13, 16, 4.0),
        )
    )
    a_tag = str(after.get("tag", "改造后")).strip()
    a_delta = str(after.get("delta", "")).strip()
    avail_pill_w = pw - 0.68
    if a_delta:
        bw_r = measure_pill_width_in(a_tag, 11.0, 1.15, avail_pill_w * 0.55)
        dw = measure_pill_width_in(a_delta, 10.5, 1.15, avail_pill_w - bw_r - 0.18)
    else:
        bw_r = measure_pill_width_in(a_tag, 11.0, 1.15, avail_pill_w)
        dw = 0.0
    shapes.append(xml_pill_badge(seq.next(), "右卡标签", a_tag, (right_x + 0.34, py + 0.30, bw_r, 0.32), "FFFFFF", BW["link"], "A5C7FA", font_name=font, font_size_pt=11.0))

    if a_delta:
        d_bg, d_fg, d_ln = SEMANTIC_BADGES.get(after.get("tone", "success"), SEMANTIC_BADGES["success"])
        shapes.append(xml_pill_badge(seq.next(), "右卡增幅", a_delta, (right_x + pw - 0.34 - dw, py + 0.30, dw, 0.32), d_bg, d_fg, d_ln, font_name=font, font_size_pt=10.5))

    a_val = str(after.get("value", "")).strip()
    a_unit = str(after.get("unit", "")).strip()
    a_runs: List[Dict[str, object]] = [{"text": a_val, "size_pt": 64.0 if len(a_val) <= 4 else 52.0, "color_hex": BW["link"], "bold": True}]
    if a_unit:
        a_runs.append({"text": format_unit_text(a_unit), "size_pt": 24.0, "color_hex": BW["ink"], "bold": True})
    shapes.append(xml_rich_textbox(seq.next(), "右卡大数字", [a_runs], (right_x + 0.34, py + 0.82, pw - 0.68, 1.25), default_font=font, align="l", anchor="ctr"))

    a_sub = str(after.get("subtitle", "")).strip()
    if a_sub:
        shapes.append(xml_textbox(seq.next(), "右卡副标题", a_sub, (right_x + 0.34, py + 2.12, pw - 0.68, 0.38), font_name=font, font_size_pt=15.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    shapes.append(xml_shape(seq.next(), "右卡分割线", (right_x + 0.34, py + 2.62, pw - 0.68, 0.014), prst="rect", radius_in=None, fill_xml=xml_solid_fill("B8D4FA")))

    a_pts = after.get("points", [])
    a_body = "\n".join(f"• {p}" for p in a_pts)
    shapes.append(xml_textbox(seq.next(), "右卡要点", a_body, (right_x + 0.34, py + 2.82, pw - 0.68, ph - 3.04), font_name=font, font_size_pt=13.5, color_hex=BW["ink"], line_spacing_pct=158000, anchor="t"))

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_apple_section_divider(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Apple Keynote inspired minimalist light blue-white section divider (>=60% negative space)."""
    seq = ShapeSeq()
    shapes: List[str] = []

    num = str(slide.get("number", f"{slide_no:02d}")).strip()
    title = str(slide.get("title", "")).strip()
    subtitle = str(slide.get("subtitle", "")).strip()

    shapes.append(
        xml_textbox(seq.next(), "页码", f"{slide_no:02d} / {total:02d}", (11.45, 0.60, 1.13, 0.32), font_name=font, font_size_pt=11.0, color_hex=BW["muted"], align="r", anchor="ctr")
    )
    # 110pt primary blue number passes WCAG >= 3.0 on light blue-white canvas
    shapes.append(
        xml_textbox(seq.next(), "章节编号", num, (1.05, 1.58, 3.60, 1.65), font_name=font, font_size_pt=110.0, color_hex=BW["primary"], bold=True, anchor="ctr")
    )
    shapes.append(
        xml_textbox(seq.next(), "章节主标题", title, (1.05, 3.38, 7.60, 0.95), font_name=font, font_size_pt=42.0, color_hex=BW["ink"], bold=True, line_spacing_pct=118000, anchor="t")
    )
    if subtitle:
        shapes.append(
            xml_textbox(seq.next(), "章节副标题", subtitle, (1.05, 4.46, 7.40, 0.65), font_name=font, font_size_pt=16.5, color_hex=BW["muted"], line_spacing_pct=140000, anchor="t")
        )

    # Optional dynamic chapter progress indicator (omitted unless step & total_steps provided)
    step = slide.get("step")
    total_steps = slide.get("total_steps")
    if isinstance(step, int) and isinstance(total_steps, int) and 1 <= step <= total_steps <= 8:
        seg_gap = 0.14
        bar_total_w = min(4.20, total_steps * 0.95)
        seg_w = (bar_total_w - seg_gap * (total_steps - 1)) / total_steps
        for i in range(1, total_steps + 1):
            sx = 1.05 + (i - 1) * (seg_w + seg_gap)
            col = BW["primary"] if i == step else "D0E2FA"
            shapes.append(xml_shape(seq.next(), f"章节进度-{i}", (sx, 5.62, seg_w, 0.08), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(col)))

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_apple_bar_chart(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Apple Keynote inspired open-canvas horizontal bar comparison (math-true proportional widths, single royal-blue focal bar)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    bars = slide.get("bars", [])
    n = len(bars)
    max_val = max(float(b["numeric"]) for b in bars)

    y_start = top + 0.36
    avail_h = (6.46 if slide.get("footer") else 6.76) - y_start
    row_h = avail_h / n
    bar_h = min(0.34, max(0.24, row_h * 0.36))

    # 18% label / 64% bar / 18% value across 11.83"
    lbl_x, lbl_w = 0.75, 2.05
    bar_x, bar_w = 2.98, 7.35
    val_x, val_w = 10.50, 2.08

    for idx, b in enumerate(bars, start=1):
        cy = y_start + (idx - 1) * row_h + row_h / 2.0
        is_hi = bool(b.get("highlight"))
        lbl_col = BW["link"] if is_hi else BW["ink"]
        val_col = BW["link"] if is_hi else BW["muted"]
        shapes.append(
            xml_textbox(seq.next(), f"柱图标签-{idx}", str(b.get("label", "")), (lbl_x, cy - 0.22, lbl_w, 0.44), font_name=font, font_size_pt=14.5, color_hex=lbl_col, bold=True, anchor="ctr")
        )
        # Subtle track + strictly proportional bar (0 draws no fill; no artificial min-width distortion)
        shapes.append(
            xml_shape(seq.next(), f"柱图轨道-{idx}", (bar_x, cy - bar_h / 2.0, bar_w, bar_h), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("E4EEFC"))
        )
        num_v = float(b["numeric"])
        if num_v > 0:
            fw = bar_w * (num_v / max_val)
            fill_xml = (
                xml_gradient_fill([(0, "092B7A", None), (52, "1248B8", None), (100, "1D5ED6", None)], 0.0)
                if is_hi
                else xml_solid_fill("B2C6E0")
            )
            eff_xml = xml_blue_shadow("1D6EF5", 14, 12, 3.0) if is_hi else ""
            shapes.append(
                xml_shape(seq.next(), f"柱图条-{idx}", (bar_x, cy - bar_h / 2.0, fw, bar_h), prst="roundRect", radius_in=0.06, fill_xml=fill_xml, effect_xml=eff_xml)
            )
        shapes.append(
            xml_textbox(seq.next(), f"柱图数值-{idx}", str(b.get("value", num_v)), (val_x, cy - 0.24, val_w, 0.48), font_name=font, font_size_pt=18.0 if is_hi else 16.0, color_hex=val_col, bold=True, align="l", anchor="ctr")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_apple_bento_6(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """True 6-block pure Light Blue-White Bento grid (30% thesis + 40% 2x2 metrics + 30% math-true vertical trend card)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    gy = top + 0.10
    gh = (6.52 if slide.get("footer") else 6.80) - gy
    gap = 0.22
    usable_w = 11.83 - 2 * gap  # 11.39"
    lw = round(usable_w * 0.30, 3)  # 3.417"
    mw = round(usable_w * 0.40, 3)  # 4.556"
    rw = round(usable_w - lw - mw, 3)  # 3.417"
    lx = 0.75
    mx = lx + lw + gap
    rx = mx + mw + gap

    # Block 1: Left 30% Thesis Card (folds conclusion cleanly inside)
    thesis = slide.get("thesis", {})
    shapes.append(
        xml_shape(seq.next(), "六格宣言卡", (lx, gy, lw, gh), prst="roundRect", radius_in=0.22, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5))
    )
    t_title = str(thesis.get("title", "")).strip()
    t_muted = str(thesis.get("muted_line", "")).strip()
    p_runs: List[List[Dict[str, object]]] = []
    for ln in [x for x in t_title.split("\n") if x.strip()]:
        p_runs.append([{"text": ln, "size_pt": 25.0, "color_hex": BW["ink"], "bold": True}])
    if t_muted:
        p_runs.append([{"text": t_muted, "size_pt": 23.0, "color_hex": BW["muted"], "bold": True}])
    if p_runs:
        shapes.append(
            xml_rich_textbox(seq.next(), "宣言正文", p_runs, (lx + 0.28, gy + 0.34, lw - 0.56, 2.35), default_font=font, align="l", line_spacing_pct=124000, anchor="t", spc_aft_pt=4.0)
        )
    t_note = str(thesis.get("note", "")).strip()
    if t_note:
        shapes.append(
            xml_shape(seq.next(), "宣言分割线", (lx + 0.28, gy + gh - 1.24, lw - 0.56, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["line"]))
        )
        shapes.append(
            xml_textbox(seq.next(), "宣言结论", t_note, (lx + 0.28, gy + gh - 1.10, lw - 0.56, 0.86), font_name=font, font_size_pt=12.0, color_hex=BW["muted"], line_spacing_pct=140000, anchor="t")
        )

    # Blocks 2-5: Middle 40% 2x2 Metric Tiles (1 figure + <=8-char label per tile, pure blue-white)
    metrics = slide.get("metrics", [])
    tile_w = (mw - gap) / 2.0
    tile_h = (gh - gap) / 2.0
    for idx, m in enumerate(metrics, start=1):
        r, c = divmod(idx - 1, 2)
        tx = mx + c * (tile_w + gap)
        ty = gy + r * (tile_h + gap)
        shapes.append(
            xml_shape(seq.next(), f"六格指标卡-{idx}", (tx, ty, tile_w, tile_h), prst="roundRect", radius_in=0.20, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5))
        )
        m_val = str(m.get("value", "")).strip()
        m_unit = str(m.get("unit", "")).strip()
        runs: List[Dict[str, object]] = [{"text": m_val, "size_pt": 30.0, "color_hex": BW["link"], "bold": True}]
        if m_unit:
            runs.append({"text": format_unit_text(m_unit), "size_pt": 13.5, "color_hex": BW["ink"], "bold": True})
        shapes.append(
            xml_rich_textbox(seq.next(), f"六格数值-{idx}", [runs], (tx + 0.22, ty + 0.36, tile_w - 0.44, 0.72), default_font=font, align="l", anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"六格名称-{idx}", str(m.get("label", "")), (tx + 0.22, ty + tile_h - 0.66, tile_w - 0.44, 0.40), font_name=font, font_size_pt=13.5, color_hex=BW["ink"], bold=True, anchor="ctr")
        )

    # Block 6: Right 30% Vertical Growth Trend Card (strict math ratio, solid #1554B0 peak bar)
    trend = slide.get("trend", {})
    shapes.append(
        xml_shape(seq.next(), "六格趋势卡", (rx, gy, rw, gh), prst="roundRect", radius_in=0.22, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5))
    )
    shapes.append(
        xml_textbox(seq.next(), "趋势标题", str(trend.get("title", "阶段趋势")), (rx + 0.26, gy + 0.28, rw - 1.35, 0.32), font_name=font, font_size_pt=13.0, color_hex=BW["ink"], bold=True, anchor="ctr")
    )
    t_badge = str(trend.get("badge", "")).strip()
    if t_badge:
        shapes.append(
            xml_textbox(seq.next(), "趋势倍数", t_badge, (rx + rw - 1.15, gy + 0.26, 0.90, 0.36), font_name=font, font_size_pt=16.0, color_hex=BW["link"], bold=True, align="r", anchor="ctr")
        )
    t_bars = trend.get("bars", [])
    tb_n = len(t_bars)
    tb_max = max(float(tb["numeric"]) for tb in t_bars)
    chart_x = rx + 0.28
    chart_w = rw - 0.56
    chart_bottom = gy + gh - 0.62
    chart_max_h = gh - 1.82
    tb_gap = 0.16
    tb_w = (chart_w - tb_gap * (tb_n - 1)) / tb_n
    for bi, tb in enumerate(t_bars, start=1):
        bx = chart_x + (bi - 1) * (tb_w + tb_gap)
        v = float(tb["numeric"])
        bh = chart_max_h * (v / tb_max) if v > 0 else 0.0
        is_peak = v == tb_max
        if bh > 0:
            col = BW["link"] if is_peak else "C0D8FA"
            shapes.append(
                xml_shape(seq.next(), f"趋势竖柱-{bi}", (bx, chart_bottom - bh, tb_w, bh), prst="roundRect", radius_in=0.07, fill_xml=xml_solid_fill(col))
            )
        shapes.append(
            xml_textbox(seq.next(), f"趋势柱值-{bi}", str(tb.get("value", v)), (bx - 0.06, chart_bottom - bh - 0.32, tb_w + 0.12, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["link"] if is_peak else BW["muted"], bold=True, align="ctr", anchor="b")
        )
        shapes.append(
            xml_textbox(seq.next(), f"趋势柱标-{bi}", str(tb.get("label", "")), (bx - 0.06, chart_bottom + 0.10, tb_w + 0.12, 0.30), font_name=font, font_size_pt=11.0, color_hex=BW["ink"] if is_peak else BW["muted"], bold=is_peak, align="ctr", anchor="t")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_apple_feature_open(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Apple Keynote inspired open 3-column feature layout (no boxes/badges/dividers, >=45% whitespace)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    feats = slide.get("features", [])
    n = len(feats)
    gap = 0.44
    cw = (11.83 - gap * (n - 1)) / n
    y0 = top + 0.72

    for idx, f in enumerate(feats, start=1):
        cx = 0.75 + (idx - 1) * (cw + gap)
        val = str(f.get("value", "")).strip()
        unit = str(f.get("unit", "")).strip()
        runs: List[Dict[str, object]] = [{"text": val, "size_pt": 44.0, "color_hex": BW["link"], "bold": True}]
        if unit:
            runs.append({"text": format_unit_text(unit), "size_pt": 20.0, "color_hex": BW["ink"], "bold": True})
        shapes.append(
            xml_rich_textbox(seq.next(), f"能力指标-{idx}", [runs], (cx, y0, cw, 0.88), default_font=font, align="l", anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"能力标题-{idx}", str(f.get("title", "")), (cx, y0 + 1.06, cw, 0.44), font_name=font, font_size_pt=19.0, color_hex=BW["ink"], bold=True, anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"能力说明-{idx}", str(f.get("desc", "")), (cx, y0 + 1.62, cw, 1.35), font_name=font, font_size_pt=13.5, color_hex=BW["muted"], line_spacing_pct=148000, anchor="t")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_apple_spec_compare(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Apple Specs Comparison: left 35% selection thesis + right 65% aligned multi-dimension spec columns (only recommended tinted)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    gy = top + 0.14
    gh = (6.52 if slide.get("footer") else 6.80) - gy
    col_gap = 0.28
    usable_w = 11.83 - col_gap
    lw = round(usable_w * 0.35, 3)
    rw = round(usable_w - lw, 3)
    lx = 0.75
    rx = lx + lw + col_gap

    # Left 35% executive selection thesis (open typography, no heavy box)
    l_title = str(slide.get("thesis_title", "")).strip()
    l_body = str(slide.get("thesis_body", "")).strip()
    shapes.append(
        xml_textbox(seq.next(), "选型主结论", l_title, (lx, gy + 0.55, lw, 1.55), font_name=font, font_size_pt=26.0, color_hex=BW["ink"], bold=True, line_spacing_pct=128000, anchor="t")
    )
    if l_body:
        shapes.append(
            xml_textbox(seq.next(), "选型理由", l_body, (lx, gy + 2.26, lw, 1.80), font_name=font, font_size_pt=13.5, color_hex=BW["muted"], line_spacing_pct=146000, anchor="t")
        )

    # Right 65% aligned spec columns
    dims = slide.get("dimensions", [])
    opts = slide.get("options", [])
    n_opt = len(opts)
    opt_gap = 0.16
    ow = (rw - opt_gap * (n_opt - 1)) / n_opt
    n_dim = len(dims)
    head_h = 1.42
    row_h = (gh - head_h - 0.16) / n_dim
    if row_h < 0.68:
        raise ValueError(
            f"Slide {slide_no} (apple-spec-compare): {n_dim} dimensions leave only {row_h:.2f}\" per row (<0.68\"). "
            "Reduce dimensions to <=4 or omit slide lead."
        )

    for oi, opt in enumerate(opts, start=1):
        ox = rx + (oi - 1) * (ow + opt_gap)
        is_rec = bool(opt.get("recommended"))
        fill_xml = (
            xml_gradient_fill([(0, "D6E8FF", None), (35, "EEF6FF", None), (100, "FFFFFF", None)], 180.0)
            if is_rec
            else xml_gradient_fill(SATIN_CARD_STOPS, 165.0)
        )
        ln_xml = xml_line("8CB9FA", 1.3) if is_rec else xml_line(BW["border_soft"], 1.05)
        eff_xml = xml_blue_shadow("1D6EF5", 12, 14, 3.5) if is_rec else xml_blue_shadow("1D6EF5", 7, 12, 3.0)
        shapes.append(
            xml_shape(seq.next(), f"规格列-{oi}", (ox, gy, ow, gh), prst="roundRect", radius_in=0.20, fill_xml=fill_xml, line_xml=ln_xml, effect_xml=eff_xml)
        )
        name_txt = str(opt.get("name", ""))
        if is_rec:
            name_txt = f"{name_txt} · 推荐"
        # Use #1E447A on #D6E8FF light-blue top (WCAG >= 5.5:1)
        shapes.append(
            xml_textbox(seq.next(), f"方案名-{oi}", name_txt, (ox + 0.22, gy + 0.24, ow - 0.44, 0.34), font_name=font, font_size_pt=13.0, color_hex=BW["sky_sub"] if is_rec else BW["muted"], bold=True, anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"方案主值-{oi}", str(opt.get("hero_value", "")), (ox + 0.22, gy + 0.64, ow - 0.44, 0.68), font_name=font, font_size_pt=30.0, color_hex=BW["link"] if is_rec else "4A6288", bold=True, anchor="ctr")
        )
        specs = opt.get("specs", [])
        for di, (d_name, s_val) in enumerate(zip(dims, specs), start=1):
            ry = gy + head_h + (di - 1) * row_h
            shapes.append(
                xml_shape(seq.next(), f"规格线-{oi}-{di}", (ox + 0.22, ry, ow - 0.44, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill("C6DCFA" if is_rec else BW["line"]))
            )
            shapes.append(
                xml_textbox(seq.next(), f"规格维-{oi}-{di}", str(d_name), (ox + 0.22, ry + 0.08, ow - 0.44, 0.24), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], anchor="ctr")
            )
            shapes.append(
                xml_textbox(seq.next(), f"规格值-{oi}-{di}", str(s_val), (ox + 0.22, ry + 0.32, ow - 0.44, max(0.32, row_h - 0.38)), font_name=font, font_size_pt=12.5, color_hex=BW["ink"] if is_rec else BW["muted"], bold=is_rec, anchor="t")
            )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_apple_stage_roadmap(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Asymmetric 3-stage narrative roadmap (active stage gets 40% width + royal-blue gradient; others 30% satin porcelain)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    stages = slide.get("stages", [])
    gy = top + 0.16
    gh = (6.50 if slide.get("footer") else 6.78) - gy
    gap = 0.24
    usable_w = 11.83 - 2 * gap  # 11.35"
    has_active = any(st.get("active") for st in stages)
    widths = [
        round(usable_w * (0.40 if st.get("active") else 0.30), 3) if has_active else round(usable_w / 3.0, 3)
        for st in stages
    ]

    cur_x = 0.75
    for idx, (st, sw) in enumerate(zip(stages, widths), start=1):
        is_act = bool(st.get("active"))
        is_done = str(st.get("status", "")).lower() == "done"
        if is_act:
            fill_xml = xml_gradient_fill([(0, "092B7A", None), (52, "1248B8", None), (100, "1D5ED6", None)], 135.0)
            ln_xml = xml_line("60A5FA", 1.0, alpha_pct=50)
            eff_xml = xml_blue_shadow("1D6EF5", 20, 16, 4.5)
            status_col, title_col, item_col, line_col, line_alpha = "F0F6FF", "FFFFFF", "F0F6FF", "FFFFFF", 24
        else:
            fill_xml = xml_gradient_fill(SATIN_CARD_STOPS, 165.0)
            ln_xml = xml_line(BW["border_soft"], 1.1)
            eff_xml = xml_blue_shadow("1D6EF5", 8, 12, 3.0)
            status_col = BW["link"] if is_done else BW["muted"]
            title_col, item_col, line_col, line_alpha = BW["ink"], BW["ink"] if is_done else BW["muted"], BW["line"], 100

        shapes.append(
            xml_shape(seq.next(), f"阶段卡-{idx}", (cur_x, gy, sw, gh), prst="roundRect", radius_in=0.22, fill_xml=fill_xml, line_xml=ln_xml, effect_xml=eff_xml)
        )
        prefix = "●  " if is_act else ("✓  " if is_done else "○  ")
        phase_lbl = f"{prefix}{str(st.get('phase', '')).strip()}"
        shapes.append(
            xml_textbox(seq.next(), f"阶段状态-{idx}", phase_lbl, (cur_x + 0.30, gy + 0.34, sw - 0.60, 0.34), font_name=font, font_size_pt=12.0, color_hex=status_col, bold=True, anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"阶段名称-{idx}", str(st.get("title", "")), (cur_x + 0.30, gy + 0.80, sw - 0.60, 0.56), font_name=font, font_size_pt=22.0 if is_act else 19.0, color_hex=title_col, bold=True, anchor="ctr")
        )
        delivs = st.get("deliverables", [])
        d_start = gy + 1.68
        d_step = (gh - 1.98) / max(1, len(delivs))
        for di, d_txt in enumerate(delivs, start=1):
            dy = d_start + (di - 1) * d_step
            shapes.append(
                xml_shape(seq.next(), f"交付线-{idx}-{di}", (cur_x + 0.30, dy, sw - 0.60, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(line_col, line_alpha))
            )
            shapes.append(
                xml_textbox(seq.next(), f"交付项-{idx}-{di}", str(d_txt), (cur_x + 0.30, dy + 0.16, sw - 0.60, max(0.48, d_step - 0.24)), font_name=font, font_size_pt=14.5 if is_act else 13.5, color_hex=item_col, bold=is_act, line_spacing_pct=140000, anchor="t")
            )
        cur_x += sw + gap

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_waterfall(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Light Blue-White growth/profit bridge waterfall chart (strict running-sum math, dashed connectors, royal-blue final total)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    steps = slide.get("steps", [])
    n = len(steps)

    # Compute exact [y0, y1] cumulative intervals in data units
    intervals: List[Tuple[float, float, str]] = []
    running = 0.0
    for idx, st in enumerate(steps):
        kind = str(st.get("kind", "pos")).lower()
        v = float(st["numeric"])
        if kind == "total":
            if idx == 0:
                running = v
            intervals.append((0.0, running, "total_start" if idx == 0 else "total_end"))
        elif kind == "pos":
            nxt = running + v
            intervals.append((running, nxt, "pos"))
            running = nxt
        else:
            nxt = running - abs(v)
            intervals.append((nxt, running, "neg"))
            running = nxt

    data_min = min(0.0, min(a for a, _, _ in intervals))
    data_max = max(max(b for _, b, _ in intervals), 1e-6)
    span = (data_max - data_min) * 1.14  # 14% headroom for top value labels

    chart_top = top + 0.42
    chart_bottom = (6.02 if slide.get("footer") else 6.26)
    chart_h = chart_bottom - chart_top

    def val_to_y(val: float) -> float:
        return chart_bottom - ((val - data_min) / span) * chart_h

    zero_y = val_to_y(0.0)
    # Crisp horizontal baseline
    shapes.append(
        xml_shape(seq.next(), "瀑布基线", (0.75, zero_y, 11.83, 0.015), prst="rect", radius_in=None, fill_xml=xml_solid_fill("CBD8EA"))
    )

    slot_w = 11.83 / n
    bar_w = min(1.28, slot_w * 0.56)

    for idx, (st, (lo, hi, role)) in enumerate(zip(steps, intervals), start=1):
        cx = 0.75 + (idx - 1) * slot_w + (slot_w - bar_w) / 2.0
        y_hi = val_to_y(hi)
        y_lo = val_to_y(lo)
        bh = max(0.04, y_lo - y_hi)

        if role == "total_end":
            fill_xml = xml_gradient_fill([(0, "092B7A", None), (52, "1248B8", None), (100, "1D5ED6", None)], 135.0)
            eff_xml = xml_blue_shadow("1D6EF5", 16, 12, 3.5)
            val_col = BW["link"]
        elif role == "total_start":
            fill_xml = xml_solid_fill("B2C6E0")
            eff_xml = ""
            val_col = BW["muted"]
        elif role == "pos":
            fill_xml = xml_solid_fill("2563EB")
            eff_xml = xml_blue_shadow("1D6EF5", 9, 10, 2.5)
            val_col = BW["link"]
        else:
            fill_xml = xml_solid_fill("C8434E")
            eff_xml = ""
            val_col = "B42335"

        bar_r = min(0.06, bh * 0.22)
        shapes.append(
            xml_shape(seq.next(), f"瀑布柱-{idx}", (cx, y_hi, bar_w, bh), prst="roundRect", radius_in=bar_r, fill_xml=fill_xml, effect_xml=eff_xml)
        )
        # Value label right above bar top
        shapes.append(
            xml_textbox(seq.next(), f"瀑布数值-{idx}", str(st.get("value", st["numeric"])), (cx - 0.18, y_hi - 0.34, bar_w + 0.36, 0.30), font_name=font, font_size_pt=13.5 if role == "total_end" else 12.5, color_hex=val_col, bold=True, align="ctr", anchor="b")
        )
        # Category label below baseline
        shapes.append(
            xml_textbox(seq.next(), f"瀑布标签-{idx}", str(st.get("label", "")), (cx - 0.22, chart_bottom + 0.10, bar_w + 0.44, 0.44), font_name=font, font_size_pt=12.0, color_hex=BW["ink"] if role.startswith("total") else BW["muted"], bold=role == "total_end", align="ctr", anchor="t")
        )
        # Crisp horizontal connector from this bar's ending level to next bar (visible even in thumbnails)
        if idx < n:
            end_level = lo if role == "neg" else hi
            conn_y = val_to_y(end_level)
            next_cx = 0.75 + idx * slot_w + (slot_w - bar_w) / 2.0
            conn_w = max(0.05, next_cx - (cx + bar_w))
            shapes.append(
                xml_shape(seq.next(), f"瀑布连线-{idx}", (cx + bar_w, conn_y, conn_w, 0.018), prst="rect", radius_in=None, fill_xml=xml_solid_fill("90B6F0"))
            )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_funnel(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Light Blue-White conversion funnel (math-true centered bars, clean outside labels + optional right insight card)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    stages = slide.get("stages", [])
    n = len(stages)
    v_top = float(stages[0]["numeric"])
    insight = slide.get("insight")
    has_insight = isinstance(insight, dict) and bool(str(insight.get("value", "")).strip() or insight.get("points"))

    y_start = top + 0.26
    y_end = 6.46 if slide.get("footer") else 6.76
    avail_h = y_end - y_start
    row_h = avail_h / n
    bar_h = min(0.54, max(0.32, row_h * 0.56))

    # Left label | centered funnel bar | right value col | rate col (independently aligned!)
    if has_insight:
        lbl_x, lbl_w = 0.75, 1.75
        bar_area_x, bar_area_w = 2.62, 4.02
        val_x, val_w = 6.76, 1.06
        rate_x, rate_w = 7.86, 1.08
        ins_x, ins_w = 9.20, 3.38
    else:
        lbl_x, lbl_w = 0.75, 2.25
        bar_area_x, bar_area_w = 3.16, 6.20
        val_x, val_w = 9.52, 1.48
        rate_x, rate_w = 11.08, 1.50
        ins_x, ins_w = 0.0, 0.0

    # Progressive royal-to-sky blue ramp (top deepest, bottom softest)
    ramp = ["0D3896", "1554B0", "1D6EF5", "4A90F7", "7BB2FA", "A5CBFC"]

    for idx, st in enumerate(stages, start=1):
        cy = y_start + (idx - 1) * row_h + row_h / 2.0
        v = float(st["numeric"])
        ratio = (v / v_top) if v_top > 0 else 0.0
        bw = bar_area_w * ratio
        bx = bar_area_x + (bar_area_w - bw) / 2.0
        col = ramp[min(idx - 1, len(ramp) - 1)]

        shapes.append(
            xml_textbox(seq.next(), f"漏斗阶段-{idx}", str(st.get("label", "")), (lbl_x, cy - 0.22, lbl_w, 0.44), font_name=font, font_size_pt=13.5, color_hex=BW["ink"], bold=True, align="r", anchor="ctr")
        )
        # Subtle full-width guide track
        shapes.append(
            xml_shape(seq.next(), f"漏斗轨-{idx}", (bar_area_x, cy - bar_h / 2.0, bar_area_w, bar_h), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill("E8F1FD"))
        )
        if bw > 0:
            shapes.append(
                xml_shape(seq.next(), f"漏斗条-{idx}", (bx, cy - bar_h / 2.0, bw, bar_h), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(col), effect_xml=xml_blue_shadow("1D6EF5", 8, 10, 2.5) if idx == 1 else "")
            )
        val_str = str(st.get("value", v))
        rate_str = str(st.get("rate", f"{ratio * 100:.1f}%")).strip()
        shapes.append(
            xml_textbox(seq.next(), f"漏斗数值-{idx}", val_str, (val_x, cy - 0.22, val_w, 0.44), font_name=font, font_size_pt=15.0, color_hex=BW["ink"], bold=True, align="r", anchor="ctr")
        )
        if rate_str:
            shapes.append(
                xml_textbox(seq.next(), f"漏斗转化-{idx}", rate_str, (rate_x, cy - 0.22, rate_w, 0.44), font_name=font, font_size_pt=12.0, color_hex=BW["link"], bold=False, align="r", anchor="ctr")
            )

    if has_insight:
        shapes.append(
            xml_shape(seq.next(), "漏斗洞察卡", (ins_x, y_start, ins_w, avail_h), prst="roundRect", radius_in=0.22, fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0), line_xml=xml_line(BW["border_soft"], 1.1), effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5))
        )
        cur_y = y_start + 0.30
        i_eyebrow = str(insight.get("eyebrow", "全链路总转化")).strip()
        shapes.append(
            xml_textbox(seq.next(), "洞察眉标", i_eyebrow, (ins_x + 0.28, cur_y, ins_w - 0.56, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["link"], bold=True, anchor="ctr")
        )
        cur_y += 0.38
        i_val = str(insight.get("value", "")).strip()
        if i_val:
            shapes.append(
                xml_textbox(seq.next(), "总转化率", i_val, (ins_x + 0.28, cur_y, ins_w - 0.56, 0.78), font_name=font, font_size_pt=38.0, color_hex=BW["link"], bold=True, anchor="ctr")
            )
            cur_y += 0.90
        i_lbl = str(insight.get("label", "")).strip()
        if i_lbl:
            shapes.append(
                xml_textbox(seq.next(), "洞察副标", i_lbl, (ins_x + 0.28, cur_y, ins_w - 0.56, 0.34), font_name=font, font_size_pt=12.5, color_hex=BW["ink"], bold=True, anchor="ctr")
            )
            cur_y += 0.44
        shapes.append(
            xml_shape(seq.next(), "洞察分割线", (ins_x + 0.28, cur_y, ins_w - 0.56, 0.012), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["line"]))
        )
        pts = insight.get("points", [])
        if pts:
            body = "\n".join(f"• {p}" for p in pts)
            shapes.append(
                xml_textbox(seq.next(), "洞察要点", body, (ins_x + 0.28, cur_y + 0.18, ins_w - 0.56, max(0.80, (y_start + avail_h) - cur_y - 0.34)), font_name=font, font_size_pt=12.0, color_hex=BW["muted"], line_spacing_pct=148000, anchor="t")
            )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_quadrant(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Light Blue-White 2x2 strategic quadrant matrix (clean crosshair axes, optional single highlighted quadrant)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    y_axis = str(slide.get("y_axis", "战略价值 ↑")).strip()
    x_axis = str(slide.get("x_axis", "落地成熟度 →")).strip()
    quads = slide.get("quadrants", [])  # order: [top-left, top-right, bottom-left, bottom-right]

    gx = 1.62
    gw = 12.58 - gx  # 10.96"
    gy = top + 0.14
    y_end = (6.16 if slide.get("footer") else 6.40)
    gh = y_end - gy
    gap = 0.24
    qw = (gw - gap) / 2.0
    qh = (gh - gap) / 2.0

    # Clean y-axis label (keep text and arrow cleanly stacked on separate lines without awkward mid-word wrap)
    y_clean = y_axis.replace(" ↑", " \n↑") if "\n" not in y_axis and " ↑" in y_axis else (y_axis.replace("↑", "\n↑") if "\n" not in y_axis and "↑" in y_axis else y_axis)
    shapes.append(
        xml_textbox(seq.next(), "纵轴标签", y_clean, (0.72, gy + gh / 2.0 - 0.45, 0.84, 0.90), font_name=font, font_size_pt=10.5, color_hex=BW["link"], bold=True, align="ctr", line_spacing_pct=125000, anchor="ctr")
    )
    shapes.append(
        xml_textbox(seq.next(), "横轴标签", x_axis, (gx, y_end + 0.08, gw, 0.30), font_name=font, font_size_pt=11.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr")
    )

    # Clear crosshair axis lines through center gap
    mid_x = gx + qw + gap / 2.0
    mid_y = gy + qh + gap / 2.0
    shapes.append(xml_shape(seq.next(), "象限纵轴", (mid_x, gy, 0.018, gh), prst="rect", radius_in=None, fill_xml=xml_solid_fill("93B8F2")))
    shapes.append(xml_shape(seq.next(), "象限横轴", (gx, mid_y, gw, 0.018), prst="rect", radius_in=None, fill_xml=xml_solid_fill("93B8F2")))

    for idx, q in enumerate(quads, start=1):
        r, c = divmod(idx - 1, 2)
        qx = gx + c * (qw + gap)
        qy = gy + r * (qh + gap)
        is_hi = bool(q.get("highlight"))
        fill_xml = (
            xml_gradient_fill([(0, "CDE2FF", None), (38, "E8F2FF", None), (100, "FFFFFF", None)], 150.0)
            if is_hi
            else xml_gradient_fill(SATIN_CARD_STOPS, 165.0)
        )
        ln_xml = xml_line("6AA2F8", 1.45) if is_hi else xml_line("DBE7F7", 0.9)
        eff_xml = xml_blue_shadow("1D6EF5", 13, 15, 3.5) if is_hi else xml_blue_shadow("1D6EF5", 4, 8, 2.0)

        shapes.append(
            xml_shape(seq.next(), f"象限卡-{idx}", (qx, qy, qw, qh), prst="roundRect", radius_in=0.18, fill_xml=fill_xml, line_xml=ln_xml, effect_xml=eff_xml)
        )
        tag = str(q.get("tag", "")).strip()
        tag_reserve = 0.0
        if tag:
            tw = measure_pill_width_in(tag, 10.0, 0.95, qw * 0.42, pad_in=0.30)
            tag_reserve = tw + 0.14
            t_bg = BW["link"] if is_hi else BW["tint"]
            t_fg = "FFFFFF" if is_hi else BW["muted"]
            t_ln = BW["link"] if is_hi else "CFE0F7"
            shapes.append(
                xml_pill_badge(seq.next(), f"象限策略-{idx}", tag, (qx + qw - 0.24 - tw, qy + 0.20, tw, 0.28), t_bg, t_fg, t_ln, font_name=font, font_size_pt=10.0)
            )
        shapes.append(
            xml_textbox(seq.next(), f"象限标题-{idx}", str(q.get("title", "")), (qx + 0.26, qy + 0.18, qw - 0.52 - tag_reserve, 0.34), font_name=font, font_size_pt=14.5, color_hex=BW["sky_sub"] if is_hi else BW["ink"], bold=True, anchor="ctr")
        )
        items = q.get("items", [])
        body = "\n".join(f"• {it}" for it in items)
        shapes.append(
            xml_textbox(seq.next(), f"象限条目-{idx}", body, (qx + 0.26, qy + 0.62, qw - 0.52, max(0.70, qh - 0.78)), font_name=font, font_size_pt=12.5, color_hex=BW["ink"] if is_hi else BW["muted"], line_spacing_pct=144000, anchor="t")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_bullet(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Open Light Blue-White target-achievement bullet chart (qualitative bands + actual bar + crisp vertical target marker)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    rows = slide.get("rows", [])
    n = len(rows)

    # Top compact legend explaining actual bar vs target line
    leg_y = top + 0.06
    shapes.append(xml_shape(seq.next(), "图例实际块", (0.75, leg_y + 0.08, 0.28, 0.12), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(BW["link"])))
    shapes.append(xml_textbox(seq.next(), "图例实际字", "实际达成", (1.10, leg_y, 1.10, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], anchor="ctr"))
    shapes.append(xml_shape(seq.next(), "图例目标线", (2.30, leg_y + 0.02, 0.045, 0.24), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["ink"])))
    shapes.append(xml_textbox(seq.next(), "图例目标字", "目标基准线", (2.42, leg_y, 1.35, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], anchor="ctr"))

    y_start = leg_y + 0.44
    y_end = 6.46 if slide.get("footer") else 6.76
    row_h = (y_end - y_start) / n

    lbl_x, lbl_w = 0.75, 2.45
    bar_x, bar_w = 3.38, 6.42
    val_x, val_w = 10.02, 2.56
    track_h = min(0.42, row_h * 0.44)
    actual_h = track_h * 0.56

    for idx, row in enumerate(rows, start=1):
        cy = y_start + (idx - 1) * row_h + row_h / 2.0
        act = float(row["actual"])
        tgt = float(row["target"])
        scale_max = float(row.get("scale_max") or max(act, tgt) * 1.18)
        scale_max = max(scale_max, max(act, tgt), 1e-6)
        pct_ach = (act / tgt) * 100.0
        met = act >= tgt

        # Left label + target caption
        shapes.append(
            xml_textbox(seq.next(), f"子弹指标-{idx}", str(row.get("label", "")), (lbl_x, cy - 0.26, lbl_w, 0.30), font_name=font, font_size_pt=14.0, color_hex=BW["ink"], bold=True, anchor="ctr")
        )
        t_cap = str(row.get("target_text", f"目标 {tgt:g}"))
        shapes.append(
            xml_textbox(seq.next(), f"子弹目标-{idx}", t_cap, (lbl_x, cy + 0.04, lbl_w, 0.24), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], anchor="ctr")
        )

        # Qualitative range track (100% scale + 80%-target inner band)
        shapes.append(
            xml_shape(seq.next(), f"子弹全轨-{idx}", (bar_x, cy - track_h / 2.0, bar_w, track_h), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill("E8F1FD"))
        )
        band_w = bar_w * min(1.0, (tgt * 0.80) / scale_max)
        if band_w > 0:
            shapes.append(
                xml_shape(seq.next(), f"子弹区间-{idx}", (bar_x, cy - track_h / 2.0, band_w, track_h), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill("D3E4FA"))
            )
        # Actual bar (strictly proportional)
        aw = bar_w * min(1.0, act / scale_max)
        if aw > 0:
            fill_xml = (
                xml_gradient_fill([(0, "092B7A", None), (52, "1248B8", None), (100, "1D5ED6", None)], 0.0)
                if met
                else xml_solid_fill("5B9BF8")
            )
            shapes.append(
                xml_shape(seq.next(), f"子弹实际-{idx}", (bar_x, cy - actual_h / 2.0, aw, actual_h), prst="roundRect", radius_in=0.04, fill_xml=fill_xml)
            )
        # Vertical target marker line
        tx = bar_x + bar_w * min(1.0, tgt / scale_max)
        shapes.append(
            xml_shape(seq.next(), f"子弹标线-{idx}", (tx - 0.022, cy - track_h / 2.0 - 0.07, 0.044, track_h + 0.14), prst="rect", radius_in=None, fill_xml=xml_solid_fill(BW["ink"]))
        )

        # Right readout: achievement % + actual value
        a_txt = str(row.get("actual_text", f"{act:g}"))
        shapes.append(
            xml_textbox(seq.next(), f"子弹达成-{idx}", f"{pct_ach:.0f}%", (val_x, cy - 0.24, 1.05, 0.48), font_name=font, font_size_pt=18.0, color_hex=BW["link"] if met else BW["muted"], bold=True, align="r", anchor="ctr")
        )
        shapes.append(
            xml_textbox(seq.next(), f"子弹实值-{idx}", a_txt, (val_x + 1.15, cy - 0.24, val_w - 1.15, 0.48), font_name=font, font_size_pt=12.5, color_hex=BW["ink"], bold=False, align="r", anchor="ctr")
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_stacked_bar(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Open Light Blue-White 100% stacked horizontal bar chart (strictly sums to 100%, 2-4 blue tonal series)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total, draw_divider=False)

    series = slide.get("series", [])
    rows = slide.get("rows", [])
    n = len(rows)

    # Tonal blue palette with guaranteed WCAG >= 4.5:1 label text color per stop
    palette = [
        ("0D3896", "FFFFFF"),  # Deep royal blue -> white text
        ("1D6EF5", "FFFFFF"),  # Primary blue -> white text
        ("6AA7FA", "0F2A52"),  # Soft sky blue -> ink text
        ("C8E0FD", "0F2A52"),  # Pale ice blue -> ink text
    ]

    # Top horizontal legend
    leg_y = top + 0.08
    cur_lx = 0.75
    for si, s_name in enumerate(series):
        s_col, _ = palette[si % len(palette)]
        shapes.append(xml_shape(seq.next(), f"堆叠图例色-{si+1}", (cur_lx, leg_y + 0.07, 0.22, 0.14), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(s_col)))
        sw = max(0.85, measure_text_width_in(str(s_name), 11.0) + 0.18)
        shapes.append(xml_textbox(seq.next(), f"堆叠图例字-{si+1}", str(s_name), (cur_lx + 0.28, leg_y, sw, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
        cur_lx += 0.28 + sw + 0.28

    y_start = leg_y + 0.48
    y_end = 6.46 if slide.get("footer") else 6.76
    row_h = (y_end - y_start) / n
    bar_h = min(0.50, max(0.32, row_h * 0.48))

    lbl_x, lbl_w = 0.75, 2.15
    bar_x, bar_w = 3.08, 9.50
    seg_gap = 0.03

    for ri, row in enumerate(rows, start=1):
        cy = y_start + (ri - 1) * row_h + row_h / 2.0
        shapes.append(
            xml_textbox(seq.next(), f"堆叠行标-{ri}", str(row.get("label", "")), (lbl_x, cy - 0.22, lbl_w, 0.44), font_name=font, font_size_pt=14.0, color_hex=BW["ink"], bold=True, align="l", anchor="ctr")
        )
        vals = [float(x) for x in row.get("values", [])]
        non_zero = sum(1 for x in vals if x > 0)
        eff_w = bar_w - seg_gap * max(0, non_zero - 1)
        sx = bar_x
        for si, pct in enumerate(vals):
            if pct <= 0:
                continue
            sw = eff_w * (pct / 100.0)
            s_col, t_col = palette[si % len(palette)]
            shapes.append(
                xml_shape(seq.next(), f"堆叠段-{ri}-{si+1}", (sx, cy - bar_h / 2.0, sw, bar_h), prst="roundRect", radius_in=min(0.06, sw * 0.20), fill_xml=xml_solid_fill(s_col))
            )
            if pct >= 10.0 and sw >= 0.75:
                lbl_s = f"{pct:.0f}%" if abs(pct - round(pct)) < 0.05 else f"{pct:.1f}%"
                shapes.append(
                    xml_textbox(seq.next(), f"堆叠值-{ri}-{si+1}", lbl_s, (sx + 0.04, cy - 0.20, sw - 0.08, 0.40), font_name=font, font_size_pt=12.5, color_hex=t_col, bold=True, align="ctr", anchor="ctr")
                )
            sx += sw + seg_gap

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_deck(
    spec: Dict[str, Any],
    base_dir: Path,
    output_path: Path,
    force_text_mode: bool = False,
    default_slide_type: Optional[str] = None,
) -> Dict[str, Any]:
    slides_spec = spec.get("slides", [])
    if not slides_spec:
        raise ValueError("Spec must contain at least one slide in 'slides'")

    deck_style = validate_enum(spec.get("style", "light"), VALID_STYLES, "style")
    deck_theme = spec.get("theme", "golden-photo")
    deck_body_font = spec.get("font", spec.get("body_font", DEFAULT_FONT))
    deck_latin_font = spec.get("latin_font", DEFAULT_LATIN_FONT if deck_body_font == DEFAULT_FONT else deck_body_font)
    deck_title_font = spec.get("title_font", deck_body_font)
    jpeg_quality = int(spec.get("jpeg_quality", 90))
    bg_size = tuple(spec.get("background_size", [1920, 1080]))

    media_files: Dict[str, bytes] = {}
    media_counter = 0

    def add_media(ext: str, data: bytes) -> str:
        nonlocal media_counter
        media_counter += 1
        fname = f"image{media_counter}.{ext}"
        media_files[f"ppt/media/{fname}"] = data
        return fname

    slide_xmls: List[str] = []
    slide_rels_xmls: List[str] = []
    details: List[Dict[str, Any]] = []
    total = len(slides_spec)

    prev_latin = set_active_latin_font(deck_latin_font)
    for idx, s in enumerate(slides_spec, start=1):
        if "type" in s:
            stype = s["type"]
        elif default_slide_type is not None:
            stype = default_slide_type
        elif any(k in s for k in ("background", "calligraphy_image", "layout", "inline_text", "scrim")):
            stype = "closing-quote"
        else:
            stype = "kpi-cards"

        validate_slide_capacity(idx, stype, s)
        req_style = validate_enum(s.get("style", deck_style), VALID_STYLES, f"slides[{idx}].style")
        eff_style = (
            "light"
            if (
                stype in (
                    "compare-columns", "role-matrix", "split-statement", "metric-ledger",
                    "bento-grid", "contrast-split",
                    "apple-section-divider", "apple-bar-chart", "apple-bento-6",
                    "apple-feature-open", "apple-spec-compare", "apple-stage-roadmap",
                    "waterfall", "funnel", "quadrant", "bullet", "stacked-bar",
                )
                or stype in EXT_BUILDERS
            )
            else req_style
        )
        font = s.get("font", s.get("body_font", deck_body_font))
        rels = [("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml")]
        extra_meta: Dict[str, Any] = {}
        if req_style != eff_style:
            extra_meta["style_note"] = f"{stype} uses light palette per DESIGN.md"

        anim_ids: List[int] = []
        anim_effect = "fade"
        if stype == "cover":
            bg_xml, shapes, rels, cover_meta = build_cover(s, eff_style, font, base_dir, jpeg_quality, bg_size, add_media)
            extra_meta.update(cover_meta)
        elif stype == "agenda":
            bg_xml, shapes = build_agenda(s, eff_style, font, idx, total)
        elif stype == "kpi-cards":
            bg_xml, shapes = build_kpi_cards(s, eff_style, font, idx, total)
        elif stype == "compare-columns":
            bg_xml, shapes = build_compare_columns(s, eff_style, font, idx, total)
        elif stype == "role-matrix":
            bg_xml, shapes = build_role_matrix(s, eff_style, font, idx, total)
        elif stype == "timeline":
            bg_xml, shapes = build_timeline(s, eff_style, font, idx, total)
        elif stype == "summary":
            bg_xml, shapes = build_summary(s, eff_style, font)
        elif stype == "hero-metric":
            bg_xml, shapes = build_hero_metric(s, eff_style, font, idx, total)
        elif stype == "statement":
            bg_xml, shapes = build_statement(s, eff_style, font, idx, total)
        elif stype == "split-statement":
            bg_xml, shapes = build_split_statement(s, eff_style, font, idx, total)
        elif stype == "metric-ledger":
            bg_xml, shapes = build_metric_ledger(s, eff_style, font, idx, total)
        elif stype == "bento-grid":
            bg_xml, shapes = build_bento_grid(s, eff_style, font, idx, total)
        elif stype == "contrast-split":
            bg_xml, shapes = build_contrast_split(s, eff_style, font, idx, total)
        elif stype == "apple-section-divider":
            bg_xml, shapes = build_apple_section_divider(s, eff_style, font, idx, total)
        elif stype == "apple-bar-chart":
            bg_xml, shapes = build_apple_bar_chart(s, eff_style, font, idx, total)
        elif stype == "apple-bento-6":
            bg_xml, shapes = build_apple_bento_6(s, eff_style, font, idx, total)
        elif stype == "apple-feature-open":
            bg_xml, shapes = build_apple_feature_open(s, eff_style, font, idx, total)
        elif stype == "apple-spec-compare":
            bg_xml, shapes = build_apple_spec_compare(s, eff_style, font, idx, total)
        elif stype == "apple-stage-roadmap":
            bg_xml, shapes = build_apple_stage_roadmap(s, eff_style, font, idx, total)
        elif stype == "waterfall":
            bg_xml, shapes = build_waterfall(s, eff_style, font, idx, total)
        elif stype == "funnel":
            bg_xml, shapes = build_funnel(s, eff_style, font, idx, total)
        elif stype == "quadrant":
            bg_xml, shapes = build_quadrant(s, eff_style, font, idx, total)
        elif stype == "bullet":
            bg_xml, shapes = build_bullet(s, eff_style, font, idx, total)
        elif stype == "stacked-bar":
            bg_xml, shapes = build_stacked_bar(s, eff_style, font, idx, total)
        elif stype in EXT_BUILDERS:
            bg_xml = xml_gradient_fill([(0, "F8FBFF", 100), (100, "EEF4FD", 100)], 270)
            shapes, anim_ids, anim_effect = EXT_BUILDERS[stype](ShapeSeq(), s, idx, total, font)
        elif stype == "closing-quote":
            bg_xml, shapes, rels, extra_meta = build_closing_quote(
                s, base_dir, deck_theme, deck_title_font, deck_body_font, jpeg_quality, bg_size, force_text_mode, add_media
            )
        else:
            raise ValueError(f"Unsupported slide type: {stype!r}")

        trans_kind = s.get("transition", spec.get("transition", "fade" if stype in ("cover", "apple-section-divider", "closing-quote") else "fade"))
        trans_xml = xml_transition(trans_kind) if s.get("animate", spec.get("animate", True)) else ""
        timing_xml = xml_timing_stagger(anim_ids, effect=anim_effect) if (anim_ids and s.get("animate", spec.get("animate", True))) else ""
        slide_xmls.append(wrap_slide_xml(bg_xml, shapes, transition_xml=trans_xml, timing_xml=timing_xml))
        rel_items = "".join(f'<Relationship Id="{rid}" Type="{rtype}" Target="{target}"/>' for rid, rtype, target in rels)
        slide_rels_xmls.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rel_items}</Relationships>'
        )
        details.append({"slide": idx, "type": stype, "style": eff_style, "title": s.get("title", ""), **extra_meta})

    try:
        write_ooxml_package(
            output_path,
            slide_xmls,
            slide_rels_xmls,
            media_files,
            spec.get("deck_title", "Kitt PPT Design"),
            default_font=deck_body_font,
            latin_font=deck_latin_font,
        )
    finally:
        set_active_latin_font(prev_latin)
    return {"output": str(output_path), "slides": total, "file_bytes": output_path.stat().st_size, "details": details}


def main(default_slide_type: Optional[str] = None) -> int:
    parser = argparse.ArgumentParser(description="Build 16:9 Blue-White + Closing-Quote PPTX (stdlib + Pillow only).")
    parser.add_argument("spec", type=Path, help="Input JSON spec path")
    parser.add_argument("output", type=Path, help="Output PPTX path")
    parser.add_argument("--text-only", action="store_true", help="Force editable text instead of calligraphy PNGs")
    parser.add_argument("--emit-both", type=Path, default=None, help="Also emit editable-text fallback PPTX")
    args = parser.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    base_dir = args.spec.parent.resolve()
    outputs = [build_deck(spec, base_dir, args.output, force_text_mode=args.text_only, default_slide_type=default_slide_type)]
    if args.emit_both is not None:
        outputs.append(build_deck(spec, base_dir, args.emit_both, force_text_mode=True, default_slide_type=default_slide_type))
    print(json.dumps({"builds": outputs}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
