import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import ApiKey, Project, ProjectMember, User
from .security import can, hash_api_key, read_token


def current_user(request: Request, authorization: str = Header(default=""), x_api_key: str = Header(default=""),
                 db: Session = Depends(get_db)) -> User:
    user = None
    if authorization.lower().startswith("bearer "):
        try:
            data = read_token(authorization[7:])
        except jwt.PyJWTError:
            raise HTTPException(401, "Session expired or invalid. Sign in again.")
        user = db.get(User, int(data["sub"]))
    elif x_api_key:
        k = db.scalar(select(ApiKey).where(ApiKey.prefix == x_api_key[:12], ApiKey.revoked.is_(False)))
        if k and k.key_hash == hash_api_key(x_api_key):
            user = db.get(User, k.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Not signed in.")
    request.state.user_id = user.id
    return user


def require(perm: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not can(user.role, perm):
            raise HTTPException(403, f"Your role ({user.role.value}) may not do this ({perm}).")
        return user
    return dep


def project_access(db: Session, user: User, project_id: int, write: bool = False) -> Project:
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found.")
    if can(user.role, "projects.all") or p.owner_id == user.id:
        return p
    m = db.scalar(select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == user.id))
    if not m or (write and m.access == "viewer"):
        raise HTTPException(403, "You do not have access to this project.")
    return p
