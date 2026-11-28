"""Skill vocabulary and normalisation, shared by the matcher and the fallback parser."""

import re
from typing import Iterable, List, Set

# Different spellings of the same skill map to one canonical name.
ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "reactjs": "react",
    "react.js": "react",
    "react js": "react",
    "node": "node.js",
    "nodejs": "node.js",
    "node js": "node.js",
    "express": "express.js",
    "expressjs": "express.js",
    "postgres": "postgresql",
    "mongo": "mongodb",
    "drf": "django rest framework",
    "k8s": "kubernetes",
    "html5": "html",
    "css3": "css",
    "golang": "go",
    "ml": "machine learning",
    "llms": "llm",
    "large language models": "llm",
    "rest": "rest api",
    "rest apis": "rest api",
    "restful api": "rest api",
    "restful apis": "rest api",
    "gen ai": "generative ai",
    "genai": "generative ai",
    "vue.js": "vue",
    "vuejs": "vue",
    "angularjs": "angular",
    "ci/cd": "ci/cd",
    "amazon web services": "aws",
    "gemini ai": "gemini",
    "gemini api": "gemini",
    "google gemini": "gemini",
    "openai api": "openai",
    "llm api": "llm",
    "llm apis": "llm",
    "llm integration": "llm",
    "relational database": "sql",
    "relational databases": "sql",
    "rdbms": "sql",
}

# Used by the fallback parser to spot skills in plain text.
KNOWN_SKILLS = {
    "python", "javascript", "typescript", "java", "c", "c++", "c#", "go", "sql",
    "html", "css", "tailwind css", "react", "react native", "vue", "angular", "next.js",
    "node.js", "express.js", "django", "django rest framework", "flask", "fastapi",
    "mongodb", "postgresql", "mysql", "sqlite", "redis", "supabase", "firebase",
    "rabbitmq", "celery", "docker", "kubernetes", "aws", "azure", "gcp", "ci/cd",
    "git", "github", "jwt", "oauth2", "keycloak", "rest api", "graphql",
    "llm", "openai", "gemini", "claude", "rag", "embeddings", "vector search",
    "ai agents", "prompt engineering", "machine learning", "generative ai",
    "pandas", "numpy", "data structures", "algorithms", "pytest", "automated testing",
}


def normalize(skill: str) -> str:
    """Canonical lowercase name. "a|b" (any one of a or b) normalises each option."""
    if "|" in skill:
        parts = [normalize(p) for p in skill.split("|") if p.strip()]
        return "|".join(dict.fromkeys(parts))  # de-duplicate, keep order
    s = re.sub(r"\s+", " ", skill.strip().lower())
    return ALIASES.get(s, s)


def normalize_all(skills: Iterable[str]) -> List[str]:
    """Normalise and de-duplicate, keeping the original order."""
    seen: Set[str] = set()
    out: List[str] = []
    for skill in skills:
        n = normalize(skill)
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def find_skills_in_text(text: str) -> List[str]:
    """Simple keyword search for known skills and aliases in free text."""
    lowered = " " + re.sub(r"\s+", " ", text.lower()) + " "
    found = []
    for term in list(KNOWN_SKILLS) + list(ALIASES):
        # Word-ish boundaries that still allow symbols like c++, node.js, ci/cd.
        pattern = r"(?<![a-z0-9+#])" + re.escape(term) + r"(?![a-z0-9+#])"
        if re.search(pattern, lowered):
            found.append(term)
    # Single-letter "c" is too noisy in free text; keep it only if written as a language list item.
    if "c" in found and not re.search(r"(?<![a-z])c(?=\s*[,|/])", lowered):
        found.remove("c")
    return sorted(normalize_all(found))
