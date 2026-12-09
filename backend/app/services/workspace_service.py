import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdate,
)


def _to_workspace_response(workspace: Workspace, role: str) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        owner_id=workspace.owner_id,
        role=role,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


def create_workspace(
    db: Session, owner: User, payload: WorkspaceCreate
) -> WorkspaceResponse:
    """Create a workspace and register the creator as its owner member."""
    workspace = Workspace(
        name=payload.name,
        description=payload.description,
        owner_id=owner.id,
    )
    db.add(workspace)
    db.flush()

    membership = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=owner.id,
        role="owner",
    )
    db.add(membership)
    db.commit()
    db.refresh(workspace)
    return _to_workspace_response(workspace, role="owner")


def list_user_workspaces(db: Session, user: User) -> list[WorkspaceResponse]:
    """List workspaces owned by or shared with the authenticated user."""
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .outerjoin(
            WorkspaceMember,
            (WorkspaceMember.workspace_id == Workspace.id)
            & (WorkspaceMember.user_id == user.id),
        )
        .where(
            or_(
                Workspace.owner_id == user.id,
                WorkspaceMember.user_id == user.id,
            )
        )
        .order_by(Workspace.created_at.desc())
    )

    rows = db.execute(stmt).all()
    results: list[WorkspaceResponse] = []
    for workspace, member_role in rows:
        role = "owner" if workspace.owner_id == user.id else (member_role or "member")
        results.append(_to_workspace_response(workspace, role=role))
    return results


def get_workspace_with_access(
    db: Session,
    workspace_id: uuid.UUID,
    user: User,
    *,
    require_owner: bool = False,
) -> tuple[Workspace, str]:
    """Load a workspace and enforce membership or ownership authorization."""
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        raise NotFoundError("Workspace not found.")

    if workspace.owner_id == user.id:
        return workspace, "owner"

    membership = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if membership is None:
        raise ForbiddenError("You do not have permission to access this workspace.")

    if require_owner and membership.role != "owner":
        raise ForbiddenError("Only the workspace owner can perform this action.")

    return workspace, membership.role


def get_workspace_for_user(
    db: Session, workspace_id: uuid.UUID, user: User
) -> WorkspaceResponse:
    """Return a single workspace if the user is a member or owner."""
    workspace, role = get_workspace_with_access(db, workspace_id, user)
    return _to_workspace_response(workspace, role=role)


def update_workspace(
    db: Session,
    workspace_id: uuid.UUID,
    user: User,
    payload: WorkspaceUpdate,
) -> WorkspaceResponse:
    """Update workspace metadata (owner only)."""
    workspace, role = get_workspace_with_access(
        db, workspace_id, user, require_owner=True
    )

    if "name" in payload.model_fields_set and payload.name is not None:
        workspace.name = payload.name
    if "description" in payload.model_fields_set:
        workspace.description = payload.description

    db.commit()
    db.refresh(workspace)
    return _to_workspace_response(workspace, role=role)


def delete_workspace(
    db: Session, workspace_id: uuid.UUID, user: User
) -> None:
    """Delete a workspace (owner only)."""
    workspace, _ = get_workspace_with_access(
        db, workspace_id, user, require_owner=True
    )
    db.delete(workspace)
    db.commit()
