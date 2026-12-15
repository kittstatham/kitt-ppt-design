#!/usr/bin/env python3
"""Safe in-place slide restyling tool for existing enterprise PPTX files (v3.0.3, stdlib + Pillow only).

Hardened guarantees:
  - Atomic temp-file write + os.replace (safe even when original and output point to the same file).
  - Refuses replacement without injectable shapes and non-blank business text.
  - Preserves original canvas dimensions, ALL masters/layouts/themes, untouched slides, and named shapes.
  - Allocates new shape IDs strictly above the pre-deletion maximum ID (never collides with p:timing).
  - Scales geometry AND typography/line-widths/shadows proportionally for enterprise canvases (e.g. 20x11.25).
  - Measures preserved header/footer bounds and shifts/fits injected shapes to avoid occluding preserved regions.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from build_ppt import build_deck
from ooxml_core import SLIDE_H_EMU, SLIDE_W_EMU, assert_valid_xml

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}

for prefix, uri in NS.items():
    if prefix != "pr":
        ET.register_namespace(prefix, uri)


def get_ordered_slide_paths(z: zipfile.ZipFile) -> List[str]:
    pres = ET.fromstring(z.read("ppt/presentation.xml"))
    rels = ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
    rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels.findall("pr:Relationship", NS)}
    ordered: List[str] = []
    sld_id_lst = pres.find("p:sldIdLst", NS)
    if sld_id_lst is not None:
        for sld_id in sld_id_lst.findall("p:sldId", NS):
            rid = sld_id.attrib.get(f"{{{NS['r']}}}id")
            target = rel_map.get(rid, "")
            if not target:
                raise ValueError(f"Broken slide relationship in presentation.xml: rId={rid!r}")
            norm = target.lstrip("/")
            if not norm.startswith("ppt/"):
                norm = f"ppt/{norm}"
            if norm not in z.namelist():
                raise ValueError(f"Slide part missing from package: {norm}")
            ordered.append(norm)
    return ordered


def get_box(elem: ET.Element) -> Optional[Tuple[int, int, int, int]]:
    xfrm = elem.find("p:spPr/a:xfrm", NS)
    if xfrm is None:
        xfrm = elem.find("p:grpSpPr/a:xfrm", NS)
    if xfrm is None:
        xfrm = elem.find("p:xfrm", NS)
    if xfrm is None:
        return None
    off = xfrm.find("a:off", NS)
    ext = xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    return int(off.attrib["x"]), int(off.attrib["y"]), int(ext.attrib["cx"]), int(ext.attrib["cy"])


def scale_and_refit_shape(
    elem: ET.Element,
    sx: float,
    sy: float,
    y_shift_emu: int = 0,
    y_origin_emu: int = 0,
    y_compress: float = 1.0,
) -> None:
    uniform_s = min(sx, sy)
    for xfrm in elem.findall(".//a:xfrm", NS):
        off = xfrm.find("a:off", NS)
        ext = xfrm.find("a:ext", NS)
        if off is not None:
            nx = int(round(int(off.attrib["x"]) * sx))
            ny = int(round(int(off.attrib["y"]) * sy))
            if y_compress != 1.0 or y_shift_emu != 0:
                ny = y_origin_emu + y_shift_emu + int(round((ny - y_origin_emu) * y_compress))
            off.attrib["x"] = str(nx)
            off.attrib["y"] = str(ny)
        if ext is not None:
            ncx = int(round(int(ext.attrib["cx"]) * sx))
            ncy = int(round(int(ext.attrib["cy"]) * sy * y_compress))
            ext.attrib["cx"] = str(ncx)
            ext.attrib["cy"] = str(max(1, ncy))

    if abs(uniform_s - 1.0) > 1e-4:
        for rpr in elem.findall(".//a:rPr", NS) + elem.findall(".//a:defRPr", NS):
            if "sz" in rpr.attrib:
                rpr.attrib["sz"] = str(max(600, int(round(int(rpr.attrib["sz"]) * uniform_s))))
            if "spc" in rpr.attrib:
                rpr.attrib["spc"] = str(int(round(int(rpr.attrib["spc"]) * uniform_s)))
        for ln in elem.findall(".//a:ln", NS):
            if "w" in ln.attrib:
                ln.attrib["w"] = str(max(3175, int(round(int(ln.attrib["w"]) * uniform_s))))
        for shdw in elem.findall(".//a:outerShdw", NS):
            for attr in ("blurRad", "dist"):
                if attr in shdw.attrib:
                    shdw.attrib[attr] = str(int(round(int(shdw.attrib[attr]) * uniform_s)))
        for bp in elem.findall(".//a:bodyPr", NS):
            for attr in ("lIns", "tIns", "rIns", "bIns"):
                if attr in bp.attrib:
                    bp.attrib[attr] = str(int(round(int(bp.attrib[attr]) * uniform_s)))


def collect_max_shape_id(sp_tree: ET.Element) -> int:
    max_id = 1
    for cnv in sp_tree.findall(".//p:cNvPr", NS):
        try:
            max_id = max(max_id, int(cnv.attrib.get("id", "1")))
        except ValueError:
            pass
    return max_id


def restyle_slide(
    orig_pptx: Path,
    slide_no_1based: int,
    spec_path: Path,
    output_pptx: Path,
    preserve_names: Set[str],
    skip_generated_header: bool = True,
) -> Dict[str, object]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if "slides" not in spec or len(spec["slides"]) != 1:
        raise ValueError("Restyle spec must contain exactly 1 slide entry in 'slides'")

    output_pptx.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="kitt_restyle_") as tmp:
        gen_pptx = Path(tmp) / "generated.pptx"
        build_deck(spec, spec_path.parent.resolve(), gen_pptx)

        # Build complete package into a staged file inside output directory for atomic replacement
        fd, staged_name = tempfile.mkstemp(prefix=".restyle_tmp_", suffix=".pptx", dir=str(output_pptx.parent))
        os.close(fd)
        staged_path = Path(staged_name)
        try:
            with zipfile.ZipFile(orig_pptx, "r") as z_orig, zipfile.ZipFile(gen_pptx, "r") as z_gen:
                ordered = get_ordered_slide_paths(z_orig)
                if slide_no_1based < 1 or slide_no_1based > len(ordered):
                    raise ValueError(f"Slide {slide_no_1based} out of range (1..{len(ordered)})")
                target_slide_path = ordered[slide_no_1based - 1]

                pres_orig = ET.fromstring(z_orig.read("ppt/presentation.xml"))
                sld_sz = pres_orig.find("p:sldSz", NS)
                orig_cx = int(sld_sz.attrib["cx"]) if sld_sz is not None else SLIDE_W_EMU
                orig_cy = int(sld_sz.attrib["cy"]) if sld_sz is not None else SLIDE_H_EMU
                sx = orig_cx / SLIDE_W_EMU
                sy = orig_cy / SLIDE_H_EMU

                # Collect generated shapes FIRST and verify non-empty before modifying original tree
                gen_slide_root = ET.fromstring(z_gen.read("ppt/slides/slide1.xml"))
                gen_tree = gen_slide_root.find("p:cSld/p:spTree", NS)
                header_names = {"页眉标签", "页面主标题", "页码", "页面导语", "页眉分割线"}
                to_inject: List[ET.Element] = []
                has_business_text = False
                for child in list(gen_tree):
                    tag = child.tag.split("}")[-1]
                    if tag in ("nvGrpSpPr", "grpSpPr"):
                        continue
                    nv = child.find(f"p:nv{tag[0].upper() + tag[1:]}Pr/p:cNvPr", NS)
                    name = nv.attrib.get("name", "") if nv is not None else ""
                    if skip_generated_header and preserve_names and name in header_names:
                        continue
                    if tag == "pic":
                        raise ValueError(
                            "restyle_slide.py currently injects native vector/text Blue-White modules; "
                            "image media merging is not supported in restyle mode."
                        )
                    to_inject.append(child)
                    # A generated header or page number alone cannot replace the slide body.
                    if name not in header_names and any((t.text or "").strip() for t in child.iterfind(".//a:t", NS)):
                        has_business_text = True

                if not to_inject:
                    raise ValueError(
                        "Generated replacement module produced 0 injectable shapes; refusing to wipe original slide."
                    )
                if not has_business_text:
                    raise ValueError("No non-empty business text in replacement module; refusing to wipe original slide.")

                # Parse target slide; capture pre-deletion max ID so deleted animation IDs are never reused
                orig_slide_root = ET.fromstring(z_orig.read(target_slide_path))
                orig_tree = orig_slide_root.find("p:cSld/p:spTree", NS)
                if orig_tree is None:
                    raise ValueError(f"Missing p:spTree in {target_slide_path}")

                next_id = collect_max_shape_id(orig_tree) + 1
                kept_names: List[str] = []
                preserved_top_bottom = 0
                preserved_footer_top = orig_cy

                for child in list(orig_tree):
                    tag = child.tag.split("}")[-1]
                    if tag in ("nvGrpSpPr", "grpSpPr"):
                        continue
                    nv = child.find(f"p:nv{tag[0].upper() + tag[1:]}Pr/p:cNvPr", NS)
                    name = nv.attrib.get("name", "") if nv is not None else ""
                    if name in preserve_names:
                        kept_names.append(name)
                        box = get_box(child)
                        if box is not None:
                            if box[1] < int(orig_cy * 0.50):
                                preserved_top_bottom = max(preserved_top_bottom, box[1] + box[3])
                            elif box[1] > int(orig_cy * 0.72):
                                preserved_footer_top = min(preserved_footer_top, box[1])
                    else:
                        orig_tree.remove(child)

                missing = sorted(preserve_names - set(kept_names))
                if missing:
                    raise ValueError(
                        f"Preserve names not found on slide {slide_no_1based} ({target_slide_path}): {missing}"
                    )

                # Compute safe vertical zone to avoid occluding preserved header/footer
                inj_boxes = [get_box(el) for el in to_inject]
                valid_boxes = [b for b in inj_boxes if b is not None]
                y_shift = 0
                y_origin = 0
                y_compress = 1.0
                if valid_boxes and (preserved_top_bottom > 0 or preserved_footer_top < orig_cy):
                    gen_min_y = int(round(min(b[1] for b in valid_boxes) * sy))
                    gen_max_y = int(round(max(b[1] + b[3] for b in valid_boxes) * sy))
                    gen_span = max(1, gen_max_y - gen_min_y)
                    pad = int(round(orig_cy * 0.02))
                    safe_top = max(gen_min_y, preserved_top_bottom + pad) if preserved_top_bottom > 0 else gen_min_y
                    safe_bottom = min(int(round(orig_cy * 0.94)), preserved_footer_top - pad)
                    avail = safe_bottom - safe_top
                    if avail <= 0:
                        raise ValueError("Preserved header and footer leave no vertical space for injected content.")
                    if safe_top > gen_min_y or (safe_top + gen_span) > safe_bottom:
                        y_origin = gen_min_y
                        y_shift = safe_top - gen_min_y
                        if gen_span > avail:
                            y_compress = avail / gen_span
                            if y_compress < 0.72:
                                raise ValueError(
                                    f"Insufficient vertical space for injected content (y_compress={y_compress} < 0.72). "
                                    "Reduce the preserved area or simplify the module content."
                                )

                for child in to_inject:
                    scale_and_refit_shape(child, sx, sy, y_shift_emu=y_shift, y_origin_emu=y_origin, y_compress=y_compress)
                    for cnv in child.findall(".//p:cNvPr", NS):
                        cnv.attrib["id"] = str(next_id)
                        next_id += 1
                    orig_tree.append(child)

                new_slide_bytes = ET.tostring(orig_slide_root, encoding="utf-8", xml_declaration=True)
                assert_valid_xml(target_slide_path, new_slide_bytes.decode("utf-8"))

                with zipfile.ZipFile(staged_path, "w", compression=zipfile.ZIP_DEFLATED) as z_out:
                    for info in z_orig.infolist():
                        if info.filename == target_slide_path:
                            z_out.writestr(info, new_slide_bytes)
                        else:
                            z_out.writestr(info, z_orig.read(info.filename))

            # Atomic move after original ZIP handle is closed
            shutil.copymode(orig_pptx, staged_path)
            os.replace(staged_path, output_pptx)
        except Exception:
            if staged_path.exists():
                staged_path.unlink()
            raise

    return {
        "original": str(orig_pptx),
        "output": str(output_pptx),
        "restyled_slide": slide_no_1based,
        "slide_part": target_slide_path,
        "canvas_emu": [orig_cx, orig_cy],
        "preserved_shapes_kept": kept_names,
        "injected_shapes": len(to_inject),
        "vertical_refit": {"shift_emu": y_shift, "compress": round(y_compress, 3)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safe in-place slide restyling inside an existing PPTX while preserving master & named regions."
    )
    parser.add_argument("original", type=Path, help="Original enterprise PPTX path")
    parser.add_argument("spec", type=Path, help="Single-slide JSON spec for the new Blue-White module")
    parser.add_argument("output", type=Path, help="Output restyled PPTX path (may equal original)")
    parser.add_argument("--slide", type=int, required=True, help="1-based presentation slide index to restyle")
    parser.add_argument("--preserve-names", type=str, default="", help="Comma-separated exact shape names to preserve")
    parser.add_argument("--keep-generated-header", action="store_true", help="Keep generated slide header too")
    args = parser.parse_args()

    p_names = {x.strip() for x in args.preserve_names.split(",") if x.strip()}
    result = restyle_slide(
        orig_pptx=args.original,
        slide_no_1based=args.slide,
        spec_path=args.spec,
        output_pptx=args.output,
        preserve_names=p_names,
        skip_generated_header=not args.keep_generated_header,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
