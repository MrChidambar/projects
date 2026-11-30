"""LLM enrichment: extract themes + main characters from plots into the graph.
   python -m scripts.enrich 300     (uses the fast/cheap model)"""
import sys

from graphrag import config
from graphrag.db import run_read, run_write
from graphrag.llm import chat
from graphrag.utils import parse_json

SYSTEM = """Extract structured data from a movie plot. Reply with ONLY JSON:
{"themes": ["3-5 short lowercase themes, e.g. 'revenge', 'redemption'"],
 "characters": ["up to 5 main character names that appear in the plot"]}"""

WRITE = """
MATCH (m:Movie {id: $id})
SET m.enriched = true
FOREACH (t IN $themes | MERGE (x:Theme {name: t}) MERGE (m)-[:HAS_THEME]->(x))
FOREACH (c IN $chars  | MERGE (x:Character {name: c, movie_id: $id}) MERGE (x)-[:APPEARS_IN]->(m))
"""


def main(n):
    movies = run_read(
        "MATCH (m:Movie) WHERE m.enriched IS NULL "
        "RETURN m.id AS id, m.title AS title, m.plot AS plot LIMIT $n", n=n)
    print(f"Enriching {len(movies)} movies with {config.FAST_MODEL}...")
    for i, m in enumerate(movies, 1):
        try:
            data = parse_json(chat(SYSTEM, f"Title: {m['title']}\nPlot: {m['plot'][:1500]}",
                                   model=config.FAST_MODEL, max_tokens=300)) or {}
        except Exception as e:  # keep going on API hiccups
            print(f"  skip {m['title']}: {e}")
            continue
        themes = [t.strip().lower() for t in data.get("themes", []) if isinstance(t, str)]
        chars = [c.strip() for c in data.get("characters", []) if isinstance(c, str)]
        run_write(WRITE, id=m["id"], themes=themes[:5], chars=chars[:5])
        if i % 25 == 0:
            print(f"  {i}/{len(movies)}")
    print("Done.")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 300)
