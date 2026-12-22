# Interview Ready AI Backend

FastAPI backend for the Interview Ready AI Claude-backed interview preparation workflow.

## Setup

```bash
uv sync
cp .env.example .env
uv run uvicorn app.main:app --reload
```

## Testing

```bash
cd backend
uv run pytest
```

The tests run offline: web fetches and LLM calls are replaced by fakes.

## What It Does

- `POST /api/analysis` runs the pipeline in `app/services/analysis_pipeline.py`: scrape the job posting (or use a job description pasted in `job_text`, for sites that block automated access), parse the resume, research the company, index the context, generate questions, then draft an answer per question. Drafts run concurrently and each is checked by the guardrail heuristics in `app/services/guardrails/`.
- `POST /api/analysis/stream` runs the same pipeline but reports progress while it works. The response is newline-delimited JSON: `progress` events with a percent and a message, then one `result` (the `POST /api/analysis` payload) or `error` event. The frontend uses this endpoint.
- `POST /api/resume/extract` turns an uploaded PDF resume (up to 5 MB) into text, which the frontend puts in the resume box for review before analysis. Scanned PDFs without a text layer are rejected with an explanation, as are PDFs over 30 pages or 50,000 characters. Each PDF is read one at a time in its own process (`app/services/resume_pdf_process.py`), which is stopped after 20 seconds.
- `POST /api/review` and `POST /api/revision` record human review of each answer. An edited answer goes through the guardrail checks again; they are local rules and cost no Claude call.
- `GET /api/report/{session_id}` generates the final report once every answer is approved or edited. The report is saved with the session and rebuilt when a reviewed answer has changed since.
- Signing in is optional (`app/api/routes/auth.py`, `app/api/session_cookie.py`). `GET /api/auth` returns whether signing in is possible (`APP_PASSWORD` is set), whether the request is signed in, and its `usage`. `POST /api/auth/sign-in` takes `{"password": ...}`, compares it in constant time, and if it matches sets an HttpOnly session cookie that lasts 7 days: a PyJWT HS256 token whose key is derived from `SESSION_SECRET` and the password, so changing either signs everyone out. After 5 wrong passwords from one IP in 15 minutes it answers 429. `POST /api/auth/sign-out` clears the cookie.
- Signed-in requests have no limits. Every other request is a guest's, limited per IP address in a rolling 24 hours (`app/core/usage_limit.py`, applied in `app/api/usage.py`): `GUEST_DAILY_ANALYSES` analyses (default 3), and `GUEST_DAILY_REVISIONS` answer revisions and newly generated final reports together (default 30). A route reserves a use just before it calls Claude and gives it back if that work fails, so only successes count and requests sent at once cannot slip past the limit. Past the limit the route answers 429 with a `Retry-After` header and a message saying when to try again. Recent uses are kept in memory and saved to `USAGE_STORE_PATH`, so a restart does not reset them.
- Text inputs have size limits (`app/core/limits.py`): 50,000 characters each for the resume and the job description, 10,000 for an edited answer and 2,000 for revision notes. Longer text gets a 422 saying which field is too long, and any request over 6 MB a 413 (`app/api/input_limits.py`). `frontend/lib/limits.ts` repeats the limits to warn before sending, so change both.
- Sessions are JSON files under `SESSION_STORE_PATH`; the retrieval index is JSON files under `CHROMA_PERSIST_DIR`.

A job page that cannot be read (blocked, missing, or needing a login) stops the analysis before any LLM call, with a message asking for the job description to be pasted instead. Every later pipeline step falls back to a generic result if it fails. Failures are logged, and those the user should know about are returned in `metadata.warnings`.

## Dependencies

Dependencies are managed with [uv](https://docs.astral.sh/uv/). `pyproject.toml` lists the direct dependencies, `uv.lock` pins the exact version of every package, and `.python-version` sets the Python version (3.12). Commit all three.

```bash
uv add <package>        # add a runtime dependency
uv add --dev <package>  # add a test or tooling dependency
uv lock --upgrade       # move to the newest allowed versions, then run the tests
```
