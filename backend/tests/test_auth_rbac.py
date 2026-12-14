def test_public_registration_always_creates_normal_user(client):
    response = client.post("/api/auth/register", json={
        "email": "role-test@example.test",
        "name": "Role Test",
        "password": "Long-Enough-Password",
        "role": "ADMIN",
    })
    assert response.status_code == 422

    registration = client.post("/api/auth/register", json={
        "email": "normal-test@example.test",
        "name": "Normal Test",
        "password": "Long-Enough-Password",
    })
    assert registration.status_code == 201
    assert registration.json()["user"]["role"] == "NORMAL_USER"


def test_admin_routes_are_denied_to_unauthenticated_and_normal_users(client, normal_account):
    endpoint = "/api/admin/users"
    assert client.get(endpoint).status_code == 401

    headers = {"Authorization": f"Bearer {normal_account['access_token']}"}
    requests = [
        ("GET", "/api/documents", None, None),
        ("GET", "/api/admin/documents/1", None, None),
        ("GET", "/api/admin/documents/1/preview", None, None),
        ("POST", "/api/admin/documents", None, {"file": ("restricted.txt", b"private", "text/plain")}),
        ("POST", "/api/admin/documents/1/publish", None, None),
        ("POST", "/api/admin/documents/1/toggle", None, None),
        ("POST", "/api/admin/documents/1/reprocess", None, None),
        ("DELETE", "/api/admin/documents/1", None, None),
        ("GET", "/api/admin/knowledge-base", None, None),
        ("POST", "/api/admin/rag-test", {"question": "test"}, None),
        ("GET", "/api/admin/users", None, None),
        ("POST", "/api/admin/users", {
            "email": "created-by-user@example.test",
            "name": "Unauthorized",
            "password": "Long-Enough-Password",
            "role": "ADMIN",
        }, None),
        ("PATCH", "/api/admin/users/1/role", {"role": "ADMIN"}, None),
        ("PATCH", "/api/admin/users/1/status", {"is_active": False}, None),
        ("GET", "/api/admin/audit", None, None),
        ("POST", "/api/chat/attachment", None, {"file": ("private.txt", b"private", "text/plain")}),
    ]
    for method, url, json_body, files in requests:
        response = client.request(method, url, headers=headers, json=json_body, files=files)
        assert response.status_code == 403, f"{method} {url}: {response.status_code} {response.text}"


def test_role_is_resolved_from_database_for_existing_token(client, admin_headers, normal_account):
    account = normal_account["user"]
    response = client.patch(
        f"/api/admin/users/{account['id']}/role",
        headers=admin_headers,
        json={"role": "ADMIN"},
    )
    assert response.status_code == 200

    old_token_headers = {"Authorization": f"Bearer {normal_account['access_token']}"}
    assert client.get("/api/admin/users", headers=old_token_headers).status_code == 200
    assert client.get("/api/me", headers=old_token_headers).json()["role"] == "ADMIN"


def test_last_active_admin_cannot_demote_themselves(client, admin_headers):
    account = client.get("/api/me", headers=admin_headers).json()
    response = client.patch(
        f"/api/admin/users/{account['id']}/role",
        headers=admin_headers,
        json={"role": "NORMAL_USER"},
    )
    assert response.status_code == 409
