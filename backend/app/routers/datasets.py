import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..db import get_db
from ..deps import current_user, project_access, require
from ..models import Dataset, DatasetVersion, ProjectMember, TaskType, User
from ..schemas import CleanIn, DatasetOut, DatasetVersionOut, SplitIn
from ..security import can
from ..services import datasets as ds

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
CHUNK = 1024 * 1024


def ds_root(dataset_id: int) -> Path:
    return Path(settings.storage_dir) / "datasets" / str(dataset_id)


def data_path(v: DatasetVersion) -> Path:
    return Path(v.path)


async def save_upload(file: UploadFile, user: User) -> Path:
    suffix = Path(file.filename or "upload").suffix.lower()
    tmp = Path(tempfile.mkstemp(suffix=suffix, dir=Path(settings.storage_dir) / "tmp")[1])
    size, limit = 0, settings.max_upload_mb * CHUNK
    remaining = (user.storage_quota_mb - user.storage_used_mb) * CHUNK
    with open(tmp, "wb") as out:
        while chunk := await file.read(CHUNK):
            size += len(chunk)
            if size > limit:
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, f"File larger than {settings.max_upload_mb} MB.")
            if size > remaining:
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, "This upload would exceed your storage quota.")
            out.write(chunk)
    return tmp


def dir_size(p: Path) -> int:
    return p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def get_dataset(db: Session, user: User, dataset_id: int, write=False) -> Dataset:
    d = db.get(Dataset, dataset_id)
    if not d:
        raise HTTPException(404, "Dataset not found.")
    if d.visibility == "public" and not write:
        return d
    if not can(user.role, "datasets.all"):
        project_access(db, user, d.project_id, write=write)
    return d


def get_version(db: Session, d: Dataset, version: int) -> DatasetVersion:
    v = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == d.id, DatasetVersion.version == version))
    if not v:
        raise HTTPException(404, "Version not found.")
    return v


def _new_version(db, d: Dataset, user: User, kind: str, path: Path, vdir: Path, note: str, parent: int | None,
                 target_column=None) -> DatasetVersion:
    stats = ds.compute_stats(kind, path)
    n = (db.scalar(select(func.max(DatasetVersion.version)).where(DatasetVersion.dataset_id == d.id)) or 0) + 1
    if vdir.name != f"v{n}":
        final = vdir.parent / f"v{n}"
        shutil.move(str(vdir), str(final))
        path = final / path.relative_to(vdir)
        vdir = final
    size = dir_size(vdir)
    v = DatasetVersion(dataset_id=d.id, version=n, path=str(path), size_bytes=size, n_rows=stats.get("rows", 0),
                       target_column=target_column, stats=stats, note=note, parent_version=parent, created_by=user.id)
    db.add(v)
    user.storage_used_mb = (user.storage_used_mb or 0) + size / CHUNK
    db.commit()
    return v


@router.post("/upload", response_model=DatasetOut, status_code=201)
async def upload(request: Request, project_id: int = Form(...), name: str = Form(...), task: TaskType = Form(...),
                 target_column: str | None = Form(None), file: UploadFile = File(...),
                 user: User = Depends(require("datasets.write")), db: Session = Depends(get_db)):
    project_access(db, user, project_id, write=True)
    (Path(settings.storage_dir) / "tmp").mkdir(parents=True, exist_ok=True)
    tmp = await save_upload(file, user)
    d = Dataset(project_id=project_id, name=name.strip()[:200], task=task, kind="pending", created_by=user.id)
    db.add(d)
    db.flush()
    vdir = ds_root(d.id) / "incoming"
    try:
        kind, path = ds.ingest(tmp, vdir)
        if target_column and kind == "tabular":
            cols = ds.read_table(path).columns
            if target_column not in cols:
                raise ds.DatasetError(f"Target column '{target_column}' is not in the file. Columns: {', '.join(map(str, cols))}")
        d.kind = kind
        _new_version(db, d, user, kind, path, vdir, f"Uploaded {file.filename}", None, target_column)
    except ds.DatasetError as e:
        db.rollback()
        shutil.rmtree(ds_root(d.id), ignore_errors=True)
        raise HTTPException(400, str(e))
    finally:
        tmp.unlink(missing_ok=True)
    db.refresh(d)
    audit(db, request, user.id, "dataset.upload", "dataset", d.id, kind=d.kind, file=file.filename)
    return d


@router.post("/{dataset_id}/versions", response_model=DatasetVersionOut, status_code=201)
async def upload_version(dataset_id: int, request: Request, file: UploadFile = File(...), note: str = Form(""),
                         user: User = Depends(require("datasets.write")), db: Session = Depends(get_db)):
    d = get_dataset(db, user, dataset_id, write=True)
    (Path(settings.storage_dir) / "tmp").mkdir(parents=True, exist_ok=True)
    tmp = await save_upload(file, user)
    vdir = ds_root(d.id) / "incoming"
    shutil.rmtree(vdir, ignore_errors=True)
    try:
        kind, path = ds.ingest(tmp, vdir)
        if kind != d.kind:
            raise ds.DatasetError(f"This dataset holds {d.kind}; the new file holds {kind}.")
        last = d.versions[-1] if d.versions else None
        v = _new_version(db, d, user, kind, path, vdir, note or f"Uploaded {file.filename}",
                         last.version if last else None, last.target_column if last else None)
    except ds.DatasetError as e:
        shutil.rmtree(vdir, ignore_errors=True)
        raise HTTPException(400, str(e))
    finally:
        tmp.unlink(missing_ok=True)
    audit(db, request, user.id, "dataset.version", "dataset", d.id, version=v.version)
    return v


