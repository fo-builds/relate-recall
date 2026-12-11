"""Render the graph as a single offline HTML file (inline SVG, no CDN)."""
from __future__ import annotations
import colorsys
import html
import math

CANVAS_W, CANVAS_H = 1300, 1000
CX, CY = CANVAS_W / 2, CANVAS_H / 2 + 20

KIND_RADIUS = {"Entity": 120, "Note": 250, "Tag": 370}
PALETTE = {"Entity": "#ff6b6b", "Note": "#7bd88f", "Tag": "#8f8ff5",
           "Person": "#ffd166", "Concept": "#4ecdc4", "Other": "#c9a0ff"}
EDGE_COLOR = {"MENTIONS": "#8fb8ff", "TAGGED": "#8f8ff5", "CO_OCCURS": "#f5a97f",
              "SIMILAR": "#b48ead", "NEXT": "#5fb0a5"}


def _kind_color(kind: str, extra: str = "") -> str:
    if kind in PALETTE:
        return PALETTE[kind]
    if extra and extra in PALETTE:
        return PALETTE[extra]
    return PALETTE["Other"]


def render(db, out: str = "graph.html") -> str:
    entities = [(r["id"], r["name"], r["kind"]) for r in db.execute(
        "MATCH (n:Entity) RETURN elementId(n) AS id, n.name AS name, "
        "labels(n)[1] AS kind ORDER BY name")]
    notes = [(r["id"], r["name"], r.get("date", "") or "") for r in db.execute(
        "MATCH (n:Note) RETURN elementId(n) AS id, n.title AS name, n.date AS date "
        "ORDER BY date, name")]
    tags = [(r["id"], r["name"], "Tag") for r in db.execute(
        "MATCH (n:Tag) RETURN elementId(n) AS id, n.name AS name ORDER BY name")]
    edges = [(r["a"], r["b"], r["t"], float(r["w"] or 0)) for r in db.execute(
        "MATCH (a)-[r]->(b) RETURN elementId(a) AS a, elementId(b) AS b, "
        "type(r) AS t, coalesce(r.score, r.notes, 0) AS w")]

    rings = [(entities, KIND_RADIUS["Entity"]), (notes, KIND_RADIUS["Note"]),
             (tags, KIND_RADIUS["Tag"])]
    pos = {}
    for group, radius in rings:
        n = len(group)
        for i, (nid, name, kind) in enumerate(group):
            ang = 2 * math.pi * i / max(n, 1) - math.pi / 2
            pos[nid] = (CX + radius * math.cos(ang), CY + radius * math.sin(ang))

    def _h(s: str) -> float:
        return (sum(ord(c) for c in s) * 7) % 360 / 360

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_W}" height="{CANVAS_H}" '
        f'viewBox="0 0 {CANVAS_W} {CANVAS_H}">',
        f'<rect width="{CANVAS_W}" height="{CANVAS_H}" fill="#0f1420"/>',
        '<text x="30" y="42" fill="#e8eef7" font-size="20" font-family="monospace">'
        'relate-recall graph</text>',
        '<text x="30" y="64" fill="#8fa0b8" font-size="12" font-family="monospace">'
        'one Relate store, every relationship between the notes</text>',
    ]
    for a, b, t, w in edges:
        if a in pos and b in pos:
            x1, y1, x2, y2 = *pos[a], *pos[b]
            color = EDGE_COLOR.get(t, "#6b7a90")
            width = max(1.0, min(3.0, w or 1.0))
            dash = ' stroke-dasharray="5 4"' if t in ("SIMILAR", "CO_OCCURS") else ""
            op = "0.28" if t in ("SIMILAR", "CO_OCCURS") else "0.5"
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                         f'stroke="{color}" stroke-width="{width}" opacity="{op}"{dash}/>')
    for nid, name, kind in entities + notes + tags:
        x, y = pos[nid]
        fill = _kind_color(kind, str(name))
        r = 8 if kind == "Note" else 7
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" '
                     f'stroke="#0f1420" stroke-width="1.5"><title>{html.escape(str(name))}'
                     f'</title></circle>')
        parts.append(f'<text x="{x:.1f}" y="{y - 13:.1f}" fill="#dbe6f5" font-size="12" '
                     f'font-family="monospace" text-anchor="middle" opacity="0.92">'
                     f'{html.escape(str(name)[:26])}</text>')

    ly = 110
    for label, color in [("Entity (people + concepts)", PALETTE["Entity"]),
                         ("Note", PALETTE["Note"]), ("Tag", PALETTE["Tag"])]:
        parts.append(f'<circle cx="40" cy="{ly}" r="6" fill="{color}"/>'
                     f'<text x="54" y="{ly + 4}" fill="#cfd8e3" font-size="12" '
                     f'font-family="monospace">{label}</text>')
        ly += 24
    parts.append("</svg>")
    page = ("<!doctype html><html><head><meta charset='utf-8'>"
            "<title>relate-recall graph</title></head>"
            "<body style='margin:0;background:#0f1420'>" + "".join(parts) +
            "</body></html>")
    open(out, "w", encoding="utf-8").write(page)
    return out
