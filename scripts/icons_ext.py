#!/usr/bin/env python3
"""Pure OOXML vector icon & mini-chart primitives for 1:1 HTML dashboard fidelity.

All icons are native editable OOXML shapes / <a:custGeom> paths (zero emoji, zero raster),
rendering identically in PowerPoint, Keynote, and LibreOffice.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from ooxml_core import (
    xml_blue_shadow,
    xml_custom_polygon,
    xml_gradient_fill,
    xml_line,
    xml_pill_badge,
    xml_rich_textbox,
    xml_ring_sector,
    xml_shape,
    xml_solid_fill,
    xml_textbox,
)

# Exact HTML-faithful blue-cyan-indigo-emerald palette (WCAG-safe on light canvas)
PAL = {
    "ink": "0F2A52",
    "link": "1554B0",
    "blue": "1D6EF5",
    "cyan": "0EA5E9",
    "indigo": "4F46E5",
    "sky": "3B82F6",
    "sky_mid": "60A5FA",
    "sky_soft": "93C5FD",
    "sky_pale": "BFDBFE",
    "tint": "EBF3FF",
    "tint_cyan": "E0F2FE",
    "muted": "4E678A",
    "border": "D4E4FA",
    "card_top": "FFFFFF",
    "card_bot": "F8FBFF",
    "green": "0D7A52",
    "green_bar": "10B981",
    "green_bg": "E6F7F0",
    "amber": "895B11",
    "amber_bar": "F59E0B",
    "amber_bg": "FEF7E6",
    "red": "B42335",
    "red_bar": "EF4444",
    "red_bg": "FEECEF",
}

MULTI_SERIES = ["1D6EF5", "0EA5E9", "4F46E5", "10B981", "60A5FA", "1554B0"]


def draw_icon_badge(
    seq,
    kind: str,
    x: float,
    y: float,
    size: float = 0.36,
    bg_hex: str = "1D6EF5",
    fg_hex: str = "FFFFFF",
    rounded: float = 0.09,
) -> List[str]:
    """Draw a crisp rounded-square vector icon badge (pure OOXML shapes/paths)."""
    shapes = [
        xml_shape(
            seq.next(),
            f"图标底-{kind}",
            (x, y, size, size),
            prst="roundRect",
            radius_in=rounded,
            fill_xml=xml_solid_fill(bg_hex),
        )
    ]
    cx, cy = x + size / 2.0, y + size / 2.0
    s = size
    if kind == "person":
        # Head + shoulders silhouette
        shapes.append(xml_shape(seq.next(), "人头", (cx - s * 0.14, y + s * 0.18, s * 0.28, s * 0.28), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
        shapes.append(xml_shape(seq.next(), "人肩", (cx - s * 0.27, y + s * 0.52, s * 0.54, s * 0.30), prst="roundRect", radius_in=s * 0.14, fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "bars":
        for bi, bh in enumerate((0.26, 0.44, 0.34)):
            bx = x + s * (0.20 + bi * 0.22)
            shapes.append(xml_shape(seq.next(), f"柱标-{bi}", (bx, y + s * (0.78 - bh), s * 0.14, s * bh), prst="roundRect", radius_in=0.02, fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "trend":
        pts = [(x + s * 0.18, y + s * 0.68), (x + s * 0.40, y + s * 0.48), (x + s * 0.56, y + s * 0.58), (x + s * 0.80, y + s * 0.28)]
        shapes.append(xml_custom_polygon(seq.next(), "折线标", pts, fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 1.8), closed=False))
        shapes.append(xml_shape(seq.next(), "折线点", (x + s * 0.72, y + s * 0.22, s * 0.14, s * 0.14), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "grid":
        for r in range(2):
            for c in range(2):
                shapes.append(xml_shape(seq.next(), f"格标-{r}{c}", (x + s * (0.20 + c * 0.34), y + s * (0.20 + r * 0.34), s * 0.24, s * 0.24), prst="roundRect", radius_in=0.02, fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "check":
        pts = [(x + s * 0.22, y + s * 0.52), (x + s * 0.42, y + s * 0.72), (x + s * 0.78, y + s * 0.30)]
        shapes.append(xml_custom_polygon(seq.next(), "勾标", pts, fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 2.0), closed=False))
    elif kind == "target":
        shapes.append(xml_shape(seq.next(), "靶外", (x + s * 0.18, y + s * 0.18, s * 0.64, s * 0.64), prst="ellipse", fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 1.5)))
        shapes.append(xml_shape(seq.next(), "靶心", (x + s * 0.38, y + s * 0.38, s * 0.24, s * 0.24), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "sliders":
        for ri, pos in enumerate((0.35, 0.68, 0.48)):
            ry = y + s * (0.28 + ri * 0.22)
            shapes.append(xml_shape(seq.next(), f"滑轨标-{ri}", (x + s * 0.18, ry, s * 0.64, s * 0.05), prst="rect", fill_xml=xml_solid_fill(fg_hex)))
            shapes.append(xml_shape(seq.next(), f"滑钮标-{ri}", (x + s * (0.18 + 0.52 * pos), ry - s * 0.06, s * 0.16, s * 0.16), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "arrows":
        shapes.append(xml_custom_polygon(seq.next(), "右箭", [(x + s * 0.20, y + s * 0.38), (x + s * 0.78, y + s * 0.38)], fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 1.8), closed=False))
        shapes.append(xml_custom_polygon(seq.next(), "左箭", [(x + s * 0.20, y + s * 0.64), (x + s * 0.78, y + s * 0.64)], fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 1.8), closed=False))
        shapes.append(xml_shape(seq.next(), "箭点1", (x + s * 0.68, y + s * 0.31, s * 0.14, s * 0.14), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
        shapes.append(xml_shape(seq.next(), "箭点2", (x + s * 0.18, y + s * 0.57, s * 0.14, s * 0.14), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "spark":
        pts = [(cx, y + s * 0.16), (cx + s * 0.10, cy - s * 0.10), (x + s * 0.84, cy), (cx + s * 0.10, cy + s * 0.10), (cx, y + s * 0.84), (cx - s * 0.10, cy + s * 0.10), (x + s * 0.16, cy), (cx - s * 0.10, cy - s * 0.10)]
        shapes.append(xml_custom_polygon(seq.next(), "星芒", pts, fill_xml=xml_solid_fill(fg_hex), closed=True))
    elif kind == "shield":
        pts = [(cx, y + s * 0.16), (x + s * 0.78, y + s * 0.28), (x + s * 0.72, y + s * 0.64), (cx, y + s * 0.84), (x + s * 0.28, y + s * 0.64), (x + s * 0.22, y + s * 0.28)]
        shapes.append(xml_custom_polygon(seq.next(), "盾牌", pts, fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 1.7), closed=True))
    elif kind == "building":
        shapes.append(xml_shape(seq.next(), "楼体", (x + s * 0.26, y + s * 0.20, s * 0.48, s * 0.62), prst="roundRect", radius_in=0.02, fill_xml="<a:noFill/>", line_xml=xml_line(fg_hex, 1.5)))
        for r in range(2):
            for c in range(2):
                shapes.append(xml_shape(seq.next(), f"窗-{r}{c}", (x + s * (0.36 + c * 0.18), y + s * (0.30 + r * 0.18), s * 0.10, s * 0.10), prst="rect", fill_xml=xml_solid_fill(fg_hex)))
    elif kind == "rocket":
        pts = [(cx, y + s * 0.14), (cx + s * 0.18, cy + s * 0.08), (cx + s * 0.28, y + s * 0.78), (cx, y + s * 0.64), (cx - s * 0.28, y + s * 0.78), (cx - s * 0.18, cy + s * 0.08)]
        shapes.append(xml_custom_polygon(seq.next(), "火箭", pts, fill_xml=xml_solid_fill(fg_hex), closed=True))
    else:
        shapes.append(xml_shape(seq.next(), "圆点标", (x + s * 0.28, y + s * 0.28, s * 0.44, s * 0.44), prst="ellipse", fill_xml=xml_solid_fill(fg_hex)))
    return shapes


def draw_human_silhouette(seq, x: float, y: float, w: float, h: float, col: str) -> Tuple[int, List[str]]:
    """Crisp vector human figure (head + torso) for 1:1 pictograph fidelity."""
    cx = x + w / 2.0
    head_d = min(w * 0.46, h * 0.34)
    hid = seq.next()
    head = xml_shape(hid, "人像头", (cx - head_d / 2.0, y + h * 0.06, head_d, head_d), prst="ellipse", fill_xml=xml_solid_fill(col))
    body_w = min(w * 0.76, head_d * 1.75)
    body_h = h * 0.48
    body = xml_shape(seq.next(), "人像身", (cx - body_w / 2.0, y + h * 0.44, body_w, body_h), prst="roundRect", radius_in=body_w * 0.42, fill_xml=xml_solid_fill(col))
    return hid, [head, body]


def draw_html_header(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> List[str]:
    """1:1 HTML dashboard header: blue-cyan vertical bar + bold title + EN subheader + right takeaway."""
    shapes: List[str] = []
    # Vertical blue-cyan gradient accent bar (safe top >= 0.52)
    shapes.append(
        xml_shape(
            seq.next(),
            "页眉竖条",
            (0.68, 0.54, 0.07, 0.62),
            prst="roundRect",
            radius_in=0.03,
            fill_xml=xml_gradient_fill([(0, PAL["blue"], 100), (100, PAL["cyan"], 100)], 270),
        )
    )
    title = str(slide.get("title", "")).strip()
    en_sub = str(slide.get("en_subtitle") or slide.get("kicker", "")).strip().upper()
    takeaway_top = str(slide.get("header_note") or slide.get("subtitle", "")).strip()

    shapes.append(
        xml_textbox(
            seq.next(),
            "页主标题",
            title,
            (0.86, 0.50, 8.60 if takeaway_top else 10.60, 0.44),
            font_name=font,
            font_size_pt=21.0,
            color_hex=PAL["ink"],
            bold=True,
            anchor="ctr",
        )
    )
    if en_sub:
        shapes.append(
            xml_textbox(
                seq.next(),
                "页眉英标",
                en_sub,
                (0.86, 0.94, 5.20, 0.24),
                font_name=font,
                font_size_pt=9.5,
                color_hex=PAL["link"],
                bold=True,
                char_spacing=120,
                anchor="ctr",
            )
        )
    if takeaway_top:
        shapes.append(
            xml_textbox(
                seq.next(),
                "右上结论",
                takeaway_top,
                (9.40, 0.54, 2.35, 0.54),
                font_name=font,
                font_size_pt=10.0,
                color_hex=PAL["muted"],
                align="r",
                anchor="ctr",
            )
        )
    shapes.append(
        xml_textbox(
            seq.next(),
            "页码",
            f"{slide_idx:02d} / {total:02d}",
            (11.82, 0.52, 0.85, 0.28),
            font_name=font,
            font_size_pt=10.0,
            color_hex=PAL["muted"],
            bold=True,
            align="r",
            anchor="ctr",
        )
    )
    return shapes


def draw_satin_card(seq, name: str, box: Tuple[float, float, float, float], radius: float = 0.14, shadow: bool = True) -> Tuple[int, str]:
    sid = seq.next()
    eff = xml_blue_shadow() if shadow else "<a:effectLst/>"
    xml = xml_shape(
        sid,
        name,
        box,
        prst="roundRect",
        radius_in=radius,
        fill_xml=xml_gradient_fill([(0, PAL["card_top"], 100), (100, PAL["card_bot"], 100)], 270),
        line_xml=xml_line(PAL["border"], 0.9),
        effect_xml=eff,
    )
    return sid, xml


def draw_html_insight_panel(
    seq,
    slide: Dict[str, Any],
    box: Tuple[float, float, float, float],
    font: str,
    mini_bars: Sequence[Tuple[str, float, bool]] = (),
    icon_kind: str = "spark",
) -> Tuple[int, List[str]]:
    """1:1 HTML right-hand interpretation card with icon badge, big KPI, bullets & bottom mini bar chart."""
    x, y, w, h = box
    ins = slide.get("insight") or {}
    sid, card = draw_satin_card(seq, "右侧解读卡", box)
    shapes = [card]

    # Top blue accent hairline + icon + tag (1:1 HTML detail)
    shapes.append(xml_shape(seq.next(), "解读卡顶线", (x + 0.04, y, w - 0.08, 0.045), prst="roundRect", radius_in=0.02, fill_xml=xml_solid_fill(PAL["blue"])))
    shapes.extend(draw_icon_badge(seq, icon_kind, x + 0.22, y + 0.22, size=0.30, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    tag = str(ins.get("tag", "核心洞察"))
    shapes.append(
        xml_textbox(seq.next(), "洞察标签", tag, (x + 0.58, y + 0.22, w - 0.80, 0.30), font_name=font, font_size_pt=11.0, color_hex=PAL["link"], bold=True, anchor="ctr")
    )

    val = str(ins.get("value", ""))
    unit = str(ins.get("unit", ""))
    if val:
        runs = [{"text": val, "size_pt": 30.0, "color_hex": PAL["link"], "bold": True}]
        if unit:
            runs.append({"text": f" {unit}", "size_pt": 13.0, "color_hex": PAL["muted"], "bold": True})
        shapes.append(xml_rich_textbox(seq.next(), "洞察数值", [runs], (x + 0.22, y + 0.58, w - 0.44, 0.58), default_font=font, anchor="ctr"))

    headline = str(ins.get("headline", ""))
    if headline:
        shapes.append(xml_textbox(seq.next(), "洞察标题", headline, (x + 0.22, y + 1.20, w - 0.44, 0.42), font_name=font, font_size_pt=13.0, color_hex=PAL["ink"], bold=True, anchor="t"))

    body = str(ins.get("body", ""))
    if body:
        shapes.append(xml_textbox(seq.next(), "洞察说明", body, (x + 0.22, y + 1.66, w - 0.44, 1.12), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], line_spacing_pct=136000, anchor="t"))

    bullets = ins.get("bullets") or []
    by = y + 2.74
    for i, b in enumerate(bullets[:3], 1):
        shapes.append(xml_shape(seq.next(), f"要点点-{i}", (x + 0.24, by + (i - 1) * 0.30 + 0.10, 0.07, 0.07), prst="ellipse", fill_xml=xml_solid_fill(PAL["blue"])))
        shapes.append(xml_textbox(seq.next(), f"洞察要点-{i}", str(b), (x + 0.38, by + (i - 1) * 0.30, w - 0.60, 0.28), font_name=font, font_size_pt=9.5, color_hex=PAL["ink"], anchor="ctr"))

    # Bottom mini bar chart inside soft ice-blue rounded box (1:1 HTML detail!)
    if mini_bars:
        my = y + h - 1.50
        shapes.append(xml_shape(seq.next(), "迷你图底盒", (x + 0.18, my, w - 0.36, 1.34), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill("F4F8FF")))
        shapes.append(xml_textbox(seq.next(), "迷你图标", "分布对比 · TOP 预览", (x + 0.30, my + 0.08, w - 0.60, 0.24), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], bold=True, anchor="ctr"))
        bx0, by_base, bw_all, bh_max = x + 0.28, y + h - 0.42, w - 0.56, 0.72
        nb = min(7, len(mini_bars))
        vmax = max((float(v) for _, v, _ in mini_bars[:nb]), default=1.0) or 1.0
        step = bw_all / nb
        bar_w = min(0.28, step * 0.56)
        for bi, (lbl, val_n, hi) in enumerate(mini_bars[:nb]):
            bh = max(0.08, bh_max * float(val_n) / vmax)
            bx = bx0 + bi * step + (step - bar_w) / 2.0
            shapes.append(
                xml_shape(
                    seq.next(),
                    f"迷你柱-{bi+1}",
                    (bx, by_base - bh, bar_w, bh),
                    prst="roundRect",
                    radius_in=0.03,
                    fill_xml=xml_solid_fill(PAL["blue"] if hi else "BFDBFE"),
                )
            )
            if hi or nb <= 5:
                shapes.append(
                    xml_textbox(
                        seq.next(),
                        f"迷你标-{bi+1}",
                        str(lbl)[:4],
                        (bx - 0.14, by_base + 0.02, bar_w + 0.28, 0.22),
                        font_name=font,
                        font_size_pt=8.5,
                        color_hex=PAL["link"] if hi else PAL["muted"],
                        bold=hi,
                        align="ctr",
                        anchor="ctr",
                    )
                )
    return sid, shapes
