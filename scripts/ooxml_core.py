#!/usr/bin/env python3
"""Zero-dependency OOXML primitives (Python stdlib + Pillow only) for kitt-ppt-design v3.0.1.

Enforces:
  - Strict XML text & attribute escaping (including quotes) and pre-write XML parse validation.
  - Compliant OOXML element ordering (`a:xfrm -> a:prstGeom -> fill -> a:ln -> a:effectLst`).
  - Standard package relationship URIs & docProps namespaces.
  - Proportional rounded corners (`min(0.5, r / min(w, h))`), dual East-Asian/Latin font declarations,
    zero default theme gray shadows, and blue-tinted diffused drop shadows.
"""

from __future__ import annotations

import io
import math
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape

from PIL import Image, ImageOps

EMU_PER_INCH = 914400
PT_TO_EMU = 12700
SLIDE_W_IN = 13.3333333333
SLIDE_H_IN = 7.5
SLIDE_W_EMU = 12192000
SLIDE_H_EMU = 6858000

DEFAULT_FONT = "Alibaba PuHuiTi"
DEFAULT_LATIN_FONT = "Barlow"
_ACTIVE_LATIN_FONT: Optional[str] = None


def set_active_latin_font(latin_font: Optional[str]) -> Optional[str]:
    global _ACTIVE_LATIN_FONT
    prev = _ACTIVE_LATIN_FONT
    _ACTIVE_LATIN_FONT = latin_font
    return prev


def resolve_latin_font(font_name: str, latin_font: Optional[str] = None) -> str:
    if latin_font is not None:
        return latin_font
    if _ACTIVE_LATIN_FONT is not None:
        return _ACTIVE_LATIN_FONT
    return DEFAULT_LATIN_FONT if font_name == DEFAULT_FONT else font_name

VALID_ALIGNS = {"l", "r", "ctr", "just"}
VALID_ANCHORS = {"t", "ctr", "b"}
VALID_PRSTS = {"rect", "roundRect", "ellipse"}
VALID_DASHES = {"solid", "sysDash", "sysDot", "dash", "dot", "dashDot"}

CORE_PROPS_REL = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
EXT_PROPS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties"
EXT_PROPS_NS = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"


def esc_text(value: str) -> str:
    return escape(str(value))


def esc_attr(value: str) -> str:
    return escape(str(value), {'"': "&quot;", "'": "&apos;"})


def validate_enum(value: str, allowed: set[str], field_name: str) -> str:
    if value not in allowed:
        raise ValueError(f"Invalid {field_name}: {value!r} (allowed: {sorted(allowed)})")
    return value


def in_to_emu(inches: float) -> int:
    return int(round(inches * EMU_PER_INCH))


def pt_to_emu(pt: float) -> int:
    return int(round(pt * PT_TO_EMU))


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


def flat_pixels(img: Image.Image) -> List[Tuple[int, int, int]]:
    if hasattr(img, "get_flattened_data"):
        return list(img.get_flattened_data())
    return list(img.getdata())


def measure_region_contrast(
    bg_img: Image.Image,
    text_rgb: Tuple[int, int, int],
    box_in: Tuple[float, float, float, float],
) -> Tuple[float, float]:
    """Return (mean_contrast, p10_worst_contrast) inside box_in (x, y, w, h in inches)."""
    w, h = bg_img.size
    x0 = max(0, min(w - 1, int(round((box_in[0] / SLIDE_W_IN) * w))))
    y0 = max(0, min(h - 1, int(round((box_in[1] / SLIDE_H_IN) * h))))
    x1 = max(x0 + 1, min(w, int(round(((box_in[0] + box_in[2]) / SLIDE_W_IN) * w))))
    y1 = max(y0 + 1, min(h, int(round(((box_in[1] + box_in[3]) / SLIDE_H_IN) * h))))

    crop = bg_img.crop((x0, y0, x1, y1)).convert("RGB")
    crop.thumbnail((80, 80))
    pixels = flat_pixels(crop)
    if not pixels:
        return 21.0, 21.0

    ratios = sorted(contrast_ratio(p, text_rgb) for p in pixels)
    mean_cr = sum(ratios) / len(ratios)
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


