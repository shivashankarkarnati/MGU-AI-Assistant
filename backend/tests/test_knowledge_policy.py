import json

from app.chunking_embedding import EMBEDDING_MODEL
from app.knowledge_base import searchable_evidence
from app.main import UPLOAD_DIR, SessionLocal
from app.models import Document, Evidence


def _add_document(db, filename, *, active, published, current, status="processed", model=EMBEDDING_MODEL):
    document = Document(
        name=filename,
        original_name=filename,
        document_key=filename,
        content_hash=filename,
        document_type="regulation",
        version="1",
        status=status,
        active=active,
        published=published,
        is_current=current,
        file_path=filename,
        embedding_model=model,
    )
    db.add(document)
    db.flush()
    db.add(Evidence(
        document_id=document.id,
        text=f"evidence for {filename}",
        embedding=json.dumps([1.0]),
        embedding_model=EMBEDDING_MODEL,
        ordinal=0,
    ))
    return document


def test_retrieval_only_exposes_active_published_current_processed_evidence():
    with SessionLocal() as db:
        allowed = _add_document(
            db, "allowed", active=True, published=True, current=True,
        )
        _add_document(db, "inactive", active=False, published=True, current=True)
        _add_document(db, "unpublished", active=True, published=False, current=True)
        _add_document(db, "old-version", active=True, published=True, current=False)
        _add_document(db, "failed", active=True, published=True, current=True, status="failed")
        _add_document(db, "wrong-model", active=True, published=True, current=True, model="other-model")
        db.commit()

        rows = searchable_evidence(db)
        assert [row.document_id for row in rows] == [allowed.id]


def test_activation_makes_selected_version_current_and_deactivates_siblings(
    client, admin_headers,
):
    with SessionLocal() as db:
        old = _add_document(
            db, "same-document", active=True, published=True, current=True,
        )
        new = _add_document(
            db, "same-document", active=False, published=True, current=False,
        )
        old.version = "1"
        new.version = "2"
        db.commit()
        new_id = new.id
        old_id = old.id

    response = client.post(f"/api/admin/documents/{new_id}/toggle", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["active"] is True
    assert response.json()["is_current"] is True

    with SessionLocal() as db:
        old = db.get(Document, old_id)
        new = db.get(Document, new_id)
        assert old.active is False
        assert old.is_current is False
        assert new.active is True
        assert new.is_current is True


def test_document_delete_removes_index_record_and_stored_file(client, admin_headers):
    stored_file = UPLOAD_DIR / "delete-test-source.txt"
    stored_file.write_text("Temporary test source", encoding="utf-8")
    with SessionLocal() as db:
        document = _add_document(
            db, "delete-test", active=True, published=True, current=True,
        )
        document.file_path = str(stored_file)
        db.commit()
        document_id = document.id

    response = client.delete(
        f"/api/admin/documents/{document_id}",
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json() == {"deleted": True}
    assert not stored_file.exists()

    with SessionLocal() as db:
        assert db.get(Document, document_id) is None
