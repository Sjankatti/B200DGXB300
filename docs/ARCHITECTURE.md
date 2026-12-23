# AI Factory architecture

## 1. Components

```mermaid
flowchart LR
  U[Browser: React SPA] -->|HTTPS| N[NGINX]
  S[Scripts / notebooks] -->|X-API-Key| N
  N --> A[API: FastAPI]
  A --> P[(PostgreSQL)]
  A --> F[(Shared storage /data)]
  W[Training worker: NGC PyTorch] --> P
  W --> F
  W -->|CUDA_VISIBLE_DEVICES| G[GPU 0..7 on DGX B200]
  W -.optional.-> M[MLflow]
  subgraph Later phases
    T[Triton Inference Server]:::later
    L[vLLM / TensorRT-LLM]:::later
    FT[LLM fine-tuning jobs]:::later
  end
  classDef later stroke-dasharray: 4 4
```

| Component | Container | Role |
|---|---|---|
| Web UI | built into the API image | React 18, TypeScript, Tailwind, Recharts; served as static files |
| NGINX | `nginx:1.27-alpine` | Single entry point on port 8080, large-upload streaming, security headers |
| API | `python:3.12-slim` | Auth, RBAC, projects, datasets, job submission, dashboard. Never runs training and never touches a GPU. |
| Worker | `nvcr.io/nvidia/pytorch` | Scheduler loop; starts one child process per job pinned to one GPU |
| PostgreSQL 16 | `postgres:16` | All metadata; Alembic migrations |
| Storage | Docker volume `/data` | Dataset versions, checkpoints, models, job logs, GPU report |
| MLflow | optional profile | Experiment tracking mirror |

The API and the worker share only the database and the storage volume. The browser can ask for a job; only the worker decides when and where it runs.

## 2. Job lifecycle

```mermaid
sequenceDiagram
  participant UI
  participant API
  participant DB
  participant Worker
  participant Child as Job process (GPU n)
  UI->>API: POST /api/training/start
  API->>DB: check quotas and access, insert job (queued)
  loop every 2 s
    Worker->>DB: queued jobs, oldest first
    Worker->>Worker: GPU free? user under concurrent-job and GPU-hour quota?
  end
  Worker->>Child: spawn with CUDA_VISIBLE_DEVICES=n, nice 5, no secrets in env
  Child->>DB: status running, metrics per epoch, checkpoint paths
  UI->>API: GET /api/training/{id} (polled every 3 s)
  Child->>DB: final metrics, model + version registered, succeeded
  Worker->>DB: GPU hours added to the user, allocation closed
```

Cancel sets `cancel_requested`; the child checks it after every batch and stops cleanly. The worker also stops a job that passes `AIF_MAX_JOB_HOURS` (default 72) or the owner's GPU-hour quota. When the worker restarts, jobs left `running` are marked failed.

## 3. Folder structure

```
ai-factory/
├── backend/
│   ├── app/
│   │   ├── main.py            app, startup, SPA serving
│   │   ├── config.py          settings (AIF_* environment variables)
│   │   ├── db.py, models.py   SQLAlchemy engine and the full schema for all phases
│   │   ├── security.py        bcrypt, JWT, API keys, role permissions, default quotas
│   │   ├── deps.py, audit.py  current user, permission checks, project access, audit log
│   │   ├── schemas.py         request/response models
│   │   ├── routers/           auth, users, projects, datasets, training, dashboard
│   │   ├── services/          datasets.py (ingest, stats, clean, split, safe unzip), gpu.py
│   │   ├── ml/                architectures.py (catalogue), trainers.py (sklearn + PyTorch)
│   │   └── worker.py          scheduler and job runner
│   ├── alembic/               migrations (0001 creates every table for Phases 1–6)
│   ├── tests/                 pytest suite
│   └── Dockerfile.api / Dockerfile.worker / Dockerfile.worker.cpu
├── frontend/src/              api.ts, components/ui.tsx, main.tsx (routes, nav), pages/*
├── deploy/nginx/nginx.conf
├── custom_models/             admin-installed model code (read-only mount)
├── samples/                   datasets and an example custom model
└── docs/
```

Phase 2+ code goes into new routers (`onnx.py`, `tensorrt.py`, `triton.py`, `llm.py`, `finetune.py`), new job kinds in the worker, and pages that replace the placeholders in `frontend/src/pages/Later.tsx`.

## 4. Database schema

