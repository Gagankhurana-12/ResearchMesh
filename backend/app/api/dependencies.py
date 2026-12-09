import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.models.workspace import Workspace
from app.services.workspace_service import get_workspace_with_access

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT token and return the authenticated active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid Bearer authentication token.")

    payload = decode_access_token(credentials.credentials)
    raw_user_id = payload.get("sub")
    try:
        user_id = uuid.UUID(str(raw_user_id))
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid token subject.") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Authenticated user no longer exists or is inactive.")

    return user


def require_workspace_access(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Workspace:
    """Route dependency ensuring current_user is an owner or member of workspace."""
    workspace, _ = get_workspace_with_access(db, workspace_id, current_user)
    return workspace


def require_workspace_owner(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Workspace:
    """Route dependency ensuring current_user owns the workspace."""
    workspace, _ = get_workspace_with_access(
        db, workspace_id, current_user, require_owner=True
    )
    return workspace
