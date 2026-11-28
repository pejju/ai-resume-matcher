from .conftest import JD_TEXT, make_pdf


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["gemini_configured"] is False


def test_full_flow(client, resume_pdf):
    r = client.post("/resumes", files={"file": ("asha.pdf", resume_pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    resume = r.json()
    assert resume["parser"] == "fallback"
    assert resume["data"]["email"] == "asha.rao@example.com"
    assert {"python", "react", "node.js", "express.js", "mongodb"} <= set(resume["data"]["skills"])

    r = client.post("/jobs", json={"title": "AI Full Stack Developer", "description": JD_TEXT})
    assert r.status_code == 201, r.text
    job = r.json()
    assert "python" in job["data"]["required_skills"]
    assert "docker" in job["data"]["preferred_skills"]

    r = client.post("/match", json={"resume_id": resume["id"], "job_id": job["id"]})
    assert r.status_code == 201, r.text
    m = r.json()
    assert 0 <= m["score"] <= 100
    assert "python" in m["matched_skills"]
    assert "docker" in m["missing_preferred"]
    assert m["suggestions"]

    assert len(client.get("/matches").json()) == 1
    assert len(client.get("/resumes").json()) == 1


def test_rejects_non_pdf(client):
    r = client.post("/resumes", files={"file": ("cv.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_rejects_unreadable_pdf(client):
    r = client.post("/resumes", files={"file": ("cv.pdf", b"not really a pdf", "application/pdf")})
    assert r.status_code == 422


def test_match_unknown_ids(client):
    r = client.post("/match", json={"resume_id": 999, "job_id": 999})
    assert r.status_code == 404


def test_delete_resume_cascades(client):
    pdf = make_pdf(["Someone", "Skills: Python"])
    rid = client.post("/resumes", files={"file": ("a.pdf", pdf, "application/pdf")}).json()["id"]
    jid = client.post("/jobs", json={"title": "Dev", "description": JD_TEXT}).json()["id"]
    client.post("/match", json={"resume_id": rid, "job_id": jid})
    assert client.delete(f"/resumes/{rid}").status_code == 204
    assert client.get("/matches").json() == []
