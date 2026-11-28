from app.matcher import compare_skills, cosine, final_score, semantic_score
from app.schemas import JobData, ResumeData
from app.skills import find_skills_in_text, normalize_all


def test_normalize_aliases():
    assert normalize_all(["React.js", "reactjs", "NodeJS", "Postgres"]) == ["react", "node.js", "postgresql"]


def test_java_does_not_match_javascript():
    assert find_skills_in_text("I know JavaScript") == ["javascript"]


def test_specific_skill_satisfies_general():
    r = compare_skills(ResumeData(skills=["django rest framework"]), JobData(required_skills=["django"]))
    assert r.matched == ["django"]


def test_specific_llm_implies_llm():
    r = compare_skills(ResumeData(skills=["gemini"]), JobData(required_skills=["llm"]))
    assert r.missing_required == []


def test_alternatives_need_only_one():
    job = JobData(required_skills=normalize_all(["Vue|React.js|Angular", "MongoDB|Relational databases"]))
    assert job.required_skills == ["vue|react|angular", "mongodb|sql"]
    r = compare_skills(ResumeData(skills=["react", "postgresql"]), job)
    assert r.missing_required == []


def test_skill_found_in_resume_text_counts():
    job = JobData(required_skills=["rest api", "authentication", "docker"])
    text = "Integrated REST APIs using Axios. Implemented JWT-based authentication."
    r = compare_skills(ResumeData(skills=[]), job, text)
    assert r.missing_required == ["docker"]


def test_skill_score_weights_required_more():
    job = JobData(required_skills=["python", "react"], preferred_skills=["docker"])
    only_required = compare_skills(ResumeData(skills=["python", "react"]), job)
    only_preferred = compare_skills(ResumeData(skills=["docker"]), job)
    assert only_required.score > only_preferred.score
    assert only_required.missing_preferred == ["docker"]


def test_cosine_and_scaling():
    assert abs(cosine([1, 0], [1, 0]) - 1) < 1e-9
    assert cosine([1, 0], [0, 1]) == 0
    assert semantic_score(0.4, "gemini") == 0
    assert semantic_score(0.9, "gemini") == 1
    assert final_score(1, 1) == 100