@router.get("", response_model=list[DatasetOut])
def list_datasets(project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Dataset).order_by(Dataset.id.desc())
    if project_id:
        project_access(db, user, project_id)
        q = q.where(Dataset.project_id == project_id)
    elif not can(user.role, "datasets.all"):
        mine = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
        q = q.where(or_(Dataset.project_id.in_(mine), Dataset.visibility == "public"))
    return db.scalars(q).all()


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_one(dataset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_dataset(db, user, dataset_id)


@router.get("/{dataset_id}/versions/{version}/preview")
def preview(dataset_id: int, version: int, rows: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_dataset(db, user, dataset_id)
    v = get_version(db, d, version)
    return ds.preview(d.kind, data_path(v), min(rows, 500))


@router.get("/{dataset_id}/versions/{version}/file")
def file(dataset_id: int, version: int, path: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_dataset(db, user, dataset_id)
    v = get_version(db, d, version)
    root = data_path(v).resolve()
    target = (root / path).resolve()
    if not str(target).startswith(str(root) + "/") or not target.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(target)


@router.post("/{dataset_id}/versions/{version}/clean", response_model=DatasetVersionOut, status_code=201)
def clean(dataset_id: int, version: int, body: CleanIn, request: Request, user: User = Depends(require("datasets.write")),
          db: Session = Depends(get_db)):
    d = get_dataset(db, user, dataset_id, write=True)
    if d.kind != "tabular":
        raise HTTPException(400, "Cleaning is available for tables. For files, upload a corrected ZIP as a new version.")
    v = get_version(db, d, version)
    vdir = ds_root(d.id) / "incoming"
    shutil.rmtree(vdir, ignore_errors=True)
    res = ds.clean_table(data_path(v), vdir / "data.csv", body.drop_duplicates, body.drop_missing_rows,
                         body.fill_missing, body.drop_columns)
    note = body.note or f"Cleaned v{version}: {res['rows_before']} → {res['rows_after']} rows"
    target = v.target_column if v.target_column not in body.drop_columns else None
    nv = _new_version(db, d, user, "tabular", vdir / "data.csv", vdir, note, v.version, target)
    audit(db, request, user.id, "dataset.clean", "dataset", d.id, version=nv.version, **res)
    return nv


@router.post("/{dataset_id}/versions/{version}/split", response_model=DatasetVersionOut)
def split(dataset_id: int, version: int, body: SplitIn, request: Request, user: User = Depends(require("datasets.write")),
          db: Session = Depends(get_db)):
    d = get_dataset(db, user, dataset_id, write=True)
    v = get_version(db, d, version)
    if d.kind == "text" and data_path(v).is_file():
        raise HTTPException(400, "Plain text files are split at training time.")
    target = body.target_column or v.target_column
    try:
        v.split = ds.make_split(d.kind, data_path(v), body.train, body.val, body.test, body.stratify, body.seed, target)
    except ds.DatasetError as e:
        raise HTTPException(400, str(e))
    if target:
        v.target_column = target
    db.commit()
    audit(db, request, user.id, "dataset.split", "dataset", d.id, version=version,
          sizes={k: len(v.split[k]) for k in ("train", "val", "test")})
    return v


@router.patch("/{dataset_id}")
def set_visibility(dataset_id: int, visibility: str, request: Request, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    if visibility not in {"project", "public"}:
        raise HTTPException(400, "Visibility is 'project' or 'public'.")
    d = get_dataset(db, user, dataset_id, write=True)
    d.visibility = visibility
    db.commit()
    audit(db, request, user.id, "dataset.visibility", "dataset", d.id, visibility=visibility)
    return {"ok": True}


@router.delete("/{dataset_id}")
def delete(dataset_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_dataset(db, user, dataset_id, write=True)
    from ..models import TrainingJob
    used = db.scalar(select(func.count()).select_from(TrainingJob).where(
        TrainingJob.dataset_version_id.in_([v.id for v in d.versions])))
    if used:
        raise HTTPException(409, f"{used} training job(s) used this dataset. Delete those jobs' models first.")
    freed = sum(v.size_bytes for v in d.versions) / CHUNK
    owner = db.get(User, d.created_by)
    if owner:
        owner.storage_used_mb = max(0.0, owner.storage_used_mb - freed)
    db.delete(d)
    db.commit()
    shutil.rmtree(ds_root(dataset_id), ignore_errors=True)
    audit(db, request, user.id, "dataset.delete", "dataset", dataset_id)
    return {"ok": True}