def round_rect_adj(w_in: float, h_in: float, radius_in: float) -> int:
    short_side = max(min(w_in, h_in), 0.01)
    ratio = min(0.5, max(0.0, radius_in / short_side))
    return int(round(ratio * 100000))


def xml_solid_fill(color_hex: str, alpha_pct: Optional[int] = None) -> str:
    c = parse_hex(color_hex)
    if alpha_pct is None or alpha_pct >= 100:
        return f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>'
    a = max(0, min(100000, int(round(alpha_pct * 1000))))
    return f'<a:solidFill><a:srgbClr val="{c}"><a:alpha val="{a}"/></a:srgbClr></a:solidFill>'


def xml_gradient_fill(
    stops: Sequence[Tuple[int, str, Optional[int]]],
    angle_deg: float = 90.0,
) -> str:
    ang = int(round((angle_deg % 360) * 60000))
    gs_items = []
    for pos_pct, hex_col, alpha_pct in stops:
        pos = max(0, min(100000, int(round(pos_pct * 1000))))
        c = parse_hex(hex_col)
        if alpha_pct is None or alpha_pct >= 100:
            gs_items.append(f'<a:gs pos="{pos}"><a:srgbClr val="{c}"/></a:gs>')
        else:
            a = max(0, min(100000, int(round(alpha_pct * 1000))))
            gs_items.append(f'<a:gs pos="{pos}"><a:srgbClr val="{c}"><a:alpha val="{a}"/></a:srgbClr></a:gs>')
    return f'<a:gradFill rotWithShape="1"><a:gsLst>{"".join(gs_items)}</a:gsLst><a:lin ang="{ang}" scaled="0"/></a:gradFill>'


def xml_line(
    color_hex: Optional[str] = None,
    width_pt: float = 1.0,
    dash: Optional[str] = None,
    alpha_pct: Optional[int] = None,
) -> str:
    if not color_hex:
        return '<a:ln><a:noFill/></a:ln>'
    w = pt_to_emu(width_pt)
    fill = xml_solid_fill(color_hex, alpha_pct)
    dash_xml = f'<a:prstDash val="{validate_enum(dash, VALID_DASHES, "dash")}"/>' if dash else ''
    return f'<a:ln w="{w}">{fill}{dash_xml}</a:ln>'


def xml_blue_shadow(
    color_hex: str = "1D6EF5",
    alpha_pct: int = 10,
    blur_pt: float = 14.0,
    dist_pt: float = 3.5,
    dir_deg: float = 90.0,
) -> str:
    c = parse_hex(color_hex)
    blur = pt_to_emu(blur_pt)
    dist = pt_to_emu(dist_pt)
    ang = int(round((dir_deg % 360) * 60000))
    a = max(0, min(100000, int(round(alpha_pct * 1000))))
    return (
        f'<a:effectLst>'
        f'<a:outerShdw blurRad="{blur}" dist="{dist}" dir="{ang}" algn="ctr" rotWithShape="0">'
        f'<a:srgbClr val="{c}"><a:alpha val="{a}"/></a:srgbClr>'
        f'</a:outerShdw>'
        f'</a:effectLst>'
    )


def xml_shape(
    shape_id: int,
    name: str,
    box_in: Tuple[float, float, float, float],
    prst: str = "roundRect",
    radius_in: Optional[float] = 0.16,
    fill_xml: str = "<a:noFill/>",
    line_xml: str = "<a:ln><a:noFill/></a:ln>",
    effect_xml: str = "<a:effectLst/>",
    tx_body_xml: Optional[str] = None,
) -> str:
    validate_enum(prst, VALID_PRSTS, "prst")
    x, y, w, h = [in_to_emu(v) for v in box_in]
    if prst == "roundRect" and radius_in is not None:
        adj = round_rect_adj(box_in[2], box_in[3], radius_in)
        geom = f'<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val {adj}"/></a:avLst></a:prstGeom>'
    else:
        geom = f'<a:prstGeom prst="{prst}"><a:avLst/></a:prstGeom>'

    tx = tx_body_xml or '<p:txBody><a:bodyPr rtlCol="0" anchor="ctr"/><a:lstStyle/><a:p/></p:txBody>'
    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{esc_attr(name)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'{geom}'
        f'{fill_xml}'
        f'{line_xml}'
        f'{effect_xml}'
        f'</p:spPr>'
        f'{tx}'
        f'</p:sp>'
    )


