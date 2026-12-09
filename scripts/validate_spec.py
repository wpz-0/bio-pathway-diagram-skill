#!/usr/bin/env python3
"""
validate_spec.py - check a mechanism spec BEFORE rendering.

Checks (errors block rendering, warnings are reported in result.json):
  schema / ids / references / sources / edge types / direction / compartments /
  membrane placement / duplicates / legend consistency / data encoding / crowding.

Usage:
  python validate_spec.py --spec spec.json [--json]
Exit code 0 = no errors, 1 = errors.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "references"

REQUIRED_ENTITY = {"id": str, "label": str, "type": str, "compartment": str}
REQUIRED_EDGE = {"id": str, "from": str, "to": str, "type": str}
MAX_ENTITIES_WARN = 40
MAX_EDGES_WARN = 70


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def validate(spec, lexicon, tokens):
    errors, warnings = [], []

    def err(code, msg):
        errors.append({"code": code, "message": msg})

    def warn(code, msg):
        warnings.append({"code": code, "message": msg})

    # --- schema ---------------------------------------------------------------
    if not isinstance(spec, dict):
        err("SPEC_NOT_OBJECT", "spec must be a JSON object")
        return errors, warnings
    for key in ("case_id", "entities", "edges"):
        if key not in spec:
            err("MISSING_FIELD", f"top-level field '{key}' is required")
    if errors:
        return errors, warnings

    entities = spec["entities"]
    edges = spec["edges"]
    if not isinstance(entities, list) or not entities:
        err("ENTITIES_EMPTY", "entities must be a non-empty list")
    if not isinstance(edges, list):
        err("EDGES_NOT_LIST", "edges must be a list (may be empty)")

    types_ok = set(lexicon["entity_types"])
    comp_tokens = tokens["compartments"]
    order = spec.get("compartment_order") or ["extracellular", "membrane", "cytosol", "nucleus"]
    for c in order:
        if c not in comp_tokens:
            err("BAD_COMPARTMENT_ORDER", f"compartment_order item {c!r} is not a known compartment")

    ids = set()
    for i, e in enumerate(entities if isinstance(entities, list) else []):
        if not isinstance(e, dict):
            err("ENTITY_NOT_OBJECT", f"entities[{i}] is not an object")
            continue
        for k, typ in REQUIRED_ENTITY.items():
            if k not in e or not isinstance(e[k], typ) or not str(e[k]).strip():
                err("ENTITY_FIELD", f"entities[{i}] missing/invalid '{k}'")
        eid = e.get("id")
        if eid in ids:
            err("DUPLICATE_ENTITY_ID", f"duplicate entity id {eid!r}")
        ids.add(eid)
        if e.get("type") not in types_ok:
            err("BAD_ENTITY_TYPE", f"entity {eid!r}: type {e.get('type')!r} not in {sorted(types_ok)}")
        comp = e.get("compartment")
        if comp not in comp_tokens:
            err("BAD_COMPARTMENT", f"entity {eid!r}: compartment {comp!r} is not known")
        elif comp not in order:
            err("COMPARTMENT_NOT_IN_ORDER", f"entity {eid!r}: compartment {comp!r} missing from compartment_order")
        src = e.get("source")
        if not isinstance(src, dict) or not src.get("ref") or not src.get("quote"):
            err("ENTITY_NO_SOURCE", f"entity {eid!r}: source.ref and source.quote are required for traceability")
        if e.get("type") in lexicon.get("membrane_bound_types", []) and comp != "membrane":
            errors.append({"code": "MEMBRANE_ENTITY_MISPLACED",
                           "message": f"entity {eid!r} is {e.get('type')} but placed in {comp!r}; it must sit in the 'membrane' band"})
        # gene vs protein naming
        label = str(e.get("label", ""))
        if not label.strip():
            err("EMPTY_LABEL", f"entity {eid!r} has empty label")
        d = e.get("data") or {}
        if not isinstance(d, dict):
            err("ENTITY_DATA_TYPE", f"entity {eid!r}: data must be an object")

    # --- edges ----------------------------------------------------------------
    edge_types = set(lexicon["types"])
    seen = set()
    for i, ed in enumerate(edges if isinstance(edges, list) else []):
        if not isinstance(ed, dict):
            err("EDGE_NOT_OBJECT", f"edges[{i}] is not an object")
            continue
        for k, typ in REQUIRED_EDGE.items():
            if k not in ed or not isinstance(ed[k], typ) or not str(ed[k]).strip():
                err("EDGE_FIELD", f"edges[{i}] missing/invalid '{k}'")
        eid = ed.get("id")
        if eid in seen:
            err("DUPLICATE_EDGE_ID", f"duplicate edge id {eid!r}")
        seen.add(eid)
        for end in ("from", "to"):
            if ed.get(end) not in ids and ed.get(end) is not None:
                err("EDGE_DANGLING", f"edge {eid!r}: {end}={ed.get(end)!r} is not a defined entity")
        if ed.get("from") == ed.get("to"):
            err("EDGE_SELF_LOOP", f"edge {eid!r} connects an entity to itself")
        et = ed.get("type")
        if et not in edge_types:
            err("BAD_EDGE_TYPE", f"edge {eid!r}: type {et!r} not in canonical types {sorted(edge_types)}")
        elif lexicon["types"][et].get("requires_direction") and not (ed.get("from") and ed.get("to")):
            err("EDGE_NO_DIRECTION", f"edge {eid!r}: type {et!r} needs an explicit direction (from -> to)")
        src = ed.get("source")
        if not isinstance(src, dict) or not src.get("ref") or not src.get("quote"):
            err("EDGE_NO_SOURCE", f"edge {eid!r}: source.ref and source.quote are required")
        if et == "unknown" and ed.get("confidence", "low") != "low":
            warn("UNKNOWN_NOT_LOW", f"edge {eid!r} is 'unknown' but confidence is {ed.get('confidence')!r}; unknown edges should carry confidence 'low'")
        if et != "unknown" and "unknown" in str(ed.get("label", "")).lower():
            warn("LABEL_UNKNOWN_TYPE_MISMATCH", f"edge {eid!r} label mentions unknown but type is {et!r}")
    # duplicate same from/to/type
    cnt = {}
    for ed in edges:
        k = (ed.get("from"), ed.get("to"), ed.get("type"))
        cnt[k] = cnt.get(k, 0) + 1
    for k, v in cnt.items():
        if v > 1:
            warn("DUPLICATE_EDGE", f"{v} edges with identical from/to/type {k}; merge them or give distinct labels")

    # --- legend consistency ---------------------------------------------------
    used_node_types = {e.get("type") for e in entities if isinstance(e, dict)}
    used_edge_types = {ed.get("type") for ed in edges if isinstance(ed, dict)}
    for ty in used_node_types:
        if ty not in tokens["types"]:
            err("LEGEND_NODE_TYPE", f"node type {ty!r} used but has no style token (legend cannot describe it)")
    for ty in used_edge_types:
        if ty not in tokens["edge_styles"]:
            err("LEGEND_EDGE_TYPE", f"edge type {ty!r} used but has no style token (legend cannot describe it)")
    explicit_legend = spec.get("legend")
    if explicit_legend:
        legend_items = explicit_legend if isinstance(explicit_legend, list) else explicit_legend.get("items", [])
        legend_keys = set()
        for it in legend_items:
            if isinstance(it, dict):
                legend_keys.add(it.get("type") or it.get("key"))
            else:
                legend_keys.add(str(it))
        for ty in used_edge_types - legend_keys:
            warn("LEGEND_MISSING_EDGE", f"explicit legend lacks edge type {ty!r} that is drawn on the canvas")
        for ty in used_node_types - legend_keys:
            warn("LEGEND_MISSING_NODE", f"explicit legend lacks node type {ty!r} that is drawn on the canvas")
        for ty in legend_keys - used_edge_types - used_node_types:
            warn("LEGEND_UNUSED_ITEM", f"legend item {ty!r} is not drawn on the canvas")

    # --- data encodings -------------------------------------------------------
    enc = spec.get("encodings") or {}
    for name in ("color", "linewidth", "size"):
        e = enc.get(name)
        if not e:
            continue
        field = e.get("field")
        if not field:
            err("ENCODING_NO_FIELD", f"encodings.{name} needs a 'field'")
            continue
        def has_field(x, field):
            return field in (x.get("data") or {}) or field in x
        missing = [x["id"] for x in entities if not has_field(x, field)]
        if missing and len(missing) < len(entities):
            warn("ENCODING_DATA_MISSING", f"encodings.{name}: field {field!r} missing for entities {missing[:8]} (default style used)")
        elif missing:
            err("ENCODING_DATA_ABSENT", f"encodings.{name}: field {field!r} is missing for every entity; remove the encoding or add the data")
        if name == "color":
            if e.get("scale") == "diverging" and not ("min" in e and "max" in e):
                err("ENCODING_RANGE", "diverging colour scale needs min and max")
            if "legend" not in e:
                warn("ENCODING_NO_LEGEND", "encodings.color has no 'legend' text; readers cannot interpret the colour")
        if name == "linewidth" and not e.get("map"):
            warn("ENCODING_NO_MAP", "encodings.linewidth has no 'map' from value to width")
        if name == "size" and not ("min_scale" in e and "max_scale" in e):
            warn("ENCODING_NO_SCALE_RANGE", "encodings.size should declare min_scale and max_scale")
    for e in entities:
        d = e.get("data") or {}
        if isinstance(d, dict):
            for k, v in d.items():
                if v is None:
                    warn("DATA_NULL", f"entity {e.get('id')!r}: data.{k} is null (treated as 'not measured', not zero)")

    # --- crowding / readability ---------------------------------------------
    if len(entities) > MAX_ENTITIES_WARN:
        warn("TOO_MANY_ENTITIES", f"{len(entities)} entities exceed the readability budget ({MAX_ENTITIES_WARN}); split into panels or a focused sub-mechanism")
    if len(edges) > MAX_EDGES_WARN:
        warn("TOO_MANY_EDGES", f"{len(edges)} edges exceed the readability budget ({MAX_EDGES_WARN})")
    if entities and not edges:
        warn("NO_EDGES", "spec has entities but no edges; the diagram will be a list of boxes")
    # connectedness
    if entities and edges:
        adj = {x["id"]: set() for x in entities}
        for ed in edges:
            if ed.get("from") in adj and ed.get("to") in adj:
                adj[ed["from"]].add(ed["to"])
                adj[ed["to"]].add(ed["from"])
        seen, stack = set(), [entities[0]["id"]]
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u)
            stack.extend(adj[u] - seen)
        isolated = [x["id"] for x in entities if x["id"] not in seen]
        if isolated:
            warn("DISCONNECTED_ENTITIES", f"entities not connected to the main diagram: {isolated[:10]}")
    # ambiguity between gene and protein with the same label
    by_label = {}
    for x in entities:
        by_label.setdefault(str(x.get("label")).lower(), []).append(x.get("type"))
    for lab, tys in by_label.items():
        if len(set(tys)) > 1 and {"gene", "protein"} <= set(tys):
            warn("GENE_PROTEIN_SAME_LABEL", f"label {lab!r} is used for both a gene and a protein; make sure the entity type is what the material states")
    # uncertainty declared
    if used_edge_types & {"unknown"} and not spec.get("uncertainty"):
        warn("UNCERTAINTY_UNDECLARED", "unknown edges are drawn but spec.uncertainty is empty; state what is unresolved")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    spec = load(a.spec)
    lexicon = load(REF / "interaction_lexicon.json")
    tokens = load(REF / "style_tokens.json")
    errors, warnings = validate(spec, lexicon, tokens)
    report = {"ok": not errors, "spec": a.spec, "errors": errors, "warnings": warnings,
              "counts": {"entities": len(spec.get("entities", [])), "edges": len(spec.get("edges", []))}}
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for e in errors:
            print(f"ERROR [{e['code']}] {e['message']}")
        for w in warnings:
            print(f"WARN  [{w['code']}] {w['message']}")
        print(f"{'PASS' if not errors else 'FAIL'}: {len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
