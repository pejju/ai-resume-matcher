from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    # bcrypt only uses the first 72 bytes of a password, so longer ones are rejected.
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    id: int
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ResumeData(BaseModel):
    """Structured data extracted from a resume (by Gemini or the fallback parser)."""

    name: Optional[str] = None
    email: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    experience_years: float = 0
    education: List[str] = Field(default_factory=list)
    summary: Optional[str] = None


class JobData(BaseModel):
    """Structured requirements extracted from a job description."""

    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    min_experience_years: float = 0


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=20, max_length=20000)


class MatchRequest(BaseModel):
    resume_id: int
    job_id: int


class ResumeOut(BaseModel):
    id: int
    filename: str
    data: ResumeData
    parser: str  # "gemini" or "fallback"


class JobOut(BaseModel):
    id: int
    title: str
    description: str
    data: JobData
    parser: str


class MatchOut(BaseModel):
    id: int
    resume_id: int
    job_id: int
    score: float  # 0-100
    skill_score: float  # 0-100
    semantic_score: float  # 0-100
    matched_skills: List[str]
    missing_required: List[str]
    missing_preferred: List[str]
    suggestions: List[str]
    embedding_provider: str
