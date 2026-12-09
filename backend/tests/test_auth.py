from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import create_access_token, verify_password
from app.db.session import get_session_factory
from app.models.user import User


def test_register_hashes_password_and_hides_hash_in_response(
    db_client: TestClient,
) -> None:
    plaintext_password = "StrongPassword123!"
    response = db_client.post(
        "/api/v1/auth/register",
        json={
            "email": "Researcher@Example.com",
            "full_name": "Ada Lovelace",
            "password": plaintext_password,
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "researcher@example.com"
    assert data["full_name"] == "Ada Lovelace"
    assert data["is_active"] is True
    assert "hashed_password" not in data
    assert "password" not in data

    session_factory = get_session_factory()
    assert session_factory is not None
    with session_factory() as db:
        user = db.scalar(
            select(User).where(User.email == "researcher@example.com")
        )
        assert user is not None
        assert user.hashed_password != plaintext_password
        assert verify_password(plaintext_password, user.hashed_password)


def test_register_duplicate_email_returns_conflict(
    db_client: TestClient,
) -> None:
    payload = {
        "email": "dup@example.com",
        "full_name": "First User",
        "password": "StrongPassword123!",
    }
    first = db_client.post("/api/v1/auth/register", json=payload)
    second = db_client.post("/api/v1/auth/register", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"


def test_login_and_me_authentication_flow(db_client: TestClient) -> None:
    db_client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "full_name": "Alice Researcher",
            "password": "StrongPassword123!",
        },
    )

    login_res = db_client.post(
        "/api/v1/auth/login",
        json={
            "email": "ALICE@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert login_res.status_code == 200
    token_data = login_res.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["access_token"]
    assert "hashed_password" not in token_data["user"]

    me_res = db_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["email"] == "alice@example.com"
    assert "hashed_password" not in me_data


def test_login_invalid_credentials_returns_401(db_client: TestClient) -> None:
    db_client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@example.com",
            "full_name": "Bob Researcher",
            "password": "StrongPassword123!",
        },
    )

    bad_password = db_client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "WrongPassword!"},
    )
    unknown_email = db_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPassword123!"},
    )

    assert bad_password.status_code == 401
    assert bad_password.json()["error"]["code"] == "unauthorized"
    assert unknown_email.status_code == 401


def test_protected_route_rejects_missing_invalid_and_expired_tokens(
    db_client: TestClient,
) -> None:
    missing = db_client.get("/api/v1/auth/me")
    malformed = db_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )

    reg = db_client.post(
        "/api/v1/auth/register",
        json={
            "email": "expired@example.com",
            "full_name": "Expired User",
            "password": "StrongPassword123!",
        },
    )
    user_id = reg.json()["id"]
    expired_token, _ = create_access_token(
        user_id, expires_delta=timedelta(seconds=-10)
    )
    expired = db_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert missing.status_code == 401
    assert malformed.status_code == 401
    assert expired.status_code == 401
