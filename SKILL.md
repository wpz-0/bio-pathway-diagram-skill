---
name: weekly-skill
description: Draw a biological mechanism or pathway diagram (or edit an existing one, or draw a data chart) from source material such as a paper, a case description or a table. Extracts genes, proteins, complexes, cells and compartments with a source quote each, maps interaction verbs to distinct arrow types (activates, inhibits, binds, phosphorylates, ubiquitinates, recruits, translocates, converts, regulates expression, unknown), lays the pathway out by compartment and signal direction, generates a legend that matches the canvas, and writes an editable layered SVG plus real PNG/PDF, element tables, validation reports and result.json. Use when task is to draw, edit, validate or export a mechanism diagram, signalling pathway, regulatory network or molecular interaction flow diagram, or a chart from data.
---

# Mechanism & pathway diagram Skill (v1.1.0)

A mechanism diagram is a set of claims. Every node and every arrow must trace back to a sentence in the
material; arrow style encodes the interaction type; position encodes compartment and direction; the legend is
generated from what is actually drawn. Deliverable per case: **editable layered SVG**, **real PNG and PDF**,
the **spec** (source of truth), **entity/edge tables with quotes**, **validation and export reports**, and
**result.json**.

## Runtime contract

| Item | Value |
|-|-|
| Input | `/input/case.json` and `task.md` next to it, plus the material files they reference (PDF, tables, existing figures) |
| Work dir | `/app/work` |
| Output dir | `/app/output` (must contain `result.json` with `case_id` and every `output_contract` field) |
| Budget | 64 model requests, 900 s. **Run step 4 once with a small spec first** (about 15 s), then improve. |
| Python | Use `python3`; if it is missing use `python`. `scripts/draw.py` needs only the standard library for SVG; PNG/PDF need `matplotlib`. |

## Procedure

### 1. Read the real inputs
```bash
mkdir -p /app/work /app/output; cat /input/case.json; cat /input/task.md 2>/dev/null || cat task.md
```
Read every referenced material file (PDF with the pdf text/ocr tools, tables as the actual file). Note the
`output_contract` field names: each must appear in `result.json`. Decide the case kind:

- `mechanism`: draw a mechanism/pathway diagram from the material (steps 2-5).
- `chart`: draw a chart from the actual numbers in the material (step 6).
- `edit`: change an existing diagram or spec and keep everything else (step 7).

### 2. Extract entities and relations
Go through the material sentence by sentence and write a small table. One row per biological object and per
stated interaction, each with a short verbatim quote and a locator (`file#paragraph` or `figure`).

| Entity | `type` | `compartment` | Quote |
|-|-|-|-|
| EGFR | receptor | membrane | "EGF binds the extracellular domain of EGFR." |

| From -> To | Verb in the material | `type` | Quote |
|-|-|-|-|
| EGFR -> GRB2-SOS | recruits | `recruits` | "Phosphorylated EGFR recruits the GRB2-SOS complex." |

Naming rules: use the name the material uses. Genes are italic (`type: gene`, e.g. *FOS*), proteins upright
(`type: protein`, e.g. FOS). A complex carries its members (`GRB2-SOS complex`, `type: complex`). A receptor or
channel is a transmembrane `receptor` and sits in the `membrane` band. Keep a species prefix when the material
needs it to avoid confusion (e.g. `hEGFR`, `mEGFR`).

Interaction types (the only ones the renderer draws):

