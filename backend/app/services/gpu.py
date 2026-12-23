"""GPU and software-environment detection (NVML first, nvidia-smi second, worker report third)."""
import json
import shutil
import subprocess
import time
from pathlib import Path

from ..config import settings

ENV_FILE = "environment.json"


def nvml_status() -> list[dict]:
    try:
        import pynvml
        pynvml.nvmlInit()
    except Exception:
        return []
    out = []
    try:
        drv = pynvml.nvmlSystemGetDriverVersion()
        drv = drv.decode() if isinstance(drv, bytes) else drv
        for i in range(pynvml.nvmlDeviceGetCount()):
            h = pynvml.nvmlDeviceGetHandleByIndex(i)
            name = pynvml.nvmlDeviceGetName(h)
            mem = pynvml.nvmlDeviceGetMemoryInfo(h)
            util = pynvml.nvmlDeviceGetUtilizationRates(h)

            def safe(fn, *a, default=None):
                try:
                    return fn(*a)
                except Exception:
                    return default
            temp = safe(pynvml.nvmlDeviceGetTemperature, h, pynvml.NVML_TEMPERATURE_GPU)
            power = safe(pynvml.nvmlDeviceGetPowerUsage, h)
            procs = safe(pynvml.nvmlDeviceGetComputeRunningProcesses, h, default=[]) or []
            out.append({"index": i, "name": name.decode() if isinstance(name, bytes) else name,
                        "uuid": safe(pynvml.nvmlDeviceGetUUID, h, default=""), "driver": drv,
                        "memory_total_mb": mem.total // 2**20, "memory_used_mb": mem.used // 2**20,
                        "utilization": util.gpu, "temperature_c": temp,
                        "power_w": round(power / 1000, 1) if power else None, "processes": len(procs)})
    finally:
        try:
            pynvml.nvmlShutdown()
        except Exception:
            pass
    return out


def smi_status() -> list[dict]:
    if not shutil.which("nvidia-smi"):
        return []
    q = "index,name,uuid,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw"
    try:
        r = subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"], capture_output=True,
                           text=True, timeout=15)
    except Exception:
        return []
    out = []
    for line in r.stdout.strip().splitlines():
        f = [x.strip() for x in line.split(",")]
        num = lambda s: float(s) if s.replace(".", "", 1).isdigit() else None
        out.append({"index": int(f[0]), "name": f[1], "uuid": f[2], "driver": f[3], "memory_total_mb": num(f[4]),
                    "memory_used_mb": num(f[5]), "utilization": num(f[6]), "temperature_c": num(f[7]),
                    "power_w": num(f[8]), "processes": None})
    return out


def worker_report() -> dict:
    p = Path(settings.storage_dir) / ENV_FILE
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def status() -> dict:
    gpus = nvml_status() or smi_status()
    rep = worker_report()
    source = "nvml" if gpus else ("worker" if rep.get("gpus") else "none")
    if not gpus:
        gpus = rep.get("gpus", [])
    return {"source": source, "gpus": gpus, "software": rep.get("software", {}),
            "report_age_s": round(time.time() - rep["time"], 1) if rep.get("time") else None,
            "mode": "gpu" if gpus else "cpu"}


def software_env() -> dict:
    env = {}
    try:
        import torch
        env.update(torch=torch.__version__, cuda_available=torch.cuda.is_available(), cuda=torch.version.cuda,
                   cudnn=torch.backends.cudnn.version() if torch.cuda.is_available() else None)
    except Exception:
        env["torch"] = None
    for mod in ("torchvision", "onnx", "onnxruntime", "tensorrt", "sklearn", "transformers", "peft"):
        try:
            m = __import__(mod)
            env[mod] = getattr(m, "__version__", "installed")
        except Exception:
            env[mod] = None
    return env


def write_report():
    """Called by the worker (which sees the GPUs) every few seconds."""
    p = Path(settings.storage_dir) / ENV_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"time": time.time(), "gpus": nvml_status() or smi_status(), "software": software_env()}))
    tmp.replace(p)
