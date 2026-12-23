from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import current_user, project_access, require
from ..models import Project, ProjectMember, User
from ..schemas import MemberIn, ProjectIn, ProjectOut
from ..security import can

router = APIRouter(prefix="/api/projects", tags=["projects"])


def visible_projects(db: Session, user: User):
    q = select(Project).order_by(Project.id.desc())
    if not can(user.role, "projects.all"):
        q = q.where(or_(Project.owner_id == user.id,
                        Project.id.in_(select(ProjectMember.project_id).where(ProjectMember.user_id == user.id))))
    return db.scalars(q).all()


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return visible_projects(db, user)


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, request: Request, user: User = Depends(require("projects.create")),
                   db: Session = Depends(get_db)):
    p = Project(name=body.name.strip(), description=body.description, owner_id=user.id)
    db.add(p)
    db.flush()
    db.add(ProjectMember(project_id=p.id, user_id=user.id, access="owner"))
    db.commit()
    audit(db, request, user.id, "project.create", "project", p.id)
    return p


@router.get("/{pid}/members")
def members(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, user, pid)
    rows = db.scalars(select(ProjectMember).where(ProjectMember.project_id == pid)).all()
    return [{"user_id": m.user_id, "email": m.user.email, "name": m.user.full_name, "access": m.access} for m in rows]


@router.post("/{pid}/members", status_code=201)
def add_member(pid: int, body: MemberIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = project_access(db, user, pid, write=True)
    if p.owner_id != user.id and not can(user.role, "projects.all"):
        raise HTTPException(403, "Only the project owner can add members.")
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if not u:
        raise HTTPException(404, "No user with that email.")
    m = db.scalar(select(ProjectMember).where(ProjectMember.project_id == pid, ProjectMember.user_id == u.id))
    if m:
        m.access = body.access
    else:
        db.add(ProjectMember(project_id=pid, user_id=u.id, access=body.access))
    db.commit()
    audit(db, request, user.id, "project.member_add", "project", pid, member=u.id, access=body.access)
    return {"ok": True}


@router.delete("/{pid}")
def delete_project(pid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = project_access(db, user, pid, write=True)
    if p.owner_id != user.id and not can(user.role, "projects.all"):
        raise HTTPException(403, "Only the project owner can delete it.")
    db.delete(p)
    db.commit()
    audit(db, request, user.id, "project.delete", "project", pid)
    return {"ok": True}
