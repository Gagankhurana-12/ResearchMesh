import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from app.services.workspace_service import (
    create_workspace,
    delete_workspace,
    get_workspace_for_user,
    list_user_workspaces,
    update_workspace,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.post(
    "",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new research workspace",
)
def create_workspace_route(
    payload: WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    """Create a workspace owned by the authenticated user."""
    return create_workspace(db, current_user, payload)


@router.get(
    "",
    response_model=list[WorkspaceResponse],
    summary="List workspaces accessible to the current user",
)
def list_workspaces_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceResponse]:
    """Return all workspaces owned by or shared with the current user."""
    return list_user_workspaces(db, current_user)


@router.get(
    "/{workspace_id}",
    response_model=WorkspaceResponse,
    summary="Get a workspace by ID",
)
def get_workspace_route(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    """Fetch a workspace if the authenticated user has access."""
    return get_workspace_for_user(db, workspace_id, current_user)


@router.patch(
    "/{workspace_id}",
    response_model=WorkspaceResponse,
    summary="Update a workspace (owner only)",
)
def update_workspace_route(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    """Update workspace details; restricted to workspace owner."""
    return update_workspace(db, workspace_id, current_user, payload)


@router.delete(
    "/{workspace_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a workspace (owner only)",
)
def delete_workspace_route(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a workspace and its owned resources; restricted to workspace owner."""
    delete_workspace(db, workspace_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
