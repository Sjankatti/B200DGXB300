from fastapi import Request
from sqlalchemy.orm import Session

from .models import AuditLog


def audit(db: Session, request: Request | None, user_id: int | None, action: str, target_type: str = "",
          target_id="", **detail):
    ip = request.client.host if request and request.client else ""
    db.add(AuditLog(user_id=user_id, action=action, target_type=target_type, target_id=str(target_id), detail=detail, ip=ip))
    db.commit()