def xml_textbox(
    shape_id: int,
    name: str,
    text: str,
    box_in: Tuple[float, float, float, float],
    font_name: str = DEFAULT_FONT,
    latin_font: Optional[str] = None,
    font_size_pt: float = 14.0,
    color_hex: str = "0F2A52",
    bold: bool = False,
    align: str = "l",
    line_spacing_pct: int = 128000,
    char_spacing: int = 0,
    anchor: str = "t",
    ins_in: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    spc_aft_pt: float = 2.0,
) -> str:
    validate_enum(align, VALID_ALIGNS, "align")
    validate_enum(anchor, VALID_ANCHORS, "anchor")
    x, y, w, h = [in_to_emu(v) for v in box_in]
    l_ins, t_ins, r_ins, b_ins = [in_to_emu(v) for v in ins_in]
    if 0 < line_spacing_pct < 1000:
        line_spacing_pct = int(line_spacing_pct * 1000)
    sz = int(round(font_size_pt * 100))
    b_val = "1" if bold else "0"
    spc_attr = f' spc="{int(char_spacing)}"' if char_spacing else ""
    fn = esc_attr(font_name)
    lfn = esc_attr(resolve_latin_font(font_name, latin_font))
    col = parse_hex(color_hex)
    aft_val = int(round(spc_aft_pt * 100))

    paragraphs = []
    lines = str(text).split("\n")
    for idx, line in enumerate(lines):
        aft_xml = f'<a:spcAft><a:spcPts val="{aft_val}"/></a:spcAft>' if idx < len(lines) - 1 else '<a:spcAft><a:spcPts val="0"/></a:spcAft>'
        paragraphs.append(
            f'<a:p>'
            f'<a:pPr algn="{align}">'
            f'<a:lnSpc><a:spcPct val="{line_spacing_pct}"/></a:lnSpc>'
            f'<a:spcBef><a:spcPts val="0"/></a:spcBef>'
            f'{aft_xml}'
            f'</a:pPr>'
            f'<a:r>'
            f'<a:rPr lang="zh-CN" altLang="en-US" sz="{sz}" b="{b_val}"{spc_attr} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{col}"/></a:solidFill>'
            f'<a:latin typeface="{lfn}"/>'
            f'<a:ea typeface="{fn}"/>'
            f'<a:cs typeface="{lfn}"/>'
            f'</a:rPr>'
            f'<a:t>{esc_text(line)}</a:t>'
            f'</a:r>'
            f'</a:p>'
        )

    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{esc_attr(name)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:noFill/>'
        f'<a:ln><a:noFill/></a:ln>'
        f'<a:effectLst/>'
        f'</p:spPr>'
        f'<p:txBody>'
        f'<a:bodyPr wrap="square" lIns="{l_ins}" tIns="{t_ins}" rIns="{r_ins}" bIns="{b_ins}" anchor="{anchor}">'
        f'<a:noAutofit/>'
        f'</a:bodyPr>'
        f'<a:lstStyle/>'
        f'{"".join(paragraphs)}'
        f'</p:txBody>'
        f'</p:sp>'
    )


