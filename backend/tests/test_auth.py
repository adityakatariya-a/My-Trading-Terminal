from __future__ import annotations

from tests.conftest import register_and_login


def test_register_login_me_logout(test_env):
    client, _, _ = test_env
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "Passw0rd!",
            "display_name": "Alice",
        },
    )
    assert registered.status_code == 201, registered.text
    assert registered.json()["email"] == "alice@example.com"

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "Passw0rd!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["display_name"] == "Alice"

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204

    after = client.get("/api/v1/auth/me", headers=headers)
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "UNAUTHORIZED"


def test_duplicate_email_conflicts(test_env):
    client, _, _ = test_env
    payload = {
        "email": "dup@example.com",
        "password": "Passw0rd!",
        "display_name": "Dup",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    second = client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "CONFLICT"


def test_wrong_password_rejected(test_env):
    client, _, _ = test_env
    register_and_login(client, "bob@example.com")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "WrongPass1"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_FAILED"


def test_weak_password_rejected(test_env):
    client, _, _ = test_env
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.com", "password": "short", "display_name": "W"},
    )
    assert response.status_code == 422


def test_protected_route_requires_token(test_env):
    client, _, _ = test_env
    response = client.get("/api/v1/account/capital")
    assert response.status_code == 401
