from datetime import datetime
from typing import Any

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# Internal domains such as .local are common on campus networks, so a pattern is used instead of EmailStr.
EmailStr = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)]

from .models import JobStatus, Role, TaskType


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth & users
class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    department: str = Field(default="", max_length=200)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    department: str
    role: Role
    is_active: bool
    gpu_quota_hours: float
    gpu_hours_used: float
    max_concurrent_jobs: int
    storage_quota_mb: int
    storage_used_mb: float
    created_at: datetime
    last_login_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserAdminIn(BaseModel):
    email: EmailStr | None = None
    full_name: str | None = None
    department: str | None = None
    password: str | None = Field(default=None, min_length=8)
    role: Role | None = None
    is_active: bool | None = None
    gpu_quota_hours: float | None = Field(default=None, ge=0)
    max_concurrent_jobs: int | None = Field(default=None, ge=0, le=64)
    storage_quota_mb: int | None = Field(default=None, ge=0)


class ApiKeyOut(ORM):
    id: int
    name: str
    prefix: str
    project_id: int | None
    rate_limit_per_min: int
    revoked: bool
    created_at: datetime


# ---------------------------------------------------------------- projects
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class MemberIn(BaseModel):
    email: EmailStr
    access: str = Field(default="editor", pattern="^(viewer|editor)$")


class ProjectOut(ORM):
    id: int
    name: str
    description: str
    owner_id: int
    created_at: datetime


# ---------------------------------------------------------------- datasets
class DatasetVersionOut(ORM):
    id: int
    version: int
    size_bytes: int
    n_rows: int
    target_column: str | None
    stats: dict[str, Any]
    split: dict[str, Any] = {}
    note: str
    parent_version: int | None
    created_at: datetime


class DatasetOut(ORM):
    id: int
    project_id: int
    name: str
    task: TaskType
    kind: str
    visibility: str
    created_by: int
    created_at: datetime
    versions: list[DatasetVersionOut] = []


class CleanIn(BaseModel):
    drop_duplicates: bool = False
    drop_missing_rows: bool = False
    fill_missing: str | None = Field(default=None, pattern="^(mean|median|mode|zero)$")
    drop_columns: list[str] = []
    note: str = ""


class SplitIn(BaseModel):
    train: float = Field(default=0.7, gt=0, lt=1)
    val: float = Field(default=0.15, ge=0, lt=1)
    test: float = Field(default=0.15, ge=0, lt=1)
    stratify: bool = True
    seed: int = 42
    target_column: str | None = None


# ---------------------------------------------------------------- training
class TrainIn(BaseModel):
    project_id: int
    dataset_version_id: int
    name: str = Field(min_length=1, max_length=200)
    architecture: str
    target_column: str | None = None
    epochs: int = Field(default=10, ge=1, le=1000)
    batch_size: int = Field(default=32, ge=1, le=4096)
    learning_rate: float = Field(default=1e-3, gt=0, le=10)
    optimizer: str = Field(default="adam", pattern="^(adam|adamw|sgd|rmsprop)$")
    loss: str = Field(default="auto", pattern="^(auto|cross_entropy|mse|mae|huber)$")
    image_size: int = Field(default=128, ge=16, le=512)
    pretrained: bool = True
    early_stopping_patience: int = Field(default=5, ge=0, le=100)
    checkpoint_every: int = Field(default=1, ge=1, le=1000)
    gpu_index: int | None = None


class MetricOut(ORM):
    epoch: int
    train_loss: float | None
    val_loss: float | None
    accuracy: float | None
    precision: float | None
    recall: float | None
    f1: float | None
    gpu_util: float | None
    gpu_mem_mb: float | None
    seconds: float


class JobOut(ORM):
    id: int
    project_id: int
    dataset_version_id: int
    user_id: int
    name: str
    task: TaskType
    architecture: str
    hyperparams: dict[str, Any]
    gpu_index: int | None
    status: JobStatus
    progress: float
    message: str
    device: str
    final_metrics: dict[str, Any]
    checkpoint_path: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class JobDetailOut(JobOut):
    metrics: list[MetricOut] = []
