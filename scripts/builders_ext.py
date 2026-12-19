#!/usr/bin/env python3
"""Extended 29 native OOXML slide builders (v3.6) for kitt-ppt-design.

Covers all 29 remaining business, analytics, governance, and animated slide types:
  line, bars, donut, treemap, slope, gauges, heat, calendar,
  radar, bubble, pyramid, pict, sankey, tilemap, wordcloud,
  table, gantt, dash, insight, flow, org, risk,
  persona, journey, cases, checklist, guide, race, sim.

Every builder returns `(shapes, anim_ids, anim_effect)` so `build_ppt.py` can
attach native OOXML `<p:transition>` and `<p:timing>` entrance animations.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from ooxml_core import (
    DEFAULT_FONT,
    xml_blue_shadow,
    xml_custom_polygon,
    xml_gradient_fill,
    xml_line,
    xml_pill_badge,
    xml_rich_textbox,
    xml_ring_sector,
    xml_sankey_ribbon,
    xml_shape,
    xml_solid_fill,
    xml_textbox,
)

# Unified Light-Blue-White design tokens (matching build_ppt.py BW palette)
BW = {
    "ink": "0F2A52",
    "link": "1554B0",
    "accent": "1D6EF5",
    "sky": "3B82F6",
    "sky_mid": "60A5FA",
    "sky_soft": "93C5FD",
    "sky_pale": "BFDBFE",
    "tint": "EBF3FF",
    "muted": "4E678A",
    "slate": "64748B",
    "border": "D4E4FA",
    "card_top": "FFFFFF",
    "card_bot": "F7FAFF",
    "green": "146A45",
    "green_bar": "10B981",
    "green_bg": "E8F8F0",
    "amber": "895B11",
    "amber_bar": "F59E0B",
    "amber_bg": "FEF7E6",
    "red": "B42335",
    "red_bar": "EF4444",
    "red_bg": "FEECEF",
}

SERIES_COLORS = ["1D6EF5", "60A5FA", "0B3EA8", "10B981", "93C5FD", "3B82F6"]


def _satin_card(seq, name: str, box: Tuple[float, float, float, float], radius: float = 0.14, shadow: bool = True) -> Tuple[int, str]:
    sid = seq.next()
    eff = xml_blue_shadow() if shadow else "<a:effectLst/>"
    xml = xml_shape(
        sid,
        name,
        box,
        prst="roundRect",
        radius_in=radius,
        fill_xml=xml_gradient_fill([(0, BW["card_top"], 100), (100, BW["card_bot"], 100)], 270),
        line_xml=xml_line(BW["border"], 0.9),
        effect_xml=eff,
    )
    return sid, xml


def _header(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> List[str]:
    shapes: List[str] = []
    kicker = str(slide.get("kicker", "")).strip()
    title = str(slide.get("title", "")).strip()
    subtitle = str(slide.get("subtitle") or slide.get("lead", "")).strip()
    if kicker:
        kw = min(3.4, max(1.5, len(kicker) * 0.14 + 0.55))
        shapes.append(
            xml_pill_badge(
                seq.next(), "页眉标签", kicker, (0.68, 0.52, kw, 0.30),
                BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=10.0, bold=True,
            )
        )
    shapes.append(
        xml_textbox(
            seq.next(), "页码", f"{slide_idx:02d} / {total:02d}", (11.55, 0.52, 1.12, 0.30),
            font_name=font, font_size_pt=10.5, color_hex=BW["muted"], bold=True, align="r", anchor="ctr",
        )
    )
    if title:
        shapes.append(
            xml_textbox(
                seq.next(), "页主标题", title, (0.68, 0.88, 11.95, 0.48),
                font_name=font, font_size_pt=22.0, color_hex=BW["ink"], bold=True, anchor="t",
            )
        )
    if subtitle:
        shapes.append(
            xml_textbox(
                seq.next(), "页副标题", subtitle, (0.68, 1.32, 11.95, 0.24),
                font_name=font, font_size_pt=11.0, color_hex=BW["muted"], anchor="t",
            )
        )
    return shapes


def _footer(seq, slide: Dict[str, Any], font: str) -> List[str]:
    ft = str(slide.get("footer", "")).strip()
    if not ft:
        return []
    return [
        xml_textbox(
            seq.next(), "页脚注释", ft, (0.68, 6.82, 11.95, 0.26),
            font_name=font, font_size_pt=9.5, color_hex=BW["muted"], anchor="ctr",
        )
    ]


def _insight_panel(seq, slide: Dict[str, Any], box: Tuple[float, float, float, float], font: str) -> Tuple[int, List[str]]:
    """Reusable right-hand insight card (mirrors the HTML dashboard's right interpretation card)."""
    x, y, w, h = box
    ins = slide.get("insight") or {}
    sid, card = _satin_card(seq, "右侧解读卡", box)
    shapes = [card]
    tag = str(ins.get("tag", "核心洞察"))
    shapes.append(
        xml_pill_badge(
            seq.next(), "洞察标签", tag, (x + 0.22, y + 0.22, min(w - 0.44, 1.55), 0.28),
            BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=9.5,
        )
    )
    val = str(ins.get("value", ""))
    unit = str(ins.get("unit", ""))
    if val:
        runs = [{"text": val, "size_pt": 32.0, "color_hex": BW["link"], "bold": True}]
        if unit:
            runs.append({"text": f" {unit}", "size_pt": 14.0, "color_hex": BW["muted"], "bold": True})
        shapes.append(
            xml_rich_textbox(seq.next(), "洞察数值", [runs], (x + 0.22, y + 0.62, w - 0.44, 0.64), default_font=font, anchor="ctr")
        )
    headline = str(ins.get("headline", ""))
    if headline:
        shapes.append(
            xml_textbox(
                seq.next(), "洞察标题", headline, (x + 0.22, y + 1.32, w - 0.44, 0.48),
                font_name=font, font_size_pt=13.5, color_hex=BW["ink"], bold=True, anchor="t",
            )
        )
    body = str(ins.get("body", ""))
    if body:
        shapes.append(
            xml_textbox(
                seq.next(), "洞察说明", body, (x + 0.22, y + 1.84, w - 0.44, max(0.8, h - 2.65)),
                font_name=font, font_size_pt=11.0, color_hex=BW["muted"], line_spacing_pct=136000, anchor="t",
            )
        )
    bullets = ins.get("bullets") or []
    by = y + h - 0.25 - len(bullets) * 0.40
    for i, b in enumerate(bullets[:3], 1):
        shapes.append(
            xml_textbox(
                seq.next(), f"洞察要点-{i}", f"•  {b}", (x + 0.22, by + (i - 1) * 0.38, w - 0.44, 0.34),
                font_name=font, font_size_pt=10.5, color_hex=BW["ink"], anchor="ctr",
            )
        )
    return sid, shapes


# ---------------------------------------------------------------------------
# 1. line — 多系列折线趋势图
# ---------------------------------------------------------------------------
def build_line(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "折线图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    labels = slide.get("labels", ["1月", "2月", "3月", "4月", "5月", "6月"])
    series = slide.get("series", [{"name": "2026", "values": [10, 14, 18, 22, 26, 32]}])
    all_v = [float(v) for s in series for v in s.get("values", [])]
    vmax = max(all_v) * 1.15 if all_v else 100.0
    vmin = min(0.0, min(all_v)) if all_v else 0.0
    span = max(1e-6, vmax - vmin)

    # Legend
    lx = cx + 0.32
    for si, s in enumerate(series[:3]):
        col = SERIES_COLORS[si % len(SERIES_COLORS)]
        shapes.append(xml_shape(seq.next(), f"图例色块-{si+1}", (lx, cy + 0.24, 0.22, 0.10), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"图例名-{si+1}", str(s.get("name", f"系列{si+1}")), (lx + 0.28, cy + 0.16, 1.35, 0.26), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
        lx += 1.68

    px, py, pw, ph = cx + 0.72, cy + 0.68, cw - 1.05, ch - 1.25
    # Horizontal gridlines
    for g in range(5):
        gy = py + ph * (1.0 - g / 4.0)
        gv = vmin + span * g / 4.0
        shapes.append(xml_shape(seq.next(), f"横网格-{g}", (px, gy, pw, 0.012), prst="rect", fill_xml=xml_solid_fill("DCE8FA")))
        shapes.append(xml_textbox(seq.next(), f"纵刻度-{g}", f"{gv:.0f}", (cx + 0.12, gy - 0.12, 0.54, 0.24), font_name=font, font_size_pt=9.5, color_hex=BW["slate"], align="r", anchor="ctr"))

    n = max(2, len(labels))
    for i, lb in enumerate(labels):
        tx = px + pw * i / (n - 1)
        shapes.append(xml_textbox(seq.next(), f"横轴-{i+1}", str(lb), (tx - 0.34, py + ph + 0.10, 0.68, 0.26), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], align="ctr", anchor="ctr"))

    for si, s in enumerate(series[:3]):
        col = SERIES_COLORS[si % len(SERIES_COLORS)]
        vals = [float(v) for v in s.get("values", [])]
        pts = [(px + pw * i / max(1, len(vals) - 1), py + ph * (1.0 - (v - vmin) / span)) for i, v in enumerate(vals)]
        lid = seq.next()
        shapes.append(xml_custom_polygon(lid, f"折线-{si+1}", pts, fill_xml="<a:noFill/>", line_xml=xml_line(col, 2.4 if si == 0 else 1.7), closed=False))
        anim_ids.append(lid)
        for pi, (x_pt, y_pt) in enumerate(pts):
            did = seq.next()
            shapes.append(xml_shape(did, f"数据点-{si+1}-{pi+1}", (x_pt - 0.055, y_pt - 0.055, 0.11, 0.11), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(col, 2.0)))
            if si == 0 and (pi == len(pts) - 1 or pi == vals.index(max(vals))):
                shapes.append(xml_textbox(seq.next(), f"峰值标-{pi+1}", f"{vals[pi]:g}", (x_pt - 0.36, y_pt - 0.32, 0.72, 0.24), font_name=font, font_size_pt=10.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 2. bars — 分组柱状对比图
# ---------------------------------------------------------------------------
def build_bars(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.56, 11.95, 5.18
    _, card = _satin_card(seq, "分组柱图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    categories = slide.get("categories", ["Q1", "Q2", "Q3", "Q4"])
    series = slide.get("series", [{"name": "2025", "values": [30, 36, 38, 44]}, {"name": "2026", "values": [37, 45, 48, 55]}])
    all_v = [float(v) for s in series for v in s.get("values", [])]
    vmax = max(all_v) * 1.18 if all_v else 100.0

    lx = cx + 0.32
    for si, s in enumerate(series[:3]):
        col = BW["sky_soft"] if (len(series) == 2 and si == 0) else SERIES_COLORS[si % len(SERIES_COLORS)]
        shapes.append(xml_shape(seq.next(), f"柱图图例-{si+1}", (lx, cy + 0.22, 0.20, 0.14), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"柱图图例名-{si+1}", str(s.get("name", "")), (lx + 0.26, cy + 0.16, 1.4, 0.26), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
        lx += 1.72

    px, py, pw, ph = cx + 0.72, cy + 0.66, cw - 1.10, ch - 1.55
    for g in range(5):
        gy = py + ph * (1.0 - g / 4.0)
        shapes.append(xml_shape(seq.next(), f"柱网格-{g}", (px, gy, pw, 0.012), prst="rect", fill_xml=xml_solid_fill("DCE8FA")))
        shapes.append(xml_textbox(seq.next(), f"柱刻度-{g}", f"{vmax * g / 4.0:.0f}", (cx + 0.10, gy - 0.12, 0.56, 0.24), font_name=font, font_size_pt=9.5, color_hex=BW["slate"], align="r", anchor="ctr"))

    ng = max(1, len(categories))
    ns = max(1, min(3, len(series)))
    gw = pw / ng
    bar_w = min(0.56, (gw * 0.64) / ns)
    gap_s = 0.08
    for gi, cat in enumerate(categories):
        gx_center = px + gw * (gi + 0.5)
        total_bw = ns * bar_w + (ns - 1) * gap_s
        x0 = gx_center - total_bw / 2.0
        for si in range(ns):
            vals = series[si].get("values", [])
            v = float(vals[gi]) if gi < len(vals) else 0.0
            bh = max(0.08, ph * (v / vmax))
            bx = x0 + si * (bar_w + gap_s)
            by = py + ph - bh
            col = BW["sky_soft"] if (ns == 2 and si == 0) else SERIES_COLORS[si % len(SERIES_COLORS)]
            bid = seq.next()
            shapes.append(xml_shape(bid, f"柱条-{gi+1}-{si+1}", (bx, by, bar_w, bh), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(col)))
            anim_ids.append(bid)
            shapes.append(xml_textbox(seq.next(), f"柱值-{gi+1}-{si+1}", f"{v:g}", (bx - 0.08, by - 0.28, bar_w + 0.16, 0.24), font_name=font, font_size_pt=9.5, color_hex=BW["ink"] if si == ns - 1 else BW["muted"], bold=(si == ns - 1), align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"柱类目-{gi+1}", str(cat), (gx_center - gw * 0.45, py + ph + 0.08, gw * 0.90, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))

    note = str(slide.get("takeaway", "")).strip()
    if note:
        shapes.append(xml_shape(seq.next(), "底部结论条", (cx + 0.28, cy + ch - 0.52, cw - 0.56, 0.36), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(BW["tint"])))
        shapes.append(xml_textbox(seq.next(), "底部结论字", note, (cx + 0.44, cy + ch - 0.52, cw - 0.88, 0.36), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-up"


# ---------------------------------------------------------------------------
# 3. donut — 环形占比图
# ---------------------------------------------------------------------------
def build_donut(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "环形图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    items = slide.get("items", [{"label": "A", "value": 40}, {"label": "B", "value": 30}, {"label": "C", "value": 20}, {"label": "D", "value": 10}])
    tot = sum(max(0.0, float(it.get("value", 0))) for it in items) or 1.0
    rx, ry = cx + 2.35, cy + ch / 2.0 + 0.05
    outer_r, inner_r = 1.68, 1.02
    ang = -90.0
    for i, it in enumerate(items[:6]):
        v = max(0.0, float(it.get("value", 0)))
        span = 360.0 * v / tot
        col = SERIES_COLORS[i % len(SERIES_COLORS)]
        sid = seq.next()
        shapes.append(xml_ring_sector(sid, f"环扇-{i+1}", rx, ry, outer_r, inner_r, ang, ang + span - 1.2, col, line_hex="FFFFFF"))
        anim_ids.append(sid)
        ang += span

    # Inner white disc for crisp contrast
    shapes.append(xml_shape(seq.next(), "环心白底", (rx - inner_r + 0.04, ry - inner_r + 0.04, (inner_r - 0.04) * 2, (inner_r - 0.04) * 2), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
    # Center headline
    c_val = str(slide.get("center_value", f"{items[0].get('value', '')}%"))
    c_lbl = str(slide.get("center_label", items[0].get("label", "")))
    shapes.append(xml_textbox(seq.next(), "环心数值", c_val, (rx - 0.92, ry - 0.42, 1.84, 0.54), font_name=font, font_size_pt=26.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "环心标签", c_lbl, (rx - 0.92, ry + 0.14, 1.84, 0.30), font_name=font, font_size_pt=11.0, color_hex=BW["muted"], align="ctr", anchor="ctr"))

    # Legend table on right side of chart card
    lx = cx + 4.45
    lw = cw - 4.75
    ly0 = cy + 0.85
    row_h = min(0.72, (ch - 1.4) / max(1, len(items)))
    for i, it in enumerate(items[:6]):
        ry_i = ly0 + i * row_h
        col = SERIES_COLORS[i % len(SERIES_COLORS)]
        v = float(it.get("value", 0))
        pct = v / tot * 100.0
        shapes.append(xml_shape(seq.next(), f"环图例点-{i+1}", (lx, ry_i + 0.16, 0.16, 0.16), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"环图例名-{i+1}", str(it.get("label", "")), (lx + 0.26, ry_i + 0.06, lw - 1.35, 0.36), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=(i == 0), anchor="ctr"))
        disp = str(it.get("display", f"{pct:.1f}%"))
        shapes.append(xml_textbox(seq.next(), f"环图例值-{i+1}", disp, (lx + lw - 1.08, ry_i + 0.06, 1.08, 0.36), font_name=font, font_size_pt=12.0, color_hex=BW["link"] if i == 0 else BW["muted"], bold=True, align="r", anchor="ctr"))
        if i < len(items) - 1:
            shapes.append(xml_shape(seq.next(), f"环分割线-{i+1}", (lx, ry_i + row_h - 0.04, lw, 0.01), prst="rect", fill_xml=xml_solid_fill("E4EEFC")))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 4. treemap — 矩形树图
# ---------------------------------------------------------------------------
def build_treemap(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "树图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    items = sorted(slide.get("items", []), key=lambda x: float(x.get("value", 0)), reverse=True)
    if not items:
        items = [{"label": "核心业务", "value": 40}, {"label": "增值服务", "value": 25}, {"label": "AI 订阅", "value": 18}, {"label": "企业版", "value": 10}, {"label": "其他", "value": 7}]
    tot = sum(max(0.1, float(it.get("value", 1))) for it in items)

    # Simple clean recursive binary split treemap
    rects: List[Tuple[Dict[str, Any], Tuple[float, float, float, float]]] = []

    def layout(sub: List[Dict[str, Any]], box: Tuple[float, float, float, float]) -> None:
        if not sub:
            return
        x, y, w, h = box
        if len(sub) == 1:
            rects.append((sub[0], box))
            return
        s_tot = sum(max(0.1, float(it.get("value", 1))) for it in sub)
        acc = 0.0
        split = 1
        for idx, it in enumerate(sub[:-1], 1):
            acc += max(0.1, float(it.get("value", 1)))
            if acc >= s_tot * 0.45:
                split = idx
                break
        ratio = sum(max(0.1, float(it.get("value", 1))) for it in sub[:split]) / s_tot
        gap = 0.06
        if w >= h:
            w1 = max(0.4, (w - gap) * ratio)
            layout(sub[:split], (x, y, w1, h))
            layout(sub[split:], (x + w1 + gap, y, max(0.4, w - w1 - gap), h))
        else:
            h1 = max(0.4, (h - gap) * ratio)
            layout(sub[:split], (x, y, w, h1))
            layout(sub[split:], (x, y + h1 + gap, w, max(0.4, h - h1 - gap)))

    layout(items[:8], (cx + 0.24, cy + 0.24, cw - 0.48, ch - 0.48))
    palette = ["0F2A52", "1554B0", "93C5FD", "BFDBFE", "D4E6FE", "E0EEFE", "EBF3FF", "F4F8FF"]
    for i, (it, (rx, ry, rw, rh)) in enumerate(rects):
        bg = palette[min(i, len(palette) - 1)]
        fg = "FFFFFF" if i < 2 else BW["ink"]
        tid = seq.next()
        shapes.append(xml_shape(tid, f"树块-{i+1}", (rx, ry, rw, rh), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(bg)))
        anim_ids.append(tid)
        pct = float(it.get("value", 0)) / tot * 100.0
        lbl = str(it.get("label", ""))
        shapes.append(xml_textbox(seq.next(), f"树块名-{i+1}", lbl, (rx + 0.14, ry + 0.14, max(0.3, rw - 0.28), 0.34), font_name=font, font_size_pt=12.0 if rw > 1.8 else 10.5, color_hex=fg, bold=True, anchor="t"))
        shapes.append(xml_textbox(seq.next(), f"树块值-{i+1}", f"{pct:.1f}%", (rx + 0.14, ry + min(rh - 0.38, 0.52), max(0.3, rw - 0.28), 0.34), font_name=font, font_size_pt=16.0 if rw > 2.0 else 12.5, color_hex=fg, bold=True, anchor="t"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 5. slope — 斜率对比图
# ---------------------------------------------------------------------------
def build_slope(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "斜率图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    left_lbl = str(slide.get("left_period", "2025"))
    right_lbl = str(slide.get("right_period", "2026"))
    items = slide.get("items", [])
    all_v = [float(it.get("start", 0)) for it in items] + [float(it.get("end", 0)) for it in items]
    vmax = max(all_v) * 1.12 if all_v else 100.0
    vmin = min(all_v) * 0.85 if all_v else 0.0
    span = max(1e-6, vmax - vmin)

    x1, x2 = cx + 2.35, cx + cw - 2.35
    y_top, y_bot = cy + 0.82, cy + ch - 0.72
    shapes.append(xml_shape(seq.next(), "左竖轴", (x1, y_top, 0.015, y_bot - y_top), prst="rect", fill_xml=xml_solid_fill("CBDDF7")))
    shapes.append(xml_shape(seq.next(), "右竖轴", (x2, y_top, 0.015, y_bot - y_top), prst="rect", fill_xml=xml_solid_fill("CBDDF7")))
    shapes.append(xml_textbox(seq.next(), "左期名", left_lbl, (x1 - 0.75, y_bot + 0.14, 1.50, 0.30), font_name=font, font_size_pt=12.0, color_hex=BW["muted"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "右期名", right_lbl, (x2 - 0.75, y_bot + 0.14, 1.50, 0.30), font_name=font, font_size_pt=12.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr"))

    for i, it in enumerate(items[:6]):
        s_val, e_val = float(it.get("start", 0)), float(it.get("end", 0))
        y1 = y_bot - (y_bot - y_top) * (s_val - vmin) / span
        y2 = y_bot - (y_bot - y_top) * (e_val - vmin) / span
        hi = bool(it.get("highlight", i == 0))
        col = BW["accent"] if hi else "94A3B8"
        lid = seq.next()
        shapes.append(xml_custom_polygon(lid, f"斜线-{i+1}", [(x1, y1), (x2, y2)], fill_xml="<a:noFill/>", line_xml=xml_line(col, 2.8 if hi else 1.5), closed=False))
        anim_ids.append(lid)
        shapes.append(xml_shape(seq.next(), f"左点-{i+1}", (x1 - 0.06, y1 - 0.06, 0.12, 0.12), prst="ellipse", fill_xml=xml_solid_fill(col)))
        shapes.append(xml_shape(seq.next(), f"右点-{i+1}", (x2 - 0.06, y2 - 0.06, 0.12, 0.12), prst="ellipse", fill_xml=xml_solid_fill(col)))
        lbl = str(it.get("label", ""))
        shapes.append(xml_textbox(seq.next(), f"左标-{i+1}", f"{lbl} {s_val:g}", (cx + 0.18, y1 - 0.14, 2.04, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["ink"] if hi else BW["muted"], bold=hi, align="r", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"右标-{i+1}", f"{e_val:g} {lbl}", (x2 + 0.16, y2 - 0.14, 2.04, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["link"] if hi else BW["muted"], bold=hi, align="l", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 6. gauges — 仪表盘组
# ---------------------------------------------------------------------------
def build_gauges(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    items = slide.get("items", [])[:4]
    n = max(1, len(items))
    gap = 0.24
    cw = (11.95 - gap * (n - 1)) / n
    cy, ch = 1.62, 4.35
    for i, it in enumerate(items):
        x = 0.68 + i * (cw + gap)
        cid, card = _satin_card(seq, f"仪表卡-{i+1}", (x, cy, cw, ch))
        shapes.append(card)
        anim_ids.append(cid)
        pct = float(it.get("pct", 80))
        shapes.append(xml_textbox(seq.next(), f"仪表名-{i+1}", str(it.get("label", "")), (x + 0.18, cy + 0.24, cw - 0.36, 0.34), font_name=font, font_size_pt=14.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))
        gx, gy = x + cw / 2.0, cy + 1.98
        shapes.append(xml_ring_sector(seq.next(), f"仪表底环-{i+1}", gx, gy, 0.98, 0.72, 135.0, 405.0, "E2ECFA"))
        fill_deg = 270.0 * min(1.0, max(0.02, pct / 100.0))
        col = BW["accent"] if pct >= 100 else (BW["sky"] if pct >= 85 else BW["amber_bar"])
        shapes.append(xml_ring_sector(seq.next(), f"仪表弧-{i+1}", gx, gy, 0.98, 0.72, 135.0, 135.0 + fill_deg, col))
        shapes.append(xml_shape(seq.next(), f"仪表心底-{i+1}", (gx - 0.68, gy - 0.68, 1.36, 1.36), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
        shapes.append(xml_textbox(seq.next(), f"仪表值-{i+1}", f"{pct:g}%", (gx - 0.72, gy - 0.28, 1.44, 0.56), font_name=font, font_size_pt=24.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))
        status = str(it.get("status", "已达成" if pct >= 100 else "推进中"))
        bg, fg = (BW["green_bg"], BW["green"]) if pct >= 100 else (BW["tint"], BW["link"])
        shapes.append(xml_pill_badge(seq.next(), f"仪表状态-{i+1}", status, (x + cw / 2.0 - 0.68, cy + 3.16, 1.36, 0.30), bg, fg, font_name=font, font_size_pt=10.0))
        note = str(it.get("note", ""))
        if note:
            shapes.append(xml_textbox(seq.next(), f"仪表备注-{i+1}", note, (x + 0.18, cy + 3.62, cw - 0.36, 0.52), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], align="ctr", anchor="t"))

    takeaway = str(slide.get("takeaway", "")).strip()
    if takeaway:
        shapes.append(xml_shape(seq.next(), "仪表总结条", (0.68, 6.16, 11.95, 0.56), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(BW["tint"]), line_xml=xml_line(BW["border"], 0.8)))
        shapes.append(xml_textbox(seq.next(), "仪表总结字", takeaway, (0.90, 6.16, 11.50, 0.56), font_name=font, font_size_pt=11.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 7. heat — 二维热力矩阵
# ---------------------------------------------------------------------------
def build_heat(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "热力矩阵底卡", (cx, cy, cw, ch))
    shapes.append(card)

    cols = slide.get("cols", ["1月", "2月", "3月", "4月", "5月", "6月"])
    rows = slide.get("rows", [])
    vals = [float(v) for r in rows for v in r.get("values", [])]
    vmax = max(vals) if vals else 100.0
    vmin = min(vals) if vals else 0.0
    span = max(1e-6, vmax - vmin)

    lbl_w = 1.38
    gx, gy = cx + lbl_w + 0.24, cy + 0.68
    gw, gh = cw - lbl_w - 0.52, ch - 1.15
    nc, nr = max(1, len(cols)), max(1, len(rows))
    cell_w = gw / nc
    cell_h = gh / nr

    for ci, col_lbl in enumerate(cols):
        shapes.append(xml_textbox(seq.next(), f"热力列-{ci+1}", str(col_lbl), (gx + ci * cell_w, cy + 0.30, cell_w, 0.28), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], bold=True, align="ctr", anchor="ctr"))

    shades = ["EBF3FF", "D4E6FE", "A8CBFD", "60A5FA", "2563EB", "1546A8"]
    for ri, r in enumerate(rows):
        ry = gy + ri * cell_h
        shapes.append(xml_textbox(seq.next(), f"热力行-{ri+1}", str(r.get("label", "")), (cx + 0.16, ry, lbl_w, cell_h), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, align="r", anchor="ctr"))
        for ci, raw_v in enumerate(r.get("values", [])[:nc]):
            v = float(raw_v)
            ratio = (v - vmin) / span
            s_idx = min(len(shades) - 1, int(ratio * len(shades)))
            bg = shades[s_idx]
            fg = "FFFFFF" if s_idx >= 4 else BW["ink"]
            cid = seq.next()
            shapes.append(xml_shape(cid, f"热力格-{ri+1}-{ci+1}", (gx + ci * cell_w + 0.03, ry + 0.04, cell_w - 0.06, cell_h - 0.08), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(bg)))
            if ci == 0:
                anim_ids.append(cid)
            suf = str(slide.get("unit", "%"))
            shapes.append(xml_textbox(seq.next(), f"热力值-{ri+1}-{ci+1}", f"{v:g}{suf}", (gx + ci * cell_w + 0.03, ry + 0.04, cell_w - 0.06, cell_h - 0.08), font_name=font, font_size_pt=9.5, color_hex=fg, bold=(s_idx >= 4), align="ctr", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 8. calendar — 日历热力图
# ---------------------------------------------------------------------------
def build_calendar(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.56, 11.95, 3.45
    _, card = _satin_card(seq, "日历热力底卡", (cx, cy, cw, ch))
    shapes.append(card)

    weeks = int(slide.get("weeks", 24))
    grid = slide.get("grid")  # optional 7 x weeks int matrix (0..4)
    months = slide.get("months", ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"])
    gx, gy = cx + 0.85, cy + 0.62
    gw = cw - 1.15
    cell_w = gw / weeks
    cell_h = 0.34
    shades = ["EEF4FD", "C7DFFE", "7FB4FD", "2F7CF6", "0F49B8"]

    for mi, m in enumerate(months):
        mx = gx + gw * mi / len(months)
        shapes.append(xml_textbox(seq.next(), f"日历月-{mi+1}", m, (mx, cy + 0.24, gw / len(months), 0.26), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], bold=True, anchor="ctr"))

    days = ["周一", "", "周三", "", "周五", "", "周日"]
    for di, d in enumerate(days):
        if d:
            shapes.append(xml_textbox(seq.next(), f"星期-{di+1}", d, (cx + 0.16, gy + di * cell_h, 0.58, cell_h), font_name=font, font_size_pt=9.0, color_hex=BW["slate"], align="r", anchor="ctr"))
        for wi in range(weeks):
            if grid and di < len(grid) and wi < len(grid[di]):
                lvl = int(grid[di][wi])
            else:
                lvl = (wi * 3 + di * 2 + (2 if wi > weeks * 0.7 else 0)) % 5
            lvl = max(0, min(4, lvl))
            cid = seq.next()
            shapes.append(xml_shape(cid, f"日格-{di}-{wi}", (gx + wi * cell_w + 0.02, gy + di * cell_h + 0.03, max(0.08, cell_w - 0.05), cell_h - 0.06), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(shades[lvl])))
            if di == 0 and wi % 4 == 0:
                anim_ids.append(cid)

    # Bottom 3 KPI summary cards
    metrics = slide.get("metrics", [
        {"label": "年度峰值日", "value": "5,818 单", "note": "12 月冲刺期创全年新高"},
        {"label": "全年日均活跃", "value": "3,420 单", "note": "工作日显著高于周末"},
        {"label": "高负荷天数", "value": "46 天", "note": "集中于 Q4 营销与交付窗口"},
    ])
    mw = (11.95 - 0.24 * 2) / 3.0
    for i, m in enumerate(metrics[:3]):
        mx = 0.68 + i * (mw + 0.24)
        mid, mcard = _satin_card(seq, f"日历指标卡-{i+1}", (mx, 5.20, mw, 1.54))
        shapes.append(mcard)
        anim_ids.append(mid)
        shapes.append(xml_textbox(seq.next(), f"日历指标名-{i+1}", str(m.get("label", "")), (mx + 0.24, 5.36, mw - 0.48, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["muted"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"日历指标值-{i+1}", str(m.get("value", "")), (mx + 0.24, 5.68, mw - 0.48, 0.50), font_name=font, font_size_pt=24.0, color_hex=BW["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"日历指标注-{i+1}", str(m.get("note", "")), (mx + 0.24, 6.24, mw - 0.48, 0.34), font_name=font, font_size_pt=10.0, color_hex=BW["slate"], anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 9. radar — 多维雷达图
# ---------------------------------------------------------------------------
def build_radar(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "雷达图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    axes = slide.get("axes", ["性能", "安全", "成本", "交付", "扩展", "体验"])
    series = slide.get("series", [{"name": "当前方案", "values": [92, 95, 84, 90, 88, 91]}, {"name": "历史基线", "values": [68, 72, 65, 60, 70, 66]}])
    rx, ry, rad = cx + cw * 0.50, cy + ch * 0.53, 1.78
    na = max(3, len(axes))

    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = [(rx + rad * ring * math.cos(-math.pi / 2 + 2 * math.pi * i / na), ry + rad * ring * math.sin(-math.pi / 2 + 2 * math.pi * i / na)) for i in range(na)]
        shapes.append(xml_custom_polygon(seq.next(), f"雷达网-{int(ring*100)}", pts, fill_xml="<a:noFill/>", line_xml=xml_line("D4E4FA", 0.9), closed=True))

    for i, ax in enumerate(axes):
        ang = -math.pi / 2 + 2 * math.pi * i / na
        px, py = rx + rad * math.cos(ang), ry + rad * math.sin(ang)
        shapes.append(xml_custom_polygon(seq.next(), f"雷达轴-{i+1}", [(rx, ry), (px, py)], fill_xml="<a:noFill/>", line_xml=xml_line("DCE8FA", 0.8), closed=False))
        lx, ly = rx + (rad + 0.34) * math.cos(ang), ry + (rad + 0.28) * math.sin(ang)
        shapes.append(xml_textbox(seq.next(), f"雷达维-{i+1}", str(ax), (lx - 0.62, ly - 0.16, 1.24, 0.32), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))

    for si, s in enumerate(series[:2]):
        col = BW["accent"] if si == 0 else "94A3B8"
        vals = [float(v) for v in s.get("values", [])[:na]]
        pts = [(rx + rad * min(1.0, v / 100.0) * math.cos(-math.pi / 2 + 2 * math.pi * i / na), ry + rad * min(1.0, v / 100.0) * math.sin(-math.pi / 2 + 2 * math.pi * i / na)) for i, v in enumerate(vals)]
        pid = seq.next()
        shapes.append(xml_custom_polygon(pid, f"雷达面-{si+1}", pts, fill_xml=xml_solid_fill(col, 24000 if si == 0 else 14000), line_xml=xml_line(col, 2.2 if si == 0 else 1.4), closed=True))
        anim_ids.append(pid)

    # Legend top-left
    lx = cx + 0.28
    for si, s in enumerate(series[:2]):
        col = BW["accent"] if si == 0 else "94A3B8"
        shapes.append(xml_shape(seq.next(), f"雷达图例-{si+1}", (lx, cy + 0.24, 0.20, 0.12), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"雷达图例名-{si+1}", str(s.get("name", "")), (lx + 0.26, cy + 0.16, 1.4, 0.26), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
        lx += 1.72

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 10. bubble — 三维气泡散点图
# ---------------------------------------------------------------------------
def build_bubble(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "气泡图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    points = slide.get("points", [])
    px, py, pw, ph = cx + 0.78, cy + 0.56, cw - 1.15, ch - 1.15
    for g in range(5):
        gy = py + ph * (1.0 - g / 4.0)
        shapes.append(xml_shape(seq.next(), f"气泡横网-{g}", (px, gy, pw, 0.01), prst="rect", fill_xml=xml_solid_fill("DCE8FA")))
    shapes.append(xml_shape(seq.next(), "气泡纵轴", (px, py, 0.015, ph), prst="rect", fill_xml=xml_solid_fill("94A3B8")))
    shapes.append(xml_shape(seq.next(), "气泡横轴", (px, py + ph, pw, 0.015), prst="rect", fill_xml=xml_solid_fill("94A3B8")))
    shapes.append(xml_textbox(seq.next(), "X轴名", str(slide.get("x_label", "规模指标 →")), (px + pw - 2.2, py + ph + 0.14, 2.2, 0.26), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "Y轴名", str(slide.get("y_label", "↑ 质量/回报")), (px + 0.08, py - 0.30, 2.2, 0.26), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], bold=True, anchor="ctr"))

    max_s = max((float(p.get("size", 10)) for p in points), default=100.0)
    for i, pt in enumerate(points[:10]):
        xv = min(1.0, max(0.05, float(pt.get("x", 50)) / 100.0))
        yv = min(1.0, max(0.05, float(pt.get("y", 50)) / 100.0))
        sz = float(pt.get("size", 20))
        d = 0.34 + 0.68 * math.sqrt(max(0.05, sz / max_s))
        bx = px + pw * xv - d / 2.0
        by = py + ph * (1.0 - yv) - d / 2.0
        hi = bool(pt.get("highlight", i == 0))
        col = BW["accent"] if hi else BW["sky_mid"]
        bid = seq.next()
        shapes.append(xml_shape(bid, f"气泡-{i+1}", (bx, by, d, d), prst="ellipse", fill_xml=xml_solid_fill(col, 72000 if hi else 46000), line_xml=xml_line(BW["link"] if hi else col, 1.4)))
        anim_ids.append(bid)
        shapes.append(xml_textbox(seq.next(), f"气泡名-{i+1}", str(pt.get("label", "")), (bx - 0.30, by + d / 2.0 - 0.14, d + 0.60, 0.28), font_name=font, font_size_pt=9.5, color_hex="FFFFFF" if (hi and d > 0.65) else BW["ink"], bold=hi, align="ctr", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 11. pyramid — 人口/结构金字塔
# ---------------------------------------------------------------------------
def build_pyramid(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "金字塔底卡", (cx, cy, cw, ch))
    shapes.append(card)

    rows = slide.get("rows", [])
    vmax = max([float(r.get("left", 0)) for r in rows] + [float(r.get("right", 0)) for r in rows] or [25.0]) * 1.15
    mid_x = cx + cw * 0.50
    max_bw = cw * 0.34
    shapes.append(xml_textbox(seq.next(), "左组名", str(slide.get("left_label", "存量客群")), (mid_x - max_bw - 0.55, cy + 0.24, max_bw, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["link"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "右组名", str(slide.get("right_label", "新增客群")), (mid_x + 0.55, cy + 0.24, max_bw, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["green"], bold=True, align="l", anchor="ctr"))

    nr = max(1, len(rows))
    row_h = min(0.64, (ch - 0.95) / nr)
    y0 = cy + 0.66
    for i, r in enumerate(rows[:7]):
        ry = y0 + i * row_h
        lv, rv = float(r.get("left", 0)), float(r.get("right", 0))
        lw_b = max(0.10, max_bw * lv / vmax)
        rw_b = max(0.10, max_bw * rv / vmax)
        bh = min(0.36, row_h * 0.62)
        by = ry + (row_h - bh) / 2.0
        lid = seq.next()
        shapes.append(xml_shape(lid, f"左金字塔条-{i+1}", (mid_x - 0.52 - lw_b, by, lw_b, bh), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(BW["accent"] if i == 1 else BW["sky_mid"])))
        rid = seq.next()
        shapes.append(xml_shape(rid, f"右金字塔条-{i+1}", (mid_x + 0.52, by, rw_b, bh), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(BW["green_bar"] if i == 1 else "5EEAD4")))
        anim_ids.append(lid)
        shapes.append(xml_textbox(seq.next(), f"中层标-{i+1}", str(r.get("label", "")), (mid_x - 0.50, ry, 1.00, row_h), font_name=font, font_size_pt=10.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"左值-{i+1}", f"{lv:g}%", (mid_x - 0.52 - lw_b - 0.66, ry, 0.60, row_h), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], align="r", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"右值-{i+1}", f"{rv:g}%", (mid_x + 0.52 + rw_b + 0.06, ry, 0.60, row_h), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], align="l", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 12. pict — 象形图标占比图 (10x10 规整圆点阵)
# ---------------------------------------------------------------------------
def build_pict(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "象形占比底卡", (cx, cy, cw, ch))
    shapes.append(card)

    active = max(0, min(100, int(slide.get("active_count", 38))))
    gx, gy = cx + 0.55, cy + 0.55
    gw, gh = cw - 1.10, ch - 1.35
    dx, dy = gw / 10.0, gh / 10.0
    d = min(dx, dy) * 0.56
    for idx in range(100):
        r, c = divmod(idx, 10)
        is_on = idx < active
        sid = seq.next()
        shapes.append(xml_shape(sid, f"象形点-{idx+1}", (gx + c * dx + (dx - d) / 2, gy + r * dy + (dy - d) / 2, d, d), prst="ellipse", fill_xml=xml_solid_fill(BW["accent"] if is_on else "DDE8F8")))
        if is_on and idx % 10 == 0:
            anim_ids.append(sid)

    summary = str(slide.get("summary_line", f"每 100 位核心用户中，有 {active} 位已完成高阶能力激活"))
    shapes.append(xml_textbox(seq.next(), "象形结论", summary, (cx + 0.55, cy + ch - 0.62, cw - 1.10, 0.36), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 13. sankey — 桑基流向图
# ---------------------------------------------------------------------------
def build_sankey(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "桑基图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    left_nodes = slide.get("left_nodes", [{"id": "L1", "label": "存量流量", "value": 60}, {"id": "L2", "label": "新增获客", "value": 40}])
    right_nodes = slide.get("right_nodes", [{"id": "R1", "label": "标准订阅", "value": 55}, {"id": "R2", "label": "企业定制", "value": 30}, {"id": "R3", "label": "生态合作", "value": 15}])
    flows = slide.get("flows", [{"from": "L1", "to": "R1", "value": 40}, {"from": "L1", "to": "R2", "value": 20}, {"from": "L2", "to": "R1", "value": 15}, {"from": "L2", "to": "R2", "value": 10}, {"from": "L2", "to": "R3", "value": 15}])

    x1, x2 = cx + 1.85, cx + cw - 2.05
    node_w = 0.24
    y_top, y_h = cy + 0.56, ch - 1.10

    def place_col(nodes, x_pos, is_left):
        tot = sum(max(0.1, float(n.get("value", 1))) for n in nodes)
        gap = 0.16
        avail = y_h - gap * max(0, len(nodes) - 1)
        pos = {}
        cur = y_top
        for i, n in enumerate(nodes):
            nh = max(0.24, avail * float(n.get("value", 1)) / tot)
            col = SERIES_COLORS[i % len(SERIES_COLORS)]
            shapes.append(xml_shape(seq.next(), f"桑基节点-{n['id']}", (x_pos, cur, node_w, nh), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(col)))
            tx = (cx + 0.16, cur, 1.60, nh) if is_left else (x_pos + node_w + 0.12, cur, 1.78, nh)
            shapes.append(xml_textbox(seq.next(), f"桑基名-{n['id']}", f"{n.get('label','')}\n{n.get('value','')}", tx, font_name=font, font_size_pt=10.0, color_hex=BW["ink"], bold=True, align="r" if is_left else "l", anchor="ctr"))
            pos[n["id"]] = [cur, cur + nh, cur, col]  # y0, y1, cursor, col
            cur += nh + gap
        return pos

    lpos = place_col(left_nodes, x1, True)
    rpos = place_col(right_nodes, x2, False)
    ltot = {n["id"]: max(0.1, float(n.get("value", 1))) for n in left_nodes}
    rtot = {n["id"]: max(0.1, float(n.get("value", 1))) for n in right_nodes}

    for i, fl in enumerate(flows):
        fid, tid = fl.get("from"), fl.get("to")
        if fid not in lpos or tid not in rpos:
            continue
        fv = max(0.1, float(fl.get("value", 1)))
        lh = (lpos[fid][1] - lpos[fid][0]) * (fv / ltot[fid])
        rh = (rpos[tid][1] - rpos[tid][0]) * (fv / rtot[tid])
        y1a, y1b = lpos[fid][2], min(lpos[fid][1], lpos[fid][2] + lh)
        y2a, y2b = rpos[tid][2], min(rpos[tid][1], rpos[tid][2] + rh)
        lpos[fid][2] = y1b
        rpos[tid][2] = y2b
        rid = seq.next()
        shapes.append(xml_sankey_ribbon(rid, f"桑基流-{i+1}", x1 + node_w, y1a, y1b, x2, y2a, y2b, lpos[fid][3], alpha=36000))
        anim_ids.append(rid)

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 14. tilemap — 区域方块地图 (中国主要省份网格 Tile Map)
# ---------------------------------------------------------------------------
CHINA_TILES = [
    ("黑", 8, 0), ("吉", 8, 1), ("辽", 7, 2), ("蒙", 5, 1), ("新", 1, 1),
    ("京", 6, 2), ("津", 7, 3), ("冀", 6, 3), ("晋", 5, 3), ("陕", 4, 3), ("甘", 3, 2), ("青", 2, 2), ("宁", 4, 2),
    ("鲁", 7, 4), ("豫", 5, 4), ("苏", 7, 5), ("沪", 8, 5), ("皖", 6, 5), ("鄂", 5, 5), ("川", 3, 4), ("渝", 4, 5), ("藏", 1, 4),
    ("浙", 7, 6), ("赣", 6, 6), ("湘", 5, 6), ("贵", 4, 6), ("云", 3, 6),
    ("闽", 7, 7), ("粤", 6, 7), ("桂", 5, 7), ("琼", 5, 8),
]


def build_tilemap(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "方块地图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    scores = slide.get("values") or {"粤": 98, "京": 92, "沪": 90, "浙": 85, "苏": 82, "川": 74, "鲁": 68, "鄂": 62, "闽": 58, "湘": 52}
    tile_s = 0.46
    gap = 0.05
    ox = cx + (cw - 9 * (tile_s + gap)) / 2.0
    oy = cy + 0.36
    shades = ["EBF3FF", "C7DFFE", "93C5FD", "1554B0", "0F2A52"]

    for i, (prov, col_i, row_i) in enumerate(CHINA_TILES):
        v = float(scores.get(prov, 20))
        lvl = min(4, max(0, int(v / 22)))
        bg = shades[lvl]
        fg = "FFFFFF" if lvl >= 3 else BW["ink"]
        tid = seq.next()
        tx, ty = ox + col_i * (tile_s + gap), oy + row_i * (tile_s + gap)
        shapes.append(xml_shape(tid, f"省格-{prov}", (tx, ty, tile_s, tile_s), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(bg)))
        if lvl >= 3:
            anim_ids.append(tid)
        shapes.append(xml_textbox(seq.next(), f"省名-{prov}", prov, (tx, ty, tile_s, tile_s), font_name=font, font_size_pt=10.5, color_hex=fg, bold=(lvl >= 3), align="ctr", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 15. wordcloud — 年度关键词词云 (防重叠有序网格排版)
# ---------------------------------------------------------------------------
def build_wordcloud(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "词云底卡", (cx, cy, cw, ch))
    shapes.append(card)

    words = slide.get("words", [
        {"text": "云原生底座", "weight": 100}, {"text": "AI 工程化", "weight": 92}, {"text": "标准化交付", "weight": 86},
        {"text": "高可用 SLA", "weight": 78}, {"text": "弹性算力", "weight": 72}, {"text": "可观测闭环", "weight": 68},
        {"text": "成本治理", "weight": 62}, {"text": "零配置流水线", "weight": 58}, {"text": "双模式演进", "weight": 52},
    ])
    # Deterministic collision-free 3x3 weighted layout
    slots = [
        (0.32, 0.36, 0.36, 0.28, 30.0, "0F2A52"),
        (0.06, 0.14, 0.34, 0.20, 22.0, "1554B0"),
        (0.58, 0.12, 0.36, 0.20, 22.0, "1554B0"),
        (0.05, 0.40, 0.26, 0.18, 17.0, "1554B0"),
        (0.70, 0.42, 0.26, 0.18, 17.0, "1554B0"),
        (0.10, 0.68, 0.30, 0.18, 19.0, "0F2A52"),
        (0.46, 0.70, 0.28, 0.18, 16.0, "4E678A"),
        (0.74, 0.70, 0.22, 0.16, 14.0, "4E678A"),
        (0.36, 0.12, 0.22, 0.16, 14.0, "4E678A"),
    ]
    for i, w in enumerate(words[:len(slots)]):
        rx, ry, rw, rh, pt, col = slots[i]
        wid = seq.next()
        shapes.append(
            xml_textbox(
                wid, f"热词-{i+1}", str(w.get("text", "")),
                (cx + cw * rx, cy + ch * ry, cw * rw, ch * rh),
                font_name=font, font_size_pt=pt, color_hex=col, bold=(i < 6), align="ctr", anchor="ctr",
            )
        )
        anim_ids.append(wid)

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 16. table — 多列数据明细表 (带迷你条形图)
# ---------------------------------------------------------------------------
def build_table(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.56, 11.95, 5.18
    _, card = _satin_card(seq, "明细表底卡", (cx, cy, cw, ch))
    shapes.append(card)

    headers = slide.get("headers", ["排名", "业务线", "核心指标", "达成率", "趋势"])
    rows = slide.get("rows", [])
    nc = max(2, len(headers))
    col_w = (cw - 0.48) / nc
    tx0 = cx + 0.24
    # Header bar
    shapes.append(xml_shape(seq.next(), "表头底", (tx0, cy + 0.24, cw - 0.48, 0.46), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(BW["tint"])))
    for ci, h in enumerate(headers):
        shapes.append(xml_textbox(seq.next(), f"表头-{ci+1}", str(h), (tx0 + ci * col_w + 0.08, cy + 0.24, col_w - 0.16, 0.46), font_name=font, font_size_pt=11.0, color_hex=BW["link"], bold=True, align="l" if ci < 2 else "r", anchor="ctr"))

    nr = max(1, min(7, len(rows)))
    rh = min(0.60, (ch - 0.96) / nr)
    for ri, row in enumerate(rows[:7]):
        ry = cy + 0.78 + ri * rh
        hi = bool(row.get("highlight", ri == 0))
        if hi or ri % 2 == 1:
            rid = seq.next()
            shapes.append(xml_shape(rid, f"表行底-{ri+1}", (tx0, ry + 0.03, cw - 0.48, rh - 0.06), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill("EBF3FF" if hi else "F8FBFF")))
            anim_ids.append(rid)
        cells = row.get("cells", [])
        for ci, val in enumerate(cells[:nc]):
            shapes.append(xml_textbox(seq.next(), f"表值-{ri+1}-{ci+1}", str(val), (tx0 + ci * col_w + 0.08, ry, col_w - 0.16, rh), font_name=font, font_size_pt=11.0, color_hex=BW["link"] if (hi and ci in (1, 2)) else BW["ink"], bold=(hi or ci == 0), align="l" if ci < 2 else "r", anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 17. gantt — 项目甘特图排期
# ---------------------------------------------------------------------------
def build_gantt(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.56, 11.95, 5.18
    _, card = _satin_card(seq, "甘特图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    periods = slide.get("periods", ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"])
    tasks = slide.get("tasks", [])
    lbl_w = 2.45
    gx, gy = cx + lbl_w + 0.24, cy + 0.68
    gw, gh = cw - lbl_w - 0.56, ch - 0.96
    np = max(1, len(periods))
    pw = gw / np

    for pi, p in enumerate(periods):
        shapes.append(xml_textbox(seq.next(), f"甘特月-{pi+1}", str(p), (gx + pi * pw, cy + 0.26, pw, 0.30), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"甘特竖线-{pi+1}", (gx + pi * pw, gy, 0.01, gh), prst="rect", fill_xml=xml_solid_fill("E4EEFC")))

    nt = max(1, min(8, len(tasks)))
    rh = gh / nt
    for ti, t in enumerate(tasks[:8]):
        ry = gy + ti * rh
        shapes.append(xml_textbox(seq.next(), f"任务名-{ti+1}", str(t.get("label", "")), (cx + 0.20, ry, lbl_w, rh), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, align="r", anchor="ctr"))
        s_idx = max(0.0, float(t.get("start", 0)))
        dur = max(0.5, float(t.get("duration", 2)))
        bx = gx + s_idx * pw
        bw_bar = min(gw - (bx - gx), dur * pw)
        bh = min(0.32, rh * 0.58)
        by = ry + (rh - bh) / 2.0
        hi = bool(t.get("highlight", ti < 2))
        col = BW["link"] if hi else "BFDBFE"
        fg_g = "FFFFFF" if hi else BW["ink"]
        bid = seq.next()
        shapes.append(xml_shape(bid, f"甘特条-{ti+1}", (bx, by, max(0.35, bw_bar), bh), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(col)))
        anim_ids.append(bid)
        note = str(t.get("tag", ""))
        if note:
            shapes.append(xml_textbox(seq.next(), f"甘特标-{ti+1}", note, (bx + 0.08, by, max(0.25, bw_bar - 0.16), bh), font_name=font, font_size_pt=9.0, color_hex=fg_g, bold=True, align="ctr", anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 18. dash — 多卡综合经营快报
# ---------------------------------------------------------------------------
def build_dash(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    kpis = slide.get("kpis", [])[:4]
    n = max(1, len(kpis))
    gap = 0.20
    kw = (11.95 - gap * (n - 1)) / n
    for i, k in enumerate(kpis):
        x = 0.68 + i * (kw + gap)
        hi = i == 0
        cid = seq.next()
        if hi:
            shapes.append(xml_shape(cid, f"快报主卡-{i+1}", (x, 1.56, kw, 1.38), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, card = _satin_card(seq, f"快报副卡-{i+1}", (x, 1.56, kw, 1.38))
            shapes.append(card)
        anim_ids.append(cid)
        fg_main = "FFFFFF" if hi else BW["link"]
        fg_sub = "FFFFFF" if hi else BW["muted"]
        shapes.append(xml_textbox(seq.next(), f"快报名-{i+1}", str(k.get("label", "")), (x + 0.20, 1.70, kw - 0.40, 0.26), font_name=font, font_size_pt=10.5, color_hex=fg_sub, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"快报值-{i+1}", str(k.get("value", "")), (x + 0.20, 2.00, kw - 0.40, 0.48), font_name=font, font_size_pt=24.0, color_hex=fg_main, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"快报幅-{i+1}", str(k.get("delta", "")), (x + 0.20, 2.54, kw - 0.40, 0.26), font_name=font, font_size_pt=10.0, color_hex=fg_sub, anchor="ctr"))

    # Bottom 3 mini-panels: left trend, mid donut, right top list
    py, ph = 3.16, 3.58
    pw = (11.95 - 0.24 * 2) / 3.0
    # Left panel: mini line
    p1x = 0.68
    _, c1 = _satin_card(seq, "快报趋势卡", (p1x, py, pw, ph))
    shapes.append(c1)
    shapes.append(xml_textbox(seq.next(), "快报趋势标", str(slide.get("trend_title", "月度走势")), (p1x + 0.22, py + 0.20, pw - 0.44, 0.30), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    tvals = [float(v) for v in slide.get("trend_values", [32, 38, 41, 46, 52, 58, 64])]
    tvmax = max(tvals) * 1.15 if tvals else 100.0
    pts = [(p1x + 0.28 + (pw - 0.56) * i / max(1, len(tvals) - 1), py + ph - 0.45 - (ph - 1.20) * v / tvmax) for i, v in enumerate(tvals)]
    shapes.append(xml_custom_polygon(seq.next(), "快报折线", pts, fill_xml="<a:noFill/>", line_xml=xml_line(BW["accent"], 2.2), closed=False))

    # Mid panel: mini donut
    p2x = 0.68 + pw + 0.24
    _, c2 = _satin_card(seq, "快报构成卡", (p2x, py, pw, ph))
    shapes.append(c2)
    shapes.append(xml_textbox(seq.next(), "快报构成标", str(slide.get("mix_title", "业务构成")), (p2x + 0.22, py + 0.20, pw - 0.44, 0.30), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    mix = slide.get("mix", [{"label": "全托管", "value": 46}, {"label": "半托管", "value": 34}, {"label": "增值", "value": 20}])
    mtot = sum(float(m.get("value", 1)) for m in mix) or 1.0
    ang = -90.0
    for i, m in enumerate(mix[:4]):
        sp = 360.0 * float(m.get("value", 1)) / mtot
        shapes.append(xml_ring_sector(seq.next(), f"快报环-{i+1}", p2x + pw / 2.0, py + 1.85, 0.92, 0.54, ang, ang + sp - 1.5, SERIES_COLORS[i % len(SERIES_COLORS)]))
        ang += sp
    shapes.append(xml_textbox(seq.next(), "快报环心", str(slide.get("mix_center", "100%")), (p2x + pw / 2.0 - 0.52, py + 1.62, 1.04, 0.46), font_name=font, font_size_pt=16.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))

    # Right panel: top list
    p3x = 0.68 + (pw + 0.24) * 2
    _, c3 = _satin_card(seq, "快报榜单卡", (p3x, py, pw, ph))
    shapes.append(c3)
    shapes.append(xml_textbox(seq.next(), "快报榜单标", str(slide.get("top_title", "热门项目 Top 4")), (p3x + 0.22, py + 0.20, pw - 0.44, 0.30), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    tops = slide.get("tops", [{"label": "核心交易网关", "value": "99.99%"}, {"label": "AI 推理平台", "value": "+83%"}, {"label": "统一可观测", "value": "100%"}, {"label": "弹性算力池", "value": "-38%"}])
    for i, t in enumerate(tops[:4]):
        ty = py + 0.72 + i * 0.66
        shapes.append(xml_textbox(seq.next(), f"榜名-{i+1}", f"0{i+1}  {t.get('label','')}", (p3x + 0.22, ty, pw - 1.35, 0.44), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], bold=(i == 0), anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"榜值-{i+1}", str(t.get("value", "")), (p3x + pw - 1.15, ty, 0.93, 0.44), font_name=font, font_size_pt=11.5, color_hex=BW["link"], bold=True, align="r", anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 19. insight — 数据洞察页
# ---------------------------------------------------------------------------
def build_insight(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    # Left visual hero accent block
    lid = seq.next()
    shapes.append(xml_shape(lid, "洞察视觉块", (0.68, 1.62, 4.10, 5.08), prst="roundRect", radius_in=0.18, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 225), effect_xml=xml_blue_shadow()))
    anim_ids.append(lid)
    shapes.append(xml_textbox(seq.next(), "洞察大标", str(slide.get("hero_stat", "43%")), (0.98, 2.55, 3.50, 1.40), font_name=font, font_size_pt=72.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "洞察大标注", str(slide.get("hero_label", "核心增长贡献占比")), (0.98, 4.05, 3.50, 0.52), font_name=font, font_size_pt=15.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))

    # Right headline + narrative + 3 evidence cards
    rx, rw = 5.10, 7.53
    shapes.append(xml_textbox(seq.next(), "洞察主观点", str(slide.get("statement", "增长引擎正从存量扩容切换至 AI 智能化驱动")), (rx, 1.72, rw, 1.20), font_name=font, font_size_pt=26.0, color_hex=BW["ink"], bold=True, line_spacing_pct=125000, anchor="t"))
    shapes.append(xml_textbox(seq.next(), "洞察详述", str(slide.get("detail", "")), (rx, 3.04, rw, 1.20), font_name=font, font_size_pt=13.0, color_hex=BW["muted"], line_spacing_pct=142000, anchor="t"))

    evids = slide.get("evidence", [])[:3]
    ew = (rw - 0.20 * 2) / 3.0
    for i, ev in enumerate(evids):
        ex = rx + i * (ew + 0.20)
        eid, card = _satin_card(seq, f"佐证卡-{i+1}", (ex, 4.66, ew, 2.04))
        shapes.append(card)
        anim_ids.append(eid)
        shapes.append(xml_textbox(seq.next(), f"佐证值-{i+1}", str(ev.get("value", "")), (ex + 0.20, 4.92, ew - 0.40, 0.62), font_name=font, font_size_pt=26.0, color_hex=BW["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"佐证名-{i+1}", str(ev.get("label", "")), (ex + 0.20, 5.62, ew - 0.40, 0.34), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, anchor="t"))
        shapes.append(xml_textbox(seq.next(), f"佐证注-{i+1}", str(ev.get("note", "")), (ex + 0.20, 6.02, ew - 0.40, 0.48), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 20. flow — 横向业务流程图
# ---------------------------------------------------------------------------
def build_flow(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    steps = slide.get("steps", [])[:5]
    n = max(1, len(steps))
    gap = 0.28
    sw = (11.95 - gap * (n - 1)) / n
    sy, sh = 1.68, 2.55

    for i, st in enumerate(steps):
        x = 0.68 + i * (sw + gap)
        hi = bool(st.get("highlight", i == 0))
        sid = seq.next()
        if hi:
            shapes.append(xml_shape(sid, f"流程卡-{i+1}", (x, sy, sw, sh), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, card = _satin_card(seq, f"流程卡-{i+1}", (x, sy, sw, sh))
            shapes.append(card)
        anim_ids.append(sid)
        fg_t = "FFFFFF" if hi else BW["ink"]
        fg_m = "FFFFFF" if hi else BW["muted"]
        shapes.append(xml_textbox(seq.next(), f"流程号-{i+1}", f"STEP 0{i+1}", (x + 0.18, sy + 0.22, sw - 0.36, 0.26), font_name=font, font_size_pt=10.0, color_hex=fg_m, bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程名-{i+1}", str(st.get("title", "")), (x + 0.16, sy + 0.62, sw - 0.32, 0.44), font_name=font, font_size_pt=15.0, color_hex=fg_t, bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程耗时-{i+1}", str(st.get("metric", "")), (x + 0.16, sy + 1.14, sw - 0.32, 0.44), font_name=font, font_size_pt=20.0, color_hex="FFFFFF" if hi else BW["link"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程说-{i+1}", str(st.get("desc", "")), (x + 0.16, sy + 1.68, sw - 0.32, 0.68), font_name=font, font_size_pt=10.0, color_hex=fg_m, align="ctr", anchor="t"))
        if i < n - 1:
            shapes.append(xml_textbox(seq.next(), f"流向箭头-{i+1}", "→", (x + sw, sy + sh / 2.0 - 0.18, gap, 0.36), font_name=font, font_size_pt=16.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr"))

    # Bottom detail card
    _, bcard = _satin_card(seq, "流程细节卡", (0.68, 4.52, 11.95, 2.22))
    shapes.append(bcard)
    shapes.append(xml_textbox(seq.next(), "流程细节标", str(slide.get("detail_title", "关键工程保障机制")), (0.96, 4.74, 11.4, 0.36), font_name=font, font_size_pt=14.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    pts = slide.get("highlights", [])[:3]
    pw = (11.40 - 0.24 * 2) / 3.0
    for i, p in enumerate(pts):
        px = 0.96 + i * (pw + 0.24)
        shapes.append(xml_shape(seq.next(), f"流程要点底-{i+1}", (px, 5.24, pw, 1.24), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(BW["tint"])))
        shapes.append(xml_textbox(seq.next(), f"流程要点名-{i+1}", str(p.get("title", "")), (px + 0.18, 5.36, pw - 0.36, 0.32), font_name=font, font_size_pt=12.0, color_hex=BW["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程要点说-{i+1}", str(p.get("body", "")), (px + 0.18, 5.72, pw - 0.36, 0.66), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 21. org — 组织架构图
# ---------------------------------------------------------------------------
def build_org(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.56, 11.95, 5.18
    _, card = _satin_card(seq, "组织架构底卡", (cx, cy, cw, ch))
    shapes.append(card)

    root = slide.get("root", {"name": "技术与平台委员会", "count": "总计 420 人"})
    depts = slide.get("departments", [])[:6]
    # Root node
    rw, rh = 3.20, 0.86
    rx = cx + (cw - rw) / 2.0
    ry = cy + 0.38
    rid = seq.next()
    shapes.append(xml_shape(rid, "组织根节点", (rx, ry, rw, rh), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
    anim_ids.append(rid)
    shapes.append(xml_textbox(seq.next(), "组织根名", str(root.get("name", "")), (rx + 0.16, ry + 0.12, rw - 0.32, 0.34), font_name=font, font_size_pt=14.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "组织根数", str(root.get("count", "")), (rx + 0.16, ry + 0.48, rw - 0.32, 0.28), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", align="ctr", anchor="ctr"))

    # Connector tree
    nd = max(1, len(depts))
    gap = 0.18
    dw = (cw - 0.56 - gap * (nd - 1)) / nd
    dx0 = cx + 0.28
    mid_y = ry + rh + 0.42
    shapes.append(xml_shape(seq.next(), "组织主干", (cx + cw / 2.0 - 0.01, ry + rh, 0.02, 0.42), prst="rect", fill_xml=xml_solid_fill("93C5FD")))
    if nd > 1:
        x_first = dx0 + dw / 2.0
        x_last = dx0 + (nd - 1) * (dw + gap) + dw / 2.0
        shapes.append(xml_shape(seq.next(), "组织横杠", (x_first, mid_y, x_last - x_first, 0.02), prst="rect", fill_xml=xml_solid_fill("93C5FD")))

    dy = mid_y + 0.40
    dh = 2.08
    for i, d in enumerate(depts):
        x = dx0 + i * (dw + gap)
        shapes.append(xml_shape(seq.next(), f"组织分支-{i+1}", (x + dw / 2.0 - 0.01, mid_y, 0.02, 0.40), prst="rect", fill_xml=xml_solid_fill("93C5FD")))
        hi = bool(d.get("highlight", i == 0))
        did = seq.next()
        shapes.append(xml_shape(did, f"部门卡-{i+1}", (x, dy, dw, dh), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill("EBF3FF" if hi else "FFFFFF"), line_xml=xml_line(BW["accent"] if hi else BW["border"], 1.2 if hi else 0.9)))
        anim_ids.append(did)
        shapes.append(xml_textbox(seq.next(), f"部门名-{i+1}", str(d.get("name", "")), (x + 0.12, dy + 0.18, dw - 0.24, 0.44), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"部门数-{i+1}", str(d.get("count", "")), (x + 0.12, dy + 0.68, dw - 0.24, 0.44), font_name=font, font_size_pt=20.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"部门责-{i+1}", str(d.get("role", "")), (x + 0.12, dy + 1.18, dw - 0.24, 0.78), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], align="ctr", anchor="t"))

    # Bottom composition bar
    tot_n = sum(max(1, int(d.get("headcount", 10))) for d in depts)
    bx, by, bw_all, bh_all = cx + 0.28, cy + ch - 0.62, cw - 0.56, 0.34
    cur = bx
    for i, d in enumerate(depts):
        seg_w = bw_all * max(1, int(d.get("headcount", 10))) / tot_n
        org_cols = ["0F2A52", "1554B0", "146A45", "3B5B8F", "4E678A", "0B3EA8"]
        shapes.append(xml_shape(seq.next(), f"人员占比段-{i+1}", (cur, by, max(0.2, seg_w - 0.03), bh_all), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(org_cols[i % len(org_cols)])))
        if seg_w > 0.85:
            shapes.append(xml_textbox(seq.next(), f"人员占比字-{i+1}", f"{int(d.get('headcount',0))/tot_n*100:.0f}%", (cur, by, seg_w - 0.03, bh_all), font_name=font, font_size_pt=9.5, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
        cur += seg_w
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 22. risk — 风险评估矩阵 (概率 × 影响)
# ---------------------------------------------------------------------------
def build_risk(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "风险矩阵底卡", (cx, cy, cw, ch))
    shapes.append(card)

    px, py, pw, ph = cx + 0.72, cy + 0.42, cw - 1.05, ch - 0.96
    # 2x2 zones (top-right = high risk soft red tint)
    hw, hh = pw / 2.0, ph / 2.0
    shapes.append(xml_shape(seq.next(), "低风险区", (px, py + hh, hw, hh), prst="rect", fill_xml=xml_solid_fill("F4F8FF")))
    shapes.append(xml_shape(seq.next(), "中风险区A", (px, py, hw, hh), prst="rect", fill_xml=xml_solid_fill("EEF4FD")))
    shapes.append(xml_shape(seq.next(), "中风险区B", (px + hw, py + hh, hw, hh), prst="rect", fill_xml=xml_solid_fill("FEF7E6")))
    shapes.append(xml_shape(seq.next(), "高风险管控区", (px + hw, py, hw, hh), prst="rect", fill_xml=xml_solid_fill("FEECEF")))
    shapes.append(xml_textbox(seq.next(), "高危标签", "重点管控区", (px + pw - 1.35, py + 0.12, 1.25, 0.28), font_name=font, font_size_pt=10.0, color_hex=BW["red"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "风险X轴", "发生可能性 →", (px + pw - 1.8, py + ph + 0.10, 1.8, 0.26), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "风险Y轴", "↑ 业务影响", (cx + 0.08, py, 0.58, 0.72), font_name=font, font_size_pt=9.5, color_hex=BW["muted"], bold=True, align="ctr", anchor="t"))

    for i, r in enumerate(slide.get("risks", [])[:8], 1):
        xv = min(0.92, max(0.08, float(r.get("prob", 50)) / 100.0))
        yv = min(0.92, max(0.08, float(r.get("impact", 50)) / 100.0))
        is_hi = xv >= 0.5 and yv >= 0.5
        col = BW["red"] if is_hi else (BW["amber"] if (xv >= 0.5 or yv >= 0.5) else BW["link"])
        rx, ry = px + pw * xv, py + ph * (1.0 - yv)
        rid = seq.next()
        shapes.append(xml_shape(rid, f"风险点-{i}", (rx - 0.20, ry - 0.20, 0.40, 0.40), prst="ellipse", fill_xml=xml_solid_fill(col), line_xml=xml_line("FFFFFF", 1.5)))
        anim_ids.append(rid)
        shapes.append(xml_textbox(seq.next(), f"风险号-{i}", str(i), (rx - 0.20, ry - 0.20, 0.40, 0.40), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"风险名-{i}", str(r.get("label", "")), (rx - 0.75, ry + 0.22, 1.50, 0.26), font_name=font, font_size_pt=9.5, color_hex=BW["ink"], bold=is_hi, align="ctr", anchor="ctr"))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 23. persona — 用户画像卡
# ---------------------------------------------------------------------------
def build_persona(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    # Left profile card
    lx, ly, lw, lh = 0.68, 1.56, 4.35, 5.18
    lid, lcard = _satin_card(seq, "画像档案卡", (lx, ly, lw, lh))
    shapes.append(lcard)
    anim_ids.append(lid)
    shapes.append(xml_shape(seq.next(), "画像头底", (lx + 0.24, ly + 0.24, lw - 0.48, 1.18), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270)))
    shapes.append(xml_textbox(seq.next(), "画像姓名", str(slide.get("name", "典型用户画像")), (lx + 0.44, ly + 0.36, lw - 0.88, 0.42), font_name=font, font_size_pt=18.0, color_hex="FFFFFF", bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "画像身份", str(slide.get("role", "核心业务负责人 · 28–38 岁")), (lx + 0.44, ly + 0.82, lw - 0.88, 0.40), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", anchor="ctr"))
    quote = str(slide.get("quote", "“希望能快速复用标准能力，把精力集中在核心业务创新。”"))
    shapes.append(xml_shape(seq.next(), "画像语录底", (lx + 0.24, ly + 1.58, lw - 0.48, 0.86), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(BW["tint"])))
    shapes.append(xml_textbox(seq.next(), "画像语录", quote, (lx + 0.40, ly + 1.66, lw - 0.80, 0.70), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], anchor="ctr"))

    # Traits progress bars
    traits = slide.get("traits", [{"label": "使用频率", "score": 88}, {"label": "自动化依赖", "score": 82}, {"label": "安全合规要求", "score": 94}, {"label": "成本敏感度", "score": 76}])
    for i, tr in enumerate(traits[:4]):
        ty = ly + 2.66 + i * 0.56
        sc = min(100, max(5, int(tr.get("score", 70))))
        shapes.append(xml_textbox(seq.next(), f"特征名-{i+1}", str(tr.get("label", "")), (lx + 0.24, ty, 2.2, 0.24), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"特征分-{i+1}", f"{sc}", (lx + lw - 0.90, ty, 0.66, 0.24), font_name=font, font_size_pt=10.5, color_hex=BW["link"], bold=True, align="r", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"特征轨-{i+1}", (lx + 0.24, ty + 0.30, lw - 0.48, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("E2ECFA")))
        shapes.append(xml_shape(seq.next(), f"特征条-{i+1}", (lx + 0.24, ty + 0.30, (lw - 0.48) * sc / 100.0, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(BW["accent"])))

    # Right side: top 3 KPIs + core needs card
    rx, rw = 5.27, 7.36
    pkpis = slide.get("kpis", [{"label": "月均使用", "value": "17 次"}, {"label": "单次提效", "value": "42%"}, {"label": "客群占比", "value": "28%"}])
    kw = (rw - 0.20 * 2) / 3.0
    for i, k in enumerate(pkpis[:3]):
        kx = rx + i * (kw + 0.20)
        kid, kcard = _satin_card(seq, f"画像指标-{i+1}", (kx, ly, kw, 1.30))
        shapes.append(kcard)
        anim_ids.append(kid)
        shapes.append(xml_textbox(seq.next(), f"画像指标名-{i+1}", str(k.get("label", "")), (kx + 0.20, ly + 0.20, kw - 0.40, 0.28), font_name=font, font_size_pt=10.5, color_hex=BW["muted"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"画像指标值-{i+1}", str(k.get("value", "")), (kx + 0.20, ly + 0.56, kw - 0.40, 0.52), font_name=font, font_size_pt=24.0, color_hex=BW["link"], bold=True, anchor="ctr"))

    _, ncard = _satin_card(seq, "核心需求卡", (rx, ly + 1.52, rw, 3.66))
    shapes.append(ncard)
    shapes.append(xml_textbox(seq.next(), "需求卡标", "核心诉求与高频场景", (rx + 0.26, ly + 1.74, rw - 0.52, 0.34), font_name=font, font_size_pt=14.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    needs = slide.get("needs", [])[:4]
    for i, nd in enumerate(needs):
        ny = ly + 2.24 + i * 0.68
        shapes.append(xml_pill_badge(seq.next(), f"需求号-{i+1}", f"0{i+1}", (rx + 0.26, ny + 0.08, 0.46, 0.36), BW["accent"], "FFFFFF", font_name=font, font_size_pt=10.5))
        shapes.append(xml_textbox(seq.next(), f"需求文-{i+1}", str(nd), (rx + 0.86, ny, rw - 1.12, 0.52), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 24. journey — 用户旅程图
# ---------------------------------------------------------------------------
def build_journey(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    stages = slide.get("stages", [])[:6]
    n = max(2, len(stages))
    cx, cy, cw, ch = 0.68, 1.56, 11.95, 2.75
    _, card = _satin_card(seq, "旅程情绪曲线卡", (cx, cy, cw, ch))
    shapes.append(card)

    # Emotion polyline
    px, pw = cx + 0.85, cw - 1.70
    y_top, y_bot = cy + 0.65, cy + ch - 0.72
    pts = []
    for i, st in enumerate(stages):
        sc = float(st.get("score", 0))  # -2 .. +2
        nx = px + pw * i / (n - 1)
        ny = y_bot - (y_bot - y_top) * ((sc + 2.0) / 4.0)
        pts.append((nx, ny))
    lid = seq.next()
    shapes.append(xml_custom_polygon(lid, "情绪曲线", pts, fill_xml="<a:noFill/>", line_xml=xml_line(BW["accent"], 2.4), closed=False))
    anim_ids.append(lid)

    for i, (st, (nx, ny)) in enumerate(zip(stages, pts)):
        sc = float(st.get("score", 0))
        col = BW["red_bar"] if sc < 0 else (BW["green_bar"] if sc > 0.8 else BW["accent"])
        did = seq.next()
        shapes.append(xml_shape(did, f"旅程点-{i+1}", (nx - 0.14, ny - 0.14, 0.28, 0.28), prst="ellipse", fill_xml=xml_solid_fill(col), line_xml=xml_line("FFFFFF", 1.8)))
        anim_ids.append(did)
        shapes.append(xml_textbox(seq.next(), f"旅程阶段-{i+1}", str(st.get("name", "")), (nx - 0.72, cy + ch - 0.46, 1.44, 0.30), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))

    # Bottom 3 cards: touchpoint / pain point / action
    cols = slide.get("panels", [
        {"title": "关键触点", "body": "从搜索接入到首次部署上线，全链路 6 个核心节点已打通监控。"},
        {"title": "核心痛点", "body": "配置校验与环境审批环节体验落差最大，需压缩人工等待耗时。"},
        {"title": "改进机会", "body": "引入一键模板脚手架与自动体检门禁，将冷启动周期缩短 50%。"},
    ])
    bw = (11.95 - 0.24 * 2) / 3.0
    for i, p in enumerate(cols[:3]):
        bx = 0.68 + i * (bw + 0.24)
        pid, pcard = _satin_card(seq, f"旅程下卡-{i+1}", (bx, 4.52, bw, 2.22))
        shapes.append(pcard)
        anim_ids.append(pid)
        shapes.append(xml_pill_badge(seq.next(), f"旅程标-{i+1}", str(p.get("title", "")), (bx + 0.24, 4.74, 1.45, 0.30), BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=10.5))
        shapes.append(xml_textbox(seq.next(), f"旅程文-{i+1}", str(p.get("body", "")), (bx + 0.24, 5.20, bw - 0.48, 1.32), font_name=font, font_size_pt=11.5, color_hex=BW["muted"], line_spacing_pct=140000, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 25. cases — 标杆案例展示卡
# ---------------------------------------------------------------------------
def build_cases(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cards = slide.get("cases", [])[:4]
    n = max(1, len(cards))
    gap = 0.20
    cw = (11.95 - gap * (n - 1)) / n
    for i, c in enumerate(cards):
        x = 0.68 + i * (cw + gap)
        hi = i == 0
        cid = seq.next()
        if hi:
            shapes.append(xml_shape(cid, f"案例主卡-{i+1}", (x, 1.56, cw, 1.85), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, card = _satin_card(seq, f"案例卡-{i+1}", (x, 1.56, cw, 1.85))
            shapes.append(card)
        anim_ids.append(cid)
        fg_m = "FFFFFF" if hi else BW["ink"]
        fg_s = "FFFFFF" if hi else BW["muted"]
        shapes.append(xml_textbox(seq.next(), f"案例行业-{i+1}", str(c.get("industry", "")), (x + 0.20, 1.72, cw - 0.40, 0.26), font_name=font, font_size_pt=10.0, color_hex=fg_s, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"案例客户-{i+1}", str(c.get("client", "")), (x + 0.20, 2.00, cw - 0.40, 0.30), font_name=font, font_size_pt=12.5, color_hex=fg_m, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"案例数-{i+1}", str(c.get("metric", "")), (x + 0.20, 2.38, cw - 0.40, 0.56), font_name=font, font_size_pt=26.0, color_hex="FFFFFF" if hi else BW["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"案例注-{i+1}", str(c.get("metric_label", "")), (x + 0.20, 2.98, cw - 0.40, 0.28), font_name=font, font_size_pt=10.0, color_hex=fg_s, anchor="ctr"))

    # Bottom 3-step story: Challenge / Approach / Result
    _, scard = _satin_card(seq, "案例拆解卡", (0.68, 3.66, 11.95, 3.08))
    shapes.append(scard)
    story = slide.get("story", [
        {"tag": "01 课题", "body": "多分支机构分散部署，环境配置差异导致上线周期长达 2 周。"},
        {"tag": "02 做法", "body": "落地统一云原生标准底座与双模式迁移方案，自动化接管发布流水线。"},
        {"tag": "03 成果", "body": "上线耗时缩减 62%，核心服务全年零重大故障，快速复制至 18 个系统。"},
    ])
    sw = (11.35 - 0.24 * 2) / 3.0
    for i, st in enumerate(story[:3]):
        sx = 0.98 + i * (sw + 0.24)
        shapes.append(xml_pill_badge(seq.next(), f"拆解标-{i+1}", str(st.get("tag", "")), (sx, 3.96, 1.32, 0.32), BW["accent"] if i == 2 else BW["tint"], "FFFFFF" if i == 2 else BW["link"], font_name=font, font_size_pt=10.5))
        shapes.append(xml_textbox(seq.next(), f"拆解文-{i+1}", str(st.get("body", "")), (sx, 4.46, sw, 1.98), font_name=font, font_size_pt=12.5, color_hex=BW["ink"] if i == 2 else BW["muted"], bold=(i == 2), line_spacing_pct=145000, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 26. checklist — 行动清单 / 核查表
# ---------------------------------------------------------------------------
def build_checklist(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    items = slide.get("items", [])[:7]
    cx, cy, cw, ch = 0.68, 1.56, 8.45, 5.18
    _, card = _satin_card(seq, "清单底卡", (cx, cy, cw, ch))
    shapes.append(card)

    ni = max(1, len(items))
    rh = min(0.66, (ch - 0.48) / ni)
    done_cnt = 0
    for i, it in enumerate(items):
        ry = cy + 0.24 + i * rh
        done = bool(it.get("done", False))
        if done:
            done_cnt += 1
        bid = seq.next()
        shapes.append(xml_shape(bid, f"清单行-{i+1}", (cx + 0.22, ry + 0.04, cw - 0.44, rh - 0.08), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("EBF3FF" if done else "F8FBFF")))
        anim_ids.append(bid)
        shapes.append(xml_shape(seq.next(), f"勾选框-{i+1}", (cx + 0.36, ry + (rh - 0.26) / 2.0, 0.26, 0.26), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(BW["accent"] if done else "FFFFFF"), line_xml=xml_line(BW["accent"] if done else "94A3B8", 1.2)))
        if done:
            shapes.append(xml_textbox(seq.next(), f"勾号-{i+1}", "✓", (cx + 0.36, ry + (rh - 0.26) / 2.0, 0.26, 0.26), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"清单文-{i+1}", str(it.get("text", "")), (cx + 0.76, ry, cw - 3.20, rh), font_name=font, font_size_pt=11.5, color_hex=BW["ink"], bold=done, anchor="ctr"))
        meta = f"{it.get('owner', '')}  ·  {it.get('due', '')}".strip(" ·")
        shapes.append(xml_textbox(seq.next(), f"清单责-{i+1}", meta, (cx + cw - 2.38, ry, 2.06, rh), font_name=font, font_size_pt=10.0, color_hex=BW["muted"], align="r", anchor="ctr"))

    # Right progress ring card
    rx, rw = cx + cw + 0.24, 3.26
    _, rcard = _satin_card(seq, "清单进度卡", (rx, cy, rw, ch))
    shapes.append(rcard)
    pct = int(round(done_cnt / ni * 100))
    shapes.append(xml_textbox(seq.next(), "进度卡标", "当前准备进度", (rx + 0.24, cy + 0.36, rw - 0.48, 0.34), font_name=font, font_size_pt=13.5, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))
    gx, gy = rx + rw / 2.0, cy + 2.35
    shapes.append(xml_ring_sector(seq.next(), "进度底环", gx, gy, 1.05, 0.78, 0.0, 360.0, "E2ECFA"))
    if pct > 0:
        shapes.append(xml_ring_sector(seq.next(), "进度实环", gx, gy, 1.05, 0.78, -90.0, -90.0 + 360.0 * pct / 100.0, BW["accent"]))
    shapes.append(xml_shape(seq.next(), "进度心底", (gx - 0.74, gy - 0.74, 1.48, 1.48), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
    shapes.append(xml_textbox(seq.next(), "进度值", f"{pct}%", (gx - 0.72, gy - 0.30, 1.44, 0.60), font_name=font, font_size_pt=28.0, color_hex=BW["link"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "进度计", f"已完成 {done_cnt} / {ni} 项", (rx + 0.24, cy + 3.82, rw - 0.48, 0.36), font_name=font, font_size_pt=12.5, color_hex=BW["ink"], bold=True, align="ctr", anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 27. guide — 阅读与结构指南
# ---------------------------------------------------------------------------
def build_guide(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cards = slide.get("items", [])[:6]
    cols = 2
    gap_x, gap_y = 0.28, 0.24
    cw = (11.95 - gap_x) / cols
    rows = max(1, (len(cards) + 1) // 2)
    ch = min(1.56, (5.18 - gap_y * (rows - 1)) / rows)
    for i, it in enumerate(cards):
        r, c = divmod(i, cols)
        x = 0.68 + c * (cw + gap_x)
        y = 1.56 + r * (ch + gap_y)
        cid, card = _satin_card(seq, f"指南卡-{i+1}", (x, y, cw, ch))
        shapes.append(card)
        anim_ids.append(cid)
        shapes.append(xml_pill_badge(seq.next(), f"指南徽-{i+1}", f"0{i+1}", (x + 0.24, y + 0.24, 0.56, 0.44), BW["accent"], "FFFFFF", font_name=font, font_size_pt=13.0))
        shapes.append(xml_textbox(seq.next(), f"指南名-{i+1}", str(it.get("title", "")), (x + 0.96, y + 0.22, cw - 1.20, 0.36), font_name=font, font_size_pt=14.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"指南说-{i+1}", str(it.get("desc", "")), (x + 0.96, y + 0.66, cw - 1.20, ch - 0.82), font_name=font, font_size_pt=11.0, color_hex=BW["muted"], line_spacing_pct=136000, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 28. race — 动态排行竞赛页 (原生逐条向右擦除动效)
# ---------------------------------------------------------------------------
def build_race(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.56, 5.18
    _, card = _satin_card(seq, "排行竞赛底卡", (cx, cy, cw, ch))
    shapes.append(card)

    items = sorted(slide.get("items", []), key=lambda x: float(x.get("value", 0)), reverse=True)[:7]
    vmax = max((float(it.get("value", 1)) for it in items), default=100.0)
    lbl_w = 1.95
    bx0 = cx + lbl_w + 0.26
    max_bw = cw - lbl_w - 1.45
    ni = max(1, len(items))
    rh = min(0.62, (ch - 0.72) / ni)

    for i, it in enumerate(items):
        ry = cy + 0.36 + i * rh
        v = float(it.get("value", 0))
        bw_bar = max(0.35, max_bw * v / vmax)
        bh = min(0.36, rh * 0.62)
        by = ry + (rh - bh) / 2.0
        col = BW["accent"] if i == 0 else (BW["sky"] if i < 3 else "93C5FD")
        shapes.append(xml_textbox(seq.next(), f"竞赛名-{i+1}", f"#{i+1}  {it.get('label','')}", (cx + 0.18, ry, lbl_w, rh), font_name=font, font_size_pt=11.0, color_hex=BW["ink"], bold=(i < 2), align="r", anchor="ctr"))
        bid = seq.next()
        shapes.append(xml_shape(bid, f"竞赛条-{i+1}", (bx0, by, bw_bar, bh), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(col)))
        anim_ids.append(bid)
        unit = str(slide.get("unit", ""))
        shapes.append(xml_textbox(seq.next(), f"竞赛值-{i+1}", f"{v:g}{unit}", (bx0 + bw_bar + 0.10, ry, 0.96, rh), font_name=font, font_size_pt=11.0, color_hex=BW["link"] if i == 0 else BW["muted"], bold=(i == 0), anchor="ctr"))

    period = str(slide.get("period_badge", "Q4 终榜"))
    shapes.append(xml_pill_badge(seq.next(), "竞赛期次", period, (cx + cw - 1.55, cy + ch - 0.56, 1.30, 0.34), BW["tint"], BW["link"], "B8D4FA", font_name=font, font_size_pt=11.0))

    if has_ins:
        iid, ish = _insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font)
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 29. sim — 三档情景试算看板 (保守 / 基准 / 乐观原生联动对照)
# ---------------------------------------------------------------------------
def build_sim(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = _header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    # Left parameter assumptions card
    lx, ly, lw, lh = 0.68, 1.56, 3.85, 5.18
    _, lcard = _satin_card(seq, "试算参数卡", (lx, ly, lw, lh))
    shapes.append(lcard)
    shapes.append(xml_textbox(seq.next(), "参数卡标", "关键敏感度参数", (lx + 0.24, ly + 0.24, lw - 0.48, 0.34), font_name=font, font_size_pt=13.5, color_hex=BW["ink"], bold=True, anchor="ctr"))
    params = slide.get("params", [
        {"label": "订阅客户数", "value": "60 万", "pct": 68},
        {"label": "月均客单价", "value": "¥ 7.0", "pct": 54},
        {"label": "年付转化占比", "value": "40%", "pct": 40},
        {"label": "续费留存率", "value": "94%", "pct": 94},
    ])
    for i, p in enumerate(params[:4]):
        py = ly + 0.78 + i * 1.02
        pct = min(100, max(5, int(p.get("pct", 50))))
        shapes.append(xml_textbox(seq.next(), f"参数名-{i+1}", str(p.get("label", "")), (lx + 0.24, py, 2.0, 0.28), font_name=font, font_size_pt=11.0, color_hex=BW["muted"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"参数值-{i+1}", str(p.get("value", "")), (lx + lw - 1.34, py, 1.10, 0.28), font_name=font, font_size_pt=13.0, color_hex=BW["link"], bold=True, align="r", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"滑轨-{i+1}", (lx + 0.24, py + 0.42, lw - 0.48, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("E2ECFA")))
        fill_w = (lw - 0.48) * pct / 100.0
        shapes.append(xml_shape(seq.next(), f"滑条-{i+1}", (lx + 0.24, py + 0.42, fill_w, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(BW["accent"])))
        shapes.append(xml_shape(seq.next(), f"滑钮-{i+1}", (lx + 0.24 + fill_w - 0.11, py + 0.37, 0.22, 0.22), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(BW["accent"], 2.0)))

    # Right 3 scenarios (Conservative / Base / Optimistic)
    rx, rw = 4.77, 7.86
    scenarios = slide.get("scenarios", [
        {"name": "保守情景", "result": "3,620 万", "delta": "+8.1%", "note": "仅维持自然增长与基础续费"},
        {"name": "基准情景（推荐）", "result": "4,435 万", "delta": "+32.4%", "note": "按当前试点效率全量推广", "highlight": True},
        {"name": "乐观情景", "result": "5,280 万", "delta": "+57.6%", "note": "叠加高客单企业版放量"},
    ])
    sw = (rw - 0.20 * 2) / 3.0
    for i, sc in enumerate(scenarios[:3]):
        sx = rx + i * (sw + 0.20)
        hi = bool(sc.get("highlight", i == 1))
        sid = seq.next()
        if hi:
            shapes.append(xml_shape(sid, f"情景卡-{i+1}", (sx, ly, sw, 2.72), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, scard = _satin_card(seq, f"情景卡-{i+1}", (sx, ly, sw, 2.72))
            shapes.append(scard)
        anim_ids.append(sid)
        fg_t = "FFFFFF" if hi else BW["ink"]
        fg_m = "FFFFFF" if hi else BW["muted"]
        shapes.append(xml_textbox(seq.next(), f"情景名-{i+1}", str(sc.get("name", "")), (sx + 0.18, ly + 0.24, sw - 0.36, 0.32), font_name=font, font_size_pt=12.0, color_hex=fg_m, bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"情景果-{i+1}", str(sc.get("result", "")), (sx + 0.18, ly + 0.72, sw - 0.36, 0.62), font_name=font, font_size_pt=24.0, color_hex="FFFFFF" if hi else BW["link"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"情景幅-{i+1}", str(sc.get("delta", "")), (sx + 0.18, ly + 1.40, sw - 0.36, 0.32), font_name=font, font_size_pt=13.0, color_hex="FFFFFF" if hi else BW["green"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"情景注-{i+1}", str(sc.get("note", "")), (sx + 0.18, ly + 1.84, sw - 0.36, 0.68), font_name=font, font_size_pt=10.0, color_hex=fg_m, align="ctr", anchor="t"))

    # Bottom visual bar comparison
    _, bcard = _satin_card(seq, "情景对比条卡", (rx, ly + 2.94, rw, 2.24))
    shapes.append(bcard)
    shapes.append(xml_textbox(seq.next(), "情景对比标", str(slide.get("compare_title", "三档测算结果直观对比")), (rx + 0.24, ly + 3.12, rw - 0.48, 0.30), font_name=font, font_size_pt=12.0, color_hex=BW["ink"], bold=True, anchor="ctr"))
    bar_vals = [float(sc.get("numeric", (i + 1) * 1500)) for i, sc in enumerate(scenarios[:3])]
    bmax = max(bar_vals) if bar_vals else 100.0
    for i, (sc, bv) in enumerate(zip(scenarios[:3], bar_vals)):
        by = ly + 3.54 + i * 0.48
        hi = bool(sc.get("highlight", i == 1))
        shapes.append(xml_textbox(seq.next(), f"情景条名-{i+1}", str(sc.get("name", ""))[:6], (rx + 0.24, by, 1.45, 0.34), font_name=font, font_size_pt=10.5, color_hex=BW["ink"], bold=hi, anchor="ctr"))
        bw_v = max(0.5, (rw - 3.15) * bv / bmax)
        bid = seq.next()
        shapes.append(xml_shape(bid, f"情景横条-{i+1}", (rx + 1.78, by + 0.05, bw_v, 0.24), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(BW["accent"] if hi else BW["sky_soft"])))
        anim_ids.append(bid)
        shapes.append(xml_textbox(seq.next(), f"情景条值-{i+1}", str(sc.get("result", "")), (rx + 1.88 + bw_v, by, 1.15, 0.34), font_name=font, font_size_pt=10.5, color_hex=BW["link"] if hi else BW["muted"], bold=hi, anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


EXT_BUILDERS = {
    "line": build_line,
    "bars": build_bars,
    "donut": build_donut,
    "treemap": build_treemap,
    "slope": build_slope,
    "gauges": build_gauges,
    "heat": build_heat,
    "calendar": build_calendar,
    "radar": build_radar,
    "bubble": build_bubble,
    "pyramid": build_pyramid,
    "pict": build_pict,
    "sankey": build_sankey,
    "tilemap": build_tilemap,
    "wordcloud": build_wordcloud,
    "table": build_table,
    "gantt": build_gantt,
    "dash": build_dash,
    "insight": build_insight,
    "flow": build_flow,
    "org": build_org,
    "risk": build_risk,
    "persona": build_persona,
    "journey": build_journey,
    "cases": build_cases,
    "checklist": build_checklist,
    "guide": build_guide,
    "race": build_race,
    "sim": build_sim,
}