The first migration creates the tables for every phase so later phases add code, not schema churn. Full PostgreSQL DDL: [schema_postgresql.sql](schema_postgresql.sql).

```mermaid
erDiagram
  users ||--o{ project_members : ""
  projects ||--o{ project_members : ""
  users ||--o{ api_keys : ""
  users ||--o{ audit_logs : ""
  projects ||--o{ datasets : ""
  datasets ||--o{ dataset_versions : ""
  dataset_versions ||--o{ training_jobs : ""
  training_jobs ||--o{ job_metrics : ""
  projects ||--o{ models : ""
  models ||--o{ model_versions : ""
  training_jobs ||--o| model_versions : produces
  model_versions ||--o{ onnx_exports : "Phase 2"
  onnx_exports ||--o{ tensorrt_engines : "Phase 2"
  model_versions ||--o{ deployments : "Phase 3"
  deployments ||--o{ inference_logs : "Phase 3"
  llm_models ||--o{ finetune_jobs : "Phase 5"
  gpu_devices ||--o{ gpu_allocations : ""
```

| Table | Phase | Holds |
|---|---|---|
| users | 1 | email, bcrypt hash, role, department, GPU-hour / concurrent-job / storage quotas and usage |
| projects, project_members | 1 | owner, visibility, members with owner/editor/viewer |
| api_keys | 1 | SHA-256 hash and prefix only; the key itself is shown once |
| audit_logs | 1 | who did what, target, JSON detail, IP, time |
| datasets, dataset_versions | 1 | task, kind, path, size, row/file count, statistics JSON, split JSON, target column, parent version |
| training_jobs, job_metrics | 1 | architecture, hyperparameters, GPU, status, progress, final metrics; one metrics row per epoch |
| models, model_versions | 1 | registry; framework, format, file, I/O signature, metrics, stage |
| onnx_exports, tensorrt_engines | 2 | opset, shapes, validation diff; precision, profiles, build log, benchmark |
| deployments, inference_logs | 3 | Triton model name, version, batching, instances, status; latency per request |
| llm_models, finetune_jobs | 4–5 | source, licence, size, runtime; method (LoRA/QLoRA/full), adapters, loss curve |
| gpu_devices, gpu_allocations | 1 | inventory; who used which GPU, when, for which job |

## 5. Security model

| Control | Implementation |
|---|---|
| Authentication | JWT (HS256, 12 h) or `X-API-Key`; bcrypt password hashes; API keys stored hashed |
| Authorisation | role → permission set (`security.PERMISSIONS`); project membership checked on every dataset, job and model route |
| No shell from the web | No endpoint runs commands, imports uploaded code or accepts a path. Architectures are picked from a fixed catalogue; custom model code is installed by an administrator on the server. |
| Uploads | size limit, extension allow-list, ZIP extraction refuses `..`, absolute paths, symlinks, too many files and oversized content |
| Isolation | Web API and training run in different containers. Training children run non-root, `nice 5`, no core dumps, bounded file handles, one GPU each via `CUDA_VISIBLE_DEVICES`, without the JWT secret or admin password in their environment. The worker container has CPU and memory limits. |
| Quotas | GPU hours, concurrent jobs and storage per user, enforced on submit and while running |
| Audit | sign-in, user changes, uploads, cleaning, splits, job start/cancel, deletions, key creation |
| Secrets | `.env` only; the API refuses to start against PostgreSQL with a weak `AIF_JWT_SECRET` |
| Transport | NGINX adds `nosniff`, `DENY` framing, same-origin referrer; put TLS in front (university certificate) |

Phase 6 moves each training job into its own short-lived container (Docker API or Kubernetes Job) with per-job CPU and memory limits and no network, and adds SSO.

## 6. Choices and why

- **One job per GPU.** B200 has 180 GB per GPU, so MIG or sharing would help small student jobs; Phase 6 adds MIG profiles. Whole GPUs keep accounting and isolation simple first.
- **Polling scheduler on the database** instead of Celery/Redis: one fewer service, survives restarts, enough for 8–160 GPUs. The interface (`queued → running → done`) stays the same if a queue is added.
- **All-phase schema up front** so the Phase 1 database upgrades in place.
- **CPU mode everywhere** so the platform can be taught and tested on laptops, and a lab without free GPUs still works.
- **Benchmarks are measured, not assumed.** Phase 2 reports PyTorch, ONNX Runtime and TensorRT side by side on the same inputs; TensorRT is not assumed to win, especially for tiny models where launch overhead dominates.
