from .nlp_query import process_query
from .relevance_ranking import rank_evidence
from .semantic_retrieval import retrieve_semantic


def retrieve(evidence_rows: list, question: str, limit: int = 6) -> list[dict]:
    query = process_query(question)
    candidates = retrieve_semantic(query, evidence_rows)
    return rank_evidence(query, candidates, limit)
