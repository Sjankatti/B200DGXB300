from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..db import get_db
from ..deps import current_user
from ..models import Role, User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import DEFAULT_QUOTAS, hash_password, make_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    if not settings.allow_self_registration:
        raise HTTPException(403, "Self-registration is closed. Ask an administrator for an account.")
    if db.scalar(select(func.count()).select_from(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists.")
    gq, cj, sq = DEFAULT_QUOTAS[Role.student]
    u = User(email=body.email.lower(), full_name=body.full_name.strip(), department=body.department.strip(),
             password_hash=hash_password(body.password), role=Role.student, gpu_quota_hours=gq,
             max_concurrent_jobs=cj, storage_quota_mb=sq, last_login_at=datetime.now(timezone.utc))
    db.add(u)
    db.commit()
    audit(db, request, u.id, "user.register", "user", u.id)
    return TokenOut(access_token=make_token(u.id, u.role.value), user=UserOut.model_validate(u))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not u or not verify_password(body.password, u.password_hash):
        audit(db, request, u.id if u else None, "user.login_failed", "user", u.id if u else "", email=body.email.lower())
        raise HTTPException(401, "Wrong email or password.")
    if not u.is_active:
        raise HTTPException(403, "This account is disabled.")
    u.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, request, u.id, "user.login", "user", u.id)
    return TokenOut(access_token=make_token(u.id, u.role.value), user=UserOut.model_validate(u))


@router.post("/logout")
def logout(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    audit(db, request, user.id, "user.logout", "user", user.id)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
