# Interface 3.0

Portable Python 3.10+ scripts, UTF-8 JSON. `draw.py inspect|build|audit` accepts `--input DIR --work DIR --spec FILE --out DIR` (see --help). Input defaults to /input, work index /app/work/index, spec /app/work/spec.json and output /app/output. Use distinct directories. No network calls or API keys. Actual source paths are relative to input or absolute. Copy this directory intact, preserving scripts and examples. Code, palette and synthetic example are authored for this skill.

## Common fields

Use examples/spec.json as syntax. Set title, optional subtitle, caption (accessible description), name (output stem, default figure), dpi (default 300), font (CSS stack), status, history (versions and reasons), uncertainty, missing_material and human_confirmation. Use optional width_mm for physical output width and min_pt for a lower bound on measured browser text size. Add footnotes (short string array) for visible source and context notes. The result object merges into result.json after explicit bindings are expanded. Do not just echo field names or assign the same SVG path to dissimilar fields. Supply descriptions, structured evidence, file paths and requested conclusions where each belongs. If output_contract lists filenames, create actual files and manually check paths. The checker handles simple key lists, maps and JSON Schema properties. It cannot interpret arbitrary prose or reliably infer optionality. For special cases edit the final JSON directly.

Each element uses refs as a key or list of keys into the top-level refs object. A reference is e.g. `{"file":"paper.pdf","page":4,"loc":"Fig 2b legend, treated cells","quote":"short exact phrase"}`. Text checks normalize Unicode and whitespace. For visual evidence use `"visual":true,"observation":"visible observation"` instead of quote. Include panel/region. A data file may use `"data":true` with exact loc and row/column mapping. Keep PDFs outside output. Record versions and any manual transcription. See audit.json for hashes and check results.

### Contract bindings and file checks

```json
{"name":"panel","required_files":["panel.svg","panel.png","panel.pdf"],"result":{"finding":"$main_result","paths":["$svg","$png","$pdf"],"support":"$refs","objects":"$nodes","links":"$edges","review":"$export"}}
```

This fragment illustrates field mapping. Supply real top-level main_result and change keys to the actual contract. Whole-string bindings work in nested lists/maps. Other bindings include $files, $changes, $edit, $coverage, $mapping, $uncertainty, $human_confirmation, $context and $caption. Never assume the contract accepts a path in place of a structured field. JSON Schema required keys are checked separately from optional properties. With jsonschema installed the checker also validates value types and remaining schema constraints. Without it check these manually. Partial drafts can fail final schema constraints. Resolve substantive issues, then confirm the final allowed status and rerun audit.

## Pathway

To bind a measured value directly, add a reference such as `{"file":"levels.csv","loc":"record 2, level","cell":{"record":2,"column":"level","node":"n1"}}` to refs and cite it alongside the entity evidence in node n1.refs. Supply scale, omit manual value. A conflicting manual value raises an issue. Record numbers are one based after header. The ID column (case insensitive header id by default) must match node. When SVG and data IDs differ set id_column and id_value inside cell to the actual table identifier and document the alias. Use e.g. `"where":{"time":"4","group":"T" }` inside cell for extra exact string checks. Verify source labels manually when a table has no identifiers.

- Explicit zero-based row and col designate **unique** cells. With ordered bands use row or exact band string. membranes lists row indices. Without location evidence omit bands and use topology rows. Omit col to append in row order. Reserve open cells for edge routing. Align upstream to downstream before adding branches. Route feedback outside. Compact panels work best with roughly 3–5 columns and 2–5 rows.
- Node fields are id, label, kind, refs, optional sub (state or member), note, species, aliases, accession, value. Use unique simple XML IDs across nodes and edges. Kinds are gene, protein, rna, complex, family, receptor, cell, metabolite, other. Define `scale: {"domain":[0,10],"label":"measurement (unit)"}` in JSON with quoted key for values. Sequential light to dark blue strip, gray for explicit null. No extrapolation. Add a numeric center inside domain for signed blue–cream–orange divergence, e.g. `"scale":{"domain":[-2,2],"center":0,"label":"Change (AU)"}`. Set transmembrane true for a known membrane-spanning node. Set required_ids at the top level for mandatory nodes and edges. With no positions or bands, upstream depth sets the column. Mark feedback true on return edges to exclude them from ranking. Without a known direction choose unknown or associate.
- Edge fields are id, from, to, type, refs, optional short label, note, uncertain (boolean). Supported types in scripts/diagram.py KEY. Binding, association and unknown have unordered endpoint IDs. Use a short site or context in label, explain abbreviations in legend or caption. Translate legend with names mapping type IDs to display names, and legend_title. Avoid a second label for an automatic badge. Edit KEY and symbol together for new relations.
- Geometry in audit.mapping gives center points, routes and legend IDs. Override a route with points, an array of [x,y] including start and end, positioned just outside the 188×72 nodes. Use distinct successive points and orthogonal segments. Check crossings and ports manually. Auto-routing minimizes obstruction, turns and shared lines, without a global optimum guarantee. For dense graphs use aligned subpanels and shared legends. No invisible edges to imply causality.

Record basis on edges (e.g. observation, inferred, hypothesis), context, note and uncertainty. For an inferred or modeled edge use uncertain true. Review wording alerts against the full paragraph and caption. Correct errors first. For a genuine false positive, add a specific interpretation explaining why the cited wording supports the displayed statement. The alerts remain visible in audit.json. Screens use limited local wording, not general causal inference. Wrong sign, receptor placement, species and phase still require scientific review.

## Source-preserving edit