def xml_rich_textbox(
    shape_id: int,
    name: str,
    paragraphs_runs: Sequence[Sequence[Dict[str, object]]],
    box_in: Tuple[float, float, float, float],
    default_font: str = DEFAULT_FONT,
    align: str = "l",
    line_spacing_pct: int = 115000,
    anchor: str = "ctr",
    ins_in: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    spc_aft_pt: float = 2.0,
) -> str:
    """Create a native editable textbox with multiple differently styled <a:r> runs per paragraph.

    Each run dict supports: text (str), size_pt (float), color_hex (str), bold (bool),
    font_name (str, optional), char_spacing (int, optional).
    """
    validate_enum(align, VALID_ALIGNS, "align")
    validate_enum(anchor, VALID_ANCHORS, "anchor")
    x, y, w, h = [in_to_emu(v) for v in box_in]
    l_ins, t_ins, r_ins, b_ins = [in_to_emu(v) for v in ins_in]
    if 0 < line_spacing_pct < 1000:
        line_spacing_pct = int(line_spacing_pct * 1000)
    aft_val = int(round(spc_aft_pt * 100))

    p_xmls: List[str] = []
    for p_idx, runs in enumerate(paragraphs_runs):
        aft_xml = (
            f'<a:spcAft><a:spcPts val="{aft_val}"/></a:spcAft>'
            if p_idx < len(paragraphs_runs) - 1
            else '<a:spcAft><a:spcPts val="0"/></a:spcAft>'
        )
        r_xmls: List[str] = []
        for run in runs:
            txt = str(run.get("text", ""))
            sz = int(round(float(run.get("size_pt", 14.0)) * 100))
            col = parse_hex(str(run.get("color_hex", "0F2A52")))
            b_val = "1" if run.get("bold", False) else "0"
            raw_fn = str(run.get("font_name", default_font))
            fn = esc_attr(raw_fn)
            lfn = esc_attr(resolve_latin_font(raw_fn, run.get("latin_font")))
            spc = int(run.get("char_spacing", 0))
            spc_attr = f' spc="{spc}"' if spc else ""
            r_xmls.append(
                f'<a:r>'
                f'<a:rPr lang="zh-CN" altLang="en-US" sz="{sz}" b="{b_val}"{spc_attr} dirty="0">'
                f'<a:solidFill><a:srgbClr val="{col}"/></a:solidFill>'
                f'<a:latin typeface="{lfn}"/>'
                f'<a:ea typeface="{fn}"/>'
                f'<a:cs typeface="{lfn}"/>'
                f'</a:rPr>'
                f'<a:t>{esc_text(txt)}</a:t>'
                f'</a:r>'
            )
        p_xmls.append(
            f'<a:p>'
            f'<a:pPr algn="{align}">'
            f'<a:lnSpc><a:spcPct val="{line_spacing_pct}"/></a:lnSpc>'
            f'<a:spcBef><a:spcPts val="0"/></a:spcBef>'
            f'{aft_xml}'
            f'</a:pPr>'
            f'{"".join(r_xmls)}'
            f'</a:p>'
        )

    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{esc_attr(name)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:noFill/>'
        f'<a:ln><a:noFill/></a:ln>'
        f'<a:effectLst/>'
        f'</p:spPr>'
        f'<p:txBody>'
        f'<a:bodyPr wrap="square" lIns="{l_ins}" tIns="{t_ins}" rIns="{r_ins}" bIns="{b_ins}" anchor="{anchor}">'
        f'<a:noAutofit/>'
        f'</a:bodyPr>'
        f'<a:lstStyle/>'
        f'{"".join(p_xmls)}'
        f'</p:txBody>'
        f'</p:sp>'
    )


def xml_pill_badge(
    shape_id: int,
    name: str,
    text: str,
    box_in: Tuple[float, float, float, float],
    bg_hex: str,
    text_hex: str,
    border_hex: Optional[str] = None,
    font_name: str = DEFAULT_FONT,
    latin_font: Optional[str] = None,
    font_size_pt: float = 11.0,
    bold: bool = True,
) -> str:
    fn = esc_attr(font_name)
    lfn = esc_attr(resolve_latin_font(font_name, latin_font))
    col = parse_hex(text_hex)
    sz = int(round(font_size_pt * 100))
    b_val = "1" if bold else "0"
    tx = (
        f'<p:txBody>'
        f'<a:bodyPr wrap="square" lIns="54000" tIns="18000" rIns="54000" bIns="18000" anchor="ctr">'
        f'<a:noAutofit/>'
        f'</a:bodyPr>'
        f'<a:lstStyle/>'
        f'<a:p><a:pPr algn="ctr"/>'
        f'<a:r><a:rPr lang="zh-CN" altLang="en-US" sz="{sz}" b="{b_val}" dirty="0">'
        f'<a:solidFill><a:srgbClr val="{col}"/></a:solidFill>'
        f'<a:latin typeface="{lfn}"/><a:ea typeface="{fn}"/><a:cs typeface="{lfn}"/>'
        f'</a:rPr><a:t>{esc_text(text)}</a:t></a:r>'
        f'</a:p></p:txBody>'
    )
    return xml_shape(
        shape_id=shape_id,
        name=name,
        box_in=box_in,
        prst="roundRect",
        radius_in=min(box_in[2], box_in[3]) * 0.5,
        fill_xml=xml_solid_fill(bg_hex),
        line_xml=xml_line(border_hex, 0.9) if border_hex else '<a:ln><a:noFill/></a:ln>',
        effect_xml='<a:effectLst/>',
        tx_body_xml=tx,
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
        f'<p:cNvPr id="{shape_id}" name="{esc_attr(name)}" descr="{esc_attr(descr)}"/>'
        f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>'
        f'<p:nvPr/>'
        f'</p:nvPicPr>'
        f'<p:blipFill>'
        f'<a:blip r:embed="{esc_attr(rel_id)}"/>'
        f'<a:stretch><a:fillRect/></a:stretch>'
        f'</p:blipFill>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'</p:spPr>'
        f'</p:pic>'
    )


