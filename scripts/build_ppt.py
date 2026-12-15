#!/usr/bin/env python3
"""All-in-one 16:9 OOXML PPTX builder (stdlib + Pillow only) for kitt-ppt-design v3.0.

Unifies:
  1. Blue-White dual-style presentation slides (`light` / `deep`, strictly isolated):
     - cover, agenda, kpi-cards, compare-columns, role-matrix, timeline, summary
  2. Cinematic closing-quote slides (`closing-quote`):
     - left-stack, right-stack, left-tall, hybrid-inline, bottom-band
     - Optical calligraphy alignment, auto WCAG gradient scrim, and `--emit-both` text fallback.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ooxml_core import (
    DEFAULT_FONT,
    SLIDE_H_IN,
    SLIDE_W_IN,
    hex_to_rgb,
    measure_region_contrast,
    parse_hex,
    prepare_background_jpeg,
    prepare_calligraphy_png,
    wrap_slide_xml,
    write_ooxml_package,
    xml_blue_shadow,
    xml_gradient_fill,
    xml_line,
    xml_picture,
    xml_pill_badge,
    xml_shape,
    xml_solid_fill,
    xml_textbox,
)

# ---------------------------------------------------------------------------
# Color Tokens (aligned with blue-white-design v3.4 + closing-quote v2.0)
# ---------------------------------------------------------------------------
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


def add_standard_header(
    shapes: List[str],
    seq: ShapeSeq,
    slide: Dict[str, Any],
    font: str,
    slide_no: int,
    total_slides: int,
) -> float:
    """Render clean light/deep body slide header and return content top y (in inches)."""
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

    # Subtle page number in top-right safe margin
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
    else:
        # Thin clean hairline divider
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


# ---------------------------------------------------------------------------
# Slide Builders (8 Slide Types)
# ---------------------------------------------------------------------------

def build_cover(slide: Dict[str, Any], style: str, font: str) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    kicker = slide.get("kicker", "汇报方案")
    title = slide.get("title", "演示文稿标题")
    subtitle = slide.get("subtitle", "")
    takeaway = slide.get("takeaway", "")
    meta = slide.get("meta", "")

    if style == "deep":
        bg = DEEP_HERO_BG
        # Deep navy scrim card protecting white typography from bright blue right end
        shapes.append(
            xml_shape(
                seq.next(),
                "深蓝保护层",
                (0.75, 0.72, 11.83, 6.06),
                prst="roundRect",
                radius_in=0.28,
                fill_xml=xml_solid_fill("0F2A52", 52),
                line_xml=xml_line("FFFFFF", 0.9, alpha_pct=24),
                effect_xml=xml_blue_shadow("0B3EA8", 22, 20, 6),
            )
        )
        k_w = max(1.5, min(3.8, len(kicker) * 0.16 + 0.65))
        shapes.append(
            xml_pill_badge(
                seq.next(),
                "封面标签",
                kicker,
                (1.25, 1.25, k_w, 0.36),
                "FFFFFF",
                BW["link"],
                font_name=font,
                font_size_pt=11.5,
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                "封面主标题",
                title,
                (1.25, 1.92, 10.6, 1.45),
                font_name=font,
                font_size_pt=38.0,
                color_hex="FFFFFF",
                bold=True,
                line_spacing_pct=122000,
                char_spacing=60,
                anchor="t",
            )
        )
        if subtitle:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "封面副标题",
                    subtitle,
                    (1.25, 3.55, 10.2, 0.78),
                    font_name=font,
                    font_size_pt=17.5,
                    color_hex="E8F1FF",
                    anchor="t",
                )
            )
        if takeaway:
            shapes.append(
                xml_shape(
                    seq.next(),
                    "结论卡片",
                    (1.25, 4.55, 10.6, 1.02),
                    prst="roundRect",
                    radius_in=0.16,
                    fill_xml=xml_solid_fill("082247", 72),
                    line_xml=xml_line("60A5FA", 1.0, alpha_pct=45),
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "核心结论",
                    takeaway,
                    (1.52, 4.72, 10.05, 0.68),
                    font_name=font,
                    font_size_pt=15.0,
                    color_hex="FFFFFF",
                    bold=True,
                    anchor="ctr",
                )
            )
        if meta:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "元信息",
                    meta,
                    (1.25, 6.02, 10.6, 0.38),
                    font_name=font,
                    font_size_pt=12.5,
                    color_hex="DCE8FA",
                    anchor="ctr",
                )
            )
    else:
        bg = LIGHT_HERO_BG
        # Subtle decorative pale-blue glow circle on top-right
        shapes.append(
            xml_shape(
                seq.next(),
                "浅蓝光晕",
                (8.60, 0.45, 4.10, 4.10),
                prst="ellipse",
                radius_in=None,
                fill_xml=xml_solid_fill("ABCFFF", 22),
            )
        )
        # Main satin hero panel (opaque satin gradient prevents LibreOffice alpha-box seam)
        shapes.append(
            xml_shape(
                seq.next(),
                "浅蓝白首屏面板",
                (0.75, 0.72, 11.83, 6.06),
                prst="roundRect",
                radius_in=0.28,
                fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 155.0),
                line_xml=xml_line("C6DCFA", 1.15),
                effect_xml=xml_blue_shadow("1D6EF5", 9, 18, 4),
            )
        )
        k_w = max(1.5, min(3.8, len(kicker) * 0.16 + 0.65))
        shapes.append(
            xml_pill_badge(
                seq.next(),
                "封面标签",
                kicker,
                (1.25, 1.25, k_w, 0.36),
                BW["tint"],
                BW["link"],
                "B8D4FA",
                font_name=font,
                font_size_pt=11.5,
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                "封面主标题",
                title,
                (1.25, 1.92, 10.6, 1.45),
                font_name=font,
                font_size_pt=38.0,
                color_hex=BW["ink"],
                bold=True,
                line_spacing_pct=122000,
                char_spacing=60,
                anchor="t",
            )
        )
        if subtitle:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "封面副标题",
                    subtitle,
                    (1.25, 3.55, 10.2, 0.78),
                    font_name=font,
                    font_size_pt=17.0,
                    color_hex=BW["muted"],
                    anchor="t",
                )
            )
        if takeaway:
            # Single lead callout bar with left 4px accent line (only allowed callout stripe)
            shapes.append(
                xml_shape(
                    seq.next(),
                    "导语底框",
                    (1.25, 4.55, 10.6, 0.98),
                    prst="roundRect",
                    radius_in=0.14,
                    fill_xml=xml_solid_fill("E8F1FF"),
                    line_xml=xml_line("C6DCFA", 0.9),
                )
            )
            shapes.append(
                xml_shape(
                    seq.next(),
                    "导语强调线",
                    (1.25, 4.67, 0.06, 0.74),
                    prst="roundRect",
                    radius_in=0.03,
                    fill_xml=xml_solid_fill(BW["primary"]),
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "核心结论",
                    takeaway,
                    (1.52, 4.70, 10.1, 0.68),
                    font_name=font,
                    font_size_pt=15.0,
                    color_hex=BW["ink"],
                    bold=True,
                    anchor="ctr",
                )
            )
        if meta:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "元信息",
                    meta,
                    (1.25, 6.02, 10.6, 0.38),
                    font_name=font,
                    font_size_pt=12.5,
                    color_hex=BW["muted"],
                    anchor="ctr",
                )
            )
    return bg, shapes


def build_agenda(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)
    items = slide.get("items", [])[:4]
    n = max(1, len(items))
    gap = 0.24
    usable_w = 11.83
    card_w = (usable_w - gap * (n - 1)) / n
    card_h = 4.35
    y0 = max(top + 0.12, 2.05)

    for idx, item in enumerate(items, start=1):
        cx = 0.75 + (idx - 1) * (card_w + gap)
        shapes.append(
            xml_shape(
                seq.next(),
                f"章节卡-{idx}",
                (cx, y0, card_w, card_h),
                prst="roundRect",
                radius_in=0.20,
                fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                line_xml=xml_line(BW["border_soft"], 1.1),
                effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5),
            )
        )
        num_str = item.get("no", f"{idx:02d}")
        if style == "deep":
            shapes.append(
                xml_pill_badge(
                    seq.next(),
                    f"章节号-{idx}",
                    num_str,
                    (cx + 0.24, y0 + 0.28, 0.56, 0.44),
                    BW["link"],
                    "FFFFFF",
                    font_name=font,
                    font_size_pt=14.0,
                )
            )
        else:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"章节号-{idx}",
                    f"{num_str} /",
                    (cx + 0.24, y0 + 0.26, 1.1, 0.44),
                    font_name=font,
                    font_size_pt=18.0,
                    color_hex=BW["link"],
                    bold=True,
                    anchor="ctr",
                )
            )
        shapes.append(
            xml_textbox(
                seq.next(),
                f"章节标题-{idx}",
                item.get("title", ""),
                (cx + 0.24, y0 + 0.92, card_w - 0.48, 0.85),
                font_name=font,
                font_size_pt=18.0,
                color_hex=BW["ink"],
                bold=True,
                anchor="t",
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                f"章节说明-{idx}",
                item.get("desc", ""),
                (cx + 0.24, y0 + 1.88, card_w - 0.48, 1.95),
                font_name=font,
                font_size_pt=13.0,
                color_hex=BW["muted"],
                line_spacing_pct=140000,
                anchor="t",
            )
        )
        if item.get("tag"):
            b_bg, b_fg, b_ln = SEMANTIC_BADGES.get(item.get("tag_tone", "blue"), SEMANTIC_BADGES["blue"])
            shapes.append(
                xml_pill_badge(
                    seq.next(),
                    f"章节标签-{idx}",
                    item["tag"],
                    (cx + 0.24, y0 + card_h - 0.56, min(card_w - 0.48, 1.85), 0.30),
                    b_bg,
                    b_fg,
                    b_ln,
                    font_name=font,
                    font_size_pt=10.0,
                )
            )
    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_kpi_cards(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)

    kpis = slide.get("kpis", [])[:4]
    points = slide.get("points", [])[:3]
    y_cur = top + 0.08

    if kpis:
        n = len(kpis)
        gap = 0.22
        cw = (11.83 - gap * (n - 1)) / n
        ch = 1.98 if points else 3.20
        for idx, k in enumerate(kpis, start=1):
            cx = 0.75 + (idx - 1) * (cw + gap)
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"KPI卡-{idx}",
                    (cx, y_cur, cw, ch),
                    prst="roundRect",
                    radius_in=0.18,
                    fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                    line_xml=xml_line(BW["border_soft"], 1.1),
                    effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5),
                )
            )
            if k.get("badge"):
                b_bg, b_fg, b_ln = SEMANTIC_BADGES.get(k.get("tone", "blue"), SEMANTIC_BADGES["blue"])
                bw = max(0.85, min(cw - 0.44, len(k["badge"]) * 0.14 + 0.38))
                shapes.append(
                    xml_pill_badge(
                        seq.next(),
                        f"KPI标签-{idx}",
                        k["badge"],
                        (cx + 0.22, y_cur + 0.20, bw, 0.28),
                        b_bg,
                        b_fg,
                        b_ln,
                        font_name=font,
                        font_size_pt=10.0,
                    )
                )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"KPI数值-{idx}",
                    k.get("value", ""),
                    (cx + 0.22, y_cur + 0.56, cw - 0.44, 0.62),
                    font_name=font,
                    font_size_pt=30.0,
                    color_hex=BW["link"],
                    bold=True,
                    anchor="ctr",
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"KPI指标名-{idx}",
                    k.get("label", ""),
                    (cx + 0.22, y_cur + 1.22, cw - 0.44, 0.30),
                    font_name=font,
                    font_size_pt=13.0,
                    color_hex=BW["ink"],
                    bold=True,
                    anchor="t",
                )
            )
            if k.get("note"):
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"KPI说明-{idx}",
                        k["note"],
                        (cx + 0.22, y_cur + 1.54, cw - 0.44, 0.34),
                        font_name=font,
                        font_size_pt=10.5,
                        color_hex=BW["muted"],
                        anchor="t",
                    )
                )
        y_cur += ch + 0.26

    if points:
        m = len(points)
        gap = 0.22
        pw = (11.83 - gap * (m - 1)) / m
        ph = max(1.85, 6.58 - y_cur)
        for idx, pt in enumerate(points, start=1):
            px = 0.75 + (idx - 1) * (pw + gap)
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"要点卡-{idx}",
                    (px, y_cur, pw, ph),
                    prst="roundRect",
                    radius_in=0.18,
                    fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                    line_xml=xml_line(BW["border_soft"], 1.05),
                    effect_xml=xml_blue_shadow("1D6EF5", 8, 12, 3.0),
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"要点标题-{idx}",
                    pt.get("title", ""),
                    (px + 0.24, y_cur + 0.22, pw - 0.48, 0.38),
                    font_name=font,
                    font_size_pt=15.0,
                    color_hex=BW["ink"],
                    bold=True,
                    anchor="t",
                )
            )
            body = pt.get("body", "")
            if isinstance(body, list):
                body = "\n".join(f"• {line}" for line in body)
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"要点正文-{idx}",
                    body,
                    (px + 0.24, y_cur + 0.66, pw - 0.48, ph - 0.86),
                    font_name=font,
                    font_size_pt=12.5,
                    color_hex=BW["muted"],
                    line_spacing_pct=138000,
                    anchor="t",
                )
            )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_compare_columns(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Peer columns with 5-stop continuous sky-to-ice-blue vertical gradients (no hard dark crowns)."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)

    cols = slide.get("columns", [])[:3]
    n = max(1, len(cols))
    gap = 0.26
    col_w = (11.83 - gap * (n - 1)) / n
    y0 = top + 0.08
    col_h = 6.56 - y0

    for idx, col in enumerate(cols):
        cx = 0.75 + idx * (col_w + gap)
        grad = COLUMN_GRADIENTS[idx % len(COLUMN_GRADIENTS)]
        shapes.append(
            xml_shape(
                seq.next(),
                f"重点列-{idx+1}",
                (cx, y0, col_w, col_h),
                prst="roundRect",
                radius_in=0.22,
                fill_xml=xml_gradient_fill(grad, 90.0),
                line_xml=xml_line("A7C8FA", 1.25),
                effect_xml=xml_blue_shadow("1D6EF5", 10, 16, 4.0),
            )
        )
        # Subtle white specular highlight at top-right of column
        shapes.append(
            xml_shape(
                seq.next(),
                f"重点列高光-{idx+1}",
                (cx + col_w - 1.55, y0 + 0.08, 1.45, 0.75),
                prst="ellipse",
                radius_in=None,
                fill_xml=xml_solid_fill("FFFFFF", 20),
            )
        )
        # Floating white status pill on top-right
        if col.get("badge"):
            bw = max(1.05, min(2.05, len(col["badge"]) * 0.14 + 0.42))
            shapes.append(
                xml_pill_badge(
                    seq.next(),
                    f"重点列胶囊-{idx+1}",
                    col["badge"],
                    (cx + col_w - bw - 0.24, y0 + 0.24, bw, 0.30),
                    "FFFFFF",
                    BW["link"],
                    "B8D4FA",
                    font_name=font,
                    font_size_pt=10.5,
                )
            )
        shapes.append(
            xml_textbox(
                seq.next(),
                f"重点列标题-{idx+1}",
                col.get("title", ""),
                (cx + 0.26, y0 + 0.22, col_w - 1.85, 0.40),
                font_name=font,
                font_size_pt=18.5,
                color_hex=BW["ink"],
                bold=True,
                anchor="ctr",
            )
        )
        if col.get("condition"):
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"重点列条件-{idx+1}",
                    col["condition"],
                    (cx + 0.26, y0 + 0.66, col_w - 0.52, 0.42),
                    font_name=font,
                    font_size_pt=12.0,
                    color_hex=BW["sky_sub"],
                    bold=False,
                    anchor="t",
                )
            )

        cards = col.get("cards", [])[:4]
        if cards:
            card_top = y0 + 1.18
            c_gap = 0.16
            avail_h = (y0 + col_h - 0.24) - card_top
            c_h = (avail_h - c_gap * (len(cards) - 1)) / len(cards)
            for c_idx, card in enumerate(cards, start=1):
                cy = card_top + (c_idx - 1) * (c_h + c_gap)
                shapes.append(
                    xml_shape(
                        seq.next(),
                        f"列{idx+1}子卡-{c_idx}",
                        (cx + 0.22, cy, col_w - 0.44, c_h),
                        prst="roundRect",
                        radius_in=0.14,
                        fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                        line_xml=xml_line(BW["border_soft"], 1.05),
                        effect_xml=xml_blue_shadow("1D6EF5", 8, 10, 2.5),
                    )
                )
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"列{idx+1}子卡标题-{c_idx}",
                        card.get("title", ""),
                        (cx + 0.40, cy + 0.14, col_w - 0.80, 0.30),
                        font_name=font,
                        font_size_pt=13.5,
                        color_hex=BW["link"],
                        bold=True,
                        anchor="t",
                    )
                )
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"列{idx+1}子卡正文-{c_idx}",
                        card.get("body", ""),
                        (cx + 0.40, cy + 0.46, col_w - 0.80, max(0.32, c_h - 0.58)),
                        font_name=font,
                        font_size_pt=11.5,
                        color_hex=BW["ink"],
                        line_spacing_pct=130000,
                        anchor="t",
                    )
                )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_role_matrix(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    """Multi-role responsibility matrix with 3-tier role palette + top-right legend + dashed row guides."""
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)

    legend = slide.get("legend", [
        {"role": "core", "label": "总部 / 核心平台"},
        {"role": "partner", "label": "分支 / 协同方"},
        {"role": "support", "label": "基层 / 兜底方"},
    ])
    # Role legend bar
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
                    f'<a:latin typeface="{font}"/><a:ea typeface="{font}"/><a:cs typeface="{font}"/>'
                    f'</a:rPr><a:t>{lbl}</a:t></a:r></a:p></p:txBody>'
                ),
            )
        )
        lx += bw + 0.16

    col_headers = slide.get("columns", ["模式 A", "模式 B"])
    rows = slide.get("rows", [])[:4]
    n_cols = max(1, len(col_headers))
    dim_w = 1.75
    gap = 0.22
    cell_w = (11.83 - dim_w - gap * n_cols) / n_cols
    hdr_y = ly + 0.44

    # Column headers
    for c_idx, ch_title in enumerate(col_headers):
        cx = 0.75 + dim_w + gap + c_idx * (cell_w + gap)
        shapes.append(
            xml_shape(
                seq.next(),
                f"矩阵列头-{c_idx+1}",
                (cx, hdr_y, cell_w, 0.42),
                prst="roundRect",
                radius_in=0.12,
                fill_xml=xml_gradient_fill([(0, "E1EEFF", None), (100, "EEF5FF", None)], 135.0),
                line_xml=xml_line(BW["border_accent"], 1.0),
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                f"矩阵列头字-{c_idx+1}",
                ch_title,
                (cx + 0.12, hdr_y + 0.04, cell_w - 0.24, 0.34),
                font_name=font,
                font_size_pt=13.5,
                color_hex=BW["ink"],
                bold=True,
                align="ctr",
                anchor="ctr",
            )
        )

    row_top = hdr_y + 0.54
    n_rows = max(1, len(rows))
    r_gap = 0.16
    row_h = (6.56 - row_top - r_gap * (n_rows - 1)) / n_rows

    for r_idx, row in enumerate(rows):
        ry = row_top + r_idx * (row_h + r_gap)
        # Subtle horizontal dashed guide across gaps behind cells
        if r_idx > 0:
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"行虚线-{r_idx}",
                    (0.75, ry - r_gap / 2.0, 11.83, 0.012),
                    prst="rect",
                    radius_in=None,
                    fill_xml="<a:noFill/>",
                    line_xml=xml_line(BW["dash_line"], 0.85, dash="sysDash"),
                )
            )
        # Dimension label cell
        shapes.append(
            xml_shape(
                seq.next(),
                f"维度-{r_idx+1}",
                (0.75, ry, dim_w, row_h),
                prst="roundRect",
                radius_in=0.14,
                fill_xml=xml_solid_fill("E8F1FF"),
                line_xml=xml_line("C6DCFA", 0.95),
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                f"维度标题-{r_idx+1}",
                row.get("dimension", ""),
                (0.87, ry + 0.08, dim_w - 0.24, row_h - 0.16),
                font_name=font,
                font_size_pt=13.0,
                color_hex=BW["ink"],
                bold=True,
                align="ctr",
                anchor="ctr",
            )
        )

        cells = row.get("cells", [])
        for c_idx in range(n_cols):
            cell = cells[c_idx] if c_idx < len(cells) else {}
            r_style = ROLE_STYLES.get(cell.get("role", "core"), ROLE_STYLES["core"])
            cx = 0.75 + dim_w + gap + c_idx * (cell_w + gap)
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"单元-{r_idx+1}-{c_idx+1}",
                    (cx, ry, cell_w, row_h),
                    prst="roundRect",
                    radius_in=0.14,
                    fill_xml=xml_gradient_fill(r_style["stops"], 160.0),
                    line_xml=xml_line(r_style["border"], 1.05),
                    effect_xml=xml_blue_shadow("1D6EF5", 7, 10, 2.5),
                )
            )
            c_title = cell.get("title", "")
            c_body = cell.get("body", "")
            if c_title:
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"单元标-{r_idx+1}-{c_idx+1}",
                        c_title,
                        (cx + 0.18, ry + 0.12, cell_w - 0.36, 0.30),
                        font_name=font,
                        font_size_pt=12.5,
                        color_hex=r_style["title"],
                        bold=True,
                        anchor="t",
                    )
                )
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"单元文-{r_idx+1}-{c_idx+1}",
                        c_body,
                        (cx + 0.18, ry + 0.44, cell_w - 0.36, max(0.32, row_h - 0.54)),
                        font_name=font,
                        font_size_pt=11.0,
                        color_hex=r_style["body"],
                        line_spacing_pct=128000,
                        anchor="t",
                    )
                )
            else:
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"单元文-{r_idx+1}-{c_idx+1}",
                        c_body,
                        (cx + 0.18, ry + 0.14, cell_w - 0.36, row_h - 0.28),
                        font_name=font,
                        font_size_pt=12.0,
                        color_hex=r_style["body"],
                        anchor="ctr",
                    )
                )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_timeline(slide: Dict[str, Any], style: str, font: str, slide_no: int, total: int) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    top = add_standard_header(shapes, seq, slide, font, slide_no, total)

    steps = slide.get("steps", [])[:5]
    n = max(1, len(steps))
    gap = 0.22
    cw = (11.83 - gap * (n - 1)) / n
    rail_y = top + 0.48

    # Connecting horizontal rail behind nodes
    if n > 1:
        shapes.append(
            xml_shape(
                seq.next(),
                "流程连线",
                (0.75 + cw / 2.0, rail_y + 0.24, 11.83 - cw, 0.03),
                prst="rect",
                radius_in=None,
                fill_xml=xml_solid_fill("B8D4FA"),
            )
        )

    card_y = rail_y + 0.78
    card_h = 6.54 - card_y
    for idx, st in enumerate(steps, start=1):
        cx = 0.75 + (idx - 1) * (cw + gap)
        # Circular node medallion with white rim & blue glow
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
                    f'<a:latin typeface="{font}"/><a:ea typeface="{font}"/><a:cs typeface="{font}"/>'
                    f'</a:rPr><a:t>{idx:02d}</a:t></a:r></a:p></p:txBody>'
                ),
            )
        )
        # Detail satin card
        shapes.append(
            xml_shape(
                seq.next(),
                f"阶段卡-{idx}",
                (cx, card_y, cw, card_h),
                prst="roundRect",
                radius_in=0.18,
                fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                line_xml=xml_line(BW["border_soft"], 1.1),
                effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5),
            )
        )
        if st.get("phase"):
            bw = max(0.95, min(cw - 0.36, len(st["phase"]) * 0.14 + 0.36))
            shapes.append(
                xml_pill_badge(
                    seq.next(),
                    f"阶段标-{idx}",
                    st["phase"],
                    (cx + 0.20, card_y + 0.22, bw, 0.28),
                    BW["tint"],
                    BW["link"],
                    "B8D4FA",
                    font_name=font,
                    font_size_pt=10.0,
                )
            )
        shapes.append(
            xml_textbox(
                seq.next(),
                f"阶段标题-{idx}",
                st.get("title", ""),
                (cx + 0.20, card_y + 0.62, cw - 0.40, 0.56),
                font_name=font,
                font_size_pt=15.0,
                color_hex=BW["ink"],
                bold=True,
                anchor="t",
            )
        )
        body = st.get("body", "")
        if isinstance(body, list):
            body = "\n".join(f"• {x}" for x in body)
        shapes.append(
            xml_textbox(
                seq.next(),
                f"阶段正文-{idx}",
                body,
                (cx + 0.20, card_y + 1.24, cw - 0.40, card_h - 1.46),
                font_name=font,
                font_size_pt=12.0,
                color_hex=BW["muted"],
                line_spacing_pct=138000,
                anchor="t",
            )
        )

    add_footer_note(shapes, seq, slide, font)
    return LIGHT_PAGE_BG, shapes


def build_summary(slide: Dict[str, Any], style: str, font: str) -> Tuple[str, List[str]]:
    seq = ShapeSeq()
    shapes: List[str] = []
    title = slide.get("title", "核心结论与下一步行动")
    lead = slide.get("lead", "")
    actions = slide.get("actions", [])[:3]

    if style == "deep":
        bg = DEEP_CLOSE_BG
        # Dark scrim header box protecting white conclusion
        shapes.append(
            xml_shape(
                seq.next(),
                "收尾保护层",
                (0.75, 0.72, 11.83, 2.05),
                prst="roundRect",
                radius_in=0.22,
                fill_xml=xml_solid_fill("0F2A52", 58),
                line_xml=xml_line("FFFFFF", 0.9, alpha_pct=25),
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                "收尾主标题",
                title,
                (1.10, 0.96, 11.1, 0.62),
                font_name=font,
                font_size_pt=28.0,
                color_hex="FFFFFF",
                bold=True,
                anchor="ctr",
            )
        )
        if lead:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "收尾导语",
                    lead,
                    (1.10, 1.70, 11.1, 0.85),
                    font_name=font,
                    font_size_pt=14.5,
                    color_hex="E8F1FF",
                    anchor="t",
                )
            )
        card_y = 3.12
        card_h = 3.38
        n = max(1, len(actions))
        gap = 0.24
        cw = (11.83 - gap * (n - 1)) / n
        for idx, act in enumerate(actions, start=1):
            cx = 0.75 + (idx - 1) * (cw + gap)
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"行动卡-{idx}",
                    (cx, card_y, cw, card_h),
                    prst="roundRect",
                    radius_in=0.20,
                    fill_xml=xml_solid_fill("FFFFFF"),
                    line_xml=xml_line("DBE7F7", 1.0),
                    effect_xml=xml_blue_shadow("0B3EA8", 22, 18, 5.0),
                )
            )
            shapes.append(
                xml_pill_badge(
                    seq.next(),
                    f"行动号-{idx}",
                    act.get("tag", f"行动 0{idx}"),
                    (cx + 0.24, card_y + 0.26, 1.35, 0.30),
                    BW["tint"],
                    BW["link"],
                    "B8D4FA",
                    font_name=font,
                    font_size_pt=10.5,
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"行动标题-{idx}",
                    act.get("title", ""),
                    (cx + 0.24, card_y + 0.74, cw - 0.48, 0.62),
                    font_name=font,
                    font_size_pt=16.5,
                    color_hex=BW["ink"],
                    bold=True,
                    anchor="t",
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"行动说明-{idx}",
                    act.get("body", ""),
                    (cx + 0.24, card_y + 1.46, cw - 0.48, 1.65),
                    font_name=font,
                    font_size_pt=13.0,
                    color_hex=BW["muted"],
                    line_spacing_pct=138000,
                    anchor="t",
                )
            )
        add_footer_note(shapes, seq, slide, font, dark=True)
    else:
        bg = LIGHT_CLOSE_BG
        shapes.append(
            xml_shape(
                seq.next(),
                "浅蓝收尾结论框",
                (0.75, 0.72, 11.83, 1.98),
                prst="roundRect",
                radius_in=0.22,
                fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                line_xml=xml_line("BBD6FB", 1.15),
                effect_xml=xml_blue_shadow("1D6EF5", 9, 16, 4.0),
            )
        )
        shapes.append(
            xml_textbox(
                seq.next(),
                "收尾主标题",
                title,
                (1.10, 0.96, 11.1, 0.58),
                font_name=font,
                font_size_pt=26.0,
                color_hex=BW["ink"],
                bold=True,
                anchor="ctr",
            )
        )
        if lead:
            shapes.append(
                xml_textbox(
                    seq.next(),
                    "收尾导语",
                    lead,
                    (1.10, 1.64, 11.1, 0.84),
                    font_name=font,
                    font_size_pt=14.5,
                    color_hex=BW["muted"],
                    anchor="t",
                )
            )
        card_y = 3.04
        card_h = 3.44
        n = max(1, len(actions))
        gap = 0.24
        cw = (11.83 - gap * (n - 1)) / n
        for idx, act in enumerate(actions, start=1):
            cx = 0.75 + (idx - 1) * (cw + gap)
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"行动卡-{idx}",
                    (cx, card_y, cw, card_h),
                    prst="roundRect",
                    radius_in=0.20,
                    fill_xml=xml_gradient_fill(SATIN_CARD_STOPS, 165.0),
                    line_xml=xml_line(BW["border_soft"], 1.1),
                    effect_xml=xml_blue_shadow("1D6EF5", 9, 14, 3.5),
                )
            )
            shapes.append(
                xml_pill_badge(
                    seq.next(),
                    f"行动号-{idx}",
                    act.get("tag", f"下一步 0{idx}"),
                    (cx + 0.24, card_y + 0.26, 1.45, 0.30),
                    BW["tint"],
                    BW["link"],
                    "B8D4FA",
                    font_name=font,
                    font_size_pt=10.5,
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"行动标题-{idx}",
                    act.get("title", ""),
                    (cx + 0.24, card_y + 0.74, cw - 0.48, 0.62),
                    font_name=font,
                    font_size_pt=16.5,
                    color_hex=BW["ink"],
                    bold=True,
                    anchor="t",
                )
            )
            shapes.append(
                xml_textbox(
                    seq.next(),
                    f"行动说明-{idx}",
                    act.get("body", ""),
                    (cx + 0.24, card_y + 1.46, cw - 0.48, 1.68),
                    font_name=font,
                    font_size_pt=13.0,
                    color_hex=BW["muted"],
                    line_spacing_pct=138000,
                    anchor="t",
                )
            )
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
    font: str,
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

    theme_name = slide.get("theme", "golden-photo")
    palette = dict(QUOTE_THEMES.get(theme_name, QUOTE_THEMES["golden-photo"]))
    for k in ("title_color", "subtitle_color", "accent_color", "scrim_color", "bg_fallback"):
        if k in slide:
            palette[k] = slide[k]

    title_color = parse_hex(palette["title_color"])
    subtitle_color = parse_hex(palette["subtitle_color"])
    accent_color = parse_hex(palette["accent_color"])
    scrim_color = parse_hex(palette["scrim_color"])
    bg_fallback = parse_hex(palette["bg_fallback"])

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
        tx = min(title_box[0], sub_box[0])
        ty = min(title_box[1], sub_box[1])
        tx2 = max(title_box[0] + title_box[2], sub_box[0] + sub_box[2])
        ty2 = max(title_box[1] + title_box[3], sub_box[1] + sub_box[3])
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
        shapes.append(
            xml_shape(seq.next(), "强调线", accent, prst="rect", radius_in=None, fill_xml=xml_solid_fill(accent_color))
        )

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
            xml_textbox(
                seq.next(),
                "主标题",
                title_text,
                title_box,
                font_name=slide.get("title_font", font),
                font_size_pt=float(slide.get("title_size", default_pt)),
                color_hex=title_color,
                bold=True,
                align=align,
                line_spacing_pct=116000,
                char_spacing=120,
                anchor="ctr",
            )
        )

    if layout == "hybrid-inline" and inline_text and inline_box is not None:
        shapes.append(
            xml_textbox(
                seq.next(),
                "主标题续句",
                inline_text,
                inline_box,
                font_name=font,
                font_size_pt=float(slide.get("inline_size", 32)),
                color_hex=title_color,
                align="l",
                anchor="ctr",
            )
        )

    if subtitle_text:
        shapes.append(
            xml_textbox(
                seq.next(),
                "辅助句",
                subtitle_text,
                sub_box,
                font_name=font,
                font_size_pt=float(slide.get("subtitle_size", 22)),
                color_hex=subtitle_color,
                align=align,
                line_spacing_pct=135000,
                anchor="t",
            )
        )

    meta = {
        "layout": layout,
        "mode": "calligraphy" if use_calligraphy else "editable-text",
        "scrim_applied": scrim_applied,
        "bg_contrast_mean": round(measured_mean, 2) if measured_mean is not None else None,
    }
    return xml_solid_fill(bg_fallback), shapes, rels, meta


# ---------------------------------------------------------------------------
# Deck Orchestrator
# ---------------------------------------------------------------------------

def build_deck(spec: Dict[str, Any], base_dir: Path, output_path: Path, force_text_mode: bool = False) -> Dict[str, Any]:
    slides_spec = spec.get("slides", [])
    if not slides_spec:
        raise ValueError("Spec must contain at least one slide in 'slides'")

    deck_style = spec.get("style", "light")  # "light" | "deep"
    deck_font = spec.get("font", spec.get("body_font", DEFAULT_FONT))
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

    for idx, s in enumerate(slides_spec, start=1):
        stype = s.get("type", "closing-quote" if ("background" in s or "calligraphy_image" in s or "layout" in s) else "kpi-cards")
        style = s.get("style", deck_style)
        font = s.get("font", deck_font)
        rels = [("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml")]
        extra_meta: Dict[str, Any] = {}

        if stype == "cover":
            bg_xml, shapes = build_cover(s, style, font)
        elif stype == "agenda":
            bg_xml, shapes = build_agenda(s, style, font, idx, total)
        elif stype == "kpi-cards":
            bg_xml, shapes = build_kpi_cards(s, style, font, idx, total)
        elif stype == "compare-columns":
            bg_xml, shapes = build_compare_columns(s, style, font, idx, total)
        elif stype == "role-matrix":
            bg_xml, shapes = build_role_matrix(s, style, font, idx, total)
        elif stype == "timeline":
            bg_xml, shapes = build_timeline(s, style, font, idx, total)
        elif stype == "summary":
            bg_xml, shapes = build_summary(s, style, font)
        elif stype == "closing-quote":
            bg_xml, shapes, rels, extra_meta = build_closing_quote(
                s, base_dir, font, jpeg_quality, bg_size, force_text_mode, add_media
            )
        else:
            raise ValueError(f"Unsupported slide type: {stype!r}")

        slide_xmls.append(wrap_slide_xml(bg_xml, shapes))
        rel_items = "".join(f'<Relationship Id="{rid}" Type="{rtype}" Target="{target}"/>' for rid, rtype, target in rels)
        slide_rels_xmls.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rel_items}</Relationships>'
        )
        details.append({"slide": idx, "type": stype, "style": style, "title": s.get("title", ""), **extra_meta})

    write_ooxml_package(output_path, slide_xmls, slide_rels_xmls, media_files, spec.get("deck_title", "Kitt PPT Design"), default_font=deck_font)
    return {"output": str(output_path), "slides": total, "file_bytes": output_path.stat().st_size, "details": details}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 16:9 Blue-White + Closing-Quote PPTX (stdlib + Pillow only).")
    parser.add_argument("spec", type=Path, help="Input JSON spec path")
    parser.add_argument("output", type=Path, help="Output PPTX path")
    parser.add_argument("--text-only", action="store_true", help="Force editable text instead of calligraphy PNGs")
    parser.add_argument("--emit-both", type=Path, default=None, help="Also emit editable-text fallback PPTX")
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
