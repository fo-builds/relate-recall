"""A tiny query planner: plain-English questions to Cypher, no LLM needed."""
from __future__ import annotations
import re

TEMPLATES = [
    (r"(?:how|what) (?:are |is )?(.+?) connected to (.+?)[\?.!]?$", "path"),
    (r"path (?:from |between )?(.+?) (?:and|to) (.+?)[\?.!]?$", "path"),
    (r"who (?:is|are) the most connected", "hubs"),
    (r"(?:which|what) (?:entities|people|concepts) are hubs", "hubs"),
    (r"what notes mention (.+?)[\?.!]?$", "mentions"),
    (r"(?:which|what) notes talk about (.+?)[\?.!]?$", "mentions"),
    (r"notes similar to (.+?)[\?.!]?$", "similar"),
    (r"(?:which|what) notes (?:are )?orphaned|orphans", "orphans"),
    (r"(?:what|which) tags", "tags"),
    (r"timeline|what happened (?:in order|over time)", "timeline"),
    (r"stats|summary|overview", "stats"),
]

QUERIES = {
    "hubs": ("MATCH (e:Entity)<-[r:MENTIONS]-() RETURN e.name AS entity, "
             "labels(e)[1] AS kind, count(r) AS mentions "
             "ORDER BY mentions DESC LIMIT 5"),
    "mentions": ("MATCH (n:Note)-[:MENTIONS]->(e:Entity {name: $name}) "
                 "RETURN n.title AS note, n.date AS date ORDER BY date"),
    "similar": ("MATCH (a:Note)-[r:SIMILAR]->(b:Note) WHERE a.title = $name "
                "RETURN b.title AS note, r.score AS match ORDER BY match DESC"),
    "orphans": ("MATCH (n:Note) WHERE NOT (n)-[:MENTIONS]->() "
                "RETURN n.title AS note, n.date AS date"),
    "tags": ("MATCH (n:Note)-[:TAGGED]->(t:Tag) RETURN t.name AS tag, count(n) AS notes "
             "ORDER BY notes DESC LIMIT 10"),
    "timeline": ("MATCH (x:Note) WHERE x.date <> '' "
                 "RETURN x.date AS date, x.title AS title ORDER BY date"),
    "stats": ("MATCH (n) RETURN labels(n)[0] AS kind, count(*) AS nodes "
              "ORDER BY nodes DESC"),
}


def plan(question: str) -> tuple[str, dict | None, str | None]:
    q = question.strip().lower()
    for pat, kind in TEMPLATES:
        m = re.match(pat, q)
        if not m:
            continue
        if kind == "path":
            return "path", {"a": m.group(1).strip(), "b": m.group(2).strip()}, None
        if kind == "mentions":
            return "mentions", {"name": _entity_case(m.group(1))}, None
        if kind == "similar":
            return "similar", {"name": m.group(1).strip().title()}, None
        return kind, None, QUERIES[kind]
    return "search", {"q": q}, (
        "MATCH (e:Entity) WHERE toLower(e.name) CONTAINS $q "
        "RETURN e.name AS entity, labels(e)[1] AS kind "
        "UNION MATCH (n:Note) WHERE toLower(n.title) CONTAINS $q "
        "RETURN n.title AS entity, 'Note' AS kind LIMIT 10")


def _entity_case(s: str) -> str:
    s = s.strip().strip("?.!").strip()
    return " ".join(w.capitalize() if w.islower() else w for w in s.split())


PATH_Q = (
    "MATCH (a:Entity), (b:Entity) WHERE toLower(a.name) = toLower($a) "
    "AND toLower(b.name) = toLower($b) "
    "MATCH p = shortestPath((a)-[*..6]-(b)) "
    "RETURN [n IN nodes(p) | coalesce(n.name, n.title)] AS chain, length(p) AS hops")

PATH_NOTE_Q = (
    "MATCH (a:Entity), (b:Entity) WHERE toLower(a.name) = toLower($a) "
    "AND toLower(b.name) = toLower($b) "
    "MATCH p = shortestPath((a)-[:MENTIONS|TAGGED|NEXT*..6]-(b)) "
    "RETURN [n IN nodes(p) | coalesce(n.name, n.title)] AS chain, length(p) AS hops")


def run(db, question: str) -> str:
    kind, params, literal = plan(question)
    if literal is None and kind in QUERIES:
        literal = QUERIES[kind]
    if kind == "path":
        params = {"a": _entity_case(params["a"]), "b": _entity_case(params["b"])}
        rows = list(db.execute(PATH_NOTE_Q, params)) or list(db.execute(PATH_Q, params))
        if not rows:
            return f"No path found between '{params['a']}' and '{params['b']}' within 6 hops."
        r = rows[0]
        n_hops = r["hops"]
        return f"{n_hops} hop{'s' if n_hops != 1 else ''}: " + " -> ".join(r["chain"])
    rows = list(db.execute(literal, params or {}))
    if not rows:
        return "Nothing found for that question."
    keys = [k for k in rows[0].keys()]
    lines = [" | ".join(keys)]
    for row in rows[:20]:
        lines.append(" | ".join(str(row[k]) for k in keys))
    return "\n".join(lines)
