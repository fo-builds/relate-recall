"""Turn a folder of markdown notes into a queryable knowledge graph in Relate."""
from __future__ import annotations
import datetime as _dt
import math
import os
import re
from collections import Counter
from pathlib import Path

import relate

FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)
WIKILINK = re.compile(r"\[\[([^\]]+)\]\]")
MENTION = re.compile(r"@([A-Za-z][\w'-]*)")
TAG = re.compile(r"(?:^|\s)#([A-Za-z][\w-]*)")
WORD = re.compile(r"[a-z][a-z0-9'-]+")
STOP = set("""a an and are as at be by for from has have in into is it its of on or
that the their this to was were with you your i we they he she them then than so
if but not no yes can will would should our out up down about over under one two
new more most some all any each which who whom whose when where why how what""".split())

SCHEMA = """
CREATE CONSTRAINT note_path IF NOT EXISTS FOR (n:Note) REQUIRE n.path IS UNIQUE;
CREATE CONSTRAINT entity_name IF NOT EXISTS FOR (n:Entity) REQUIRE n.name IS UNIQUE;
CREATE CONSTRAINT tag_name IF NOT EXISTS FOR (n:Tag) REQUIRE n.name IS UNIQUE;
"""


def _frontmatter(text: str) -> tuple[dict, str]:
    m = FRONT.match(text)
    if not m:
        return {}, text
    meta, body = {}, m.group(0)
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, text[len(m.group(0)):]


def _tokens(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 2]


def ingest(folder: str, store: str = "notes.rl", fresh: bool = False) -> dict:
    root = Path(folder)
    notes = sorted(p for p in root.rglob("*.md"))
    if not notes:
        raise SystemExit(f"no .md files under {folder}")
    db = relate.connect(store)
    for stmt in SCHEMA.strip().split(";\n"):
        if stmt.strip():
            db.execute(stmt)
    db.execute("MATCH (n) DETACH DELETE n")

    docs, tf = [], []
    for p in notes:
        meta, body = _frontmatter(p.read_text(encoding="utf-8"))
        title = meta.get("title") or p.stem.replace("-", " ").replace("_", " ")
        date = meta.get("date") or ""
        toks = _tokens(body)
        tf.append(Counter(toks))
        docs.append({"path": str(p), "title": title, "date": date, "body": body,
                     "tokens": toks, "meta": meta})

    n_docs = len(docs)
    df = Counter()
    for c in tf:
        df.update(set(c))

    for d in docs:
        words = len(d["tokens"])
        db.execute(
            "MERGE (n:Note {path: $path}) "
            "SET n.title=$title, n.date=$date, n.words=$words, n.summary=$summary",
            {"path": d["path"], "title": d["title"], "date": d["date"],
             "words": words, "summary": d["body"].strip().splitlines()[0][:160]})

    # timeline
    dated = sorted((d for d in docs if d["date"]), key=lambda d: d["date"])
    for a, b in zip(dated, dated[1:]):
        db.execute(
            "MATCH (a:Note {path:$a}), (b:Note {path:$b}) MERGE (a)-[:NEXT]->(b)",
            {"a": a["path"], "b": b["path"]})

    # entities: [[wiki links]] and @people, from body and title
    for d in docs:
        text = d["title"] + "\n" + d["body"]
        people = set(MENTION.findall(text))
        concepts = set(WIKILINK.findall(text))
        tags = set(d["meta"].get("tags", "").split(",")) if d["meta"].get("tags") else set()
        tags |= set(TAG.findall(text))
        tags = {t.strip().lower() for t in tags if t.strip()}
        for raw in sorted(people):
            name = raw.replace("_", " ").title()
            db.execute(
                "MERGE (e:Entity:Person {name:$name}) "
                "WITH e MATCH (n:Note {path:$path}) MERGE (n)-[:MENTIONS]->(e)",
                {"name": name, "path": d["path"]})
        for name in sorted(concepts):
            db.execute(
                "MERGE (e:Entity:Concept {name:$name}) "
                "WITH e MATCH (n:Note {path:$path}) MERGE (n)-[:MENTIONS]->(e)",
                {"name": name.strip(), "path": d["path"]})
        for t in sorted(tags):
            db.execute(
                "MERGE (t:Tag {name:$t}) WITH t MATCH (n:Note {path:$path}) "
                "MERGE (n)-[:TAGGED]->(t)",
                {"t": t, "path": d["path"]})

    # co-occurrence between entities sharing a note
    db.execute(
        "MATCH (n:Note)-[:MENTIONS]->(e1:Entity), (n)-[:MENTIONS]->(e2:Entity) "
        "WHERE e1.name < e2.name "
        "MERGE (e1)-[r:CO_OCCURS]->(e2) ON CREATE SET r.notes = 1 "
        "ON MATCH SET r.notes = r.notes + 1")

    # TF-IDF cosine similarity between notes -> :SIMILAR {score}
    idf = {w: math.log((1 + n_docs) / (1 + df[w])) + 1 for w in df}
    vecs = []
    for c in tf:
        v = {w: (1 + math.log(f)) * idf[w] for w, f in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({w: x / norm for w, x in v.items()})
    for i in range(n_docs):
        for j in range(i + 1, n_docs):
            vi, vj = vecs[i], vecs[j]
            small, big = (vi, vj) if len(vi) < len(vj) else (vj, vi)
            score = sum(x * big.get(w, 0.0) for w, x in small.items())
            if score >= 0.08:
                db.execute(
                    "MATCH (a:Note {path:$a}), (b:Note {path:$b}) "
                    "MERGE (a)-[r:SIMILAR]->(b) SET r.score = round($s, 3)",
                    {"a": docs[i]["path"], "b": docs[j]["path"], "s": round(score, 3)})

    counts = {}
    for row in db.execute(
            "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS c ORDER BY c DESC"):
        counts[row["label"]] = row["c"]
    edges = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS c"))[0]["c"]
    db.close()
    return {"notes": n_docs, "nodes": counts, "edges": edges, "store": store}
