#!/usr/bin/env python3
"""In-place slide restyling tool for existing enterprise PPTX files (stdlib + Pillow only).

Preserves:
  - Original canvas dimensions (e.g. 13.333x7.5 or enterprise 20x11.25).
  - Enterprise slideMasters, slideLayouts, theme, relationships, and all untouched slides.
  - User-specified preserved shapes (e.g., top title, subtitle, dynamic Slide Number Placeholder)
    kept byte-for-byte intact inside the target slide's XML.

Injects:
  - Newly generated Blue-White native OOXML shapes from a single-slide JSON spec, scaled to
    the host presentation's canvas dimensions and placed below the preserved region.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Dict, List, Set, Tuple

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
            if target:
                norm = target.lstrip("/")
                if not norm.startswith("ppt/"):
                    norm = f"ppt/{norm}"
                ordered.append(norm)
    return ordered


def scale_shape_xfrm(elem: ET.Element, sx: float, sy: float) -> None:
    for xfrm in elem.findall(".//a:xfrm", NS):
        off = xfrm.find("a:off", NS)
        ext = xfrm.find("a:ext", NS)
        if off is not None:
            off.attrib["x"] = str(int(round(int(off.attrib["x"]) * sx)))
            off.attrib["y"] = str(int(round(int(off.attrib["y"]) * sy)))
        if ext is not None:
            ext.attrib["cx"] = str(int(round(int(ext.attrib["cx"]) * sx)))
            ext.attrib["cy"] = str(int(round(int(ext.attrib["cy"]) * sy)))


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

    with tempfile.TemporaryDirectory(prefix="kitt_restyle_") as tmp:
        gen_pptx = Path(tmp) / "generated.pptx"
        build_deck(spec, spec_path.parent.resolve(), gen_pptx)

        with zipfile.ZipFile(orig_pptx, "r") as z_orig, zipfile.ZipFile(gen_pptx, "r") as z_gen:
            ordered = get_ordered_slide_paths(z_orig)
            if slide_no_1based < 1 or slide_no_1based > len(ordered):
                raise ValueError(f"Slide {slide_no_1based} out of range (1..{len(ordered)})")
            target_slide_path = ordered[slide_no_1based - 1]

            # Read original canvas size
            pres_orig = ET.fromstring(z_orig.read("ppt/presentation.xml"))
            sld_sz = pres_orig.find("p:sldSz", NS)
            orig_cx = int(sld_sz.attrib["cx"]) if sld_sz is not None else SLIDE_W_EMU
            orig_cy = int(sld_sz.attrib["cy"]) if sld_sz is not None else SLIDE_H_EMU
            sx = orig_cx / SLIDE_W_EMU
            sy = orig_cy / SLIDE_H_EMU

            # Parse target slide and keep ONLY preserved shapes
            orig_slide_root = ET.fromstring(z_orig.read(target_slide_path))
            orig_tree = orig_slide_root.find("p:cSld/p:spTree", NS)
            if orig_tree is None:
                raise ValueError(f"Missing p:spTree in {target_slide_path}")

            kept_names: List[str] = []
            for child in list(orig_tree):
                tag = child.tag.split("}")[-1]
                if tag in ("nvGrpSpPr", "grpSpPr"):
                    continue
                nv = child.find(f"p:nv{tag[0].upper() + tag[1:]}Pr/p:cNvPr", NS)
                name = nv.attrib.get("name", "") if nv is not None else ""
                if name in preserve_names:
                    kept_names.append(name)
                else:
                    orig_tree.remove(child)

            missing = sorted(preserve_names - set(kept_names))
            if missing:
                raise ValueError(
                    f"Preserve names not found on slide {slide_no_1based} ({target_slide_path}): {missing}"
                )

            # Extract newly generated shapes and scale to original canvas
            gen_slide_root = ET.fromstring(z_gen.read("ppt/slides/slide1.xml"))
            gen_tree = gen_slide_root.find("p:cSld/p:spTree", NS)
            next_id = collect_max_shape_id(orig_tree) + 1
            header_names = {"页眉标签", "页面主标题", "页码", "页面导语", "页眉分割线"}
            injected_count = 0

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
                if abs(sx - 1.0) > 1e-4 or abs(sy - 1.0) > 1e-4:
                    scale_shape_xfrm(child, sx, sy)
                for cnv in child.findall(".//p:cNvPr", NS):
                    cnv.attrib["id"] = str(next_id)
                    next_id += 1
                orig_tree.append(child)
                injected_count += 1

            new_slide_bytes = ET.tostring(orig_slide_root, encoding="utf-8", xml_declaration=True)
            assert_valid_xml(target_slide_path, new_slide_bytes.decode("utf-8"))

            output_pptx.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(output_pptx, "w", compression=zipfile.ZIP_DEFLATED) as z_out:
                for info in z_orig.infolist():
                    if info.filename == target_slide_path:
                        z_out.writestr(info, new_slide_bytes)
                    else:
                        z_out.writestr(info, z_orig.read(info.filename))

    return {
        "original": str(orig_pptx),
        "output": str(output_pptx),
        "restyled_slide": slide_no_1based,
        "slide_part": target_slide_path,
        "canvas_emu": [orig_cx, orig_cy],
        "preserved_shapes_kept": kept_names,
        "injected_shapes": injected_count,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Restyle a specific slide inside an existing PPTX while preserving master & named regions."
    )
    parser.add_argument("original", type=Path, help="Original enterprise PPTX path")
    parser.add_argument("spec", type=Path, help="Single-slide JSON spec for the new Blue-White module")
    parser.add_argument("output", type=Path, help="Output restyled PPTX path")
    parser.add_argument("--slide", type=int, required=True, help="1-based presentation slide index to restyle")
    parser.add_argument(
        "--preserve-names",
        type=str,
        default="",
        help="Comma-separated exact shape names on that slide to keep untouched",
    )
    parser.add_argument(
        "--keep-generated-header",
        action="store_true",
        help="Also inject the generated slide header even when preserve names are specified",
    )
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
