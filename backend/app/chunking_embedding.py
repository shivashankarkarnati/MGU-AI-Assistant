import os
from functools import lru_cache


EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
MAX_CHUNK_WORDS = 240
CHUNK_OVERLAP_WORDS = 36


class EmbeddingUnavailableError(RuntimeError):
    pass


@lru_cache(maxsize=2)
def _embedding_model(model_name: str):
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(model_name)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise EmbeddingUnavailableError(
            f"Embedding model {model_name!r} is unavailable. Check the model name and model cache."
        ) from exc


@lru_cache(maxsize=1)
def _cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder

    try:
        return CrossEncoder(model_name)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise EmbeddingUnavailableError(
            f"Cross-encoder {model_name!r} is unavailable. Check the model name and model cache."
        ) from exc


def chunk_sections(sections: list[dict]) -> list[dict]:
    chunks = []
    ordinal = 0
    for section in sections:
        words = section["text"].split()
        if not words:
            continue
        start = 0
        while start < len(words):
            end = min(start + MAX_CHUNK_WORDS, len(words))
            chunk = dict(section)
            chunk["text"] = " ".join(words[start:end])
            chunk["ordinal"] = ordinal
            chunks.append(chunk)
            ordinal += 1
            if end == len(words):
                break
            start = end - CHUNK_OVERLAP_WORDS
    return chunks


def embed_texts(texts: list[str], model_name: str = EMBEDDING_MODEL) -> list[list[float]]:
    if not texts:
        return []
    model = _embedding_model(model_name)
    try:
        vectors = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
    except (RuntimeError, ValueError) as exc:
        raise EmbeddingUnavailableError("The embedding model failed while encoding text") from exc
    return [vector.astype(float).tolist() for vector in vectors]


def embed_query(text: str, model_name: str = EMBEDDING_MODEL) -> list[float]:
    return embed_texts([text], model_name)[0]


def rerank_pairs(pairs: list[tuple[str, str]], model_name: str = RERANKER_MODEL) -> list[float]:
    if not pairs:
        return []
    scores = _cross_encoder(model_name).predict(pairs, show_progress_bar=False)
    return [float(score) for score in scores]
