from datetime import datetime, timedelta, timezone

import jwt

from app import config

from .conftest import JD_TEXT, make_pdf, signup


def test_register_login_me(client):
    headers = signup(client, "Asha@Example.com")
    r = client.get("/auth/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "asha@example.com"  # stored lowercase


def test_password_is_hashed(client):
    from app.db import SessionLocal, User

    signup(client, "hash@example.com", "password123")
    with SessionLocal() as s:
        user = s.query(User).filter_by(email="hash@example.com").one()
        assert user.password_hash != "password123"
        assert user.password_hash.startswith("$2")  # bcrypt


def test_duplicate_email_rejected(client):
    signup(client, "dup@example.com")
    r = client.post("/auth/register", json={"email": "dup@example.com", "password": "password123"})
    assert r.status_code == 409


def test_weak_or_invalid_input_rejected(client):
    assert client.post("/auth/register", json={"email": "x@example.com", "password": "short"}).status_code == 422
    assert client.post("/auth/register", json={"email": "not-an-email", "password": "password123"}).status_code == 422


def test_wrong_password(client):
    signup(client, "a@example.com", "password123")
    r = client.post("/auth/login", data={"username": "a@example.com", "password": "wrong-password"})
    assert r.status_code == 401


def test_protected_routes_need_token(client):
    assert client.get("/resumes").status_code == 401
    assert client.post("/jobs", json={"title": "x", "description": JD_TEXT}).status_code == 401
    assert client.get("/resumes", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_expired_token_rejected(client):
    signup(client, "old@example.com")
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        config.JWT_SECRET,
        algorithm=config.JWT_ALGORITHM,
    )
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_users_cannot_see_each_others_data(client):
    alice, bob = signup(client), signup(client)
    pdf = make_pdf(["Alice", "Skills: Python"])
    rid = client.post("/resumes", files={"file": ("a.pdf", pdf, "application/pdf")}, headers=alice).json()["id"]
    jid = client.post("/jobs", json={"title": "Dev", "description": JD_TEXT}, headers=alice).json()["id"]

    assert client.get("/resumes", headers=bob).json() == []
    assert client.get(f"/resumes/{rid}", headers=bob).status_code == 404
    assert client.delete(f"/resumes/{rid}", headers=bob).status_code == 404
    assert client.post("/match", json={"resume_id": rid, "job_id": jid}, headers=bob).status_code == 404
