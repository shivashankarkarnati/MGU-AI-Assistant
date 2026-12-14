from sqlalchemy import create_engine, inspect, text

from app import main as main_module
from app.main import SessionLocal
from app.models import Conversation, Message


def _headers(account):
    return {"Authorization": f"Bearer {account['access_token']}"}


def _register(client, email="other@example.test"):
    response = client.post("/api/auth/register", json={
        "email": email,
        "name": "Other User",
        "password": "Other-Password-2026",
    })
    assert response.status_code == 201
    return response.json()


def _conversation(owner_id, title="Test conversation", **values):
    with SessionLocal() as db:
        conversation = Conversation(user_id=owner_id, title=title, **values)
        db.add(conversation)
        db.flush()
        db.add(Message(conversation_id=conversation.id, role="user", content="Question"))
        db.add(Message(conversation_id=conversation.id, role="assistant", content="Answer"))
        db.commit()
        return conversation.id


def _owner_id(account):
    return account["user"]["id"]


def test_pin_rename_close_reopen_and_delete_persist(client, normal_account):
    headers = _headers(normal_account)
    conversation_id = _conversation(_owner_id(normal_account))

    pin = client.patch(
        f"/api/conversations/{conversation_id}/pin",
        headers=headers,
        json={"is_pinned": True},
    )
    assert pin.status_code == 200
    assert pin.json()["is_pinned"] is True
    assert client.get("/api/conversations", headers=headers).json()[0]["is_pinned"] is True
    unpin = client.patch(
        f"/api/conversations/{conversation_id}/pin",
        headers=headers,
        json={"is_pinned": False},
    )
    assert unpin.status_code == 200
    assert unpin.json()["is_pinned"] is False

    rename = client.patch(
        f"/api/conversations/{conversation_id}/title",
        headers=headers,
        json={"title": "Renamed conversation"},
    )
    assert rename.status_code == 200
    assert rename.json()["title"] == "Renamed conversation"
    assert client.patch(
        f"/api/conversations/{conversation_id}/title",
        headers=headers,
        json={"title": "   "},
    ).status_code == 400

    close = client.post(f"/api/conversations/{conversation_id}/close", headers=headers)
    assert close.status_code == 200
    assert close.json()["is_closed"] is True
    reopen = client.post(f"/api/conversations/{conversation_id}/reopen", headers=headers)
    assert reopen.status_code == 200
    assert reopen.json()["is_closed"] is False

    delete = client.delete(f"/api/conversations/{conversation_id}", headers=headers)
    assert delete.status_code == 200
    assert client.get(f"/api/conversations/{conversation_id}", headers=headers).status_code == 404


def test_projects_validate_ownership_and_move_conversations(client, normal_account):
    headers = _headers(normal_account)
    conversation_id = _conversation(_owner_id(normal_account))
    project = client.post("/api/projects", headers=headers, json={"name": "Study plans"})
    assert project.status_code == 201

    moved = client.patch(
        f"/api/conversations/{conversation_id}/project",
        headers=headers,
        json={"project_id": project.json()["id"]},
    )
    assert moved.status_code == 200
    assert moved.json()["project_name"] == "Study plans"
    assert client.get("/api/projects", headers=headers).json() == [project.json()]

    invalid = client.patch(
        f"/api/conversations/{conversation_id}/project",
        headers=headers,
        json={"project_id": 999999},
    )
    assert invalid.status_code == 400


def test_share_is_read_only_revocable_and_does_not_expose_owner(client, normal_account):
    headers = _headers(normal_account)
    conversation_id = _conversation(_owner_id(normal_account), title="Shared title")
    shared = client.post(f"/api/conversations/{conversation_id}/share", headers=headers)
    assert shared.status_code == 200
    token = shared.json()["share_token"]

    public = client.get(f"/api/shared/{token}")
    assert public.status_code == 200
    assert public.json()["title"] == "Shared title"
    assert public.json()["messages"][0]["content"] == "Question"
    assert "email" not in public.text
    assert "user_id" not in public.text

    assert client.post(
        f"/api/shared/{token}",
        json={"question": "Not allowed"},
    ).status_code == 405
    assert client.delete(f"/api/conversations/{conversation_id}/share", headers=headers).status_code == 200
    assert client.get(f"/api/shared/{token}").status_code == 404


