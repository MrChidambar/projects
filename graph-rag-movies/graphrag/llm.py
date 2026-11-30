from functools import lru_cache

from anthropic import Anthropic

from . import config


@lru_cache(maxsize=1)
def _client():
    return Anthropic()


def chat(system, user, model=None, max_tokens=800):
    resp = _client().messages.create(
        model=model or config.MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return resp.content[0].text.strip()
