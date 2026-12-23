"""Training implementations for Phase 1: tabular, image and text classification (and tabular regression).

Each trainer receives a TrainContext that reports per-epoch metrics, checks for cancellation,
samples GPU utilisation and writes checkpoints. Works on an NVIDIA GPU when one is assigned and
falls back to CPU otherwise (real training, just slower).
"""
import json
import os
import math
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from ..services import datasets as dsvc
from . import architectures


class Cancelled(Exception):
    pass


# ================================================================== metrics
def classification_metrics(y_true, y_pred, classes) -> dict:
    from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    return {"accuracy": float(accuracy_score(y_true, y_pred)), "precision": float(p), "recall": float(r), "f1": float(f),
            "confusion_matrix": confusion_matrix(y_true, y_pred, labels=list(range(len(classes)))).tolist(),
            "classes": [str(c) for c in classes]}


def regression_metrics(y_true, y_pred) -> dict:
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    return {"mae": float(mean_absolute_error(y_true, y_pred)), "rmse": float(math.sqrt(mean_squared_error(y_true, y_pred))),
            "r2": float(r2_score(y_true, y_pred))}


# ================================================================== splits
def resolve_split(version, n: int, labels=None, seed: int = 42) -> dict:
    sp = version.split or {}
    if sp.get("train") and sum(len(sp.get(k, [])) for k in ("train", "val", "test")) == n:
        return sp
    from sklearn.model_selection import train_test_split
    idx = np.arange(n)
    strat = labels if labels is not None and pd.Series(labels).value_counts().min() >= 3 else None
    tr, tmp = train_test_split(idx, test_size=0.3, random_state=seed, stratify=strat)
    st2 = [labels[i] for i in tmp] if strat is not None else None
    if st2 is not None and pd.Series(st2).value_counts().min() < 2:
        st2 = None
    va, te = train_test_split(tmp, test_size=0.5, random_state=seed, stratify=st2)
    return {"train": tr.tolist(), "val": va.tolist(), "test": te.tolist()}


# ================================================================== tabular
def tabular_xy(df: pd.DataFrame, target: str, regression: bool):
    if target not in df.columns:
        raise ValueError(f"Target column '{target}' not found.")
    df = df.dropna(subset=[target])
    y_raw = df[target]
    X = df.drop(columns=[target])
    X = pd.get_dummies(X, dummy_na=False).astype("float32")
    X = X.fillna(X.median(numeric_only=True)).fillna(0)
    if regression:
        return X, y_raw.astype("float32").to_numpy(), None
    classes = sorted(y_raw.astype(str).unique().tolist())
    y = y_raw.astype(str).map({c: i for i, c in enumerate(classes)}).to_numpy()
    return X, y, classes


def train_tabular(ctx, version, hp):
    regression = ctx.task == "tabular_regression"
    target = hp.get("target_column") or version.target_column
    if not target:
        raise ValueError("Choose the target column to predict.")
    df = pd.read_csv(version.path)
    X, y, classes = tabular_xy(df, target, regression)
    if not regression and len(classes) < 2:
        raise ValueError("The target column needs at least two classes.")
    sp = resolve_split(version, len(X), None if regression else y.tolist(), hp.get("seed", 42))
    tr, va, te = (np.array(sp[k], dtype=int) for k in ("train", "val", "test"))
    arch = ctx.arch
    io = {"kind": "tabular", "target": target, "features": list(X.columns), "classes": classes}
    if arch == "mlp":
        return _tabular_mlp(ctx, X, y, classes, tr, va, te, hp, regression, io)
    return _tabular_sklearn(ctx, X, y, classes, tr, va, te, hp, regression, io)