def test_lock_uses_hash_and_requires_short_lived_unlock(client, normal_account):
    headers = _headers(normal_account)
    conversation_id = _conversation(_owner_id(normal_account))
    lock = client.post(
        f"/api/conversations/{conversation_id}/lock",
        headers=headers,
        json={"password": "Conversation-Secret-2026"},
    )
    assert lock.status_code == 200
    assert lock.json()["is_locked"] is True

    with SessionLocal() as db:
        conversation = db.get(Conversation, conversation_id)
        assert conversation.lock_password_hash != "Conversation-Secret-2026"
        assert conversation.lock_password_hash.startswith("pbkdf2_sha256$")

    assert client.get(f"/api/conversations/{conversation_id}", headers=headers).status_code == 423
    assert client.post(
        f"/api/conversations/{conversation_id}/access",
        headers=headers,
        json={"password": "wrong-password"},
    ).status_code == 401
    access = client.post(
        f"/api/conversations/{conversation_id}/access",
        headers=headers,
        json={"password": "Conversation-Secret-2026"},
    )
    assert access.status_code == 200
    unlock_headers = headers | {"X-Conversation-Unlock": access.json()["unlock_token"]}
    assert client.get(f"/api/conversations/{conversation_id}", headers=unlock_headers).status_code == 200
    assert client.post(
        f"/api/conversations/{conversation_id}/share",
        headers=headers,
    ).status_code == 409

    unlock = client.post(
        f"/api/conversations/{conversation_id}/unlock",
        headers=headers,
        json={"password": "Conversation-Secret-2026"},
    )
    assert unlock.status_code == 200
    assert unlock.json()["is_locked"] is False
    assert client.get(f"/api/conversations/{conversation_id}", headers=headers).status_code == 200


def test_conversation_access_is_owner_only_and_admin_can_delete(client, normal_account, admin_headers):
    owner_headers = _headers(normal_account)
    other = _register(client)
    other_headers = _headers(other)
    conversation_id = _conversation(_owner_id(normal_account))

    assert client.get(f"/api/conversations/{conversation_id}", headers=other_headers).status_code == 404
    assert client.patch(
        f"/api/conversations/{conversation_id}/pin",
        headers=other_headers,
        json={"is_pinned": True},
    ).status_code == 404
    assert client.delete(f"/api/conversations/{conversation_id}", headers=admin_headers).status_code == 200


def test_invalid_project_and_empty_title_are_rejected(client, normal_account):
    headers = _headers(normal_account)
    conversation_id = _conversation(_owner_id(normal_account))
    assert client.patch(
        f"/api/conversations/{conversation_id}/project",
        headers=headers,
        json={"project_id": 999999},
    ).status_code == 400
    assert client.patch(
        f"/api/conversations/{conversation_id}/title",
        headers=headers,
        json={"title": ""},
    ).status_code == 422


def test_existing_conversation_schema_is_migrated_in_place(tmp_path, monkeypatch):
    migration_engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    with migration_engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE users ("
            "id INTEGER PRIMARY KEY, email VARCHAR NOT NULL, name VARCHAR NOT NULL, "
            "password_hash VARCHAR NOT NULL, role VARCHAR NOT NULL, created_at TIMESTAMP)"
        ))
        connection.execute(text(
            "CREATE TABLE conversations ("
            "id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, title VARCHAR, "
            "created_at TIMESTAMP, updated_at TIMESTAMP)"
        ))
        connection.execute(text(
            "CREATE TABLE documents ("
            "id INTEGER PRIMARY KEY, original_name VARCHAR NOT NULL, document_key VARCHAR NOT NULL, "
            "active BOOLEAN NOT NULL DEFAULT 0, status VARCHAR)"
        ))
        connection.execute(text(
            "CREATE TABLE evidence ("
            "id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL, text TEXT NOT NULL, "
            "page_number INTEGER, ordinal INTEGER NOT NULL DEFAULT 0)"
        ))
        connection.execute(text(
            "CREATE TABLE audit_logs ("
            "id INTEGER PRIMARY KEY, action VARCHAR NOT NULL, details TEXT, created_at TIMESTAMP)"
        ))

    monkeypatch.setattr(main_module, "engine", migration_engine)
    main_module._migrate_schema()

    columns = {
        column["name"]
        for column in inspect(migration_engine).get_columns("conversations")
    }
    assert {
        "project_id",
        "is_pinned",
        "closed_at",
        "is_locked",
        "lock_password_hash",
        "lock_version",
        "share_token_hash",
        "context_summary",
        "summary_through_message_id",
        "summary_updated_at",
    }.issubset(columns)
    message_columns = {
        column["name"]
        for column in inspect(migration_engine).get_columns("messages")
    }
    assert {"response_language", "response_language_label"}.issubset(message_columns)
    assert inspect(migration_engine).has_table("projects")
    migration_engine.dispose()
