import io
import zipfile

from conftest import SAMPLES, auth


def project(client, h, name="P"):
    return client.post("/api/projects", headers=h, json={"name": name}).json()["id"]


def upload(client, h, pid, path, task, target=None, name=None):
    data = {"project_id": str(pid), "name": name or path.stem, "task": task}
    if target:
        data["target_column"] = target
    with open(path, "rb") as f:
        return client.post("/api/datasets/upload", headers=h, data=data, files={"file": (path.name, f)})


def test_tabular_upload_stats_clean_split(client):
    h = auth(client, "ds@test.local")
    pid = project(client, h)
    r = upload(client, h, pid, SAMPLES / "student_performance.csv", "tabular_classification", "result")
    assert r.status_code == 201, r.text
    d = r.json()
    v1 = d["versions"][0]
    assert d["kind"] == "tabular" and v1["n_rows"] == 415
    assert v1["stats"]["duplicate_rows"] == 15 and v1["stats"]["missing_total"] == 24
    pv = client.get(f"/api/datasets/{d['id']}/versions/1/preview?rows=5", headers=h).json()
    assert len(pv["rows"]) == 5 and "final_score" in pv["columns"]
    r = client.post(f"/api/datasets/{d['id']}/versions/1/clean", headers=h,
                    json={"drop_duplicates": True, "fill_missing": "median"})
    v2 = r.json()
    assert v2["version"] == 2 and v2["parent_version"] == 1 and v2["n_rows"] == 400
    assert v2["stats"]["missing_total"] == 0 and v2["stats"]["duplicate_rows"] == 0
    r = client.post(f"/api/datasets/{d['id']}/versions/2/split", headers=h, json={"train": 0.7, "val": 0.15, "test": 0.15})
    sp = r.json()["split"]
    assert (len(sp["train"]), len(sp["val"]), len(sp["test"])) == (280, 60, 60) and sp["stratified"]
    assert client.post(f"/api/datasets/{d['id']}/versions/2/split", headers=h,
                       json={"train": 0.7, "val": 0.2, "test": 0.2}).status_code == 400


def test_bad_target_and_bad_file(client):
    h = auth(client, "ds2@test.local")
    pid = project(client, h)
    assert upload(client, h, pid, SAMPLES / "iris.csv", "tabular_classification", "nope").status_code == 400
    r = client.post("/api/datasets/upload", headers=h, data={"project_id": str(pid), "name": "x", "task": "nlp"},
                    files={"file": ("x.exe", b"MZ....")})
    assert r.status_code == 400


def test_image_zip(client):
    h = auth(client, "img@test.local")
    pid = project(client, h)
    r = upload(client, h, pid, SAMPLES / "shapes_images.zip", "image_classification")
    assert r.status_code == 201, r.text
    d = r.json()
    st = d["versions"][0]["stats"]
    assert d["kind"] == "images" and st["classes"] == {"circle": 80, "square": 80, "triangle": 80} and st["corrupt_files"] == 0
    pv = client.get(f"/api/datasets/{d['id']}/versions/1/preview", headers=h).json()
    rel = pv["samples"]["circle"][0]
    img = client.get(f"/api/datasets/{d['id']}/versions/1/file", headers=h, params={"path": rel})
    assert img.status_code == 200 and img.content[:4] == b"\x89PNG"
    bad = client.get(f"/api/datasets/{d['id']}/versions/1/file", headers=h, params={"path": "../../../../etc/passwd"})
    assert bad.status_code == 404
    sp = client.post(f"/api/datasets/{d['id']}/versions/1/split", headers=h, json={}).json()["split"]
    assert len(sp["train"]) == 168


def test_zip_path_traversal_rejected(client):
    h = auth(client, "evil@test.local")
    pid = project(client, h)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("../../escape/a.png", b"\x89PNG")
    r = client.post("/api/datasets/upload", headers=h, data={"project_id": str(pid), "name": "z", "task": "image_classification"},
                    files={"file": ("e.zip", b.getvalue())})
    assert r.status_code == 400 and "Unsafe" in r.json()["detail"]


def test_project_isolation(client):
    a = auth(client, "alice@test.local")
    b = auth(client, "bob@test.local")
    pid = project(client, a, "alice-private")
    did = upload(client, a, pid, SAMPLES / "iris.csv", "tabular_classification", "species").json()["id"]
    assert client.get(f"/api/datasets/{did}", headers=b).status_code == 403
    assert client.get("/api/datasets", headers=b).json() == []
    client.post(f"/api/projects/{pid}/members", headers=a, json={"email": "bob@test.local", "access": "viewer"})
    assert client.get(f"/api/datasets/{did}", headers=b).status_code == 200
    assert client.post(f"/api/datasets/{did}/versions/1/clean", headers=b, json={"drop_duplicates": True}).status_code == 403


def test_storage_quota(client, admin):
    h = auth(client, "tiny@test.local")
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    client.patch(f"/api/users/{uid}", headers=admin, json={"storage_quota_mb": 0})
    pid = project(client, h)
    assert upload(client, h, pid, SAMPLES / "iris.csv", "tabular_classification").status_code == 413
