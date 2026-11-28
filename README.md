# AI Resume–JD Matcher

A full-stack web app that reads a resume (PDF), extracts structured information with an LLM, and scores how well it matches a job description. It shows matched skills, missing skills and specific suggestions for improving the resume.

**Tech stack:** Python, FastAPI, Pydantic, Google Gemini API (text generation and embeddings), SQLite, React, Vite, Axios, pytest

## Features

- **Resume parsing:** extracts text from the PDF with `pypdf`, then uses Gemini to turn it into structured JSON (name, email, skills, experience, education).
- **Job description analysis:** Gemini separates required skills from preferred skills, and understands alternatives such as "Vue, React or Angular" (any one is enough).
- **Hybrid match score (0–100):**
  - **Skill score (60%):** overlap between the resume's skills and the job's skills. Required skills count for 80% of this, preferred skills for 20%.
  - **Semantic score (40%):** cosine similarity between Gemini embeddings of the full resume and the full job description.
- **AI suggestions:** 3–5 short, honest tips for closing the skill gaps.
- **Skill normalisation:** different spellings map to one name (`React.js` → `react`, `Postgres` → `postgresql`), related skills are implied (`Gemini` → `LLM`), and skills mentioned only inside project descriptions are still counted.
- **Match history:** resumes, jobs and results are stored in SQLite.

## Making the LLM output reliable

- Gemini is asked for JSON that follows a fixed schema, and every response is validated with Pydantic. Invalid responses are retried.
- **Model fallback:** if the main model is overloaded, rate-limited, retired or too slow (30-second timeout), the next model in the list is tried, and the failing model is skipped for 5 minutes.
- **Offline fallback:** if no API key is set or every model fails, a keyword-based parser and simple hashing embeddings are used, so the app still works (with lower accuracy). The UI shows which method was used.

## Project structure

```
backend/
  app/
    main.py        API endpoints (FastAPI)
    llm.py         Gemini calls: resume/JD parsing, embeddings, suggestions, fallbacks
    matcher.py     skill comparison, cosine similarity, final score
    skills.py      skill aliases and normalisation
    pdf_utils.py   PDF text extraction
    db.py          SQLite storage
    schemas.py     Pydantic models
    config.py      settings loaded from .env
  tests/           pytest tests for the API and matching logic
frontend/
  src/
    App.jsx        upload form and results view
    api.js         API calls (Axios)
```

## API endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Server status and whether Gemini is configured |
| POST | `/resumes` | Upload a PDF resume (form field `file`) and get the parsed data |
| GET | `/resumes` | List all resumes |
| GET | `/resumes/{id}` | Get one resume |
| DELETE | `/resumes/{id}` | Delete a resume and its match results |
| POST | `/jobs` | Create a job from `{title, description}` and get the extracted requirements |
| GET | `/jobs` | List all jobs |
| DELETE | `/jobs/{id}` | Delete a job |
| POST | `/match` | Match `{resume_id, job_id}` and get the score, skills and suggestions |
| GET | `/matches` | List past match results |

Interactive API docs are available at `http://localhost:8000/docs` while the backend is running.

## Running locally

**Requirements:** Python 3.10+, Node.js 18+, and a free Gemini API key from https://aistudio.google.com/apikey

**1. Backend**

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Open `.env`, paste your key after `GEMINI_API_KEY=`, then start the server:

```bash
uvicorn app.main:app --reload --port 8000
```

**2. Frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, upload a resume PDF, paste a job description and click **Match**.

**3. Tests**

```bash
cd backend
pytest
```

## Configuration (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | (empty) | Your Gemini API key. Without it the app runs in offline mode |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Main model for parsing and suggestions |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash,gemini-3.8-flash` | Models tried in order if the main one fails |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding model |
| `GEMINI_TIMEOUT_MS` | `30000` | Time limit per Gemini call |
| `DB_PATH` | `resume_matcher.db` | SQLite database file |

## Challenges and what I learned

- **Alternatives in job descriptions:** plain keyword matching treated "Vue, React or Angular" as three separate requirements. I changed the prompt so Gemini returns alternatives as one "any of" entry, and updated the matcher to accept any one of them.
- **LLMs miss details:** Gemini sometimes left out skills that appear only in project descriptions (such as REST APIs or JWT authentication), so the matcher also searches the resume text directly.
- **Model availability:** the model I first used was retired, and newer models were often overloaded. I added a fallback list of models, a timeout, and temporary skipping of failing models.
- **Embedding scores sit in a narrow range:** cosine similarity between Gemini embeddings is usually between about 0.55 and 0.85, so it is rescaled to 0–100 before scoring.

## Possible improvements

- User accounts with JWT authentication
- Ranking many resumes against one job description
- PostgreSQL with pgvector for storing and searching embeddings
- Docker setup and deployment
