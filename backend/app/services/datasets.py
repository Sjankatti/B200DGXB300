"""Dataset ingestion, statistics, cleaning and splitting."""
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

TABULAR_EXT = {".csv", ".tsv", ".xlsx", ".xls", ".json", ".jsonl"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}
AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg"}
TEXT_EXT = {".txt"}
MAX_ZIP_FILES = 200_000
MAX_ZIP_BYTES = 20 * 1024**3


class DatasetError(ValueError):
    pass


# ------------------------------------------------------------------ reading
def read_table(path: Path) -> pd.DataFrame:
    ext = path.suffix.lower()
    try:
        if ext == ".csv":
            return pd.read_csv(path)
        if ext == ".tsv":
            return pd.read_csv(path, sep="\t")
        if ext in {".xlsx", ".xls"}:
            return pd.read_excel(path)
        if ext == ".jsonl":
            return pd.read_json(path, lines=True)
        if ext == ".json":
            with open(path) as f:
                data = json.load(f)
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), [data])
            return pd.json_normalize(data)
    except Exception as e:  # pandas raises many types
        raise DatasetError(f"Could not read {path.name}: {e}") from e
    raise DatasetError(f"Unsupported table format {ext}")


def safe_extract(zip_path: Path, dest: Path) -> int:
    """Extract a ZIP while refusing path traversal, links and zip bombs. Returns file count."""
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(zip_path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_FILES:
            raise DatasetError(f"ZIP has {len(infos)} files; the limit is {MAX_ZIP_FILES}.")
        if sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise DatasetError("ZIP expands to more than 20 GB.")
        n = 0
        for i in infos:
            name = i.filename.replace("\\", "/")
            if name.startswith("__MACOSX/") or Path(name).name.startswith("."):
                continue
            target = (dest / name).resolve()
            if not str(target).startswith(str(root) + "/"):
                raise DatasetError(f"Unsafe path in ZIP: {name}")
            if (i.external_attr >> 16) & 0o170000 == 0o120000:
                raise DatasetError(f"Symbolic links are not allowed in ZIP: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            n += 1
    return n


def class_root(files_dir: Path) -> Path:
    """Folder whose sub-folders are the classes (skips a single wrapping folder)."""
    d = files_dir
    while True:
        subs = [p for p in d.iterdir() if p.is_dir()]
        loose = [p for p in d.iterdir() if p.is_file()]
        if len(subs) == 1 and not loose:
            d = subs[0]
            continue
        return d


def detect_zip_kind(files_dir: Path) -> str:
    exts = {p.suffix.lower() for p in files_dir.rglob("*") if p.is_file()}
    if exts & IMAGE_EXT:
        return "images"
    if exts & AUDIO_EXT:
        return "audio"
    if exts & TEXT_EXT:
        return "text"
    if exts & TABULAR_EXT:
        return "tabular"
    raise DatasetError("The ZIP holds no images, audio, text or tables.")


def ingest(upload: Path, version_dir: Path) -> tuple[str, Path]:
    """Store an uploaded file in version_dir. Returns (kind, data path).
    Tables are normalised to data.csv; ZIPs are extracted to files/."""
    version_dir.mkdir(parents=True, exist_ok=True)
    ext = upload.suffix.lower()
    if ext == ".zip":
        files = version_dir / "files"
        safe_extract(upload, files)
        kind = detect_zip_kind(files)
        if kind == "tabular":
            table = next(p for p in files.rglob("*") if p.suffix.lower() in TABULAR_EXT)
            df = read_table(table)
            df.to_csv(version_dir / "data.csv", index=False)
            shutil.rmtree(files)
            return "tabular", version_dir / "data.csv"
        return kind, files
    if ext in IMAGE_EXT | AUDIO_EXT:
        raise DatasetError("Upload images or audio as a ZIP with one folder per class.")
    if ext == ".txt":
        dst = version_dir / "data.txt"
        shutil.copy(upload, dst)
        return "text", dst
    if ext in TABULAR_EXT:
        df = read_table(upload)
        if df.empty:
            raise DatasetError("The table is empty.")
        dst = version_dir / "data.csv"
        df.to_csv(dst, index=False)
        return "tabular", dst
    raise DatasetError(f"Unsupported file type {ext}. Use CSV, Excel, JSON, JSONL, TXT or ZIP.")


# ------------------------------------------------------------------ statistics & preview
def _num(x):
    if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))):
        return None
    return float(x) if isinstance(x, (np.floating, float, np.integer, int)) else x


def table_stats(df: pd.DataFrame) -> dict:
    cols = []
    for c in df.columns:
        s = df[c]
        info = {"name": str(c), "dtype": str(s.dtype), "missing": int(s.isna().sum()), "unique": int(s.nunique(dropna=True))}
        if pd.api.types.is_numeric_dtype(s):
            d = s.describe()
            info.update(mean=_num(d.get("mean")), std=_num(d.get("std")), min=_num(d.get("min")), max=_num(d.get("max")))
        else:
            vc = s.astype(str).value_counts().head(5)
            info["top"] = {str(k): int(v) for k, v in vc.items()}
        cols.append(info)
    return {"kind": "tabular", "rows": int(len(df)), "columns": len(df.columns), "missing_total": int(df.isna().sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()), "column_stats": cols}


