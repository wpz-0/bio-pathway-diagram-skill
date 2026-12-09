# Minimal invocation example

**This is an illustrative example, not an official test case and not a result for any challenge.**
The pathway (EGF -> EGFR -> GRB2-SOS -> RAS -> RAF -> MEK -> ERK -> nucleus -> FOS, with a DUSP
inhibition and an unconfirmed feedback) is textbook material used only to show the interface.

## Input

`example_spec.json` - 10 entities, 10 edges, 4 compartments, a colour encoding for `fold_change`
and a line-width encoding for `confidence`, one `unknown` edge listed in `uncertainty`.

## Commands

```bash
python ../../scripts/validate_spec.py --spec example_spec.json
python ../../scripts/render_pathway.py --spec example_spec.json --out-dir example_output --png --pdf
```

## Output (example_output/)

| File | What it shows |
|-|-|
| `example_egfr_mapk.svg` | Editable layered SVG: groups `title`, `compartments`, `edges`, `nodes`, `legend`; every node/edge group has `data-type`, `data-source`, `data-confidence`. |
| `example_egfr_mapk.png` | Real raster render (200 dpi) of the same layout. |
| `example_egfr_mapk.pdf` | Vector PDF of the same layout. |
| `export_checks.json` | Sizes, dpi, font actually used, SVG group counts, counts of entities/edges/legend entries. |

What the example demonstrates: ligand in the extracellular band binds a receptor drawn across the
membrane bilayer; recruitment is a dashed arrow; GDP->GTP is a dotted `converts` edge with a label;
phosphorylation carries a `P` badge; ERK translocation is a thick arrow into the nucleus; the
nuclear ERK -> FOS gene edge uses `regulates_expression` with the gene drawn as an italic rectangle;
DUSP inhibition is a T-bar routed under the band so it crosses no node; the unconfirmed feedback is
a grey dashed hollow arrow with `?` and `confidence: low`.
