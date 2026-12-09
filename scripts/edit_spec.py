#!/usr/bin/env python3
"""
edit_spec.py - apply a small, auditable edit to a mechanism spec and (optionally) re-render.

The spec is the editable source of truth: change one label / type / compartment / edge type,
re-run the validator and the renderer, and every other node, edge, legend entry and data mapping
stays exactly as before (source-preserving edit).

Usage:
  python edit_spec.py --spec spec.json --set-label EGFR "ERBB1" --reason "material uses ERBB1" \
      --out spec.v2.json [--validate --render --out-dir /app/output --name case_id]

Options (repeatable):
  --set-label ID "NEW LABEL"      rename an entity label
  --set-type ID TYPE              change entity type (protein|gene|complex|ligand|receptor|cell|process)
  --set-compartment ID COMP       move an entity to another compartment
  --set-edge-type EDGE_ID TYPE    change an edge's canonical type
  --set-confidence ID LEVEL       entity or edge confidence (high|medium|low)
  --remove-edge EDGE_ID           delete an edge
  --note "TEXT"                   append to spec.notes
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "references"


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True, help="where to write the edited spec")
    ap.add_argument("--set-label", nargs=2, action="append", metavar=("ID", "LABEL"))
    ap.add_argument("--set-type", nargs=2, action="append", metavar=("ID", "TYPE"))
    ap.add_argument("--set-compartment", nargs=2, action="append", metavar=("ID", "COMP"))
    ap.add_argument("--set-edge-type", nargs=2, action="append", metavar=("EDGE", "TYPE"))
    ap.add_argument("--set-confidence", nargs=2, action="append", metavar=("ID", "LEVEL"))
    ap.add_argument("--remove-edge", action="append", default=[], metavar="EDGE")
    ap.add_argument("--note", action="append", default=[])
    ap.add_argument("--reason", default="")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--name", default=None)
    a = ap.parse_args()

    spec = load(a.spec)
    ents = {e["id"]: e for e in spec["entities"]}
    edges = {e["id"]: e for e in spec["edges"]}
    changes = []

    for eid, lab in a.set_label or []:
        ents[eid]["label"] = lab
        changes.append({"op": "set-label", "id": eid, "value": lab})
    for eid, ty in a.set_type or []:
        ents[eid]["type"] = ty
        changes.append({"op": "set-type", "id": eid, "value": ty})
    for eid, comp in a.set_compartment or []:
        ents[eid]["compartment"] = comp
        changes.append({"op": "set-compartment", "id": eid, "value": comp})
    for eid, lvl in a.set_confidence or []:
        target = ents.get(eid) or edges.get(eid)
        if target is None:
            sys.exit(f"error: {eid!r} is neither an entity nor an edge")
        target["confidence"] = lvl
        changes.append({"op": "set-confidence", "id": eid, "value": lvl})
    for eid, ty in a.set_edge_type or []:
        edges[eid]["type"] = ty
        changes.append({"op": "set-edge-type", "id": eid, "value": ty})
    for eid in a.remove_edge:
        spec["edges"] = [e for e in spec["edges"] if e["id"] != eid]
        changes.append({"op": "remove-edge", "id": eid})
    for n in a.note:
        spec.setdefault("notes", []).append(n)

    if not changes and not a.note:
        sys.exit("error: no edit given")

    spec.setdefault("edit_history", []).append({
        "source_spec": str(a.spec), "reason": a.reason, "changes": changes})
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out), "changes": changes}, ensure_ascii=False))

    if a.validate:
        r = subprocess.run([sys.executable, str(HERE / "validate_spec.py"), "--spec", str(out)])
        if r.returncode:
            sys.exit(r.returncode)
    if a.render:
        cmd = [sys.executable, str(HERE / "render_pathway.py"), "--spec", str(out), "--out-dir", a.out_dir or str(out.parent)]
        if a.name:
            cmd += ["--name", a.name]
        sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()