def file_stats(files_dir: Path, kind: str) -> dict:
    root = class_root(files_dir)
    ext_ok = {"images": IMAGE_EXT, "audio": AUDIO_EXT, "text": TEXT_EXT}[kind]
    classes, hashes, dups, corrupt, total = {}, set(), 0, 0, 0
    for cdir in sorted(p for p in root.iterdir() if p.is_dir()):
        files = [p for p in cdir.rglob("*") if p.is_file() and p.suffix.lower() in ext_ok]
        classes[cdir.name] = len(files)
        for f in files:
            total += 1
            h = hashlib.md5(f.read_bytes()).hexdigest()
            dups += h in hashes
            hashes.add(h)
            if kind == "images":
                try:
                    from PIL import Image
                    with Image.open(f) as im:
                        im.verify()
                except Exception:
                    corrupt += 1
    if not classes:
        raise DatasetError("No class folders found. Put each class's files in its own folder.")
    return {"kind": kind, "rows": total, "classes": classes, "n_classes": len(classes), "duplicate_files": dups,
            "corrupt_files": corrupt, "class_root": str(root.relative_to(files_dir)) if root != files_dir else ""}


def list_files(files_dir: Path, kind: str) -> list[tuple[str, str]]:
    """[(relative path, class)] in a stable order: the index space for splits."""
    root = class_root(files_dir)
    ext_ok = {"images": IMAGE_EXT, "audio": AUDIO_EXT, "text": TEXT_EXT}[kind]
    out = []
    for cdir in sorted(p for p in root.iterdir() if p.is_dir()):
        for f in sorted(p for p in cdir.rglob("*") if p.is_file() and p.suffix.lower() in ext_ok):
            out.append((str(f.relative_to(files_dir)), cdir.name))
    return out


def preview(kind: str, path: Path, n: int = 50) -> dict:
    if kind == "tabular":
        df = pd.read_csv(path, nrows=n)
        return {"columns": [str(c) for c in df.columns], "rows": json.loads(df.to_json(orient="values", date_format="iso"))}
    if kind == "text" and path.is_file():
        return {"lines": path.read_text(errors="replace").splitlines()[:n]}
    files = list_files(path, kind)
    per_class: dict[str, list[str]] = {}
    for rel, c in files:
        if len(per_class.setdefault(c, [])) < 6:
            per_class[c].append(rel)
    return {"samples": per_class}


def compute_stats(kind: str, path: Path) -> dict:
    if kind == "tabular":
        return table_stats(pd.read_csv(path))
    if kind == "text" and path.is_file():
        lines = path.read_text(errors="replace").splitlines()
        return {"kind": "text", "rows": len(lines), "duplicate_rows": len(lines) - len(set(lines)), "empty_lines": sum(not l.strip() for l in lines)}
    return file_stats(path, kind)


# ------------------------------------------------------------------ cleaning (new version)
def clean_table(src: Path, dst: Path, drop_duplicates=False, drop_missing_rows=False, fill_missing=None,
                drop_columns=()) -> dict:
    df = pd.read_csv(src)
    before = len(df)
    if drop_columns:
        df = df.drop(columns=[c for c in drop_columns if c in df.columns])
    if drop_duplicates:
        df = df.drop_duplicates()
    if drop_missing_rows:
        df = df.dropna()
    if fill_missing:
        for c in df.columns:
            if not df[c].isna().any():
                continue
            if pd.api.types.is_numeric_dtype(df[c]) and fill_missing in {"mean", "median", "zero"}:
                v = {"mean": df[c].mean(), "median": df[c].median(), "zero": 0}[fill_missing]
            else:
                m = df[c].mode(dropna=True)
                v = m.iloc[0] if len(m) else ""
            df[c] = df[c].fillna(v)
    dst.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(dst, index=False)
    return {"rows_before": before, "rows_after": len(df)}


# ------------------------------------------------------------------ splitting
def make_split(kind: str, path: Path, train: float, val: float, test: float, stratify: bool, seed: int,
               target_column: str | None) -> dict:
    from sklearn.model_selection import train_test_split

    tot = train + val + test
    if abs(tot - 1.0) > 1e-6:
        raise DatasetError(f"Split fractions must add up to 1 (they add up to {tot:.2f}).")
    if kind == "tabular":
        df = pd.read_csv(path)
        if target_column and target_column not in df.columns:
            raise DatasetError(f"Column '{target_column}' not found.")
        labels = df[target_column].astype(str).tolist() if (stratify and target_column) else None
        n = len(df)
    else:
        files = list_files(path, kind)
        labels = [c for _, c in files] if stratify else None
        n = len(files)
    idx = np.arange(n)

    def strat(ix):
        if labels is None:
            return None
        lab = [labels[i] for i in ix]
        counts = pd.Series(lab).value_counts()
        return lab if counts.min() >= 2 else None

    rest = val + test
    tr, tmp = train_test_split(idx, test_size=rest, random_state=seed, stratify=strat(idx)) if rest > 0 else (idx, np.array([], int))
    if len(tmp) and test > 0 and val > 0:
        va, te = train_test_split(tmp, test_size=test / rest, random_state=seed, stratify=strat(tmp))
    elif val > 0:
        va, te = tmp, np.array([], int)
    else:
        va, te = np.array([], int), tmp
    return {"train": sorted(map(int, tr)), "val": sorted(map(int, va)), "test": sorted(map(int, te)), "seed": seed,
            "stratified": labels is not None, "target_column": target_column}
