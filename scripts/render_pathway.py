#!/usr/bin/env python3
"""
render_pathway.py - render a mechanism/pathway spec into
  * an editable, layered SVG (groups: title / compartments / edges / nodes / legend)
  * a real raster PNG and a vector PDF drawn by matplotlib from the SAME layout engine
  * export_checks.json (sizes, dpi, fonts, svg structure checks)

Usage:
  python render_pathway.py --spec spec.json --out-dir out [--png] [--pdf] [--dpi 200] [--no-svg]

Only the Python standard library is needed for the SVG. PNG/PDF need matplotlib
(checked and reported honestly if missing; the SVG is still produced).
"""
import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "references"
SKILL_VERSION = "1.0.0"


# ----------------------------------------------------------------------------- utils
def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def has_cjk(s):
    return bool(CJK_RE.search(s or ""))


def text_width(s, fs):
    w = 0.0
    for ch in s:
        w += fs * (1.0 if has_cjk(ch) else (0.6 if ch.isupper() else 0.55))
    return w


def wrap_label(label, max_w, fs):
    """Wrap a label into lines that fit max_w pixels (approximate metrics)."""
    words = str(label).split(" ")
    lines, cur = [], ""
    for w in words:
        cand = w if not cur else cur + " " + w
        if text_width(cand, fs) <= max_w or not cur:
            # single word too long: hard split
            if text_width(cand, fs) > max_w and not cur:
                piece = ""
                for ch in w:
                    if text_width(piece + ch, fs) > max_w and piece:
                        lines.append(piece)
                        piece = ch
                    else:
                        piece += ch
                cur = piece
            else:
                cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c * 255)))) for c in rgb)


def lerp_color(c1, c2, t):
    return tuple(a + (b - a) * t for a, b in zip(hex_to_rgb(c1), hex_to_rgb(c2)))


def color_for_value(v, enc, tokens):
    """Map a data value to a fill colour according to the encoding scale."""
    lo, hi = float(enc.get("min", 0)), float(enc.get("max", 1))
    scale = enc.get("scale", "diverging")
    if hi == lo:
        t = 0.5
    else:
        t = (float(v) - lo) / (hi - lo)
    t = max(0.0, min(1.0, t))
    if scale == "diverging":
        if t < 0.5:
            return rgb_to_hex(lerp_color(tokens["colors"]["color_min"], tokens["colors"]["color_mid"], t / 0.5))
        return rgb_to_hex(lerp_color(tokens["colors"]["color_mid"], tokens["colors"]["color_max"], (t - 0.5) / 0.5))
    if scale == "sequential":
        return rgb_to_hex(lerp_color(tokens["colors"]["seq_min"], tokens["colors"]["seq_max"], t))
    if scale == "categorical":
        pal = enc.get("palette") or ["#8dd3c7", "#ffffb3", "#bebada", "#fb8072", "#80b1d3", "#fdb462"]
        return pal[int(t * (len(pal) - 0.001))] if not isinstance(v, str) else pal[hash(v) % len(pal)]
    raise ValueError(f"unknown colour scale {scale!r}")


