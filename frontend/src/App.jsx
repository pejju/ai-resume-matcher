import { useEffect, useState } from "react";
import AuthForm from "./AuthForm";
import {
  createJob, errorMessage, getHealth, getMe, getToken, runMatch, setToken, setUnauthorizedHandler, uploadResume,
} from "./api";

function SkillList({ title, skills, kind }) {
  return (
    <div className="skill-group">
      <h4>{title}</h4>
      {skills.length === 0 ? (
        <p className="muted">None</p>
      ) : (
        <div className="chips">
          {skills.map((s) => (
            <span key={s} className={`chip ${kind}`}>{s.split("|").join(" or ")}</span>
          ))}
        </div>
      )}
    </div>
  );
}

function ScoreRing({ value }) {
  const level = value >= 70 ? "good" : value >= 45 ? "ok" : "low";
  return (
    <div className={`ring ${level}`} style={{ "--p": value }}>
      <span>{Math.round(value)}</span>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [health, setHealth] = useState(null);
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [resume, setResume] = useState(null);
  const [result, setResult] = useState(null);

  function loadUser() {
    if (!getToken()) {
      setCheckingAuth(false);
      return;
    }
    getMe()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setCheckingAuth(false));
  }

  function logout() {
    setToken(null);
    setUser(null);
    setResult(null);
    setResume(null);
  }

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth({ status: "down" }));
    setUnauthorizedHandler(() => setUser(null)); // token expired mid-session
    loadUser();
  }, []);

  const canSubmit = file && title.trim() && description.trim().length >= 20 && !loading;

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setResult(null);
    setLoading(true);
    try {
      const [parsedResume, job] = await Promise.all([uploadResume(file), createJob(title, description)]);
      setResume(parsedResume);
      setResult(await runMatch(parsedResume.id, job.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <header>
        <div className="topbar">
          <h1>AI Resume–JD Matcher</h1>
          {user && (
            <div className="user">
              <span className="muted small">{user.email}</span>
              <button type="button" className="secondary" onClick={logout}>Log out</button>
            </div>
          )}
        </div>
        <p className="muted">Upload a resume and paste a job description to see how well they match.</p>
        {health && (
          <p className={`status ${health.status !== "ok" ? "bad" : health.gemini_configured ? "" : "warn"}`}>
            {health.status !== "ok"
              ? "Backend not reachable — is the FastAPI server running on port 8000?"
              : health.gemini_configured
              ? "Gemini connected"
              : "No Gemini key set — using offline fallback (lower accuracy)"}
          </p>
        )}
      </header>

      {checkingAuth ? null : !user ? (
        <AuthForm onLoggedIn={loadUser} />
      ) : (
      <>
      <form className="card" onSubmit={handleSubmit}>
        <label>
          Resume (PDF, max 5 MB)
          <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files[0] || null)} />
        </label>
        <label>
          Job title
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="AI Full Stack Developer" />
        </label>
        <label>
          Job description
          <textarea
            rows={8}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Paste the full job description here..."
          />
        </label>
        <button type="submit" disabled={!canSubmit}>
          {loading ? "Analysing…" : "Match"}
        </button>
        {error && <p className="error">{error}</p>}
      </form>

      {result && resume && (
        <section className="card results">
          <div className="score-row">
            <ScoreRing value={result.score} />
            <div>
              <h2>{resume.data.name || resume.filename}</h2>
              <p className="muted">
                Skill match {result.skill_score}% · Semantic similarity {result.semantic_score}%
              </p>
              <p className="muted small">
                Parsed with {resume.parser} · embeddings via {result.embedding_provider}
              </p>
            </div>
          </div>

          <SkillList title="Matched skills" skills={result.matched_skills} kind="match" />
          <SkillList title="Missing required skills" skills={result.missing_required} kind="missing" />
          <SkillList title="Missing preferred skills" skills={result.missing_preferred} kind="optional" />

          <div>
            <h4>Suggestions</h4>
            <ul>
              {result.suggestions.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </div>
        </section>
      )}
      </>
      )}
    </div>
  );
}
