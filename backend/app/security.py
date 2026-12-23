import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import settings
from .models import Role

ALGO = "HS256"


def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verify_password(p: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(p.encode(), h.encode())
    except ValueError:
        return False


def make_token(user_id: int, role: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_minutes)
    return jwt.encode({"sub": str(user_id), "role": role, "exp": exp}, settings.jwt_secret, algorithm=ALGO)


def read_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[ALGO])


def new_api_key() -> tuple[str, str, str]:
    """Returns (full key shown once, prefix stored, sha256 hash stored)."""
    raw = "aif_" + secrets.token_urlsafe(32)
    return raw, raw[:12], hashlib.sha256(raw.encode()).hexdigest()


def hash_api_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# Role-based permissions. Admin roles see and manage everything.
PERMISSIONS: dict[Role, set[str]] = {
    Role.super_admin: {"*"},
    Role.factory_admin: {"users.manage", "users.view", "projects.all", "datasets.all", "training.all", "gpu.manage",
                         "audit.view", "training.run", "datasets.write", "projects.create"},
    Role.faculty: {"projects.create", "datasets.write", "training.run", "users.view"},
    Role.research_scholar: {"projects.create", "datasets.write", "training.run"},
    Role.developer: {"projects.create", "datasets.write", "training.run", "apikeys.create"},
    Role.student: {"projects.create", "datasets.write", "training.run"},
}

DEFAULT_QUOTAS = {  # gpu hours, concurrent jobs, storage MB
    Role.super_admin: (1e6, 16, 1_000_000), Role.factory_admin: (1e6, 16, 1_000_000),
    Role.faculty: (200, 4, 100_000), Role.research_scholar: (100, 2, 50_000),
    Role.developer: (50, 2, 20_000), Role.student: (10, 1, 2_048),
}


def can(role: Role, perm: str) -> bool:
    p = PERMISSIONS.get(role, set())
    return "*" in p or perm in p
