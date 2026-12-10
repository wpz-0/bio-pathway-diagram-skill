#!/usr/bin/env python3
"""
draw.py - ONE tolerant command: mechanism spec (or chart spec, or an edit of an existing
SVG/draw.io source) -> layered editable SVG + real PNG/PDF + tables + reports + result.json.

It never refuses a spec for a cosmetic reason. It fills defaults, normalises common synonyms,
fixes what can be fixed safely (each fix is reported), drops only what cannot be drawn, and
always leaves a result.json in --out-dir.

  python3 draw.py --spec /app/work/<case_id>.spec.json --case-json /input/case.json \
                 --out-dir /app/output [--name <case_id>] [--dpi 200] [--no-raster]

Minimal mechanism spec (everything else is optional):
  {"case_id": "...", "title": "...",
   "entities": [{"label": "EGFR", "type": "receptor", "compartment": "membrane", "quote": "..."}],
   "edges":    [{"from": "EGFR", "to": "GRB2", "type": "activates", "quote": "..."}]}
Accepted aliases: entity  id/name/label, kind/role/type, location/compartment, source as a string
                 edge    from/source/subject, to/target/object, relation/kind/type, quote/source
Edge types (canonical): binds activates inhibits phosphorylates ubiquitinates recruits translocates
                 converts regulates_expression unknown. Verbs such as promotes/blocks/促进/抑制
                 are mapped automatically; hedged verbs (may, might, 可能, 推测) become unknown.

Chart spec: {"case_id","title","chart_type":"bar|line","x_label","y_label","x_categories":[..],
             "series":[{"label","x":[..],"y":[..]}],"errors":{...},"source":"where the numbers are"}

Edit of a provided source: python3 draw.py --edit-source /input/figure.svg --replace "old" "new"
                 (or call scripts/edit_svg_text.py directly)
"""
import argparse
import datetime as _dt
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = "1.1.0"

CANON = ["binds", "activates", "inhibits", "phosphorylates", "ubiquitinates", "recruits",
         "translocates", "converts", "regulates_expression", "unknown"]
EDGE_ALIAS = {
    "promotes": "activates", "induces": "activates", "stimulates": "activates", "upregulates": "activates",
    "enhances": "activates", "positive regulation": "activates", "activates/promotes": "activates",
    "arrow": "activates", "activation": "activates", "stimulation": "activates",
    "represses": "inhibits", "blocks": "inhibits", "suppresses": "inhibits", "downregulates": "inhibits",
    "inhibition": "inhibits", "tbar": "inhibits", "negative regulation": "inhibits", "inactivates": "inhibits",
    "phosphorylation": "phosphorylates", "ubiquitination": "ubiquitinates", "ubiquitylates": "ubiquitinates",
    "recruitment": "recruits", "recruits/activates": "recruits",
    "translocation": "translocates", "transport": "translocates", "transports": "translocates",
    "conversion": "converts", "catalyzes": "converts", "converts into": "converts",
    "expression": "regulates_expression", "transcribes": "regulates_expression", "tf->gene": "regulates_expression",
    "dashed arrow": "recruits", "bind": "binds", "binding": "binds", "interaction": "binds", "complex": "binds",
    "unconfirmed": "unknown", "not confirmed": "unknown", "unclear": "unknown", "?": "unknown",
    "激活": "activates", "促进": "activates", "上调": "activates", "诱导": "activates", "刺激": "activates",
    "抑制": "inhibits", "下调": "inhibits", "阻断": "inhibits", "负调控": "inhibits",
    "磷酸化": "phosphorylates", "泛素化": "ubiquitinates", "募集": "recruits", "招募": "recruits",
    "转运": "translocates", "易位": "translocates", "催化": "converts", "转化": "converts",
    "转录": "regulates_expression", "结合": "binds", "未知": "unknown", "可能": "unknown",
    "形成复合物": "binds", "复合物": "binds", "互作": "binds", "相互作用": "binds", "转录激活": "regulates_expression",
    "转录抑制": "regulates_expression", "调控表达": "regulates_expression", "降解": "inhibits", "去磷酸化": "inhibits",
    "稳定": "activates", "释放": "activates", "切割": "converts", "水解": "converts", "化": "converts",
}
HEDGE = re.compile(r"\b(may|might|possibly|putative|putatively|thought to|proposed|unclear|unconfirmed)\b|可能|推测|尚未|有待", re.I)
NODE_TYPES = ["protein", "gene", "complex", "ligand", "receptor", "cell", "process", "molecule", "other"]
NODE_ALIAS = {
    "transcription factor": "protein", "tf": "protein", "kinase": "protein", "enzyme": "protein",
    "channel": "receptor", "transporter": "receptor", "transmembrane": "receptor", "co-receptor": "receptor",
    "small molecule": "ligand", "metabolite": "molecule", "drug": "molecule", "compound": "molecule",
    "dna": "gene", "mrna": "gene", "transcript": "gene", "protein complex": "complex",
    "cell type": "cell", "cellline": "cell", "tissue": "cell", "pathway": "process", "process ": "process",
    "organic": "other", "生物": "other",
}
COMPS = ["extracellular", "membrane", "cytosol", "nucleus", "mitochondrion", "endosome", "other"]
COMP_ALIAS = {
    "extracellular space": "extracellular", "outside": "extracellular", "extra": "extracellular",
    "plasma membrane": "membrane", "cell membrane": "membrane", "membran": "membrane", "transmembrane": "membrane",
    "cytoplasm": "cytosol", "cytosolic": "cytosol", "cyto": "cytosol",
    "nuclear": "nucleus", "nucle": "nucleus", "mitochondria": "mitochondrion", "mito": "mitochondrion",
    "endosomal": "endosome", "endosom": "endosome", "胞外": "extracellular", "细胞膜": "membrane",
    "细胞质": "cytosol", "胞质": "cytosol", "细胞核": "nucleus", "线粒体": "mitochondrion",
}
COMP_LABEL_ZH = {"extracellular": "细胞外", "membrane": "细胞膜", "cytosol": "细胞质", "nucleus": "细胞核",
                 "mitochondrion": "线粒体", "endosome": "内体", "other": "其他"}
COMP_FILL = {"extracellular": "#f3f7fc", "membrane": "#fff6dc", "cytosol": "#f7f7f7",
             "nucleus": "#eef8f0", "mitochondrion": "#fdf0f4", "endosome": "#f4f0fa", "other": "#f7f7f7"}
NODE_STYLE = {  # fill, stroke, shape
    "protein": ("#dbe9f7", "#2166ac", "round"), "gene": ("#fff3c2", "#a07d00", "rect"),
    "complex": ("#efe1f7", "#762a83", "stadium"), "ligand": ("#fde6d6", "#d95f02", "ellipse"),
    "receptor": ("#d9f0d9", "#1b7837", "round"), "cell": ("#ffffff", "#555555", "rect"),
    "process": ("#eeeeee", "#4d4d4d", "hex"), "molecule": ("#fde6d6", "#d95f02", "ellipse"),
    "other": ("#ffffff", "#777777", "round"),
}
TYPE_LABEL = {"protein": "Protein", "gene": "Gene / DNA (italic)", "complex": "Protein complex",
              "ligand": "Ligand", "receptor": "Transmembrane receptor", "cell": "Cell type",
              "process": "Process", "molecule": "Small molecule / metabolite", "other": "Other entity"}