def _tabular_sklearn(ctx, X, y, classes, tr, va, te, hp, regression, io):
    import joblib
    from sklearn import ensemble, linear_model
    seed = hp.get("seed", 42)
    makers = {
        "random_forest": (lambda: ensemble.RandomForestRegressor(n_estimators=300, random_state=seed, n_jobs=-1)) if regression
        else (lambda: ensemble.RandomForestClassifier(n_estimators=300, random_state=seed, n_jobs=-1)),
        "gradient_boosting": (lambda: ensemble.HistGradientBoostingRegressor(random_state=seed)) if regression
        else (lambda: ensemble.HistGradientBoostingClassifier(random_state=seed)),
        "logistic_regression": lambda: linear_model.LogisticRegression(max_iter=2000),
        "linear_regression": lambda: linear_model.Ridge(),
    }
    if ctx.arch not in makers:
        raise ValueError(f"Unknown architecture {ctx.arch}")
    t0 = time.time()
    model = makers[ctx.arch]()
    model.fit(X.iloc[tr], y[tr])
    res = {}
    for name, ix in (("val", va), ("test", te)):
        if len(ix):
            pred = model.predict(X.iloc[ix])
            res[name] = regression_metrics(y[ix], pred) if regression else classification_metrics(y[ix], pred, classes)
    v = res.get("val", res.get("test", {}))
    ctx.report(1, train_loss=None, val_loss=None, accuracy=v.get("accuracy"), precision=v.get("precision"),
               recall=v.get("recall"), f1=v.get("f1"), seconds=time.time() - t0)
    path = ctx.out_dir / "model.joblib"
    joblib.dump({"model": model, "io": io}, path)
    return {"framework": "sklearn", "checkpoint": str(path), "io": io, "final": res.get("test", v), "val": res.get("val")}


def _tabular_mlp(ctx, X, y, classes, tr, va, te, hp, regression, io):
    import torch
    import torch.nn as nn
    mu, sd = X.iloc[tr].mean(), X.iloc[tr].std().replace(0, 1).fillna(1)
    Xn = ((X - mu) / sd).to_numpy(dtype="float32")
    n_out = 1 if regression else len(classes)
    model = nn.Sequential(nn.Linear(Xn.shape[1], 256), nn.ReLU(), nn.Dropout(0.2), nn.Linear(256, 128), nn.ReLU(),
                          nn.Dropout(0.2), nn.Linear(128, n_out))
    yt = torch.tensor(y, dtype=torch.float32 if regression else torch.long)
    Xt = torch.tensor(Xn)

    def loader(ix, shuffle):
        ds = torch.utils.data.TensorDataset(Xt[ix], yt[ix])
        return torch.utils.data.DataLoader(ds, batch_size=hp["batch_size"], shuffle=shuffle)
    io.update(mean=mu.tolist(), std=sd.tolist())
    return train_torch(ctx, model, loader(tr, True), loader(va, False) if len(va) else None,
                       loader(te, False) if len(te) else None, hp, classes, regression, io)


# ================================================================== images
def train_images(ctx, version, hp):
    import torch
    from PIL import Image
    import torchvision.transforms as T

    files_dir = Path(version.path)
    files = dsvc.list_files(files_dir, "images")
    classes = sorted({c for _, c in files})
    if len(classes) < 2:
        raise ValueError("Image classification needs at least two class folders.")
    cidx = {c: i for i, c in enumerate(classes)}
    labels = [cidx[c] for _, c in files]
    sp = resolve_split(version, len(files), labels, hp.get("seed", 42))
    size = hp.get("image_size", 128)
    if ctx.arch == "vit_b_16":
        size = 224
    if ctx.arch == "inception_v3":
        size = max(size, 299)
    mean, std = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
    t_train = T.Compose([T.RandomResizedCrop(size, scale=(0.7, 1.0)), T.RandomHorizontalFlip(), T.ColorJitter(0.2, 0.2, 0.2),
                         T.ToTensor(), T.Normalize(mean, std)])
    t_eval = T.Compose([T.Resize(int(size * 1.14)), T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])

    class DS(torch.utils.data.Dataset):
        def __init__(self, ix, tf):
            self.ix, self.tf = list(ix), tf

        def __len__(self):
            return len(self.ix)

        def __getitem__(self, i):
            k = self.ix[i]
            with Image.open(files_dir / files[k][0]) as im:
                return self.tf(im.convert("RGB")), labels[k]

    nw = int(os.environ.get("AIF_TEST_WORKERS", hp.get("num_workers", 4)))
    mk = lambda ix, tf, sh: torch.utils.data.DataLoader(DS(ix, tf), batch_size=hp["batch_size"], shuffle=sh,
                                                        num_workers=nw, pin_memory=ctx.device.startswith("cuda"))
    model = build_image_model(ctx, ctx.arch, len(classes), hp.get("pretrained", True))
    io = {"kind": "image", "classes": classes, "input_shape": [3, size, size], "mean": mean, "std": std}
    return train_torch(ctx, model, mk(sp["train"], t_train, True), mk(sp["val"], t_eval, False) if sp["val"] else None,
                       mk(sp["test"], t_eval, False) if sp["test"] else None, hp, classes, False, io)


