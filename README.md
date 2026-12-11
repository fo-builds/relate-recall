# relate-recall

Turn a folder of markdown notes into a queryable knowledge graph, stored as **one Relate file**.

Built for the [Relate by Neo4j Hackathon 2026](https://relate.devpost.com).

## Use case

A notes folder grows into a silo: hundreds of markdown files where you can no longer
answer "where did I write this?", "who was in that meeting?", or "how does concept A
connect to person B?". relate-recall reads every note once and answers those questions
as graph queries instead of greps.

The relationships that matter here:

- a **note** MENTIONS a **person** or a **concept** (from `@handles` and `[[wiki links]]`)
- a **note** is TAGGED with a **tag** (from frontmatter and inline `#tags`)
- two entities that share a note CO_OCCURS (with a count) — the "these two keep showing up together" signal
- two notes that cover the same ground are SIMILAR (TF-IDF cosine score, no model download)
- dated notes chain in a timeline via NEXT

Because it is a graph, the interesting answers are multi-hop: "how is tf-idf connected
to Prof Carter" resolves through the notes and the people in between, not a keyword match.

## How it uses Relate

- **Mode: single file.** The whole graph lives in one `notes.rl` file (`store/notes.rl` in this repo is a real, prebuilt store you can open right away).
- **Why this mode:** a personal knowledge tool should be as portable as the notes it indexes. One file means zero setup, zero server, zero cleanup, and the graph itself is the artifact you copy, inspect or back up. Relate's embedded store made that the natural choice; an in-memory mode would lose everything on exit and a directory layout would scatter what we want to keep in one place.
- **What the graph models:** 3 node kinds — `(:Note)`, `(:Entity)` (people and concepts), `(:Tag)` — and 5 relationship kinds: `MENTIONS`, `TAGGED`, `CO_OCCURS`, `SIMILAR`, `NEXT`.

Everything runs through Relate's Python wheel: schema constraints, `MERGE` upserts,
multi-hop `shortestPath` traversals and aggregations are all plain Cypher against the
embedded engine. No database server, no network calls.

## Setup and run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # relates-db (the Relate Python wheel)

# build the graph from the sample notes (or point at your own folder of .md files)
python -m recall --store store/notes.rl ingest sample_notes

# ask plain-English questions (planned to Cypher, answered by the embedded engine)
python -m recall --store store/notes.rl ask "how is tf-idf connected to prof carter"
python -m recall --store store/notes.rl ask "who is the most connected"
python -m recall --store store/notes.rl ask "what notes mention maya"
python -m recall --store store/notes.rl ask "stats"

# or drop straight into Cypher
python -m recall --store store/notes.rl query \
  "MATCH (e:Entity)<-[:MENTIONS]-(:Note) RETURN e.name, count(*) ORDER BY count(*) DESC"

# render the whole graph as one offline HTML/SVG file (no CDN, no server)
python -m recall --store store/notes.rl map graph.html

# run the tests (uses an in-memory store)
python tests/test_graph.py
```

Sample answers from the committed store:

```
$ python -m recall ask "how is tf-idf connected to prof carter"
2 hops: tf-idf -> Demo day plan -> Prof Carter

$ python -m recall ask "who is the most connected"
entity     | kind    | mentions
cypher     | Concept | 6
dev        | Person  | 5
maya       | Person  | 5
tf-idf     | Concept | 5
lena       | Person  | 4
```

## Where the data lives

`store/notes.rl` — a persistent Relate single-file store, prebuilt from
`sample_notes/` and committed to this repo, so judges can open and query it
immediately (`relate.connect("store/notes.rl")` or `python -m recall ...`).
Delete it and re-run `ingest` to rebuild from any folder of your own notes.

## Design notes

- **The ask planner is deliberately LLM-free.** Questions map to Cypher templates
  (path, hubs, mentions, similar, tags, timeline, stats) plus a text-search fallback,
  so the demo works offline with zero keys. The planner is a thin layer: the answers
  themselves are graph traversals, not string matching.
- **Similarity without a model.** TF-IDF cosine over note bodies produces the
  `SIMILAR` edges, keeping the whole pipeline dependency-free.
- **Transactions where it counts.** Ingest is one pass of parameterised `MERGE`s
  inside the embedded engine's transactions; the same store can be read while a
  fresh ingest runs in another process (Relate's WAL keeps the single file consistent).
