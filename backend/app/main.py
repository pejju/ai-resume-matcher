import json
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from . import config, db, llm, matcher
from .pdf_utils import PdfError, extract_text
from .schemas import JobCreate, JobData, JobOut, MatchOut, MatchRequest, ResumeData, ResumeOut


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="AI Resume–JD Matcher", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _resume_out(row) -> ResumeOut:
    return ResumeOut(
        id=row["id"],
        filename=row["filename"],
        data=ResumeData.model_validate_json(row["data_json"]),
        parser=row["parser"],
    )


def _job_out(row) -> JobOut:
    return JobOut(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        data=JobData.model_validate_json(row["data_json"]),
        parser=row["parser"],
    )


def _match_out(row) -> MatchOut:
    return MatchOut(id=row["id"], resume_id=row["resume_id"], job_id=row["job_id"], **json.loads(row["result_json"]))


@app.get("/health")
def health():
    return {"status": "ok", "gemini_configured": bool(config.GEMINI_API_KEY)}


# ---------- resumes ----------

@app.post("/resumes", response_model=ResumeOut, status_code=201)
async def upload_resume(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")
    content = await file.read()
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 5 MB")
    try:
        text = extract_text(content)
    except PdfError as exc:
        raise HTTPException(422, str(exc))

    data, parser = llm.parse_resume(text)
    resume_id = db.insert(
        "resumes", filename=file.filename, raw_text=text, data_json=data.model_dump_json(), parser=parser
    )
    return ResumeOut(id=resume_id, filename=file.filename, data=data, parser=parser)


@app.get("/resumes", response_model=List[ResumeOut])
def list_resumes():
    return [_resume_out(r) for r in db.list_all("resumes")]


@app.get("/resumes/{resume_id}", response_model=ResumeOut)
def get_resume(resume_id: int):
    row = db.get("resumes", resume_id)
    if row is None:
        raise HTTPException(404, "Resume not found")
    return _resume_out(row)


@app.delete("/resumes/{resume_id}", status_code=204)
def delete_resume(resume_id: int):
    if not db.delete("resumes", resume_id):
        raise HTTPException(404, "Resume not found")


# ---------- jobs ----------

@app.post("/jobs", response_model=JobOut, status_code=201)
def create_job(job: JobCreate):
    data, parser = llm.parse_job(job.description)
    job_id = db.insert(
        "jobs", title=job.title, description=job.description, data_json=data.model_dump_json(), parser=parser
    )
    return JobOut(id=job_id, title=job.title, description=job.description, data=data, parser=parser)


@app.get("/jobs", response_model=List[JobOut])
def list_jobs():
    return [_job_out(r) for r in db.list_all("jobs")]


@app.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: int):
    if not db.delete("jobs", job_id):
        raise HTTPException(404, "Job not found")


# ---------- matching ----------

@app.post("/match", response_model=MatchOut, status_code=201)
def match(req: MatchRequest):
    resume_row = db.get("resumes", req.resume_id)
    job_row = db.get("jobs", req.job_id)
    if resume_row is None:
        raise HTTPException(404, "Resume not found")
    if job_row is None:
        raise HTTPException(404, "Job not found")

    resume = ResumeData.model_validate_json(resume_row["data_json"])
    job = JobData.model_validate_json(job_row["data_json"])

    skills = matcher.compare_skills(resume, job, resume_row["raw_text"])
    (resume_vec, job_vec), provider = llm.embed([resume_row["raw_text"], job_row["description"]])
    semantic = matcher.semantic_score(matcher.cosine(resume_vec, job_vec), provider)
    suggestions = llm.suggest(job_row["title"], resume.skills, skills.missing_required, skills.missing_preferred)

    result = {
        "score": matcher.final_score(skills.score, semantic),
        "skill_score": round(100 * skills.score, 1),
        "semantic_score": round(100 * semantic, 1),
        "matched_skills": skills.matched,
        "missing_required": skills.missing_required,
        "missing_preferred": skills.missing_preferred,
        "suggestions": suggestions,
        "embedding_provider": provider,
    }
    match_id = db.insert(
        "matches", resume_id=req.resume_id, job_id=req.job_id, score=result["score"], result_json=db.dumps(result)
    )
    return MatchOut(id=match_id, resume_id=req.resume_id, job_id=req.job_id, **result)


@app.get("/matches", response_model=List[MatchOut])
def list_matches():
    return [_match_out(r) for r in db.list_all("matches")]