EDGE_LABEL = {"binds": "binds (physical interaction, no arrowhead)", "activates": "activates / promotes",
              "inhibits": "inhibits / represses", "phosphorylates": "phosphorylates (P)",
              "ubiquitinates": "ubiquitinates (Ub)", "recruits": "recruits (dashed)",
              "translocates": "translocates (thick)", "converts": "converts / catalyzes (dotted)",
              "regulates_expression": "regulates expression (TF -> gene)",
              "unknown": "unknown / unconfirmed (grey dashed, ?)"}
CONF_W = {"high": 2.2, "medium": 1.4, "low": 1.0}
ZH = {"title_legend": "图例", "note": "说明", "unknown": "未知", "no_data": "（无数据）"}


# --------------------------------------------------------------------------- helpers
def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(s)).strip("_")
    return s or "x"


def norm_key(s):
    return re.sub(r"[\s\-–_/]+", "", str(s)).lower()


def as_source(x):
    if isinstance(x, dict):
        return {"ref": str(x.get("ref") or x.get("locator") or ""), "quote": str(x.get("quote") or x.get("text") or "")}
    if isinstance(x, str) and x.strip():
        return {"ref": "", "quote": x.strip()}
    return None


def color_for(value, lo, hi):
    t = 0.5 if value is None else max(0.0, min(1.0, (float(value) - lo) / (hi - lo if hi != lo else 1)))
    neg, pos, mid = (33, 102, 172), (178, 24, 43), (255, 255, 255)
    c = [round(neg[i] + (mid[i] - neg[i]) * t * 2) if t < 0.5 else round(mid[i] + (pos[i] - mid[i]) * (t - 0.5) * 2) for i in range(3)]
    return "#%02x%02x%02x" % tuple(c)


# --------------------------------------------------------------------------- normalise
def normalise(spec, fixes, warnings, dropped):
    out = {"case_id": str(spec.get("case_id") or spec.get("id") or "case"),
           "title": str(spec.get("title") or spec.get("name") or out_title(spec)),
           "subtitle": str(spec.get("subtitle") or ""), "language": "zh" if str(spec.get("language", "")).lower().startswith("zh") else "en",
           "entities": [], "edges": [], "encodings": spec.get("encodings") or {},
           "legend_notes": [str(x) for x in (spec.get("legend_notes") or [])],
           "uncertainty": [str(x) for x in (spec.get("uncertainty") or [])],
           "material_missing": [str(x) for x in (spec.get("material_missing") or [])]}
    by_ref = {}
    for i, e in enumerate(spec.get("entities") or []):
        if not isinstance(e, dict):
            if e is not None:
                e = {"label": str(e)}
            else:
                continue
        label = e.get("label") or e.get("name") or e.get("text") or e.get("id") or f"entity_{i+1}"
        eid = str(e.get("id") or slug(label))
        if eid in {x["id"] for x in out["entities"]}:
            eid = f"{eid}_{i+1}"
            fixes.append(f"entity '{label}': duplicate id renamed to {eid}")
        ty = str(e.get("type") or e.get("kind") or e.get("role") or "protein").strip().lower()
        ty = NODE_ALIAS.get(ty, ty if ty in NODE_TYPES else "protein")
        comp = str(e.get("compartment") or e.get("location") or e.get("region") or "cytosol").strip().lower()
        comp = COMP_ALIAS.get(comp, comp if comp in COMPS else "cytosol")
        if ty == "receptor" and comp != "membrane":
            fixes.append(f"entity '{label}': receptor moved from '{comp}' to 'membrane'")
            comp = "membrane"
        src = as_source(e.get("source") or e.get("quote") or e.get("evidence"))
        if not src:
            warnings.append(f"entity '{label}' has no source quote")
            src = {"ref": "", "quote": ""}
        ent = {"id": eid, "label": str(label), "type": ty, "compartment": comp, "source": src,
               "confidence": str(e.get("confidence") or "medium").lower(),
               "data": e.get("data") if isinstance(e.get("data"), dict) else {}}
        if e.get("annotation"):
            ent["annotation"] = str(e["annotation"])
        if e.get("state") or e.get("modification"):
            ent["annotation"] = str(e.get("state") or e.get("modification"))
        out["entities"].append(ent)
        by_ref[norm_key(eid)] = ent
        by_ref.setdefault(norm_key(label), ent)
    for i, d in enumerate(spec.get("edges") or []):
        if not isinstance(d, dict):
            continue
        a = d.get("from") or d.get("source") or d.get("subject") or d.get("actor") or d.get("src")
        b = d.get("to") or d.get("target") or d.get("object") or d.get("dest") or d.get("dst")
        ea, eb = by_ref.get(norm_key(a)), by_ref.get(norm_key(b))
        if ea is None or eb is None:
            dropped.append(f"edge {i+1} ({a!r} -> {b!r}) dropped: endpoint is not a defined entity")
            continue
        rel = str(d.get("type") or d.get("relation") or d.get("kind") or d.get("interaction") or "unknown").strip()
        et = EDGE_ALIAS.get(rel.lower(), rel.lower() if rel.lower() in CANON else None)
        if et is None:  # longest synonym contained in the relation text wins
            cands = sorted((k for k in EDGE_ALIAS if k in rel.lower()), key=len, reverse=True)
            et = EDGE_ALIAS[cands[0]] if cands else "unknown"
            fixes.append(f"edge {ea['label']} -> {eb['label']}: relation {rel!r} mapped to '{et}'")
        src = as_source(d.get("source") or d.get("quote") or d.get("evidence"))
        hedge = HEDGE.search(" ".join([rel, str(d.get("label") or "")]))
        if hedge and et not in ("unknown", "binds"):
            fixes.append(f"edge {ea['label']} -> {eb['label']}: hedged wording ({hedge.group(0)!r}) -> 'unknown', confidence 'low'")
            et, conf = "unknown", "low"
        else:
            conf = str(d.get("confidence") or "medium").lower()
        if et == "unknown":
            conf = "low"
        if ea is eb:
            dropped.append(f"self-loop on {ea['label']} dropped")
            continue
        ed = {"id": str(d.get("id") or f"e{i+1}"), "from": ea["id"], "to": eb["id"], "type": et,
              "confidence": conf if conf in CONF_W else "medium",
              "source": src or {"ref": "", "quote": ""}}
        if not src:
            warnings.append(f"edge {ea['label']} -> {eb['label']} has no source quote")
        if d.get("label"):
            ed["label"] = str(d["label"])[:24]
        if any((x["from"], x["to"], x["type"]) == (ed["from"], ed["to"], ed["type"]) for x in out["edges"]):
            fixes.append(f"duplicate edge {ea['label']} -> {eb['label']} ({et}) merged")
            continue
        out["edges"].append(ed)
    order = [c for c in (spec.get("compartment_order") or COMPS) if c in COMPS]
    used = {e["compartment"] for e in out["entities"]}
    out["compartment_order"] = [c for c in order if c in used] + [c for c in COMPS if c in used and c not in order]
    return out


