import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="aif_test_"))
os.environ.update(AIF_DATABASE_URL=f"sqlite:///{TMP}/test.db", AIF_STORAGE_DIR=str(TMP / "storage"),
                  AIF_JWT_SECRET="test-secret-0123456789-abcdefghijklmnop", AIF_ADMIN_EMAIL="root@test.local", AIF_ADMIN_PASSWORD="RootPass!123",
                  AIF_CUSTOM_MODELS_DIR=str(Path(__file__).resolve().parents[2] / "samples" / "custom_models"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
SAMPLES = Path(__file__).resolve().parents[2] / "samples" / "datasets"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
    shutil.rmtree(TMP, ignore_errors=True)


def auth(c, email, password="Password!123", name="User", register=True):
    if register:
        r = c.post("/api/auth/register", json={"email": email, "password": password, "full_name": name, "department": "CSE"})
        if r.status_code == 201:
            return {"Authorization": "Bearer " + r.json()["access_token"]}
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def admin(client):
    return auth(client, "root@test.local", "RootPass!123", register=False)