| Verb in the material | `type` | Drawn as |
|-|-|-|
| activates, promotes, induces, upregulates, stimulates, 激活, 促进 | `activates` | solid arrow |
| inhibits, represses, blocks, suppresses, 抑制, 阻断 | `inhibits` | line ending in a T-bar |
| binds, interacts with, forms a complex, 结合, 复合 | `binds` | solid line, no head |
| phosphorylates, 磷酸化 | `phosphorylates` | arrow with a `P` badge |
| ubiquitinates, 泛素化 | `ubiquitinates` | arrow with a `Ub` badge |
| recruits, 招募, 募集 | `recruits` | dashed arrow |
| translocates, transports, moves into, 转运, 易位 | `translocates` | thick arrow |
| converts, catalyzes, cleaves, 转化, 催化 | `converts` | dotted arrow (put the change in `label`, e.g. `GDP->GTP`) |
| drives expression, transcribes, 转录, 调控表达 | `regulates_expression` | arrow (TF -> gene) |
| may, might, possibly, proposed, unclear, 可能, 推测, 有待验证 | `unknown` | grey dashed arrow with `?`, confidence `low` |

If the verb is hedged or the direction is not stated, use `unknown` and say why in `uncertainty`. Never turn a
hedge into `activates`. If the material contradicts itself, draw the better-supported statement, keep both
quotes and record the conflict in `uncertainty`.

### 3. Write the spec
Write `/app/work/<case_id>.spec.json`. Minimal shape (every other field is optional):

```json
{"case_id": "figure03", "title": "Title of the mechanism", "language": "en",
 "entities": [{"label": "EGFR", "type": "receptor", "compartment": "membrane", "quote": "EGF binds EGFR."},
              {"label": "FOS", "type": "gene", "compartment": "nucleus", "quote": "ERK drives FOS expression."}],
 "edges": [{"from": "EGFR", "to": "GRB2", "type": "activates", "quote": "EGFR activates GRB2."}],
 "uncertainty": ["edge X -> Y is proposed but not tested"]}
```

- `label`, `type`, `compartment` and `quote` are the fields that matter. `id` is generated from the label;
  edges refer to entities by `id` or by label.
- Optional: `confidence` (`high` | `medium` | `low`), `data` (numbers from the material), `annotation`
  (short state text drawn under the name, e.g. `pSer473`), `compartment_order`, `legend_notes`.
- Data encoding, only when the material provides the numbers: `"encodings": {"color": {"field": "fold_change",
  "scale": "diverging", "legend": "log2 fold change (table 2)"}, "linewidth": {"field": "confidence",
  "map": {"high": 2.2, "medium": 1.4, "low": 1.0}, "legend": "line width = evidence confidence"}}`. The legend
  text must say what is encoded, with units and source.

The full field reference is in `references/style_guide.md`.

### 4. Draw everything with one command
```bash
python3 /skills/weekly-skill/scripts/draw.py --spec /app/work/<case_id>.spec.json \
    --case-json /input/case.json --out-dir /app/output --note "first render"
```
`draw.py` fills defaults, maps synonyms (`promotes` -> `activates`, `cell membrane` -> `membrane`), moves a
receptor into the membrane band, drops edges whose endpoints do not exist and reports every change in
`validation.json` and in the JSON line it prints (`fixes`, `dropped`, `failures`, `output_contract_unfilled`).
It writes to `/app/output`:

| File | Content |
|-|-|
| `<case_id>.svg` | editable, layered (`title`, `compartments`, `edges`, `nodes`, `legend`); every node and edge has `id`, `data-type`, `data-compartment`, `data-confidence`, `data-source` |
| `<case_id>.png`, `<case_id>.pdf` | real renders of the same layout (200 dpi) |
| `mechanism_spec.json`, `entities.json`, `edges.json` | the spec and the element tables with quotes |
| `validation.json`, `export_checks.json` | what was fixed or dropped; sizes, dpi, fonts, counts |
| `change_log.md` | one line per render with the note you passed |
| `result.json` | status, counts, legend, sources, uncertainty, `output_contract` fields |

### 5. Look at the picture, then fix the spec
Open `<case_id>.png` with the image viewer and check:

1. Every entity is on the canvas with the right shape (gene = italic rectangle, protein = rounded box, complex =
   stadium, ligand = ellipse, receptor across the membrane) and in the right band.
2. Every edge has the right head (arrow, T-bar, none, dashed, P/Ub badge) and points from actor to target.
3. The legend lists exactly the node and edge types that are drawn, and the colour bar matches the fills.
4. Labels are readable (no overlapping text, no missing-glyph boxes).

