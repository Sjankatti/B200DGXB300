from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import current_user, require
from ..models import ApiKey, AuditLog, Role, User
from ..schemas import ApiKeyOut, UserAdminIn, UserOut
from ..security import DEFAULT_QUOTAS, can, hash_password, new_api_key

router = APIRouter(prefix="/api", tags=["users"])


@router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(require("users.view")), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserAdminIn, request: Request, admin: User = Depends(require("users.manage")),
                db: Session = Depends(get_db)):
    if not body.email or not body.password or not body.full_name:
        raise HTTPException(400, "Email, full name and password are required.")
    if db.scalar(select(func.count()).select_from(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists.")
    role = body.role or Role.student
    if role == Role.super_admin and admin.role != Role.super_admin:
        raise HTTPException(403, "Only a super administrator can create another super administrator.")
    gq, cj, sq = DEFAULT_QUOTAS[role]
    u = User(email=body.email.lower(), full_name=body.full_name, department=body.department or "",
             password_hash=hash_password(body.password), role=role,
             gpu_quota_hours=body.gpu_quota_hours if body.gpu_quota_hours is not None else gq,
             max_concurrent_jobs=body.max_concurrent_jobs if body.max_concurrent_jobs is not None else cj,
             storage_quota_mb=body.storage_quota_mb if body.storage_quota_mb is not None else sq)
    db.add(u)
    db.commit()
    audit(db, request, admin.id, "user.create", "user", u.id, role=role.value)
    return u


@router.patch("/users/{uid}", response_model=UserOut)
def update_user(uid: int, body: UserAdminIn, request: Request, admin: User = Depends(require("users.manage")),
                db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found.")
    if (u.role == Role.super_admin or body.role == Role.super_admin) and admin.role != Role.super_admin:
        raise HTTPException(403, "Only a super administrator can change super administrators.")
    changes = body.model_dump(exclude_unset=True)
    if "password" in changes:
        u.password_hash = hash_password(changes.pop("password"))
    if "email" in changes:
        changes["email"] = changes["email"].lower()
    for k, v in changes.items():
        setattr(u, k, v)
    db.commit()
    audit(db, request, admin.id, "user.update", "user", u.id, fields=sorted(body.model_dump(exclude_unset=True)))
    return u


@router.get("/audit")
def audit_log(limit: int = 200, user: User = Depends(require("audit.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000))).all()
    names = {u.id: u.email for u in db.scalars(select(User))}
    return [{"id": r.id, "user": names.get(r.user_id, ""), "action": r.action, "target": f"{r.target_type}:{r.target_id}",
             "detail": r.detail, "ip": r.ip, "time": r.created_at} for r in rows]


@router.get("/apikeys", response_model=list[ApiKeyOut])
def my_keys(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(ApiKey).where(ApiKey.user_id == user.id)).all()


@router.post("/apikeys", status_code=201)
def create_key(name: str, request: Request, project_id: int | None = None, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    if not (can(user.role, "apikeys.create") or user.role in (Role.faculty, Role.research_scholar)):
        raise HTTPException(403, "Your role may not create API keys.")
    raw, prefix, h = new_api_key()
    k = ApiKey(user_id=user.id, project_id=project_id, name=name[:100], prefix=prefix, key_hash=h)
    db.add(k)
    db.commit()
    audit(db, request, user.id, "apikey.create", "apikey", k.id)
    return {"id": k.id, "key": raw, "note": "Copy this key now; it is not shown again."}


@router.delete("/apikeys/{kid}")
def revoke_key(kid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    k = db.get(ApiKey, kid)
    if not k or (k.user_id != user.id and not can(user.role, "users.manage")):
        raise HTTPException(404, "Key not found.")
    k.revoked = True
    db.commit()
    audit(db, request, user.id, "apikey.revoke", "apikey", kid)
    return {"ok": True}
