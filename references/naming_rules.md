# Naming and entity rules

## Gene vs protein
- Gene symbol: italic, usually all caps (human: *EGFR*, *FOS*; mouse: *Egfr*, *Fos*), `type: gene`, drawn as an italic rectangle.
- Protein: upright, same symbol allowed (EGFR, FOS), `type: protein`, drawn as a rounded rectangle.
- The material decides. "EGFR gene expression" -> gene entity; "EGFR phosphorylation" -> protein entity.
- If both appear, create two entities with distinct ids (`EGFR_gene`, `EGFR`) and the same label only if the type disambiguates it.

## Complexes and families
- Complex: `type: complex`, label lists the members as in the material (`GRB2-SOS complex`). Do not collapse a complex into one member.
- Family vs member: if the material says "RAS" (family) and also "KRAS", keep them as separate entities only if both are used; otherwise use the family name exactly as written.
- Do not add members the material does not mention.

## Species prefix
- Use the species prefix only when the material does (`hEGFR`, `mEgfr`). Otherwise use the bare symbol. Never invent a prefix.

## Synonyms and old names
- Use the name the material uses. If a well-known synonym or old name appears (e.g. ERK1/2 = MAPK1/3, p53 = TP53), keep the material's name in `label` and put the mapping in `notes`; do not silently rename.

## Cell types, conditions, processes
- `type: cell` for a cell type or tissue (dashed/double border rectangle).
- `type: process` for a process or condition node (e.g. "inflammation", "hypoxia").
- `type: ligand` for ligands, growth factors, small molecules, drugs.
- `type: receptor` only for transmembrane receptors; it is forced into the `membrane` band by the validator.

## Compartments
- `extracellular`: secreted ligands, extracellular matrix, drugs outside the cell.
- `membrane`: transmembrane receptors and membrane-anchored proteins only.
- `cytosol`: cytoplasmic proteins, complexes, metabolites.
- `nucleus`: transcription factors, DNA, genes, nuclear proteins.
- `mitochondrion`, `endosome`: when the material places something there.
- `other`: anything else; say what it is in `notes`.
- If the material does not state a compartment, use the most conservative one implied by the entity type (protein -> cytosol) and add the assumption to `uncertainty`.

## ids
- ASCII letters, digits, `_`, `-`. Stable across renders so the SVG `node-<id>` / `edge-<id>` groups can be edited and re-rendered.
