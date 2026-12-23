from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..db import get_db
from ..deps import current_user, project_access, require
from ..ml import architectures
from ..models import Dataset, DatasetVersion, JobStatus, ModelVersion, RegisteredModel, TrainingJob, User
from ..schemas import JobDetailOut, JobOut, TrainIn
from ..security import can
from ..services import gpu as gpusvc
from .projects import visible_projects

router = APIRouter(prefix="/api", tags=["training"])


@router.get("/training/architectures")
def list_architectures(task: str, user: User = Depends(current_user)):
    return {"task": task, "options": architectures.options(task), "later": architectures.LATER.get(task)}


@router.post("/training/start", response_model=JobOut, status_code=201)
def start(body: TrainIn, request: Request, user: User = Depends(require("training.run")), db: Session = Depends(get_db)):
    project_access(db, user, body.project_id, write=True)
    v = db.get(DatasetVersion, body.dataset_version_id)
    if not v:
        raise HTTPException(404, "Dataset version not found.")
    d = db.get(Dataset, v.dataset_id)
    if d.project_id != body.project_id and d.visibility != "public":
        raise HTTPException(403, "That dataset belongs to another project.")
    task = d.task.value
    arch = architectures.find(task, body.architecture)
    if not arch:
        raise HTTPException(400, f"'{body.architecture}' is not available for {task}. "
                                 f"{architectures.LATER.get(task, '')}".strip())
    if task.startswith("tabular") or task == "text_classification":
        if not (body.target_column or v.target_column):
            raise HTTPException(400, "Choose the target column to predict.")
    if body.gpu_index is not None:
        present = {g["index"] for g in gpusvc.status()["gpus"]}
        if present and body.gpu_index not in present:
            raise HTTPException(400, f"GPU {body.gpu_index} does not exist. Available: {sorted(present)}.")
        if not present:
            raise HTTPException(400, "No NVIDIA GPU is visible to the platform. Choose CPU (simulated hardware mode).")
        if user.gpu_hours_used >= user.gpu_quota_hours:
            raise HTTPException(403, "Your GPU-hour quota is used up. Ask an administrator for more.")
    hp = body.model_dump(exclude={"project_id", "dataset_version_id", "name", "architecture", "gpu_index"})
    job = TrainingJob(project_id=body.project_id, dataset_version_id=v.id, user_id=user.id, name=body.name.strip(),
                      task=d.task, architecture=body.architecture, hyperparams=hp, gpu_index=body.gpu_index)
    db.add(job)
    db.commit()
    audit(db, request, user.id, "training.start", "training_job", job.id, architecture=body.architecture, gpu=body.gpu_index)
    return job


@router.get("/training", response_model=list[JobOut])
def list_jobs(project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(TrainingJob).order_by(TrainingJob.id.desc()).limit(500)
    if project_id:
        project_access(db, user, project_id)
        q = q.where(TrainingJob.project_id == project_id)
    elif not can(user.role, "training.all"):
        q = q.where(TrainingJob.project_id.in_([p.id for p in visible_projects(db, user)]))
    return db.scalars(q).all()


def get_job(db, user, job_id) -> TrainingJob:
    j = db.get(TrainingJob, job_id)
    if not j:
        raise HTTPException(404, "Job not found.")
    if not can(user.role, "training.all"):
        project_access(db, user, j.project_id)
    return j


@router.get("/training/{job_id}", response_model=JobDetailOut)
def job_detail(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_job(db, user, job_id)


@router.get("/training/{job_id}/log", response_class=PlainTextResponse)
def job_log(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_job(db, user, job_id)
    p = settings.storage_dir / "checkpoints" / f"job_{job_id}.log"
    return p.read_text(errors="replace")[-20000:] if p.exists() else ""


@router.post("/training/{job_id}/cancel", response_model=JobOut)
def cancel(job_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    j = get_job(db, user, job_id)
    if j.user_id != user.id and not can(user.role, "training.all"):
        raise HTTPException(403, "Only the job owner or an administrator can cancel it.")
    if j.status in (JobStatus.queued, JobStatus.running):
        j.cancel_requested = True
        if j.status == JobStatus.queued:
            j.status = JobStatus.cancelled
        db.commit()
        audit(db, request, user.id, "training.cancel", "training_job", j.id)
    return j


@router.get("/models")
def list_models(project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(RegisteredModel).order_by(RegisteredModel.id.desc())
    if project_id:
        project_access(db, user, project_id)
        q = q.where(RegisteredModel.project_id == project_id)
    elif not can(user.role, "projects.all"):
        q = q.where(RegisteredModel.project_id.in_([p.id for p in visible_projects(db, user)]))
    out = []
    for m in db.scalars(q):
        out.append({"id": m.id, "project_id": m.project_id, "name": m.name, "task": m.task.value, "architecture": m.architecture,
                    "owner_id": m.owner_id, "created_at": m.created_at,
                    "versions": [{"id": v.id, "version": v.version, "format": v.framework_format, "size_bytes": v.size_bytes,
                                  "metrics": v.metrics, "io": v.io_spec, "stage": v.stage, "job_id": v.training_job_id,
                                  "created_at": v.created_at} for v in m.versions]})
    return out


@router.get("/models/versions/{vid}/download")
def download(vid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = db.get(ModelVersion, vid)
    if not v:
        raise HTTPException(404, "Model version not found.")
    m = db.get(RegisteredModel, v.model_id)
    project_access(db, user, m.project_id)
    return FileResponse(v.path, filename=f"{m.name}_v{v.version}{'.pt' if v.framework_format == 'pytorch' else '.joblib'}")
