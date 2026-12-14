"""Semantic retrieval backed by persistent ChromaDB via LangChain."""
import os
from pathlib import Path

from langchain_chroma import Chroma

from .chunking_embedding import embed_query


def _vector_store() -> Chroma:
    root = Path(__file__).resolve().parents[2]
    persist_dir = Path(
        os.getenv("CHROMA_PERSIST_DIRECTORY", str(root / "data" / "chroma"))
    ).expanduser()
    persist_dir.mkdir(parents=True, exist_ok=True)
    return Chroma(
        collection_name=os.getenv("CHROMA_COLLECTION", "mgu_university_evidence"),
        persist_directory=str(persist_dir),
        embedding_function=None,
    )


def retrieve_semantic(query: dict, evidence_rows: list) -> list[dict]:
    if not evidence_rows:
        return []

    query_vector = embed_query(query["normalized"])
    store = _vector_store()
    collection = store._collection

    ids = [str(row.id) for row in evidence_rows]
    texts = [row.text for row in evidence_rows]
    metadatas = [
        {
            "evidence_id": str(row.id),
            "document_id": str(row.document_id),
            "page_number": int(row.page_number or 0),
            "ordinal": int(row.ordinal or 0),
        }
        for row in evidence_rows
    ]
    vectors = []
    import json
    for row in evidence_rows:
        vector = json.loads(row.embedding)
        if len(vector) != len(query_vector):
            raise ValueError(f"Evidence {row.id} has an incompatible embedding dimension")
        vectors.append(vector)

    # Synchronize the currently searchable/published evidence into Chroma.
    # This prevents deleted or unpublished evidence from remaining searchable.
    collection.upsert(
        ids=ids,
        embeddings=vectors,
        documents=texts,
        metadatas=metadatas,
    )
    existing = collection.get(include=["metadatas"])["ids"]
    stale_ids = [item for item in existing if item not in set(ids)]
    if stale_ids:
        collection.delete(ids=stale_ids)

    matches = store.similarity_search_by_vector_with_relevance_scores(
        query_vector, k=min(30, len(evidence_rows))
    )
    rows_by_id = {str(row.id): row for row in evidence_rows}
    candidates = []
    for document, relevance in matches:
        evidence_id = str(document.metadata.get("evidence_id", ""))
        evidence = rows_by_id.get(evidence_id)
        if evidence is None:
            continue
        candidates.append({
            "evidence": evidence,
            "semantic_score": max(0.0, min(1.0, float(relevance))),
        })
    return candidates
