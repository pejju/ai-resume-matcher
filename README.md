# AI Resume–JD Matcher

A full-stack web app that reads a resume (PDF), extracts structured information with an LLM, and scores how well it matches a job description. It shows matched skills, missing skills and specific suggestions for improving the resume. Users sign up and log in, and each user only sees their own data.

**Tech stack:** Python, FastAPI, Pydantic, SQLAlchemy, PostgreSQL, JWT, bcrypt, Google Gemini API (text generation and embeddings), React, Vite, Axios, Docker (for the database), pytest

## Features

- **Authentication:** sign up and log in with email and password. Passwords are hashed with bcrypt, and logging in returns a JWT access token (valid for 60 minutes) that must be sent with every protected request.
- **Per-user data:** resumes, jobs and match results belong to the user who created them. Other users' data is never returned (requests for it get "not found").
- **Resume parsing:** extracts text from the PDF with `pypdf`, then uses Gemini to turn it into structured JSON (name, email, skills, experience, education).
- **Job description analysis:** Gemini separates required skills from preferred skills, and understands alternatives such as "Vue, React or Angular" (any one is enough).
- **Hybrid match score (0–100):**
  - **Skill score (60%):** overlap between the resume's skills and the job's skills. Required skills count for 80% of this, preferred skills for 20%.
  - **Semantic score (40%):** cosine similarity between Gemini embeddings of the full resume and the full job description.
- **AI suggestions:** 3–5 short, honest tips for closing the skill gaps.
- **Skill normalisation:** different spellings map to one name (`React.js` → `react`, `Postgres` → `postgresql`), related skills are implied (`Gemini` → `LLM`), and skills mentioned only inside project descriptions are still counted.
- **Match history:** users, resumes, jobs and results are stored in PostgreSQL.

## Making the LLM output reliable

- Gemini is asked for JSON that follows a fixed schema, and every response is validated with Pydantic. Invalid responses are retried.
- **Model fallback:** if the main model is overloaded, rate-limited, retired or too slow (30-second timeout), the next model in the list is tried, and the failing model is skipped for 5 minutes.
- **Offline fallback:** if no API key is set or every model fails, a keyword-based parser and simple hashing embeddings are used, so the app still works (with lower accuracy). The UI shows which method was used.

## Project structure

```
docker-compose.yml   local PostgreSQL database
backend/
  app/
    main.py          API endpoints (FastAPI)
    auth.py          password hashing, JWT creation and checking, current-user dependency
    db.py            database models and sessions (SQLAlchemy)
    llm.py           Gemini calls: resume/JD parsing, embeddings, suggestions, fallbacks
    matcher.py       skill comparison, cosine similarity, final score
    skills.py        skill aliases and normalisation
    pdf_utils.py     PDF text extraction
    schemas.py       request/response models (Pydantic)
    config.py        settings loaded from .env
  tests/             pytest tests for auth, the API and the matching logic
frontend/
  src/
    App.jsx          upload form and results view
    AuthForm.jsx     log in / sign up form
    api.js           API calls (Axios), attaches the JWT to requests
```

## Database tables

| Table | Main columns |
|---|---|
| `users` | id, email (unique), password_hash, created_at |
| `resumes` | id, owner_id → users, filename, raw_text, data (JSON), parser, created_at |
| `jobs` | id, owner_id → users, title, description, data (JSON), parser, created_at |
| `matches` | id, resume_id → resumes, job_id → jobs, score, result (JSON), created_at |

Deleting a resume or job also deletes its match results.

## API endpoints

All endpoints except `/health`, `/auth/register` and `/auth/login` need the header `Authorization: Bearer <token>`.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Server status and whether Gemini is configured |
| POST | `/auth/register` | Create an account from `{email, password}` (password at least 8 characters) |
| POST | `/auth/login` | Log in (form fields `username` = email, `password`) and get a JWT |
| GET | `/auth/me` | The logged-in user |
| POST | `/resumes` | Upload a PDF resume (form field `file`) and get the parsed data |
| GET | `/resumes` | List your resumes |
| GET | `/resumes/{id}` | Get one of your resumes |
| DELETE | `/resumes/{id}` | Delete a resume and its match results |
| POST | `/jobs` | Create a job from `{title, description}` and get the extracted requirements |
| GET | `/jobs` | List your jobs |
| DELETE | `/jobs/{id}` | Delete a job |
| POST | `/match` | Match `{resume_id, job_id}` and get the score, skills and suggestions |
| GET | `/matches` | List your past match results |

Interactive API docs are at `http://localhost:8000/docs` while the backend is running. Use the **Authorize** button there to log in and try the protected endpoints.

## Running locally

**Requirements:** Python 3.10+, Node.js 18+, Docker Desktop, and a free Gemini API key from https://aistudio.google.com/apikey

**1. Database**

```bash
docker compose up -d
```

This starts PostgreSQL on port 5432 (user, password and database are all `resume_matcher`, matching `.env.example`).

**2. Backend**

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Open `.env`, paste your Gemini key after `GEMINI_API_KEY=`, and set `JWT_SECRET` to a long random string. You can generate one with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Then start the server (the tables are created automatically on first start):

```bash
uvicorn app.main:app --reload --port 8000
```

**3. Frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, create an account, upload a resume PDF, paste a job description and click **Match**.

**4. Tests**

```bash
cd backend
pytest
```

The tests use a temporary SQLite database, so they don't need PostgreSQL running.

## Configuration (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | (empty) | Your Gemini API key. Without it the app runs in offline mode |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Main model for parsing and suggestions |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash,gemini-3.8-flash` | Models tried in order if the main one fails |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding model |
| `GEMINI_TIMEOUT_MS` | `30000` | Time limit per Gemini call |
| `DATABASE_URL` | `postgresql+psycopg://resume_matcher:resume_matcher@localhost:5432/resume_matcher` | Database connection |
| `JWT_SECRET` | (empty) | Secret used to sign tokens. If empty, a temporary one is used and everyone is logged out on restart |
| `JWT_EXPIRE_MINUTES` | `60` | How long a login token lasts |

## Challenges and what I learned

- **Alternatives in job descriptions:** plain keyword matching treated "Vue, React or Angular" as three separate requirements. I changed the prompt so Gemini returns alternatives as one "any of" entry, and updated the matcher to accept any one of them.
- **LLMs miss details:** Gemini sometimes left out skills that appear only in project descriptions (such as REST APIs or JWT authentication), so the matcher also searches the resume text directly.
- **Model availability:** the model I first used was retired, and newer models were often overloaded. I added a fallback list of models, a timeout, and temporary skipping of failing models.
- **Embedding scores sit in a narrow range:** cosine similarity between Gemini embeddings is usually between about 0.55 and 0.85, so it is rescaled to 0–100 before scoring.
- **Keeping users' data separate:** every query filters by the logged-in user, and requests for another user's resume return 404 instead of 403 so they don't reveal that it exists.
- **bcrypt's 72-byte limit:** bcrypt ignores anything after 72 bytes of a password, so longer passwords are rejected instead of being silently cut off.

## Possible improvements

- Ranking many resumes against one job description
- Storing embeddings in PostgreSQL with pgvector for faster search
- Refresh tokens and password reset
- Database migrations with Alembic
- Running the whole app (not just the database) in Docker, and deploying it
