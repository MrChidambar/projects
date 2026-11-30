# Movie Graph RAG (Neo4j + Hugging Face + Claude)

Graph RAG over Wikipedia movie plots
([`vishnupriyavr/wiki-movie-plots-with-summaries`](https://huggingface.co/datasets/vishnupriyavr/wiki-movie-plots-with-summaries)).

## Architecture
```
HF dataset ──ingest──▶ Neo4j  (Movie / Person / Genre + plot embeddings + vector index)
                         ▲
        LLM enrich ──────┘     (Theme / Character nodes extracted from plots)

question ─▶ router ─┬─ semantic   ─▶ vector search ─▶ graph expansion ─▶ LLM answer
                    └─ analytical ─▶ text2Cypher (read-only, self-repair) ─▶ LLM answer
```

## Graph model
```
(Person)-[:DIRECTED]->(Movie)<-[:ACTED_IN]-(Person)
(Movie)-[:HAS_GENRE]->(Genre)   (Movie)-[:HAS_THEME]->(Theme)   (Character)-[:APPEARS_IN]->(Movie)
```

## Project layout
```
graphrag/        config, db, embeddings, llm, utils, retrieval (the core library)
scripts/         ingest.py, enrich.py, evaluate.py
app.py           Streamlit chat UI with subgraph visualization
cli.py           terminal chat
tests/           unit tests for pure helpers
queries.cypher   handy exploration queries
docker-compose.yml, Makefile, requirements.txt, .env.example
```

## Quick start
```bash
docker compose up -d                       # Neo4j: http://localhost:7474 (neo4j / password123)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                       # add ANTHROPIC_API_KEY

python -m scripts.ingest 2000              # load + embed 2000 movies
python -m scripts.enrich 300               # optional: LLM themes/characters
streamlit run app.py                       # UI
python cli.py "movies about revenge"       # or terminal
python -m scripts.evaluate 20              # hybrid vs cypher accuracy
pytest -q                                  # unit tests
```
(`make up install ingest enrich app test eval` also works.)

## Example questions
- Semantic: "A movie about a detective hunting a serial killer"
- Analytical: "Which actors appeared in the most movies?"
- Multi-hop: "Which actors have worked with the director of <title>?"

## Notes
- Cypher mode runs in a READ session and rejects write keywords.
- Neo4j 5.26+ required (vector index + `COLLECT {}` subqueries).
- Enrichment uses the cheaper fast model; adjust counts to control API cost.
