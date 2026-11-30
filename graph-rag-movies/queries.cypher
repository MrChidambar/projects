// Handy queries for Neo4j Browser (http://localhost:7474)

// 1. See a slice of the graph
MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 100;

// 2. Most prolific actors
MATCH (p:Person)-[:ACTED_IN]->(m) RETURN p.name, count(m) AS movies ORDER BY movies DESC LIMIT 10;

// 3. Directors who also act
MATCH (p:Person)-[:DIRECTED]->(m:Movie)<-[:ACTED_IN]-(p) RETURN p.name, m.title LIMIT 25;

// 4. Frequent collaborators (actor pairs sharing 2+ movies)
MATCH (a:Person)-[:ACTED_IN]->(m)<-[:ACTED_IN]-(b:Person)
WHERE id(a) < id(b)
RETURN a.name, b.name, count(m) AS together ORDER BY together DESC LIMIT 15;

// 5. Genre popularity
MATCH (:Movie)-[:HAS_GENRE]->(g:Genre) RETURN g.name, count(*) AS n ORDER BY n DESC LIMIT 15;

// 6. Themes (after running scripts.enrich)
MATCH (:Movie)-[:HAS_THEME]->(t:Theme) RETURN t.name, count(*) AS n ORDER BY n DESC LIMIT 20;

// 7. Test the vector index directly (needs an embedding param)
// CALL db.index.vector.queryNodes('movie_embeddings', 5, $embedding) YIELD node, score RETURN node.title, score;