def build_image_model(ctx, arch, n, pretrained):
    import torch.nn as nn
    import torchvision.models as tvm
    if arch == "simple_cnn":
        def blk(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True), nn.MaxPool2d(2))
        return nn.Sequential(blk(3, 32), blk(32, 64), blk(64, 128), blk(128, 256), nn.AdaptiveAvgPool2d(1), nn.Flatten(),
                             nn.Dropout(0.3), nn.Linear(256, n))
    if arch.startswith("custom:"):
        return architectures.load_custom(arch.split(":", 1)[1], n)
    weights = {"resnet18": "ResNet18_Weights", "resnet50": "ResNet50_Weights", "vgg11": "VGG11_BN_Weights",
               "inception_v3": "Inception_V3_Weights", "efficientnet_b0": "EfficientNet_B0_Weights", "vit_b_16": "ViT_B_16_Weights"}
    fn = {"resnet18": tvm.resnet18, "resnet50": tvm.resnet50, "vgg11": tvm.vgg11_bn, "inception_v3": tvm.inception_v3,
          "efficientnet_b0": tvm.efficientnet_b0, "vit_b_16": tvm.vit_b_16}[arch]
    w = getattr(tvm, weights[arch]).DEFAULT if pretrained else None
    try:
        m = fn(weights=w)
    except Exception as e:  # no internet for weights: train from scratch rather than fail
        ctx.log(f"Pretrained weights unavailable ({e.__class__.__name__}); training {arch} from random initialisation.")
        m = fn(weights=None, **({"aux_logits": True, "init_weights": True} if arch == "inception_v3" else {}))
    if arch.startswith("resnet") or arch == "inception_v3":
        m.fc = nn.Linear(m.fc.in_features, n)
        if arch == "inception_v3" and getattr(m, "AuxLogits", None) is not None:
            m.AuxLogits.fc = nn.Linear(m.AuxLogits.fc.in_features, n)
    elif arch == "vgg11":
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, n)
    elif arch == "efficientnet_b0":
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, n)
    elif arch == "vit_b_16":
        m.heads.head = nn.Linear(m.heads.head.in_features, n)
    return m


# ================================================================== text
TOKEN = re.compile(r"[a-z0-9']+")


def train_text(ctx, version, hp):
    df = pd.read_csv(version.path)
    target = hp.get("target_column") or version.target_column
    if not target or target not in df.columns:
        raise ValueError("Choose the label column for text classification.")
    text_col = hp.get("text_column") or next((c for c in df.columns if c != target and not pd.api.types.is_numeric_dtype(df[c])), None)
    if not text_col:
        raise ValueError("No text column found. Set text_column in the hyperparameters.")
    df = df.dropna(subset=[target, text_col])
    texts = df[text_col].astype(str).tolist()
    classes = sorted(df[target].astype(str).unique().tolist())
    y = df[target].astype(str).map({c: i for i, c in enumerate(classes)}).to_numpy()
    sp = resolve_split(version, len(df), y.tolist(), hp.get("seed", 42))
    tr, va, te = (np.array(sp[k], dtype=int) for k in ("train", "val", "test"))
    io = {"kind": "text", "text_column": text_col, "target": target, "classes": classes}
    if ctx.arch == "tfidf_logreg":
        import joblib
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        t0 = time.time()
        model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=100_000), LogisticRegression(max_iter=2000))
        model.fit([texts[i] for i in tr], y[tr])
        res = {k: classification_metrics(y[ix], model.predict([texts[i] for i in ix]), classes) for k, ix in (("val", va), ("test", te)) if len(ix)}
        v = res.get("val", res.get("test", {}))
        ctx.report(1, accuracy=v.get("accuracy"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), seconds=time.time() - t0)
        path = ctx.out_dir / "model.joblib"
        joblib.dump({"model": model, "io": io}, path)
        return {"framework": "sklearn", "checkpoint": str(path), "io": io, "final": res.get("test", v), "val": res.get("val")}
    if ctx.arch == "bert":
        return _train_bert(ctx, texts, y, classes, tr, va, te, hp, io)
    import torch
    import torch.nn as nn
    max_len = int(hp.get("max_len", 128))
    cnt = Counter(t for i in tr for t in TOKEN.findall(texts[i].lower()))
    vocab = {w: i + 2 for i, (w, _) in enumerate(cnt.most_common(int(hp.get("vocab_size", 20000))))}  # 0 pad, 1 unk
    enc = lambda s: ([vocab.get(t, 1) for t in TOKEN.findall(s.lower())][:max_len] or [1])
    ids = [enc(t) for t in texts]
    X = torch.zeros(len(ids), max_len, dtype=torch.long)
    for i, seq in enumerate(ids):
        X[i, :len(seq)] = torch.tensor(seq)
    yt = torch.tensor(y, dtype=torch.long)
    model = TextNet(ctx.arch, len(vocab) + 2, len(classes), max_len)
    mk = lambda ix, sh: torch.utils.data.DataLoader(torch.utils.data.TensorDataset(X[ix], yt[ix]), batch_size=hp["batch_size"], shuffle=sh)
    (ctx.out_dir / "vocab.json").write_text(json.dumps(vocab))
    io.update(max_len=max_len, vocab_file=str(ctx.out_dir / "vocab.json"))
    return train_torch(ctx, model, mk(tr, True), mk(va, False) if len(va) else None, mk(te, False) if len(te) else None,
                       hp, classes, False, io)


