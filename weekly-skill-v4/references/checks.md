# Reproducible verification

Run these local checks from the skill root, with no external requests. The small example is fictional. No official case, answer or comparison is bundled.

```sh
python3 scripts/test_skill.py
python3 scripts/test_review.py
python3 scripts/draw.py build --input examples --spec examples/spec.json --out demo
python3 scripts/draw.py audit --input examples --out demo
```

The first suite exercises input checks, missing values, interval-free line gaps, scoped revision, mismatched record identities, routing, value bounds and contract handling. The second makes controlled changes to one shared synthetic input. It tests whether a problem was flagged or a valid input was accepted. Inspect the actual messages, as a flag can also result from an unrelated defect. The routing stress fixture tests geometry only. No scientific inference should be drawn from its placeholder references.

To repeat against an installed earlier implementation with the same entry points, run `python3 scripts/test_review.py --scripts /path/to/older/scripts` in a fresh process. Keep the example, test runner and environment fixed. Check the correct passive construction and its converse, tentative vs definite feedback, a deliberately detached path, eight connections to one node, and an edit of one of two identical labels. Prior releases without target editing can use a longer unique raw XML fragment in ordinary work. This comparison probes the availability of scoped editing specifically. A nonzero exit indicates one or more unmet checks. Neither suite measures real agent quality, request counts or publication suitability.

## Independent verification of an artifact

1. Compare case.json requirements to result.json. Check filenames, requested objects, language, source and case IDs. Trace a positive and a negative result from the paper or data to evidence.tsv. Read the original observation before evaluating the interpretation.
2. Locate the matching SVG group by ID. Inspect the endpoint geometry, state and uncertainty, then compare to legend.json and the visible legend. For plots check the observation record, original columns, bounds and the direction of the axis. For a multiple-source claim inspect every cited row.
3. Open PNG and PDF. In audit.json inspect export.engine, pixels, dpi, fonts_embedded when available, pdf_pt and rgb_mean_abs_error_255. A low aggregate difference can hide one missing arrow. View at print size and inspect labels and actual color contrast. A missing check is unknown. Re-render after repair.
4. Try an edit on a copy. In edit mode point edit to an absolute path to the demo SVG. Use a new output directory. Change a single visible label using target K-label and its expected text. Compare the old and new SVG at the reported byte ranges, verify the original hash, inspect before and after images, check the pixel bounds. If testing a real scientific revision, also modify every dependent caption, legend and source record.
5. Re-run audit in the same source environment. Source hashes, artifact signatures and status can be inspected independently of the narrative. For repeated trials record actual environment, input hash, successful builds, interventions, exports, errors and elapsed time. Compare like with like and keep manual review separate from automatic checks.

Maintenance entry points are claims.py for the limited language screens, routes.py for routing and spacing, diagram.py for visual grammar, revision.py for byte-preserving patches, ledger.py for saved SVG and evidence checks, and export.py for renderers. Add one valid and one conflicting fixture when extending each rule. Preserve the meanings of existing IDs and document any changed units.
