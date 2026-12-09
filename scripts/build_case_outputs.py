#!/usr/bin/env python3
"""
build_case_outputs.py - one command that turns a validated mechanism spec into the full
case deliverable set required by the Harbor contract:

  /app/output/<case_id>.svg            editable layered source
  /app/output/<case_id>.png / .pdf     real renders (when matplotlib is available)
  /app/output/mechanism_spec.json      the spec (source of truth)
  /app/output/entities.json, edges.json  element tables with source quotes
  /app/output/validation.json          validator report
  /app/output/export_checks.json       renderer report
  /app/output/change_log.md            change record (appended)
  /app/output/result.json              status + every output_contract field of case.json

Usage:
  python3 build_case_outputs.py --spec /app/work/<case_id>.spec.json \
      --case-json /input/case.json --out-dir /app/output [--name <case_id>] [--dpi 200] [--no-png]

If case.json declares an `output_contract`, every field of it is written into result.json.
Fields whose name clearly refers to a produced file (svg/png/pdf/source/spec/entities/edges/
validation/legend/log/preview) get the produced path; other fields are null and listed in
`output_contract_unfilled` so the agent can fill them from the material.
"""
import argparse
import datetime as _dt
import importlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
validate_mod = importlib.import_module("validate_spec")
render_mod = importlib.import_module("render_pathway")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dump(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


FILE_HINT = re.compile(r"(svg|png|pdf|source|spec|entities|edges|validation|legend|log|preview|export|diagram|figure|chart|editable)", re.I)
IMAGE_HINT = re.compile(r"(png|pdf|svg)", re.I)


def contract_fields(case):
    """Return [(name, declaration)] for every field of case.json's output_contract."""
    oc = case.get("output_contract")
    if oc is None:
        # other common spellings
        for k in ("outputs", "required_outputs", "deliverables"):
            if isinstance(case.get(k), (dict, list)):
                oc = case[k]
                break
    if oc is None:
        return []
    if isinstance(oc, dict):
        items = oc.get("fields") or oc.get("items") or oc
        if isinstance(items, dict):
            return list(items.items())
        if isinstance(items, list):
            out = []
            for it in items:
                if isinstance(it, dict):
                    out.append((it.get("name") or it.get("key") or it.get("id") or "", it))
                else:
                    out.append((str(it), None))
            return out
        return []
    if isinstance(oc, list):
        return [((it.get("name") or it.get("key") or it.get("id") or str(it)) if isinstance(it, dict) else str(it), it if isinstance(it, dict) else None) for it in oc]
    return []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--case-json", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--no-png", action="store_true", help="skip PNG/PDF rendering")
    ap.add_argument("--note", default="", help="change_log note for this run")
    a = ap.parse_args()

    spec = load(a.spec)
    case = load(a.case_json) if a.case_json and Path(a.case_json).exists() else {}
    case_id = case.get("case_id") or case.get("id") or spec.get("case_id") or Path(a.spec).stem
    name = a.name or re.sub(r"[^A-Za-z0-9._-]+", "_", str(case_id))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    failures = []

    # 1. validate
    lexicon = load(HERE.parent / "references" / "interaction_lexicon.json")
    tokens = load(HERE.parent / "references" / "style_tokens.json")
    errors, warnings = validate_mod.validate(spec, lexicon, tokens)
    dump(out / "validation.json", {"ok": not errors, "errors": errors, "warnings": warnings,
                                   "counts": {"entities": len(spec["entities"]), "edges": len(spec["edges"])}})
    if errors:
        for e in errors:
            failures.append(f"validation: {e['code']}: {e['message']}")

    # 2. render SVG (+PNG/PDF)
    try:
        L = render_mod.Layout(spec, tokens).finalize()
        svg_path = out / f"{name}.svg"
        render_mod.write_svg(L, svg_path)
        export_checks = {"skill_version": render_mod.SKILL_VERSION, "canvas_px": [L.canvas_w, L.canvas_h],
                         "dpi": a.dpi, "files": {"svg": {"path": svg_path.name, "bytes": svg_path.stat().st_size}},
                         "layout_warnings": L.warnings,
                         "counts": {"entities": len(L.nodes), "edges": len(L.edges), "compartments": len(L.bands),
                                    "legend_entries": len(L.legend_entries)},
                         "edge_types_used": sorted({ed["e"]["type"] for ed in L.edges}),
                         "node_types_used": sorted({n["type"] for n in L.nodes.values()})}
    except Exception as ex:
        failures.append(f"render: {type(ex).__name__}: {ex}")
        L = None
        export_checks = {"error": str(ex)}
    if L is not None and not a.no_png:
        try:
            import matplotlib  # noqa: F401
            png_path = out / f"{name}.png"
            font = render_mod.render_raster(L, png_path, a.dpi, tokens)
            from PIL import Image
            with Image.open(png_path) as im:
                export_checks["files"]["png"] = {"path": png_path.name, "bytes": png_path.stat().st_size,
                                                 "pixels": list(im.size), "dpi": a.dpi, "font_family": font}
            pdf_path = out / f"{name}.pdf"
            render_mod.render_raster(L, pdf_path, a.dpi, tokens)
            export_checks["files"]["pdf"] = {"path": pdf_path.name, "bytes": pdf_path.stat().st_size, "vector": True}
        except ImportError as ex:
            failures.append(f"export: matplotlib unavailable ({ex}); SVG only")
        except Exception as ex:
            failures.append(f"export: {type(ex).__name__}: {ex}")
    dump(out / "export_checks.json", export_checks)

    # 3. tables + spec copy
    dump(out / "entities.json", spec["entities"])
    dump(out / "edges.json", spec["edges"])
    shutil.copyfile(a.spec, out / "mechanism_spec.json")

    # 4. change log (append)
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log = out / "change_log.md"
    line = f"- {stamp} - build_case_outputs from {Path(a.spec).name}" + (f" - {a.note}" if a.note else "") + "\n"
    with open(log, "a", encoding="utf-8") as f:
        if not log.exists() or log.stat().st_size == 0:
            f.write("# Change log\n\n")
        f.write(line)

    # 5. result.json with every output_contract field
    produced = {}
    if L is not None:
        produced["svg"] = f"{name}.svg"
        for k in ("png", "pdf"):
            if k in export_checks.get("files", {}):
                produced[k] = f"{name}.{k}"
    produced.update({"spec": "mechanism_spec.json", "entities": "entities.json", "edges": "edges.json",
                     "validation": "validation.json", "export_checks": "export_checks.json", "change_log": "change_log.md"})
    oc_values, unfilled = {}, []
    status = "complete" if (not errors and L is not None and not any(f.startswith("export") for f in failures)) else "partial"
    for fname, decl in contract_fields(case):
        if not fname:
            continue
        low = fname.lower()
        img = IMAGE_HINT.search(low)
        if low == "status" or low.endswith("_status"):
            oc_values[fname] = status
        elif img:
            oc_values[fname] = produced.get(img.group(1).lower())
            if oc_values[fname] is None:
                oc_values[fname] = produced.get("svg")
        elif low.startswith("source") or "quote" in low or "citation" in low:
            oc_values[fname] = "sources"  # value is in result.json -> sources
        elif low.startswith("uncertain") or "assumption" in low:
            oc_values[fname] = "uncertainty"
        elif low.startswith("legend"):
            oc_values[fname] = [e[2] for e in L.legend_entries] if L else []
        elif low.startswith("entit"):
            oc_values[fname] = produced["entities"]
        elif low.startswith("edg"):
            oc_values[fname] = produced["edges"]
        elif low.startswith("valid"):
            oc_values[fname] = produced["validation"]
        elif low.startswith("export") or "check" in low:
            oc_values[fname] = export_checks
        elif low.startswith("log") or "change" in low or "history" in low:
            oc_values[fname] = produced["change_log"]
        elif low.startswith("spec") or "editable" in low or "diagram" in low or "figure" in low or "chart" in low or "source_file" in low:
            oc_values[fname] = produced["spec"] if "spec" in low else produced.get("svg")
        elif FILE_HINT.search(fname):
            oc_values[fname] = produced.get("svg")
        else:
            oc_values[fname] = None
            unfilled.append(fname)
    result = {
        "case_id": case_id,
        "status": status,
        "input": {"case_json": a.case_json, "spec": str(a.spec),
                  "material_files": spec.get("material_files", [])},
        "outputs": {k: v for k, v in produced.items()},
        "counts": export_checks.get("counts", {"entities": len(spec["entities"]), "edges": len(spec["edges"])}),
        "legend": [{"kind": k[0], "label": k[2]} for k in L.legend_entries] if L else [],
        "data_encodings": spec.get("encodings") or {},
        "sources": [{"id": e["id"], "ref": e.get("source", {}).get("ref"), "quote": e.get("source", {}).get("quote")} for e in spec["entities"]]
                   + [{"id": e["id"], "ref": e.get("source", {}).get("ref"), "quote": e.get("source", {}).get("quote")} for e in spec["edges"]],
        "validation": {"errors": len(errors), "warnings": len(warnings), "report": "validation.json",
                       "warnings_list": [f"{w['code']}: {w['message']}" for w in warnings]},
        "export_checks": {"report": "export_checks.json",
                          "png_pixels": export_checks.get("files", {}).get("png", {}).get("pixels"),
                          "dpi": a.dpi, "pdf_vector": "pdf" in export_checks.get("files", {})},
        "uncertainty": spec.get("uncertainty") or [],
        "material_missing": spec.get("material_missing", []),
        "export_failures": failures,
        "output_contract": oc_values,
        "output_contract_unfilled": sorted(set(unfilled)),
        "change_log": [line.strip()],
        "human_confirmation": {"required": True, "confirmed": False,
                               "note": "Scientific judgement by a domain expert is still required before publication."},
    }
    dump(out / "result.json", result)
    print(json.dumps({"ok": status == "complete", "status": status, "case_id": case_id, "out_dir": str(out),
                      "files": sorted(p.name for p in out.iterdir() if p.is_file()),
                      "failures": failures, "output_contract_unfilled": result["output_contract_unfilled"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