def TextNet(kind, vocab, n, max_len):
    import torch
    import torch.nn as nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(vocab, 128, padding_idx=0)
            if kind in ("lstm", "gru"):
                rnn = nn.LSTM if kind == "lstm" else nn.GRU
                self.rnn = rnn(128, 128, batch_first=True, bidirectional=True)
                d = 256
            else:
                self.pos = nn.Parameter(torch.zeros(1, max_len, 128))
                layer = nn.TransformerEncoderLayer(128, 4, 256, dropout=0.1, batch_first=True)
                self.enc = nn.TransformerEncoder(layer, 2)
                d = 128
            self.out = nn.Sequential(nn.Dropout(0.3), nn.Linear(d, n))

        def forward(self, x):
            mask = (x != 0).unsqueeze(-1).float()
            h = self.emb(x)
            if kind in ("lstm", "gru"):
                h, _ = self.rnn(h)
            else:
                h = self.enc(h + self.pos[:, :x.shape[1]], src_key_padding_mask=(x == 0))
            h = (h * mask).sum(1) / mask.sum(1).clamp(min=1)
            return self.out(h)
    return Net()


def _train_bert(ctx, texts, y, classes, tr, va, te, hp, io):
    try:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as e:
        raise ValueError("BERT needs the transformers package in the worker image.") from e
    import torch
    name = hp.get("hf_model", "bert-base-uncased")
    tok = AutoTokenizer.from_pretrained(name)
    model = AutoModelForSequenceClassification.from_pretrained(name, num_labels=len(classes))
    enc = tok(texts, truncation=True, padding="max_length", max_length=int(hp.get("max_len", 128)), return_tensors="pt")
    yt = torch.tensor(y, dtype=torch.long)

    class Wrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, ids, att):
            return self.m(input_ids=ids, attention_mask=att).logits
    mk = lambda ix, sh: torch.utils.data.DataLoader(torch.utils.data.TensorDataset(enc["input_ids"][ix], enc["attention_mask"][ix], yt[ix]),
                                                    batch_size=hp["batch_size"], shuffle=sh)
    io.update(hf_model=name, max_len=int(hp.get("max_len", 128)))
    hp = {**hp, "learning_rate": min(hp["learning_rate"], 5e-5)}
    return train_torch(ctx, Wrap(model), mk(tr, True), mk(va, False) if len(va) else None, mk(te, False) if len(te) else None,
                       hp, classes, False, io, multi_input=True)


