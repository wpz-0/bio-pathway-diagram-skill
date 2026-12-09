# Minimal invocation example

**This is an illustrative example, not an official test case and not a result for any challenge.**
The pathway (EGF -> EGFR -> GRB2-SOS -> RAS -> RAF -> MEK -> ERK -> nucleus -> FOS, with a DUSP
inhibition and an unconfirmed feedback) is textbook material used only to show the interface.

## Input

`example_spec.json` - 10 entities, 10 edges, 4 compartments, a colour encoding for `fold_change`
and a line-width encoding for `confidence`, one `unknown` edge listed in `uncertainty`.

## Commands

```bash
python3 ../../scripts/validate_spec.py --spec example_spec.json
python3 ../../scripts/build_case_outputs.py --spec example_spec.json --out-dir example_output
```

`example_output/` is created by the command: `example_egfr_mapk.svg`, `.png`, `.pdf`, `entities.json`,
`edges.json`, `validation.json`, `export_checks.json`, `change_log.md`, `result.json`. No output is
shipped with the skill; every diagram has to be rendered from a spec.

What the example demonstrates: ligand in the extracellular band binds a receptor drawn across the
membrane bilayer; recruitment is a dashed arrow; GDP->GTP is a dotted `converts` edge with a label;
phosphorylation carries a `P` badge; ERK translocation is a thick arrow into the nucleus; the
nuclear ERK -> FOS gene edge uses `regulates_expression` with the gene drawn as an italic rectangle;
DUSP inhibition is a T-bar routed under the band so it crosses no node; the unconfirmed feedback is
a grey dashed hollow arrow with `?` and `confidence: low`.
