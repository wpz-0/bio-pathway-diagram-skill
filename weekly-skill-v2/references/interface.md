# Interface 2.0

Portable Python 3.10+ scripts, UTF-8 JSON. `draw.py inspect|build|audit` accepts `--input DIR --work DIR --spec FILE --out DIR` (see --help). Input defaults to /input, work index /app/work/index, spec /app/work/spec.json and output /app/output. Use distinct directories. No network calls or API keys. Actual source paths are relative to input or absolute. Copy this directory intact, preserving scripts and examples. Code, palette and synthetic example are authored for this skill.

## Common fields

Use examples/spec.json as syntax. Set title, optional subtitle, caption (accessible description), name (output stem, default figure), dpi (default 300), font (CSS stack), status, history (versions and reasons), uncertainty, missing_material and human_confirmation. `result` merges verbatim into result.json. Do not just echo field names or assign the same SVG path to dissimilar fields. Supply descriptions, structured evidence, file paths and requested conclusions where each belongs. If output_contract lists filenames, create actual files and manually check paths. The checker handles simple key lists, maps and JSON Schema properties. It cannot interpret arbitrary prose or reliably infer optionality. For special cases edit the final JSON directly.

Each element uses refs as a key or list of keys into the top-level refs object. A reference is e.g. `{"file":"paper.pdf","page":4,"loc":"Fig 2b legend, treated cells","quote":"short exact phrase"}`. Text checks normalize Unicode and whitespace. For visual evidence use `"visual":true,"observation":"visible observation"` instead of quote. Include panel/region. A data file may use `"data":true` with exact loc and row/column mapping. Keep PDFs outside output. Record versions and any manual transcription. See audit.json for hashes and check results.

## Pathway

To bind a measured value directly, add a reference such as `{"file":"levels.csv","loc":"record 2, level","cell":{"record":2,"column":"level","node":"n1"}}` to refs and cite it alongside the entity evidence in node n1.refs. Supply scale, omit manual value. A conflicting manual value raises an issue. Record numbers are one based after header. Verify sample and condition keys before mapping.

- Explicit zero-based row and col designate **unique** cells. With ordered bands use row or exact band string. membranes lists row indices. Without location evidence omit bands and use topology rows. Omit col to append in row order. Reserve open cells for edge routing. Align upstream to downstream before adding branches. Route feedback outside. Compact panels work best with roughly 3–5 columns and 2–5 rows.
- Node fields are id, label, kind, refs, optional sub (state or member), note, species, aliases, accession, value. Use unique simple XML IDs across nodes and edges. Kinds are gene, protein, rna, complex, family, receptor, cell, metabolite, other. Define `scale: {"domain":[0,10],"label":"measurement (unit)"}` in JSON with quoted key for values. Sequential light to dark blue strip, gray for explicit null. No extrapolation. For a signed diverging map or multiple scales use a custom figure.
- Edge fields are id, from, to, type, refs, optional short label, note, uncertain (boolean). Supported types in scripts/diagram.py KEY. Binding, association and unknown have unordered endpoint IDs. Use a short site or context in label, explain abbreviations in legend or caption. Translate legend with names mapping type IDs to display names, and legend_title. Avoid a second label for an automatic badge. Edit KEY and symbol together for new relations.
- Geometry in audit.mapping gives center points, routes and legend IDs. Override a route with points, an array of [x,y] including start and end, positioned just outside the 188×72 nodes. Use distinct successive points and orthogonal segments. Check crossings and ports manually. Auto-routing minimizes obstruction, turns and shared lines, without a global optimum guarantee. For dense graphs use aligned subpanels and shared legends. No invisible edges to imply causality.

## Source-preserving edit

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

bar uses categories and a zero baseline. line and scatter use numeric x in input order. Missing cells, NA and N/A leave gaps. No aggregation, error estimation, sorting or unit conversion. Record index in audit.mapping starts at 1 after header. Check units, repeats and ties. For XLSX, extract the exact sheet and cells with available tools to work CSV, reference both the original and conversion. If error bars, significance, log axes, heatmaps or facets are required, implement the actual requested plot with editable text and legend in work. Preserve a source-to-plot table. Never simplify away a required variable.

Custom mode uses `{"custom":"panel.svg","claims":[{"id":"object-id","refs":"r","note":"claim"}],"refs":{...}}`. Source path relative to spec. Use a self-contained, static SVG with explicit pixel dimensions, viewBox and grouped live text. Save its generator and data mapping. For multiple figures build each into separate work directories and merge into output under unique paths, with one top-level result.json and a manifest referencing each subreport. 

## Audit and maintenance

The same SVG feeds PNG and PDF. Preferred renderer is installed Chromium with Playwright (Python or Node, optionally CHROME_BIN). Offline fallback order is CairoSVG, Inkscape, PyMuPDF. Browser mode measures text overlap. MuPDF requires extra style and size review. Optional local setup on a connected development machine:

```sh
python3 -m pip install playwright pillow pymupdf jsonschema
python3 -m playwright install chromium
```

Pillow and PyMuPDF add pixel, PDF font/path, size and coarse raster comparison. Text extraction uses PyMuPDF or pdftotext. Check actual fonts via fc-match, pdffonts or audit.pdf_fonts under export. No CMYK or journal compliance guarantee. Install an appropriate font locally or change the stack if glyphs fail. Debug in audit.json under export.attempts. Very large canvases can exceed browser memory, split panels or reduce dpi only when allowed. For untrusted SVG inspect first and isolate rendering, avoid scripts or external links. This is not a sanitizer.

Audit records files for the latest build. Old files from failed revisions may still exist, deliver only current verified outputs. Exit code 1 indicates an issue to review. If a renderer is missing export the SVG with an available local tool, inspect real files, update checks and final JSON manually. Re-run scripts/test_skill.py and the example after rule changes. Report issues with sanitized minimal inputs, platform/renderer versions, expected and actual endpoint, and relevant audit excerpt.
