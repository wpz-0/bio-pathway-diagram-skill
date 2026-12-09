# Output contract and result.json template

The renderer writes `<case_id>.svg`, `<case_id>.png`, `<case_id>.pdf` and `export_checks.json`.
The agent writes `result.json`, `mechanism_spec.json`, `entities.json`, `edges.json`, `validation.json`
and `change_log.md` in the same output directory.

## result.json template

```json
{
  "case_id": "REPLACE_WITH_CASE_ID",
  "status": "complete",
  "input": {
    "case_json": "/input/case.json",
    "task_md": "/input/task.md",
    "material_files": ["list every material file actually read"]
  },
  "outputs": {
    "svg": "<case_id>.svg",
    "png": "<case_id>.png",
    "pdf": "<case_id>.pdf",
    "mechanism_spec": "mechanism_spec.json",
    "entities": "entities.json",
    "edges": "edges.json",
    "validation": "validation.json",
    "export_checks": "export_checks.json",
    "change_log": "change_log.md"
  },
  "counts": {"entities": 0, "edges": 0, "compartments": 0, "legend_entries": 0},
  "legend": [{"kind": "node_type", "label": "Protein"}],
  "data_encodings": {},
  "sources": [{"id": "entity or edge id", "ref": "material#locator", "quote": "verbatim sentence"}],
  "validation": {"errors": 0, "warnings": 0, "report": "validation.json", "warnings_list": ["code: message"]},
  "export_checks": {
    "png_pixels": [0, 0],
    "dpi": 200,
    "pdf_vector": true,
    "fonts": "font family used by the raster render",
    "svg_groups": ["title", "compartments", "edges", "nodes", "legend"],
    "report": "export_checks.json"
  },
  "uncertainty": ["what is hedged, inferred, contradictory or unknown"],
  "material_missing": ["material files that were referenced but could not be read"],
  "export_failures": ["exports that could not be produced and why"],
  "change_log": ["v1: first render", "v2: moved receptor to membrane band after validator error ..."],
  "human_confirmation": {
    "required": true,
    "confirmed": false,
    "note": "Scientific judgement by a domain expert is still required before publication."
  }
}
```

`status` values:
- `complete`: all steps ran, validation has 0 errors, SVG/PNG/PDF exist, every entity and edge has a quote.
- `partial`: at least one step is incomplete (missing material, failed export, unresolved warnings). List the limits in `uncertainty`, `material_missing`, `export_failures`.
- `failed`: no diagram could be produced; explain why.

If the case's `output_contract` names additional fields, copy them verbatim into `result.json`.

## entities.json / edges.json

```json
[{"id": "EGFR", "label": "EGFR", "type": "receptor", "compartment": "membrane",
  "confidence": "high", "data": {"fold_change": 1.6},
  "source": {"ref": "material.txt#s1", "quote": "EGF binds the extracellular domain of EGFR."}}]
```
```json
[{"id": "e1", "from": "EGF", "to": "EGFR", "type": "binds", "confidence": "high",
  "source": {"ref": "material.txt#s1", "quote": "EGF binds the extracellular domain of EGFR."}}]
```

## change_log.md

One line per change: version, what changed, why (validator code, visual check, material re-read), and the
file touched. Example: `v2 - moved EGFR to compartment 'membrane' - MEMBRANE_ENTITY_MISPLACED - mechanism_spec.json`.

## export_checks.json (written by the renderer)

```json
{"skill_version": "1.0.0", "canvas_px": [1600, 900], "dpi": 200,
 "files": {"svg": {"bytes": 18000, "xml_valid": true, "edge_groups": 10, "node_groups": 10},
           "png": {"bytes": 230000, "pixels": [3200, 1800], "dpi": 200, "font_family": "Arial"},
           "pdf": {"bytes": 43000, "vector": true}},
 "layout_warnings": [], "counts": {"entities": 10, "edges": 10, "compartments": 4, "legend_entries": 16},
 "edge_types_used": ["activates"], "node_types_used": ["protein"]}
```