def xml_custom_polygon(
    shape_id: int,
    name: str,
    points_in: Sequence[Tuple[float, float]],
    fill_xml: str = "<a:noFill/>",
    line_xml: str = '<a:ln><a:noFill/></a:ln>',
    closed: bool = True,
    effect_xml: str = "<a:effectLst/>",
) -> str:
    """Create a vector polygon or polyline using <a:custGeom> in slide-inch coordinates."""
    if len(points_in) < 2:
        return ""
    xs = [p[0] for p in points_in]
    ys = [p[1] for p in points_in]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w_in = max(0.01, max_x - min_x)
    h_in = max(0.01, max_y - min_y)
    x_emu, y_emu = in_to_emu(min_x), in_to_emu(min_y)
    w_emu, h_emu = max(12700, in_to_emu(w_in)), max(12700, in_to_emu(h_in))
    SCALE = 10000

    def pt(px: float, py: float) -> Tuple[int, int]:
        rx = int(round((px - min_x) / w_in * SCALE)) if max_x > min_x else 0
        ry = int(round((py - min_y) / h_in * SCALE)) if max_y > min_y else 0
        return rx, ry

    x0, y0 = pt(points_in[0][0], points_in[0][1])
    cmds = [f'<a:moveTo><a:pt x="{x0}" y="{y0}"/></a:moveTo>']
    for px, py in points_in[1:]:
        rx, ry = pt(px, py)
        cmds.append(f'<a:lnTo><a:pt x="{rx}" y="{ry}"/></a:lnTo>')
    if closed:
        cmds.append("<a:close/>")
    fill_attr = "" if closed else ' fill="none"'
    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{esc_attr(name)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{x_emu}" y="{y_emu}"/><a:ext cx="{w_emu}" cy="{h_emu}"/></a:xfrm>'
        f'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="{SCALE}" b="{SCALE}"/>'
        f'<a:pathLst><a:path w="{SCALE}" h="{SCALE}"{fill_attr}>{"".join(cmds)}</a:path></a:pathLst></a:custGeom>'
        f'{fill_xml}{line_xml}{effect_xml}'
        f'</p:spPr>'
        f'</p:sp>'
    )


def xml_ring_sector(
    shape_id: int,
    name: str,
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    start_deg: float,
    end_deg: float,
    fill_hex: str,
    alpha: int = 100,
    line_hex: Optional[str] = None,
    steps: int = 36,
) -> str:
    """Create a smooth vector donut/gauge ring sector using <a:custGeom>."""
    span = end_deg - start_deg
    if abs(span) < 0.2:
        return ""
    n = max(6, int(round(steps * abs(span) / 360.0)) + 2)
    pts: List[Tuple[float, float]] = []
    for i in range(n + 1):
        ang = math.radians(start_deg + span * i / n)
        pts.append((cx + outer_r * math.cos(ang), cy + outer_r * math.sin(ang)))
    for i in range(n, -1, -1):
        ang = math.radians(start_deg + span * i / n)
        pts.append((cx + inner_r * math.cos(ang), cy + inner_r * math.sin(ang)))
    ln = xml_line(line_hex, 0.75) if line_hex else '<a:ln><a:noFill/></a:ln>'
    return xml_custom_polygon(shape_id, name, pts, fill_xml=xml_solid_fill(fill_hex, alpha), line_xml=ln, closed=True)


