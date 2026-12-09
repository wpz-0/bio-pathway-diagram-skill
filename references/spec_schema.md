# Mechanism spec schema (v1.0.0)

The spec is the editable source of truth. `scripts/validate_spec.py` checks it; `scripts/render_pathway.py`
draws it. Paths below are relative to the JSON root.

## Top level

| Field | Type | Required | Meaning |
|-|-|-|-|
| `case_id` | string | yes | Case identifier, copied into `result.json` and used as the output file base name. |
| `title` | string | yes | Figure title (what the diagram claims to show). |
| `subtitle` | string | no | Second title line (case id, panel label, example marker). |
| `language` | `"en"` \| `"zh"` | no | Legend and compartment labels. Default `"en"`. |
| `compartment_order` | string[] | no | Top-to-bottom band order. Default `["extracellular","membrane","cytosol","nucleus"]`. Known ids: `extracellular, membrane, cytosol, nucleus, mitochondrion, endosome, other`. |
| `entities` | entity[] | yes | Nodes. Non-empty. |
| `edges` | edge[] | yes | Directed interactions. May be empty (validator warns). |
| `encodings` | object | no | `color`, `linewidth`, `size` encodings (see below). Only for data the material provides. |
| `legend_notes` | string[] | no | Extra legend lines (e.g. meaning of `?`). |
| `legend` | list | no | Optional explicit legend items; the validator checks them against what is drawn. Normally omitted: the legend is generated. |
| `uncertainty` | string[] | recommended | What is unresolved, hedged or contradictory. Required when `unknown` edges exist. |
| `notes` | string[] | no | Free notes kept with the spec. |

## entity

| Field | Type | Required | Meaning |
|-|-|-|-|
| `id` | string | yes | Unique id (ASCII, used as SVG group id `node-<id>`). |
| `label` | string | yes | Name as written in the material. Genes italic via `type: gene`. |
| `type` | `protein` \| `gene` \| `complex` \| `ligand` \| `receptor` \| `cell` \| `process` | yes | Drives shape, colour and legend. `receptor` must be in `compartment: membrane`. |
| `compartment` | string | yes | One of the known compartment ids; must be in `compartment_order`. |
| `source` | `{ "ref": string, "quote": string }` | yes | `ref` = locator (`file#paragraph/sentence/figure`), `quote` = verbatim sentence. |
| `confidence` | `high` \| `medium` \| `low` | no | Evidence strength for the entity. Default `medium`. |
| `data` | object | no | Numeric values from the material, e.g. `{"fold_change": 1.6, "padj": 0.002}`. `null` means "not measured" (validator warns). |
| `annotation` | string | no | Short text drawn under the label (e.g. a value). Must come from the material. |

## edge

| Field | Type | Required | Meaning |
|-|-|-|-|
| `id` | string | yes | Unique id (SVG group id `edge-<id>`). |
| `from` / `to` | string | yes | Entity ids. `from` is the actor, `to` the target. No self loops. |
| `type` | canonical type | yes | `binds, activates, inhibits, phosphorylates, ubiquitinates, recruits, translocates, converts, regulates_expression, unknown`. See `interaction_lexicon.json`. |
| `source` | `{ "ref": string, "quote": string }` | yes | Mandatory for traceability. |
| `confidence` | `high` \| `medium` \| `low` | no | `high` = stated and tested; `medium` = stated, not tested; `low` = inferred or hedged. `unknown` edges must be `low`. |
| `label` | string | no | Short qualifier drawn on the edge (e.g. `GDP->GTP`, `feedback?`). Keep <= 20 chars. |

## encodings

```json
"encodings": {
  "color":     {"field": "fold_change", "scale": "diverging", "min": -2, "max": 2, "legend": "log2 fold change (RNA-seq, Fig 2c)"},
  "linewidth": {"field": "confidence",   "map": {"high": 2.2, "medium": 1.4, "low": 1.0}, "legend": "node border width = evidence confidence"},
  "size":      {"field": "abundance",    "min_scale": 0.8, "max_scale": 1.4, "legend": "node size = protein abundance"}
}
```

- `scale`: `diverging` (blue - white - red, needs `min`/`max`), `sequential` (light - dark blue, needs `min`/`max`), `categorical` (optional `palette`).
- Values are read from `entity.data[field]`, falling back to a top-level entity field of the same name (so `confidence` can be encoded without duplicating it in `data`).
- Values outside `min`/`max` are clamped for colour only; the original value stays in the spec.
- A `legend` string is mandatory for every encoding.

## Validation codes

Errors: `SPEC_NOT_OBJECT, MISSING_FIELD, ENTITIES_EMPTY, EDGES_NOT_LIST, ENTITY_NOT_OBJECT, ENTITY_FIELD,
DUPLICATE_ENTITY_ID, BAD_ENTITY_TYPE, BAD_COMPARTMENT, COMPARTMENT_NOT_IN_ORDER, ENTITY_NO_SOURCE,
MEMBRANE_ENTITY_MISPLACED, EMPTY_LABEL, ENTITY_DATA_TYPE, EDGE_NOT_OBJECT, EDGE_FIELD, DUPLICATE_EDGE_ID,
EDGE_DANGLING, EDGE_SELF_LOOP, BAD_EDGE_TYPE, EDGE_NO_DIRECTION, EDGE_NO_SOURCE, LEGEND_NODE_TYPE,
LEGEND_EDGE_TYPE, ENCODING_NO_FIELD, ENCODING_DATA_ABSENT, ENCODING_RANGE`.

Warnings: `UNKNOWN_NOT_LOW, LABEL_UNKNOWN_TYPE_MISMATCH, DUPLICATE_EDGE, LEGEND_MISSING_EDGE,
LEGEND_MISSING_NODE, LEGEND_UNUSED_ITEM, ENCODING_DATA_MISSING, ENCODING_NO_LEGEND, ENCODING_NO_MAP,
ENCODING_NO_SCALE_RANGE, DATA_NULL, TOO_MANY_ENTITIES, TOO_MANY_EDGES, NO_EDGES, DISCONNECTED_ENTITIES,
GENE_PROTEIN_SAME_LABEL, UNCERTAINTY_UNDECLARED`.

Layout warnings (in `export_checks.json`): `NO_CJK_FONT` (Chinese text drawn without a CJK font),
`colour mapping failed for <id>` (bad data value for the colour scale).
