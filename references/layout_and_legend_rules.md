# Layout, arrow semantics and legend rules

## Direction
- Every edge is directed `from` (actor) `to` (target). `from` is the entity that performs the verb.
- "A phosphorylates B" -> `A -> B, type: phosphorylates`. "B is phosphorylated by A" -> same edge.
- Ranks run left to right inside a band; bands run top to bottom
  (`extracellular -> membrane -> cytosol -> nucleus`). Signal flow therefore goes left-to-right and downward,
  which matches receptor -> cytosol -> nucleus.
- A hedge ("may", "might", "possible", 可能/推测) never becomes `activates` or `inhibits`; it becomes `unknown`.

## Arrow and endpoint semantics (from `style_tokens.json`)

| Type | Line | Head | Badge | Use for |
|-|-|-|-|-|
| `binds` | solid | none | - | physical interaction, complex formation, docking |
| `activates` | solid | filled arrow | - | activation, promotion, upregulation, triggering |
| `inhibits` | solid | T-bar | - | inhibition, repression, blockade, inactivation |
| `phosphorylates` | solid | filled arrow | `P` | phosphorylation |
| `ubiquitinates` | solid | filled arrow | `Ub` | ubiquitination |
| `recruits` | dashed | filled arrow | - | recruitment / assembly at a site |
| `translocates` | thick solid | filled arrow | - | translocation, trafficking, transport into a compartment |
| `converts` | dotted | filled arrow | - | enzymatic conversion; put the conversion in `label` |
| `regulates_expression` | solid | filled arrow | - | transcription factor -> gene |
| `unknown` | grey dashed | hollow arrow | `?` | unconfirmed, hedged, direction-unknown |

## Node semantics

| Type | Shape | Note |
|-|-|-|
| `protein` | rounded rectangle | upright label |
| `gene` | sharp rectangle, italic label | gene / DNA |
| `complex` | stadium | members in the label |
| `ligand` | ellipse | ligands, small molecules, drugs |
| `receptor` | rounded rectangle drawn across the membrane band | must be in `membrane` |
| `cell` | double-border rectangle | cell type |
| `process` | rectangle | process / condition |

## Layout rules implemented by the renderer
1. Each compartment is a horizontal band with a label; the `membrane` band is drawn as a lipid bilayer (two lines + dashed centre).
2. Nodes are placed by rank (longest path over directed edges, cycles broken at back-edges) in columns; nodes sharing a rank in one band stack vertically.
3. Adjacent ranks in one band: straight line clipped to the node border.
4. Long skips and feedback within a band: orthogonal route through the band's lower padding, so no intermediate node is crossed.
5. Cross-band edges: orthogonal route through the gap between the nodes.
6. Cross-band feedback: route along the left channel.
7. Edge labels sit above the line; badges sit at 65 % of the path.

## Legend consistency
- The legend is generated from the style tokens after layout: it lists exactly the node types and edge types that are drawn, plus the encodings actually used.
- Explicit `legend` items in the spec are cross-checked against the drawn types (missing / unused -> warning).
- The colour bar in the legend is drawn with the same `color_for_value` function as the nodes, so the bar and the canvas cannot disagree.
- `legend_notes` add text only; they never replace drawn samples.
- Rule for authors: if something is encoded (colour, width, size), it must be in `encodings` with a `legend`; if it is drawn, it must have a token.

## Data encoding
- `color`: continuous `diverging` or `sequential`, or `categorical`. Values are clamped to `min`/`max` for colour only.
- `linewidth`: categorical map from a field (usually `confidence`) to a stroke width.
- `size`: continuous scaling between `min_scale` and `max_scale`.
- Never encode a value the material does not give; "not measured" is `null` and is drawn with the default style.
