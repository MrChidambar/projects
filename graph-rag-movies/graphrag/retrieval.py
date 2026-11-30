"""Graph RAG retrieval + answering.

answer(question, mode="auto") returns a dict:
  {answer, mode, context, cypher, movie_ids}
Modes: "hybrid" (vector + graph expansion), "cypher" (text2cypher), "auto" (LLM router).
"""
from neo4j.exceptions import Neo4jError

from . import config
from .db import run_read
from .embeddings import embed
from .llm import chat
from .utils import is_read_only, strip_fences

SCHEMA = """Nodes:
  (:Movie {id, title, year, plot})
  (:Person {name})            -- directors AND actors
  (:Genre {name})             -- lowercase, e.g. 'drama', 'sci-fi', 'comedy'
  (:Theme {name})             -- lowercase LLM-extracted themes (may be sparse)
  (:Character {name, movie_id})
Relationships:
  (:Person)-[:DIRECTED]->(:Movie)
  (:Person)-[:ACTED_IN]->(:Movie)
  (:Movie)-[:HAS_GENRE]->(:Genre)
  (:Movie)-[:HAS_THEME]->(:Theme)
  (:Character)-[:APPEARS_IN]->(:Movie)"""

CYPHER_SYSTEM = f"""You write Neo4j 5 Cypher for this schema:
{SCHEMA}

Rules: return ONE read-only query, no prose, no markdown fences. Add LIMIT 25 unless
aggregating. Match names with toLower(x.name) CONTAINS toLower('...').

Examples:
Q: Which actors appeared in the most movies?
MATCH (p:Person)-[:ACTED_IN]->(m:Movie) RETURN p.name AS actor, count(m) AS movies ORDER BY movies DESC LIMIT 10
Q: Who has directed and acted in the same movie?
MATCH (p:Person)-[:DIRECTED]->(m:Movie)<-[:ACTED_IN]-(p) RETURN p.name AS person, m.title AS movie LIMIT 25
"""

ROUTER_SYSTEM = (
    "Classify the question about a movie knowledge graph. Reply with exactly one word.\n"
    "semantic   = find or describe movies by plot, theme, mood, or a specific movie's story.\n"
    "analytical = counts, rankings, filters by year/genre/person, or relationships between people."
)

HYBRID_Q = """
CALL db.index.vector.queryNodes($index, $k, $emb) YIELD node AS m, score
RETURN m.id AS id, m.title AS title, m.year AS year, left(m.plot, 500) AS plot, score,
  COLLECT { MATCH (p:Person)-[:DIRECTED]->(m) RETURN p.name } AS directors,
  COLLECT { MATCH (p:Person)-[:ACTED_IN]->(m) RETURN p.name LIMIT 8 } AS cast,
  COLLECT { MATCH (m)-[:HAS_GENRE]->(g) RETURN g.name } AS genres,
  COLLECT { MATCH (m)-[:HAS_THEME]->(t) RETURN t.name } AS themes,
  COLLECT {
    MATCH (m)<-[:DIRECTED|ACTED_IN]-(p:Person)-[:DIRECTED|ACTED_IN]->(o:Movie)
    WHERE o <> m
    RETURN DISTINCT o.title + ' (' + o.year + ', via ' + p.name + ')' LIMIT 5
  } AS related
"""


def route(question):
    out = chat(ROUTER_SYSTEM, question, model=config.FAST_MODEL, max_tokens=5).lower()
    return "cypher" if "analytical" in out else "hybrid"


def vector_search(question, k=4):
    emb = embed(question)
    return run_read(HYBRID_Q, index=config.VECTOR_INDEX, k=k, emb=emb)


def format_context(hits):
    return "\n\n".join(
        f"# {h['title']} ({h['year']}) [similarity {h['score']:.2f}]\n"
        f"Directors: {', '.join(h['directors'])}\nCast: {', '.join(h['cast'])}\n"
        f"Genres: {', '.join(h['genres'])}\nThemes: {', '.join(h['themes']) or 'n/a'}\n"
        f"Plot: {h['plot']}\nConnected movies: {'; '.join(h['related']) or 'none'}"
        for h in hits
    )


def hybrid_answer(question, k=4):
    hits = vector_search(question, k)
    context = format_context(hits)
    answer = chat(
        "Answer using ONLY the movie graph context. Mention graph connections (shared "
        "directors/actors) when useful. If the context lacks the answer, say so.",
        f"Context:\n{context}\n\nQuestion: {question}",
    )
    return {"answer": answer, "mode": "hybrid", "context": context, "cypher": None,
            "movie_ids": [h["id"] for h in hits]}


def cypher_answer(question):
    cypher = strip_fences(chat(CYPHER_SYSTEM, question))
    rows, error = None, None
    for _ in range(2):  # one self-repair attempt
        if not is_read_only(cypher):
            return {"answer": "Refused: generated query was not read-only.", "mode": "cypher",
                    "context": "", "cypher": cypher, "movie_ids": []}
        try:
            rows = run_read(cypher)
            break
        except Neo4jError as e:
            error = str(e)
            cypher = strip_fences(chat(
                CYPHER_SYSTEM,
                f"Question: {question}\nPrevious query: {cypher}\nError: {error}\nReturn a fixed query."))
    if rows is None:
        return {"answer": f"Could not run a valid query. Last error: {error}", "mode": "cypher",
                "context": "", "cypher": cypher, "movie_ids": []}
    answer = chat("Answer the question from the Cypher results. Be concise.",
                  f"Question: {question}\nCypher: {cypher}\nResults: {rows[:50]}")
    return {"answer": answer, "mode": "cypher", "context": str(rows[:50]), "cypher": cypher,
            "movie_ids": []}


def answer(question, mode="auto"):
    if mode == "auto":
        mode = route(question)
    return cypher_answer(question) if mode == "cypher" else hybrid_answer(question)


SUBGRAPH_Q = """
MATCH (m:Movie) WHERE m.id IN $ids
MATCH (m)-[r]-(n) WHERE NOT n:Movie
RETURN m.id AS mid, m.title AS mtitle, type(r) AS rel,
       labels(n)[0] AS nlabel, n.name AS nname
LIMIT 200
"""


def subgraph(movie_ids):
    """Edges around retrieved movies, for visualization."""
    return run_read(SUBGRAPH_Q, ids=movie_ids) if movie_ids else []
