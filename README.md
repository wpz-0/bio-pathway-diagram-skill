# weekly-skill — a Skill for traceable biological mechanism & pathway diagrams

A [Skill](SKILL.md) that turns mechanism material (text, `case.json`, a paper) into a diagram in which
**every node and every arrow traces back to a sentence**, arrow style encodes the interaction type,
position encodes compartment and signal direction, and the legend is generated from what is actually drawn.

Deliverables per case: editable layered **SVG**, real rendered **PNG + PDF**, the **mechanism spec**
(source of truth), **entities/edges** tables with quotes, **validation** and **export_checks** reports,
and **result.json** with every field of the case's output contract.

## Why it is different from "just draw a figure"

| Common failure | What this skill does |
|-|-|
| Nouns laid out in a ring, arrows random | Directed edges `from -> to`; columns by longest path; extracellular -> membrane -> cytosol -> nucleus bands |
| Activation and inhibition look the same | 10 canonical edge types with distinct heads and badges, verbs mapped by `references/interaction_lexicon.json` |
| Hedged relations drawn as facts | Hedged verbs become `unknown` (grey dashed, `?`, confidence `low`) and are listed in `uncertainty` |
| Gene and protein mixed up | `gene` (italic rectangle) vs `protein` (upright rounded rectangle); a receptor is placed in the membrane band |
| Legend disagrees with the canvas | The legend is generated after layout from the node and edge types that are drawn |
| Only a bitmap, no source | SVG with layers `title / compartments / edges / nodes / legend` and `data-*` traceability; a label change is one spec edit and one re-run |
| Edits that rebuild the whole figure | An existing SVG or draw.io file is edited in place: only the matched labels change |

## Quick start

```bash
# mechanism diagram: one command draws layered SVG + real PNG/PDF, tables, reports and result.json
python3 scripts/draw.py --spec examples/minimal_case/example_spec.json --out-dir out/

# with the case file, so result.json carries case_id and every output_contract field
python3 scripts/draw.py --spec /app/work/<case_id>.spec.json --case-json /input/case.json --out-dir /app/output

# chart from the actual numbers of the material
python3 scripts/draw.py --spec chart.json --out-dir out/ --name chart

# source-preserving edit of an existing SVG or draw.io file (only the matched labels change)
python3 scripts/draw.py --edit-source input/figure.svg --out-dir out/ --replace "EGFR" "ERBB1"
```

`scripts/draw.py` accepts a minimal spec (label, type, compartment, quote per entity; from, to, type, quote
per edge), fills defaults, maps common synonyms and reports every automatic fix. Python 3.8+; the SVG path
uses only the standard library. `matplotlib` is needed for PNG/PDF.

## Layout

```
SKILL.md                      the skill: when to use, 8-step procedure, hard rules, exception table
scripts/
  draw.py                     one tolerant command: spec -> SVG/PNG/PDF + tables + reports + result.json
  render_chart.py             bar / grouped bar / line chart from data, legend from the series drawn
  edit_svg_text.py            source-preserving label edits on an existing SVG or draw.io file
references/
  style_guide.md              spec fields, naming, shapes, edge types, layout, encodings, result.json
  interaction_lexicon.json    verb -> canonical edge type (zh/en)
examples/minimal_case/
  example_spec.json           illustrative input (NOT an official case)
  README.md                   how to run it; the output is rendered, not shipped
```

## Requirements

- Python 3.8+. SVG needs only the standard library.
- `matplotlib` for PNG/PDF (the renderer reports honestly if it is missing and still writes the SVG).
- For Chinese labels in PNG/PDF a CJK font is needed (Noto Sans CJK, Microsoft YaHei, PingFang, WenQuanYi).
  Without one the renderer records the font actually used in `export_checks.json`; use `language: "en"`.

## Scope and limits

- It fixes the vocabulary, layout, legend and export so the result can be checked line by line. Entity
  extraction and interaction judgement are done by the calling agent from the material.
- Layout is a deterministic layered layout for up to about 40 entities and 70 edges; larger mechanisms
  should be split into panels.
- It does not do statistics, experimental design or typesetting.

## License

MIT
