"""Gemini integration: structured extraction, embeddings and suggestions.

Every function falls back to a simple local method when no API key is set or the
API call fails, so the app keeps working (with lower quality) offline. The second
value returned by each function says which path was used: "gemini" or "fallback".
"""

import hashlib
import logging
import math
import re
import time
from typing import List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel, ValidationError

from . import config
from .schemas import JobData, ResumeData
from .skills import find_skills_in_text, normalize_all

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
MAX_PROMPT_CHARS = 15000

_client_instance = None

# A model that just failed (overloaded, timed out) is skipped for a while so every
# request doesn't wait on it again.
SKIP_SECONDS = 300
_skip_until: dict = {}


def _client():
    """Return a cached Gemini client, or None if no key is configured."""
    global _client_instance
    if not config.GEMINI_API_KEY:
        return None
    if _client_instance is None:
        from google import genai
        from google.genai import types

        # Fail fast (instead of hanging) when a model is slow, so the next model can be tried.
        _client_instance = genai.Client(
            api_key=config.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=config.GEMINI_TIMEOUT_MS),
        )
    return _client_instance


def _generate_json(prompt: str, model_cls: Type[T], retries: int = 2) -> Optional[T]:
    """Ask Gemini for JSON matching model_cls and validate it.

    Bad JSON is retried on the same model. If a model is unavailable (overloaded,
    rate-limited, retired) the next model in GEMINI_FALLBACK_MODELS is tried.
    Returns None if every model fails, so the caller can use its offline fallback.
    """
    client = _client()
    if client is None:
        return None
    from google.genai import errors, types

    gen_config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=model_cls,
        temperature=0,
    )
    for model in [config.GEMINI_MODEL] + config.GEMINI_FALLBACK_MODELS:
        if time.time() < _skip_until.get(model, 0):
            continue  # failed recently; don't wait on it again
        for attempt in range(1, retries + 1):
            try:
                response = client.models.generate_content(model=model, contents=prompt, config=gen_config)
                return model_cls.model_validate_json(response.text)
            except ValidationError as exc:
                log.warning("%s returned invalid JSON (attempt %d): %s", model, attempt, exc)
            except errors.APIError as exc:
                log.warning("%s unavailable (%s), skipping it for %ds", model, exc.code, SKIP_SECONDS)
                _skip_until[model] = time.time() + SKIP_SECONDS
                break  # no point retrying the same model
            except Exception as exc:  # timeouts, network errors
                log.warning("%s call failed (%s), skipping it for %ds", model, type(exc).__name__, SKIP_SECONDS)
                _skip_until[model] = time.time() + SKIP_SECONDS
                break
    return None


# ---------- resume parsing ----------

RESUME_PROMPT = """You are a resume parser. Extract the following from the resume text below.
- name: the candidate's full name
- email: their email address
- skills: technical skills only (languages, frameworks, databases, tools, AI/ML). Use short canonical names, e.g. "React", "Node.js", "PostgreSQL", "Gemini" (not "Gemini AI"). No soft skills. If they used an LLM API (Gemini, OpenAI, Claude...), also include "LLM".
- experience_years: total professional/internship experience in years (0 if none; internships of a few months count as fractions)
- education: degrees with institution, one string each
- summary: a one-sentence neutral summary of the candidate
Only use information present in the text. Do not invent anything.

RESUME:
\"\"\"{text}\"\"\""""


def parse_resume(text: str) -> Tuple[ResumeData, str]:
    result = _generate_json(RESUME_PROMPT.format(text=text[:MAX_PROMPT_CHARS]), ResumeData)
    if result is not None:
        result.skills = normalize_all(result.skills)
        return result, "gemini"
    return _fallback_parse_resume(text), "fallback"


def _fallback_parse_resume(text: str) -> ResumeData:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    years = re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years|yrs)", text, re.I)
    education = [ln for ln in lines if re.search(r"\b(B\.?Tech|BCA|MCA|B\.?E|M\.?Tech|B\.?Sc|M\.?Sc|Bachelor|Master|MBA)\b", ln)]
    return ResumeData(
        name=lines[0][:100] if lines else None,
        email=email.group(0) if email else None,
        skills=find_skills_in_text(text),
        experience_years=max((float(y) for y in years), default=0),
        education=education[:5],
    )


# ---------- job parsing ----------

