#!/usr/bin/env python3
"""Hardened 13+ point OOXML, Blue-White hygiene, calligraphy & restyling QA gate (v3.5.0).

Uses only Python stdlib + Pillow (and optional `soffice` for multi-slide PNG preview rendering).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from PIL import Image, ImageDraw

from ooxml_core import CORE_PROPS_REL, EXT_PROPS_NS, contrast_ratio, flat_pixels, hex_to_rgb

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
BAD_PUNCT_SPACE_RE = re.compile(r"[A-Za-z0-9]\s+[，。！？；：、]|[，。！？；：、]\s+[A-Za-z0-9]")


def blend_rgb(bg: Tuple[int, int, int], fg: Tuple[int, int, int], alpha: float) -> Tuple[int, int, int]:
    return (
        int(round(fg[0] * alpha + bg[0] * (1 - alpha))),
        int(round(fg[1] * alpha + bg[1] * (1 - alpha))),
        int(round(fg[2] * alpha + bg[2] * (1 - alpha))),
    )


def is_blue_tinted_shadow(rgb: Tuple[int, int, int]) -> bool:
    r, g, b = rgb
    return b >= 60 and (b - r) >= 25 and (b - g) >= 10


def get_ordered_slide_paths(z: zipfile.ZipFile) -> List[str]:
    """Resolve slides strictly in presentation playback order via p:sldIdLst + presentation.xml.rels."""
    pres = ET.fromstring(z.read("ppt/presentation.xml"))
    rels = ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
    rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels.findall("pr:Relationship", NS)}
    ordered: List[str] = []
    sld_id_lst = pres.find("p:sldIdLst", NS)
    if sld_id_lst is not None:
        for sld_id in sld_id_lst.findall("p:sldId", NS):
            rid = sld_id.attrib.get(f"{{{NS['r']}}}id")
            target = rel_map.get(rid, "")
            if target:
                norm = target.lstrip("/")
                if not norm.startswith("ppt/"):
                    norm = f"ppt/{norm}"
                if norm in z.namelist():
                    ordered.append(norm)
    return ordered


def iter_tree_elements(parent: ET.Element, group_path: str = "") -> Iterable[Tuple[str, ET.Element]]:
    """Recursively yield (group_path, element) for shapes, pictures, graphicFrames and groups."""
    for idx, child in enumerate(parent):
        tag = child.tag.split("}")[-1]
        if tag in ("nvGrpSpPr", "grpSpPr"):
            continue
        if tag == "grpSp":
            nv = child.find("p:nvGrpSpPr/p:cNvPr", NS)
            gname = nv.attrib.get("name", f"grp{idx}") if nv is not None else f"grp{idx}"
            sub_path = f"{group_path}/{gname}" if group_path else gname
            yield sub_path, child
            yield from iter_tree_elements(child, sub_path)
        else:
            yield group_path, child


def get_element_identity(elem: ET.Element) -> Tuple[str, str, str]:
    tag = elem.tag.split("}")[-1]
    nv_tag = {
        "sp": "p:nvSpPr/p:cNvPr",
        "pic": "p:nvPicPr/p:cNvPr",
        "grpSp": "p:nvGrpSpPr/p:cNvPr",
        "graphicFrame": "p:nvGraphicFramePr/p:cNvPr",
        "cxnSp": "p:nvCxnSpPr/p:cNvPr",
    }.get(tag)
    nv = elem.find(nv_tag, NS) if nv_tag else None
    if nv is None:
        return "", "", ""
    return nv.attrib.get("id", ""), nv.attrib.get("name", ""), nv.attrib.get("descr", "")


def extract_all_shapes_xml(pptx_path: Path) -> Dict[Tuple[int, str, str, str], str]:
    """Map (slide_idx_1based, group_path, shape_id, shape_name) -> canonical XML string."""
    result: Dict[Tuple[int, str, str, str], str] = {}
    with zipfile.ZipFile(pptx_path, "r") as z:
        for s_idx, sp in enumerate(get_ordered_slide_paths(z), start=1):
            root = ET.fromstring(z.read(sp))
            sp_tree = root.find("p:cSld/p:spTree", NS)
            if sp_tree is None:
                continue
            for gpath, elem in iter_tree_elements(sp_tree):
                sid, sname, _ = get_element_identity(elem)
                if sname:
                    result[(s_idx, gpath, sid, sname)] = ET.tostring(elem, encoding="unicode")
    return result


def protected_parts(z: zipfile.ZipFile) -> Set[str]:
    return {
        part for part in z.namelist()
        if part.startswith(("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/"))
        and part.endswith((".xml", ".rels"))
    }


def extract_fill_colors(container: Optional[ET.Element], base_rgb: Tuple[int, int, int] = (247, 250, 253)) -> List[Tuple[int, int, int]]:
    """Extract representative solid or gradient stop RGB colors from a fill parent (spPr or bgPr)."""
    if container is None:
        return []
    colors: List[Tuple[int, int, int]] = []
    sf = container.find("a:solidFill/a:srgbClr", NS)
    if sf is not None:
        rgb = hex_to_rgb(sf.attrib["val"])
        av = sf.find("a:alpha", NS)
        a = int(av.attrib["val"]) / 100000.0 if av is not None else 1.0
        colors.append(blend_rgb(base_rgb, rgb, a))
    gf = container.find("a:gradFill", NS)
    if gf is not None:
        for gs in gf.findall("a:gsLst/a:gs", NS):
            srgb = gs.find("a:srgbClr", NS)
            if srgb is not None:
                rgb = hex_to_rgb(srgb.attrib["val"])
                av = srgb.find("a:alpha", NS)
                a = int(av.attrib["val"]) / 100000.0 if av is not None else 1.0
                colors.append(blend_rgb(base_rgb, rgb, a))
    return colors


def box_contains_center(outer: Tuple[int, int, int, int], inner: Tuple[int, int, int, int]) -> bool:
    cx = inner[0] + inner[2] // 2
    cy = inner[1] + inner[3] // 2
    return outer[0] <= cx <= (outer[0] + outer[2]) and outer[1] <= cy <= (outer[1] + outer[3])


def collect_expected_spec_texts(slide_spec: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Collect all user-provided business text snippets from a slide spec so silent truncation is caught."""
    out: List[Tuple[str, str]] = []

    def add(field: str, val: Any) -> None:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            val = str(val)
        if isinstance(val, str) and val.strip():
            out.append((field, val.replace("\n", "")))
        elif isinstance(val, list):
            for idx, item in enumerate(val, start=1):
                if isinstance(item, str) and item.strip():
                    out.append((f"{field}[{idx}]", item.replace("\n", "")))

    for k in (
        "title", "inline_text", "subtitle", "takeaway", "lead", "kicker", "footer",
        "value", "unit", "metric_label", "delta", "context",
        "left_kicker", "left_statement", "left_note",
        "number", "thesis_title", "thesis_body", "x_axis", "y_axis",
    ):
        add(k, slide_spec.get(k))

    # Deep cover splits `meta` on `|` into top-right tag and bottom attribution; verify each segment
    meta = slide_spec.get("meta")
    if isinstance(meta, str) and meta.strip():
        if "|" in meta:
            for seg_i, seg in enumerate(p.strip() for p in meta.split("|") if p.strip()):
                add(f"meta[{seg_i + 1}]", seg)
        else:
            add("meta", meta)

    for i, it in enumerate(slide_spec.get("items", []), start=1):
        add(f"items[{i}].title", it.get("title"))
        add(f"items[{i}].desc", it.get("desc"))
        add(f"items[{i}].body", it.get("body"))
        add(f"items[{i}].tag", it.get("tag"))
    for i, kp in enumerate(slide_spec.get("kpis", []), start=1):
        add(f"kpis[{i}].value", kp.get("value"))
        add(f"kpis[{i}].label", kp.get("label"))
        add(f"kpis[{i}].note", kp.get("note"))
        add(f"kpis[{i}].badge", kp.get("badge"))
    for i, pt in enumerate(slide_spec.get("points", []), start=1):
        add(f"points[{i}].title", pt.get("title"))
        add(f"points[{i}].body", pt.get("body"))
    for i, col in enumerate(slide_spec.get("columns", []), start=1):
        if isinstance(col, str):
            add(f"columns[{i}]", col)
        elif isinstance(col, dict):
            add(f"columns[{i}].title", col.get("title"))
            add(f"columns[{i}].badge", col.get("badge"))
            add(f"columns[{i}].condition", col.get("condition"))
            for j, cd in enumerate(col.get("cards", []), start=1):
                add(f"columns[{i}].cards[{j}].title", cd.get("title"))
                add(f"columns[{i}].cards[{j}].body", cd.get("body"))
    for i, row in enumerate(slide_spec.get("rows", []), start=1):
        add(f"rows[{i}].dimension", row.get("dimension"))
        add(f"rows[{i}].label", row.get("label"))
        add(f"rows[{i}].desc", row.get("desc"))
        add(f"rows[{i}].value", row.get("value"))
        add(f"rows[{i}].unit", row.get("unit"))
        add(f"rows[{i}].delta", row.get("delta"))
        add(f"rows[{i}].actual_text", row.get("actual_text"))
        add(f"rows[{i}].target_text", row.get("target_text"))
        for j, cell in enumerate(row.get("cells", []), start=1):
            if isinstance(cell, dict):
                add(f"rows[{i}].cells[{j}].title", cell.get("title"))
                add(f"rows[{i}].cells[{j}].body", cell.get("body"))
            else:
                add(f"rows[{i}].cells[{j}]", cell)
    for i, st in enumerate(slide_spec.get("steps", []), start=1):
        add(f"steps[{i}].phase", st.get("phase"))
        add(f"steps[{i}].title", st.get("title"))
        add(f"steps[{i}].body", st.get("body"))
        add(f"steps[{i}].label", st.get("label"))
        add(f"steps[{i}].value", st.get("value"))
    for i, act in enumerate(slide_spec.get("actions", []), start=1):
        add(f"actions[{i}].tag", act.get("tag"))
        add(f"actions[{i}].title", act.get("title"))
        add(f"actions[{i}].body", act.get("body"))
    thesis = slide_spec.get("thesis")
    if isinstance(thesis, dict):
        add("thesis.eyebrow", thesis.get("eyebrow"))
        add("thesis.title", thesis.get("title"))
        add("thesis.muted_line", thesis.get("muted_line"))
        add("thesis.note", thesis.get("note"))
    for i, cd in enumerate(slide_spec.get("cards", []), start=1):
        add(f"cards[{i}].value", cd.get("value"))
        add(f"cards[{i}].unit", cd.get("unit"))
        add(f"cards[{i}].label", cd.get("label"))
        add(f"cards[{i}].note", cd.get("note"))
    hero = slide_spec.get("hero")
    if isinstance(hero, dict):
        add("hero.badge", hero.get("badge"))
        add("hero.value", hero.get("value"))
        add("hero.unit", hero.get("unit"))
        add("hero.label", hero.get("label"))
        add("hero.note", hero.get("note"))
    banner = slide_spec.get("banner")
    if isinstance(banner, dict):
        add("banner.text", banner.get("text"))
    for side in ("before", "after"):
        blk = slide_spec.get(side)
        if isinstance(blk, dict):
            add(f"{side}.tag", blk.get("tag"))
            add(f"{side}.delta", blk.get("delta"))
            add(f"{side}.value", blk.get("value"))
            add(f"{side}.unit", blk.get("unit"))
            add(f"{side}.subtitle", blk.get("subtitle"))
            add(f"{side}.points", blk.get("points"))
    for i, b in enumerate(slide_spec.get("bars", []), start=1):
        add(f"bars[{i}].label", b.get("label"))
        add(f"bars[{i}].value", b.get("value"))
    for i, m in enumerate(slide_spec.get("metrics", []), start=1):
        add(f"metrics[{i}].value", m.get("value"))
        add(f"metrics[{i}].unit", m.get("unit"))
        add(f"metrics[{i}].label", m.get("label"))
    trend = slide_spec.get("trend")
    if isinstance(trend, dict):
        add("trend.title", trend.get("title"))
        add("trend.badge", trend.get("badge"))
        for i, tb in enumerate(trend.get("bars", []), start=1):
            add(f"trend.bars[{i}].label", tb.get("label"))
            add(f"trend.bars[{i}].value", tb.get("value"))
    for i, f in enumerate(slide_spec.get("features", []), start=1):
        add(f"features[{i}].value", f.get("value"))
        add(f"features[{i}].unit", f.get("unit"))
        add(f"features[{i}].title", f.get("title"))
        add(f"features[{i}].desc", f.get("desc"))
    for i, d in enumerate(slide_spec.get("dimensions", []), start=1):
        add(f"dimensions[{i}]", d)
    for i, opt in enumerate(slide_spec.get("options", []), start=1):
        add(f"options[{i}].name", opt.get("name"))
        add(f"options[{i}].hero_value", opt.get("hero_value"))
        for j, sv in enumerate(opt.get("specs", []), start=1):
            add(f"options[{i}].specs[{j}]", sv)
    for i, st in enumerate(slide_spec.get("stages", []), start=1):
        add(f"stages[{i}].phase", st.get("phase"))
        add(f"stages[{i}].title", st.get("title"))
        add(f"stages[{i}].deliverables", st.get("deliverables"))
        add(f"stages[{i}].label", st.get("label"))
        add(f"stages[{i}].value", st.get("value"))
        add(f"stages[{i}].rate", st.get("rate"))
    insight = slide_spec.get("insight")
    if isinstance(insight, dict):
        add("insight.eyebrow", insight.get("eyebrow"))
        add("insight.tag", insight.get("tag"))
        add("insight.value", insight.get("value"))
        add("insight.label", insight.get("label"))
        add("insight.headline", insight.get("headline"))
        add("insight.body", insight.get("body"))
        add("insight.points", insight.get("points"))
        add("insight.bullets", insight.get("bullets"))
    for i, q in enumerate(slide_spec.get("quadrants", []), start=1):
        add(f"quadrants[{i}].title", q.get("title"))
        add(f"quadrants[{i}].tag", q.get("tag"))
        add(f"quadrants[{i}].items", q.get("items"))
    for i, s_name in enumerate(slide_spec.get("series", []), start=1):
        if isinstance(s_name, dict):
            add(f"series[{i}].name", s_name.get("name"))
        else:
            add(f"series[{i}]", s_name)
    return out


