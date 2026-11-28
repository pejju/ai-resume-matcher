import io

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app import config


@pytest.fixture
def client(tmp_path, monkeypatch):
    """App client with a throwaway database and Gemini switched off (fallback path)."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    from app.main import app

    with TestClient(app) as c:
        yield c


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
