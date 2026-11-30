from functools import lru_cache

from neo4j import READ_ACCESS, GraphDatabase

from . import config


@lru_cache(maxsize=1)
def driver():
    return GraphDatabase.driver(config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD))


def run_read(cypher, **params):
    """Execute in a READ-only session (extra safety for LLM-written Cypher)."""
    with driver().session(default_access_mode=READ_ACCESS) as s:
        return s.run(cypher, **params).data()


def run_write(cypher, **params):
    with driver().session() as s:
        return s.run(cypher, **params).data()


def stats():
    q = """
    RETURN
      count { (:Movie) } AS movies,
      count { (:Person) } AS people,
      count { (:Genre) } AS genres,
      count { (:Theme) } AS themes,
      count { (:Character) } AS characters
    """
    return run_read(q)[0]