def audit_pptx(
    pptx_path: Path,
    spec_path: Optional[Path] = None,
    preserve_from: Optional[Path] = None,
    preserve_names: Optional[List[str]] = None,
) -> Dict[str, Any]:
    checks: Dict[str, Dict[str, Any]] = {}
    errors: List[str] = []
    warnings: List[str] = []

    def record(key: str, passed: bool, detail: str, warn_only: bool = False) -> None:
        status = "PASS" if passed else ("WARN" if warn_only else "FAIL")
        checks[key] = {"status": status, "detail": detail}
        if not passed:
            if warn_only:
                warnings.append(f"[{key}] {detail}")
            else:
                errors.append(f"[{key}] {detail}")

    file_bytes = pptx_path.stat().st_size
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path else None

    with zipfile.ZipFile(pptx_path, "r") as z:
        # Check package URIs & docProps namespaces
        uri_issues: List[str] = []
        if "_rels/.rels" in z.namelist():
            rroot = ET.fromstring(z.read("_rels/.rels"))
            rel_types = {r.attrib.get("Target"): r.attrib.get("Type") for r in rroot.findall("pr:Relationship", NS)}
            cp_type = rel_types.get("docProps/core.xml")
            if cp_type and cp_type != CORE_PROPS_REL:
                uri_issues.append(f"core.xml rel={cp_type}")
        if "docProps/app.xml" in z.namelist():
            app_root = ET.fromstring(z.read("docProps/app.xml"))
            if not app_root.tag.startswith(f"{{{EXT_PROPS_NS}}}"):
                uri_issues.append(f"app.xml tag={app_root.tag}")
        record("package-uris", not uri_issues, "standard OOXML package URIs & namespaces" if not uri_issues else "; ".join(uri_issues))

        pres = ET.fromstring(z.read("ppt/presentation.xml"))
        sld_sz = pres.find("p:sldSz", NS)
        cx = int(sld_sz.attrib["cx"]) if sld_sz is not None else 0
        cy = int(sld_sz.attrib["cy"]) if sld_sz is not None else 0
        stype = sld_sz.attrib.get("type") if sld_sz is not None else None
        aspect_ok = cy > 0 and abs((cx / cy) - (16.0 / 9.0)) < 0.01
        record("slide-size-16x9", aspect_ok and stype != "screen4x3", f"cx={cx}, cy={cy}, type={stype!r}")

        slides = get_ordered_slide_paths(z)
        missing_ea: List[str] = []
        shadow_hits: List[str] = []
        gray_shadows: List[str] = []
        offcanvas_hits: List[str] = []
        nowrap_hits: List[str] = []
        margin_issues: List[str] = []
        punct_issues: List[str] = []
        patch_crop_hits: List[str] = []
        calligraphy_issues: List[str] = []
        contrast_issues: List[str] = []
        measured_runs = 0
        skipped_runs = 0
        all_texts_by_slide: List[str] = []
        named_texts_by_slide: List[Dict[str, str]] = []

        for s_idx, spath in enumerate(slides, start=1):
            root = ET.fromstring(z.read(spath))
            rels_path = f"ppt/slides/_rels/{Path(spath).name}.rels"
            rel_map: Dict[str, str] = {}
            if rels_path in z.namelist():
                rroot = ET.fromstring(z.read(rels_path))
                for rel in rroot.findall("pr:Relationship", NS):
                    rel_map[rel.attrib["Id"]] = rel.attrib["Target"]

            bg_pr = root.find("p:cSld/p:bg/p:bgPr", NS)
            slide_bg_colors = extract_fill_colors(bg_pr) or [(247, 250, 253)]

            sp_tree = root.find("p:cSld/p:spTree", NS)
            slide_texts: List[str] = []
            slide_named_texts: Dict[str, str] = {}
            bg_img: Optional[Image.Image] = None
            scrim_info: Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int, int], float]] = None
            # Track filled surface boxes (in z-order) so blue-white slides get real composited contrast checks
            surface_layers: List[Tuple[Tuple[int, int, int, int], List[Tuple[int, int, int]]]] = []

            spec_slide = spec["slides"][s_idx - 1] if (spec and s_idx <= len(spec.get("slides", []))) else None
            spec_has_calli = bool(spec_slide and spec_slide.get("calligraphy_image"))

            for gpath, child in iter_tree_elements(sp_tree):
                tag = child.tag.split("}")[-1]
                _, name, descr = get_element_identity(child)
                loc = f"slide{s_idx}:{gpath + '/' if gpath else ''}{name or tag}"

                eff = child.find("p:style/a:effectRef", NS)
                if eff is not None and eff.attrib.get("idx", "0") != "0":
                    shadow_hits.append(f"{loc}(idx={eff.attrib.get('idx')})")

                for shdw in child.findall(".//a:outerShdw", NS):
                    srgb = shdw.find("a:srgbClr", NS)
                    if srgb is not None:
                        if not is_blue_tinted_shadow(hex_to_rgb(srgb.attrib["val"])):
                            gray_shadows.append(f"{loc}(#{srgb.attrib['val']})")
                    else:
                        gray_shadows.append(f"{loc}(non-srgb)")

                xfrm = child.find("p:spPr/a:xfrm", NS)
                if xfrm is None and tag == "graphicFrame":
                    xfrm = child.find("p:xfrm", NS)
                box: Optional[Tuple[int, int, int, int]] = None
                if xfrm is not None:
                    off = xfrm.find("a:off", NS)
                    ext = xfrm.find("a:ext", NS)
                    if off is not None and ext is not None:
                        box = (
                            int(off.attrib["x"]),
                            int(off.attrib["y"]),
                            int(ext.attrib["cx"]),
                            int(ext.attrib["cy"]),
                        )
                        # Full bounding-box off-canvas residue check (only allow bleed on explicit glow/bg shapes)
                        allow_bleed = ("光晕" in name) or ("背景" in name) or ("遮罩" in name)
                        tol_x = int(cx * 0.02) if allow_bleed else 0
                        tol_y = int(cy * 0.02) if allow_bleed else 0
                        if (
                            not gpath
                            and (
                                box[0] < -tol_x
                                or box[1] < -tol_y
                                or (box[0] + box[2]) > (cx + tol_x)
                                or (box[1] + box[3]) > (cy + tol_y)
                            )
                        ):
                            offcanvas_hits.append(loc)

                if tag == "pic" and box is not None:
                    blip = child.find(".//a:blip", NS)
                    rid = blip.attrib.get(f"{{{NS['r']}}}embed") if blip is not None else None
                    target = rel_map.get(rid, "") if rid else ""
                    media_zip_path = target.replace("../", "ppt/") if target.startswith("../") else target
                    is_bg = box[2] >= cx * 0.95 and box[3] >= cy * 0.95
                    is_calligraphy = name.startswith("书法")

                    if media_zip_path in z.namelist():
                        im = Image.open(io.BytesIO(z.read(media_zip_path)))
                        if is_bg:
                            bg_img = im.convert("RGB")
                        elif is_calligraphy and im.mode == "RGBA":
                            if descr:
                                slide_texts.append(descr)
                            if child.find(".//a:srcRect", NS) is not None:
                                patch_crop_hits.append(loc)
                            alpha = im.getchannel("A")
                            hist = alpha.histogram()
                            non_zero = sum(hist[1:])
                            solid = sum(hist[245:])
                            solid_ratio = solid / max(non_zero, 1)
                            w, h = im.size
                            px = alpha.load()
                            border_hits = (
                                sum(1 for x in range(w) if px[x, 0] > 0)
                                + sum(1 for x in range(w) if px[x, h - 1] > 0)
                                + sum(1 for y in range(h) if px[0, y] > 0)
                                + sum(1 for y in range(h) if px[w - 1, y] > 0)
                            )
                            if solid_ratio < 0.25:
                                calligraphy_issues.append(f"{loc} solid_ratio={solid_ratio:.1%}(<25%)")
                            if border_hits > 0:
                                calligraphy_issues.append(f"{loc} border_hits={border_hits}")
                            if (
                                box[0] < cx * 0.052
                                or box[1] < cy * 0.065
                                or (box[0] + box[2]) > cx * 0.948
                                or (box[1] + box[3]) > cy * 0.935
                            ):
                                margin_issues.append(loc)

                elif tag in ("sp", "graphicFrame"):
                    if tag == "sp" and box is not None:
                        sp_pr = child.find("p:spPr", NS)
                        gfill = sp_pr.find("a:gradFill", NS) if sp_pr is not None else None
                        # Composite translucent photo scrims with sampled pixels, never with the slide fill.
                        scrim_color = None
                        if bg_img is not None and gfill is not None and box[2] >= cx * 0.55 and box[3] >= cy * 0.50:
                            alphas = gfill.iterfind("a:gsLst/a:gs/a:srgbClr/a:alpha", NS)
                            if any(int(a.attrib["val"]) < 100000 for a in alphas):
                                scrim_color = gfill.find("a:gsLst/a:gs/a:srgbClr", NS)
                        if scrim_color is not None:
                            aval = scrim_color.find("a:alpha", NS)
                            alpha_f = int(aval.attrib["val"]) / 100000.0 if aval is not None else 1.0
                            scrim_info = (box, hex_to_rgb(scrim_color.attrib["val"]), alpha_f)
                        else:
                            base_col = slide_bg_colors[0]
                            for sbox, scols in reversed(surface_layers):
                                if box_contains_center(sbox, box):
                                    base_col = scols[0]
                                    break
                            fill_cols = extract_fill_colors(sp_pr, base_col)
                            if fill_cols:
                                surface_layers.append((box, fill_cols))

                    # Collect text runs and dynamic fields (a:r and a:fld) across textboxes and tables
                    text_nodes = child.findall(".//a:r", NS) + child.findall(".//a:fld", NS)
                    text = "".join((n.find("a:t", NS).text or "") for n in text_nodes if n.find("a:t", NS) is not None)
                    if text.strip():
                        slide_texts.append(text)
                        if name:
                            slide_named_texts[name] = text
                        body_pr = child.find("p:txBody/a:bodyPr", NS)
                        if body_pr is not None and body_pr.attrib.get("wrap") == "none":
                            nowrap_hits.append(loc)
                        if BAD_PUNCT_SPACE_RE.search(text):
                            punct_issues.append(f"{loc}->{text!r}")

                        if box is not None and not gpath:
                            if (
                                box[0] < cx * 0.050
                                or box[1] < cy * 0.060
                                or (box[0] + box[2]) > cx * 0.952
                                or (box[1] + box[3]) > cy * 0.955
                            ):
                                margin_issues.append(loc)

                        # Per-run CJK East-Asian font declaration check
                        for p_el in child.findall(".//a:p", NS):
                            def_rpr = p_el.find("a:pPr/a:defRPr", NS)
                            def_has_ea = def_rpr is not None and def_rpr.find("a:ea", NS) is not None
                            for r_el in p_el.findall("a:r", NS) + p_el.findall("a:fld", NS):
                                t_el = r_el.find("a:t", NS)
                                rtxt = t_el.text if (t_el is not None and t_el.text) else ""
                                if not rtxt.strip():
                                    continue
                                rpr = r_el.find("a:rPr", NS)
                                if CJK_RE.search(rtxt):
                                    has_ea = (rpr is not None and rpr.find("a:ea", NS) is not None) or def_has_ea
                                    if not has_ea and loc not in missing_ea:
                                        missing_ea.append(loc)

                                # Real contrast check (both photo backgrounds AND vector Blue-White slides)
                                eff_rpr = rpr if rpr is not None else def_rpr
                                srgb = eff_rpr.find("a:solidFill/a:srgbClr", NS) if eff_rpr is not None else None
                                if srgb is None or box is None:
                                    skipped_runs += 1
                                    continue
                                txt_rgb = hex_to_rgb(srgb.attrib["val"])
                                sz = int(eff_rpr.attrib.get("sz", "1400")) / 100.0 if eff_rpr is not None else 14.0
                                min_req = 3.0 if sz >= 36.0 else 4.5

                                # Prefer topmost enclosing card/surface fill if present (even on photo slides)
                                enclosing_surface: Optional[List[Tuple[int, int, int]]] = None
                                for sbox, scols in reversed(surface_layers):
                                    if box_contains_center(sbox, box):
                                        enclosing_surface = scols
                                        break

                                if bg_img is not None and enclosing_surface is None:
                                    w, h = bg_img.size
                                    x0 = max(0, min(w - 1, int(round((box[0] / cx) * w))))
                                    y0 = max(0, min(h - 1, int(round((box[1] / cy) * h))))
                                    x1 = max(x0 + 1, min(w, int(round(((box[0] + box[2]) / cx) * w))))
                                    y1 = max(y0 + 1, min(h, int(round(((box[1] + box[3]) / cy) * h))))
                                    crop = bg_img.crop((x0, y0, x1, y1))
                                    crop.thumbnail((60, 60))
                                    px_list = flat_pixels(crop)
                                    if scrim_info is not None and box_contains_center(scrim_info[0], box):
                                        _, srgb_scrim, salpha = scrim_info
                                        px_list = [blend_rgb(p, srgb_scrim, salpha * 0.72) for p in px_list]
                                    avg_cr = sum(contrast_ratio(p, txt_rgb) for p in px_list) / max(len(px_list), 1)
                                    measured_runs += 1
                                    if avg_cr < min_req:
                                        contrast_issues.append(f"{loc} avg={avg_cr:.2f}(<{min_req})")
                                else:
                                    bg_candidates = enclosing_surface if enclosing_surface is not None else slide_bg_colors
                                    worst_cr = min(contrast_ratio(bg_c, txt_rgb) for bg_c in bg_candidates)
                                    measured_runs += 1
                                    if worst_cr < min_req:
                                        contrast_issues.append(f"{loc} min={worst_cr:.2f}(<{min_req})")

            all_texts_by_slide.append(" ".join(slide_texts))
            named_texts_by_slide.append(slide_named_texts)

        record("ea-font-declared", not missing_ea, "all CJK runs declare <a:ea>" if not missing_ea else ", ".join(missing_ea))
        record("no-theme-shadow", not shadow_hits, "0 non-zero effectRef" if not shadow_hits else ", ".join(shadow_hits))
        record("blue-shadow-hygiene", not gray_shadows, "0 gray/black shadows" if not gray_shadows else ", ".join(gray_shadows))
        record("no-offcanvas-residue", not offcanvas_hits, "0 off-canvas elements" if not offcanvas_hits else ", ".join(offcanvas_hits))
        record("text-wrap-safe", not nowrap_hits, "all textboxes wrap safely" if not nowrap_hits else ", ".join(nowrap_hits))
        record("safe-margins", not margin_issues, "all objects within safe margins" if not margin_issues else ", ".join(margin_issues))
        record("calligraphy-alpha-health", not calligraphy_issues, "all calligraphy PNGs crisp & unclipped" if not calligraphy_issues else "; ".join(calligraphy_issues))
        record("no-patch-crop", not patch_crop_hits, "no a:srcRect patch crops" if not patch_crop_hits else ", ".join(patch_crop_hits))

        contrast_ok = (not contrast_issues) and (measured_runs > 0 or all(not t.strip() for t in all_texts_by_slide))
        record(
            "contrast-wcag",
            contrast_ok,
            f"measured={measured_runs} runs, skipped={skipped_runs}" if contrast_ok else "; ".join(contrast_issues or ["0 text runs measured"]),
        )

        # Full recursive Spec business text verification + per-column attribution for apple-spec-compare
        spec_missing: List[str] = []
        if spec is not None:
            for idx, s in enumerate(spec.get("slides", []), start=1):
                joined = all_texts_by_slide[idx - 1].replace("\n", "") if idx <= len(all_texts_by_slide) else ""
                for field, expected in collect_expected_spec_texts(s):
                    if expected not in joined:
                        spec_missing.append(f"slide{idx}:{field} missing {expected!r}")
                if s.get("type") == "apple-spec-compare" and idx <= len(named_texts_by_slide):
                    nmap = named_texts_by_slide[idx - 1]
                    for oi, opt in enumerate(s.get("options", []), start=1):
                        hv = str(opt.get("hero_value", "")).strip()
                        if hv and hv not in nmap.get(f"方案主值-{oi}", ""):
                            spec_missing.append(f"slide{idx}:options[{oi}].hero_value misattributed ({hv!r})")
                        for di, sv in enumerate(opt.get("specs", []), start=1):
                            sv_s = str(sv).strip()
                            if sv_s and sv_s not in nmap.get(f"规格值-{oi}-{di}", ""):
                                spec_missing.append(f"slide{idx}:options[{oi}].specs[{di}] misattributed ({sv_s!r})")
                if s.get("type") == "bento-grid":
                    for ci, cd in enumerate(s.get("cards", []), start=1):
                        if str(cd.get("unit", "")).strip() == "%" and isinstance(cd.get("pct"), (int, float)):
                            try:
                                v_num = float(str(cd.get("value", "")).replace(",", "").strip())
                                if 0 <= v_num <= 100 and abs(v_num - float(cd["pct"])) > 0.5:
                                    spec_missing.append(f"slide{idx}:cards[{ci}] value={v_num}% != pct={cd['pct']}")
                            except ValueError:
                                pass
        text_ok = (not spec_missing) and (not punct_issues)
        detail_parts = []
        if spec_missing:
            detail_parts.append("missing: " + "; ".join(spec_missing[:8]))
        if punct_issues:
            detail_parts.append("bad spacing: " + "; ".join(punct_issues))
        record("text-exact-match", text_ok, "exact text & clean CJK/Latin spacing" if text_ok else " | ".join(detail_parts))

        avg_per_slide_mb = (file_bytes / max(len(slides), 1)) / (1024 * 1024)
        record(
            "asset-weight",
            avg_per_slide_mb <= 1.2,
            f"total={file_bytes/1024:.1f} KB, avg={avg_per_slide_mb:.2f} MB/slide",
            warn_only=True,
        )

    # Hardened preserved-region + master/canvas preservation check
    if preserve_from is not None and not os.path.isfile(preserve_from):
        record("preserve-region-xml", False, "--preserve-from must point to an existing PPTX file.")
    elif preserve_from is not None and os.path.samefile(preserve_from, pptx_path):
        record("preserve-region-xml", False, "--preserve-from points to the same file. Cannot compare a PPTX with itself.")
    elif bool(preserve_from) != bool(preserve_names):
        record("preserve-region-xml", False, "--preserve-from and --preserve-names must be supplied together")
    elif preserve_from is not None and preserve_names:
        orig_map = extract_all_shapes_xml(preserve_from)
        new_map = extract_all_shapes_xml(pptx_path)
        matched_counts: Dict[str, int] = {n: 0 for n in preserve_names}
        diffs: List[str] = []

        for key, orig_xml in orig_map.items():
            s_idx, gpath, sid, sname = key
            if sname in matched_counts:
                matched_counts[sname] += 1
                if new_map.get(key) != orig_xml:
                    diffs.append(f"slide{s_idx}:{gpath + '/' if gpath else ''}{sname}(id={sid})")

        unmatched = [n for n, cnt in matched_counts.items() if cnt == 0]

        # Also verify exact canvas EMU & master/theme identity against original PPTX
        master_diffs: List[str] = []
        with zipfile.ZipFile(preserve_from, "r") as z_orig, zipfile.ZipFile(pptx_path, "r") as z_new:
            p_orig = ET.fromstring(z_orig.read("ppt/presentation.xml")).find("p:sldSz", NS)
            p_new = ET.fromstring(z_new.read("ppt/presentation.xml")).find("p:sldSz", NS)
            if p_orig is not None and p_new is not None:
                if (p_orig.attrib.get("cx"), p_orig.attrib.get("cy")) != (p_new.attrib.get("cx"), p_new.attrib.get("cy")):
                    master_diffs.append("canvas size changed")
            orig_parts = protected_parts(z_orig)
            new_parts = protected_parts(z_new)
            master_diffs.extend(f"{part} removed" for part in sorted(orig_parts - new_parts))
            master_diffs.extend(f"{part} added" for part in sorted(new_parts - orig_parts))
            for part in sorted(orig_parts & new_parts):
                if z_orig.read(part) != z_new.read(part):
                    master_diffs.append(f"{part} modified")

        ok_pres = (not unmatched) and (not diffs) and (not master_diffs)
        msg_parts = []
        if unmatched:
            msg_parts.append(f"unmatched names in original: {unmatched}")
        if diffs:
            msg_parts.append(f"modified shapes: {diffs}")
        if master_diffs:
            msg_parts.append(f"master/canvas diffs: {master_diffs}")
        total_matched = sum(matched_counts.values())
        record(
            "preserve-region-xml",
            ok_pres,
            f"verified {total_matched} preserved shapes + canvas/master intact" if ok_pres else " | ".join(msg_parts),
        )

    return {
        "file": str(pptx_path),
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "checks": checks,
    }


