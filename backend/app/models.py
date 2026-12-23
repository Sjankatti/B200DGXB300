"""Database schema for the whole AI Factory (all six phases).

Phase 1 uses: users, projects, project_members, datasets, dataset_versions,
training_jobs, job_metrics, models, model_versions, gpu_devices, audit_logs, api_keys.
Later phases add rows to the remaining tables; the schema is created once so that
migrations stay linear.
"""
import enum
from datetime import datetime, timezone

from sqlalchemy import (JSON, BigInteger, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Role(str, enum.Enum):
    super_admin = "super_admin"
    factory_admin = "factory_admin"
    faculty = "faculty"
    research_scholar = "research_scholar"
    student = "student"
    developer = "developer"


class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"


class TaskType(str, enum.Enum):
    tabular_classification = "tabular_classification"
    tabular_regression = "tabular_regression"
    image_classification = "image_classification"
    object_detection = "object_detection"
    text_classification = "text_classification"
    nlp = "nlp"
    audio_classification = "audio_classification"
    time_series_forecasting = "time_series_forecasting"
    llm_instruction = "llm_instruction"


# ------------------------------------------------------------------ users & access
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    department: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=40), default=Role.student)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    gpu_quota_hours: Mapped[float] = mapped_column(Float, default=10.0)
    gpu_hours_used: Mapped[float] = mapped_column(Float, default=0.0)
    max_concurrent_jobs: Mapped[int] = mapped_column(Integer, default=1)
    storage_quota_mb: Mapped[int] = mapped_column(Integer, default=2048)
    storage_used_mb: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    owner = relationship("User")
    members = relationship("ProjectMember", cascade="all, delete-orphan", back_populates="project")


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    access: Mapped[str] = mapped_column(String(20), default="editor")  # viewer | editor | owner
    project = relationship("Project", back_populates="members")
    user = relationship("User")


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(12), index=True)
    key_hash: Mapped[str] = mapped_column(String(200))
    rate_limit_per_min: Mapped[int] = mapped_column(Integer, default=60)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    target_type: Mapped[str] = mapped_column(String(40), default="")
    target_id: Mapped[str] = mapped_column(String(40), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


# ------------------------------------------------------------------ datasets
class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    task: Mapped[TaskType] = mapped_column(Enum(TaskType, native_enum=False, length=40))
    kind: Mapped[str] = mapped_column(String(20))  # tabular | images | text | audio | json
    visibility: Mapped[str] = mapped_column(String(20), default="project")  # project | public
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    versions = relationship("DatasetVersion", cascade="all, delete-orphan", order_by="DatasetVersion.version")


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("dataset_id", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    n_rows: Mapped[int] = mapped_column(Integer, default=0)       # rows or files
    target_column: Mapped[str | None] = mapped_column(String(200), nullable=True)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    split: Mapped[dict] = mapped_column(JSON, default=dict)       # {"train": [...], "val": [...], "test": [...]} indices
    note: Mapped[str] = mapped_column(String(300), default="")
    parent_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ------------------------------------------------------------------ training
class TrainingJob(Base):
    __tablename__ = "training_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    task: Mapped[TaskType] = mapped_column(Enum(TaskType, native_enum=False, length=40))
    architecture: Mapped[str] = mapped_column(String(60))
    hyperparams: Mapped[dict] = mapped_column(JSON, default=dict)
    gpu_index: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = CPU
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus, native_enum=False, length=20), default=JobStatus.queued, index=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str] = mapped_column(Text, default="")
    device: Mapped[str] = mapped_column(String(120), default="")
    final_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    checkpoint_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mlflow_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metrics = relationship("JobMetric", cascade="all, delete-orphan", order_by="JobMetric.epoch")


class JobMetric(Base):
    __tablename__ = "job_metrics"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("training_jobs.id", ondelete="CASCADE"), index=True)
    epoch: Mapped[int] = mapped_column(Integer)
    train_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    val_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_util: Mapped[float | None] = mapped_column(Float, nullable=True)
    gpu_mem_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ------------------------------------------------------------------ model registry (Phase 1 writes, Phases 2-3 extend)