# ================================================================== generic PyTorch loop
def train_torch(ctx, model, train_dl, val_dl, test_dl, hp, classes, regression, io, multi_input=False):
    import torch
    import torch.nn as nn
    dev = torch.device(ctx.device)
    model = model.to(dev)
    params = [p for p in model.parameters() if p.requires_grad]
    lr = hp["learning_rate"]
    opt = {"adam": lambda: torch.optim.Adam(params, lr=lr), "adamw": lambda: torch.optim.AdamW(params, lr=lr, weight_decay=1e-4),
           "sgd": lambda: torch.optim.SGD(params, lr=lr, momentum=0.9, nesterov=True),
           "rmsprop": lambda: torch.optim.RMSprop(params, lr=lr)}[hp.get("optimizer", "adam")]()
    loss_name = hp.get("loss", "auto")
    if regression:
        loss_fn = {"mae": nn.L1Loss(), "huber": nn.HuberLoss()}.get(loss_name, nn.MSELoss())
    else:
        loss_fn = nn.CrossEntropyLoss()
    epochs, patience, every = hp["epochs"], hp.get("early_stopping_patience", 5), hp.get("checkpoint_every", 1)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs))
    use_amp = dev.type == "cuda" and torch.cuda.is_bf16_supported()
    best, best_state, bad = float("inf"), None, 0

    def step(batch, train):
        *xs, yb = [b.to(dev, non_blocking=True) for b in batch]
        with torch.autocast(dev.type, dtype=torch.bfloat16, enabled=use_amp):
            out = model(*xs) if multi_input else model(xs[0])
            out = getattr(out, "logits", out)
            if regression:
                out = out.squeeze(-1).float()
                loss = loss_fn(out, yb.float())
            else:
                loss = loss_fn(out.float(), yb)
        return out, yb, loss

    def evaluate(dl):
        model.eval()
        tot, n, preds, ys = 0.0, 0, [], []
        with torch.no_grad():
            for batch in dl:
                ctx.check_cancel()
                out, yb, loss = step(batch, False)
                tot += loss.item() * len(yb)
                n += len(yb)
                preds.append((out if regression else out.argmax(1)).float().cpu().numpy())
                ys.append(yb.cpu().numpy())
        p, t = np.concatenate(preds), np.concatenate(ys)
        m = regression_metrics(t, p) if regression else classification_metrics(t, p.astype(int), classes)
        return tot / max(n, 1), m

    for ep in range(1, epochs + 1):
        t0 = time.time()
        model.train()
        tot, n = 0.0, 0
        for batch in train_dl:
            ctx.check_cancel()
            _, yb, loss = step(batch, True)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            tot += loss.item() * len(yb)
            n += len(yb)
        sched.step()
        tl = tot / max(n, 1)
        vl, vm = evaluate(val_dl) if val_dl else (tl, {})
        gpu = ctx.gpu_sample()
        ctx.report(ep, train_loss=tl, val_loss=vl, accuracy=vm.get("accuracy"), precision=vm.get("precision"),
                   recall=vm.get("recall"), f1=vm.get("f1"), seconds=time.time() - t0, **gpu)
        if vl < best - 1e-6:
            best, bad = vl, 0
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            torch.save({"state_dict": best_state, "arch": ctx.arch, "io": io, "epoch": ep}, ctx.out_dir / "best.pt")
        else:
            bad += 1
        if ep % every == 0:
            torch.save({"state_dict": model.state_dict(), "arch": ctx.arch, "io": io, "epoch": ep,
                        "optimizer": opt.state_dict()}, ctx.out_dir / "last.pt")
        if patience and bad >= patience:
            ctx.log(f"Early stopping after epoch {ep}: validation loss did not improve for {patience} epochs.")
            break
    if best_state is not None:
        model.load_state_dict(best_state)
    final = evaluate(test_dl)[1] if test_dl else (evaluate(val_dl)[1] if val_dl else {})
    return {"framework": "pytorch", "checkpoint": str(ctx.out_dir / "best.pt"), "io": io, "final": final}


# ================================================================== dispatcher
def run(ctx, version, hp) -> dict:
    if ctx.task in ("tabular_classification", "tabular_regression"):
        return train_tabular(ctx, version, hp)
    if ctx.task == "image_classification":
        return train_images(ctx, version, hp)
    if ctx.task == "text_classification":
        return train_text(ctx, version, hp)
    raise ValueError(f"Training for {ctx.task} arrives in a later phase ({architectures.LATER.get(ctx.task, '')}).")
