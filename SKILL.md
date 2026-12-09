---
name: bio-pathway-diagram
description: Turn a biological mechanism or pathway description (text, case.json, paper material) into a traceable, editable mechanism/pathway diagram: extracts entities and interactions with source quotes, maps verbs to semantic arrow types, lays nodes out by compartment and signal direction, auto-generates a legend consistent with the canvas, and exports layered SVG plus real PNG/PDF. Use when the task is to draw, edit or validate a biological mechanism diagram, signalling pathway, regulatory network, flow diagram of molecular interactions, or when a case asks for figure source plus exported image.
---

# Bio-pathway-diagram Skill (v1.0.0)

A mechanism diagram is a set of claims, not decoration. This skill turns mechanism material into a
diagram where every node and every arrow can be traced back to a sentence in the material, where arrow
style encodes interaction type, where position encodes compartment and direction, and where the legend
is generated from the same style tokens used to draw. The deliverable is always an **editable layered SVG**
plus **real rendered PNG and PDF**, a machine-readable **mechanism spec** (the source of truth), a
**validation report**, and **result.json**.

## 0. Runtime contract (Harbor / Playground)

| Item | Value |
|-|-|
| Input | `/input/case.json` and `task.md` next to it (plus any material files referenced by them, e.g. PDF) |
| Work dir | `/app/work` |
| Output dir | `/app/output` (must contain `result.json` with `case_id` and all output_contract fields) |
| Skill dir | this directory; scripts live in `scripts/`, rules and tokens in `references/` |
| Budget | 64 model requests, 900 s, 16 384 tokens per response. **Save a partial result.json within the first third of the budget, then improve.** |
| Dependencies | Python 3.8+ (standard library) for SVG; `matplotlib` for PNG/PDF. If matplotlib is missing, still deliver the SVG and report the limitation honestly. |
| File limits | Skill resources: <= 50 UTF-8 text files, <= 500 KB each, <= 2 MB total |

Do not fabricate data, sources or software state. If something cannot be determined, say so in
`result.json` (`status`, `uncertainty`, `material_missing`) instead of guessing.

## 1. Procedure (run in this order)

### Step 0 - Read the real inputs, do not rely on labels
```bash
mkdir -p /app/work /app/output
cat /input/case.json          # task text, material paths, output_contract, constraints
cat /input/task.md 2>/dev/null || cat task.md
```
Read every referenced material file (PDF -> pdf text/render/ocr tools; tables -> the actual file).
Note the `output_contract` field names required by the case; they must appear in `result.json`.

### Step 1 - Extract entities and interactions with evidence
Read the material sentence by sentence and build two lists. For each item record a verbatim quote and
a locator (`material file#paragraph/sentence/figure`).

Entities (one per distinct biological object):
- `type`: `protein` | `gene` | `complex` | `ligand` | `receptor` | `cell` | `process`
- `compartment`: `extracellular` | `membrane` | `cytosol` | `nucleus` | `mitochondrion` | `endosome` | `other`
- `label`: use the name exactly as the material uses it. Gene symbols italic (`type: gene`), proteins upright
  (`type: protein`). Same symbol for gene and protein is allowed only when the type disambiguates it
  (e.g. *FOS* gene vs FOS protein). Complexes get the full member list (`GRB2-SOS complex`).
- `source`: `{ "ref": "<locator>", "quote": "<verbatim sentence>" }`
- optional `data`: numeric values from the material (`fold_change`, `pvalue`, `confidence`, ...),
  optional `annotation` (short text drawn under the name, must be a value from the material).
- optional `confidence`: `high` | `medium` | `low` (how directly the material supports the entity).

Edges (one per stated interaction, directed from actor to target):
- `type` must be one of the canonical types in `references/interaction_lexicon.json`:
  `binds` (no arrowhead), `activates` (arrow), `inhibits` (T-bar), `phosphorylates` (arrow + P badge),
  `ubiquitinates` (arrow + Ub badge), `recruits` (dashed arrow), `translocates` (thick arrow),
  `converts` (dotted arrow, use `label` for the conversion, e.g. `GDP->GTP`),
  `regulates_expression` (TF -> gene), `unknown` (grey dashed hollow arrow + `?`).