class RegisteredModel(Base):
    __tablename__ = "models"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    task: Mapped[TaskType] = mapped_column(Enum(TaskType, native_enum=False, length=40))
    architecture: Mapped[str] = mapped_column(String(60))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    licence: Mapped[str] = mapped_column(String(100), default="internal")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    versions = relationship("ModelVersion", cascade="all, delete-orphan", order_by="ModelVersion.version")


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("model_id", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    training_job_id: Mapped[int | None] = mapped_column(ForeignKey("training_jobs.id", ondelete="SET NULL"), nullable=True)
    framework_format: Mapped[str] = mapped_column(String(20))  # pytorch | sklearn | onnx | tensorrt
    path: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    io_spec: Mapped[dict] = mapped_column(JSON, default=dict)  # input/output names, shapes, classes
    stage: Mapped[str] = mapped_column(String(20), default="none")  # none | staging | production | archived
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class OnnxExport(Base):  # Phase 2
    __tablename__ = "onnx_exports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"))
    opset: Mapped[int] = mapped_column(Integer, default=17)
    dynamic_batch: Mapped[bool] = mapped_column(Boolean, default=True)
    input_shape: Mapped[list] = mapped_column(JSON, default=list)
    path: Mapped[str] = mapped_column(String(500), default="")
    valid: Mapped[bool] = mapped_column(Boolean, default=False)
    max_abs_diff: Mapped[float | None] = mapped_column(Float, nullable=True)
    log: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus, native_enum=False, length=20), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TensorRTEngine(Base):  # Phase 2
    __tablename__ = "tensorrt_engines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    onnx_export_id: Mapped[int] = mapped_column(ForeignKey("onnx_exports.id", ondelete="CASCADE"))
    precision: Mapped[str] = mapped_column(String(10), default="fp16")
    profile: Mapped[dict] = mapped_column(JSON, default=dict)  # min/opt/max shapes
    gpu_name: Mapped[str] = mapped_column(String(120), default="")
    trt_version: Mapped[str] = mapped_column(String(40), default="")
    path: Mapped[str] = mapped_column(String(500), default="")
    benchmark: Mapped[dict] = mapped_column(JSON, default=dict)  # latency/throughput/memory/accuracy per runtime
    log: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus, native_enum=False, length=20), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Deployment(Base):  # Phase 3
    __tablename__ = "deployments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"))
    triton_name: Mapped[str] = mapped_column(String(120), unique=True)
    backend: Mapped[str] = mapped_column(String(30))  # onnxruntime | tensorrt | pytorch | python
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # max_batch, dynamic batching, instances
    status: Mapped[str] = mapped_column(String(20), default="stopped")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class InferenceLog(Base):  # Phase 3
    __tablename__ = "inference_logs"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    deployment_id: Mapped[int | None] = mapped_column(ForeignKey("deployments.id", ondelete="SET NULL"), nullable=True)
    llm_model_id: Mapped[int | None] = mapped_column(ForeignKey("llm_models.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class LLMModel(Base):  # Phase 4
    __tablename__ = "llm_models"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    hf_repo: Mapped[str] = mapped_column(String(200))
    params_b: Mapped[float] = mapped_column(Float, default=0.0)
    licence: Mapped[str] = mapped_column(String(100), default="")
    quantization: Mapped[str] = mapped_column(String(20), default="none")
    engine: Mapped[str] = mapped_column(String(30), default="transformers")  # transformers | vllm | tensorrt_llm | ollama | nim
    gpu_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_context: Mapped[int] = mapped_column(Integer, default=4096)
    status: Mapped[str] = mapped_column(String(20), default="registered")
    base_model_id: Mapped[int | None] = mapped_column(ForeignKey("llm_models.id"), nullable=True)
    adapter_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FineTuneJob(Base):  # Phase 5
    __tablename__ = "finetune_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    base_model_id: Mapped[int] = mapped_column(ForeignKey("llm_models.id"))
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_versions.id"))
    method: Mapped[str] = mapped_column(String(20), default="qlora")  # full | lora | qlora
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus, native_enum=False, length=20), default=JobStatus.queued)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    output_model_id: Mapped[int | None] = mapped_column(ForeignKey("llm_models.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GpuDevice(Base):  # Phase 1 inventory, Phase 6 scheduling
    __tablename__ = "gpu_devices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    index: Mapped[int] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    uuid: Mapped[str] = mapped_column(String(80), default="")
    memory_total_mb: Mapped[int] = mapped_column(Integer, default=0)
    driver: Mapped[str] = mapped_column(String(40), default="")
    cuda: Mapped[str] = mapped_column(String(20), default="")
    reserved_for: Mapped[str] = mapped_column(String(20), default="any")  # any | training | inference | llm
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GpuAllocation(Base):  # Phase 6
    __tablename__ = "gpu_allocations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gpu_index: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    job_kind: Mapped[str] = mapped_column(String(20))  # training | finetune | llm | inference
    job_id: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
