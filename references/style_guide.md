# Style guide: mechanism spec, naming, layout, legend, outputs

Reference for `scripts/draw.py`. The renderer is tolerant: missing fields get defaults and synonyms are mapped.
The rules below say what the defaults are and what a careful spec should contain.

## 1. Spec fields

| Field | Required | Meaning |
|-|-|-|
| `case_id` | yes | the case identifier from `case.json` |
| `title`, `subtitle` | no | title line and grey subtitle |
| `language` | no | `"en"` (default) or `"zh"` for legend and compartment labels |
| `entities` | yes | list of nodes, see below |
| `edges` | no | list of interactions, see below |
| `compartment_order` | no | top-to-bottom band order; default `extracellular, membrane, cytosol, nucleus, mitochondrion, endosome, other` (only bands in use are drawn) |
| `encodings` | no | `color`, `linewidth` (see section 5) |
| `legend_notes` | no | extra legend lines |
| `uncertainty`, `material_missing` | no | strings listed in `result.json` |

Entity: `label` (or `name`), `type` (or `kind`, `role`), `compartment` (or `location`), `quote` or
`source: {ref, quote}`, optional `id`, `confidence`, `data`, `annotation`, `state`, `modification`.
Defaults: `id` = label made filename-safe, `type` = `protein`, `compartment` = `cytosol`.

Edge: `from` (or `source`, `subject`), `to` (or `target`), `type` (or `relation`, `kind`), `quote` or
`source: {ref, quote}`, optional `id`, `label`, `confidence`. Defaults: `type` = `unknown`,
`confidence` = `medium` (`low` for `unknown`). Edges whose endpoints are not defined entities are dropped
and reported.

## 2. Naming

- Use the name exactly as the material uses it. Do not expand abbreviations the material does not expand.
- Gene: italic, `type: gene`. Protein: upright, `type: protein`. The same symbol (e.g. FOS) may be used for
  both only with distinct types.
- Complex: list the members (`GRB2-SOS complex`), `type: complex`.
- Receptor, channel, transporter: `type: receptor`; the renderer places it in the membrane band.
- Ligand, cytokine, growth factor: `type: ligand`. Metabolite, drug, small molecule: `type: molecule`.
- Cell type: `type: cell`. Process (apoptosis, proliferation): `type: process`.
- Species prefix (`h`, `m`, `r`) is kept when the material mixes species.

## 3. Entity types and shapes

| `type` | Shape | Fill / border |
|-|-|-|
| `protein` | rounded rectangle | light blue / blue |
| `gene` | rectangle, italic label | light yellow / ochre |
| `complex` | stadium | light purple / purple |
| `receptor` | rounded rectangle drawn across the membrane bilayer | light green / green |
| `ligand`, `molecule` | ellipse | light orange / orange |
| `cell` | large rectangle | white / grey |
| `process` | hexagon | grey / dark grey |
| `other` | rounded rectangle | white / grey |

## 4. Edge types

| `type` | Line | Head | Badge |
|-|-|-|-|
| `activates` | solid | filled arrow | |
| `inhibits` | solid | T-bar | |
| `binds` | solid | none | |
| `phosphorylates` | solid | filled arrow | `P` |
| `ubiquitinates` | solid | filled arrow | `Ub` |
| `recruits` | dashed | filled arrow | |
| `translocates` | thick solid | filled arrow | |
| `converts` | dotted | filled arrow | `label` holds the change |
| `regulates_expression` | solid | filled arrow | |
| `unknown` | grey dashed | hollow arrow | `?` |

Verbs are mapped with `references/interaction_lexicon.json`; unknown verbs become `unknown`. A relation whose
text or label contains a hedge (may, might, possibly, proposed, unclear, 可能, 推测, 有待验证) is drawn as
`unknown` with confidence `low`.

## 5. Layout and data encoding

- Columns follow the longest path from the upstream nodes; a node in a later column is downstream of the
  nodes that point to it. Feedback edges (back edges of the graph) are routed below the bands so they cross
  no node; they carry `data-feedback="true"`.
- Bands are compartments. Nodes of one column inside a band are stacked vertically.
- Edges leave the right side of the source and enter the left side of the target; long edges that skip
  columns use a free horizontal lane.
- `encodings.color`: `{ "field": "<key in entity.data>", "scale": "diverging"|"sequential",
  "min": ..., "max": ..., "legend": "<text with units and source>" }`. With a diverging scale the range is
  symmetric around zero; blue is low, white is zero, red is high. A node without the value keeps its type
  colour.
- `encodings.linewidth`: `{ "field": "confidence", "map": {"high": 2.2, "medium": 1.4, "low": 1.0},
  "legend": "..." }`.
- The legend is generated after layout from the node and edge types actually drawn plus the encodings in
  use. `legend_notes` add free text.

## 6. Output files and result.json

`draw.py` writes `<case_id>.svg`, `.png`, `.pdf`, `mechanism_spec.json`, `entities.json`, `edges.json`,
`validation.json` (dropped edges, automatic fixes, warnings), `export_checks.json` (sizes, dpi, font family,
counts) and `change_log.md`.

`result.json`:

```json
{"case_id": "...", "status": "complete | partial",
 "outputs": {"svg": "...", "png": "...", "pdf": "...", "spec": "...", "entities": "...", "edges": "...",
             "validation": "...", "export_checks": "...", "change_log": "..."},
 "counts": {"entities": 0, "edges": 0, "compartments": 0, "legend_entries": 0},
 "legend": [{"kind": "node_type | edge_type | color_scale | linewidth | note", "label": "..."}],
 "data_encodings": {}, "sources": [{"id": "...", "ref": "...", "quote": "..."}],
 "validation": {"errors": 0, "warnings": 0, "fixes": [], "report": "validation.json"},
 "export_checks": {"report": "export_checks.json", "dpi": 200, "files": {}},
 "uncertainty": [], "material_missing": [], "export_failures": [],
 "output_contract": { "<every field of case.json output_contract>": "..." },
 "output_contract_unfilled": [], "change_log": [],
 "human_confirmation": {"required": true, "confirmed": false}}
```

`status` is `complete` when no edge was dropped and PNG/PDF were exported, otherwise `partial` with the
reason in `export_failures`, `uncertainty` or `material_missing`. Fields of `output_contract` that the script
cannot derive are `null` and listed in `output_contract_unfilled`; fill them from the material.