def out_title(spec):
    return "Mechanism diagram"


# --------------------------------------------------------------------------- layout + primitives
class Canvas:
    def __init__(self, w, h):
        self.w, self.h, self.p = w, h, []

    def rect(self, x, y, w, h, fill, stroke="none", sw=1, rx=0, attrs=None):
        self.p.append(("rect", x, y, w, h, fill, stroke, sw, rx, attrs or {}))

    def ellipse(self, cx, cy, rx, ry, fill, stroke="none", sw=1, attrs=None):
        self.p.append(("ellipse", cx, cy, rx, ry, fill, stroke, sw, attrs or {}))

    def line(self, x1, y1, x2, y2, stroke="#333", sw=1.6, dash=None, attrs=None):
        self.p.append(("line", x1, y1, x2, y2, stroke, sw, dash, attrs or {}))

    def poly(self, pts, stroke="none", sw=1, fill="none", dash=None, attrs=None):
        self.p.append(("poly", pts, stroke, sw, fill, dash, attrs or {}))

    def text(self, x, y, s, size=13, anchor="start", fill="#1a1a1a", weight="normal", style="normal", attrs=None):
        self.p.append(("text", x, y, str(s), size, anchor, fill, weight, style, attrs or {}))


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def wrap(label, n=22):
    s = str(label)
    if len(s) <= n or " " not in s:
        return [s]
    words, lines, cur = s.split(" "), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > n:
            lines.append(cur)
            cur = w
        else:
            cur = w if not cur else cur + " " + w
    lines.append(cur)
    return lines[:2] if len(lines) > 2 else lines


