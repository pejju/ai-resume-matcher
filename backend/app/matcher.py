"""Combines skill overlap and embedding similarity into one 0-100 match score."""

import re
from dataclasses import dataclass
from typing import List

import numpy as np

from .schemas import JobData, ResumeData
from .skills import ALIASES

# How much each signal counts toward the final score.
SKILL_WEIGHT = 0.6
SEMANTIC_WEIGHT = 0.4
# Within the skill score, required skills matter more than preferred ones.
REQUIRED_WEIGHT = 0.8
PREFERRED_WEIGHT = 0.2


@dataclass
class SkillComparison:
    matched: List[str]
    missing_required: List[str]
    missing_preferred: List[str]
    score: float  # 0-1


def _has(skill: str, candidate: set) -> bool:
    """True if the candidate has the skill exactly, or a more specific version of it.

    "django rest framework" satisfies "django", and "react native" satisfies "react",
    but "javascript" never satisfies "java" (whole words only).
    "vue|react|angular" means any one of them is enough.
    """
    if "|" in skill:
        return any(_has(option, candidate) for option in skill.split("|"))
    if skill in candidate:
        return True
    return any(c.startswith(skill + " ") for c in candidate)


# Having the skill on the left implies the broader skill on the right.
IMPLIES = {
    "gemini": "llm", "openai": "llm", "claude": "llm",
    "postgresql": "sql", "mysql": "sql", "sqlite": "sql",
    "react native": "react",
    "tailwind css": "css",
    "jwt": "authentication",
}


def _mentioned(skill: str, text: str) -> bool:
    """Whole-word search for a skill (or any of its aliases) in lowercase text."""
    names = [skill] + [alias for alias, canon in ALIASES.items() if canon == skill]
    return any(re.search(r"(?<![a-z0-9+#])" + re.escape(n) + r"(?![a-z0-9+#])", text) for n in names)


def compare_skills(resume: ResumeData, job: JobData, resume_text: str = "") -> SkillComparison:
    """Compare skills. A skill counts if the parser listed it OR it appears word-for-word
    in the resume text (LLMs often skip skills mentioned only inside project bullets)."""
    have = set(resume.skills)
    req = job.required_skills
    pref = job.preferred_skills

    text = resume_text.lower()
    if text:
        options = {o for s in req + pref for o in s.split("|")}
        have |= {o for o in options if o not in have and _mentioned(o, text)}
    have |= {IMPLIES[s] for s in list(have) if s in IMPLIES}
    pref = job.preferred_skills

    matched = [s for s in req + pref if _has(s, have)]
    missing_req = [s for s in req if not _has(s, have)]
    missing_pref = [s for s in pref if not _has(s, have)]

    req_ratio = (len(req) - len(missing_req)) / len(req) if req else 1.0
    pref_ratio = (len(pref) - len(missing_pref)) / len(pref) if pref else 1.0
    score = REQUIRED_WEIGHT * req_ratio + PREFERRED_WEIGHT * pref_ratio
    return SkillComparison(matched, missing_req, missing_pref, score)


def cosine(a: List[float], b: List[float]) -> float:
    va, vb = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    return float(va @ vb / denom) if denom else 0.0


def semantic_score(similarity: float, provider: str) -> float:
    """Map raw cosine similarity to 0-1.

    Gemini embeddings of any two English texts rarely score below ~0.5, so their
    useful range is rescaled; the fallback hashing vectors already spread over 0-1.
    """
    if provider == "gemini":
        low, high = 0.55, 0.85
    else:
        low, high = 0.0, 0.6
    return float(min(1.0, max(0.0, (similarity - low) / (high - low))))


def final_score(skill: float, semantic: float) -> float:
    return round(100 * (SKILL_WEIGHT * skill + SEMANTIC_WEIGHT * semantic), 1)
