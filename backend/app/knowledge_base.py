import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from .chunking_embedding import EMBEDDING_MODEL
from .models import Document, Evidence


def searchable_evidence(db: Session) -> list[Evidence]:
    statement = (
        select(Evidence)
        .join(Document)
        .options(joinedload(Evidence.document))
        .where(
            Document.status == "processed",
            Document.active.is_(True),
            Document.published.is_(True),
            Document.is_current.is_(True),
            Document.embedding_model == EMBEDDING_MODEL,
            Evidence.embedding_model == EMBEDDING_MODEL,
            Evidence.embedding.is_not(None),
        )
        .order_by(Document.document_key, Evidence.page_number, Evidence.ordinal)
    )
    return list(db.scalars(statement).unique().all())


def replace_document_index(db: Session, document: Document, chunks: list[dict], vectors: list[list[float]]) -> None:
    db.query(Evidence).filter(Evidence.document_id == document.id).delete(synchronize_session=False)
    db.add_all([
        Evidence(
            document_id=document.id,
            page_number=chunk["page_number"],
            heading=chunk["heading"],
            section=chunk["section"],
            subsection=chunk["subsection"],
            parent_section=chunk["parent_section"],
            text=chunk["text"],
            embedding=json.dumps(vector),
            embedding_model=EMBEDDING_MODEL,
            ordinal=chunk["ordinal"],
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ])
    document.embedding_model = EMBEDDING_MODEL


def knowledge_base_stats(db: Session) -> dict:
    documents = db.scalar(select(func.count(Document.id))) or 0
    published = db.scalar(select(func.count(Document.id)).where(Document.published.is_(True))) or 0
    active = db.scalar(select(func.count(Document.id)).where(
        Document.published.is_(True),
        Document.active.is_(True),
        Document.status == "processed",
        Document.is_current.is_(True),
    )) or 0
    evidence = db.scalar(select(func.count(Evidence.id)).join(Document).where(
        Document.published.is_(True),
        Document.active.is_(True),
        Document.status == "processed",
        Document.is_current.is_(True),
    )) or 0
    return {
        "documents": documents,
        "published_documents": published,
        "active_documents": active,
        "active_evidence_units": evidence,
        "embedding_model": EMBEDDING_MODEL,
    }