def xml_sankey_ribbon(
    shape_id: int,
    name: str,
    x1: float,
    y1a: float,
    y1b: float,
    x2: float,
    y2a: float,
    y2b: float,
    fill_hex: str,
    alpha: int = 38,
) -> str:
    """Create a smooth cubic-Bezier Sankey flow ribbon between two vertical intervals."""
    pts: List[Tuple[float, float]] = []
    steps = 18
    xm = (x1 + x2) * 0.5

    def cubic(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], t: float) -> Tuple[float, float]:
        mt = 1.0 - t
        return (
            mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0],
            mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1],
        )

    for i in range(steps + 1):
        pts.append(cubic((x1, y1a), (xm, y1a), (xm, y2a), (x2, y2a), i / steps))
    for i in range(steps, -1, -1):
        pts.append(cubic((x1, y1b), (xm, y1b), (xm, y2b), (x2, y2b), i / steps))
    return xml_custom_polygon(shape_id, name, pts, fill_xml=xml_solid_fill(fill_hex, alpha), closed=True)


def xml_transition(kind: str = "fade", speed: str = "med") -> str:
    """Generate standards-compliant OOXML slide transition (<p:transition>)."""
    k = (kind or "none").lower().strip()
    if k in ("none", "off", ""):
        return ""
    spd = speed if speed in ("slow", "med", "fast") else "med"
    if k == "push":
        inner = '<p:push dir="l"/>'
    elif k == "wipe":
        inner = '<p:wipe dir="l"/>'
    elif k == "cover":
        inner = '<p:cover dir="l"/>'
    elif k == "zoom":
        inner = '<p:zoom dir="in"/>'
    else:
        inner = '<p:fade thruBlk="0"/>'
    return f'<p:transition spd="{spd}">{inner}</p:transition>'


def xml_timing_stagger(
    shape_ids: Sequence[int],
    effect: str = "fade",
    step_ms: int = 90,
    duration_ms: int = 340,
    start_delay_ms: int = 120,
) -> str:
    """Generate standards-compliant OOXML staggered entrance animations (<p:timing>)."""
    ids = [int(i) for i in shape_ids if int(i) > 1]
    if not ids:
        return ""
    flt = "wipe(right)" if effect == "wipe-right" else ("wipe(up)" if effect == "wipe-up" else "fade")
    preset_id = "22" if effect.startswith("wipe") else "10"
    cid = 10
    nodes: List[str] = []
    for idx, sid in enumerate(ids):
        delay = start_delay_ms + idx * step_ms
        n_par1, n_par2, n_set, n_eff = cid, cid + 1, cid + 2, cid + 3
        cid += 4
        nodes.append(
            f'<p:par><p:cTn id="{n_par1}" fill="hold">'
            f'<p:stCondLst><p:cond delay="{delay}"/></p:stCondLst>'
            f'<p:childTnLst><p:par><p:cTn id="{n_par2}" presetID="{preset_id}" presetClass="entr" presetSubtype="0" fill="hold" nodeType="withEffect">'
            f'<p:stCondLst><p:cond delay="0"/></p:stCondLst>'
            f'<p:childTnLst>'
            f'<p:set><p:cBhvr><p:cTn id="{n_set}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>'
            f'<p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr>'
            f'<p:to><p:strVal val="visible"/></p:to></p:set>'
            f'<p:animEffect transition="in" filter="{flt}"><p:cBhvr><p:cTn id="{n_eff}" dur="{duration_ms}"/>'
            f'<p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl></p:cBhvr></p:animEffect>'
            f'</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>'
        )
    return (
        '<p:timing><p:tnLst><p:par>'
        '<p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
        '<p:seq concurrent="1" nextAc="seek">'
        '<p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
        '<p:par><p:cTn id="3" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
        f'{"".join(nodes)}'
        '</p:childTnLst></p:cTn></p:par>'
        '</p:childTnLst></p:cTn>'
        '<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
        '<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>'
        '</p:seq></p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>'
    )


def wrap_slide_xml(bg_fill_xml: str, shapes: Sequence[str], transition_xml: str = "", timing_xml: str = "") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        f'<p:cSld><p:bg><p:bgPr>{bg_fill_xml}<a:effectLst/></p:bgPr></p:bg><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        f'{"".join(shapes)}'
        '</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        f'{transition_xml}{timing_xml}'
        '</p:sld>'
    )


