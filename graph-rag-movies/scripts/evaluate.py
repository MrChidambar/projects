"""Auto-evaluation against graph ground truth.   python -m scripts.evaluate 20

For N random movies, asks "Who directed X?" and "Name an actor in X" and checks the answer
contains a true name from the graph. Compares hybrid vs cypher so you can see where each wins.
"""
import sys

from graphrag.db import run_read
from graphrag.retrieval import cypher_answer, hybrid_answer

Q = """
MATCH (m:Movie)<-[:DIRECTED]-(d:Person) WITH m, collect(d.name) AS directors
MATCH (m)<-[:ACTED_IN]-(a:Person) WITH m, directors, collect(a.name) AS actors
RETURN m.title AS title, m.year AS year, directors, actors ORDER BY rand() LIMIT $n
"""


def main(n):
    movies = run_read(Q, n=n)
    scores = {"hybrid": [0, 0], "cypher": [0, 0]}
    for m in movies:
        tests = [
            (f"Who directed {m['title']} ({m['year']})?", m["directors"]),
            (f"Name an actor who appeared in {m['title']} ({m['year']}).", m["actors"]),
        ]
        for question, truth in tests:
            for mode, fn in [("hybrid", hybrid_answer), ("cypher", cypher_answer)]:
                ans = fn(question)["answer"].lower()
                ok = any(t.lower() in ans for t in truth)
                scores[mode][0] += ok
                scores[mode][1] += 1
    print("\nResults (answer contains a ground-truth name):")
    for mode, (ok, total) in scores.items():
        print(f"  {mode:7s} {ok}/{total} = {ok / max(total, 1):.0%}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