# ----------------------------------------------------------------------------- layout
class Layout:
    def __init__(self, spec, tokens):
        self.spec = spec
        self.t = tokens
        self.lang = spec.get("language", "en")
        self.nodes = {}
        self.edges = []
        self.bands = []
        self.legend_entries = []
        self.warnings = []
        self._under_count = {}
        self._build()

    # -- ranking ------------------------------------------------------------------
    def _ranks(self):
        ids = [e["id"] for e in self.spec["entities"]]
        preds = {i: [] for i in ids}
        succ = {i: [] for i in ids}
        for e in self.spec["edges"]:
            preds[e["to"]].append(e["from"])
            succ[e["from"]].append(e["to"])
        # find back-edges with DFS so cycles do not block ranking
        back = set()
        WHITE, GREY, BLACK = 0, 1, 2
        colour = {i: WHITE for i in ids}

        def dfs(u):
            colour[u] = GREY
            for v in succ[u]:
                if colour[v] == GREY:
                    back.add((u, v))
                elif colour[v] == WHITE:
                    dfs(v)
            colour[u] = BLACK
        for i in ids:
            if colour[i] == WHITE:
                dfs(i)
        self.back_edges = back
        rank = {i: 0 for i in ids}
        for _ in range(len(ids) + 1):
            changed = False
            for e in self.spec["edges"]:
                u, v = e["from"], e["to"]
                if (u, v) in back:
                    continue
                if rank[v] < rank[u] + 1:
                    rank[v] = rank[u] + 1
                    changed = True
            if not changed:
                break
        # isolated nodes: keep rank 0 but shift sources left already; fine
        return rank

    # -- build --------------------------------------------------------------------
    def _build(self):
        spec, t = self.spec, self.t
        g = t["grid"]
        nd = t["node"]
        enc = spec.get("encodings") or {}
        color_enc = enc.get("color")
        width_enc = enc.get("linewidth")
        size_enc = enc.get("size")

        rank = self._ranks()
        order = spec.get("compartment_order") or ["extracellular", "membrane", "cytosol", "nucleus"]
        comps = t["compartments"]
        used_comps = []
        for c in order:
            if any(e.get("compartment") == c for e in spec["entities"]):
                used_comps.append(c)
        for e in spec["entities"]:
            c = e.get("compartment")
            if c not in used_comps:
                used_comps.append(c)

        # group nodes by compartment -> rank -> list
        by_comp = {c: {} for c in used_comps}
        for e in spec["entities"]:
            by_comp.setdefault(e["compartment"], {}).setdefault(rank[e["id"]], []).append(e)

        margin = t["canvas"]["margin"]
        x0 = margin + 165  # leave room for compartment labels and the left-side feedback channel on the left
        top = t["canvas"]["title_h"] + 10
        max_rank = max(rank.values()) if rank else 0
        col_w = g["col_w"]
        row_h = g["row_h"]
        pad = g["band_pad"]

        for ci, c in enumerate(used_comps):
            groups = by_comp[c]
            rows_needed = max((len(v) for v in groups.values()), default=1)
            is_membrane = comps.get(c, {}).get("membrane", False)
            band_h = rows_needed * row_h + 2 * pad
            band = {"id": c, "y": top, "h": band_h, "membrane": is_membrane,
                    "fill": comps.get(c, comps["other"]).get("fill", "#fff"),
                    "label": self._comp_label(c)}
            self.bands.append(band)
            for r, items in groups.items():
                n = len(items)
                # sort inside a column: by data value if colour-encoded, else keep spec order
                if color_enc and color_enc.get("field"):
                    def key(it):
                        v = (it.get("data") or {}).get(color_enc["field"])
                        return (v is None, v if isinstance(v, (int, float)) else 0)
                    items = sorted(items, key=key)
                for i, ent in enumerate(items):
                    cx = x0 + r * col_w + col_w / 2
                    cy = top + (band_h - n * row_h) / 2 + i * row_h + row_h / 2
                    scale = 1.0
                    if size_enc and size_enc.get("field"):
                        v = (ent.get("data") or {}).get(size_enc["field"])
                        if isinstance(v, (int, float)):
                            lo, hi = float(size_enc.get("min", 0)), float(size_enc.get("max", 1))
                            tt = 0.0 if hi == lo else (v - lo) / (hi - lo)
                            scale = float(size_enc.get("min_scale", 0.8)) + (float(size_enc.get("max_scale", 1.4)) - float(size_enc.get("min_scale", 0.8))) * max(0.0, min(1.0, tt))
                    w = min(nd["max_w"], max(nd["w"], text_width(ent["label"], nd["font_size"]) + 2 * nd["pad"])) * scale
                    lines = wrap_label(ent["label"], w - 2 * nd["pad"], nd["font_size"])
                    h = max(nd["h"], len(lines) * nd["line_h"] + 2 * nd["pad"]) * scale
                    fill = self._fill(ent, color_enc)
                    conf = (ent.get("confidence") or (ent.get("data") or {}).get("confidence") or "medium")
                    stroke_w = t["confidence_width"].get(conf, 1.4)
                    if width_enc and width_enc.get("field"):
                        v = (ent.get("data") or {}).get(width_enc["field"], ent.get(width_enc["field"]))
                        stroke_w = float(width_enc.get("map", {}).get(str(v), stroke_w))
                    self.nodes[ent["id"]] = {
                        "ent": ent, "cx": cx, "cy": cy, "w": w, "h": h, "lines": lines,
                        "fill": fill, "stroke_w": stroke_w, "rank": r, "comp": c,
                        "type": ent.get("type", "protein"),
                    }
            top += band_h

        self.canvas_w = x0 + (max_rank + 1) * col_w + margin
        self.body_bottom = top

        # edges
        for e in spec["edges"]:
            s, d = self.nodes[e["from"]], self.nodes[e["to"]]
            style = t["edge_styles"][e["type"]]
            pts, label_pos, badge_pos = self._route(s, d, e)
            self.edges.append({"e": e, "pts": pts, "label": label_pos, "badge": badge_pos,
                               "style": style, "color": style.get("color", t["colors"]["edge"])})

        self._legend()

    def _comp_label(self, c):
        cdef = self.t["compartments"].get(c, self.t["compartments"]["other"])
        return cdef.get("label_zh") if self.lang == "zh" else cdef.get("label_en")

    def _fill(self, ent, color_enc):
        tdef = self.t["types"].get(ent.get("type", "protein"), self.t["types"]["protein"])
        if color_enc and color_enc.get("field"):
            v = (ent.get("data") or {}).get(color_enc["field"])
            if v is not None:
                try:
                    return color_for_value(v, color_enc, self.t)
                except Exception as ex:  # pragma: no cover - defensive
                    self.warnings.append(f"colour mapping failed for {ent['id']}: {ex}")
        return tdef["fill"]

    def _route(self, s, d, e):
        """Return polyline points, label position, badge position.
        Same-band neighbours (rank +1) get a straight line. Everything else in one band
        (long skips and feedback) is routed through the band's lower padding so it never
        crosses intermediate nodes. Cross-band edges go through the gap between the bands."""
        t = self.t
        dx, dy = d["cx"] - s["cx"], d["cy"] - s["cy"]
        same_band = s["comp"] == d["comp"]
        is_back = (e["to"], e["from"]) in self.back_edges or d["rank"] <= s["rank"]
        if same_band and not is_back and abs(d["rank"] - s["rank"]) == 1:
            p0 = anchor(s, dx, dy)
            p1 = anchor(d, -dx, -dy)
            pts = [p0, p1]
        elif same_band:
            band = next(b for b in self.bands if b["id"] == s["comp"])
            k = self._under_count.get(s["comp"], 0)
            self._under_count[s["comp"]] = k + 1
            y = band["y"] + band["h"] - 12 - 9 * (k % 3)
            pts = [(s["cx"], s["cy"] + s["h"] / 2), (s["cx"], y), (d["cx"], y), (d["cx"], d["cy"] + d["h"] / 2)]
        else:
            if is_back:
                x = t["canvas"]["margin"] + 150
                pts = [(s["cx"] - s["w"] / 2, s["cy"]), (x, s["cy"]), (x, d["cy"]), (d["cx"] - d["w"] / 2, d["cy"])]
            elif dy >= 0:
                p0 = (s["cx"], s["cy"] + s["h"] / 2)
                p3 = (d["cx"], d["cy"] - d["h"] / 2)
                ym = (p0[1] + p3[1]) / 2
                if p3[1] < p0[1]:  # overlap vertically: go around the right side
                    pts = [(s["cx"] + s["w"] / 2, s["cy"]), (s["cx"] + s["w"] / 2 + 40, s["cy"]),
                           (s["cx"] + s["w"] / 2 + 40, d["cy"]), (d["cx"] + d["w"] / 2, d["cy"])]
                else:
                    pts = [p0, (p0[0], ym), (p3[0], ym), p3]
            else:
                p0 = (s["cx"], s["cy"] - s["h"] / 2)
                p3 = (d["cx"], d["cy"] + d["h"] / 2)
                ym = (p0[1] + p3[1]) / 2
                pts = [p0, (p0[0], ym), (p3[0], ym), p3]
        lp = point_along(pts, 0.5)
        lp = (lp[0], lp[1] - 13)
        bp = point_along(pts, 0.65)
        return pts, lp, bp

    # -- legend --------------------------------------------------------------------
    def _legend(self):
        t, lang = self.t, self.lang
        L = lambda key: key.get(f"label_{lang}", key.get("label_en"))
        used_types = []
        for n in self.nodes.values():
            if n["type"] not in used_types:
                used_types.append(n["type"])
        used_edges = []
        for ed in self.edges:
            if ed["e"]["type"] not in used_edges:
                used_edges.append(ed["e"]["type"])
        entries = [("node_type", t["types"][ty], L(t["types"][ty])) for ty in used_types]
        entries += [("edge_type", t["edge_styles"][ty], L(t["edge_styles"][ty])) for ty in used_edges]
        enc = self.spec.get("encodings") or {}
        if enc.get("color") and enc["color"].get("field"):
            entries.append(("color_scale", enc["color"], enc["color"].get("legend") or f"{enc['color']['field']} ({enc['color'].get('scale', 'diverging')})"))
        if enc.get("linewidth") and enc["linewidth"].get("field"):
            entries.append(("linewidth", enc["linewidth"], enc["linewidth"].get("legend") or f"line width = {enc['linewidth']['field']}"))
        if enc.get("size") and enc["size"].get("field"):
            entries.append(("size", enc["size"], enc["size"].get("legend") or f"node size = {enc['size']['field']}"))
        self.legend_entries = entries

    # -- canvas height with legend -------------------------------------------------
    def finalize(self):
        t = self.t
        entries = self.legend_entries
        col_w = 360
        n_cols = max(1, min(4, (self.canvas_w - 2 * t["canvas"]["margin"]) // col_w))
        rows = math.ceil(len(entries) / n_cols) if entries else 0
        notes = self.spec.get("legend_notes") or []
        row_h = 30
        legend_h = 18 + rows * row_h + (14 + 16 * len(notes) if notes else 0)
        self.legend = {"x": t["canvas"]["margin"], "y": self.body_bottom + 14, "w": self.canvas_w - 2 * t["canvas"]["margin"],
                       "h": legend_h, "cols": n_cols, "rows": rows, "row_h": row_h, "notes": notes}
        self.canvas_h = self.legend["y"] + legend_h + t["canvas"]["legend_pad"]
        return self


def anchor(n, dx, dy):
    if dx == 0 and dy == 0:
        return (n["cx"], n["cy"])
    tx = (n["w"] / 2) / abs(dx) if dx else float("inf")
    ty = (n["h"] / 2) / abs(dy) if dy else float("inf")
    t = min(tx, ty)
    return (n["cx"] + dx * t, n["cy"] + dy * t)


def point_along(pts, f):
    segs = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    total = sum(segs) or 1.0
    target = total * f
    acc = 0.0
    for (a, b), ln in zip(zip(pts, pts[1:]), segs):
        if acc + ln >= target:
            tt = (target - acc) / ln if ln else 0
            return (a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt)
        acc += ln
    return pts[-1]


def end_direction(pts):
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    ln = math.dist((x0, y0), (x1, y1)) or 1.0
    return ((x1 - x0) / ln, (y1 - y0) / ln)


# ----------------------------------------------------------------------------- SVG writer
def write_svg(L, path):
    t = L.t
    W, H = L.canvas_w, L.canvas_h
    fonts = ", ".join(f"'{f}'" if " " in f else f for f in t["fonts"])
    out = []
    out.append(f'<?xml version="1.0" encoding="UTF-8"?>')
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
               f'font-family="{esc(fonts)}" data-skill-version="{SKILL_VERSION}" data-case-id="{esc(L.spec.get("case_id", ""))}">')
    out.append(f'<title>{esc(L.spec.get("title", "Mechanism / pathway diagram"))}</title>')
    out.append('<desc>Generated by bio-pathway-diagram skill. Groups: title, compartments, edges, nodes, legend. '
              'Each edge and node group carries data-* attributes for traceability to the mechanism spec.</desc>')
    # defs: markers (one per colour used)
    colours = sorted({ed["color"] for ed in L.edges})
    out.append("<defs>")
    for c in colours:
        cid = c.strip("#")
        out.append(f'<marker id="arrow-{cid}" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto" markerUnits="userSpaceOnUse">'
                   f'<path d="M0,0 L12,6 L0,12 z" fill="{c}"/></marker>')
        out.append(f'<marker id="hollow-{cid}" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto" markerUnits="userSpaceOnUse">'
                   f'<path d="M1,1 L11,6 L1,11 z" fill="#ffffff" stroke="{c}" stroke-width="1.4"/></marker>')
        out.append(f'<marker id="bar-{cid}" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto" markerUnits="userSpaceOnUse">'
                   f'<path d="M10,0 L10,12" stroke="{c}" stroke-width="3"/></marker>')
    out.append("</defs>")
    out.append(f'<rect id="background" x="0" y="0" width="{W}" height="{H}" fill="{t["colors"]["background"]}"/>')

    # title
    out.append('<g id="title">')
    out.append(f'<text x="{W/2}" y="34" text-anchor="middle" font-size="22" font-weight="600" fill="{t["colors"]["text"]}">{esc(L.spec.get("title", ""))}</text>')
    sub = L.spec.get("subtitle") or L.spec.get("case_id", "")
    out.append(f'<text x="{W/2}" y="56" text-anchor="middle" font-size="12" fill="#666">{esc(sub)}</text>')
    out.append("</g>")

    # compartments
    out.append('<g id="compartments">')
    for b in L.bands:
        out.append(f'<g id="compartment-{esc(b["id"])}" data-membrane="{"true" if b["membrane"] else "false"}">')
        x = t["canvas"]["margin"]
        w = W - 2 * x
        out.append(f'<rect x="{x}" y="{b["y"]}" width="{w}" height="{b["h"]}" fill="{b["fill"]}" stroke="{t["colors"]["compartment_stroke"]}" stroke-width="1" rx="6"/>')
        if b["membrane"]:
            y1, y2 = b["y"] + b["h"] / 2 - 5, b["y"] + b["h"] / 2 + 5
            out.append(f'<line x1="{x}" y1="{y1}" x2="{x+w}" y2="{y1}" stroke="{t["colors"]["membrane_line"]}" stroke-width="2"/>')
            out.append(f'<line x1="{x}" y1="{y2}" x2="{x+w}" y2="{y2}" stroke="{t["colors"]["membrane_line"]}" stroke-width="2"/>')
            out.append(f'<line x1="{x}" y1="{b["y"]+b["h"]/2}" x2="{x+w}" y2="{b["y"]+b["h"]/2}" stroke="{t["colors"]["membrane_line"]}" stroke-width="1" stroke-dasharray="3,5"/>')
        out.append(f'<text x="{x + 8}" y="{b["y"] + 16}" font-size="12" fill="{t["colors"]["compartment_label"]}">{esc(b["label"])}</text>')
        out.append("</g>")
    out.append("</g>")

    # edges
    out.append('<g id="edges">')
    for ed in L.edges:
        e, st = ed["e"], ed["style"]
        c = ed["color"]
        cid = c.strip("#")
        d = " ".join(("M" if i == 0 else "L") + f"{p[0]:.1f},{p[1]:.1f}" for i, p in enumerate(ed["pts"]))
        head = st.get("head", "arrow")
        marker = {"arrow": f"url(#arrow-{cid})", "hollow": f"url(#hollow-{cid})", "bar": f"url(#bar-{cid})"}.get(head, "")
        dash = f' stroke-dasharray="{st["dash"]}"' if st.get("dash") else ""
        mw = f' marker-end="{marker}"' if marker else ""
        sw = st.get("width") or t["confidence_width"].get(e.get("confidence", "medium"), 1.4)
        out.append(f'<g id="edge-{esc(e["id"])}" data-type="{esc(e["type"])}" data-from="{esc(e["from"])}" data-to="{esc(e["to"])}" '
                   f'data-source="{esc(e.get("source", {}).get("ref", ""))}" data-confidence="{esc(e.get("confidence", ""))}">')
        out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{sw}"{dash}{mw}/>')
        badge = st.get("badge")
        if badge and ed["badge"]:
            bx, by = ed["badge"]
            r = 9 if len(str(badge)) <= 1 else 11
            out.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{r}" fill="#ffffff" stroke="{c}" stroke-width="1.2"/>')
            out.append(f'<text x="{bx:.1f}" y="{by + 4:.1f}" text-anchor="middle" font-size="10" font-weight="700" fill="{c}">{esc(badge)}</text>')
        lab = e.get("label")
        if lab:
            lx, ly = ed["label"]
            wdt = text_width(lab, 11) + 8
            out.append(f'<rect x="{lx - wdt/2:.1f}" y="{ly - 9:.1f}" width="{wdt:.1f}" height="15" fill="{t["colors"]["edge_label_bg"]}" fill-opacity="0.9"/>')
            out.append(f'<text x="{lx:.1f}" y="{ly + 3:.1f}" text-anchor="middle" font-size="11" fill="{c}">{esc(lab)}</text>')
        out.append("</g>")
    out.append("</g>")

    # nodes
    out.append('<g id="nodes">')
    for nid, n in L.nodes.items():
        ent, tdef = n["ent"], t["types"].get(n["type"], t["types"]["protein"])
        x, y = n["cx"] - n["w"] / 2, n["cy"] - n["h"] / 2
        out.append(f'<g id="node-{esc(nid)}" data-type="{esc(n["type"])}" data-compartment="{esc(n["comp"])}" '
                   f'data-source="{esc((ent.get("source") or {}).get("ref", ""))}" data-confidence="{esc(ent.get("confidence", ""))}">')
        shape = tdef.get("shape", "rounded")
        stroke = tdef["stroke"]
        if shape == "ellipse":
            out.append(f'<ellipse cx="{n["cx"]:.1f}" cy="{n["cy"]:.1f}" rx="{n["w"]/2:.1f}" ry="{n["h"]/2:.1f}" fill="{n["fill"]}" stroke="{stroke}" stroke-width="{n["stroke_w"]}"/>')
        else:
            rx = {"rounded": 10, "stadium": n["h"] / 2, "rect": 0}.get(shape, 8)
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{n["w"]:.1f}" height="{n["h"]:.1f}" rx="{rx:.1f}" ry="{rx:.1f}" '
                       f'fill="{n["fill"]}" stroke="{stroke}" stroke-width="{n["stroke_w"]}"/>')
            if tdef.get("double"):
                out.append(f'<rect x="{x+4:.1f}" y="{y+4:.1f}" width="{n["w"]-8:.1f}" height="{n["h"]-8:.1f}" rx="6" fill="none" stroke="{stroke}" stroke-width="0.8"/>')
        if tdef.get("tm"):
            # transmembrane marker: small bars crossing the node's vertical centre
            out.append(f'<line x1="{x-6:.1f}" y1="{n["cy"]:.1f}" x2="{x:.1f}" y2="{n["cy"]:.1f}" stroke="{stroke}" stroke-width="2"/>')
            out.append(f'<line x1="{x+n["w"]:.1f}" y1="{n["cy"]:.1f}" x2="{x+n["w"]+6:.1f}" y2="{n["cy"]:.1f}" stroke="{stroke}" stroke-width="2"/>')
        fs = t["node"]["font_size"]
        italic = ' font-style="italic"' if tdef.get("italic") else ""
        total = len(n["lines"]) * t["node"]["line_h"]
        y0 = n["cy"] - total / 2 + t["node"]["line_h"] * 0.75
        for i, ln in enumerate(n["lines"]):
            out.append(f'<text x="{n["cx"]:.1f}" y="{y0 + i * t["node"]["line_h"]:.1f}" text-anchor="middle" font-size="{fs}"{italic} '
                       f'fill="{t["colors"]["text"]}">{esc(ln)}</text>')
        # optional data annotation (value shown under the name)
        ann = ent.get("annotation")
        if ann:
            out.append(f'<text x="{n["cx"]:.1f}" y="{y + n["h"] - 3:.1f}" text-anchor="middle" font-size="10" fill="#444">{esc(ann)}</text>')
        out.append("</g>")
    out.append("</g>")

    # legend
    lg = L.legend
    out.append('<g id="legend">')
    out.append(f'<rect x="{lg["x"]}" y="{lg["y"]}" width="{lg["w"]}" height="{lg["h"]}" fill="#ffffff" stroke="#bdbdbd" stroke-width="1" rx="6"/>')
    out.append(f'<text x="{lg["x"] + 12}" y="{lg["y"] + 16}" font-size="12" font-weight="700" fill="#333">'
               f'{esc("图例" if L.lang == "zh" else "Legend")}</text>')
    col_w = lg["w"] / lg["cols"]
    for i, (kind, obj, label) in enumerate(L.legend_entries):
        r, cidx = divmod(i, lg["cols"])
        cx = lg["x"] + cidx * col_w + 12
        cy = lg["y"] + 18 + r * lg["row_h"] + 14
        if kind == "node_type":
            out.append(f'<rect x="{cx}" y="{cy-10}" width="40" height="20" rx="{10 if obj.get("shape") in ("rounded","stadium") else (10 if obj.get("shape")=="ellipse" else 2)}" fill="{obj["fill"]}" stroke="{obj["stroke"]}" stroke-width="1.4"/>')
        elif kind == "edge_type":
            head = obj.get("head", "arrow")
            cid = obj.get("color", t["colors"]["edge"]).strip("#")
            marker = {"arrow": f"url(#arrow-{cid})", "hollow": f"url(#hollow-{cid})", "bar": f"url(#bar-{cid})"}.get(head, "")
            dash = f' stroke-dasharray="{obj["dash"]}"' if obj.get("dash") else ""
            mw = f' marker-end="{marker}"' if marker else ""
            out.append(f'<line x1="{cx}" y1="{cy}" x2="{cx+40}" y2="{cy}" stroke="{obj.get("color", t["colors"]["edge"])}" stroke-width="{obj.get("width", 1.6)}"{dash}{mw}/>')
            if obj.get("badge"):
                out.append(f'<circle cx="{cx+22}" cy="{cy}" r="{9 if len(str(obj["badge"])) <= 1 else 11}" fill="#ffffff" stroke="{obj.get("color", t["colors"]["edge"])}" stroke-width="1.2"/>')
                out.append(f'<text x="{cx+22}" y="{cy+4}" text-anchor="middle" font-size="10" font-weight="700" fill="{obj.get("color", t["colors"]["edge"])}">{esc(obj["badge"])}</text>')
        elif kind == "color_scale":
            nseg = 60
            for k in range(nseg):
                v = float(obj.get("min", 0)) + (float(obj.get("max", 1)) - float(obj.get("min", 0))) * k / (nseg - 1)
                out.append(f'<rect x="{cx + k*40/nseg:.2f}" y="{cy-6}" width="{40/nseg+0.3:.2f}" height="12" fill="{color_for_value(v, obj, t)}"/>')
            out.append(f'<text x="{cx-2}" y="{cy+4}" text-anchor="end" font-size="9" fill="#555">{esc(obj.get("min", 0))}</text>')
            out.append(f'<text x="{cx+44}" y="{cy+4}" font-size="9" fill="#555">{esc(obj.get("max", 1))}</text>')
            cx -= 20
        elif kind == "linewidth":
            out.append(f'<line x1="{cx}" y1="{cy}" x2="{cx+40}" y2="{cy}" stroke="#2b2b2b" stroke-width="{list(obj.get("map", {"high": 2.2}).values())[0] if isinstance(obj.get("map"), dict) and obj.get("map") else 1.6}"/>')
        elif kind == "size":
            out.append(f'<ellipse cx="{cx+20}" cy="{cy}" rx="18" ry="10" fill="#dbe9f9" stroke="#2f5f9e" stroke-width="1.2"/>')
        out.append(f'<text x="{cx+56 if kind != "color_scale" else cx+78}" y="{cy+4}" font-size="11" fill="#222">{esc(label)}</text>')
    ny = lg["y"] + 18 + lg["rows"] * lg["row_h"] + 10
    for note in lg["notes"]:
        out.append(f'<text x="{lg["x"] + 12}" y="{ny}" font-size="10" fill="#555">{esc(note)}</text>')
        ny += 15
    out.append("</g>")
    out.append("</svg>")
    Path(path).write_text("\n".join(out), encoding="utf-8")


