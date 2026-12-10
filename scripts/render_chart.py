#!/usr/bin/env python3
"""
render_chart.py - draw a data chart from the ACTUAL source data and export an editable SVG
plus real PNG/PDF (matplotlib) from one layout.

The chart spec carries the data and its source; the legend is generated from the series
labels, so the legend cannot describe a series that is not drawn and vice versa.

Chart spec (JSON):
{
  "case_id": "...", "title": "...", "chart_type": "bar" | "line" | "grouped_bar",
  "x_label": "...", "y_label": "...", "x_categories": ["a","b",...],      (bar / grouped_bar)
  "series": [{"label": "...", "x": [...], "y": [...], "color": "#2166ac"?}],
  "errors": {"series_label": [err per point]},                           (optional)
  "y_range": [min, max], "source": "file/table reference", "note": "..."
}

Usage:
  python3 render_chart.py --spec chart.json --out-dir out/ --name chart [--png --pdf --dpi 200]
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


PALETTE = ["#2166ac", "#b2182b", "#1b7837", "#762a83", "#d95f02", "#4d4d4d"]


def prepare(spec):
    """Normalise a chart spec in place (tolerant): labels, colours, x values, source.
    Raises SystemExit only when no chart can be drawn at all."""
    if isinstance(spec, dict) and isinstance(spec.get("series"), dict):
        spec["series"] = [{"label": k, "y": list(v)} for k, v in spec["series"].items()]
    if isinstance(spec, dict) and isinstance(spec.get("data"), dict) and not spec.get("series"):
        spec["series"] = [{"label": k, "y": list(v)} for k, v in spec["data"].items() if isinstance(v, list)]
    if not spec.get("series"):
        raise SystemExit("error: chart spec has no series (no data, no chart)")
    for i, s in enumerate(spec["series"]):
        if not isinstance(s, dict):
            raise SystemExit("error: every series must be an object with label and y")
        if not s.get("y") and isinstance(s.get("values"), list):
            s["y"] = s["values"]
        if len(s.get("x", [])) != len(s.get("y", [])):
            if not s.get("x"):
                s["x"] = list(range(1, len(s.get("y", [])) + 1))
            else:
                raise SystemExit(f"error: series {s.get('label')!r}: x and y have different lengths")
        if not s.get("label"):
            s["label"] = f"series {i+1}"
        if s.get("color") is None:
            s["color"] = PALETTE[i % len(PALETTE)]
    spec.setdefault("chart_type", "bar")
    if spec.get("chart_type") not in ("bar", "line", "grouped_bar"):
        spec["chart_type"] = "line" if "line" in str(spec["chart_type"]).lower() else "bar"
    if not spec.get("source"):
        spec["source"] = "source not stated in the chart spec"
    return spec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--name", default="chart")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--pdf", action="store_true")
    ap.add_argument("--dpi", type=int, default=200)
    a = ap.parse_args()
    spec = prepare(load(a.spec))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    svg_path = out / f"{a.name}.svg"
    write_svg(spec, svg_path)
    report = {"chart": a.name, "series": [{"label": s["label"], "n": len(s["y"])} for s in spec["series"]],
              "source": spec["source"], "files": {"svg": svg_path.name}, "warnings": []}
    if a.png or a.pdf:
        try:
            if a.png:
                p = out / f"{a.name}.png"
                render_raster(spec, p, a.dpi)
                report["files"]["png"] = p.name
            if a.pdf:
                p = out / f"{a.name}.pdf"
                render_raster(spec, p, a.dpi)
                report["files"]["pdf"] = p.name
        except ImportError as ex:
            report["warnings"].append(f"matplotlib unavailable ({ex}); SVG only")
    (out / f"{a.name}_checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, **report}, ensure_ascii=False))


# ------------------------------------------------------------------ SVG
def write_svg(spec, path):
    W, H = 1100, 650
    L, R, T, B = 90, 230, 70, 90  # margins; right side reserved for legend
    pw, ph = W - L - R, H - T - B
    series = spec["series"]
    ys = [v for s in series for v in s["y"]]
    yr = spec.get("y_range") or [min(0.0, min(ys)), max(ys) * 1.1 if max(ys) > 0 else 1.0]
    if yr[0] == yr[1]:
        yr = [yr[0] - 1, yr[1] + 1]
    y0, y1 = yr

    def Y(v):
        return T + ph * (y1 - v) / (y1 - y0)

    ct = spec.get("chart_type", "bar")
    cats = spec.get("x_categories") or [str(x) for x in series[0]["x"]]
    xs = [L + pw * (i + 0.5) / len(cats) for i in range(len(cats))]
    o = [f'<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">',
         f'<title>{esc(spec.get("title", ""))}</title>', '<g id="title">',
         f'<text x="{W/2}" y="36" text-anchor="middle" font-size="20" font-weight="600">{esc(spec.get("title", ""))}</text>',
         f'<text x="{W/2}" y="56" text-anchor="middle" font-size="11" fill="#666">{esc(spec.get("source", ""))}</text>', '</g>',
         '<g id="axes">']
    # grid + ticks
    for k in range(6):
        v = y0 + (y1 - y0) * k / 5
        yy = Y(v)
        o.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{L+pw}" y2="{yy:.1f}" stroke="#e5e5e5" stroke-width="1"/>')
        o.append(f'<text x="{L-8}" y="{yy+4:.1f}" text-anchor="end" font-size="11" fill="#444">{fmt(v)}</text>')
    o.append(f'<line x1="{L}" y1="{Y(y0) if y0 <= 0 <= y1 else T+ph}" x2="{L+pw}" y2="{Y(y0) if y0 <= 0 <= y1 else T+ph}" stroke="#333" stroke-width="1.2"/>')
    o.append(f'<line x1="{L}" y1="{T}" x2="{L}" y2="{T+ph}" stroke="#333" stroke-width="1.2"/>')
    for i, c in enumerate(cats):
        o.append(f'<text x="{xs[i]:.1f}" y="{T+ph+20}" text-anchor="middle" font-size="12">{esc(str(c))}</text>')
    o.append(f'<text x="{L+pw/2}" y="{T+ph+48}" text-anchor="middle" font-size="13">{esc(spec.get("x_label", ""))}</text>')
    o.append(f'<text transform="translate(24,{T+ph/2}) rotate(-90)" text-anchor="middle" font-size="13">{esc(spec.get("y_label", ""))}</text>')
    o.append('</g><g id="series">')
    bw = pw / len(cats) * 0.7 / max(1, len(series)) if ct != "line" else 0
    for si, s in enumerate(series):
        col = s["color"]
        o.append(f'<g id="series-{esc(s["label"])}" data-source="{esc(spec.get("source", ""))}">')
        pts = []
        for i, (x, y) in enumerate(zip(s["x"], s["y"])):
            if ct == "line":
                xx = xs[i] if i < len(xs) else L + pw * (i + 0.5) / len(s["y"])
                pts.append((xx, Y(y)))
            else:
                xx = xs[i] - (bw * len(series)) / 2 + bw * si if ct == "grouped_bar" or len(series) > 1 else xs[i] - bw / 2
                yy = Y(y)
                base = Y(0) if y0 <= 0 <= y1 else T + ph
                h = abs(base - yy)
                o.append(f'<rect id="bar-{esc(s["label"])}-{i}" x="{xx:.1f}" y="{min(yy, base):.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{col}" data-value="{y}"/>')
            err = (spec.get("errors") or {}).get(s["label"])
            if err and i < len(err):
                xx2 = pts[-1][0] if ct == "line" else xx + bw / 2
                yy2 = Y(y)
                o.append(f'<line x1="{xx2:.1f}" y1="{Y(y-err[i]):.1f}" x2="{xx2:.1f}" y2="{Y(y+err[i]):.1f}" stroke="#222" stroke-width="1.2"/>')
                o.append(f'<line x1="{xx2-4:.1f}" y1="{Y(y-err[i]):.1f}" x2="{xx2+4:.1f}" y2="{Y(y-err[i]):.1f}" stroke="#222" stroke-width="1.2"/>')
                o.append(f'<line x1="{xx2-4:.1f}" y1="{Y(y+err[i]):.1f}" x2="{xx2+4:.1f}" y2="{Y(y+err[i]):.1f}" stroke="#222" stroke-width="1.2"/>')
        if ct == "line":
            d = " ".join(("M" if i == 0 else "L") + f"{p[0]:.1f},{p[1]:.1f}" for i, p in enumerate(pts))
            o.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"/>')
            for i, p in enumerate(pts):
                o.append(f'<circle id="point-{esc(s["label"])}-{i}" cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="4" fill="{col}" stroke="#fff" stroke-width="1" data-value="{s["y"][i]}"/>')
        o.append('</g>')
    o.append('</g>')
    # legend generated from the drawn series
    o.append('<g id="legend">')
    lx, ly = L + pw + 30, T + 10
    o.append(f'<rect x="{lx-10}" y="{ly-18}" width="{R-30}" height="{30 + 26*len(series)}" fill="#fff" stroke="#bbb" rx="6"/>')
    o.append(f'<text x="{lx}" y="{ly}" font-size="12" font-weight="700">Legend</text>')
    for i, s in enumerate(series):
        yy = ly + 26 + i * 26
        o.append(f'<rect x="{lx}" y="{yy-9}" width="22" height="12" fill="{s["color"]}" data-series="{esc(s["label"])}"/>')
        o.append(f'<text x="{lx+30}" y="{yy+2}" font-size="12">{esc(s["label"])} (n={len(s["y"])})</text>')
    if spec.get("note"):
        o.append(f'<text x="{lx-10}" y="{ly + 26 + len(series)*26 + 14}" font-size="10" fill="#555">{esc(spec["note"])}</text>')
    o.append('</g></svg>')
    Path(path).write_text("\n".join(o), encoding="utf-8")


def fmt(v):
    return f"{v:g}" if abs(v) < 1e6 else f"{v:.2e}"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ------------------------------------------------------------------ matplotlib
def render_raster(spec, path, dpi):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["axes.unicode_minus"] = False
    series = spec["series"]
    fig, ax = plt.subplots(figsize=(11, 6.5), dpi=dpi)
    ct = spec.get("chart_type", "bar")
    n = len(series)
    width = 0.7 / max(1, n) if ct != "line" else 0
    for i, s in enumerate(series):
        err = (spec.get("errors") or {}).get(s["label"])
        if ct == "line":
            ax.plot(s["x"], s["y"], color=s["color"], marker="o", lw=2, label=f"{s['label']} (n={len(s['y'])})")
        else:
            xs = list(range(len(s["y"])))
            offs = [x - (width * n) / 2 + width * i for x in xs]
            ax.bar(offs, s["y"], width=width * 0.95, color=s["color"], label=f"{s['label']} (n={len(s['y'])})", yerr=err, capsize=3, ecolor="#222")
    cats = spec.get("x_categories") or [str(x) for x in series[0]["x"]]
    if ct != "line":
        ax.set_xticks(range(len(cats)))
        ax.set_xticklabels([str(c) for c in cats])
    ax.set_xlim(-0.6, len(cats) - 0.4) if ct != "line" else None
    ax.set_title(spec.get("title", ""))
    ax.set_xlabel(spec.get("x_label", ""))
    ax.set_ylabel(spec.get("y_label", ""))
    if spec.get("y_range"):
        ax.set_ylim(*spec["y_range"])
    ax.grid(axis="y", color="#e5e5e5")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(title="Legend", loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=True)
    fig.text(0.5, 0.01, spec.get("source", ""), ha="center", fontsize=8, color="#666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


if __name__ == "__main__":
    main()