If something is wrong, change the spec (never the SVG) and run step 4 again with a new `--note`. Fill the
fields listed in `output_contract_unfilled` from the material. `status` is `complete` only when nothing was
dropped and PNG/PDF were exported; otherwise keep `partial` and explain in `export_failures` or `uncertainty`.

### 6. Chart from the actual data
Use the numbers from the material, never from a figure description or from memory:

```json
{"case_id": "chart1", "title": "Dose response", "chart_type": "grouped_bar", "x_label": "Dose (nM)",
 "y_label": "Viability (%)", "x_categories": ["0", "1", "10", "100"],
 "series": [{"label": "WT", "x": [0, 1, 10, 100], "y": [100, 82, 55, 21]}],
 "errors": {"WT": [3, 4, 5, 3]}, "source": "table S2, <material file>"}
```
```bash
python3 /skills/weekly-skill/scripts/draw.py --spec /app/work/<case_id>.chart.json --case-json /input/case.json --out-dir /app/output --name <case_id>
```
The legend is generated from the series that are drawn; the SVG has one `<g id="series-...">` per series.
If the numbers were read from an image, record that in `result.json` -> `uncertainty`.

### 7. Editing an existing diagram (source-preserving)
If the case provides its own editable source (`.svg`, `.drawio`), edit that file so that ids, layers, positions
and every element the request does not mention stay unchanged:

```bash
python3 /skills/weekly-skill/scripts/draw.py --edit-source /input/figure.svg --out-dir /app/output \
    --replace "old label" "new label"
```
Only the matched `<text>` (SVG) or `value=` (draw.io) labels change; `edit_report.json` lists how many matches
each replacement had. If something matched nothing, re-read the request; do not replace a near match silently.
Export the edited source to PNG/PDF with an available converter (Inkscape, rsvg-convert, cairosvg); if none is
available, deliver the edited source and state it in `export_failures`. Keep the original file untouched.

If the case has no editable source but a spec from this skill, change the spec and run step 4 again.

### 8. If the scripts cannot run
Still deliver: write the SVG by hand with the five groups `title`, `compartments`, `edges`, `nodes`, `legend`,
ids `node-<id>` / `edge-<id>`, the shapes and heads from the tables above, a legend that lists only what is
drawn, `entities.json`, `edges.json` with quotes, and `result.json` with `status: "partial"` and the reason.

## Hard rules

- No quote, no drawing. Numbers on the figure come from the material and are listed with their source.
- Genes italic, proteins upright, receptors in the membrane band and nowhere else.
- Arrow style follows the interaction table, not aesthetics. Hedged relations are `unknown`.
- The legend is generated from the canvas; never list an entry that is not drawn.
- Editable source first; PNG and PDF are renders of the same layout. An edit changes only what it names.
- Never invent data, sources, scores or software state. Missing material, undecidable relations and failed
  exports are reported separately in `result.json`.

## Exception handling

| Situation | Action |
|-|-|
| Material missing or unreadable | List it in `material_missing`, draw only what the remaining inputs support, status `partial`. |
| Same symbol for gene and protein | Two entities with explicit `type` (italic gene, upright protein), only if the material mentions both. |
| Contradictory statements | Draw the better-supported one, keep both quotes, record the conflict in `uncertainty`. |
| Too many elements (more than about 40 entities or 70 edges) | Split into panels by compartment or process, or draw the mechanism the case asks for and list what was omitted. |
| Overlapping labels | Shorten labels, drop optional annotations, split into panels. |
| Chinese text shows as boxes in PNG/PDF | The renderer looks for a CJK font; if none exists, keep Chinese in the material quotes and set `language: "en"` for legend and band labels, and record the limitation. |
| `matplotlib` missing | SVG, tables and reports are still written; status `partial`, PNG/PDF listed in `export_failures`. |
| Edit request matches nothing | Report it; do not force a replacement. |
