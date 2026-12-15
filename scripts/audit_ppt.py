#!/usr/bin/env python3
"""12-point automated OOXML, Blue-White hygiene, calligraphy & restyling preservation QA gate.

Uses only Python stdlib + Pillow (and optional `soffice` for multi-slide PNG preview rendering).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from ooxml_core import SLIDE_H_EMU, SLIDE_W_EMU, contrast_ratio, flat_pixels, hex_to_rgb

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
    # Require blue channel to clearly dominate red/green (rejects gray/black shadows like 000000 or 808080)
    return b >= 60 and (b - r) >= 25 and (b - g) >= 10


def extract_named_shapes_xml(pptx_path: Path) -> Dict[Tuple[int, str], str]:
    """Map (slide_index_1based, shape_name) -> canonical XML string for byte-exact preservation checks."""
    result: Dict[Tuple[int, str], str] = {}
    with zipfile.ZipFile(pptx_path, "r") as z:
        slides = sorted(
            [n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")],
            key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),
        )
        for idx, sp in enumerate(slides, start=1):
            root = ET.fromstring(z.read(sp))
            sp_tree = root.find("p:cSld/p:spTree", NS)
            if sp_tree is None:
                continue
            for child in sp_tree:
                tag = child.tag.split("}")[-1]
                if tag in ("nvGrpSpPr", "grpSpPr"):
                    continue
                nv = child.find(f"p:nv{tag[0].upper() + tag[1:]}Pr/p:cNvPr", NS)
                name = nv.attrib.get("name", "") if nv is not None else ""
                if name:
                    result[(idx, name)] = ET.tostring(child, encoding="unicode")
    return result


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
        pres = ET.fromstring(z.read("ppt/presentation.xml"))
        sld_sz = pres.find("p:sldSz", NS)
        cx = int(sld_sz.attrib["cx"]) if sld_sz is not None else 0
        cy = int(sld_sz.attrib["cy"]) if sld_sz is not None else 0
        stype = sld_sz.attrib.get("type") if sld_sz is not None else None
        # Allow standard 16:9 (13.333x7.5) or enterprise widescreen 16:9 (e.g. 20x11.25) when aspect == 16:9
        aspect_ok = cy > 0 and abs((cx / cy) - (16.0 / 9.0)) < 0.01
        ok_size = aspect_ok and stype != "screen4x3"
        record("slide-size-16x9", ok_size, f"cx={cx}, cy={cy}, type={stype!r}")

        slides = sorted(
            [n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")],
            key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),
        )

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
        all_texts_by_slide: List[str] = []

        for s_idx, spath in enumerate(slides, start=1):
            root = ET.fromstring(z.read(spath))
            rels_path = f"ppt/slides/_rels/{Path(spath).name}.rels"
            rel_map: Dict[str, str] = {}
            if rels_path in z.namelist():
                rroot = ET.fromstring(z.read(rels_path))
                for rel in rroot.findall("pr:Relationship", NS):
                    rel_map[rel.attrib["Id"]] = rel.attrib["Target"]

            sp_tree = root.find("p:cSld/p:spTree", NS)
            slide_texts: List[str] = []
            bg_img: Optional[Image.Image] = None
            scrim_info: Optional[Tuple[Tuple[int, int, int, int], Tuple[int, int, int], float]] = None

            for child in sp_tree:
                tag = child.tag.split("}")[-1]
                if tag in ("nvGrpSpPr", "grpSpPr"):
                    continue
                nv = child.find(f"p:nv{tag[0].upper() + tag[1:]}Pr/p:cNvPr", NS)
                name = nv.attrib.get("name", "") if nv is not None else ""
                descr = nv.attrib.get("descr", "") if nv is not None else ""

                # 1) Theme default shadow check
                eff = child.find("p:style/a:effectRef", NS)
                if eff is not None and eff.attrib.get("idx", "0") != "0":
                    shadow_hits.append(f"slide{s_idx}:{name}(idx={eff.attrib.get('idx')})")

                # 2) Blue-shadow hygiene check (reject gray/black outerShdw)
                for shdw in child.findall(".//a:outerShdw", NS):
                    srgb = shdw.find("a:srgbClr", NS)
                    if srgb is not None:
                        rgb = hex_to_rgb(srgb.attrib["val"])
                        if not is_blue_tinted_shadow(rgb):
                            gray_shadows.append(f"slide{s_idx}:{name}(#{srgb.attrib['val']})")
                    else:
                        gray_shadows.append(f"slide{s_idx}:{name}(non-srgb shadow)")

                xfrm = child.find(".//a:xfrm", NS)
                box = (0, 0, 0, 0)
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
                        # 3) Off-canvas negative/overflow residue check (allow 2% decorative bleed tolerance for glow circles)
                        if box[0] < -int(cx * 0.02) or box[1] < -int(cy * 0.02) or box[0] >= cx or box[1] >= cy:
                            offcanvas_hits.append(f"slide{s_idx}:{name}")

                if tag == "pic":
                    blip = child.find(".//a:blip", NS)
                    rid = blip.attrib.get(f"{{{NS['r']}}}embed") if blip is not None else None
                    target = rel_map.get(rid, "") if rid else ""
                    media_zip_path = target.replace("../", "ppt/") if target.startswith("../") else target
                    is_bg = box[2] >= cx * 0.95 and box[3] >= cy * 0.95

                    if media_zip_path in z.namelist():
                        im = Image.open(io.BytesIO(z.read(media_zip_path)))
                        if is_bg:
                            bg_img = im.convert("RGB")
                        elif im.mode == "RGBA":
                            if descr:
                                slide_texts.append(descr)
                            if child.find(".//a:srcRect", NS) is not None:
                                patch_crop_hits.append(f"slide{s_idx}:{name}")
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
                                calligraphy_issues.append(f"slide{s_idx}:{name} solid_ratio={solid_ratio:.1%}(<25%)")
                            if border_hits > 0:
                                calligraphy_issues.append(f"slide{s_idx}:{name} border_hits={border_hits}")
                            if (
                                box[0] < cx * 0.052
                                or box[1] < cy * 0.065
                                or (box[0] + box[2]) > cx * 0.948
                                or (box[1] + box[3]) > cy * 0.935
                            ):
                                margin_issues.append(f"slide{s_idx}:{name}")

                elif tag == "sp":
                    gfill = child.find("p:spPr/a:gradFill", NS)
                    if gfill is not None and (box[2] >= cx * 0.55 and box[3] >= cy * 0.50):
                        gs = gfill.find("a:gsLst/a:gs", NS)
                        if gs is not None:
                            srgb = gs.find("a:srgbClr", NS)
                            if srgb is not None:
                                aval = srgb.find("a:alpha", NS)
                                alpha_f = int(aval.attrib["val"]) / 100000.0 if aval is not None else 1.0
                                scrim_info = (box, hex_to_rgb(srgb.attrib["val"]), alpha_f)

                    body_pr = child.find("p:txBody/a:bodyPr", NS)
                    runs = child.findall(".//a:r", NS)
                    text = "".join((r.find("a:t", NS).text or "") for r in runs if r.find("a:t", NS) is not None)
                    if text.strip():
                        slide_texts.append(text)
                        if body_pr is not None and body_pr.attrib.get("wrap") == "none":
                            nowrap_hits.append(f"slide{s_idx}:{name}")
                        if BAD_PUNCT_SPACE_RE.search(text):
                            punct_issues.append(f"slide{s_idx}:{name}->{text!r}")

                        if (
                            box[0] < cx * 0.050
                            or box[1] < cy * 0.060
                            or (box[0] + box[2]) > cx * 0.952
                            or (box[1] + box[3]) > cy * 0.955
                        ):
                            margin_issues.append(f"slide{s_idx}:{name}")

                        if CJK_RE.search(text) and not child.findall(".//a:ea", NS):
                            missing_ea.append(f"slide{s_idx}:{name}")

                        # Photo-background WCAG contrast check
                        if bg_img is not None:
                            rpr = child.find(".//a:rPr", NS)
                            if rpr is None:
                                rpr = child.find(".//a:defRPr", NS)
                            srgb = rpr.find("a:solidFill/a:srgbClr", NS) if rpr is not None else None
                            sz = int(rpr.attrib.get("sz", "2200")) / 100.0 if rpr is not None else 22.0
                            if srgb is not None:
                                txt_rgb = hex_to_rgb(srgb.attrib["val"])
                                w, h = bg_img.size
                                x0 = max(0, min(w - 1, int(round((box[0] / cx) * w))))
                                y0 = max(0, min(h - 1, int(round((box[1] / cy) * h))))
                                x1 = max(x0 + 1, min(w, int(round(((box[0] + box[2]) / cx) * w))))
                                y1 = max(y0 + 1, min(h, int(round(((box[1] + box[3]) / cy) * h))))
                                crop = bg_img.crop((x0, y0, x1, y1))
                                crop.thumbnail((60, 60))
                                px_list = flat_pixels(crop)
                                if scrim_info is not None:
                                    _, srgb_scrim, salpha = scrim_info
                                    eff_a = salpha * 0.72
                                    px_list = [blend_rgb(p, srgb_scrim, eff_a) for p in px_list]
                                avg_cr = sum(contrast_ratio(p, txt_rgb) for p in px_list) / max(len(px_list), 1)
                                min_req = 3.0 if sz >= 36.0 else 4.5
                                if avg_cr < min_req:
                                    contrast_issues.append(f"slide{s_idx}:{name} avg={avg_cr:.2f}(<{min_req})")

            all_texts_by_slide.append(" ".join(slide_texts))

        record("ea-font-declared", not missing_ea, "all CJK text has <a:ea>" if not missing_ea else ", ".join(missing_ea))
        record("no-theme-shadow", not shadow_hits, "0 non-zero effectRef" if not shadow_hits else ", ".join(shadow_hits))
        record("blue-shadow-hygiene", not gray_shadows, "0 gray/black shadows" if not gray_shadows else ", ".join(gray_shadows))
        record("no-offcanvas-residue", not offcanvas_hits, "0 off-canvas elements" if not offcanvas_hits else ", ".join(offcanvas_hits))
        record("text-wrap-safe", not nowrap_hits, "all textboxes wrap safely" if not nowrap_hits else ", ".join(nowrap_hits))
        record("safe-margins", not margin_issues, "all objects within safe margins" if not margin_issues else ", ".join(margin_issues))
        record("calligraphy-alpha-health", not calligraphy_issues, "all calligraphy PNGs crisp & unclipped" if not calligraphy_issues else "; ".join(calligraphy_issues))
        record("no-patch-crop", not patch_crop_hits, "no a:srcRect patch crops" if not patch_crop_hits else ", ".join(patch_crop_hits))
        record("contrast-wcag", not contrast_issues, "all text zones pass WCAG contrast" if not contrast_issues else "; ".join(contrast_issues))

        spec_missing: List[str] = []
        if spec is not None:
            for idx, s in enumerate(spec.get("slides", []), start=1):
                joined = all_texts_by_slide[idx - 1] if idx <= len(all_texts_by_slide) else ""
                for key in ("title", "inline_text", "subtitle", "takeaway"):
                    expected = s.get(key, "").replace("\n", "")
                    if expected and expected not in joined.replace("\n", ""):
                        spec_missing.append(f"slide{idx}:{key} missing {expected!r}")
        text_ok = (not spec_missing) and (not punct_issues)
        detail_parts = []
        if spec_missing:
            detail_parts.append("missing: " + "; ".join(spec_missing))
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

    # Optional byte-exact preserved-region check for existing PPT restyling
    if preserve_from is not None and preserve_names:
        orig_map = extract_named_shapes_xml(preserve_from)
        new_map = extract_named_shapes_xml(pptx_path)
        diffs: List[str] = []
        for (s_idx, s_name), orig_xml in orig_map.items():
            if s_name in preserve_names:
                if new_map.get((s_idx, s_name)) != orig_xml:
                    diffs.append(f"slide{s_idx}:{s_name}")
        record(
            "preserve-region-xml",
            not diffs,
            f"all {len(preserve_names)} preserved regions byte-identical" if not diffs else f"modified: {', '.join(diffs)}",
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
        slide_count = len([n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")])

    rendered: List[str] = []
    with tempfile.TemporaryDirectory(prefix="kitt_ppt_render_") as tmp:
        tmp_path = Path(tmp)
        single_files: List[Path] = []
        for i in range(1, slide_count + 1):
            sp = tmp_path / f"{pptx_path.stem}_slide{i}.pptx"
            split_single_slide_pptx(pptx_path, i, sp)
            single_files.append(sp)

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
            if png.exists():
                rendered.append(str(png))
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(description="12-point OOXML & Blue-White PPTX QA gate + LibreOffice renderer.")
    parser.add_argument("pptx", type=Path, help="PPTX file to audit")
    parser.add_argument("--spec", type=Path, default=None, help="Optional JSON spec for exact text check")
    parser.add_argument("--render", type=Path, default=None, help="Optional directory for LibreOffice PNG previews")
    parser.add_argument("--preserve-from", type=Path, default=None, help="Original PPTX for preserved-region XML check")
    parser.add_argument("--preserve-names", type=str, default="", help="Comma-separated shape names to verify byte-identical")
    args = parser.parse_args()

    p_names = [x.strip() for x in args.preserve_names.split(",") if x.strip()] if args.preserve_names else None
    result = audit_pptx(args.pptx, args.spec, args.preserve_from, p_names)
    if args.render is not None:
        try:
            result["rendered_previews"] = render_slides_with_soffice(args.pptx, args.render)
        except Exception as exc:
            result["rendered_previews_error"] = str(exc)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
