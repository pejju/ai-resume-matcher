import io
import itertools

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app import config, db

_emails = itertools.count(1)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """App client on a throwaway SQLite database, with Gemini switched off (fallback path)."""
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    db.configure(f"sqlite:///{tmp_path / 'test.db'}")
    from app.main import app

    with TestClient(app) as c:
        yield c


def signup(client, email=None, password="password123"):
    """Register and log in a user; return Authorization headers for them."""
    email = email or f"user{next(_emails)}@example.com"
    r = client.post("/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return signup(client)


def make_pdf(lines):
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in lines:
        pdf.drawString(50, y, line)
        y -= 18
    pdf.save()
    return buf.getvalue()


@pytest.fixture
def resume_pdf():
    return make_pdf([
        "Asha Rao",
        "asha.rao@example.com",
        "Skills: Python, JavaScript, React.js, Node.js, Express, MongoDB, Git, REST APIs",
        "Projects: Built a chatbot using the Gemini API and FastAPI.",
        "Education: MCA, Example University",
    ])


JD_TEXT = (
    "We need a full stack developer. Required: Python, JavaScript, React, REST API, "
    "MongoDB, Git and LLM integration such as Gemini. "
    "Preferred: Docker, TypeScript, Redis, FastAPI."
)