# ----------------------------------------------------------------------------- matplotlib renderer (PNG/PDF)
def render_raster(L, path, dpi, tokens):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Ellipse, Rectangle, Circle, Polygon
    from matplotlib.path import Path as MPath
    from matplotlib.patches import PathPatch
    from matplotlib import font_manager

    t = tokens
    # font resolution: prefer a font that actually exists and covers CJK when needed
    wanted = t["fonts"]
    available = {f.name for f in font_manager.fontManager.ttflist}
    need_cjk = any(has_cjk(n["ent"]["label"]) for n in L.nodes.values()) or has_cjk(L.spec.get("title", "")) or L.lang == "zh"
    chosen = [f for f in wanted if f in available]
    if need_cjk:
        cjk_ok = [f for f in chosen if any(k in f for k in ("CJK", "YaHei", "PingFang", "WenQuanYi", "Hei", "Song", "Noto Sans SC", "Source Han"))]
        if not cjk_ok:
            L.warnings.append("NO_CJK_FONT: Chinese glyphs may render as boxes; set language='en' or install a CJK font")
    if not chosen:
        chosen = ["DejaVu Sans"]
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = chosen
    plt.rcParams["axes.unicode_minus"] = False
    resolved_font = font_manager.findfont(font_manager.FontProperties(family=chosen[0]))

    W, H = L.canvas_w, L.canvas_h
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)  # y down, same as SVG
    ax.axis("off")

    def rect(x, y, w, h, fc, ec, lw, radius=0.0, z=1):
        if radius > 0:
            p = FancyBboxPatch((x + radius, y + radius), max(0.1, w - 2 * radius), max(0.1, h - 2 * radius),
                               boxstyle=f"round,pad={radius}", fc=fc, ec=ec, lw=lw, zorder=z)
        else:
            p = Rectangle((x, y), w, h, fc=fc, ec=ec, lw=lw, zorder=z)
        ax.add_patch(p)

    def txt(x, y, s, fs, color, weight="normal", italic=False, ha="center", z=4):
        ax.text(x, y, s, fontsize=fs, color=color, fontweight=weight, ha=ha, va="center",
                fontstyle="italic" if italic else "normal", zorder=z)

    # bands (zorder 1)
    for b in L.bands:
        x = t["canvas"]["margin"]
        w = W - 2 * x
        rect(x, b["y"], w, b["h"], b["fill"], t["colors"]["compartment_stroke"], 1.0, radius=6, z=1)
        if b["membrane"]:
            for dy in (-5, 5):
                ax.plot([x, x + w], [b["y"] + b["h"] / 2 + dy] * 2, color=t["colors"]["membrane_line"], lw=2, zorder=1)
            ax.plot([x, x + w], [b["y"] + b["h"] / 2] * 2, color=t["colors"]["membrane_line"], lw=1, ls=(0, (3, 5)), zorder=1)
        txt(x + 8, b["y"] + 16, b["label"], 12, t["colors"]["compartment_label"], ha="left", z=1.5)

    # title
    txt(W / 2, 34, L.spec.get("title", ""), 22, t["colors"]["text"], weight="bold")
    txt(W / 2, 56, L.spec.get("subtitle") or L.spec.get("case_id", ""), 12, "#666")

    def draw_head(p, d, head, color, lw, z=2.2):
        (x, y), (ux, uy) = p, d
        s = 11 + lw
        if head == "arrow":
            ax.add_patch(Polygon([(x, y), (x - ux * s - uy * s * 0.45, y - uy * s + ux * s * 0.45),
                                  (x - ux * s + uy * s * 0.45, y - uy * s - ux * s * 0.45)], closed=True, fc=color, ec=color, zorder=z))
        elif head == "hollow":
            ax.add_patch(Polygon([(x, y), (x - ux * s - uy * s * 0.45, y - uy * s + ux * s * 0.45),
                                  (x - ux * s + uy * s * 0.45, y - uy * s - ux * s * 0.45)], closed=True, fc="white", ec=color, lw=1.4, zorder=z))
        elif head == "bar":
            ax.plot([x - uy * 7, x + uy * 7], [y + ux * 7, y - ux * 7], color=color, lw=max(3, lw + 1), zorder=z)

    # edges (zorder 2)
    for ed in L.edges:
        e, st = ed["e"], ed["style"]
        c = ed["color"]
        lw = st.get("width") or t["confidence_width"].get(e.get("confidence", "medium"), 1.4)
        pts = ed["pts"]
        ls = (0, tuple(float(v) for v in st["dash"].split(","))) if st.get("dash") else "-"
        # shorten last segment so the head sits on the node border
        (x0, y0), (x1, y1) = pts[-2], pts[-1]
        ux, uy = end_direction(pts)
        end = (x1 - ux * (6 if st.get("head") in ("arrow", "hollow") else 2), y1 - uy * (6 if st.get("head") in ("arrow", "hollow") else 2))
        body = pts[:-1] + [end]
        xs, ys = zip(*body)
        ax.plot(xs, ys, color=c, lw=lw, ls=ls, solid_capstyle="butt", zorder=2)
        if st.get("head", "arrow") != "none":
            draw_head(end, (ux, uy), st.get("head", "arrow"), c, lw)
        if st.get("badge") and ed["badge"]:
            bx, by = ed["badge"]
            r = 9 if len(str(st["badge"])) <= 1 else 11
            ax.add_patch(Circle((bx, by), r, fc="white", ec=c, lw=1.2, zorder=2.5))
            txt(bx, by + 0.5, st["badge"], 10, c, weight="bold", z=2.6)
        if e.get("label"):
            lx, ly = ed["label"]
            ax.text(lx, ly, e["label"], fontsize=11, color=c, ha="center", va="center", zorder=2.6,
                    bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.9))

    # nodes (zorder 3)
    for nid, n in L.nodes.items():
        ent, tdef = n["ent"], t["types"].get(n["type"], t["types"]["protein"])
        x, y = n["cx"] - n["w"] / 2, n["cy"] - n["h"] / 2
        shape = tdef.get("shape", "rounded")
        if shape == "ellipse":
            ax.add_patch(Ellipse((n["cx"], n["cy"]), n["w"], n["h"], fc=n["fill"], ec=tdef["stroke"], lw=n["stroke_w"], zorder=3))
        else:
            radius = {"rounded": 10, "stadium": n["h"] / 2, "rect": 0}.get(shape, 8)
            rect(x, y, n["w"], n["h"], n["fill"], tdef["stroke"], n["stroke_w"], radius=radius, z=3)
            if tdef.get("double"):
                rect(x + 4, y + 4, n["w"] - 8, n["h"] - 8, "none", tdef["stroke"], 0.8, radius=6, z=3.1)
        if tdef.get("tm"):
            ax.plot([x - 6, x], [n["cy"]] * 2, color=tdef["stroke"], lw=2, zorder=3.2)
            ax.plot([x + n["w"], x + n["w"] + 6], [n["cy"]] * 2, color=tdef["stroke"], lw=2, zorder=3.2)
        total = len(n["lines"]) * t["node"]["line_h"]
        y0 = n["cy"] - total / 2 + t["node"]["line_h"] * 0.75
        for i, ln in enumerate(n["lines"]):
            txt(n["cx"], y0 + i * t["node"]["line_h"], ln, t["node"]["font_size"], t["colors"]["text"],
                italic=bool(tdef.get("italic")), z=3.5)
        if ent.get("annotation"):
            txt(n["cx"], y + n["h"] - 3, ent["annotation"], 10, "#444", z=3.5)

    # legend (zorder 5)
    lg = L.legend
    rect(lg["x"], lg["y"], lg["w"], lg["h"], "white", "#bdbdbd", 1.0, radius=6, z=5)
    txt(lg["x"] + 12, lg["y"] + 16, "图例" if L.lang == "zh" else "Legend", 12, "#333", weight="bold", ha="left", z=5.5)
    col_w = lg["w"] / lg["cols"]
    for i, (kind, obj, label) in enumerate(L.legend_entries):
        r, cidx = divmod(i, lg["cols"])
        cx = lg["x"] + cidx * col_w + 12
        cy = lg["y"] + 18 + r * lg["row_h"] + 14
        if kind == "node_type":
            shp = obj.get("shape", "rounded")
            if shp == "ellipse":
                ax.add_patch(Ellipse((cx + 20, cy), 40, 20, fc=obj["fill"], ec=obj["stroke"], lw=1.4, zorder=5.5))
            else:
                rect(cx, cy - 10, 40, 20, obj["fill"], obj["stroke"], 1.4, radius=10 if shp != "rect" else 2, z=5.5)
        elif kind == "edge_type":
            head = obj.get("head", "arrow")
            c = obj.get("color", t["colors"]["edge"])
            lw = obj.get("width", 1.6)
            ls = (0, tuple(float(v) for v in obj["dash"].split(","))) if obj.get("dash") else "-"
            ex = cx + 40 - (6 if head in ("arrow", "hollow") else 2)
            ax.plot([cx, ex], [cy, cy], color=c, lw=lw, ls=ls, zorder=5.5)
            if obj.get("badge"):
                br = 9 if len(str(obj["badge"])) <= 1 else 11
                ax.add_patch(Circle((cx + 22, cy), br, fc="white", ec=c, lw=1.2, zorder=5.7))
                txt(cx + 22, cy + 0.5, obj["badge"], 10, c, weight="bold", z=5.8)
            if head != "none":
                draw_head((ex, cy), (1, 0), head, c, lw, z=5.6)
        elif kind == "color_scale":
            nseg = 60
            for k in range(nseg):
                v = float(obj.get("min", 0)) + (float(obj.get("max", 1)) - float(obj.get("min", 0))) * k / (nseg - 1)
                rect(cx + k * 40 / nseg, cy - 6, 40 / nseg + 0.3, 12, color_for_value(v, obj, t), "none", 0, z=5.5)
            txt(cx - 2, cy, str(obj.get("min", 0)), 9, "#555", ha="right", z=5.6)
            txt(cx + 44, cy, str(obj.get("max", 1)), 9, "#555", ha="left", z=5.6)
            cx -= 20
        elif kind == "linewidth":
            vals = list(obj.get("map", {"high": 2.2}).values()) if isinstance(obj.get("map"), dict) else [1.6]
            ax.plot([cx, cx + 40], [cy, cy], color="#2b2b2b", lw=vals[0] if vals else 1.6, zorder=5.5)
        elif kind == "size":
            ax.add_patch(Ellipse((cx + 20, cy), 36, 20, fc="#dbe9f9", ec="#2f5f9e", lw=1.2, zorder=5.5))
        txt(cx + (78 if kind == "color_scale" else 56), cy, label, 11, "#222", ha="left", z=5.6)
    ny = lg["y"] + 18 + lg["rows"] * lg["row_h"] + 10
    for note in lg["notes"]:
        txt(lg["x"] + 12, ny, note, 10, "#555", ha="left")
        ny += 15

    fig.savefig(path, dpi=dpi, facecolor=t["colors"]["background"])
    plt.close(fig)
    return resolved_font


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True, help="mechanism spec JSON (see references/spec_schema.md)")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--name", default=None, help="base name of output files (default: spec case_id or 'diagram')")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--pdf", action="store_true")
    ap.add_argument("--no-svg", action="store_true")
    ap.add_argument("--dpi", type=int, default=200)
    a = ap.parse_args()

    spec = load_json(a.spec)
    tokens = load_json(REF / "style_tokens.json")
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = a.name or spec.get("case_id") or Path(a.spec).stem
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name))

    L = Layout(spec, tokens).finalize()
    checks = {"skill_version": SKILL_VERSION, "canvas_px": [L.canvas_w, L.canvas_h], "dpi": a.dpi,
              "files": {}, "layout_warnings": L.warnings, "fonts": {}}

    if not a.no_svg:
        p = out / f"{name}.svg"
        write_svg(L, p)
        import xml.etree.ElementTree as ET
        root = ET.parse(p).getroot()
        groups = {g.get("id") for g in root.iter() if g.tag.endswith("g") and g.get("id")}
        checks["files"]["svg"] = {"path": str(p), "bytes": p.stat().st_size,
                                  "xml_valid": True,
                                  "groups": sorted(groups),
                                  "edge_groups": len([g for g in groups if g.startswith("edge-")]),
                                  "node_groups": len([g for g in groups if g.startswith("node-")])}
    try:
        import matplotlib  # noqa: F401
        has_mpl = True
    except Exception as ex:
        has_mpl = False
        checks["layout_warnings"].append(f"matplotlib unavailable ({ex}); PNG/PDF not rendered")
    if has_mpl and (a.png or a.pdf):
        if a.png:
            p = out / f"{name}.png"
            font = render_raster(L, p, a.dpi, tokens)
            from PIL import Image  # matplotlib ships Pillow
            with Image.open(p) as im:
                checks["files"]["png"] = {"path": str(p), "bytes": p.stat().st_size, "pixels": list(im.size), "dpi": a.dpi,
                                          "font_family": font}
        if a.pdf:
            p = out / f"{name}.pdf"
            font = render_raster(L, p, a.dpi, tokens)
            checks["files"]["pdf"] = {"path": str(p), "bytes": p.stat().st_size, "page_px_at_dpi": [L.canvas_w, L.canvas_h],
                                      "vector": True, "font_family": font}
    checks["counts"] = {"entities": len(L.nodes), "edges": len(L.edges), "compartments": len(L.bands),
                        "legend_entries": len(L.legend_entries)}
    checks["edge_types_used"] = sorted({ed["e"]["type"] for ed in L.edges})
    checks["node_types_used"] = sorted({n["type"] for n in L.nodes.values()})
    (out / "export_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "out_dir": str(out), "name": name, "counts": checks["counts"],
                      "warnings": L.warnings}, ensure_ascii=False))


if __name__ == "__main__":
    main()
