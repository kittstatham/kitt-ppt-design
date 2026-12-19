#!/usr/bin/env python3
"""Extended 29 native OOXML slide builders (v3.6.1 — 1:1 HTML visual & icon fidelity).

Every builder uses native OOXML vector icons (`icons_ext.py`), HTML-faithful blue-cyan
vertical bar headers, area fills, multi-hue blue/cyan/indigo/emerald palettes, and
right-hand interpretation cards with bottom mini bar charts.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Sequence, Tuple

from icons_ext import (
    MULTI_SERIES,
    PAL,
    draw_html_header,
    draw_html_insight_panel,
    draw_human_silhouette,
    draw_icon_badge,
    draw_satin_card,
    nice_axis_max,
)
from ooxml_core import (
    xml_blue_shadow,
    xml_custom_polygon,
    xml_gradient_fill,
    xml_line,
    xml_pill_badge,
    xml_ring_sector,
    xml_sankey_ribbon,
    xml_shape,
    xml_solid_fill,
    xml_textbox,
)


def _footer(seq, slide: Dict[str, Any], font: str) -> List[str]:
    ft = str(slide.get("footer", "")).strip()
    if not ft:
        return []
    return [
        xml_textbox(
            seq.next(), "页脚注释", ft, (0.68, 6.82, 11.95, 0.26),
            font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], anchor="ctr",
        )
    ]


# ---------------------------------------------------------------------------
# 1. line — 多系列折线趋势图 (面积填充 + 峰值胶囊 + 右侧迷你柱图)
# ---------------------------------------------------------------------------
def build_line(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "折线图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    labels = slide.get("labels", ["1月", "2月", "3月", "4月", "5月", "6月"])
    series = slide.get("series", [{"name": "2026", "values": [10, 14, 18, 22, 26, 32]}])
    all_v = [float(v) for s in series for v in s.get("values", [])]
    vmax = nice_axis_max(max(all_v) if all_v else 100.0, 4)
    vmin = min(0.0, min(all_v)) if all_v else 0.0
    span = max(1e-6, vmax - vmin)

    # Legend with rounded dots
    lx = cx + 0.30
    for si, s in enumerate(series[:3]):
        col = PAL["blue"] if si == 0 else "94A3B8"
        shapes.append(xml_shape(seq.next(), f"图例点-{si+1}", (lx, cy + 0.24, 0.14, 0.14), prst="ellipse", fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"图例名-{si+1}", str(s.get("name", f"系列{si+1}")), (lx + 0.20, cy + 0.17, 1.35, 0.28), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
        lx += 1.62

    px, py, pw, ph = cx + 0.72, cy + 0.68, cw - 1.05, ch - 1.24
    for g in range(5):
        gy = py + ph * (1.0 - g / 4.0)
        gv = vmin + span * g / 4.0
        shapes.append(xml_shape(seq.next(), f"横网格-{g}", (px, gy, pw, 0.012), prst="rect", fill_xml=xml_solid_fill("DCE8FA")))
        shapes.append(xml_textbox(seq.next(), f"纵刻度-{g}", f"{gv:.0f}", (cx + 0.10, gy - 0.12, 0.56, 0.24), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], align="r", anchor="ctr"))

    n = max(2, len(labels))
    for i, lb in enumerate(labels):
        tx = px + pw * i / (n - 1)
        shapes.append(xml_textbox(seq.next(), f"横轴-{i+1}", str(lb), (tx - 0.34, py + ph + 0.10, 0.68, 0.26), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], align="ctr", anchor="ctr"))

    # Draw secondary series first, then primary with translucent area fill
    for si in reversed(range(min(3, len(series)))):
        s = series[si]
        col = PAL["blue"] if si == 0 else "94A3B8"
        vals = [float(v) for v in s.get("values", [])]
        pts = [(px + pw * i / max(1, len(vals) - 1), py + ph * (1.0 - (v - vmin) / span)) for i, v in enumerate(vals)]
        if si == 0 and len(pts) >= 2:
            area_pts = [(pts[0][0], py + ph)] + pts + [(pts[-1][0], py + ph)]
            shapes.append(xml_custom_polygon(seq.next(), "折线面积", area_pts, fill_xml=xml_solid_fill(PAL["blue"], 14), closed=True))
        lid = seq.next()
        shapes.append(xml_custom_polygon(lid, f"折线-{si+1}", pts, fill_xml="<a:noFill/>", line_xml=xml_line(col, 2.6 if si == 0 else 1.6), closed=False))
        anim_ids.append(lid)
        for pi, (x_pt, y_pt) in enumerate(pts):
            shapes.append(xml_shape(seq.next(), f"数据点-{si+1}-{pi+1}", (x_pt - 0.055, y_pt - 0.055, 0.11, 0.11), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(col, 2.0)))
            if si == 0 and pi == len(pts) - 1:
                shapes.append(xml_pill_badge(seq.next(), "峰值胶囊", f"{vals[pi]:g}", (x_pt - 0.52, y_pt - 0.38, 0.72, 0.28), PAL["link"], "FFFFFF", font_name=font, font_size_pt=9.5))

    if has_ins:
        v0 = [float(v) for v in series[0].get("values", [])]
        mini = [(str(labels[i]), v0[i], i == len(v0) - 1) for i in range(max(0, len(v0) - 6), len(v0))]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="trend")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 2. bars — 分组柱状对比图 (焦点列浅蓝高亮底色 + 底部结论条)
# ---------------------------------------------------------------------------
def build_bars(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.38, 11.95, 5.34
    _, card = draw_satin_card(seq, "分组柱图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    categories = slide.get("categories", ["第一季度", "第二季度", "第三季度", "第四季度"])
    series = slide.get("series", [{"name": "2025", "values": [30, 36, 38, 44]}, {"name": "2026", "values": [37, 45, 48, 55]}])
    all_v = [float(v) for s in series for v in s.get("values", [])]
    vmax = nice_axis_max(max(all_v) if all_v else 100.0, 4)

    lx = cx + 0.32
    for si, s in enumerate(series[:3]):
        col = "93C5FD" if (len(series) == 2 and si == 0) else MULTI_SERIES[si % len(MULTI_SERIES)]
        shapes.append(xml_shape(seq.next(), f"柱图图例-{si+1}", (lx, cy + 0.22, 0.18, 0.14), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"柱图图例名-{si+1}", str(s.get("name", "")), (lx + 0.24, cy + 0.16, 1.4, 0.26), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
        lx += 1.72

    px, py, pw, ph = cx + 0.72, cy + 0.66, cw - 1.10, ch - 1.56
    ng = max(1, len(categories))
    gw = pw / ng

    # Highlight backdrop behind the last (peak) quarter — exact 1:1 HTML detail!
    hx = px + gw * (ng - 1) + gw * 0.08
    shapes.append(xml_shape(seq.next(), "焦点列底色", (hx, py - 0.10, gw * 0.84, ph + 0.44), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(PAL["tint"])))

    for g in range(5):
        gy = py + ph * (1.0 - g / 4.0)
        shapes.append(xml_shape(seq.next(), f"柱网格-{g}", (px, gy, pw, 0.012), prst="rect", fill_xml=xml_solid_fill("DCE8FA")))
        shapes.append(xml_textbox(seq.next(), f"柱刻度-{g}", f"{vmax * g / 4.0:.0f}", (cx + 0.10, gy - 0.12, 0.56, 0.24), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], align="r", anchor="ctr"))

    ns = max(1, min(3, len(series)))
    bar_w = min(0.62, (gw * 0.60) / ns)
    gap_s = 0.10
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
            col = "93C5FD" if (ns == 2 and si == 0) else (PAL["link"] if gi == ng - 1 else PAL["blue"])
            bid = seq.next()
            shapes.append(xml_shape(bid, f"柱条-{gi+1}-{si+1}", (bx, by, bar_w, bh), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(col)))
            anim_ids.append(bid)
            shapes.append(xml_textbox(seq.next(), f"柱值-{gi+1}-{si+1}", f"{v:g}", (bx - 0.10, by - 0.28, bar_w + 0.20, 0.24), font_name=font, font_size_pt=10.0, color_hex=PAL["link"] if si == ns - 1 else PAL["muted"], bold=(si == ns - 1), align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"柱类目-{gi+1}", str(cat), (gx_center - gw * 0.45, py + ph + 0.08, gw * 0.90, 0.28), font_name=font, font_size_pt=10.5, color_hex=PAL["link"] if gi == ng - 1 else PAL["ink"], bold=True, align="ctr", anchor="ctr"))

    note = str(slide.get("takeaway", "")).strip()
    if note:
        shapes.append(xml_shape(seq.next(), "底部结论条", (cx + 0.28, cy + ch - 0.52, cw - 0.56, 0.36), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(PAL["tint"])))
        shapes.append(xml_textbox(seq.next(), "底部结论字", note, (cx + 0.44, cy + ch - 0.52, cw - 0.88, 0.36), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-up"


# ---------------------------------------------------------------------------
# 3. donut — 环形占比图 (多色相蓝青靛环 + 右侧迷你柱图)
# ---------------------------------------------------------------------------
def build_donut(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "环形图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    items = slide.get("items", [{"label": "A", "value": 40}, {"label": "B", "value": 30}, {"label": "C", "value": 20}, {"label": "D", "value": 10}])
    tot = sum(max(0.0, float(it.get("value", 0))) for it in items) or 1.0
    rx, ry = cx + 2.35, cy + ch / 2.0 + 0.04
    outer_r, inner_r = 1.72, 1.04
    ang = -90.0
    for i, it in enumerate(items[:6]):
        v = max(0.0, float(it.get("value", 0)))
        span = 360.0 * v / tot
        col = MULTI_SERIES[i % len(MULTI_SERIES)]
        sid = seq.next()
        shapes.append(xml_ring_sector(sid, f"环扇-{i+1}", rx, ry, outer_r, inner_r, ang, ang + span - 1.4, col, line_hex="FFFFFF"))
        anim_ids.append(sid)
        ang += span

    shapes.append(xml_shape(seq.next(), "环心白底", (rx - inner_r + 0.04, ry - inner_r + 0.04, (inner_r - 0.04) * 2, (inner_r - 0.04) * 2), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
    c_val = str(slide.get("center_value", f"{items[0].get('value', '')}%"))
    c_lbl = str(slide.get("center_label", items[0].get("label", "")))
    shapes.append(xml_textbox(seq.next(), "环心数值", c_val, (rx - 0.90, ry - 0.40, 1.80, 0.52), font_name=font, font_size_pt=28.0, color_hex=PAL["link"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "环心标签", c_lbl, (rx - 0.90, ry + 0.14, 1.80, 0.30), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], align="ctr", anchor="ctr"))

    lx, lw = cx + 4.48, cw - 4.80
    ly0 = cy + 0.88
    row_h = min(0.74, (ch - 1.44) / max(1, len(items)))
    for i, it in enumerate(items[:6]):
        ry_i = ly0 + i * row_h
        col = MULTI_SERIES[i % len(MULTI_SERIES)]
        v = float(it.get("value", 0))
        pct = v / tot * 100.0
        shapes.append(xml_shape(seq.next(), f"环图例点-{i+1}", (lx, ry_i + 0.18, 0.14, 0.14), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"环图例名-{i+1}", str(it.get("label", "")), (lx + 0.24, ry_i + 0.06, lw - 1.32, 0.36), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], bold=(i == 0), anchor="ctr"))
        disp = str(it.get("display", f"{pct:.1f}%"))
        shapes.append(xml_textbox(seq.next(), f"环图例值-{i+1}", disp, (lx + lw - 1.06, ry_i + 0.06, 1.06, 0.36), font_name=font, font_size_pt=12.0, color_hex=PAL["link"] if i == 0 else PAL["muted"], bold=True, align="r", anchor="ctr"))
        if i < len(items) - 1:
            shapes.append(xml_shape(seq.next(), f"环分割线-{i+1}", (lx, ry_i + row_h - 0.04, lw, 0.01), prst="rect", fill_xml=xml_solid_fill("E4EEFC")))

    if has_ins:
        mini = [(str(it.get("label", "")), float(it.get("value", 0)), i == 0) for i, it in enumerate(items[:5])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="bars")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 4. treemap — 矩形树图 (内置矢量图标 + 面积切分 + 右侧迷你柱图)
# ---------------------------------------------------------------------------
def build_treemap(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "树图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    items = sorted(slide.get("items", []), key=lambda x: float(x.get("value", 0)), reverse=True)
    tot = sum(max(0.1, float(it.get("value", 1))) for it in items) or 1.0
    rects: List[Tuple[Dict[str, Any], Tuple[float, float, float, float]]] = []

    def layout(sub: List[Dict[str, Any]], box: Tuple[float, float, float, float]) -> None:
        if not sub:
            return
        x, y, w, h = box
        if len(sub) == 1:
            rects.append((sub[0], box))
            return
        s_tot = sum(max(0.1, float(it.get("value", 1))) for it in sub)
        acc, split = 0.0, 1
        for idx, it in enumerate(sub[:-1], 1):
            acc += max(0.1, float(it.get("value", 1)))
            if acc >= s_tot * 0.45:
                split = idx
                break
        ratio = sum(max(0.1, float(it.get("value", 1))) for it in sub[:split]) / s_tot
        gap = 0.08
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
    icon_kinds = ["bars", "grid", "spark", "trend", "shield", "check"]
    for i, (it, (rx, ry, rw, rh)) in enumerate(rects):
        bg = palette[min(i, len(palette) - 1)]
        is_dark = i < 2
        fg = "FFFFFF" if is_dark else PAL["ink"]
        tid = seq.next()
        shapes.append(xml_shape(tid, f"树块-{i+1}", (rx, ry, rw, rh), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(bg), line_xml=xml_line("FFFFFF", 1.0)))
        anim_ids.append(tid)
        if rw > 1.4 and rh > 1.1:
            shapes.extend(draw_icon_badge(seq, icon_kinds[i % len(icon_kinds)], rx + 0.14, ry + 0.14, size=0.28, bg_hex="1D6EF5" if is_dark else "FFFFFF", fg_hex="FFFFFF" if is_dark else PAL["link"], rounded=0.06))
            lbl_x = rx + 0.48
        else:
            lbl_x = rx + 0.14
        pct = float(it.get("value", 0)) / tot * 100.0
        shapes.append(xml_textbox(seq.next(), f"树块名-{i+1}", str(it.get("label", "")), (lbl_x, ry + 0.14, max(0.3, rx + rw - lbl_x - 0.12), 0.30), font_name=font, font_size_pt=11.5 if rw > 1.8 else 10.0, color_hex=fg, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"树块值-{i+1}", f"{pct:.1f}%", (rx + 0.14, ry + min(rh - 0.42, 0.54), max(0.3, rw - 0.28), 0.36), font_name=font, font_size_pt=18.0 if rw > 2.0 else 13.0, color_hex=fg, bold=True, anchor="t"))

    if has_ins:
        mini = [(str(it.get("label", "")), float(it.get("value", 0)), i == 0) for i, it in enumerate(items[:6])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="grid")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 5. slope — 斜率对比图
# ---------------------------------------------------------------------------
def build_slope(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "斜率图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    left_lbl = str(slide.get("left_period", "2025"))
    right_lbl = str(slide.get("right_period", "2026"))
    items = slide.get("items", [])
    all_v = [float(it.get("start", 0)) for it in items] + [float(it.get("end", 0)) for it in items]
    vmax = max(all_v) * 1.12 if all_v else 100.0
    vmin = min(all_v) * 0.85 if all_v else 0.0
    span = max(1e-6, vmax - vmin)

    x1, x2 = cx + 2.38, cx + cw - 2.38
    y_top, y_bot = cy + 0.72, cy + ch - 0.72
    shapes.append(xml_shape(seq.next(), "左竖轴", (x1, y_top, 0.015, y_bot - y_top), prst="rect", fill_xml=xml_solid_fill("CBDDF7")))
    shapes.append(xml_shape(seq.next(), "右竖轴", (x2, y_top, 0.015, y_bot - y_top), prst="rect", fill_xml=xml_solid_fill("CBDDF7")))
    shapes.append(xml_textbox(seq.next(), "左期名", left_lbl, (x1 - 0.75, y_bot + 0.14, 1.50, 0.30), font_name=font, font_size_pt=12.0, color_hex=PAL["muted"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "右期名", right_lbl, (x2 - 0.75, y_bot + 0.14, 1.50, 0.30), font_name=font, font_size_pt=12.0, color_hex=PAL["link"], bold=True, align="ctr", anchor="ctr"))

    for i, it in enumerate(items[:6]):
        s_val, e_val = float(it.get("start", 0)), float(it.get("end", 0))
        y1 = y_bot - (y_bot - y_top) * (s_val - vmin) / span
        y2 = y_bot - (y_bot - y_top) * (e_val - vmin) / span
        hi = bool(it.get("highlight", i == 0))
        col = PAL["blue"] if hi else "94A3B8"
        lid = seq.next()
        shapes.append(xml_custom_polygon(lid, f"斜线-{i+1}", [(x1, y1), (x2, y2)], fill_xml="<a:noFill/>", line_xml=xml_line(col, 3.0 if hi else 1.5), closed=False))
        anim_ids.append(lid)
        shapes.append(xml_shape(seq.next(), f"左点-{i+1}", (x1 - 0.065, y1 - 0.065, 0.13, 0.13), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(col, 2.0)))
        shapes.append(xml_shape(seq.next(), f"右点-{i+1}", (x2 - 0.065, y2 - 0.065, 0.13, 0.13), prst="ellipse", fill_xml=xml_solid_fill(col)))
        lbl = str(it.get("label", ""))
        shapes.append(xml_textbox(seq.next(), f"左标-{i+1}", f"{lbl} {s_val:g}", (cx + 0.16, y1 - 0.14, 2.08, 0.28), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"] if hi else PAL["muted"], bold=hi, align="r", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"右标-{i+1}", f"{e_val:g} {lbl}", (x2 + 0.16, y2 - 0.14, 2.08, 0.28), font_name=font, font_size_pt=10.5, color_hex=PAL["link"] if hi else PAL["muted"], bold=hi, align="l", anchor="ctr"))

    if has_ins:
        mini = [(str(it.get("label", "")), max(0.1, float(it.get("end", 0)) - float(it.get("start", 0))), bool(it.get("highlight", i == 0))) for i, it in enumerate(items[:5])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="trend")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 6. gauges — 仪表盘组 (270° 圆环 + 端点指示珠 + 达成胶囊)
# ---------------------------------------------------------------------------
def build_gauges(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    items = slide.get("items", [])[:4]
    n = max(1, len(items))
    gap = 0.24
    cw = (11.95 - gap * (n - 1)) / n
    cy, ch = 1.44, 4.46
    for i, it in enumerate(items):
        x = 0.68 + i * (cw + gap)
        cid, card = draw_satin_card(seq, f"仪表卡-{i+1}", (x, cy, cw, ch))
        shapes.append(card)
        anim_ids.append(cid)
        pct = float(it.get("pct", 80))
        shapes.append(xml_textbox(seq.next(), f"仪表名-{i+1}", str(it.get("label", "")), (x + 0.18, cy + 0.24, cw - 0.36, 0.34), font_name=font, font_size_pt=13.5, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))
        gx, gy = x + cw / 2.0, cy + 2.02
        shapes.append(xml_ring_sector(seq.next(), f"仪表底环-{i+1}", gx, gy, 1.02, 0.76, 135.0, 405.0, "E2ECFA"))
        fill_deg = 270.0 * min(1.0, max(0.02, pct / 100.0))
        col = PAL["blue"] if pct >= 100 else (PAL["cyan"] if pct >= 90 else PAL["indigo"])
        shapes.append(xml_ring_sector(seq.next(), f"仪表弧-{i+1}", gx, gy, 1.02, 0.76, 135.0, 135.0 + fill_deg, col))
        # Crisp tip indicator bead on the arc end
        end_ang = math.radians(135.0 + fill_deg)
        tx, ty = gx + 0.89 * math.cos(end_ang), gy + 0.89 * math.sin(end_ang)
        shapes.append(xml_shape(seq.next(), f"仪表珠-{i+1}", (tx - 0.08, ty - 0.08, 0.16, 0.16), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(col, 2.2)))
        shapes.append(xml_shape(seq.next(), f"仪表心底-{i+1}", (gx - 0.70, gy - 0.70, 1.40, 1.40), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
        shapes.append(xml_textbox(seq.next(), f"仪表值-{i+1}", f"{pct:g}%", (gx - 0.70, gy - 0.28, 1.40, 0.56), font_name=font, font_size_pt=25.0, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))
        status = str(it.get("status", "✓ 已达成" if pct >= 100 else "推进中"))
        bg, fg = (PAL["green_bg"], PAL["green"]) if pct >= 100 else (PAL["tint"], PAL["link"])
        shapes.append(xml_pill_badge(seq.next(), f"仪表状态-{i+1}", status, (x + cw / 2.0 - 0.68, cy + 3.24, 1.36, 0.30), bg, fg, font_name=font, font_size_pt=10.0))
        note = str(it.get("note", ""))
        if note:
            shapes.append(xml_textbox(seq.next(), f"仪表备注-{i+1}", note, (x + 0.18, cy + 3.70, cw - 0.36, 0.52), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], align="ctr", anchor="t"))

    takeaway = str(slide.get("takeaway", "")).strip()
    if takeaway:
        shapes.append(xml_shape(seq.next(), "仪表总结条", (0.68, 6.08, 11.95, 0.58), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(PAL["tint"]), line_xml=xml_line(PAL["border"], 0.8)))
        shapes.append(xml_textbox(seq.next(), "仪表总结字", takeaway, (0.90, 6.08, 11.50, 0.58), font_name=font, font_size_pt=11.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 7. heat — 二维热力矩阵 (底部色阶图例 + 右侧迷你柱图)
# ---------------------------------------------------------------------------
def build_heat(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "热力矩阵底卡", (cx, cy, cw, ch))
    shapes.append(card)

    cols = slide.get("cols", ["Q1", "Q2", "Q3", "Q4"])
    rows = slide.get("rows", [])
    vals = [float(v) for r in rows for v in r.get("values", [])]
    vmax = max(vals) if vals else 100.0
    vmin = min(vals) if vals else 0.0
    span = max(1e-6, vmax - vmin)

    lbl_w = 1.38
    gx, gy = cx + lbl_w + 0.24, cy + 0.64
    gw, gh = cw - lbl_w - 0.52, ch - 1.32
    nc, nr = max(1, len(cols)), max(1, len(rows))
    cell_w, cell_h = gw / nc, gh / nr

    for ci, col_lbl in enumerate(cols):
        shapes.append(xml_textbox(seq.next(), f"热力列-{ci+1}", str(col_lbl), (gx + ci * cell_w, cy + 0.28, cell_w, 0.28), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], bold=True, align="ctr", anchor="ctr"))

    shades = ["EBF3FF", "D4E6FE", "A8CBFD", "60A5FA", "1554B0", "0F2A52"]
    for ri, r in enumerate(rows):
        ry = gy + ri * cell_h
        shapes.append(xml_textbox(seq.next(), f"热力行-{ri+1}", str(r.get("label", "")), (cx + 0.16, ry, lbl_w, cell_h), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, align="r", anchor="ctr"))
        for ci, raw_v in enumerate(r.get("values", [])[:nc]):
            v = float(raw_v)
            if v < 0:
                bg, fg, s_idx = PAL["red_bg"], PAL["red"], 4
            else:
                s_idx = min(len(shades) - 1, int(((v - max(0.0, vmin)) / max(1e-6, vmax - max(0.0, vmin))) * len(shades)))
                bg = shades[s_idx]
                fg = "FFFFFF" if s_idx >= 4 else PAL["ink"]
            cid = seq.next()
            shapes.append(xml_shape(cid, f"热力格-{ri+1}-{ci+1}", (gx + ci * cell_w + 0.03, ry + 0.04, cell_w - 0.06, cell_h - 0.08), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(bg)))
            if ci == 0:
                anim_ids.append(cid)
            suf = str(slide.get("unit", "%"))
            shapes.append(xml_textbox(seq.next(), f"热力值-{ri+1}-{ci+1}", f"{v:g}{suf}", (gx + ci * cell_w + 0.03, ry + 0.04, cell_w - 0.06, cell_h - 0.08), font_name=font, font_size_pt=9.5, color_hex=fg, bold=(s_idx >= 4), align="ctr", anchor="ctr"))

    # Bottom continuous color scale legend (exact HTML detail!)
    ly = cy + ch - 0.44
    shapes.append(xml_textbox(seq.next(), "色阶低", "低", (gx, ly, 0.28, 0.24), font_name=font, font_size_pt=9.0, color_hex=PAL["muted"], anchor="ctr"))
    for si, sh in enumerate(shades):
        shapes.append(xml_shape(seq.next(), f"色阶块-{si}", (gx + 0.30 + si * 0.28, ly + 0.05, 0.24, 0.14), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill(sh)))
    shapes.append(xml_textbox(seq.next(), "色阶高", "高", (gx + 0.30 + len(shades) * 0.28 + 0.06, ly, 0.28, 0.24), font_name=font, font_size_pt=9.0, color_hex=PAL["muted"], anchor="ctr"))

    if has_ins:
        mini = [(str(r.get("label", "")), max((float(v) for v in r.get("values", [0])), default=0), i == 1) for i, r in enumerate(rows[:5])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="grid")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 8. calendar — 日历热力图 (1:1 还原 52周柔和蓝阶细条 + 底部4卡含皇家蓝日期卡与迷你柱图)
# ---------------------------------------------------------------------------
def build_calendar(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.38, 11.95, 3.22
    _, card = draw_satin_card(seq, "日历热力底卡", (cx, cy, cw, ch))
    shapes.append(card)

    shapes.append(xml_textbox(seq.next(), "日历子标", "2026 年每日发布活跃热力", (cx + 0.28, cy + 0.18, 3.8, 0.28), font_name=font, font_size_pt=11.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    shades = ["EBF3FF", "C7DFFE", "93C5FD", "60A5FA", "2563EB"]
    lx_leg = cx + cw - 2.35
    shapes.append(xml_textbox(seq.next(), "热力少", "少", (lx_leg, cy + 0.18, 0.26, 0.24), font_name=font, font_size_pt=9.0, color_hex=PAL["muted"], anchor="ctr"))
    for si, sh in enumerate(shades):
        shapes.append(xml_shape(seq.next(), f"热力例-{si}", (lx_leg + 0.28 + si * 0.26, cy + 0.24, 0.22, 0.12), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(sh)))
    shapes.append(xml_textbox(seq.next(), "热力多", "多", (lx_leg + 0.28 + len(shades) * 0.26 + 0.04, cy + 0.18, 0.26, 0.24), font_name=font, font_size_pt=9.0, color_hex=PAL["muted"], anchor="ctr"))

    weeks = 44
    months = ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"]
    gx, gy = cx + 0.78, cy + 0.80
    gw = cw - 1.06
    cell_w, cell_h = gw / weeks, 0.30

    for mi, m in enumerate(months):
        shapes.append(xml_textbox(seq.next(), f"日历月-{mi+1}", m, (gx + gw * mi / len(months), cy + 0.50, gw / len(months), 0.24), font_name=font, font_size_pt=9.5, color_hex=PAL["green"] if mi == 11 else PAL["muted"], bold=True, anchor="ctr"))

    for di, d in enumerate(["周一", "周二", "周三", "周四", "周五", "周六", "周日"]):
        shapes.append(xml_textbox(seq.next(), f"星期-{di+1}", d, (cx + 0.16, gy + di * cell_h, 0.52, cell_h), font_name=font, font_size_pt=8.5, color_hex=PAL["muted"], align="r", anchor="ctr"))
        for wi in range(weeks):
            if di >= 5:
                lvl = 0 if (wi + di) % 2 == 0 else 1
            else:
                base = 2 if wi < 12 else (3 if wi < 32 else 4)
                wave = ((wi * 7 + di * 3) % 3) - 1
                lvl = max(1, min(4, base + (0 if wi > 34 else wave)))
            cid = seq.next()
            shapes.append(xml_shape(cid, f"日格-{di}-{wi}", (gx + wi * cell_w + 0.025, gy + di * cell_h + 0.03, max(0.08, cell_w - 0.05), cell_h - 0.06), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(shades[lvl])))
            if di == 0 and wi % 6 == 0:
                anim_ids.append(cid)

    by, bh = 4.78, 1.94
    metrics = slide.get("metrics", [])
    m0 = metrics[0] if len(metrics) > 0 else {"label": "单日发布峰值", "value": "58 次", "note": "周二/周四窗口"}
    m1 = metrics[1] if len(metrics) > 1 else {"label": "工作日日均", "value": "24.6 次", "note": "封网纪律良好"}
    m2 = metrics[2] if len(metrics) > 2 else {"label": "零故障连续", "value": "142 天", "note": "灰度自动拦截"}

    w1, w2, w3, w4, gap = 2.45, 3.05, 3.05, 2.86, 0.18
    x1 = 0.68
    c1id = seq.next()
    shapes.append(xml_shape(c1id, "日历蓝卡", (x1, by, w1, bh), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 225), effect_xml=xml_blue_shadow()))
    anim_ids.append(c1id)
    shapes.extend(draw_icon_badge(seq, "grid", x1 + w1 - 0.50, by + 0.18, size=0.32, bg_hex="1D6EF5", fg_hex="FFFFFF", rounded=0.08))
    shapes.append(xml_textbox(seq.next(), "日历选日标", "峰值窗口", (x1 + 0.20, by + 0.18, 1.4, 0.26), font_name=font, font_size_pt=10.0, color_hex="FFFFFF", bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "日历选日期", "12月18日", (x1 + 0.20, by + 0.54, w1 - 0.40, 0.46), font_name=font, font_size_pt=24.0, color_hex="FFFFFF", bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "日历选周", "周五 · Q4 冲刺周", (x1 + 0.20, by + 1.04, w1 - 0.40, 0.28), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "日历选注", f"连续零故障 {m2.get('value', '142 天')}", (x1 + 0.20, by + 1.48, w1 - 0.40, 0.26), font_name=font, font_size_pt=9.5, color_hex="FFFFFF", anchor="ctr"))

    x2 = x1 + w1 + gap
    _, c2 = draw_satin_card(seq, "日历峰值卡", (x2, by, w2, bh))
    shapes.append(c2)
    shapes.extend(draw_icon_badge(seq, "bars", x2 + w2 - 0.50, by + 0.18, size=0.32, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.08))
    shapes.append(xml_textbox(seq.next(), "日历指标名-1", str(m0.get("label", "")), (x2 + 0.20, by + 0.18, w2 - 0.80, 0.26), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "日历指标值-1", str(m0.get("value", "")), (x2 + 0.20, by + 0.48, w2 - 0.40, 0.44), font_name=font, font_size_pt=24.0, color_hex=PAL["link"], bold=True, anchor="ctr"))
    for di, wv in enumerate([0.68, 0.88, 0.74, 1.0, 0.62, 0.22, 0.18]):
        bx = x2 + 0.22 + di * ((w2 - 0.44) / 7.0)
        bw_m = ((w2 - 0.44) / 7.0) - 0.06
        bh_m = max(0.10, 0.64 * wv)
        shapes.append(xml_shape(seq.next(), f"周柱-{di}", (bx, by + bh - 0.24 - bh_m, bw_m, bh_m), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill("10B981" if di == 3 else "BFDBFE")))

    x3 = x2 + w2 + gap
    _, c3 = draw_satin_card(seq, "日历日均卡", (x3, by, w3, bh))
    shapes.append(c3)
    shapes.extend(draw_icon_badge(seq, "trend", x3 + w3 - 0.50, by + 0.18, size=0.32, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.08))
    shapes.append(xml_textbox(seq.next(), "日历指标名-2", str(m1.get("label", "")), (x3 + 0.20, by + 0.18, w3 - 0.80, 0.26), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "日历指标值-2", str(m1.get("value", "")), (x3 + 0.20, by + 0.48, w3 - 0.40, 0.44), font_name=font, font_size_pt=24.0, color_hex=PAL["link"], bold=True, anchor="ctr"))
    for si in range(18):
        sv = 0.35 + 0.65 * ((si * 5 + 3) % 7) / 6.0
        bx = x3 + 0.22 + si * ((w3 - 0.44) / 18.0)
        bh_s = max(0.10, 0.64 * sv)
        shapes.append(xml_shape(seq.next(), f"日细柱-{si}", (bx, by + bh - 0.24 - bh_s, 0.08, bh_s), prst="roundRect", radius_in=0.03, fill_xml=xml_solid_fill("10B981" if si == 17 else "BFDBFE")))

    x4 = x3 + w3 + gap
    shapes.append(xml_shape(seq.next(), "日历说明卡", (x4, by, w4, bh), prst="roundRect", radius_in=0.14, fill_xml=xml_solid_fill(PAL["tint"])))
    note_txt = f"{m0.get('note', '')}；{m1.get('note', '')}。{m2.get('label', '')}达 {m2.get('value', '')}，{m2.get('note', '')}。"
    shapes.append(xml_textbox(seq.next(), "日历总结文", note_txt, (x4 + 0.22, by + 0.24, w4 - 0.44, bh - 0.44), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], line_spacing_pct=145000, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 9. radar — 多维雷达图 (多色相面 + 顶点圆珠 + 右侧迷你柱图)
# ---------------------------------------------------------------------------
def build_radar(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "雷达图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    axes = slide.get("axes", ["性能", "安全", "成本", "交付", "扩展", "体验"])
    series = slide.get("series", [])
    rx, ry, rad = cx + cw * 0.50, cy + ch * 0.53, 1.82
    na = max(3, len(axes))

    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = [(rx + rad * ring * math.cos(-math.pi / 2 + 2 * math.pi * i / na), ry + rad * ring * math.sin(-math.pi / 2 + 2 * math.pi * i / na)) for i in range(na)]
        shapes.append(xml_custom_polygon(seq.next(), f"雷达网-{int(ring*100)}", pts, fill_xml="<a:noFill/>", line_xml=xml_line("D4E4FA", 0.9), closed=True))

    for i, ax in enumerate(axes):
        ang = -math.pi / 2 + 2 * math.pi * i / na
        shapes.append(xml_custom_polygon(seq.next(), f"雷达轴-{i+1}", [(rx, ry), (rx + rad * math.cos(ang), ry + rad * math.sin(ang))], fill_xml="<a:noFill/>", line_xml=xml_line("DCE8FA", 0.8), closed=False))
        lx, ly = rx + (rad + 0.36) * math.cos(ang), ry + (rad + 0.30) * math.sin(ang)
        shapes.append(xml_textbox(seq.next(), f"雷达维-{i+1}", str(ax), (lx - 0.62, ly - 0.16, 1.24, 0.32), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))

    for si in reversed(range(min(2, len(series)))):
        s = series[si]
        col = PAL["blue"] if si == 0 else "94A3B8"
        vals = [float(v) for v in s.get("values", [])[:na]]
        pts = [(rx + rad * min(1.0, v / 100.0) * math.cos(-math.pi / 2 + 2 * math.pi * i / na), ry + rad * min(1.0, v / 100.0) * math.sin(-math.pi / 2 + 2 * math.pi * i / na)) for i, v in enumerate(vals)]
        pid = seq.next()
        fill_r = xml_solid_fill(col, 22) if si == 0 else "<a:noFill/>"
        shapes.append(xml_custom_polygon(pid, f"雷达面-{si+1}", pts, fill_xml=fill_r, line_xml=xml_line(col, 2.4 if si == 0 else 1.6), closed=True))
        anim_ids.append(pid)
        for pi, (vx, vy) in enumerate(pts):
            shapes.append(xml_shape(seq.next(), f"雷达点-{si+1}-{pi+1}", (vx - 0.055, vy - 0.055, 0.11, 0.11), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(col, 1.8)))

    lx = cx + 0.28
    for si, s in enumerate(series[:2]):
        col = PAL["blue"] if si == 0 else "94A3B8"
        shapes.append(xml_shape(seq.next(), f"雷达图例-{si+1}", (lx, cy + 0.24, 0.14, 0.14), prst="ellipse", fill_xml=xml_solid_fill(col)))
        shapes.append(xml_textbox(seq.next(), f"雷达图例名-{si+1}", str(s.get("name", "")), (lx + 0.20, cy + 0.17, 1.5, 0.28), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
        lx += 1.78

    if has_ins:
        v0 = [float(v) for v in series[0].get("values", [])] if series else []
        mini = [(str(axes[i]), v0[i], v0[i] == max(v0)) for i in range(min(len(axes), len(v0)))]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="target")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 10. bubble — 三维气泡散点图
# ---------------------------------------------------------------------------
def build_bubble(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "气泡图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    points = slide.get("points", [])
    px, py, pw, ph = cx + 0.78, cy + 0.56, cw - 1.15, ch - 1.16
    for g in range(5):
        gy = py + ph * (1.0 - g / 4.0)
        shapes.append(xml_shape(seq.next(), f"气泡横网-{g}", (px, gy, pw, 0.01), prst="rect", fill_xml=xml_solid_fill("DCE8FA")))
    shapes.append(xml_shape(seq.next(), "气泡纵轴", (px, py, 0.015, ph), prst="rect", fill_xml=xml_solid_fill("94A3B8")))
    shapes.append(xml_shape(seq.next(), "气泡横轴", (px, py + ph, pw, 0.015), prst="rect", fill_xml=xml_solid_fill("94A3B8")))
    shapes.append(xml_textbox(seq.next(), "X轴名", str(slide.get("x_label", "规模指标 →")), (px + pw - 2.2, py + ph + 0.12, 2.2, 0.26), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "Y轴名", str(slide.get("y_label", "↑ 质量/回报")), (px + 0.08, py - 0.30, 2.2, 0.26), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], bold=True, anchor="ctr"))

    max_s = max((float(p.get("size", 10)) for p in points), default=100.0)
    for i, pt in enumerate(points[:10]):
        xv = min(0.94, max(0.08, float(pt.get("x", 50)) / 100.0))
        yv = min(0.92, max(0.08, float(pt.get("y", 50)) / 100.0))
        sz = float(pt.get("size", 20))
        d = 0.32 + 0.48 * math.sqrt(max(0.05, sz / max_s))
        bx, by = px + pw * xv - d / 2.0, py + ph * (1.0 - yv) - d / 2.0
        hi = bool(pt.get("highlight", i == 0))
        col = "1554B0" if (hi and i == 0) else ("4F46E5" if hi else "60A5FA")
        bid = seq.next()
        shapes.append(xml_shape(bid, f"气泡-{i+1}", (bx, by, d, d), prst="ellipse", fill_xml=xml_solid_fill(col, 92 if hi else 46), line_xml=xml_line(PAL["link"] if hi else col, 1.5)))
        anim_ids.append(bid)
        shapes.append(xml_textbox(seq.next(), f"气泡名-{i+1}", str(pt.get("label", "")), (bx - 0.36, by + d + 0.04, d + 0.72, 0.26), font_name=font, font_size_pt=9.5, color_hex=PAL["link"] if hi else PAL["ink"], bold=hi, align="ctr", anchor="ctr"))

    if has_ins:
        mini = [(str(pt.get("label", "")), float(pt.get("size", 10)), bool(pt.get("highlight", i == 0))) for i, pt in enumerate(points[:6])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="target")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 11. pyramid — 人口/结构金字塔 (1:1 柔和渐变胶囊条 + 焦点行浅蓝高亮底带 + 图例胶囊)
# ---------------------------------------------------------------------------
def build_pyramid(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "金字塔底卡", (cx, cy, cw, ch))
    shapes.append(card)

    rows = slide.get("rows", [])
    vmax = max([float(r.get("left", 0)) for r in rows] + [float(r.get("right", 0)) for r in rows] or [25.0]) * 1.18
    mid_x = cx + cw * 0.50
    max_bw = cw * 0.33

    shapes.append(xml_textbox(seq.next(), "金字塔子标", "成熟度层级 × 团队类型分布（%）", (cx + 0.26, cy + 0.22, 3.8, 0.28), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    llbl = str(slide.get("left_label", "存量团队"))
    rlbl = str(slide.get("right_label", "新增团队"))
    shapes.append(xml_shape(seq.next(), "左图例色", (cx + cw - 3.35, cy + 0.28, 0.24, 0.12), prst="roundRect", radius_in=0.05, fill_xml=xml_gradient_fill([(0, "93C5FD", 100), (100, "2563EB", 100)], 0)))
    shapes.append(xml_textbox(seq.next(), "左组名", llbl, (cx + cw - 3.06, cy + 0.20, 1.30, 0.28), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], bold=True, anchor="ctr"))
    shapes.append(xml_shape(seq.next(), "右图例色", (cx + cw - 1.65, cy + 0.28, 0.24, 0.12), prst="roundRect", radius_in=0.05, fill_xml=xml_gradient_fill([(0, "5EEAD4", 100), (100, "14B8A6", 100)], 0)))
    shapes.append(xml_textbox(seq.next(), "右组名", rlbl, (cx + cw - 1.36, cy + 0.20, 1.24, 0.28), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], bold=True, anchor="ctr"))

    nr = max(1, len(rows))
    row_h = min(0.76, (ch - 0.96) / nr)
    y0 = cy + 0.72
    hi_idx = 1 if nr > 1 else 0
    for i, r in enumerate(rows[:7]):
        ry = y0 + i * row_h
        if i == hi_idx:
            shapes.append(xml_shape(seq.next(), "金字塔焦点行", (cx + 0.20, ry + 0.04, cw - 0.40, row_h - 0.08), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill("EBF3FF")))
        lv, rv = float(r.get("left", 0)), float(r.get("right", 0))
        lw_b, rw_b = max(0.14, max_bw * lv / vmax), max(0.14, max_bw * rv / vmax)
        bh = min(0.36, row_h * 0.54)
        by = ry + (row_h - bh) / 2.0
        lid = seq.next()
        shapes.append(xml_shape(lid, f"左金字塔条-{i+1}", (mid_x - 0.62 - lw_b, by, lw_b, bh), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "93C5FD", 100), (100, "2563EB", 100)], 0)))
        shapes.append(xml_shape(seq.next(), f"右金字塔条-{i+1}", (mid_x + 0.62, by, rw_b, bh), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "5EEAD4", 100), (100, "14B8A6", 100)], 0)))
        anim_ids.append(lid)
        shapes.append(xml_textbox(seq.next(), f"中层标-{i+1}", str(r.get("label", "")), (mid_x - 0.60, ry, 1.20, row_h), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"左值-{i+1}", f"{lv:g}%", (mid_x - 0.62 - lw_b - 0.72, ry, 0.64, row_h), font_name=font, font_size_pt=10.5, color_hex=PAL["link"], bold=(i == hi_idx), align="r", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"右值-{i+1}", f"{rv:g}%", (mid_x + 0.62 + rw_b + 0.08, ry, 0.64, row_h), font_name=font, font_size_pt=10.5, color_hex=PAL["green"], bold=(i == hi_idx), align="l", anchor="ctr"))

    if has_ins:
        mini = [(str(r.get("label", "")), float(r.get("right", 0)), i == hi_idx) for i, r in enumerate(rows[:5])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="person")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 12. pict — 象形图标占比图 (1:1 精致细线空心人形轮廓 + 顶部分组切换胶囊 + 左下大数字)
# ---------------------------------------------------------------------------
def build_pict(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "象形占比底卡", (cx, cy, cw, ch))
    shapes.append(card)

    active = max(0, min(100, int(slide.get("active_count", 81))))
    shapes.append(xml_textbox(seq.next(), "象形子标", "每 100 个在运行微服务中", (cx + 0.28, cy + 0.24, 3.0, 0.30), font_name=font, font_size_pt=11.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    tabs = ["标准组件", "可观测", "自动弹性", "双活容灾"]
    tw_box = 3.60
    tx0 = cx + cw - tw_box - 0.26
    shapes.append(xml_shape(seq.next(), "象形切换槽", (tx0, cy + 0.22, tw_box, 0.34), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill("F1F6FE")))
    tab_w = (tw_box - 0.08) / len(tabs)
    for ti, tb in enumerate(tabs):
        tx = tx0 + 0.04 + ti * tab_w
        if ti == 0:
            shapes.append(xml_shape(seq.next(), "象形选中", (tx, cy + 0.25, tab_w, 0.28), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(PAL["link"])))
        shapes.append(xml_textbox(seq.next(), f"象形签-{ti+1}", tb, (tx, cy + 0.25, tab_w, 0.28), font_name=font, font_size_pt=9.0, color_hex="FFFFFF" if ti == 0 else PAL["muted"], bold=(ti == 0), align="ctr", anchor="ctr"))

    gx, gy = cx + 0.36, cy + 0.86
    gw, gh = cw - 0.72, ch - 2.02
    cols_n, rows_n = 20, 5
    dx, dy = gw / cols_n, gh / rows_n
    for idx in range(100):
        r, c = divmod(idx, cols_n)
        is_on = idx < active
        col = PAL["blue"] if is_on else "D4E4FA"
        stroke_w = 1.5 if is_on else 1.1
        fx = gx + c * dx + dx * 0.18
        fy = gy + r * dy + dy * 0.14
        fw, fh = dx * 0.64, dy * 0.68
        hd = min(fw * 0.44, fh * 0.36)
        fcx = fx + fw / 2.0
        hid = seq.next()
        shapes.append(xml_shape(hid, f"人形头-{idx+1}", (fcx - hd / 2.0, fy, hd, hd), prst="ellipse", fill_xml="<a:noFill/>", line_xml=xml_line(col, stroke_w)))
        arc_pts = [
            (fcx - fw * 0.44, fy + fh * 0.92),
            (fcx - fw * 0.36, fy + fh * 0.58),
            (fcx, fy + fh * 0.48),
            (fcx + fw * 0.36, fy + fh * 0.58),
            (fcx + fw * 0.44, fy + fh * 0.92),
        ]
        shapes.append(xml_custom_polygon(seq.next(), f"人形肩-{idx+1}", arc_pts, fill_xml="<a:noFill/>", line_xml=xml_line(col, stroke_w), closed=False))
        if is_on and idx % 10 == 0:
            anim_ids.append(hid)

    shapes.append(xml_textbox(seq.next(), "象形大数", str(active), (cx + 0.32, cy + ch - 0.96, 1.05, 0.68), font_name=font, font_size_pt=36.0, color_hex=PAL["link"], bold=True, anchor="ctr"))
    summary = str(slide.get("summary_line", "/ 100 · 已接入统一标准组件"))
    shapes.append(xml_textbox(seq.next(), "象形结论", summary, (cx + 1.36, cy + ch - 0.78, cw - 1.68, 0.44), font_name=font, font_size_pt=11.0, color_hex=PAL["muted"], bold=True, anchor="ctr"))

    if has_ins:
        mini = [("标准组件", active, True), ("可观测", 94, False), ("弹性", 68, False), ("双活", 76, False)]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="person")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 13. sankey — 桑基流向图
# ---------------------------------------------------------------------------
def build_sankey(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "桑基图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    left_nodes = slide.get("left_nodes", [])
    right_nodes = slide.get("right_nodes", [])
    flows = slide.get("flows", [])

    x1, x2 = cx + 1.85, cx + cw - 2.05
    node_w = 0.26
    y_top, y_h = cy + 0.56, ch - 1.10

    def place_col(nodes, x_pos, is_left):
        tot = sum(max(0.1, float(n.get("value", 1))) for n in nodes) or 1.0
        gap = 0.18
        avail = y_h - gap * max(0, len(nodes) - 1)
        pos, cur = {}, y_top
        for i, n in enumerate(nodes):
            nh = max(0.28, avail * float(n.get("value", 1)) / tot)
            col = MULTI_SERIES[i % len(MULTI_SERIES)]
            shapes.append(xml_shape(seq.next(), f"桑基节点-{n['id']}", (x_pos, cur, node_w, nh), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(col)))
            tx = (cx + 0.16, cur, 1.60, nh) if is_left else (x_pos + node_w + 0.12, cur, 1.78, nh)
            shapes.append(xml_textbox(seq.next(), f"桑基名-{n['id']}", f"{n.get('label','')}\n{n.get('value','')}", tx, font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, align="r" if is_left else "l", anchor="ctr"))
            pos[n["id"]] = [cur, cur + nh, cur, col]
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
        lpos[fid][2], rpos[tid][2] = y1b, y2b
        rid = seq.next()
        shapes.append(xml_sankey_ribbon(rid, f"桑基流-{i+1}", x1 + node_w, y1a, y1b, x2, y2a, y2b, lpos[fid][3], alpha=36))
        anim_ids.append(rid)

    if has_ins:
        mini = [(str(n.get("label", "")), float(n.get("value", 0)), i == 0) for i, n in enumerate(right_nodes[:5])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="arrows")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 14. tilemap — 中国省份方块地图 (1:1 大圆角两字省格 + 柔和蓝阶 + 顶部色标)
# ---------------------------------------------------------------------------
CHINA_TILES = [
    ("黑龙", 8, 0), ("吉林", 8, 1), ("辽宁", 7, 1), ("内蒙", 5, 1), ("新疆", 1, 1),
    ("北京", 6, 1), ("天津", 7, 2), ("河北", 6, 2), ("山西", 5, 2), ("陕西", 4, 2), ("甘肃", 3, 2), ("青海", 2, 2), ("宁夏", 4, 1),
    ("山东", 7, 3), ("河南", 5, 3), ("江苏", 7, 4), ("上海", 8, 4), ("安徽", 6, 4), ("湖北", 5, 4), ("四川", 3, 3), ("重庆", 4, 3), ("西藏", 1, 3),
    ("浙江", 7, 5), ("江西", 6, 5), ("湖南", 5, 5), ("贵州", 4, 5), ("云南", 3, 5),
    ("福建", 7, 6), ("广东", 6, 6), ("广西", 5, 6), ("海南", 5, 7),
]

PROV_ALIAS = {
    "粤": "广东", "京": "北京", "沪": "上海", "浙": "浙江", "苏": "江苏", "川": "四川",
    "鲁": "山东", "鄂": "湖北", "闽": "福建", "湘": "湖南", "渝": "重庆", "陕": "陕西",
}


def build_tilemap(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "方块地图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    shapes.append(xml_textbox(seq.next(), "地图子标", "各省节点活跃指数", (cx + 0.28, cy + 0.20, 2.8, 0.28), font_name=font, font_size_pt=11.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    shades = ["EEF4FD", "D4E6FE", "A8CBFD", "60A5FA", "1554B0"]
    lx_leg = cx + cw - 2.35
    shapes.append(xml_textbox(seq.next(), "图例少", "少", (lx_leg, cy + 0.20, 0.26, 0.24), font_name=font, font_size_pt=9.0, color_hex=PAL["muted"], anchor="ctr"))
    for si, sh in enumerate(shades):
        shapes.append(xml_shape(seq.next(), f"地图例-{si}", (lx_leg + 0.28 + si * 0.26, cy + 0.26, 0.22, 0.12), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill(sh)))
    shapes.append(xml_textbox(seq.next(), "图例多", "多", (lx_leg + 0.28 + len(shades) * 0.26 + 0.04, cy + 0.20, 0.26, 0.24), font_name=font, font_size_pt=9.0, color_hex=PAL["muted"], anchor="ctr"))

    raw_scores = slide.get("values") or {}
    scores: Dict[str, float] = {}
    for k, v in raw_scores.items():
        scores[PROV_ALIAS.get(k, k)] = float(v)

    tile_w, tile_h, gap = 0.72, 0.50, 0.07
    ox = cx + (cw - 9 * (tile_w + gap)) / 2.0 - 0.18
    oy = cy + 0.62

    for prov, col_i, row_i in CHINA_TILES:
        v = scores.get(prov, 18.0)
        lvl = 4 if v >= 90 else (3 if v >= 78 else (2 if v >= 60 else (1 if v >= 45 else 0)))
        bg = shades[lvl]
        fg = "FFFFFF" if lvl == 4 else PAL["ink"]
        tid = seq.next()
        tx, ty = ox + col_i * (tile_w + gap), oy + row_i * (tile_h + gap)
        shapes.append(xml_shape(tid, f"省格-{prov}", (tx, ty, tile_w, tile_h), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(bg)))
        if lvl >= 3:
            anim_ids.append(tid)
        lbl = f"{prov}\n{int(v)}" if prov in scores else prov
        shapes.append(xml_textbox(seq.next(), f"省名-{prov}", lbl, (tx + 0.04, ty + 0.02, tile_w - 0.08, tile_h - 0.04), font_name=font, font_size_pt=8.5 if prov in scores else 9.0, color_hex=fg, bold=(lvl >= 3), align="ctr", line_spacing_pct=108000, anchor="ctr"))

    if has_ins:
        top6 = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:6]
        mini = [(k, float(v), i == 0) for i, (k, v) in enumerate(top6)]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="grid")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 15. wordcloud — 年度关键词词云 (密集层级词云 + 右侧热词迷你柱图)
# ---------------------------------------------------------------------------
def build_wordcloud(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "词云底卡", (cx, cy, cw, ch))
    shapes.append(card)

    words = slide.get("words", [])
    slots = [
        (0.28, 0.34, 0.44, 0.28, 34.0, "0F2A52"),
        (0.05, 0.14, 0.34, 0.18, 22.0, "1554B0"),
        (0.56, 0.12, 0.38, 0.18, 23.0, "1554B0"),
        (0.04, 0.40, 0.26, 0.18, 18.0, "1554B0"),
        (0.70, 0.42, 0.26, 0.18, 18.0, "1554B0"),
        (0.10, 0.68, 0.32, 0.18, 20.0, "0F2A52"),
        (0.46, 0.70, 0.28, 0.18, 16.0, "4E678A"),
        (0.74, 0.70, 0.22, 0.16, 14.0, "4E678A"),
        (0.36, 0.12, 0.22, 0.16, 14.0, "4E678A"),
    ]
    for i, w in enumerate(words[:len(slots)]):
        rx, ry, rw, rh, pt, col = slots[i]
        wid = seq.next()
        shapes.append(xml_textbox(wid, f"热词-{i+1}", str(w.get("text", "")), (cx + cw * rx, cy + ch * ry, cw * rw, ch * rh), font_name=font, font_size_pt=pt, color_hex=col, bold=(i < 6), align="ctr", anchor="ctr"))
        anim_ids.append(wid)

    if has_ins:
        mini = [(str(w.get("text", "")), float(w.get("weight", 50)), i == 0) for i, w in enumerate(words[:6])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="spark")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 16. table — 多列数据明细表 (带内嵌迷你水平条 + 右侧榜单解读)
# ---------------------------------------------------------------------------
def build_table(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.38, 11.95, 5.34
    _, card = draw_satin_card(seq, "明细表底卡", (cx, cy, cw, ch))
    shapes.append(card)

    headers = slide.get("headers", ["排名", "业务线", "核心指标", "达成率", "趋势"])
    rows = slide.get("rows", [])
    nc = max(2, len(headers))
    col_w = (cw - 0.48) / nc
    tx0 = cx + 0.24
    shapes.append(xml_shape(seq.next(), "表头底", (tx0, cy + 0.22, cw - 0.48, 0.46), prst="roundRect", radius_in=0.07, fill_xml=xml_solid_fill(PAL["tint"])))
    for ci, h in enumerate(headers):
        shapes.append(xml_textbox(seq.next(), f"表头-{ci+1}", str(h), (tx0 + ci * col_w + 0.10, cy + 0.22, col_w - 0.20, 0.46), font_name=font, font_size_pt=11.0, color_hex=PAL["link"], bold=True, align="l" if ci < 2 else "r", anchor="ctr"))

    nr = max(1, min(7, len(rows)))
    rh = min(0.64, (ch - 0.96) / nr)
    for ri, row in enumerate(rows[:7]):
        ry = cy + 0.78 + ri * rh
        hi = bool(row.get("highlight", ri == 0))
        if hi or ri % 2 == 1:
            rid = seq.next()
            shapes.append(xml_shape(rid, f"表行底-{ri+1}", (tx0, ry + 0.03, cw - 0.48, rh - 0.06), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("EBF3FF" if hi else "F8FBFF")))
            anim_ids.append(rid)
        cells = row.get("cells", [])
        for ci, val in enumerate(cells[:nc]):
            # Real proportional inline mini bar in column 3 (left half of cell, text right half — zero overlap)
            if ci == 3:
                col3_nums = [float(m.group(0)) for rr in rows[:7] if len(rr.get("cells", [])) > 3 for m in [re.search(r"[\d.]+", str(rr["cells"][3]))] if m]
                c3_max = max(col3_nums) if col3_nums else 100.0
                m_cur = re.search(r"[\d.]+", str(val))
                bar_ratio = (float(m_cur.group(0)) / c3_max) if (m_cur and c3_max > 0) else 0.5
                bx = tx0 + ci * col_w + 0.14
                by_b = ry + (rh - 0.10) / 2.0
                bw_t = col_w * 0.44
                shapes.append(xml_shape(seq.next(), f"表轨-{ri+1}", (bx, by_b, bw_t, 0.10), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill("DCE8FA")))
                shapes.append(xml_shape(seq.next(), f"表条-{ri+1}", (bx, by_b, max(0.08, bw_t * bar_ratio), 0.10), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(PAL["blue"] if hi else "60A5FA")))
                shapes.append(xml_textbox(seq.next(), f"表值-{ri+1}-{ci+1}", str(val), (bx + bw_t + 0.08, ry, col_w - bw_t - 0.30, rh), font_name=font, font_size_pt=11.0, color_hex=PAL["link"] if hi else PAL["ink"], bold=hi, align="r", anchor="ctr"))
            else:
                shapes.append(xml_textbox(seq.next(), f"表值-{ri+1}-{ci+1}", str(val), (tx0 + ci * col_w + 0.10, ry, col_w - 0.20, rh), font_name=font, font_size_pt=11.0, color_hex=PAL["link"] if (hi and ci == 1) else PAL["ink"], bold=(hi or ci == 0), align="l" if ci < 2 else "r", anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 17. gantt — 项目甘特图排期 (多色相泳道条)
# ---------------------------------------------------------------------------
def build_gantt(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.38, 11.95, 5.34
    _, card = draw_satin_card(seq, "甘特图底卡", (cx, cy, cw, ch))
    shapes.append(card)

    periods = slide.get("periods", ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"])
    tasks = slide.get("tasks", [])
    lbl_w = 2.48
    gx, gy = cx + lbl_w + 0.24, cy + 0.68
    gw, gh = cw - lbl_w - 0.56, ch - 0.96
    np = max(1, len(periods))
    pw = gw / np

    for pi, p in enumerate(periods):
        shapes.append(xml_textbox(seq.next(), f"甘特月-{pi+1}", str(p), (gx + pi * pw, cy + 0.26, pw, 0.30), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"甘特竖线-{pi+1}", (gx + pi * pw, gy, 0.01, gh), prst="rect", fill_xml=xml_solid_fill("E4EEFC")))

    nt = max(1, min(8, len(tasks)))
    rh = gh / nt
    bar_cols = ["1554B0", "1554B0", "1D6EF5", "1D6EF5", "93C5FD", "BFDBFE"]
    for ti, t in enumerate(tasks[:8]):
        ry = gy + ti * rh
        if ti % 2 == 1:
            shapes.append(xml_shape(seq.next(), f"甘特泳道-{ti+1}", (cx + 0.16, ry + 0.02, cw - 0.32, rh - 0.04), prst="roundRect", radius_in=0.04, fill_xml=xml_solid_fill("F8FBFF")))
        shapes.append(xml_textbox(seq.next(), f"任务名-{ti+1}", str(t.get("label", "")), (cx + 0.20, ry, lbl_w, rh), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, align="r", anchor="ctr"))
        s_idx, dur = max(0.0, float(t.get("start", 0))), max(0.5, float(t.get("duration", 2)))
        bx = gx + s_idx * pw
        bw_bar = min(gw - (bx - gx), dur * pw)
        bh = min(0.36, rh * 0.58)
        by = ry + (rh - bh) / 2.0
        col = bar_cols[ti % len(bar_cols)]
        fg_g = "FFFFFF" if col in ("1554B0",) else PAL["ink"]
        bg_bar = col if col in ("1554B0",) else ("BFDBFE" if col == "1D6EF5" else "D4E6FE")
        bid = seq.next()
        shapes.append(xml_shape(bid, f"甘特条-{ti+1}", (bx, by, max(0.38, bw_bar), bh), prst="roundRect", radius_in=0.07, fill_xml=xml_solid_fill(bg_bar)))
        anim_ids.append(bid)
        note = str(t.get("tag", ""))
        if note:
            shapes.append(xml_textbox(seq.next(), f"甘特标-{ti+1}", note, (bx + 0.08, by, max(0.25, bw_bar - 0.16), bh), font_name=font, font_size_pt=9.5, color_hex=fg_g, bold=True, align="ctr", anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 18. dash — 多卡综合经营快报 (4 图标 KPI 卡 + 面积迷你趋势 + 环形 + 进度榜)
# ---------------------------------------------------------------------------
def build_dash(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    kpis = slide.get("kpis", [])[:4]
    n = max(1, len(kpis))
    gap = 0.20
    kw = (11.95 - gap * (n - 1)) / n
    k_icons = ["bars", "shield", "person", "trend"]
    for i, k in enumerate(kpis):
        x = 0.68 + i * (kw + gap)
        hi = i == 0
        cid = seq.next()
        if hi:
            shapes.append(xml_shape(cid, f"快报主卡-{i+1}", (x, 1.38, kw, 1.44), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, card = draw_satin_card(seq, f"快报副卡-{i+1}", (x, 1.38, kw, 1.44))
            shapes.append(card)
        anim_ids.append(cid)
        shapes.extend(draw_icon_badge(seq, k_icons[i], x + kw - 0.56, 1.54, size=0.36, bg_hex="1D6EF5" if hi else PAL["tint"], fg_hex="FFFFFF" if hi else PAL["link"], rounded=0.09))
        fg_main = "FFFFFF" if hi else PAL["link"]
        fg_sub = "FFFFFF" if hi else PAL["muted"]
        shapes.append(xml_textbox(seq.next(), f"快报名-{i+1}", str(k.get("label", "")), (x + 0.20, 1.54, kw - 0.84, 0.28), font_name=font, font_size_pt=10.5, color_hex=fg_sub, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"快报值-{i+1}", str(k.get("value", "")), (x + 0.20, 1.88, kw - 0.40, 0.48), font_name=font, font_size_pt=24.0, color_hex=fg_main, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"快报幅-{i+1}", str(k.get("delta", "")), (x + 0.20, 2.42, kw - 0.40, 0.26), font_name=font, font_size_pt=10.0, color_hex=fg_sub, anchor="ctr"))

    py, ph = 3.02, 3.70
    pw = (11.95 - 0.24 * 2) / 3.0
    # Left panel: area sparkline
    p1x = 0.68
    _, c1 = draw_satin_card(seq, "快报趋势卡", (p1x, py, pw, ph))
    shapes.append(c1)
    shapes.extend(draw_icon_badge(seq, "trend", p1x + 0.22, py + 0.18, size=0.30, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    shapes.append(xml_textbox(seq.next(), "快报趋势标", str(slide.get("trend_title", "月度走势")), (p1x + 0.60, py + 0.18, pw - 0.82, 0.30), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    tvals = [float(v) for v in slide.get("trend_values", [32, 38, 41, 46, 52, 58, 64])]
    tvmax = max(tvals) * 1.15 if tvals else 100.0
    base_y = py + ph - 0.42
    pts = [(p1x + 0.28 + (pw - 0.56) * i / max(1, len(tvals) - 1), base_y - (ph - 1.24) * v / tvmax) for i, v in enumerate(tvals)]
    if len(pts) >= 2:
        shapes.append(xml_custom_polygon(seq.next(), "快报折线面", [(pts[0][0], base_y)] + pts + [(pts[-1][0], base_y)], fill_xml=xml_solid_fill(PAL["blue"], 16), closed=True))
    shapes.append(xml_custom_polygon(seq.next(), "快报折线", pts, fill_xml="<a:noFill/>", line_xml=xml_line(PAL["blue"], 2.4), closed=False))

    # Mid panel: donut + legend
    p2x = 0.68 + pw + 0.24
    _, c2 = draw_satin_card(seq, "快报构成卡", (p2x, py, pw, ph))
    shapes.append(c2)
    shapes.extend(draw_icon_badge(seq, "grid", p2x + 0.22, py + 0.18, size=0.30, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    shapes.append(xml_textbox(seq.next(), "快报构成标", str(slide.get("mix_title", "业务构成")), (p2x + 0.60, py + 0.18, pw - 0.82, 0.30), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    mix = slide.get("mix", [])
    mtot = sum(float(m.get("value", 1)) for m in mix) or 1.0
    ang = -90.0
    dcx, dcy = p2x + pw / 2.0, py + 1.80
    for i, m in enumerate(mix[:4]):
        sp = 360.0 * float(m.get("value", 1)) / mtot
        shapes.append(xml_ring_sector(seq.next(), f"快报环-{i+1}", dcx, dcy, 0.94, 0.56, ang, ang + sp - 1.5, MULTI_SERIES[i % len(MULTI_SERIES)]))
        ang += sp
    shapes.append(xml_shape(seq.next(), "快报环心底", (dcx - 0.52, dcy - 0.52, 1.04, 1.04), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
    shapes.append(xml_textbox(seq.next(), "快报环心", str(slide.get("mix_center", "100%")), (dcx - 0.52, dcy - 0.22, 1.04, 0.44), font_name=font, font_size_pt=16.0, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))

    # Right panel: top list with mini horizontal progress bars
    p3x = 0.68 + (pw + 0.24) * 2
    _, c3 = draw_satin_card(seq, "快报榜单卡", (p3x, py, pw, ph))
    shapes.append(c3)
    shapes.extend(draw_icon_badge(seq, "bars", p3x + 0.22, py + 0.18, size=0.30, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    shapes.append(xml_textbox(seq.next(), "快报榜单标", str(slide.get("top_title", "热门项目 Top 4")), (p3x + 0.60, py + 0.18, pw - 0.82, 0.30), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    tops = slide.get("tops", [])
    for i, t in enumerate(tops[:4]):
        ty = py + 0.72 + i * 0.70
        shapes.append(xml_textbox(seq.next(), f"榜名-{i+1}", f"0{i+1}  {t.get('label','')}", (p3x + 0.22, ty, pw - 1.30, 0.30), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], bold=(i == 0), anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"榜值-{i+1}", str(t.get("value", "")), (p3x + pw - 1.12, ty, 0.90, 0.30), font_name=font, font_size_pt=11.5, color_hex=PAL["link"], bold=True, align="r", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"榜轨-{i+1}", (p3x + 0.22, ty + 0.36, pw - 0.44, 0.10), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill("E2ECFA")))
        top_nums = [float(m.group(0)) for tt in tops[:4] for m in [re.search(r"[\d.]+", str(tt.get("value", "0")))] if m]
        t_max = max(top_nums) if top_nums else 100.0
        m_t = re.search(r"[\d.]+", str(t.get("value", "0")))
        t_ratio = (float(m_t.group(0)) / t_max) if (m_t and t_max > 0) else 0.5
        shapes.append(xml_shape(seq.next(), f"榜条-{i+1}", (p3x + 0.22, ty + 0.36, max(0.15, (pw - 0.44) * t_ratio), 0.10), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(PAL["blue"] if i == 0 else "60A5FA")))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 19. insight — 数据洞察页 (1:1 浅蓝几何火箭/增长主视觉 + 右侧大结论与3卡)
# ---------------------------------------------------------------------------
def build_insight(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    # Left light-blue radial geometric visual card (1:1 HTML #12 aesthetic!)
    lid, lcard = draw_satin_card(seq, "洞察主视觉卡", (0.68, 1.44, 4.10, 5.24))
    shapes.append(lcard)
    anim_ids.append(lid)
    vcx, vcy = 2.73, 3.40
    shapes.append(xml_shape(seq.next(), "光环外", (vcx - 1.38, vcy - 1.38, 2.76, 2.76), prst="ellipse", fill_xml=xml_solid_fill("EBF3FF")))
    shapes.append(xml_shape(seq.next(), "光环中", (vcx - 0.96, vcy - 0.96, 1.92, 1.92), prst="ellipse", fill_xml=xml_solid_fill("D4E6FE")))
    shapes.extend(draw_icon_badge(seq, "rocket", vcx - 0.54, vcy - 0.54, size=1.08, bg_hex=PAL["blue"], fg_hex="FFFFFF", rounded=0.54))
    shapes.append(xml_textbox(seq.next(), "洞察大标", str(slide.get("hero_stat", "42%")), (0.98, 4.92, 3.50, 0.86), font_name=font, font_size_pt=48.0, color_hex=PAL["link"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "洞察大标注", str(slide.get("hero_label", "核心增长贡献占比")), (0.98, 5.84, 3.50, 0.42), font_name=font, font_size_pt=13.0, color_hex=PAL["muted"], bold=True, align="ctr", anchor="ctr"))

    rx, rw = 5.10, 7.53
    shapes.append(xml_pill_badge(seq.next(), "洞察徽标", "数据洞察 · INSIGHT", (rx, 1.52, 1.95, 0.30), PAL["tint"], PAL["link"], "B8D4FA", font_name=font, font_size_pt=10.0))
    shapes.append(xml_textbox(seq.next(), "洞察主观点", str(slide.get("statement", "")), (rx, 1.98, rw, 1.24), font_name=font, font_size_pt=25.0, color_hex=PAL["ink"], bold=True, line_spacing_pct=125000, anchor="t"))
    shapes.append(xml_textbox(seq.next(), "洞察详述", str(slide.get("detail", "")), (rx, 3.30, rw, 1.15), font_name=font, font_size_pt=12.5, color_hex=PAL["muted"], line_spacing_pct=142000, anchor="t"))

    evids = slide.get("evidence", [])[:3]
    ew = (rw - 0.20 * 2) / 3.0
    for i, ev in enumerate(evids):
        ex = rx + i * (ew + 0.20)
        eid = seq.next()
        shapes.append(xml_shape(eid, f"佐证卡-{i+1}", (ex, 4.72, ew, 1.96), prst="roundRect", radius_in=0.14, fill_xml=xml_solid_fill("1554B0" if i == 0 else "FFFFFF"), line_xml=xml_line(PAL["border"], 0.9), effect_xml=xml_blue_shadow()))
        anim_ids.append(eid)
        fg_v = "FFFFFF" if i == 0 else PAL["link"]
        fg_l = "FFFFFF" if i == 0 else PAL["ink"]
        fg_n = "FFFFFF" if i == 0 else PAL["muted"]
        shapes.append(xml_textbox(seq.next(), f"佐证值-{i+1}", str(ev.get("value", "")), (ex + 0.20, 4.94, ew - 0.40, 0.58), font_name=font, font_size_pt=24.0, color_hex=fg_v, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"佐证名-{i+1}", str(ev.get("label", "")), (ex + 0.20, 5.60, ew - 0.40, 0.34), font_name=font, font_size_pt=12.0, color_hex=fg_l, bold=True, anchor="t"))
        shapes.append(xml_textbox(seq.next(), f"佐证注-{i+1}", str(ev.get("note", "")), (ex + 0.20, 5.98, ew - 0.40, 0.48), font_name=font, font_size_pt=10.0, color_hex=fg_n, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 20. flow — 横向业务流程图 (全步矢量图标徽章 + 底部详情卡)
# ---------------------------------------------------------------------------
def build_flow(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    steps = slide.get("steps", [])[:5]
    n = max(1, len(steps))
    gap = 0.26
    sw = (11.95 - gap * (n - 1)) / n
    sy, sh = 1.48, 2.74
    f_icons = ["spark", "grid", "target", "trend", "shield"]

    for i, st in enumerate(steps):
        x = 0.68 + i * (sw + gap)
        hi = bool(st.get("highlight", i == 0))
        sid = seq.next()
        if hi:
            shapes.append(xml_shape(sid, f"流程卡-{i+1}", (x, sy, sw, sh), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, card = draw_satin_card(seq, f"流程卡-{i+1}", (x, sy, sw, sh))
            shapes.append(card)
        anim_ids.append(sid)
        shapes.extend(draw_icon_badge(seq, f_icons[i % len(f_icons)], x + sw / 2.0 - 0.22, sy + 0.22, size=0.44, bg_hex="1D6EF5" if hi else PAL["tint"], fg_hex="FFFFFF" if hi else PAL["link"], rounded=0.11))
        fg_t = "FFFFFF" if hi else PAL["ink"]
        fg_m = "FFFFFF" if hi else PAL["muted"]
        shapes.append(xml_textbox(seq.next(), f"流程名-{i+1}", str(st.get("title", "")), (x + 0.14, sy + 0.78, sw - 0.28, 0.38), font_name=font, font_size_pt=14.0, color_hex=fg_t, bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程耗时-{i+1}", str(st.get("metric", "")), (x + 0.14, sy + 1.22, sw - 0.28, 0.44), font_name=font, font_size_pt=20.0, color_hex="FFFFFF" if hi else PAL["link"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程说-{i+1}", str(st.get("desc", "")), (x + 0.14, sy + 1.76, sw - 0.28, 0.78), font_name=font, font_size_pt=10.0, color_hex=fg_m, align="ctr", anchor="t"))
        if i < n - 1:
            shapes.append(xml_textbox(seq.next(), f"流向箭头-{i+1}", "→", (x + sw, sy + sh / 2.0 - 0.18, gap, 0.36), font_name=font, font_size_pt=16.0, color_hex=PAL["link"], bold=True, align="ctr", anchor="ctr"))

    _, bcard = draw_satin_card(seq, "流程细节卡", (0.68, 4.44, 11.95, 2.28))
    shapes.append(bcard)
    shapes.extend(draw_icon_badge(seq, "check", 0.94, 4.64, size=0.32, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.08))
    shapes.append(xml_textbox(seq.next(), "流程细节标", str(slide.get("detail_title", "关键工程保障机制")), (1.36, 4.64, 10.9, 0.34), font_name=font, font_size_pt=14.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    pts = slide.get("highlights", [])[:3]
    pw = (11.40 - 0.24 * 2) / 3.0
    for i, p in enumerate(pts):
        px = 0.96 + i * (pw + 0.24)
        shapes.append(xml_shape(seq.next(), f"流程要点底-{i+1}", (px, 5.14, pw, 1.34), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill(PAL["tint"])))
        shapes.append(xml_pill_badge(seq.next(), f"要点号-{i+1}", f"0{i+1}", (px + 0.16, 5.28, 0.40, 0.28), PAL["link"], "FFFFFF", font_name=font, font_size_pt=9.5))
        shapes.append(xml_textbox(seq.next(), f"流程要点名-{i+1}", str(p.get("title", "")), (px + 0.64, 5.26, pw - 0.80, 0.32), font_name=font, font_size_pt=12.0, color_hex=PAL["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"流程要点说-{i+1}", str(p.get("body", "")), (px + 0.16, 5.66, pw - 0.32, 0.72), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 21. org — 组织架构图 (节点建筑/团队图标 + 底部构成条)
# ---------------------------------------------------------------------------
def build_org(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cx, cy, cw, ch = 0.68, 1.38, 11.95, 5.34
    _, card = draw_satin_card(seq, "组织架构底卡", (cx, cy, cw, ch))
    shapes.append(card)

    root = slide.get("root", {"name": "云原生演进指导委员会", "count": "总计 220 人"})
    depts = slide.get("departments", [])[:6]
    rw, rh = 3.60, 0.90
    rx, ry = cx + (cw - rw) / 2.0, cy + 0.34
    rid = seq.next()
    shapes.append(xml_shape(rid, "组织根节点", (rx, ry, rw, rh), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
    anim_ids.append(rid)
    shapes.extend(draw_icon_badge(seq, "building", rx + 0.22, ry + 0.24, size=0.42, bg_hex="1D6EF5", fg_hex="FFFFFF", rounded=0.10))
    shapes.append(xml_textbox(seq.next(), "组织根名", str(root.get("name", "")), (rx + 0.76, ry + 0.14, rw - 0.92, 0.34), font_name=font, font_size_pt=13.5, color_hex="FFFFFF", bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "组织根数", str(root.get("count", "")), (rx + 0.76, ry + 0.48, rw - 0.92, 0.28), font_name=font, font_size_pt=10.5, color_hex="FFFFFF", anchor="ctr"))

    nd = max(1, len(depts))
    gap = 0.18
    dw = (cw - 0.56 - gap * (nd - 1)) / nd
    dx0 = cx + 0.28
    mid_y = ry + rh + 0.42
    shapes.append(xml_shape(seq.next(), "组织主干", (cx + cw / 2.0 - 0.01, ry + rh, 0.02, 0.42), prst="rect", fill_xml=xml_solid_fill("93C5FD")))
    if nd > 1:
        shapes.append(xml_shape(seq.next(), "组织横杠", (dx0 + dw / 2.0, mid_y, (nd - 1) * (dw + gap), 0.02), prst="rect", fill_xml=xml_solid_fill("93C5FD")))

    dy, dh = mid_y + 0.38, 2.26
    d_icons = ["grid", "sliders", "shield", "check", "person", "bars"]
    for i, d in enumerate(depts):
        x = dx0 + i * (dw + gap)
        shapes.append(xml_shape(seq.next(), f"组织分支-{i+1}", (x + dw / 2.0 - 0.01, mid_y, 0.02, 0.38), prst="rect", fill_xml=xml_solid_fill("93C5FD")))
        hi = bool(d.get("highlight", i == 0))
        did = seq.next()
        shapes.append(xml_shape(did, f"部门卡-{i+1}", (x, dy, dw, dh), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill("EBF3FF" if hi else "FFFFFF"), line_xml=xml_line(PAL["blue"] if hi else PAL["border"], 1.3 if hi else 0.9)))
        anim_ids.append(did)
        shapes.extend(draw_icon_badge(seq, d_icons[i % len(d_icons)], x + dw / 2.0 - 0.18, dy + 0.18, size=0.36, bg_hex=PAL["link"] if hi else PAL["tint"], fg_hex="FFFFFF" if hi else PAL["link"], rounded=0.09))
        shapes.append(xml_textbox(seq.next(), f"部门名-{i+1}", str(d.get("name", "")), (x + 0.12, dy + 0.62, dw - 0.24, 0.36), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"部门数-{i+1}", str(d.get("count", "")), (x + 0.12, dy + 1.02, dw - 0.24, 0.42), font_name=font, font_size_pt=20.0, color_hex=PAL["link"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"部门责-{i+1}", str(d.get("role", "")), (x + 0.12, dy + 1.48, dw - 0.24, 0.68), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], align="ctr", anchor="t"))

    tot_n = sum(max(1, int(d.get("headcount", 10))) for d in depts)
    bx, by, bw_all, bh_all = cx + 0.28, cy + ch - 0.60, cw - 0.56, 0.34
    cur = bx
    org_cols = ["0F2A52", "1554B0", "2563EB", "3B5B8F", "4E678A", "0B3EA8"]
    for i, d in enumerate(depts):
        seg_w = bw_all * max(1, int(d.get("headcount", 10))) / tot_n
        shapes.append(xml_shape(seq.next(), f"人员占比段-{i+1}", (cur, by, max(0.2, seg_w - 0.03), bh_all), prst="roundRect", radius_in=0.05, fill_xml=xml_solid_fill(org_cols[i % len(org_cols)])))
        if seg_w > 0.85:
            shapes.append(xml_textbox(seq.next(), f"人员占比字-{i+1}", f"{int(d.get('headcount',0))/tot_n*100:.0f}%", (cur, by, seg_w - 0.03, bh_all), font_name=font, font_size_pt=9.5, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
        cur += seg_w
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 22. risk — 风险评估矩阵 (右侧带风险排行迷你柱图)
# ---------------------------------------------------------------------------
def build_risk(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "风险矩阵底卡", (cx, cy, cw, ch))
    shapes.append(card)

    px, py, pw, ph = cx + 0.72, cy + 0.40, cw - 1.05, ch - 0.94
    hw, hh = pw / 2.0, ph / 2.0
    shapes.append(xml_shape(seq.next(), "低风险区", (px, py + hh, hw, hh), prst="rect", fill_xml=xml_solid_fill("F4F8FF")))
    shapes.append(xml_shape(seq.next(), "中风险区A", (px, py, hw, hh), prst="rect", fill_xml=xml_solid_fill("EEF4FD")))
    shapes.append(xml_shape(seq.next(), "中风险区B", (px + hw, py + hh, hw, hh), prst="rect", fill_xml=xml_solid_fill("FEF7E6")))
    shapes.append(xml_shape(seq.next(), "高风险管控区", (px + hw, py, hw, hh), prst="rect", fill_xml=xml_solid_fill("FEECEF")))
    shapes.append(xml_textbox(seq.next(), "高危标签", "重点管控区", (px + pw - 1.35, py + 0.12, 1.25, 0.28), font_name=font, font_size_pt=10.0, color_hex=PAL["red"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "风险X轴", "发生可能性 →", (px + pw - 1.8, py + ph + 0.10, 1.8, 0.26), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], bold=True, align="r", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "风险Y轴", "↑ 业务影响", (px + 0.04, py - 0.30, 1.35, 0.26), font_name=font, font_size_pt=9.5, color_hex=PAL["muted"], bold=True, align="l", anchor="ctr"))

    risks = slide.get("risks", [])[:8]
    for i, r in enumerate(risks, 1):
        xv, yv = min(0.92, max(0.08, float(r.get("prob", 50)) / 100.0)), min(0.92, max(0.08, float(r.get("impact", 50)) / 100.0))
        is_hi = xv >= 0.5 and yv >= 0.5
        col = PAL["red"] if is_hi else (PAL["amber"] if (xv >= 0.5 or yv >= 0.5) else PAL["link"])
        rx, ry = px + pw * xv, py + ph * (1.0 - yv)
        rid = seq.next()
        shapes.append(xml_shape(rid, f"风险点-{i}", (rx - 0.22, ry - 0.22, 0.44, 0.44), prst="ellipse", fill_xml=xml_solid_fill(col), line_xml=xml_line("FFFFFF", 1.8)))
        anim_ids.append(rid)
        shapes.append(xml_textbox(seq.next(), f"风险号-{i}", str(i), (rx - 0.22, ry - 0.22, 0.44, 0.44), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"风险名-{i}", str(r.get("label", "")), (rx - 0.78, ry + 0.24, 1.56, 0.26), font_name=font, font_size_pt=9.5, color_hex=PAL["ink"], bold=is_hi, align="ctr", anchor="ctr"))

    if has_ins:
        mini = [(f"#{i}", float(r.get("prob", 50)) * float(r.get("impact", 50)) / 100.0, i <= 2) for i, r in enumerate(risks[:6], 1)]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="shield")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 23. persona — 用户画像卡 (人形矢量头像 + 图标指标卡)
# ---------------------------------------------------------------------------
def build_persona(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    lx, ly, lw, lh = 0.68, 1.38, 4.35, 5.34
    lid, lcard = draw_satin_card(seq, "画像档案卡", (lx, ly, lw, lh))
    shapes.append(lcard)
    anim_ids.append(lid)
    shapes.append(xml_shape(seq.next(), "画像头底", (lx + 0.24, ly + 0.24, lw - 0.48, 1.18), prst="roundRect", radius_in=0.12, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270)))
    shapes.extend(draw_icon_badge(seq, "person", lx + 0.42, ly + 0.48, size=0.66, bg_hex="1D6EF5", fg_hex="FFFFFF", rounded=0.33))
    shapes.append(xml_textbox(seq.next(), "画像姓名", str(slide.get("name", "")), (lx + 1.22, ly + 0.38, lw - 1.62, 0.40), font_name=font, font_size_pt=17.0, color_hex="FFFFFF", bold=True, anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "画像身份", str(slide.get("role", "")), (lx + 1.22, ly + 0.82, lw - 1.62, 0.40), font_name=font, font_size_pt=10.5, color_hex="FFFFFF", anchor="ctr"))
    quote = str(slide.get("quote", ""))
    shapes.append(xml_shape(seq.next(), "画像语录底", (lx + 0.24, ly + 1.58, lw - 0.48, 0.88), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(PAL["tint"])))
    shapes.append(xml_textbox(seq.next(), "画像语录", quote, (lx + 0.40, ly + 1.66, lw - 0.80, 0.72), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], anchor="ctr"))

    for i, tr in enumerate(slide.get("traits", [])[:4]):
        ty = ly + 2.68 + i * 0.60
        sc = min(100, max(5, int(tr.get("score", 70))))
        shapes.append(xml_textbox(seq.next(), f"特征名-{i+1}", str(tr.get("label", "")), (lx + 0.24, ty, 2.3, 0.24), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"特征分-{i+1}", f"{sc}", (lx + lw - 0.90, ty, 0.66, 0.24), font_name=font, font_size_pt=10.5, color_hex=PAL["link"], bold=True, align="r", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"特征轨-{i+1}", (lx + 0.24, ty + 0.30, lw - 0.48, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("E2ECFA")))
        shapes.append(xml_shape(seq.next(), f"特征条-{i+1}", (lx + 0.24, ty + 0.30, (lw - 0.48) * sc / 100.0, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(PAL["blue"])))

    rx, rw = 5.27, 7.36
    pkpis = slide.get("kpis", [])[:3]
    kw = (rw - 0.20 * 2) / 3.0
    p_icons = ["bars", "trend", "spark"]
    for i, k in enumerate(pkpis):
        kx = rx + i * (kw + 0.20)
        kid, kcard = draw_satin_card(seq, f"画像指标-{i+1}", (kx, ly, kw, 1.34))
        shapes.append(kcard)
        anim_ids.append(kid)
        shapes.extend(draw_icon_badge(seq, p_icons[i], kx + kw - 0.54, ly + 0.20, size=0.32, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.08))
        shapes.append(xml_textbox(seq.next(), f"画像指标名-{i+1}", str(k.get("label", "")), (kx + 0.20, ly + 0.22, kw - 0.80, 0.28), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"画像指标值-{i+1}", str(k.get("value", "")), (kx + 0.20, ly + 0.58, kw - 0.40, 0.54), font_name=font, font_size_pt=24.0, color_hex=PAL["link"], bold=True, anchor="ctr"))

    _, ncard = draw_satin_card(seq, "核心需求卡", (rx, ly + 1.56, rw, 3.78))
    shapes.append(ncard)
    shapes.extend(draw_icon_badge(seq, "target", rx + 0.26, ly + 1.76, size=0.32, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.08))
    shapes.append(xml_textbox(seq.next(), "需求卡标", "核心诉求与高频场景", (rx + 0.68, ly + 1.76, rw - 0.94, 0.34), font_name=font, font_size_pt=14.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    for i, nd in enumerate(slide.get("needs", [])[:4]):
        ny = ly + 2.28 + i * 0.72
        shapes.append(xml_pill_badge(seq.next(), f"需求号-{i+1}", f"0{i+1}", (rx + 0.26, ny + 0.08, 0.46, 0.36), PAL["link"], "FFFFFF", font_name=font, font_size_pt=10.5))
        shapes.append(xml_textbox(seq.next(), f"需求文-{i+1}", str(nd), (rx + 0.86, ny, rw - 1.12, 0.54), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], anchor="ctr"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 24. journey — 用户旅程图 (曲线面积填充 + 阶段图标)
# ---------------------------------------------------------------------------
def build_journey(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    stages = slide.get("stages", [])[:6]
    n = max(2, len(stages))
    cx, cy, cw, ch = 0.68, 1.38, 11.95, 2.86
    _, card = draw_satin_card(seq, "旅程情绪曲线卡", (cx, cy, cw, ch))
    shapes.append(card)

    px, pw = cx + 0.88, cw - 1.76
    y_top, y_bot = cy + 0.62, cy + ch - 0.74
    pts = [(px + pw * i / (n - 1), y_bot - (y_bot - y_top) * ((float(st.get("score", 0)) + 2.0) / 4.0)) for i, st in enumerate(stages)]
    if len(pts) >= 2:
        shapes.append(xml_custom_polygon(seq.next(), "情绪面积", [(pts[0][0], y_bot)] + pts + [(pts[-1][0], y_bot)], fill_xml=xml_solid_fill(PAL["blue"], 14), closed=True))
    lid = seq.next()
    shapes.append(xml_custom_polygon(lid, "情绪曲线", pts, fill_xml="<a:noFill/>", line_xml=xml_line(PAL["blue"], 2.6), closed=False))
    anim_ids.append(lid)

    for i, (st, (nx, ny)) in enumerate(zip(stages, pts)):
        sc = float(st.get("score", 0))
        col = PAL["red"] if sc < 0 else (PAL["green"] if sc > 0.8 else PAL["link"])
        did = seq.next()
        shapes.append(xml_shape(did, f"旅程点-{i+1}", (nx - 0.16, ny - 0.16, 0.32, 0.32), prst="ellipse", fill_xml=xml_solid_fill(col), line_xml=xml_line("FFFFFF", 2.0)))
        anim_ids.append(did)
        shapes.append(xml_textbox(seq.next(), f"旅程阶段-{i+1}", str(st.get("name", "")), (nx - 0.72, cy + ch - 0.46, 1.44, 0.30), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))

    bw = (11.95 - 0.24 * 2) / 3.0
    j_icons = ["target", "shield", "spark"]
    for i, p in enumerate(slide.get("panels", [])[:3]):
        bx = 0.68 + i * (bw + 0.24)
        pid, pcard = draw_satin_card(seq, f"旅程下卡-{i+1}", (bx, 4.46, bw, 2.26))
        shapes.append(pcard)
        anim_ids.append(pid)
        shapes.extend(draw_icon_badge(seq, j_icons[i], bx + 0.24, 4.68, size=0.34, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.08))
        shapes.append(xml_textbox(seq.next(), f"旅程标-{i+1}", str(p.get("title", "")), (bx + 0.68, 4.68, bw - 0.92, 0.34), font_name=font, font_size_pt=13.0, color_hex=PAL["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"旅程文-{i+1}", str(p.get("body", "")), (bx + 0.24, 5.18, bw - 0.48, 1.34), font_name=font, font_size_pt=11.5, color_hex=PAL["muted"], line_spacing_pct=140, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 25. cases — 标杆案例展示卡 (四色相行业头卡 + 编号三段拆解)
# ---------------------------------------------------------------------------
def build_cases(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cards = slide.get("cases", [])[:4]
    n = max(1, len(cards))
    gap = 0.20
    cw = (11.95 - gap * (n - 1)) / n
    c_icons = ["building", "shield", "spark", "trend"]
    for i, c in enumerate(cards):
        x = 0.68 + i * (cw + gap)
        hi = i == 0
        cid = seq.next()
        if hi:
            shapes.append(xml_shape(cid, f"案例主卡-{i+1}", (x, 1.38, cw, 1.92), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, card = draw_satin_card(seq, f"案例卡-{i+1}", (x, 1.38, cw, 1.92))
            shapes.append(card)
        anim_ids.append(cid)
        shapes.extend(draw_icon_badge(seq, c_icons[i], x + cw - 0.54, 1.54, size=0.34, bg_hex="1D6EF5" if hi else PAL["tint"], fg_hex="FFFFFF" if hi else PAL["link"], rounded=0.08))
        fg_m, fg_s = ("FFFFFF", "FFFFFF") if hi else (PAL["ink"], PAL["muted"])
        shapes.append(xml_textbox(seq.next(), f"案例行业-{i+1}", str(c.get("industry", "")), (x + 0.20, 1.54, cw - 0.84, 0.26), font_name=font, font_size_pt=10.0, color_hex=fg_s, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"案例客户-{i+1}", str(c.get("client", "")), (x + 0.20, 1.84, cw - 0.40, 0.30), font_name=font, font_size_pt=12.5, color_hex=fg_m, bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"案例数-{i+1}", str(c.get("metric", "")), (x + 0.20, 2.22, cw - 0.40, 0.58), font_name=font, font_size_pt=26.0, color_hex="FFFFFF" if hi else PAL["link"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"案例注-{i+1}", str(c.get("metric_label", "")), (x + 0.20, 2.84, cw - 0.40, 0.28), font_name=font, font_size_pt=10.0, color_hex=fg_s, anchor="ctr"))

    _, scard = draw_satin_card(seq, "案例拆解卡", (0.68, 3.54, 11.95, 3.18))
    shapes.append(scard)
    story = slide.get("story", [])[:3]
    sw = (11.35 - 0.28 * 2) / 3.0
    for i, st in enumerate(story):
        sx = 0.98 + i * (sw + 0.28)
        shapes.append(xml_pill_badge(seq.next(), f"拆解标-{i+1}", str(st.get("tag", "")), (sx, 3.84, 1.38, 0.34), PAL["link"] if i == 2 else PAL["tint"], "FFFFFF" if i == 2 else PAL["link"], font_name=font, font_size_pt=10.5))
        shapes.append(xml_textbox(seq.next(), f"拆解文-{i+1}", str(st.get("body", "")), (sx, 4.36, sw, 2.08), font_name=font, font_size_pt=12.5, color_hex=PAL["ink"] if i == 2 else PAL["muted"], bold=(i == 2), line_spacing_pct=145000, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 26. checklist — 行动清单 (右侧进度环 + 底部迷你条)
# ---------------------------------------------------------------------------
def build_checklist(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    items = slide.get("items", [])[:7]
    cx, cy, cw, ch = 0.68, 1.38, 8.45, 5.34
    _, card = draw_satin_card(seq, "清单底卡", (cx, cy, cw, ch))
    shapes.append(card)

    ni = max(1, len(items))
    rh = min(0.70, (ch - 0.48) / ni)
    done_cnt = 0
    for i, it in enumerate(items):
        ry = cy + 0.24 + i * rh
        done = bool(it.get("done", False))
        if done:
            done_cnt += 1
        bid = seq.next()
        shapes.append(xml_shape(bid, f"清单行-{i+1}", (cx + 0.22, ry + 0.04, cw - 0.44, rh - 0.08), prst="roundRect", radius_in=0.07, fill_xml=xml_solid_fill("EBF3FF" if done else "F8FBFF")))
        anim_ids.append(bid)
        shapes.append(xml_shape(seq.next(), f"勾选框-{i+1}", (cx + 0.36, ry + (rh - 0.28) / 2.0, 0.28, 0.28), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(PAL["link"] if done else "FFFFFF"), line_xml=xml_line(PAL["link"] if done else "94A3B8", 1.2)))
        if done:
            shapes.append(xml_textbox(seq.next(), f"勾号-{i+1}", "✓", (cx + 0.36, ry + (rh - 0.28) / 2.0, 0.28, 0.28), font_name=font, font_size_pt=11.0, color_hex="FFFFFF", bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"清单文-{i+1}", str(it.get("text", "")), (cx + 0.78, ry, cw - 3.24, rh), font_name=font, font_size_pt=11.5, color_hex=PAL["ink"], bold=done, anchor="ctr"))
        meta = f"{it.get('owner', '')}  ·  {it.get('due', '')}".strip(" ·")
        shapes.append(xml_textbox(seq.next(), f"清单责-{i+1}", meta, (cx + cw - 2.40, ry, 2.08, rh), font_name=font, font_size_pt=10.0, color_hex=PAL["muted"], align="r", anchor="ctr"))

    rx, rw = cx + cw + 0.24, 3.26
    _, rcard = draw_satin_card(seq, "清单进度卡", (rx, cy, rw, ch))
    shapes.append(rcard)
    pct = int(round(done_cnt / ni * 100))
    shapes.extend(draw_icon_badge(seq, "check", rx + 0.24, cy + 0.24, size=0.30, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    shapes.append(xml_textbox(seq.next(), "进度卡标", "准备进度", (rx + 0.62, cy + 0.24, rw - 0.86, 0.30), font_name=font, font_size_pt=12.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    gx, gy = rx + rw / 2.0, cy + 2.08
    shapes.append(xml_ring_sector(seq.next(), "进度底环", gx, gy, 1.04, 0.78, 0.0, 360.0, "E2ECFA"))
    if pct > 0:
        shapes.append(xml_ring_sector(seq.next(), "进度实环", gx, gy, 1.04, 0.78, -90.0, -90.0 + 360.0 * pct / 100.0, PAL["blue"]))
    shapes.append(xml_shape(seq.next(), "进度心底", (gx - 0.74, gy - 0.74, 1.48, 1.48), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF")))
    shapes.append(xml_textbox(seq.next(), "进度值", f"{pct}%", (gx - 0.72, gy - 0.30, 1.44, 0.60), font_name=font, font_size_pt=28.0, color_hex=PAL["link"], bold=True, align="ctr", anchor="ctr"))
    shapes.append(xml_textbox(seq.next(), "进度计", f"已完成 {done_cnt} / {ni} 项", (rx + 0.24, cy + 3.36, rw - 0.48, 0.34), font_name=font, font_size_pt=12.5, color_hex=PAL["ink"], bold=True, align="ctr", anchor="ctr"))

    # Clean breathing space below progress counter
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 27. guide — 阅读与结构指南 (1:1 矢量图标徽章卡)
# ---------------------------------------------------------------------------
def build_guide(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    cards = slide.get("items", [])[:6]
    cols = 2
    gap_x, gap_y = 0.28, 0.24
    cw = (11.95 - gap_x) / cols
    rows = max(1, (len(cards) + 1) // 2)
    ch = min(1.64, (5.34 - gap_y * (rows - 1)) / rows)
    g_icons = ["arrows", "grid", "bars", "sliders", "target", "check"]
    for i, it in enumerate(cards):
        r, c = divmod(i, cols)
        x = 0.68 + c * (cw + gap_x)
        y = 1.38 + r * (ch + gap_y)
        cid, card = draw_satin_card(seq, f"指南卡-{i+1}", (x, y, cw, ch))
        shapes.append(card)
        anim_ids.append(cid)
        shapes.extend(draw_icon_badge(seq, g_icons[i % len(g_icons)], x + 0.26, y + 0.28, size=0.52, bg_hex=PAL["blue"] if i % 2 == 0 else PAL["link"], fg_hex="FFFFFF", rounded=0.12))
        shapes.append(xml_textbox(seq.next(), f"指南名-{i+1}", str(it.get("title", "")), (x + 0.96, y + 0.26, cw - 1.20, 0.36), font_name=font, font_size_pt=14.5, color_hex=PAL["ink"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"指南说-{i+1}", str(it.get("desc", "")), (x + 0.96, y + 0.68, cw - 1.20, ch - 0.84), font_name=font, font_size_pt=11.0, color_hex=PAL["muted"], line_spacing_pct=136, anchor="t"))
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "fade"


# ---------------------------------------------------------------------------
# 28. race — 动态排行竞赛页 (向右擦除动效 + 右侧迷你柱图)
# ---------------------------------------------------------------------------
def build_race(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    has_ins = bool(slide.get("insight"))
    cw = 8.45 if has_ins else 11.95
    cx, cy, ch = 0.68, 1.38, 5.34
    _, card = draw_satin_card(seq, "排行竞赛底卡", (cx, cy, cw, ch))
    shapes.append(card)

    items = sorted(slide.get("items", []), key=lambda x: float(x.get("value", 0)), reverse=True)[:7]
    vmax = max((float(it.get("value", 1)) for it in items), default=100.0)
    lbl_w = 1.95
    bx0, max_bw = cx + lbl_w + 0.26, cw - lbl_w - 1.48
    ni = max(1, len(items))
    rh = min(0.64, (ch - 0.78) / ni)

    for i, it in enumerate(items):
        ry = cy + 0.34 + i * rh
        v = float(it.get("value", 0))
        bw_bar = max(0.35, max_bw * v / vmax)
        bh = min(0.38, rh * 0.62)
        by = ry + (rh - bh) / 2.0
        col = PAL["link"] if i == 0 else (PAL["blue"] if i == 1 else (PAL["cyan"] if i == 2 else "93C5FD"))
        shapes.append(xml_textbox(seq.next(), f"竞赛名-{i+1}", f"#{i+1}  {it.get('label','')}", (cx + 0.18, ry, lbl_w, rh), font_name=font, font_size_pt=11.0, color_hex=PAL["ink"], bold=(i < 2), align="r", anchor="ctr"))
        bid = seq.next()
        shapes.append(xml_shape(bid, f"竞赛条-{i+1}", (bx0, by, bw_bar, bh), prst="roundRect", radius_in=0.07, fill_xml=xml_solid_fill(col)))
        anim_ids.append(bid)
        unit = str(slide.get("unit", ""))
        shapes.append(xml_textbox(seq.next(), f"竞赛值-{i+1}", f"{v:g}{unit}", (bx0 + bw_bar + 0.10, ry, 0.96, rh), font_name=font, font_size_pt=11.0, color_hex=PAL["link"] if i == 0 else PAL["muted"], bold=(i == 0), anchor="ctr"))

    period = str(slide.get("period_badge", "Q4 终榜"))
    shapes.append(xml_pill_badge(seq.next(), "竞赛期次", period, (cx + cw - 1.55, cy + ch - 0.56, 1.30, 0.34), PAL["tint"], PAL["link"], "B8D4FA", font_name=font, font_size_pt=11.0))

    if has_ins:
        mini = [(str(it.get("label", "")), float(it.get("value", 0)), i == 0) for i, it in enumerate(items[:6])]
        iid, ish = draw_html_insight_panel(seq, slide, (cx + cw + 0.24, cy, 3.26, ch), font, mini_bars=mini, icon_kind="bars")
        shapes.extend(ish)
        anim_ids.append(iid)
    shapes.extend(_footer(seq, slide, font))
    return shapes, anim_ids, "wipe-right"


# ---------------------------------------------------------------------------
# 29. sim — 三档情景试算看板 (左滑块+三档切换器 + 右三卡与对照条)
# ---------------------------------------------------------------------------
def build_sim(seq, slide: Dict[str, Any], slide_idx: int, total: int, font: str) -> Tuple[List[str], List[int], str]:
    shapes = draw_html_header(seq, slide, slide_idx, total, font)
    anim_ids: List[int] = []
    lx, ly, lw, lh = 0.68, 1.38, 3.85, 5.34
    _, lcard = draw_satin_card(seq, "试算参数卡", (lx, ly, lw, lh))
    shapes.append(lcard)
    shapes.extend(draw_icon_badge(seq, "sliders", lx + 0.24, ly + 0.22, size=0.30, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    shapes.append(xml_textbox(seq.next(), "参数卡标", "关键敏感度参数", (lx + 0.62, ly + 0.22, lw - 0.86, 0.30), font_name=font, font_size_pt=13.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))

    for i, p in enumerate(slide.get("params", [])[:4]):
        py = ly + 0.74 + i * 0.94
        pct = min(100, max(5, int(p.get("pct", 50))))
        shapes.append(xml_textbox(seq.next(), f"参数名-{i+1}", str(p.get("label", "")), (lx + 0.24, py, 2.0, 0.26), font_name=font, font_size_pt=10.5, color_hex=PAL["muted"], bold=True, anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"参数值-{i+1}", str(p.get("value", "")), (lx + lw - 1.34, py, 1.10, 0.26), font_name=font, font_size_pt=13.0, color_hex=PAL["link"], bold=True, align="r", anchor="ctr"))
        shapes.append(xml_shape(seq.next(), f"滑轨-{i+1}", (lx + 0.24, py + 0.38, lw - 0.48, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill("E2ECFA")))
        fill_w = (lw - 0.48) * pct / 100.0
        shapes.append(xml_shape(seq.next(), f"滑条-{i+1}", (lx + 0.24, py + 0.38, fill_w, 0.12), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(PAL["blue"])))
        shapes.append(xml_shape(seq.next(), f"滑钮-{i+1}", (lx + 0.24 + fill_w - 0.11, py + 0.33, 0.22, 0.22), prst="ellipse", fill_xml=xml_solid_fill("FFFFFF"), line_xml=xml_line(PAL["blue"], 2.0)))

    # Segmented 3-scenario switch pill at bottom of left panel (exact HTML #25 detail!)
    sy_sw = ly + lh - 0.68
    shapes.append(xml_shape(seq.next(), "情景切换槽", (lx + 0.24, sy_sw, lw - 0.48, 0.42), prst="roundRect", radius_in=0.10, fill_xml=xml_solid_fill("EBF3FF")))
    seg_w = (lw - 0.56) / 3.0
    for si, sn in enumerate(("保守", "基准", "乐观")):
        sx_s = lx + 0.28 + si * seg_w
        if si == 1:
            shapes.append(xml_shape(seq.next(), "情景选中", (sx_s, sy_sw + 0.04, seg_w, 0.34), prst="roundRect", radius_in=0.08, fill_xml=xml_solid_fill(PAL["link"])))
        shapes.append(xml_textbox(seq.next(), f"情景档-{si+1}", sn, (sx_s, sy_sw + 0.04, seg_w, 0.34), font_name=font, font_size_pt=10.5, color_hex="FFFFFF" if si == 1 else PAL["muted"], bold=(si == 1), align="ctr", anchor="ctr"))

    rx, rw = 4.77, 7.86
    scenarios = slide.get("scenarios", [])[:3]
    sw = (rw - 0.20 * 2) / 3.0
    for i, sc in enumerate(scenarios):
        sx = rx + i * (sw + 0.20)
        hi = bool(sc.get("highlight", i == 1))
        sid = seq.next()
        if hi:
            shapes.append(xml_shape(sid, f"情景卡-{i+1}", (sx, ly, sw, 2.82), prst="roundRect", radius_in=0.14, fill_xml=xml_gradient_fill([(0, "1554B0", 100), (100, "0B3EA8", 100)], 270), effect_xml=xml_blue_shadow()))
        else:
            _, scard = draw_satin_card(seq, f"情景卡-{i+1}", (sx, ly, sw, 2.82))
            shapes.append(scard)
        anim_ids.append(sid)
        fg_m = "FFFFFF" if hi else PAL["muted"]
        shapes.append(xml_textbox(seq.next(), f"情景名-{i+1}", str(sc.get("name", "")), (sx + 0.18, ly + 0.24, sw - 0.36, 0.32), font_name=font, font_size_pt=12.0, color_hex=fg_m, bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"情景果-{i+1}", str(sc.get("result", "")), (sx + 0.18, ly + 0.74, sw - 0.36, 0.62), font_name=font, font_size_pt=24.0, color_hex="FFFFFF" if hi else PAL["link"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"情景幅-{i+1}", str(sc.get("delta", "")), (sx + 0.18, ly + 1.44, sw - 0.36, 0.32), font_name=font, font_size_pt=13.0, color_hex="FFFFFF" if hi else PAL["green"], bold=True, align="ctr", anchor="ctr"))
        shapes.append(xml_textbox(seq.next(), f"情景注-{i+1}", str(sc.get("note", "")), (sx + 0.18, ly + 1.90, sw - 0.36, 0.72), font_name=font, font_size_pt=10.0, color_hex=fg_m, align="ctr", anchor="t"))

    _, bcard = draw_satin_card(seq, "情景对比条卡", (rx, ly + 3.04, rw, 2.30))
    shapes.append(bcard)
    shapes.extend(draw_icon_badge(seq, "bars", rx + 0.24, ly + 3.20, size=0.28, bg_hex=PAL["tint"], fg_hex=PAL["link"], rounded=0.07))
    shapes.append(xml_textbox(seq.next(), "情景对比标", str(slide.get("compare_title", "三档测算结果直观对比")), (rx + 0.60, ly + 3.20, rw - 0.84, 0.28), font_name=font, font_size_pt=12.0, color_hex=PAL["ink"], bold=True, anchor="ctr"))
    bar_vals = [float(sc.get("numeric", (i + 1) * 1500)) for i, sc in enumerate(scenarios)]
    bmax = max(bar_vals) if bar_vals else 100.0
    for i, (sc, bv) in enumerate(zip(scenarios, bar_vals)):
        by = ly + 3.64 + i * 0.48
        hi = bool(sc.get("highlight", i == 1))
        shapes.append(xml_textbox(seq.next(), f"情景条名-{i+1}", str(sc.get("name", "")).split("（")[0], (rx + 0.24, by, 1.45, 0.34), font_name=font, font_size_pt=10.5, color_hex=PAL["ink"], bold=hi, anchor="ctr"))
        bw_v = max(0.5, (rw - 3.15) * bv / bmax)
        bid = seq.next()
        shapes.append(xml_shape(bid, f"情景横条-{i+1}", (rx + 1.78, by + 0.05, bw_v, 0.26), prst="roundRect", radius_in=0.06, fill_xml=xml_solid_fill(PAL["blue"] if hi else "93C5FD")))
        anim_ids.append(bid)
        shapes.append(xml_textbox(seq.next(), f"情景条值-{i+1}", str(sc.get("result", "")), (rx + 1.88 + bw_v, by, 1.15, 0.34), font_name=font, font_size_pt=10.5, color_hex=PAL["link"] if hi else PAL["muted"], bold=hi, anchor="ctr"))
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
