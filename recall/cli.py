"""recall - command line for the relate-recall knowledge graph."""
from __future__ import annotations
import argparse
import sys

from .ingest import ingest
from .ask import run as ask_run
from .mapview import render


def _open(store: str):
    import relate
    return relate.connect(store)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="recall",
                                 description="Turn markdown notes into a queryable "
                                             "knowledge graph with Relate by Neo4j.")
    ap.add_argument("--store", default="notes.rl", help="Relate store file or directory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ingest", help="build/refresh the graph from a folder of .md notes")
    p.add_argument("folder")
    p.add_argument("--fresh", action="store_true", help="wipe and rebuild the store")
    p = sub.add_parser("ask", help="ask a plain-English question")
    p.add_argument("question")
    p = sub.add_parser("query", help="run raw Cypher")
    p.add_argument("cypher")
    p = sub.add_parser("map", help="render the graph to an offline HTML file")
    p.add_argument("out", nargs="?", default="graph.html")
    p = sub.add_parser("stats", help="node/edge counts")

    a = ap.parse_args(argv)
    if a.cmd == "ingest":
        r = ingest(a.folder, a.store, fresh=a.fresh)
        print(f"ingested {r['notes']} notes into {r['store']}")
        for kind, n in r["nodes"].items():
            print(f"  {kind:<8} {n}")
        print(f"  edges    {r['edges']}")
        return 0
    db = _open(a.store)
    try:
        if a.cmd == "ask":
            print(ask_run(db, a.question))
        elif a.cmd == "query":
            for row in db.execute(a.cypher):
                print(" | ".join(str(row[k]) for k in row.keys()))
        elif a.cmd == "map":
            print("wrote", render(db, a.out))
        elif a.cmd == "stats":
            for row in db.execute("MATCH (n) RETURN labels(n)[0] AS kind, count(*) AS n "
                                  "ORDER BY n DESC"):
                print(f"{row['kind']:<8} {row['n']}")
            for row in db.execute("MATCH ()-[r]->() RETURN count(r) AS n"):
                print(f"{'edges':<8} {row['n']}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