- Map the verb with the lexicon. If the verb is hedged ("may", "might", "is thought to", "possible",
  可能/推测/有待验证) or the direction is not stated, use `unknown`, `confidence: low`, and add an entry
  to `uncertainty`. Never upgrade a hedge to `activates`.
- `source`: `{ "ref": ..., "quote": ... }` is mandatory for every edge.
- `confidence`: `high` (directly stated and tested in the material), `medium` (stated, not tested),
  `low` (inferred, hedged or from a different context).
- optional `label` for conversions or short qualifiers (keep <= 20 characters).

Data encodings (only when the material provides data and the case asks for them):
- `encodings.color`: `{ "field": "<data key>", "scale": "diverging"|"sequential"|"categorical",
  "min": ..., "max": ..., "legend": "<what the colour means, with units and source>" }`
- `encodings.linewidth`: `{ "field": "confidence", "map": {"high": 2.2, "medium": 1.4, "low": 1.0}, "legend": ... }`
- `encodings.size`: `{ "field": ..., "min_scale": 0.8, "max_scale": 1.4, "legend": ... }`
Every encoding must have a `legend` string; the renderer draws exactly what is encoded, nothing else.

Layout hints:
- `compartment_order`: top-to-bottom band order. Default
  `["extracellular", "membrane", "cytosol", "nucleus"]`. Add `mitochondrion`, `endosome` when used.
- Ranks (left-to-right) are computed automatically from the directed edges; a receptor is forced into the
  `membrane` band. Nodes in one band with the same rank stack vertically.
- `language`: `"en"` or `"zh"` (legend and compartment labels).
- `legend_notes`: short strings for anything the legend must state (e.g. "? = unconfirmed").

### Step 2 - Write the mechanism spec
Write `/app/work/<case_id>.spec.json` following `references/spec_schema.md`. Keep the example in
`examples/minimal_case/example_spec.json` as the shape reference (it is an example, not an answer).

### Step 3 - Validate before drawing
```bash
python <skill_dir>/scripts/validate_spec.py --spec /app/work/<case_id>.spec.json --json > /app/work/validation.json
```
Fix every `errors` item; address `warnings` or explain them in `result.json`.
Frequent fixes: receptor not in `membrane`; edge without quote; verb mapped to a non-canonical type
(`promotes` -> `activates`, `blocks` -> `inhibits`); `unknown` edge with confidence other than `low`;
entity with no data for an encoded field (add the data or drop the encoding).

### Step 4 - Render SVG, PNG and PDF from one layout
```bash
python <skill_dir>/scripts/render_pathway.py --spec /app/work/<case_id>.spec.json \
    --out-dir /app/output --name <case_id> --png --pdf --dpi 200
```
Outputs: `<case_id>.svg` (layered: `title`, `compartments`, `edges`, `nodes`, `legend`; every node and
edge group carries `data-*` attributes with type, compartment, source ref and confidence),
`<case_id>.png`, `<case_id>.pdf`, `export_checks.json` (sizes, dpi, fonts, svg structure).

### Step 5 - Look at the picture and check it
Open the PNG with the image viewer tool and check against the material:
1. Every entity in the spec is on the canvas, with the right shape (gene italic rectangle, receptor across
   the membrane band, complex stadium) and in the right band.
2. Every edge has the right head (arrow / T-bar / none / dashed / P or Ub badge) and the arrow points
   from actor to target; no edge crosses through an unrelated node (long skips and feedback are routed
   below the band or along the left channel).
3. Legend lists every node type and edge type that is drawn, and nothing else; the colour bar and
   line-width sample match the canvas.
4. Text is readable (no overlapping labels, no missing-glyph boxes). If Chinese glyphs show as boxes,
   either install a CJK font or set `language: "en"` and keep the Chinese material text only in
   `result.json`.
Fix the spec (not the SVG) and re-render. Record each fix in `change_log`.

### Step 6 - Write result.json and the trace files
Write `/app/output/result.json` with the template in `references/output_contract.md`, plus:
- `/app/output/mechanism_spec.json` - the validated spec (source of truth)
- `/app/output/entities.json`, `/app/output/edges.json` - the entity and edge tables with sources
- `/app/output/validation.json` - the validator report
- `/app/output/export_checks.json` - produced by the renderer
- `/app/output/change_log.md` - what was changed between renders and why

