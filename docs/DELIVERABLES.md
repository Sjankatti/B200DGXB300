# Mandatory deliverables: status after Phase 1

| # | Deliverable | Status | Where |
|---|---|---|---|
| 1 | Complete frontend source code | Phase 1 pages done; Phase 2–5 pages are placeholders that describe what comes | `frontend/` |
| 2 | Complete backend source code | Phase 1 done | `backend/app/` |
| 3 | Database schema and migrations | Done for all phases | `backend/alembic/`, `docs/schema_postgresql.sql` |
| 4 | Dockerfiles | Done (API, GPU worker, CPU worker) | `backend/Dockerfile.*` |
| 5 | Docker Compose configuration | Done (GPU and CPU variants, NGINX, PostgreSQL, optional MLflow) | `docker-compose*.yml` |
| 6 | NVIDIA GPU configuration | Done: NGC base image, GPU reservation, `NVIDIA_VISIBLE_DEVICES`, per-job `CUDA_VISIBLE_DEVICES`, NVML monitoring | compose, `worker.py`, `services/gpu.py` |
| 7 | ONNX conversion | Phase 2 | ROADMAP |
| 8 | TensorRT optimisation | Phase 2 | ROADMAP |
| 9 | Triton model repository generation | Phase 3 (a working example exists in the NVIDIA_B200_Triton_ONNX_NGC repo) | ROADMAP |
| 10 | LLM hosting | Phase 4 | ROADMAP |
| 11 | LLM fine-tuning | Phase 5 | ROADMAP |
| 12 | API documentation | Done: OpenAPI at `/api/docs`; examples in the user manual | running app |
| 13 | Sample datasets | Done: tabular ×2, images, text | `samples/datasets/` |
| 14 | Sample PyTorch models | Done: built-in catalogue plus an example custom model | `app/ml/`, `custom_models/` |
| 15 | Unit and integration tests | Done for Phase 1: 24 pytest tests; browser end-to-end run | `backend/tests/` |
| 16 | Installation guide | Done | `docs/INSTALL.md` |
| 17 | User manual | Done for Phase 1 | `docs/USER_MANUAL.md` |
| 18 | Administrator manual | Done for Phase 1 | `docs/ADMIN_MANUAL.md` |

## What was verified in this build environment

- `pytest`: 24 passed on CPU with PyTorch: auth and RBAC, quotas, datasets and ZIP safety, scikit-learn classification and regression, TF-IDF text, the scheduler running a job in a child process, cancel, PyTorch MLP, Simple CNN, the custom Tiny ResNet, LSTM and Transformer text models. Through the API: random forest and MLP on the student dataset.
- Not covered by a test yet: ResNet/VGG/Inception/EfficientNet/ViT and BERT (they share the tested image/text training loop but need pre-trained weights from the internet).
- Browser run against the built frontend: sign in, create project, upload image ZIP and CSV, statistics, cleaning into v2, preview thumbnails, train Simple CNN, live curves and confusion matrix, model registry, GPU page, users, audit, API keys; no console errors.
- Alembic migration applied on SQLite; PostgreSQL DDL generated from it.
- `docker compose config` valid for both GPU and CPU files.

## Not verified here (needs the DGX)

- Building the Docker images (the build environment cannot pull from Docker Hub or nvcr.io).
- Running on B200 GPUs: GPU job placement, BF16 training, NVML readings and GPU-hour accounting were tested only through CPU mode and code paths. Run INSTALL.md §4 on the DGX to confirm.
- Downloading ImageNet / BERT pre-trained weights (needs internet from the worker).
