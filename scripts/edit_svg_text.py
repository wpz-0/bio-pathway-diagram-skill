#!/usr/bin/env python3
"""
edit_svg_text.py - source-preserving edit of an existing editable diagram.

Replaces ONLY the matched label text. Every other element, id, layer, style, position and
attribute of the file is kept byte-for-byte as far as the XML serializer allows, so the edited
file can still be opened in Inkscape / Illustrator / draw.io and re-exported.

Supported inputs:
  * SVG (plain XML). Text nodes (<text> with or without <tspan>) are matched on their full
    concatenated string. `--replace OLD NEW` replaces an exact match; `--regex PATTERN NEW`
    applies a regular expression on the concatenated text (escape sequences are NOT evaluated).
  * draw.io / diagrams.net `mxfile` XML (uncompressed). `value="..."` attributes of mxCell
    labels are matched the same way. Compressed diagrams are refused with a clear message.

Usage:
  python3 edit_svg_text.py --svg in.svg --out out.svg --replace "old label" "new label" [--replace ...]
  python3 edit_svg_text.py --svg in.svg --out out.svg --regex "EGFR?\b" "ERBB1" [--dry-run]
Exit code 0 on success, 2 when a replacement matched nothing (reported per replacement).
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
for prefix, uri in (("xlink", "http://www.w3.org/1999/xlink"), ("dc", "http://purl.org/dc/elements/1.1/"),
                    ("cc", "http://creativecommons.org/ns#"), ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#")):
    ET.register_namespace(prefix, uri)


def full_text(el):
    return "".join(el.itertext())


def set_full_text(el, new):
    """Replace the text content of el, keeping attributes. If tspans exist, put the new text in
    the first tspan and empty the others so positioning is preserved."""
    children = list(el)
    if children:
        first = True
        for ch in el.iter():
            if ch is el:
                continue
            if ch.tail:
                ch.tail = ""
            if ch.text or first:
                ch.text = new if first else (ch.text or "")
                first = False
        if first:
            el.text = new
    else:
        el.text = new


def edit_svg(src, dst, replacements, use_regex, dry_run):
    tree = ET.parse(src)
    root = tree.getroot()
    report = []
    for old, new in replacements:
        hits = 0
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag != "text":
                continue
            cur = full_text(el)
            if use_regex:
                if re.search(old, cur):
                    updated = re.sub(old, new, cur)
                    hits += 1
                    if not dry_run:
                        set_full_text(el, updated)
            elif cur == old:
                hits += 1
                if not dry_run:
                    set_full_text(el, new)
        report.append({"old": old, "new": new, "matches": hits})
    if not dry_run:
        tree.write(dst, encoding="utf-8", xml_declaration=True)
    return report


def edit_drawio(src, dst, replacements, use_regex, dry_run):
    text = Path(src).read_text(encoding="utf-8")
    if "<diagram" in text and "compress" in text and "<mxGraphModel" not in text:
        raise SystemExit("compressed draw.io diagram: open it in draw.io, uncheck 'compressed' when saving, then retry")
    tree = ET.parse(src)
    root = tree.getroot()
    report = []
    for old, new in replacements:
        hits = 0
        for el in root.iter():
            if "value" not in el.attrib:
                continue
            cur = el.attrib["value"]
            if use_regex:
                if re.search(old, cur):
                    el.set("value", re.sub(old, new, cur))
                    hits += 1
            elif cur == old:
                el.set("value", new)
                hits += 1
        report.append({"old": old, "new": new, "matches": hits})
    if not dry_run:
        tree.write(dst, encoding="utf-8", xml_declaration=True)
    return report


def edit_file(src, dst, replacements, dry_run=False):
    """Convenience wrapper: detect SVG vs draw.io from the file and apply the replacements."""
    src = Path(src)
    head = src.read_text(encoding="utf-8", errors="ignore")[:400]
    is_drawio = src.suffix.lower() in (".drawio", ".xml") or "mxfile" in head
    return (edit_drawio if is_drawio else edit_svg)(src, dst, replacements, False, dry_run)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--svg", required=True, help="input SVG or plain draw.io mxfile")
    ap.add_argument("--out", required=True)
    ap.add_argument("--replace", nargs=2, action="append", default=[], metavar=("OLD", "NEW"))
    ap.add_argument("--regex", nargs=2, action="append", default=[], metavar=("PATTERN", "NEW"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not a.replace and not a.regex:
        sys.exit("error: give at least one --replace or --regex")

    src = Path(a.svg)
    is_drawio = src.suffix.lower() in (".drawio", ".xml") or "mxfile" in src.read_text(encoding="utf-8", errors="ignore")[:400]
    fn = edit_drawio if is_drawio else edit_svg
    report = []
    if a.replace:
        report += fn(src, a.out, a.replace, False, a.dry_run)
    if a.regex:
        # apply regex on the already edited output when not dry-run
        target = a.out if (a.replace and not a.dry_run) else src
        report += fn(target, a.out, a.regex, True, a.dry_run)
    missing = [r for r in report if r["matches"] == 0]
    out = {"input": str(src), "output": None if a.dry_run else a.out, "format": "drawio" if is_drawio else "svg",
           "replacements": report, "unmatched": missing}
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for r in report:
            print(f"{'OK ' if r['matches'] else 'MISS'} {r['matches']} match(es): {r['old']!r} -> {r['new']!r}")
    sys.exit(2 if missing else 0)


if __name__ == "__main__":
    main()
