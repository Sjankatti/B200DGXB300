"""Catalogue of model architectures the Training Studio offers, per task.

framework 'sklearn' runs on CPU; 'torch' runs on the selected NVIDIA GPU (or CPU when none).
Custom PyTorch models are Python files that an administrator places in AIF_CUSTOM_MODELS_DIR;
they are never uploaded through the web interface, so users cannot run arbitrary code.
"""
import importlib.util
import os
from pathlib import Path

CATALOGUE = {
    "tabular_classification": [
        {"id": "mlp", "name": "Multilayer perceptron (PyTorch)", "framework": "torch"},
        {"id": "random_forest", "name": "Random forest", "framework": "sklearn"},
        {"id": "gradient_boosting", "name": "Gradient boosting", "framework": "sklearn"},
        {"id": "logistic_regression", "name": "Logistic regression", "framework": "sklearn"},
    ],
    "tabular_regression": [
        {"id": "mlp", "name": "Multilayer perceptron (PyTorch)", "framework": "torch"},
        {"id": "random_forest", "name": "Random forest", "framework": "sklearn"},
        {"id": "gradient_boosting", "name": "Gradient boosting", "framework": "sklearn"},
        {"id": "linear_regression", "name": "Ridge regression", "framework": "sklearn"},
    ],
    "image_classification": [
        {"id": "simple_cnn", "name": "CNN (4 conv blocks)", "framework": "torch"},
        {"id": "resnet18", "name": "ResNet-18", "framework": "torch", "pretrained": True},
        {"id": "resnet50", "name": "ResNet-50", "framework": "torch", "pretrained": True},
        {"id": "vgg11", "name": "VGG-11 (batch norm)", "framework": "torch", "pretrained": True},
        {"id": "inception_v3", "name": "Inception v3 (input ≥ 299)", "framework": "torch", "pretrained": True},
        {"id": "efficientnet_b0", "name": "EfficientNet-B0", "framework": "torch", "pretrained": True},
        {"id": "vit_b_16", "name": "Vision Transformer ViT-B/16 (input 224)", "framework": "torch", "pretrained": True},
    ],
    "text_classification": [
        {"id": "tfidf_logreg", "name": "TF-IDF + logistic regression", "framework": "sklearn"},
        {"id": "lstm", "name": "LSTM", "framework": "torch"},
        {"id": "gru", "name": "GRU", "framework": "torch"},
        {"id": "transformer", "name": "Transformer encoder (2 layers)", "framework": "torch"},
        {"id": "bert", "name": "BERT base (Hugging Face, needs transformers)", "framework": "torch", "pretrained": True},
    ],
}

# Tasks whose training arrives in later phases (shown in the UI as "coming in phase N").
LATER = {"object_detection": "YOLO, Phase 2 extension", "audio_classification": "Phase 2 extension",
         "time_series_forecasting": "LSTM/GRU forecaster, Phase 2 extension", "nlp": "Phase 4",
         "llm_instruction": "LLM Fine-Tuning Studio, Phase 5"}


def custom_models() -> list[dict]:
    d = Path(os.environ.get("AIF_CUSTOM_MODELS_DIR", "custom_models"))
    if not d.is_dir():
        return []
    return [{"id": f"custom:{p.stem}", "name": f"Custom: {p.stem}", "framework": "torch"} for p in sorted(d.glob("*.py"))
            if not p.name.startswith("_")]


def options(task: str) -> list[dict]:
    opts = list(CATALOGUE.get(task, []))
    if task == "image_classification":
        opts += custom_models()
    return opts


def find(task: str, arch: str) -> dict | None:
    return next((a for a in options(task) if a["id"] == arch), None)


def load_custom(name: str, num_classes: int):
    """Admin-provided module must define build_model(num_classes) -> torch.nn.Module."""
    d = Path(os.environ.get("AIF_CUSTOM_MODELS_DIR", "custom_models"))
    path = d / f"{name}.py"
    if not path.is_file():
        raise ValueError(f"Custom model {name} not found in {d}")
    spec = importlib.util.spec_from_file_location(f"aif_custom_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build_model(num_classes)
