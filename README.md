# bio-pathway-diagram — a Skill for traceable biological mechanism & pathway diagrams

A [Skill](SKILL.md) that turns mechanism material (text, `case.json`, a paper) into a diagram in which
**every node and every arrow traces back to a sentence**, arrow style encodes the interaction type,
position encodes compartment and signal direction, and the legend is generated from the same style
tokens that draw the canvas.

Deliverables per case: editable layered **SVG**, real rendered **PNG + PDF**, the validated
**mechanism spec** (source of truth), **entities/edges** tables with quotes, **validation** and
**export_checks** reports, and **result.json**.

## Why it is different from "just draw a figure"

| Common failure | What this skill does |
|-|-|
| Nouns laid out in a ring, arrows random | Directed edges `from -> to`; ranks by longest path; receptor -> cytosol -> nucleus bands |
| Activation and inhibition look the same | 10 canonical edge types with distinct heads/badges (`references/style_tokens.json`), verbs mapped by `references/interaction_lexicon.json` |
| Hedged relations drawn as facts | Hedged verbs become `unknown` (grey dashed, `?`, confidence `low`) and must be listed in `uncertainty` |
| Gene and protein mixed up | `gene` (italic rectangle) vs `protein` (upright rounded rectangle); receptor forced into the membrane band by the validator |
| Legend disagrees with the canvas | Legend is generated from the tokens after layout; explicit legend items are cross-checked |
| Only a bitmap, no source | SVG with layers `title / compartments / edges / nodes / legend` and `data-*` traceability; `edit_spec.py` re-renders after a one-line change |

## Quick start

```bash
# one command: validate, render SVG, export PNG/PDF, write tables, reports and result.json
python3 scripts/build_case_outputs.py --spec examples/minimal_case/example_spec.json --out-dir out/

# validate only
python3 scripts/validate_spec.py --spec examples/minimal_case/example_spec.json

# render only
python3 scripts/render_pathway.py --spec examples/minimal_case/example_spec.json --out-dir out/ --png --pdf

# edit one label of a spec and rebuild (source-preserving edit)
python3 scripts/edit_spec.py --spec examples/minimal_case/example_spec.json --out out/spec.v2.json \
    --set-label EGFR "ERBB1" --reason "material uses ERBB1" --validate
python3 scripts/build_case_outputs.py --spec out/spec.v2.json --out-dir out/

# edit the labels of an existing SVG / draw.io source in place
python3 scripts/edit_svg_text.py --svg input/figure.svg --out out/figure.edited.svg --replace "EGFR" "ERBB1"

# draw a data chart from the actual numbers
python3 scripts/render_chart.py --spec chart.json --out-dir out/ --name chart --png --pdf
```

## Layout

```
SKILL.md                      the skill: when to use, procedure, exceptions, output contract
scripts/
  build_case_outputs.py       one command: validate + render + export + result.json (all output_contract fields)
  validate_spec.py            schema / source / direction / compartment / legend / encoding checks
  render_pathway.py           layout engine + SVG writer + matplotlib PNG/PDF renderer + export checks
  edit_spec.py                atomic edits to a spec with history, optional re-validate and re-render
  edit_svg_text.py            source-preserving label edits on an existing SVG or draw.io file
  render_chart.py             bar / grouped bar / line chart from the actual data, legend from series labels
references/
  spec_schema.md              every field of the mechanism spec
  naming_rules.md             gene vs protein, complexes, synonyms, species prefix, compartments
  layout_and_legend_rules.md  direction, arrow semantics, node shapes, layout routing, legend rules
  output_contract.md          result.json template and status semantics
  interaction_lexicon.json    verb -> canonical edge type (zh/en)
  style_tokens.json           shared visual tokens (node types, edge styles, colours, fonts)
examples/minimal_case/
  example_spec.json           illustrative input (NOT an official case)
  README.md                   how to run it; the output is rendered, not shipped
```

## Requirements

- Python 3.8+. SVG needs only the standard library.
- `matplotlib` for PNG/PDF (the renderer reports honestly if it is missing and still writes the SVG).
- For Chinese labels in PNG/PDF a CJK font is needed (Noto Sans CJK, Microsoft YaHei, PingFang, WenQuanYi).
  Without it the renderer records `NO_CJK_FONT` in `export_checks.json`; use `language: "en"`.

## Scope and limits

- Scores scientific content in the figure, layout, editability and export quality. It does not do statistics,
  experimental design or typesetting.
- Layout is a deterministic layered layout tuned for up to ~40 entities and ~70 edges; larger mechanisms should be
  split into panels (the validator warns).
- Entity extraction and interaction judgement are done by the calling agent from the material; this skill fixes
  the vocabulary, layout, legend and export so the result can be checked line by line.

## License

MIT