Prefer addressing a unique existing SVG element. Set target to the exact ID, old to the expected original UTF-8 field content and new to the replacement text. For an attribute also set attr. Omit old only after verifying the source. Targeted mode XML-escapes new automatically. An edit ID identifies a change record. The target identifies its SVG element. Changes must be disjoint. Example changes array:

```json
[{"id":"c1","target":"n17-label","old":"Old","new":"Corrected","reason":"Correct label","refs":"request"},{"id":"c2","target":"axis","attr":"stroke-width","old":"1","new":"2","reason":"Improve legibility","refs":"request"}]
```

Generated pathway labels use NODE-label and NODE-state. Titles use figure-title, figure-subtitle and accessible-title. Changing shared styling may affect many shapes. Check the rendered area. If a change alters a scientific claim, update the evidence, related metadata, legend and conclusion too. Do not repurpose color or change arrow meaning with a text-only edit.

The audit field retained_bytes counts bytes **outside** replacement spans. A replacement can contain unchanged context too. Byte ranges use original zero-based start and exclusive end.

With Pillow and a successful export the default comparison retains original-preview.png and reports the bounding box of all changed RGB pixels at export resolution. Compare against the requested region. If deliberately changing only metadata or managing a large canvas set compare to false and record a structural check instead.

```json
{"edit":"source.svg","name":"revised","changes":[{"id":"label17","old":"id=\"n17\">Old</text>","new":"id=\"n17\">New</text>","refs":"request","reason":"correct specified label"}],"refs":{"request":{"file":"task.md","loc":"edit 1","quote":"correct label 17"}},"result":{}}
```

Use exact **unique non-overlapping UTF-8 fragments of the original**, including context to disambiguate. Replace attributes, paths, marker references, legend or styles the same way. Check namespaces, text spans, inherited CSS and shared definitions. Make a local copy of a shared marker when only one edge should change. Patch preserves all other bytes, checks XML, retains original.svg and records original spans and hashes. Verify original vs revision visually. Repeated or absent matches fail closed. For JSON, draw.io or Office source edit the native document or XML parts in work, preserve untouched parts, verify a structural diff, return native source and requested vector/previews too. For raster/PDF-only material preserve the original, explicitly identify reconstruction vs overlay and any noneditable layer. Do not claim lossless editing of a flattened image.

## Chart or custom artwork

```json
{"title":"Example only","chart":{"file":"measurements.csv","kind":"line","x":"time","y":["A","B"],"xlabel":"Time (h)","ylabel":"Response (a.u.)","refs":"table"},"refs":{"table":{"file":"measurements.csv","loc":"all records, time A B","data":true}}}
```

bar uses categories and a zero baseline. line and scatter use numeric x in input order. Missing cells, NA and N/A leave gaps. No aggregation, error estimation, sorting or unit conversion. Record index in audit.mapping starts at 1 after header. Check units, repeats and ties. For XLSX, extract the exact sheet and cells with available tools to work CSV, reference both the original and conversion. Optional chart.errors maps each y column to a symmetric nonnegative error column or a pair of absolute lower and upper bound columns, e.g. `"errors":{"A":"A_sd","B":["B_low","B_high"]}`. Give error_label explaining the bounds for each series, exactly as the source defines them. Never infer SD from an unlabeled bar. For significance overlays, log axes, heatmaps or facets, implement the actual requested plot with editable text and legend in work. Preserve a source-to-plot table. Never simplify away a required variable.

Custom mode uses `{"custom":"panel.svg","claims":[{"id":"object-id","refs":"r","note":"claim"}],"refs":{...}}`. Source path relative to spec. Use a self-contained, static SVG with explicit pixel dimensions, viewBox and grouped live text. Save its generator and data mapping. For multiple figures build each into separate work directories and merge into output under unique paths, with one top-level result.json and a manifest referencing each subreport. 

## Audit and maintenance

The same SVG feeds PNG and PDF. Preferred renderer is installed Chromium with Playwright (Python or Node, optionally CHROME_BIN). Offline fallback order is CairoSVG, Inkscape, PyMuPDF. Browser mode measures text overlap. MuPDF requires extra style and size review. Optional local setup on a connected development machine:

```sh
python3 -m pip install playwright pillow pymupdf jsonschema
python3 -m playwright install chromium
```

Pillow and PyMuPDF add pixel, PDF font/path, size and coarse raster comparison. Text extraction uses PyMuPDF or pdftotext. Check actual fonts via fc-match, pdffonts or audit.pdf_fonts under export. No CMYK or journal compliance guarantee. Install an appropriate font locally or change the stack if glyphs fail. Debug in audit.json under export.attempts. Very large canvases can exceed browser memory, split panels or reduce dpi only when allowed. For untrusted SVG inspect first and isolate rendering, avoid scripts or external links. This is not a sanitizer.

Script finish.py requires a case.json. It only updates reviewed status and agent_review. Any unresolved build issue, changed tracked source or altered artifact blocks it. Python script locate.py searches literal evidence windows, can render pages with fitz or pdftoppm and optionally crop using Pillow. For chart rows evidence.tsv contains raw coordinates and uncertainty metadata, while audit.json records pixel positions. 

Audit records files for the latest build. Old files from failed revisions may still exist, deliver only current verified outputs. Exit code 1 indicates an issue to review. If a renderer is missing export the SVG with an available local tool, inspect real files, update checks and final JSON manually. Re-run scripts/test_skill.py and the example after rule changes. Report issues with sanitized minimal inputs, platform/renderer versions, expected and actual endpoint, and relevant audit excerpt.
