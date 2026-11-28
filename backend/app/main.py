from contextlib import asynccontextmanager
from typing import List

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config, db, llm, matcher
from .auth import create_access_token, get_current_user, hash_password, verify_password
from .db import Job, Match, Resume, User, get_db
from .pdf_utils import PdfError, extract_text
from .schemas import (
    JobCreate, JobData, JobOut, MatchOut, MatchRequest, ResumeData, ResumeOut, Token, UserCreate, UserOut,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="AI Resume–JD Matcher", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- helpers ----------

def _resume_out(r: Resume) -> ResumeOut:
    return ResumeOut(id=r.id, filename=r.filename, data=ResumeData(**r.data), parser=r.parser)


def _job_out(j: Job) -> JobOut:
    return JobOut(id=j.id, title=j.title, description=j.description, data=JobData(**j.data), parser=j.parser)


def _match_out(m: Match) -> MatchOut:
    return MatchOut(id=m.id, resume_id=m.resume_id, job_id=m.job_id, **m.result)


def _owned(session: Session, model, row_id: int, user: User, name: str):
    """Fetch a row that belongs to the user. Other users' rows look like they don't exist (404)."""
    row = session.get(model, row_id)
    if row is None or row.owner_id != user.id:
        raise HTTPException(404, f"{name} not found")
    return row


@app.get("/health")
def health():
    return {"status": "ok", "gemini_configured": bool(config.GEMINI_API_KEY)}


# ---------- auth ----------

@app.post("/auth/register", response_model=UserOut, status_code=201)
def register(body: UserCreate, session: Session = Depends(get_db)):
    if len(body.password.encode()) > 72:
        raise HTTPException(422, "Password is too long")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "An account with this email already exists")
    return UserOut(id=user.id, email=user.email)


@app.post("/auth/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(get_db)):
    """Standard OAuth2 password form: the email goes in the `username` field."""
    user = session.scalar(select(User).where(User.email == form.username.lower()))
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password", headers={"WWW-Authenticate": "Bearer"})
    return Token(access_token=create_access_token(user.id))


@app.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(id=user.id, email=user.email)


# ---------- resumes ----------

@app.post("/resumes", response_model=ResumeOut, status_code=201)
async def upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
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
    resume = Resume(owner_id=user.id, filename=file.filename, raw_text=text, data=data.model_dump(), parser=parser)
    session.add(resume)
    session.commit()
    return _resume_out(resume)


@app.get("/resumes", response_model=List[ResumeOut])
def list_resumes(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    rows = session.scalars(select(Resume).where(Resume.owner_id == user.id).order_by(Resume.id.desc()))
    return [_resume_out(r) for r in rows]


@app.get("/resumes/{resume_id}", response_model=ResumeOut)
def get_resume(resume_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    return _resume_out(_owned(session, Resume, resume_id, user, "Resume"))


@app.delete("/resumes/{resume_id}", status_code=204)
def delete_resume(resume_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    session.delete(_owned(session, Resume, resume_id, user, "Resume"))
    session.commit()


# ---------- jobs ----------

@app.post("/jobs", response_model=JobOut, status_code=201)
def create_job(body: JobCreate, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    data, parser = llm.parse_job(body.description)
    job = Job(owner_id=user.id, title=body.title, description=body.description, data=data.model_dump(), parser=parser)
    session.add(job)
    session.commit()
    return _job_out(job)


@app.get("/jobs", response_model=List[JobOut])
def list_jobs(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    rows = session.scalars(select(Job).where(Job.owner_id == user.id).order_by(Job.id.desc()))
    return [_job_out(j) for j in rows]


@app.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    session.delete(_owned(session, Job, job_id, user, "Job"))
    session.commit()


# ---------- matching ----------

@app.post("/match", response_model=MatchOut, status_code=201)
def match(req: MatchRequest, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    resume_row = _owned(session, Resume, req.resume_id, user, "Resume")
    job_row = _owned(session, Job, req.job_id, user, "Job")
    resume = ResumeData(**resume_row.data)
    job = JobData(**job_row.data)

    skills = matcher.compare_skills(resume, job, resume_row.raw_text)
    (resume_vec, job_vec), provider = llm.embed([resume_row.raw_text, job_row.description])
    semantic = matcher.semantic_score(matcher.cosine(resume_vec, job_vec), provider)
    suggestions = llm.suggest(job_row.title, resume.skills, skills.missing_required, skills.missing_preferred)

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
    row = Match(resume_id=resume_row.id, job_id=job_row.id, score=result["score"], result=result)
    session.add(row)
    session.commit()
    return _match_out(row)


@app.get("/matches", response_model=List[MatchOut])
def list_matches(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    rows = session.scalars(
        select(Match).join(Resume).where(Resume.owner_id == user.id).order_by(Match.id.desc())
    )
    return [_match_out(m) for m in rows]