def compute_ranks(ents, edges):
    """Longest-path ranks on the graph with feedback edges removed (DFS back-edges),
    so cycles do not push nodes into wrong columns."""
    from collections import deque
    ids = [e["id"] for e in ents]
    succ = {i: [] for i in ids}
    for d in edges:
        if d["from"] != d["to"]:
            succ[d["from"]].append(d["to"])
    color = {i: 0 for i in ids}
    back = set()

    def dfs(root):
        stack = [(root, iter(succ[root]))]
        color[root] = 1
        while stack:
            u, it = stack[-1]
            for v in it:
                if color[v] == 1:
                    back.add((u, v))
                elif color[v] == 0:
                    color[v] = 1
                    stack.append((v, iter(succ[v])))
                    break
            else:
                color[u] = 2
                stack.pop()

    for i in ids:
        if color[i] == 0:
            dfs(i)
    dag = {i: [] for i in ids}
    indeg = {i: 0 for i in ids}
    for d in edges:
        u, v = d["from"], d["to"]
        if u != v and (u, v) not in back and v not in dag[u]:
            dag[u].append(v)
            indeg[v] += 1
    q = deque([i for i in ids if indeg[i] == 0])
    order = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in dag[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    for i in ids:
        if i not in order:
            order.append(i)
    rank = {i: 0 for i in ids}
    for u in order:
        for v in dag[u]:
            rank[v] = max(rank[v], rank[u] + 1)
    return rank, back


def render(spec):
    zh = spec["language"] == "zh"
    ents, edges = spec["entities"], spec["edges"]
    by_id = {e["id"]: e for e in ents}
    rank, back = compute_ranks(ents, edges)
    max_rank = max(rank.values()) if rank else 0
    MAXCOL = 7  # columns per row block; long chains wrap to the next row instead of growing endlessly wide
    column = {i: rank[i] % MAXCOL for i in rank}
    row = {i: rank[i] // MAXCOL for i in rank}
    ncols = min(max_rank, MAXCOL - 1) + 1
    nrows = max_rank // MAXCOL + 1 if rank else 1
    col_w = [0] * ncols
    lines_of = {}
    for e in ents:
        ls = wrap(e["label"])
        lines_of[e["id"]] = ls
        w = max(9.5 * len(l) for l in ls) + 26
        col_w[column[e["id"]]] = max(col_w[column[e["id"]]], w)
    GAP = 78
    x0, y0 = 56, 92
    col_x = []
    x = x0
    for w in col_w:
        col_x.append(x)
        x += w + GAP
    nw = {e["id"]: max(9.5 * len(l) for l in lines_of[e["id"]]) + 26 for e in ents}
    bands = []
    y = y0
    for r in range(nrows):
        for c in spec["compartment_order"]:
            members = [e for e in ents if e["compartment"] == c and row[e["id"]] == r]
            if not members and r > 0:
                continue  # later rows only draw the compartments they use
            n_per_rank = {}
            for e in members:
                n_per_rank[column[e["id"]]] = n_per_rank.get(column[e["id"]], 0) + 1
            stack = max(n_per_rank.values()) if n_per_rank else 1
            h = max(120, stack * 62 + 58)
            bands.append({"comp": c, "y": y, "h": h, "members": members, "row": r})
            y += h + 10
        y += 26  # gap between row blocks
    pos = {}
    for b in bands:
        counter = {}
        for e in b["members"]:
            r = column[e["id"]]
            k = counter.get(r, 0)
            counter[r] = k + 1
            n = len([m for m in b["members"] if column[m["id"]] == r])
            cy = b["y"] + b["h"] / 2 + (k - (n - 1) / 2) * 62
            w = nw[e["id"]]
            pos[e["id"]] = (col_x[r] + (col_w[r] - w) / 2, cy - 20, w, 40)
    enc = spec["encodings"] if isinstance(spec["encodings"], dict) else {}
    color_enc = enc.get("color") if isinstance(enc.get("color"), dict) else None
    lo = hi = None
    if color_enc:
        field = color_enc.get("field")
        vals = []
        for e in ents:
            v = (e.get("data") or {}).get(field, e.get(field)) if field else None
            if isinstance(v, (int, float)):
                vals.append(v)
        if color_enc.get("scale") == "diverging":
            m = max([abs(v) for v in vals] + [0.5])
            lo, hi = color_enc.get("min", -m), color_enc.get("max", m)
        else:
            lo, hi = color_enc.get("min", min(vals) if vals else -1), color_enc.get("max", max(vals) if vals else 1)
        if lo == hi:
            lo, hi = lo - 1, hi + 1
    lw_enc = enc.get("linewidth") if isinstance(enc.get("linewidth"), dict) else None
    used_nodes, used_edges = [], []
    for e in ents:
        if e["type"] not in used_nodes:
            used_nodes.append(e["type"])
    for d in edges:
        if d["type"] not in used_edges:
            used_edges.append(d["type"])
    lg_items = len(used_nodes) + len(used_edges) + (1 if color_enc else 0) + (1 if lw_enc else 0) + len(spec["legend_notes"])
    ncol = 3 if lg_items > 8 else 2
    lg_rows = math.ceil(max(1, lg_items) / ncol)
    LG_H = 34 + lg_rows * 24 + 20
    plot_w = (col_x[-1] + col_w[-1] if col_x else 600) + 40
    W = max(plot_w + 72, 760)
    H = y + LG_H + 46
    C = Canvas(W, H)
    C.text(W / 2, 38, spec["title"], 20, "middle", "#111", "bold", attrs={"id": "title"})
    C.text(W / 2, 60, spec["subtitle"], 12, "middle", "#666", attrs={"id": "subtitle"})
    for b in bands:
        label = COMP_LABEL_ZH[b["comp"]] if zh else b["comp"].replace("_", " ")
        C.rect(26, b["y"], W - 52, b["h"], COMP_FILL[b["comp"]], "#c9c9c9", 1, 8, {"id": f"compartment-{b['comp']}", "data-compartment": b["comp"]})
        C.text(38, b["y"] + 20, label, 13, "start", "#555", attrs={"id": f"compartment-label-{b['comp']}"})
        if b["comp"] == "membrane":
            my = b["y"] + b["h"] / 2
            C.line(26, my - 7, W - 26, my - 7, "#d9b36c", 2, "10 5", {"id": "membrane-bilayer-outer"})
            C.line(26, my + 7, W - 26, my + 7, "#d9b36c", 2, "10 5", {"id": "membrane-bilayer-inner"})

    def hits(x, y1, y2, skip):
        for eid, (x_, y_, w_, h_) in pos.items():
            if eid in skip:
                continue
            if x_ - 8 <= x <= x_ + w_ + 8 and not (y2 < y_ - 8 or y1 > y_ + h_ + 8):
                return True
        return False

    def hits_h(y, x1, x2, skip):
        """Does a horizontal segment at height y from x1 to x2 cross any other node?"""
        for eid, (x_, y_, w_, h_) in pos.items():
            if eid in skip:
                continue
            if not (x_ + w_ + 8 < x1 or x_ - 8 > x2) and not (y < y_ - 8 or y > y_ + h_ + 8):
                return True
        return False

    def free_x(cands, y1, y2, skip):
        for x in cands:
            if not hits(x, y1, y2, skip):
                return x
        return max(cands, key=lambda x: abs(x - cands[0]))

    def route(d):
        """Return (points, end_direction, label_point) for one edge, avoiding other nodes."""
        a, b = by_id[d["from"]], by_id[d["to"]]
        ax, ay, aw, ah = pos[a["id"]]
        bx, by_, bw, bh = pos[b["id"]]
        acx, acy, bcx, bcy = ax + aw / 2, ay + ah / 2, bx + bw / 2, by_ + bh / 2
        skip = {a["id"], b["id"]}
        ra, rb = rank[a["id"]], rank[b["id"]]
        ca, cb = column[a["id"]], column[b["id"]]
        if rb > ra and bx >= ax + aw - 1:  # forward: leave the right side, enter the left side
            if not hits_h(acy, ax + aw, bx, skip) and abs(acy - bcy) < 3:
                return [(ax + aw, acy), (bx, bcy)], (1, 0), ((ax + aw + bx) / 2, acy - 7)
            if cb == ca + 1:  # adjacent columns: travel only inside the gap between them
                mx = (ax + aw + bx) / 2
                return [(ax + aw, acy), (mx, acy), (mx, bcy), (bx, bcy)], (1, 0), (mx, min(acy, bcy) - 7 if abs(acy - bcy) < 60 else (acy + bcy) / 2 - 7)
            # several columns apart: use a free horizontal lane so no intermediate node is crossed
            mx = col_x[ca] + col_w[ca] + 14
            lanes = [acy] + [bd["y"] + 8 for bd in bands] + [bd["y"] + bd["h"] - 8 for bd in bands]
            ly = next((c for c in lanes if not hits_h(c, mx, bx - 14, skip)), acy)
            if abs(ly - acy) < 1 and abs(acy - bcy) < 3:
                return [(ax + aw, acy), (mx, acy), (mx, bcy), (bx - 14, bcy), (bx, bcy)], (1, 0), (mx, acy - 7)
            return [(ax + aw, acy), (mx, acy), (mx, ly), (bx - 14, ly), (bx - 14, bcy), (bx, bcy)], (1, 0), ((mx + bx - 14) / 2, ly - 7)
        if rb > ra:  # continues on the next row block: leave the bottom, enter the top of the target
            my = (ay + ah + by_) / 2
            if not hits_h(my, min(acx, bcx), max(acx, bcx), skip) and not hits(acx, ay + ah, my, skip) and not hits(bcx, my, by_, skip):
                return [(acx, ay + ah), (acx, my), (bcx, my), (bcx, by_)], (0, 1), ((acx + bcx) / 2, my - 6)
        if ra == rb:  # same column: go down / up beside the nodes
            down = bcy > acy
            y1, y2 = (ay + ah, by_) if down else (by_ + bh, ay)
            x = free_x([acx, acx - aw / 2 - 14, acx + aw / 2 + 14, bcx], min(y1, y2), max(y1, y2), skip)
            pts = []
            if abs(x - acx) > 1:
                sx = ax - 2 if x < acx else ax + aw + 2
                pts += [(sx, acy), (x, acy)]
            if down:
                pts += [(x, ay + ah)] if abs(x - acx) <= 1 else [(x, ay + ah / 2)]
                pts += [(x, by_)] if abs(x - bcx) <= 1 else [(x, by_ + bh / 2)]
                if abs(x - bcx) > 1:
                    pts += [(bx - 2 if x < bcx else bx + bw + 2, bcy)]
                return pts, (0, 1) if abs(x - bcx) <= 1 else ((1, 0) if x < bcx else (-1, 0)), (x + 5, (ay + ah + by_) / 2 + 4)
            pts += [(x, ay)] if abs(x - acx) <= 1 else [(x, ay + ah / 2)]
            pts += [(x, by_ + bh)] if abs(x - bcx) <= 1 else [(x, bcy)]
            if abs(x - bcx) > 1:
                pts += [(bx - 2 if x < bcx else bx + bw + 2, bcy)]
            return pts, (0, -1) if abs(x - bcx) <= 1 else ((1, 0) if x < bcx else (-1, 0)), (x + 5, (ay + by_ + bh) / 2 + 4)
        # backward / feedback: leave the bottom side, run below the band, enter the target
        k = fb.setdefault("n", 0)
        fb["n"] = k + 1
        ry = max(ay + ah, by_ + bh) + 22 + 14 * k
        left_s = [acx, ax + aw + 14, ax - 14] if ax - 14 < 150 else [acx, ax - 14, ax + aw + 14]
        left_t = [bcx, bx + bw + 14, bx - 14] if bx - 14 < 150 else [bcx, bx - 14, bx + bw + 14]
        sx = free_x(left_s, ay + ah, ry, skip)
        ex = free_x(left_t, by_ + bh, ry, skip)
        pts = []
        if abs(sx - acx) <= 1:
            pts.append((acx, ay + ah))
        else:
            pts += [(ax if sx < acx else ax + aw, acy), (sx, acy), (sx, ay + ah / 2)]
        pts += [(sx, ry), (ex, ry)]
        if abs(ex - bcx) <= 1:
            pts.append((bcx, by_ + bh))
            end = (0, -1)
        else:
            pts += [(ex, bcy), (bx if ex < bcx else bx + bw, bcy)]
            end = (1, 0) if ex < bcx else (-1, 0)
        return pts, end, ((sx + ex) / 2, ry - 6)
    fb = {}
    for d in edges:
        a, b = by_id[d["from"]], by_id[d["to"]]
        attrs = {"id": f"edge-{d['id']}", "data-type": d["type"], "data-from": a["id"], "data-to": b["id"],
                 "data-confidence": d["confidence"]}
        if d["source"].get("ref"):
            attrs["data-source"] = d["source"]["ref"]
        if (d["from"], d["to"]) in back:
            attrs["data-feedback"] = "true"
        w = (lw_enc or {}).get("map", {}).get(d["confidence"]) if lw_enc else None
        sw = w or (CONF_W[d["confidence"]] if lw_enc else 1.6)
        col, dash, head = "#333333", None, "arrow"
        if d["type"] == "inhibits":
            head = "tbar"
        elif d["type"] == "binds":
            head = "none"
        elif d["type"] == "recruits":
            dash = "7 5"
        elif d["type"] == "translocates":
            sw += 1.4
        elif d["type"] == "converts":
            dash = "2 5"
        elif d["type"] == "unknown":
            col, dash, head = "#9a9a9a", "6 5", "hollow"
        pts, end_dir, lab = route(d)
        ys = [p[1] for p in pts]
        if max(ys) + 30 > H - LG_H - 24:
            H = max(H, max(ys) + 30 + LG_H + 24)
        C.poly(pts, col, sw, "none", dash, attrs)
        ex, ey = pts[-1]
        draw_head(C, ex, ey, end_dir, head, col, sw, attrs)
        badge = {"phosphorylates": "P", "ubiquitinates": "Ub", "unknown": "?"}.get(d["type"])
        if badge:
            bx_, by_2 = offset(ex, ey, end_dir, 24, 0)
            px, py = offset(bx_, by_2, end_dir, 0, -13)
            C.ellipse(px, py, 9, 9, "#ffffff", col, 1.2, {"id": f"badge-{d['id']}"})
            C.text(px, py + 4, badge, 10, "middle", "#333", "bold", attrs={"id": f"badge-text-{d['id']}"})
        if d.get("label"):
            C.text(lab[0], lab[1], d["label"], 10, "middle", "#444", style="italic", attrs={"id": f"edge-label-{d['id']}"})
    # nodes
    for e in ents:
        x, yy, w, h = pos[e["id"]]
        fill, stroke, shape = NODE_STYLE[e["type"]]
        if color_enc:
            v = (e.get("data") or {}).get(color_enc.get("field"), e.get(color_enc.get("field")))
            if isinstance(v, (int, float)):
                fill = color_for(v, lo, hi)
        attrs = {"id": f"node-{e['id']}", "data-type": e["type"], "data-compartment": e["compartment"], "data-confidence": e["confidence"]}
        if e["source"].get("ref"):
            attrs["data-source"] = e["source"]["ref"]
        italic = "italic" if e["type"] == "gene" else "normal"
        if shape == "ellipse":
            C.ellipse(x + w / 2, yy + h / 2, w / 2, h / 2, fill, stroke, 2, attrs)
        elif shape == "hex":
            C.poly([(x + 12, yy), (x + w - 12, yy), (x + w, yy + h / 2), (x + w - 12, yy + h), (x + 12, yy + h), (x, yy + h / 2)], stroke, 2, fill, None, attrs)
        else:
            C.rect(x, yy, w, h, fill, stroke, 2, 14 if shape in ("round", "stadium") else 2, attrs)
        ls = lines_of[e["id"]]
        cy = yy + h / 2
        if len(ls) == 1:
            C.text(x + w / 2, cy + 4.5, ls[0], 13, "middle", "#1a1a1a", "normal", italic, {"id": f"label-{e['id']}"})
        else:
            C.text(x + w / 2, cy - 3, ls[0], 13, "middle", "#1a1a1a", "normal", italic, {"id": f"label-{e['id']}"})
            C.text(x + w / 2, cy + 13, ls[1], 13, "middle", "#1a1a1a", "normal", italic, {"id": f"label-{e['id']}-2"})
        if e.get("annotation"):
            C.text(x + w / 2, yy + h + 13, e["annotation"], 10, "middle", "#555", attrs={"id": f"annotation-{e['id']}"})
    # legend
    ly0 = H - LG_H - 24
    C.rect(26, ly0, W - 52, LG_H, "#ffffff", "#bbbbbb", 1, 6, {"id": "legend"})
    C.text(40, ly0 + 22, ZH["title_legend"] if zh else "Legend", 13, "start", "#111", "bold", attrs={"id": "legend-title"})
    col_w_lg = (W - 52 - 28) / ncol
    items = []
    for t in used_nodes:
        items.append(("node", t))
    for t in used_edges:
        items.append(("edge", t))
    legend_rows = []
    for i, (kind, t) in enumerate(items):
        cx = 40 + (i % ncol) * col_w_lg
        cy = ly0 + 44 + (i // ncol) * 24
        if kind == "node":
            fill, stroke, shape = NODE_STYLE[t]
            if shape == "ellipse":
                C.ellipse(cx + 12, cy, 12, 7, fill, stroke, 1.5, {"data-legend": t})
            else:
                C.rect(cx, cy - 7, 24, 14, fill, stroke, 1.5, 5 if shape != "rect" else 1, {"data-legend": t})
            C.text(cx + 32, cy + 4, TYPE_LABEL[t], 12, "start", "#222", style="italic" if t == "gene" else "normal", attrs={"data-legend": t})
            legend_rows.append({"kind": "node_type", "type": t, "label": TYPE_LABEL[t]})
        else:
            col, dash, head, sw = "#333", None, "arrow", 1.6
            if t == "inhibits":
                head = "tbar"
            elif t == "binds":
                head = "none"
            elif t == "recruits":
                dash = "7 5"
            elif t == "translocates":
                sw = 3
            elif t == "converts":
                dash = "2 5"
            elif t == "unknown":
                col, dash, head = "#9a9a9a", "6 5", "hollow"
            ln = 12 if t in ("phosphorylates", "ubiquitinates", "unknown") else 24
            C.line(cx, cy, cx + ln, cy, col, sw, dash, {"data-legend": t})
            draw_head(C, cx + ln, cy, (1, 0), head, col, sw, {"data-legend": t})
            badge = {"phosphorylates": "P", "ubiquitinates": "Ub", "unknown": "?"}.get(t)
            if badge:
                C.ellipse(cx + 22, cy, 7, 7, "#fff", col, 1, {"data-legend": t})
                C.text(cx + 22, cy + 3.5, badge, 8, "middle", "#333", attrs={"data-legend": t})
                C.text(cx + 36, cy + 4, EDGE_LABEL[t], 12, "start", "#222", attrs={"data-legend": t})
            else:
                C.text(cx + 32, cy + 4, EDGE_LABEL[t], 12, "start", "#222", attrs={"data-legend": t})
            legend_rows.append({"kind": "edge_type", "type": t, "label": EDGE_LABEL[t]})
    j = len(items)
    if color_enc:
        cx = 40 + (j % ncol) * col_w_lg
        cy = ly0 + 44 + (j // ncol) * 24
        gx = cx
        for k in range(24):
            C.rect(gx + k, cy - 6, 1, 12, color_for(lo + (hi - lo) * k / 23, lo, hi), "none", 0, 0, {"id": "legend-colorbar"})
        C.rect(gx, cy - 6, 24, 12, "none", "#888", 0.8, 0, {"id": "legend-colorbar-frame"})
        txt = color_enc.get("legend") or str(color_enc.get("field"))
        C.text(gx + 32, cy + 4, f"{lo:g} .. {hi:g}  {txt}", 11, "start", "#222", attrs={"id": "legend-colorbar-text"})
        legend_rows.append({"kind": "color_scale", "label": f"{lo:g}..{hi:g} {txt}"})
        j += 1
    if lw_enc:
        cx = 40 + (j % ncol) * col_w_lg
        cy = ly0 + 44 + (j // ncol) * 24
        txt = lw_enc.get("legend") or f"line width = {lw_enc.get('field')}"
        C.line(cx, cy, cx + 24, cy, "#333", 2.4, None, {"data-legend": "linewidth"})
        C.text(cx + 32, cy + 4, str(txt), 11, "start", "#222", attrs={"data-legend": "linewidth"})
        legend_rows.append({"kind": "linewidth", "label": str(txt)})
        j += 1
    for n_ in spec["legend_notes"]:
        cx = 40 + (j % ncol) * col_w_lg
        cy = ly0 + 44 + (j // ncol) * 24
        C.text(cx, cy + 4, n_, 11, "start", "#444", attrs={"id": "legend-note"})
        legend_rows.append({"kind": "note", "label": n_})
        j += 1
    C.h = H
    return C, pos, legend_rows


def offset(x, y, d, ahead, side):
    dx, dy = d
    return x + dx * ahead - dy * side, y + dy * ahead + dx * side


def draw_head(C, x, y, d, head, col, sw, attrs):
    dx, dy = d
    if head == "none":
        return
    px, py = -dy, dx  # perpendicular
    if head == "tbar":
        C.line(x - px * 8, y - py * 8, x + px * 8, y + py * 8, col, max(sw, 2), None, attrs)
        return
    tip = offset(x, y, d, 0, 0)
    b1 = offset(x, y, d, -11, 5.5)
    b2 = offset(x, y, d, -11, -5.5)
    if head == "hollow":
        C.poly([tip, b1, b2], col, 1.3, "#ffffff", None, attrs)
    else:
        C.poly([tip, b1, b2], col, 0.5, col, None, attrs)


# --------------------------------------------------------------------------- writers
def write_svg(C, path, title):
    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(C.w)}" height="{int(C.h)}" viewBox="0 0 {int(C.w)} {int(C.h)}" '
         f'font-family="Helvetica, Arial, \'Noto Sans CJK SC\', \'Microsoft YaHei\', \'PingFang SC\', sans-serif" '
         f'data-skill-version="{VERSION}">', f'<title>{esc(title)}</title>', '<g id="title">']
    layer = "title"
    for prim in C.p:
        k = prim[0]
        a = " ".join(f'{kk.replace("_", "-")}="{esc(vv)}"' for kk, vv in prim[-1].items())
        want = "title"
        if k in ("rect", "ellipse") and any(str(v).startswith(("compartment-", "membrane-bilayer")) for v in prim[-1].values()):
            want = "compartments"
        elif k in ("poly", "line") and not any(str(v) in ("linewidth",) for v in prim[-1].values()):
            want = "edges" if not (k == "line" and prim[-1].get("id", "").startswith("membrane")) else "compartments"
            if prim[-1].get("data-legend"):
                want = "legend"
        elif k == "ellipse" and prim[-1].get("id", "").startswith("badge"):
            want = "edges"
        elif k == "text" and prim[-1].get("id", "").startswith("edge-label"):
            want = "edges"
        elif k == "text" and (prim[-1].get("id", "").startswith("compartment-label")):
            want = "compartments"
        elif k == "rect" and prim[-1].get("id", "").startswith("node-"):
            want = "nodes"
        elif k == "poly" and prim[-1].get("id", "").startswith("node-"):
            want = "nodes"
        elif k == "text" and prim[-1].get("id", "").startswith(("label-", "annotation-")):
            want = "nodes"
        elif prim[-1].get("id") == "legend" or prim[-1].get("data-legend") or prim[-1].get("id") == "legend-title":
            want = "legend"
        elif k == "rect" and prim[-1].get("id", "").startswith("legend-"):
            want = "legend"
        if want != layer:
            o.append("</g>")
            o.append(f'<g id="{want}">')
            layer = want
        if k == "rect":
            _, x, y, w, h, fill, stroke, sw, rx, _ = prim
            o.append(f'<rect {a} x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        elif k == "ellipse":
            _, cx, cy, rx, ry, fill, stroke, sw, _ = prim
            o.append(f'<ellipse {a} cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        elif k == "line":
            _, x1, y1, x2, y2, stroke, sw, dash, _ = prim
            o.append(f'<line {a} x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}"' + (f' stroke-dasharray="{dash}"' if dash else "") + '/>')
        elif k == "poly":
            _, pts, stroke, sw, fill, dash, _ = prim
            d = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts)
            closed = fill != "none"
            o.append(f'<polyline {a} points="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"' + (f' stroke-dasharray="{dash}"' if dash else "") + '/>')
        elif k == "text":
            _, x, y, s, size, anchor, fill, weight, style, _ = prim
            o.append(f'<text {a} x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}"' + (f' font-style="{style}"' if style != "normal" else "") + f'>{esc(s)}</text>')
    o.append("</g></svg>")
    Path(path).write_text("\n".join(o), encoding="utf-8")


def raster(C, path, dpi, zh):
    """Render the same primitives with matplotlib. Returns font family actually used."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Ellipse, Polygon
    from matplotlib import font_manager
    fam = "DejaVu Sans"
    if zh:
        names = {f.name for f in font_manager.fontManager.ttflist}
        for cand in ("Noto Sans CJK SC", "Microsoft YaHei", "PingFang SC", "WenQuanYi Micro Hei", "SimHei", "Source Han Sans SC"):
            if cand in names:
                fam = cand
                break
    plt.rcParams["font.family"] = fam
    plt.rcParams["axes.unicode_minus"] = False
    fig = plt.figure(figsize=(C.w / 100, C.h / 100), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, C.w)
    ax.set_ylim(C.h, 0)
    ax.axis("off")
    dashed = lambda d: (0, tuple(float(v) for v in d.split())) if d else "solid"
    z = 0
    for prim in C.p:
        k = prim[0]
        z += 1
        if k == "rect":
            _, x, y, w, h, fill, stroke, sw, rx, _ = prim
            ax.add_patch(Rectangle((x, y), w, h, facecolor="none" if fill == "none" else fill,
                                  edgecolor="none" if stroke == "none" else stroke, linewidth=sw, zorder=z))
        elif k == "ellipse":
            _, cx, cy, rx, ry, fill, stroke, sw, _ = prim
            ax.add_patch(Ellipse((cx, cy), 2 * rx, 2 * ry, facecolor=fill, edgecolor="none" if stroke == "none" else stroke, linewidth=sw, zorder=z))
        elif k == "line":
            _, x1, y1, x2, y2, stroke, sw, dash, _ = prim
            ax.plot([x1, x2], [y1, y2], color=stroke, linewidth=sw * 0.75, linestyle=dashed(dash), solid_capstyle="round", zorder=z)
        elif k == "poly":
            _, pts, stroke, sw, fill, dash, _ = prim
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if fill != "none":
                ax.add_patch(Polygon(pts, closed=True, facecolor=fill, edgecolor="none" if stroke == "none" else stroke, linewidth=sw * 0.75, zorder=z))
            else:
                ax.plot(xs, ys, color=stroke, linewidth=sw * 0.75, linestyle=dashed(dash), solid_capstyle="round", solid_joinstyle="round", zorder=z)
        elif k == "text":
            _, x, y, s, size, anchor, fill, weight, style, _ = prim
            ax.text(x, y, s, fontsize=size * 0.72, ha={"middle": "center", "start": "left", "end": "right"}[anchor], va="baseline",
                    color=fill, fontweight=weight, fontstyle=style, zorder=z)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return fam


# --------------------------------------------------------------------------- main
def contract_fields(case):
    oc = case.get("output_contract")
    if oc is None:
        for k in ("outputs", "required_outputs", "deliverables"):
            if isinstance(case.get(k), (dict, list)):
                oc = case[k]
                break
    if oc is None:
        return []
    if isinstance(oc, dict):
        items = oc.get("fields") or oc.get("items") or oc
        if isinstance(items, dict):
            return list(items.items())
        if isinstance(items, list):
            return [((it.get("name") or it.get("key") or it.get("id") or "") if isinstance(it, dict) else str(it), it) for it in items]
        return []
    if isinstance(oc, list):
        return [((it.get("name") or it.get("key") or it.get("id") or str(it)) if isinstance(it, dict) else str(it), it) for it in oc]
    return []


IMG = re.compile(r"(png|pdf|svg)", re.I)


def _peek_case_id(spec_path):
    try:
        v = load_json(spec_path).get("case_id")
        return v
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec")
    ap.add_argument("--case-json")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--name")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--no-raster", action="store_true")
    ap.add_argument("--note", default="")
    ap.add_argument("--edit-source", help="edit an existing SVG / draw.io file instead of drawing a spec")
    ap.add_argument("--replace", nargs=2, action="append", default=[], metavar=("OLD", "NEW"))
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    case = load_json(a.case_json) if a.case_json and Path(a.case_json).exists() else {}
    case_id = str(case.get("case_id") or case.get("id") or "case")
    name = a.name or slug(case.get("case_id") or case.get("id") or _peek_case_id(a.spec) or "case")
    fixes, warnings, dropped, failures = [], [], [], []
    checks, legend_rows, spec = {}, [], {"entities": [], "edges": [], "encodings": {}, "uncertainty": [], "material_missing": [], "language": "en"}

    if a.edit_source:
        sys.path.insert(0, str(HERE))
        import edit_svg_text as E
        report = E.edit_file(a.edit_source, out / f"{Path(a.edit_source).stem}.edited{Path(a.edit_source).suffix}", a.replace, dry_run=False)
        unmatched = [r for r in report if r["matches"] == 0]
        if unmatched:
            failures.append(f"edit: replacements matched nothing: {[u['old'] for u in unmatched]}")
        (out / "edit_report.json").write_text(json.dumps({"input": a.edit_source, "replacements": report}, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        if not a.spec:
            sys.exit("error: give --spec or --edit-source")
        raw = load_json(a.spec)
        if isinstance(raw, dict) and raw.get("series") and not raw.get("entities"):
            sys.path.insert(0, str(HERE))
            import render_chart as RC
            RC.prepare(raw)
            svg_path = out / f"{name}.svg"
            RC.write_svg(raw, svg_path)
            checks = {"skill_version": VERSION, "files": {"svg": {"path": svg_path.name, "bytes": svg_path.stat().st_size}},
                       "chart": {"series": [{"label": s["label"], "n": len(s["y"])} for s in raw["series"]], "source": raw.get("source")}}
            if not a.no_raster:
                try:
                    RC.render_raster(raw, out / f"{name}.png", a.dpi)
                    checks["files"]["png"] = {"path": f"{name}.png"}
                    RC.render_raster(raw, out / f"{name}.pdf", a.dpi)
                    checks["files"]["pdf"] = {"path": f"{name}.pdf", "vector": True}
                except ImportError as ex:
                    failures.append(f"export: matplotlib unavailable ({ex}); SVG delivered, PNG/PDF missing")
                except Exception as ex:
                    failures.append(f"export: {type(ex).__name__}: {ex}")
            (out / "export_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
            src_list = [{"id": s["label"], "ref": raw.get("source"), "quote": f"{len(s['y'])} data points"} for s in raw["series"]]
            produced = sorted(p.name for p in out.iterdir() if p.is_file())
            result = {"case_id": case_id, "status": "complete" if not failures else "partial",
                      "input": {"case_json": a.case_json, "spec": a.spec}, "outputs": checks["files"],
                      "chart": checks["chart"], "sources": src_list, "export_failures": failures,
                      "human_confirmation": {"required": True, "confirmed": False}, "change_log": [f"{_dt.datetime.now(_dt.timezone.utc).isoformat()} draw.py {VERSION}: chart"]}
            rp = out / "result.json"
            prev = {}
            if rp.exists():
                try:
                    prev = json.loads(rp.read_text(encoding="utf-8"))
                except Exception:
                    prev = {}
            prev.update(result)
            prev.setdefault("output_contract", {})
            prev["output_contract"] = {**prev["output_contract"], **{k: next((f for f in produced if IMG.search(k.lower()) and f.endswith(IMG.search(k.lower()).group(1).lower())), "sources" if k.lower().startswith(("source", "quote")) else result["outputs"].get("svg")) for k in dict(contract_fields(case))}}
            rp.write_text(json.dumps(prev, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"ok": not failures, "status": result["status"], "case_id": case_id, "files": produced, "failures": failures}, ensure_ascii=False))
            return
        spec = normalise(raw, fixes, warnings, dropped)
        if not spec["entities"]:
            sys.exit("error: spec has no entities; nothing can be drawn without the material")
        (out / "mechanism_spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "entities.json").write_text(json.dumps(spec["entities"], ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "edges.json").write_text(json.dumps(spec["edges"], ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "validation.json").write_text(json.dumps({"ok": not dropped, "dropped": dropped, "fixes": fixes, "warnings": warnings,
                                                        "counts": {"entities": len(spec["entities"]), "edges": len(spec["edges"])}},
                                                       ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            C, pos, legend_rows = render(spec)
            svg_path = out / f"{name}.svg"
            write_svg(C, svg_path, spec["title"])
            checks = {"skill_version": VERSION, "canvas_px": [int(C.w), int(C.h)], "dpi": a.dpi,
                      "files": {"svg": {"path": svg_path.name, "bytes": svg_path.stat().st_size}},
                      "counts": {"entities": len(spec["entities"]), "edges": len(spec["edges"]), "compartments": len(spec["compartment_order"]),
                                 "legend_entries": len(legend_rows)},
                      "layout_warnings": warnings}
        except Exception as ex:  # never leave the case without a drawing
            failures.append(f"layout: {type(ex).__name__}: {ex}")
            C = Canvas(760, 420)
            C.text(380, 40, spec["title"], 18, "middle", "#111", "bold")
            for i, e in enumerate(spec["entities"][:30]):
                C.rect(40 + (i % 4) * 175, 80 + (i // 4) * 60, 150, 36, NODE_STYLE[e["type"]][0], NODE_STYLE[e["type"]][1], 1.5, 8,
                       {"id": f"node-{e['id']}", "data-type": e["type"]})
                C.text(40 + (i % 4) * 175 + 75, 103 + (i // 4) * 60, e["label"][:20], 11, "middle")
            svg_path = out / f"{name}.svg"
            write_svg(C, svg_path, spec["title"])
            legend_rows, checks = [], {"error": str(ex), "fallback": "grid"}
        if not a.no_raster:
            try:
                fam = raster(C, out / f"{name}.png", a.dpi, spec["language"] == "zh")
                checks.setdefault("files", {})["png"] = {"path": f"{name}.png", "font_family": fam}
                raster(C, out / f"{name}.pdf", a.dpi, spec["language"] == "zh")
                checks["files"]["pdf"] = {"path": f"{name}.pdf", "vector": True}
            except ImportError as ex:
                failures.append(f"export: matplotlib unavailable ({ex}); SVG delivered, PNG/PDF missing")
            except Exception as ex:
                failures.append(f"export: {type(ex).__name__}: {ex}")
        (out / "export_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")

    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log = out / "change_log.md"
    if not log.exists():
        log.write_text("# Change log\n\n", encoding="utf-8")
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"- {stamp} - draw.py {VERSION} on {Path(a.spec or a.edit_source).name}" + (f" - {a.note}" if a.note else "") + "\n")
    produced = sorted(p.name for p in out.iterdir() if p.is_file())
    status = "complete" if not failures and not dropped else "partial"
    oc_values, unfilled = {}, []
    for fname, decl in contract_fields(case):
        if not fname:
            continue
        low = str(fname).lower()
        img = IMG.search(low)
        if low == "status":
            oc_values[fname] = status
        elif img and any(f.endswith(img.group(1).lower()) for f in produced):
            oc_values[fname] = next(f for f in produced if f.endswith(img.group(1).lower()) and not f.endswith("edited" + img.group(1).lower()))
        elif low.startswith(("source", "quote", "citation", "evidence")):
            oc_values[fname] = "sources"
        elif low.startswith("uncertain") or "assumption" in low:
            oc_values[fname] = "uncertainty"
        elif low.startswith("legend"):
            oc_values[fname] = "legend"
        elif low.startswith(("editable", "diagram", "figure", "chart", "spec", "artifact", "file", "path", "output")):
            oc_values[fname] = next((f for f in produced if f.endswith(".svg")), produced[0] if produced else None)
        elif low.startswith(("log", "change", "history")):
            oc_values[fname] = "change_log"
        elif low.startswith("entit"):
            oc_values[fname] = "entities.json"
        elif low.startswith("edg"):
            oc_values[fname] = "edges.json"
        elif low.startswith("valid") or "check" in low:
            oc_values[fname] = "validation.json" if low.startswith("valid") else "export_checks.json"
        elif low in ("counts", "summary", "data_encodings", "outputs", "input"):
            oc_values[fname] = low
        else:
            oc_values[fname] = None
            unfilled.append(fname)

    prev = {}
    rp = out / "result.json"
    if rp.exists():
        try:
            prev = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    change_log = sorted(set(prev.get("change_log", []) + [f"{stamp} draw.py {VERSION}: {a.note or 'rendered'}"]))
    src_list = [{"id": e["id"], "ref": e["source"].get("ref"), "quote": e["source"].get("quote")} for e in (spec["entities"] if not a.edit_source else [])] + \
               [{"id": d["id"], "ref": d["source"].get("ref"), "quote": d["source"].get("quote")} for d in (spec["edges"] if not a.edit_source else [])]
    result = {
        "case_id": case_id,
        "status": status,
        "input": {"case_json": a.case_json, "spec": a.spec, "edit_source": a.edit_source},
        "outputs": {k: v for k, v in (("svg", f"{name}.svg"), ("png", f"{name}.png"), ("pdf", f"{name}.pdf"), ("spec", "mechanism_spec.json"),
                                      ("entities", "entities.json"), ("edges", "edges.json"), ("validation", "validation.json"),
                                      ("export_checks", "export_checks.json"), ("change_log", "change_log.md")) if v in produced},
        "counts": checks.get("counts", {}) if not a.edit_source else {},
        "legend": legend_rows if not a.edit_source else [],
        "data_encodings": spec["encodings"] if not a.edit_source else {},
        "sources": src_list,
        "validation": {"errors": len(dropped), "warnings": len(warnings), "fixes": fixes, "report": "validation.json"},
        "export_checks": {"report": "export_checks.json", "dpi": a.dpi, "files": checks.get("files", {}) if not a.edit_source else {}},
        "uncertainty": spec["uncertainty"] if not a.edit_source else [],
        "material_missing": spec["material_missing"] if not a.edit_source else [],
        "export_failures": failures,
        "output_contract": oc_values,
        "output_contract_unfilled": sorted(set(unfilled)),
        "change_log": change_log,
        "human_confirmation": {"required": True, "confirmed": False,
                               "note": "Scientific judgement by a domain expert is still required before publication."},
    }
    rp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": status == "complete", "status": status, "case_id": case_id, "out_dir": str(out), "files": produced,
                      "failures": failures, "dropped": dropped, "fixes": fixes, "output_contract_unfilled": result["output_contract_unfilled"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
