from .conftest import login


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["sim_mode"] == "mock" and body["active_run_id"] is None


def test_login_and_me(client, admin):
    me = client.get("/api/auth/me", headers=admin).json()
    assert me["username"] == "admin" and me["role"] == "admin"


def test_login_wrong_password(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_requires_token(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401 and response.json()["error"]["code"] == "UNAUTHORIZED"
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_token_in_query_string(client):
    token = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    assert client.get(f"/api/auth/me?token={token}").status_code == 200


def test_roles(client, make_user):
    viewer = make_user("viewer")
    operator = make_user("operator")
    assert client.get("/api/users", headers=viewer).status_code == 403
    assert client.get("/api/users", headers=operator).status_code == 403
    assert client.get("/api/runs", headers=viewer).status_code == 200
    payload = {"scenario": "4way", "event_config": "special_vehicles", "controller": "maxpressure", "num_seconds": 40}
    assert client.post("/api/runs", json=payload, headers=viewer).status_code == 403


def test_user_crud(client, admin):
    created = client.post(
        "/api/users", json={"username": "bob", "password": "secret123", "role": "operator"}, headers=admin
    )
    assert created.status_code == 201
    user_id = created.json()["id"]
    dup = client.post("/api/users", json={"username": "bob", "password": "secret123"}, headers=admin)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "USERNAME_TAKEN"
    updated = client.patch(f"/api/users/{user_id}", json={"role": "viewer", "password": "newpass1"}, headers=admin)
    assert updated.json()["role"] == "viewer"
    login(client, "bob", "newpass1")
    disabled = client.delete(f"/api/users/{user_id}", headers=admin)
    assert disabled.json()["is_active"] is False
    assert client.post("/api/auth/login", json={"username": "bob", "password": "newpass1"}).status_code == 403


def test_admin_cannot_lock_self(client, admin):
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.delete(f"/api/users/{me['id']}", headers=admin).status_code == 400
    assert client.patch(f"/api/users/{me['id']}", json={"role": "viewer"}, headers=admin).status_code == 400


def test_validation_error_shape(client, admin):
    response = client.post("/api/users", json={"username": "x", "password": "1"}, headers=admin)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
