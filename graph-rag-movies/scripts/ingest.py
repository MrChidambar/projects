"""Load Wikipedia movie plots from Hugging Face into Neo4j.   python -m scripts.ingest 2000"""
import sys

from datasets import load_dataset

from graphrag import config
from graphrag.db import run_write
from graphrag.embeddings import embed
from graphrag.utils import split_names

BATCH = 200

CYPHER = """
UNWIND $rows AS r
MERGE (m:Movie {id: r.id})
SET m.title = r.title, m.year = r.year, m.plot = r.plot, m.embedding = r.embedding
FOREACH (d IN r.directors | MERGE (p:Person {name: d}) MERGE (p)-[:DIRECTED]->(m))
FOREACH (a IN r.actors    | MERGE (p:Person {name: a}) MERGE (p)-[:ACTED_IN]->(m))
FOREACH (g IN r.genres    | MERGE (x:Genre  {name: g}) MERGE (m)-[:HAS_GENRE]->(x))
"""


def load_rows(n):
    df = load_dataset(config.HF_DATASET, split="train").to_pandas()
    df = df[(df["Origin/Ethnicity"] == "American") & (df["Release Year"] >= 1980)]
    df = df[df["Cast"].notna() & df["Director"].notna()]
    df = df.sample(n=min(n, len(df)), random_state=42).reset_index(drop=True)
    rows = []
    for _, r in df.iterrows():
        plot = r["plot_summary"] if "plot_summary" in df.columns else None
        plot = plot if isinstance(plot, str) and plot.strip() else str(r["Plot"])[:1500]
        rows.append({
            "id": f"{r['Title']}-{int(r['Release Year'])}",
            "title": r["Title"], "year": int(r["Release Year"]), "plot": plot,
            "directors": split_names(r["Director"]),
            "actors": split_names(r["Cast"]),
            "genres": [g.lower() for g in split_names(r["Genre"])],
        })
    return rows


def main(n):
    print(f"Loading dataset, sampling {n} movies...")
    rows = load_rows(n)
    print("Embedding plots...")
    for r, v in zip(rows, embed([r["plot"] for r in rows], show_progress=True)):
        r["embedding"] = v

    for label, prop in [("Movie", "id"), ("Person", "name"), ("Genre", "name")]:
        run_write(f"CREATE CONSTRAINT {label.lower()}_{prop} IF NOT EXISTS "
                  f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")
    run_write(f"""CREATE VECTOR INDEX {config.VECTOR_INDEX} IF NOT EXISTS
        FOR (m:Movie) ON (m.embedding)
        OPTIONS {{indexConfig: {{`vector.dimensions`: {config.EMBED_DIM},
                                 `vector.similarity_function`: 'cosine'}}}}""")
    for i in range(0, len(rows), BATCH):
        run_write(CYPHER, rows=rows[i:i + BATCH])
        print(f"  wrote {min(i + BATCH, len(rows))}/{len(rows)}")
    print("Done. Next: python -m scripts.enrich 300   (optional LLM enrichment)")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2000)