def split_single_slide_pptx(src_pptx: Path, slide_index_1based: int, dst_pptx: Path) -> None:
    with zipfile.ZipFile(src_pptx, "r") as zin, zipfile.ZipFile(dst_pptx, "w", zipfile.ZIP_DEFLATED) as zout:
        pres = ET.fromstring(zin.read("ppt/presentation.xml"))
        sld_id_lst = pres.find("p:sldIdLst", NS)
        items = list(sld_id_lst)
        keep = items[slide_index_1based - 1]
        for it in items:
            if it is not keep:
                sld_id_lst.remove(it)
        for info in zin.infolist():
            if info.filename == "ppt/presentation.xml":
                zout.writestr(info, ET.tostring(pres, encoding="utf-8", xml_declaration=True))
            else:
                zout.writestr(info, zin.read(info.filename))


def render_slides_with_soffice(pptx_path: Path, out_dir: Path) -> List[str]:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("soffice/libreoffice not found on PATH")

    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pptx_path, "r") as z:
        slide_count = len(get_ordered_slide_paths(z))

    rendered: List[str] = []
    with tempfile.TemporaryDirectory(prefix="kitt_ppt_render_") as tmp:
        tmp_path = Path(tmp)
        single_files: List[Path] = []
        for i in range(1, slide_count + 1):
            sp = tmp_path / f"{pptx_path.stem}_slide{i}.pptx"
            split_single_slide_pptx(pptx_path, i, sp)
            single_files.append(sp)
            old_png = out_dir / f"{sp.stem}.png"
            if old_png.exists():
                old_png.unlink()

        cmd = [
            soffice,
            "--headless",
            "--norestore",
            "--convert-to",
            "png",
            "--outdir",
            str(out_dir),
            *[str(p) for p in single_files],
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for p in single_files:
            png = out_dir / f"{p.stem}.png"
            if not png.exists() or png.stat().st_size == 0:
                raise RuntimeError(f"Expected rendered PNG missing or empty: {png}")
            rendered.append(str(png))
    return rendered


def build_contact_sheet(png_paths: List[str], out_path: Path, thumb_w: int = 640) -> str:
    """Stitch rendered slide PNGs into a clean 2-col or 3-col visual rhythm contact sheet."""
    if not png_paths:
        raise ValueError("No rendered PNGs provided for contact sheet")
    imgs = [Image.open(p).convert("RGB") for p in png_paths]
    cols = 2 if len(imgs) <= 4 else 3
    rows = math.ceil(len(imgs) / cols)
    thumb_h = int(round(thumb_w * 9 / 16))
    pad = 24
    label_h = 26
    canvas_w = cols * thumb_w + (cols + 1) * pad
    canvas_h = rows * (thumb_h + label_h) + (rows + 1) * pad
    sheet = Image.new("RGB", (canvas_w, canvas_h), (238, 244, 253))
    draw = ImageDraw.Draw(sheet)

    for idx, im in enumerate(imgs):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y_lbl = pad + r * (thumb_h + label_h + pad)
        y = y_lbl + label_h
        draw.rectangle([x, y_lbl + 2, x + 76, y_lbl + 22], fill=(15, 42, 82))
        draw.text((x + 12, y_lbl + 6), f"SLIDE {idx + 1:02d}", fill=(255, 255, 255))
        resized = im.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(resized, (x, y))
        draw.rectangle([x, y, x + thumb_w - 1, y + thumb_h - 1], outline=(184, 212, 250), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", optimize=True)
    return str(out_path)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> int:
    parser = argparse.ArgumentParser(description="Hardened OOXML & Blue-White PPTX QA gate + LibreOffice renderer.")
    parser.add_argument("pptx", type=Path, help="PPTX file to audit")
    parser.add_argument("--spec", type=Path, default=None, help="Optional JSON spec for exact text check")
    parser.add_argument("--render", type=Path, default=None, help="Optional directory for LibreOffice PNG previews")
    parser.add_argument("--contact-sheet", type=Path, default=None, help="Optional output PNG for multi-slide visual rhythm contact sheet (requires --render)")
    parser.add_argument("--preserve-from", type=Path, default=None, help="Original PPTX for preserved-region XML check")
    parser.add_argument("--preserve-names", type=str, default="", help="Comma-separated shape names to verify identical")
    args = parser.parse_args()

    p_names = [x.strip() for x in args.preserve_names.split(",") if x.strip()] if args.preserve_names else None
    result = audit_pptx(args.pptx, args.spec, args.preserve_from, p_names)
    result["pptx_sha256"] = file_sha256(args.pptx)
    if args.spec is not None and args.spec.exists():
        result["spec_sha256"] = file_sha256(args.spec)
    if args.render is not None:
        try:
            rendered = render_slides_with_soffice(args.pptx, args.render)
            result["rendered_previews"] = rendered
            result["checks"]["render-previews"] = {"status": "PASS", "detail": f"rendered {len(rendered)} slide PNGs"}
            if args.contact_sheet is not None:
                result["contact_sheet"] = build_contact_sheet(rendered, args.contact_sheet)
        except Exception as exc:
            result["rendered_previews_error"] = str(exc)
            result["checks"]["render-previews"] = {"status": "FAIL", "detail": str(exc)}
            result["error_count"] += 1
            result["passed"] = False

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