def assert_valid_xml(part_name: str, xml_str: str) -> None:
    try:
        ET.fromstring(xml_str.encode("utf-8"))
    except ET.ParseError as exc:
        raise ValueError(f"Generated invalid XML in {part_name}: {exc}") from exc


def write_ooxml_package(
    output_path: Path,
    slide_xmls: List[str],
    slide_rels_xmls: List[str],
    media_files: Dict[str, bytes],
    deck_title: str,
    default_font: str = DEFAULT_FONT,
    latin_font: Optional[str] = None,
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = len(slide_xmls)
    fn = esc_attr(default_font)
    lfn = esc_attr(resolve_latin_font(default_font, latin_font))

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
        f'<Relationship Id="rId2" Type="{CORE_PROPS_REL}" Target="docProps/core.xml"/>'
        f'<Relationship Id="rId3" Type="{EXT_PROPS_REL}" Target="docProps/app.xml"/>'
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
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="KittPptDesignTheme">'
        '<a:themeElements>'
        '<a:clrScheme name="KittBlueWhite">'
        '<a:dk1><a:srgbClr val="0F2A52"/></a:dk1>'
        '<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="0B3EA8"/></a:dk2>'
        '<a:lt2><a:srgbClr val="EEF4FD"/></a:lt2>'
        '<a:accent1><a:srgbClr val="1D6EF5"/></a:accent1>'
        '<a:accent2><a:srgbClr val="1554B0"/></a:accent2>'
        '<a:accent3><a:srgbClr val="F4C486"/></a:accent3>'
        '<a:accent4><a:srgbClr val="146A45"/></a:accent4>'
        '<a:accent5><a:srgbClr val="895B11"/></a:accent5>'
        '<a:accent6><a:srgbClr val="B42335"/></a:accent6>'
        '<a:hlink><a:srgbClr val="1554B0"/></a:hlink>'
        '<a:folHlink><a:srgbClr val="3B5B8F"/></a:folHlink>'
        '</a:clrScheme>'
        '<a:fontScheme name="KittFonts">'
        f'<a:majorFont><a:latin typeface="{lfn}"/><a:ea typeface="{fn}"/><a:cs typeface="{lfn}"/></a:majorFont>'
        f'<a:minorFont><a:latin typeface="{lfn}"/><a:ea typeface="{fn}"/><a:cs typeface="{lfn}"/></a:minorFont>'
        '</a:fontScheme>'
        '<a:fmtScheme name="KittFmt">'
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
        f'<dc:title>{esc_text(deck_title)}</dc:title>'
        '<dc:creator>kitt-ppt-design</dc:creator>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        '</cp:coreProperties>'
    )
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Properties xmlns="{EXT_PROPS_NS}">'
        '<Application>kitt-ppt-design</Application>'
        f'<Slides>{n}</Slides>'
        '<PresentationFormat>On-screen Show (16:9)</PresentationFormat>'
        '</Properties>'
    )

    xml_parts: Dict[str, str] = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "docProps/core.xml": core_xml,
        "docProps/app.xml": app_xml,
        "ppt/presentation.xml": presentation_xml,
        "ppt/_rels/presentation.xml.rels": presentation_rels,
        "ppt/slideMasters/slideMaster1.xml": slide_master_xml,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": slide_master_rels,
        "ppt/slideLayouts/slideLayout1.xml": slide_layout_xml,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": slide_layout_rels,
        "ppt/theme/theme1.xml": theme_xml,
        "ppt/presProps.xml": pres_props,
        "ppt/viewProps.xml": view_props,
        "ppt/tableStyles.xml": table_styles,
    }
    for i, (sxml, rxml) in enumerate(zip(slide_xmls, slide_rels_xmls), start=1):
        xml_parts[f"ppt/slides/slide{i}.xml"] = sxml
        xml_parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = rxml

    # Validate every XML part before writing to disk
    for part_name, part_xml in xml_parts.items():
        assert_valid_xml(part_name, part_xml)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for part_name, part_xml in xml_parts.items():
            z.writestr(part_name, part_xml)
        for mpath, mbytes in media_files.items():
            z.writestr(mpath, mbytes)
