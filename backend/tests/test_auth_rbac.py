from conftest import auth


def test_register_login_me(client):
    h = auth(client, "student1@test.local")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["role"] == "student" and me["max_concurrent_jobs"] == 1
    assert client.post("/api/auth/login", json={"email": "student1@test.local", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/register", json={"email": "student1@test.local", "password": "Password!123",
                                                   "full_name": "x"}).status_code == 409
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_admin_creates_faculty_and_sets_quota(client, admin):
    r = client.post("/api/users", headers=admin, json={"email": "prof@test.local", "password": "Password!123",
                                                         "full_name": "Prof", "role": "faculty", "department": "CSE"})
    assert r.status_code == 201 and r.json()["role"] == "faculty" and r.json()["max_concurrent_jobs"] == 4
    uid = r.json()["id"]
    r = client.patch(f"/api/users/{uid}", headers=admin, json={"gpu_quota_hours": 42})
    assert r.json()["gpu_quota_hours"] == 42


def test_student_cannot_manage_users(client):
    h = auth(client, "student2@test.local")
    assert client.get("/api/users", headers=h).status_code == 403
    assert client.post("/api/users", headers=h, json={"email": "x@test.local", "password": "Password!123",
                                                        "full_name": "x"}).status_code == 403
    assert client.get("/api/audit", headers=h).status_code == 403


def test_audit_log_records_logins(client, admin):
    rows = client.get("/api/audit", headers=admin).json()
    actions = {r["action"] for r in rows}
    assert {"user.login", "user.register", "user.create", "user.login_failed"} <= actions


def test_api_key_auth(client):
    h = auth(client, "dev@test.local")
    # students cannot create keys
    assert client.post("/api/apikeys?name=k", headers=h).status_code == 403


def test_api_key_for_developer(client, admin):
    client.post("/api/users", headers=admin, json={"email": "dev2@test.local", "password": "Password!123",
                                                    "full_name": "Dev", "role": "developer"})
    h = auth(client, "dev2@test.local", register=False)
    k = client.post("/api/apikeys?name=ci", headers=h).json()["key"]
    assert client.get("/api/auth/me", headers={"X-API-Key": k}).json()["email"] == "dev2@test.local"
    kid = client.get("/api/apikeys", headers=h).json()[0]["id"]
    client.delete(f"/api/apikeys/{kid}", headers=h)
    assert client.get("/api/auth/me", headers={"X-API-Key": k}).status_code == 401
