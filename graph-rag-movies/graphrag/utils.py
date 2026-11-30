"""Pure helper functions (no DB / network) so they are easy to unit test."""
import json
import re

_JUNK = {"unknown", "nan", "none", ""}
_WRITE_RE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|CALL)\b", re.I
)


def split_names(value):
    """'A, B and C' -> ['A', 'B', 'C']; drops junk values."""
    if value is None or str(value).strip().lower() in _JUNK:
        return []
    parts = re.split(r",|&|\band\b|;|/", str(value))
    return [p.strip() for p in parts if 1 < len(p.strip()) < 60]


def strip_fences(text):
    """Remove ```cypher ... ``` fences an LLM may add."""
    return re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip()).strip()


def is_read_only(cypher):
    return not _WRITE_RE.search(cypher)


def parse_json(text):
    """Parse JSON from an LLM reply, tolerating fences / surrounding prose."""
    text = strip_fences(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return None
