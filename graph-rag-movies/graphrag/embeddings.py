from functools import lru_cache

from sentence_transformers import SentenceTransformer

from . import config


@lru_cache(maxsize=1)
def _model():
    return SentenceTransformer(config.EMBED_MODEL)


def embed(texts, show_progress=False):
    """Return normalized embeddings (list of lists) for a str or list of str."""
    single = isinstance(texts, str)
    vecs = _model().encode([texts] if single else texts, batch_size=64,
                           normalize_embeddings=True, show_progress_bar=show_progress)
    out = [v.tolist() for v in vecs]
    return out[0] if single else out
