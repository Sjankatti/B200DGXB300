from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import (AuditLog, Dataset, Deployment, FineTuneJob, GpuAllocation, InferenceLog, JobStatus, LLMModel,
                      ModelVersion, OnnxExport, Project, TensorRTEngine, TrainingJob, User)
from ..services import gpu as gpusvc

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = lambda m, *w: db.scalar(select(func.count()).select_from(m).where(*w)) or 0
    g = gpusvc.status()
    cards = {
        "total_users": c(User), "total_projects": c(Project), "total_datasets": c(Dataset),
        "trained_models": c(ModelVersion, ModelVersion.framework_format.in_(["pytorch", "sklearn"])),
        "onnx_models": c(OnnxExport, OnnxExport.valid.is_(True)),
        "tensorrt_models": c(TensorRTEngine, TensorRTEngine.status == JobStatus.succeeded),
        "triton_deployments": c(Deployment, Deployment.status == "running"),
        "hosted_llms": c(LLMModel, LLMModel.status == "loaded"), "finetune_jobs": c(FineTuneJob),
        "available_gpus": sum(1 for x in g["gpus"] if (x.get("utilization") or 0) < 10),
        "total_gpus": len(g["gpus"]),
        "active_training_jobs": c(TrainingJob, TrainingJob.status == JobStatus.running),
        "queued_training_jobs": c(TrainingJob, TrainingJob.status == JobStatus.queued),
        "inference_requests": c(InferenceLog),
    }
    since = datetime.now(timezone.utc) - timedelta(days=13)
    days = [(since + timedelta(days=i)).date().isoformat() for i in range(14)]
    jobs = db.execute(select(TrainingJob.created_at, TrainingJob.status).where(TrainingJob.created_at >= since)).all()
    per_day = {d: {"date": d, "succeeded": 0, "failed": 0, "other": 0} for d in days}
    for t, s in jobs:
        k = t.date().isoformat() if t else None
        if k in per_day:
            per_day[k]["succeeded" if s == JobStatus.succeeded else "failed" if s == JobStatus.failed else "other"] += 1
    acts = db.execute(select(AuditLog.created_at).where(AuditLog.created_at >= since)).all()
    activity = {d: 0 for d in days}
    for (t,) in acts:
        if t and t.date().isoformat() in activity:
            activity[t.date().isoformat()] += 1
    dept = {}
    for a, u in db.execute(select(GpuAllocation, User).join(User, User.id == GpuAllocation.user_id)).all():
        end = a.ended_at or datetime.now(timezone.utc)
        st = a.started_at if a.started_at.tzinfo else a.started_at.replace(tzinfo=timezone.utc)
        en = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
        dept[u.department or "Unassigned"] = dept.get(u.department or "Unassigned", 0) + (en - st).total_seconds() / 3600
    perf = []
    for v in db.scalars(select(ModelVersion).order_by(ModelVersion.id.desc()).limit(10)):
        acc = v.metrics.get("accuracy", v.metrics.get("r2"))
        perf.append({"model": f"{v.model_id}.v{v.version}", "score": acc, "metric": "accuracy" if "accuracy" in v.metrics else "r2"})
    return {"cards": cards, "gpus": g["gpus"], "gpu_mode": g["mode"],
            "training_jobs": list(per_day.values()), "user_activity": [{"date": d, "events": n} for d, n in activity.items()],
            "gpu_hours_by_department": [{"department": k, "hours": round(v, 2)} for k, v in sorted(dept.items(), key=lambda x: -x[1])],
            "model_performance": perf[::-1]}


@router.get("/gpu/status")
def gpu_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = gpusvc.status()
    active = db.execute(select(TrainingJob, User).join(User, User.id == TrainingJob.user_id)
                        .where(TrainingJob.status == JobStatus.running)).all()
    st["jobs"] = [{"job_id": j.id, "name": j.name, "user": u.email, "gpu": j.gpu_index, "device": j.device,
                   "progress": j.progress} for j, u in active]
    return st
