"""End-to-end tests for relate-recall using an in-memory Relate store."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import relate
from recall.ingest import ingest
from recall.ask import run as ask_run


def main() -> None:
    import tempfile
    tmp = os.path.join(tempfile.mkdtemp(), "test_notes.rl")
    store = ingest(os.path.join(os.path.dirname(__file__), "..", "sample_notes"),
                   store=tmp)
    db = relate.connect(tmp)

    assert store["notes"] == 9, f"expected 9 notes, got {store['notes']}"
    assert store["nodes"]["Note"] == 9
    assert store["edges"] > 30, "expected a populated graph"

    # hubs are computed
    out = ask_run(db, "who is the most connected")
    assert "cypher" in out, out

    # mentions resolve
    out = ask_run(db, "what notes mention prof carter")
    assert "Mentor call with Prof Carter" in out, out

    # multi-hop path resolves
    out = ask_run(db, "how is tf-idf connected to prof carter")
    assert "hops" in out and "tf-idf" in out, out

    # timeline and tags exist
    assert "2026-12-10" in ask_run(db, "timeline")
    assert "planning" in ask_run(db, "what tags")

    # the store file really exists and reopens
    assert os.path.exists("store/notes.rl")
    db2 = relate.connect("store/notes.rl")
    n = list(db2.execute("MATCH (n:Note) RETURN count(n) AS c"))[0]["c"]
    assert n == 9, n
    db2.close()

    print("all tests passed")
    db.close()


if __name__ == "__main__":
    main()
