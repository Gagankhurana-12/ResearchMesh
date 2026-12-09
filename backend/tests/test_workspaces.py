import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.workspace import WorkspaceMember


def _register_and_login(
    client: TestClient, email: str, full_name: str
) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    return user_id, login.json()["access_token"]


def test_workspaces_require_authentication(db_client: TestClient) -> None:
    list_res = db_client.get("/api/v1/workspaces")
    create_res = db_client.post(
        "/api/v1/workspaces", json={"name": "Unauthorized Lab"}
    )

    assert list_res.status_code == 401
    assert create_res.status_code == 401


def test_create_and_list_workspaces_assigns_owner_membership(
    db_client: TestClient,
) -> None:
    user_id, token = _register_and_login(
        db_client, "owner@example.com", "Owner User"
    )
    headers = {"Authorization": f"Bearer {token}"}

    create_res = db_client.post(
        "/api/v1/workspaces",
        json={
            "name": "LLM Alignment Corpus",
            "description": "Papers on RLHF and mechanistic interpretability",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    workspace = create_res.json()
    assert workspace["name"] == "LLM Alignment Corpus"
    assert workspace["owner_id"] == user_id
    assert workspace["role"] == "owner"

    session_factory = get_session_factory()
    assert session_factory is not None
    with session_factory() as db:
        membership = db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == uuid.UUID(workspace["id"]),
                WorkspaceMember.user_id == uuid.UUID(user_id),
            )
        )
        assert membership is not None
        assert membership.role == "owner"

    list_res = db_client.get("/api/v1/workspaces", headers=headers)
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) == 1
    assert items[0]["id"] == workspace["id"]


def test_workspace_ownership_and_unauthorized_access_protection(
    db_client: TestClient,
) -> None:
    _, owner_token = _register_and_login(
        db_client, "owner2@example.com", "Owner Two"
    )
    intruder_id, intruder_token = _register_and_login(
        db_client, "intruder@example.com", "Other User"
    )
    member_id, member_token = _register_and_login(
        db_client, "collaborator@example.com", "Collaborator User"
    )

    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    intruder_headers = {"Authorization": f"Bearer {intruder_token}"}
    member_headers = {"Authorization": f"Bearer {member_token}"}

    created = db_client.post(
        "/api/v1/workspaces",
        json={"name": "Private Lab"},
        headers=owner_headers,
    ).json()
    workspace_id = created["id"]

    # Non-member cannot list, read, update, or delete owner's workspace
    assert db_client.get("/api/v1/workspaces", headers=intruder_headers).json() == []
    assert (
        db_client.get(
            f"/api/v1/workspaces/{workspace_id}", headers=intruder_headers
        ).status_code
        == 403
    )
    assert (
        db_client.patch(
            f"/api/v1/workspaces/{workspace_id}",
            json={"name": "Hijacked"},
            headers=intruder_headers,
        ).status_code
        == 403
    )
    assert (
        db_client.delete(
            f"/api/v1/workspaces/{workspace_id}", headers=intruder_headers
        ).status_code
        == 403
    )

    # Add a shared member with role="member": can read/list, cannot update/delete
    session_factory = get_session_factory()
    assert session_factory is not None
    with session_factory() as db:
        db.add(
            WorkspaceMember(
                workspace_id=uuid.UUID(workspace_id),
                user_id=uuid.UUID(member_id),
                role="member",
            )
        )
        db.commit()

    member_get = db_client.get(
        f"/api/v1/workspaces/{workspace_id}", headers=member_headers
    )
    assert member_get.status_code == 200
    assert member_get.json()["role"] == "member"
    assert (
        db_client.patch(
            f"/api/v1/workspaces/{workspace_id}",
            json={"name": "Renamed by Member"},
            headers=member_headers,
        ).status_code
        == 403
    )
    assert (
        db_client.delete(
            f"/api/v1/workspaces/{workspace_id}", headers=member_headers
        ).status_code
        == 403
    )

    # Owner can update and delete
    patch_res = db_client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "Renamed Lab", "description": "Updated notes"},
        headers=owner_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Renamed Lab"
    assert patch_res.json()["description"] == "Updated notes"

    delete_res = db_client.delete(
        f"/api/v1/workspaces/{workspace_id}", headers=owner_headers
    )
    assert delete_res.status_code == 204
    assert (
        db_client.get(
            f"/api/v1/workspaces/{workspace_id}", headers=owner_headers
        ).status_code
        == 404
    )
    assert intruder_id != member_id


def test_workspace_create_validates_blank_name(db_client: TestClient) -> None:
    _, token = _register_and_login(db_client, "val@example.com", "Validator")
    res = db_client.post(
        "/api/v1/workspaces",
        json={"name": "   "},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"
