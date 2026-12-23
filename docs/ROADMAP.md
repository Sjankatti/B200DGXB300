# Roadmap: Phases 2–6

Each phase adds routers, worker job kinds and pages on top of the Phase 1 base. The tables already exist (migration 0001). Every phase ends with the same bar as Phase 1: implemented, tested by pytest and by a browser run, working in CPU mode where the NVIDIA part is missing, and with the hardware dependency stated.

## Phase 2: ONNX, TensorRT, benchmarking (Demo 2, first half of Demo 1)

| Item | Implementation | Without the NVIDIA part |
|---|---|---|
| ONNX export | `torch.onnx.export` of a registry model version; opset, dynamic batch, input shape from the model's I/O signature; stored in `onnx_exports` | runs on CPU |
| ONNX validation | `onnx.checker`, graph summary (inputs, outputs, ops, parameters), PyTorch vs ONNX Runtime max/mean absolute difference on the test split | runs on CPU |
| TensorRT engine | worker job in the NGC TensorRT container: `trtexec` or the Python builder; FP32 / FP16 / INT8 with calibration from the training split; min/opt/max shape profiles; build log streamed | needs an NVIDIA GPU; on CPU the page says so and offers ONNX Runtime only |
| Benchmark | identical inputs through PyTorch, ONNX Runtime (CUDA EP) and TensorRT; batch sizes 1…N; p50/p95 latency, throughput, peak memory, accuracy and speed-up, saved and charted | PyTorch-vs-ONNX Runtime on CPU |

TensorRT is reported as measured. For small models or batch 1, engine launch cost can make it no faster than ONNX Runtime; the report shows that instead of assuming a win.

## Phase 3: Triton deployment and inference API (rest of Demo 1)

- Generate a Triton model repository per deployment: `config.pbtxt` (platform `onnxruntime_onnx` or `tensorrt_plan`, max batch, dynamic batching with preferred sizes and queue delay, instance groups per GPU), version folders. The generator follows the working layout in the NVIDIA_B200_Triton_ONNX_NGC repo.
- Triton container (`nvcr.io/nvidia/tritonserver`) in explicit model-control mode; the API loads, unloads and versions models through Triton's repository API.
- Inference gateway: `/api/infer/{deployment}` (REST) with auth, API keys and per-request logs in `inference_logs`; Triton's own gRPC port for high-throughput clients.
- UI: deploy / stop / restart, health, p50/p95 latency, requests per minute, an API test console that uploads an image and shows the prediction.
- CPU mode: Triton's CPU instance kind with ONNX Runtime.

## Phase 4: Local LLM hosting (Demo 3)

- Import small open models (SmolLM, Qwen2.5-0.5B/1.5B, Phi-3-mini, Llama-3.2-1B/3B, Gemma-2-2B, Mistral-7B) from a local path or Hugging Face with a licence check and acceptance record.
- GPU-memory estimate before loading (parameters × bytes per weight + KV cache for the chosen context and batch).
- Runtimes: vLLM (default on B200), TensorRT-LLM (optional, build step), Transformers (fallback), Ollama/llama.cpp for CPU mode.
- OpenAI-compatible endpoint `/api/llm/{id}/v1/chat/completions` with streaming, prompt templates, token counts, rate limits per role.
- Chat page with streaming output, GPU memory and tokens/s live.

## Phase 5: LLM fine-tuning (Demo 4)

- Instruction datasets (JSONL `instruction/input/output` or chat `messages`), tokenisation preview, length histogram, train/eval split.
- LoRA, QLoRA (4-bit NF4 via bitsandbytes) and full fine-tuning with Transformers + PEFT + TRL `SFTTrainer`, BF16 on B200, gradient checkpointing, checkpoint resume.
- Loss, eval loss and perplexity charts; side-by-side chat base vs fine-tuned on the same prompts; held-out metrics (exact match / ROUGE-L where references exist).
- Merge adapters or serve them on top of the base model in vLLM; deploy with one click to Phase 4 hosting.
- CPU mode: a tiny model (SmolLM-135M) with LoRA for teaching, clearly labelled slow.

## Phase 6: Production (Demo 5 at scale)

- Per-job containers (Docker API or Kubernetes Jobs) with CPU, memory and network limits instead of child processes.
- MIG profiles for student jobs; fair-share queue with priorities by role and deadlines; reservations for classes.
- Multi-node: one worker per DGX node reporting to the same database; job placement across nodes; NCCL multi-GPU training (DDP/FSDP) for faculty jobs.
- Prometheus + DCGM exporter + Grafana dashboards; alerts on GPU errors, full disks and stuck jobs.
- SSO (university Azure AD/Google via OIDC), department-level quotas and billing export for the DGX monetisation model.
- Advanced analytics: cost per experiment, utilisation by department and course, model lineage from dataset version to deployment.
- Research mode: experiment comparison tables, hyperparameter sweeps, export of results for papers.

## Acceptance demos

| Demo | Phase(s) | Status |
|---|---|---|
| 1. Image dataset → CNN → ONNX → TensorRT → Triton → inference API | 1–3 | upload and CNN training done (Phase 1) |
| 2. PyTorch vs ONNX vs TensorRT benchmark | 2 | planned |
| 3. Local LLM chat + REST + GPU monitoring | 4 | GPU monitoring done |
| 4. QLoRA fine-tune, base vs tuned, deploy | 5 | planned |
| 5. Student and faculty accounts, GPU allocation, independent projects, usage and permissions | 1, 6 | done for one node (Phase 1) |