JOB_PROMPT = """Extract the hiring requirements from this job description.
- required_skills: technical skills listed as required / must-have
- preferred_skills: technical skills listed as preferred / nice-to-have / bonus
- min_experience_years: minimum years of experience required (0 if not stated or a fresher role)
Use short canonical skill names, e.g. "Python", "React", "REST API", "Docker", "LLM", "SQL". No soft skills.
When the text offers alternatives ("Vue, React or Angular", "MongoDB or a relational database"),
output them as ONE entry joined with "|", e.g. "Vue|React|Angular" or "MongoDB|SQL". The candidate needs only one of them.
A requirement like "integrating an LLM API such as OpenAI, Claude or Gemini" is just "LLM".

JOB DESCRIPTION:
\"\"\"{text}\"\"\""""


def parse_job(text: str) -> Tuple[JobData, str]:
    result = _generate_json(JOB_PROMPT.format(text=text[:MAX_PROMPT_CHARS]), JobData)
    if result is not None:
        result.required_skills = normalize_all(result.required_skills)
        result.preferred_skills = [s for s in normalize_all(result.preferred_skills) if s not in result.required_skills]
        return result, "gemini"
    return _fallback_parse_job(text), "fallback"


def _fallback_parse_job(text: str) -> JobData:
    # Split on a "preferred" heading if there is one; everything before it counts as required.
    parts = re.split(r"(?i)preferred|nice to have|good to have|bonus", text, maxsplit=1)
    required = find_skills_in_text(parts[0])
    preferred = find_skills_in_text(parts[1]) if len(parts) > 1 else []
    preferred = [s for s in preferred if s not in required]
    years = re.search(r"(\d+)\+?\s*(?:years|yrs)", text, re.I)
    return JobData(
        required_skills=required,
        preferred_skills=preferred,
        min_experience_years=float(years.group(1)) if years else 0,
    )


# ---------- embeddings ----------

def embed(texts: List[str]) -> Tuple[List[List[float]], str]:
    client = _client()
    if client is not None:
        try:
            result = client.models.embed_content(
                model=config.GEMINI_EMBED_MODEL,
                contents=[t[:MAX_PROMPT_CHARS] for t in texts],
            )
            return [list(e.values) for e in result.embeddings], "gemini"
        except Exception as exc:
            log.warning("Gemini embedding failed, using fallback: %s", exc)
    return [_hash_embed(t) for t in texts], "fallback"


def _hash_embed(text: str, dim: int = 1024) -> List[float]:
    """Bag-of-words + bigram hashing vector. Crude, but keeps cosine similarity meaningful offline."""
    tokens = re.findall(r"[a-z0-9+#.]+", text.lower())
    grams = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]
    vec = [0.0] * dim
    for g in grams:
        idx = int(hashlib.md5(g.encode()).hexdigest(), 16) % dim
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


# ---------- suggestions ----------

class _Suggestions(BaseModel):
    suggestions: List[str]


SUGGEST_PROMPT = """A candidate is applying for this job. Give 3 to 5 short, specific, honest suggestions
(one sentence each) for how they could improve their resume or close skill gaps for this role.
Never suggest claiming skills they don't have.

JOB TITLE: {title}
CANDIDATE SKILLS: {skills}
MISSING REQUIRED SKILLS: {missing_required}
MISSING PREFERRED SKILLS: {missing_preferred}"""


def suggest(title: str, skills: List[str], missing_required: List[str], missing_preferred: List[str]) -> List[str]:
    prompt = SUGGEST_PROMPT.format(
        title=title,
        skills=", ".join(skills) or "none listed",
        missing_required=", ".join(missing_required) or "none",
        missing_preferred=", ".join(missing_preferred) or "none",
    )
    result = _generate_json(prompt, _Suggestions)
    if result is not None and result.suggestions:
        return result.suggestions[:5]

    tips = []
    if missing_required:
        tips.append(f"Build a small project using {', '.join(missing_required[:3])} to cover the required skills you're missing.")
    if missing_preferred:
        tips.append(f"Nice-to-have skills to learn next: {', '.join(missing_preferred[:4])}.")
    tips.append("For each project, state your individual contribution and add a measurable result.")
    tips.append("Mirror the job description's wording for skills you genuinely have so resume filters pick them up.")
    return tips