### Step 6b - Editing an existing diagram (source-preserving edit)
To change a label, type, compartment, edge type or confidence, edit the spec, not the SVG:
```bash
python <skill_dir>/scripts/edit_spec.py --spec /app/output/mechanism_spec.json --out /app/work/<case_id>.spec.v2.json \
    --set-label EGFR "ERBB1" --reason "material uses ERBB1" --validate --render --out-dir /app/output --name <case_id>
```
Every other node, edge, legend entry and data mapping stays unchanged because they are regenerated from the
same spec and the same style tokens. Append the change to `change_log.md`.

### Step 7 - Save early, improve incrementally
After Step 4 of the first render, write a minimal `result.json` with `status: "partial"` and the files
produced so far. Then refine. Final `status` is `"complete"` only when all checks pass.

## 2. Exception handling

| Situation | What to do |
|-|-|
| Material missing or unreadable | Record `material_missing: [...]` in result.json, set `status: "partial"`, draw only what other inputs support, never invent content. |
| Relation without a stated direction | Draw `unknown` (grey dashed, `?`), `confidence: low`, explain in `uncertainty`. |
| Same label for gene and protein | Create two entities with explicit `type` (italic gene vs upright protein); only if the material mentions both. |
| Material contradicts itself (A activates B in one place, inhibits in another) | Draw the version with stronger evidence, add the conflict to `uncertainty`, keep both quotes in `edges.json`. |
| Data does not match the figure described in the material | Encode the actual numbers from the data file; note the discrepancy in `uncertainty`. |
| CJK font missing (boxes in PNG) | `export_checks.json` records `NO_CJK_FONT`; re-render with `language: "en"` or document the limitation. |
| matplotlib missing / export fails | Deliver the SVG (pure standard library), set `status: "partial"`, list the failed export in `export_failures`. |
| Too many elements (> 40 entities or > 70 edges) | Validator warns; split into panels by compartment or process, or focus on the mechanism the case asks for and list omitted items in `omitted`. |
| Crowded layout, overlapping labels | Shorten labels, drop non-essential `annotation` text, or split into panels by compartment or process. Do not change the shared style tokens for a single case. |

## 3. Output contract (result.json)

```json
{
  "case_id": "...",
  "status": "complete | partial | failed",
  "input": {"case_json": "/input/case.json", "task_md": "...", "material_files": ["..."]},
  "outputs": {"svg": "...", "png": "...", "pdf": "...", "mechanism_spec": "...", "entities": "...", "edges": "..."},
  "counts": {"entities": 0, "edges": 0, "compartments": 0, "legend_entries": 0},
  "legend": [{"kind": "node_type|edge_type|color_scale|linewidth|size", "label": "..."}],
  "data_encodings": {},
  "sources": [{"id": "...", "ref": "...", "quote": "..."}],
  "validation": {"errors": 0, "warnings": 0, "report": "validation.json"},
  "export_checks": {"png_pixels": [0, 0], "dpi": 200, "pdf_vector": true, "fonts": "...", "report": "export_checks.json"},
  "uncertainty": ["..."],
  "material_missing": [],
  "change_log": ["..."],
  "human_confirmation": {"required": true, "confirmed": false, "note": "..."}
}
```
Also copy every field named in the case's `output_contract` verbatim.

## 4. Hard rules

- Every entity and edge has a verbatim quote and a locator. No quote, no drawing.
- Genes italic, proteins upright, receptors in the membrane band, nothing else in the membrane band.
- Arrow style is decided by the lexicon, never by aesthetics; hedges become `unknown`.
- The legend is generated from the style tokens; never hand-write a legend entry that is not drawn.
- Editable source first: the SVG keeps layers and ids; the PNG/PDF are renders of the same layout.
- Never fabricate data, sources, scores or software state; say what is missing.

## 5. Minimal invocation example

```bash
python scripts/validate_spec.py --spec examples/minimal_case/example_spec.json
python scripts/render_pathway.py --spec examples/minimal_case/example_spec.json \
    --out-dir examples/minimal_case/example_output --png --pdf
```
`examples/minimal_case/example_output/` holds the illustrative SVG/PNG/PDF produced from the example
spec (marked as an example; it is not a result for any official case).
