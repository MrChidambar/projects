from graphrag.utils import is_read_only, parse_json, split_names, strip_fences


def test_split_names():
    assert split_names("Tom Hanks, Meg Ryan and Bill Pullman") == ["Tom Hanks", "Meg Ryan", "Bill Pullman"]
    assert split_names("A. Smith & B. Jones") == ["A. Smith", "B. Jones"]


def test_split_names_junk():
    assert split_names("unknown") == []
    assert split_names(None) == []
    assert split_names(float("nan")) == []


def test_strip_fences():
    assert strip_fences("```cypher\nMATCH (n) RETURN n\n```") == "MATCH (n) RETURN n"
    assert strip_fences("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


def test_is_read_only():
    assert is_read_only("MATCH (m:Movie) RETURN count(m)")
    assert not is_read_only("MATCH (m) DETACH DELETE m")
    assert not is_read_only("CREATE (:Movie {title:'x'})")
    assert not is_read_only("MATCH (m) SET m.x = 1")


def test_parse_json():
    assert parse_json('{"a": 1}') == {"a": 1}
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": 1} hope that helps') == {"a": 1}
    assert parse_json("not json") is None
