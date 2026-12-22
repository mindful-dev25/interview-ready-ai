# Interview Ready AI

Interview Ready AI is a Claude-backed, agentic RAG application for interview preparation. You give it your resume and a job posting. It writes interview questions for that role and drafts an answer to each one from your own experience, citing the evidence it used. You review every answer, and the approved answers become a final prep report.

## How to Use

The whole app is one page. You work down it from top to bottom:

1. [Open the app as a guest, or sign in](#1-open-the-app-as-a-guest-or-sign-in)
2. [Add your resume](#2-add-your-resume)
3. [Add the job posting](#3-add-the-job-posting)
4. [Run the analysis](#4-run-the-analysis)
5. [Read the drafted answers and their evidence](#5-read-the-drafted-answers-and-their-evidence)
6. [Review each answer](#6-review-each-answer)
7. [Generate the final report](#7-generate-the-final-report)

The screenshots use a made-up resume (Jordan Rivera, a backend engineer) and a made-up job posting (Staff Backend Engineer at Tidewater Logistics).

### 1. Open the app as a guest, or sign in

![The app as a guest: the Guest badge and Sign in button at the top right, and the analyses left today next to Analyze](docs/screenshots/01-home-guest.png)

You don't need an account. Anyone who opens the app can use it straight away as a **guest**:

- The **Guest** badge and the **Sign in** button at the top right show that you are not signed in.
- Next to **Analyze** you see how many analyses you have left today, for example "3 of 3 analyses left today". The dots empty as you use them.
- Guests get 3 analyses a day and 30 answer revisions and final reports a day, counted per IP address over a rolling 24 hours. Only successful runs count: an analysis that stops because the job page could not be read is given back. The server owner can change the limits (see [Sign-in and daily limits](#sign-in-and-daily-limits)).

![The sign-in dialog](docs/screenshots/02-sign-in.png)

If you know the app password, click **Sign in** at the top right, or **Sign in for unlimited use** next to **Analyze**. Enter the password and press **Sign in** (or Enter):

- Signed in, the usage note changes to **Unlimited analyses** and the top right shows **Sign out**. Nothing on the page is lost when you sign in.
- You stay signed in on this browser for 7 days, or until you click **Sign out**.
- A wrong password shows "That password is not right." After 5 wrong passwords, sign-in is blocked for 15 minutes.
- Close the dialog with **×**, Escape, or a click outside it to carry on as a guest.

If the server has no app password set, there is no **Sign in** button and everyone uses the app as a guest.

When a guest has used all of today's analyses, **Analyze** is disabled, and the page says when the next one becomes available (each use frees up 24 hours after it was made):

![A guest with no analyses left today: Analyze is disabled and the next free time is shown](docs/screenshots/16-limit-reached.png)

### 2. Add your resume

In the **Resume** card, do one of these:

- Click **Upload resume (PDF or text)** and pick your resume. PDFs up to 5 MB, plain text (`.txt`) and Markdown (`.md`) files work. The file name appears next to the button, and the text read from the file appears in the box below, so you can check it and fix anything that came out wrong. The resume and the job description can each be up to 50,000 characters; the page says so if one is too long.
- Or paste your resume text straight into the **Or paste the resume text** box.

Scanned PDFs, which are images with no text in them, can't be read: the card says so, and you can paste the text instead. The resume is optional, but without it the answers can't draw on your experience.

### 3. Add the job posting

In the **Job posting** card, do one of these:

- Paste the posting's URL, for example `https://company.com/careers/software-engineer`. The app fetches the page and reads the job from it.
- Or paste the job description itself into **Or paste the job description**. Use this for sites that block automated access or need a login, such as LinkedIn. When both are filled in, the pasted description is used and the URL is not fetched.

![The resume read from an uploaded PDF and the job description pasted in, ready to analyze](docs/screenshots/03-inputs.png)

### 4. Run the analysis

Click **Analyze**. The button changes to **Analyzing...**, and the progress bar below shows each step as it runs:

1. **Resume**: reads your resume and pulls out your experience and skills.
2. **Job**: reads the job posting (fetching the URL if you gave one).
3. **Research**: pulls company details, values and the role's focus out of the posting.
4. **Draft**: writes the questions, then drafts an answer to each one. The line under the bar counts them, for example "Drafting answers (6 of 10 done)".
5. **Review** and 6. **Report** light up later, as you review the answers and make the report.

![The analysis in progress, drafting answers](docs/screenshots/04-progress.png)

An analysis usually takes a few minutes. Keep the page open while it runs: the results live on this page, so reloading or closing it loses them.

- If the job page can't be read (blocked, missing, or behind a login), the analysis stops right away with a red message asking you to paste the job description instead. This doesn't use up a guest analysis.
- If a later step only partly works, for example the posting is too short to tell much about the role, the analysis still finishes and a yellow note above the answers says what was affected.

You get 10 questions: two standard openers ("Tell me about yourself", "Why are you interested in this role?"), seven questions tailored to your resume and this job, and "What questions do you have for us?" to close.

### 5. Read the drafted answers and their evidence

When the analysis finishes, the answers appear below the progress bar, one card per question. The **Review summary** and **Evidence** panels sit beside them and stay in view as you scroll.

![The drafted answers, with the review summary and evidence list beside them](docs/screenshots/05-answers.png)

Each card shows:

- **Question N** and the question itself.
- **Your answer**: a first-person answer in plain English, built from your resume and the job posting.
- Numbered badges in the answer: **citations** to the text the sentence is based on.
- A status badge: **Needs review** until you approve or edit the answer. **Guardrails passed** means the automatic checks found no claim the evidence doesn't back up.

**Check a citation.** Click a numbered badge to open the resume or job text it points to, right under the answer. Click the badge again, or **Close**, to hide it.

![A citation opened under an answer, showing the resume text it comes from](docs/screenshots/06-citation.png)

**Read the guardrail notes.** When the checks flag something, for example a claim the evidence doesn't support or an answer that reads as generic, the card shows a yellow **N guardrail notes** line instead of **Guardrails passed**. Click it to see each note, then fix the answer with **Request revision** or **Edit**. Your edited text is checked again right away.

![An answer with its guardrail notes opened](docs/screenshots/07-guardrail-notes.png)

**Browse all the evidence.** The **Evidence** panel lists every piece of evidence the answers cite, numbered to match the badges. Each item names its source (your resume or the job posting) and, under the quote, which keywords of the question it matched. Long quotes start collapsed: click **Show more** to read all of it.

![The evidence panel](docs/screenshots/12-evidence.png)

### 6. Review each answer

Every answer needs your decision before the report can be made. The buttons at the bottom of each card are:

- **Approve**: keep the answer as it is. The badge turns to **Approved**.
- **Request revision**: have Claude rewrite the answer following your instructions (see below).
- **Edit**: change the answer yourself (see below).

**Request a revision.** Click **Request revision**, describe what should change, for example "Add a specific metric" or "Make it more concise", and click **Submit revision**. **Cancel revision** closes the box without changing anything.

![Asking for a revision with a note](docs/screenshots/08-request-revision.png)

The button shows **Revising...** for a few seconds, then the card shows the rewritten answer with the status **Needs review**, so you can check the new version before approving it. Each revision uses one of a guest's daily revisions.

![The revised answer, waiting for review](docs/screenshots/09-revised-answer.png)

**Edit an answer yourself.** Click **Edit**. The browser opens a box with the current answer: change the text and click **OK** (**Cancel** keeps the answer as it was). The answer is saved as your final version and marked **Edited**, which counts as reviewed.

![An answer edited by hand, marked Edited](docs/screenshots/10-edited-answer.png)

**Track your progress.** The **Review summary** counts the answers by status: **Pending**, **Approved**, **Edited** and **Needs revision**.

![The review summary partway through, with Approve all](docs/screenshots/11-review-summary.png)

**Approve the rest at once.** **Approve all (N)** approves every answer still waiting for review. Answers you edited keep your edits. Once every answer is approved or edited, the button goes away and **Generate final report** can be clicked.

![Every answer approved or edited, ready for the report](docs/screenshots/13-all-approved.png)

### 7. Generate the final report

Click **Generate final report** in the review summary. It shows **Generating report...** while Claude writes it, then the **Final Report** appears full width below the answers and the page scrolls to it.

![The top of the final report](docs/screenshots/14-final-report.png)

The report is titled with the role and company, and has these sections:

1. **Role & Company Overview**: what the company does and what the role is responsible for.
2. **Candidate Background**: your experience, as it relates to this role.
3. **Interview Questions & Answers**: every question with your approved or edited answer, word for word, not summarized.
4. **Fit Against Key Requirements**: how your experience lines up with what the posting asks for.
5. **Unresolved Risks & Gaps**: weak spots to prepare for, such as claims the evidence doesn't back up or skills the job wants that your resume doesn't show.
6. **Coaching Tips**: how to deliver your answers in the interview.
7. **Questions to Ask the Interviewer**: questions to close the interview with.

![Further down the report: risks and gaps, coaching tips, and questions to ask](docs/screenshots/15-final-report-tips.png)

To save the report, select it and copy it into a document, or print the page. If you change an answer after making the report, the report is hidden. Once every answer is approved or edited again, **Generate final report** builds a new one from the updated answers. Opening a report that is already up to date doesn't call Claude again.

To prepare for another job, change the job posting (and the resume, if you like) and click **Analyze** again. The new analysis replaces the answers on the page.

## Tech Stack

- Backend: Python, FastAPI
- Orchestration: an async analysis pipeline (scrape, parse, research, index, generate, draft, check)
- LLM provider: Claude via the Anthropic Python SDK
- Retrieval: local keyword index stored as JSON files
- Frontend: Next.js, React, TypeScript
- Styling: Tailwind CSS, with lucide-react icons
- Report rendering: react-markdown

## Project Structure

```text
backend/   FastAPI API, analysis pipeline, RAG and guardrail services, and storage adapters
frontend/  Next.js app shell and interview-prep UI components
docs/      README screenshots
Dockerfile, start.sh   One-container image for deployment (see Deployment)
```

See [backend/README.md](backend/README.md) for the API endpoints and [frontend/README.md](frontend/README.md) for the UI code layout.

## Local Setup

### Backend

```bash
cd backend
uv sync
cp .env.example .env
uv run uvicorn app.main:app --reload
```

Dependencies are managed with [uv](https://docs.astral.sh/uv/). `uv sync` creates `backend/.venv` with the Python version in `.python-version` and the exact package versions in `uv.lock`.

The backend runs at `http://localhost:8000` by default.

Set `ANTHROPIC_API_KEY` in `backend/.env` before using LLM generation. Create the key in the Claude Console; a claude.ai subscription does not include API access. `CLAUDE_MODEL` selects the model for the final report and answer revisions and defaults to `claude-opus-5-5`. The analysis uses faster models: `CLAUDE_DRAFTING_MODEL` (default `claude-sonnet-5-5`) writes the questions and drafts the answers, and `CLAUDE_EXTRACTION_MODEL` (default `claude-haiku-5-5`) reads the job posting, resume and company details.

Note: Retrieval and session persistence are local, file-based services. LLM generation uses the Claude API.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

The frontend runs at `http://localhost:3000` by default. It calls the API at `NEXT_PUBLIC_API_BASE_URL` (`http://localhost:8000/api` by default), and the backend only accepts requests from the origins in `ALLOWED_ORIGINS`, so update that if you run the frontend on another port.

### Sign-in and daily limits

Signing in is optional. Anyone who opens the app can use it as a **guest**, with a daily limit. Whoever knows the owner password (`APP_PASSWORD` in `backend/.env`) can click **Sign in** at the top right and gets unlimited use.

| | Analyses | Answer revisions and final reports |
| --- | --- | --- |
| Guest | `GUEST_DAILY_ANALYSES` per IP address per rolling 24 hours (default 3) | `GUEST_DAILY_REVISIONS` together (default 30) |
| Signed in | No limit | No limit |

- Guests see how many analyses they have left next to **Analyze**, with a **Sign in for unlimited use** link. Once they are used up, **Analyze** is disabled and the page says when the next one frees up: each use frees up exactly 24 hours after it was made.
- Only uses that succeed count. An analysis that stops because the job page cannot be read, or a revision that fails, is given back. Approving and editing answers, and opening a report that was already made, never count.
- Set a limit to `0` to keep guests from doing that at all, so the password is needed (the behaviour of earlier versions, where the password was required).
- Recent uses are saved in `USAGE_STORE_PATH` (`./usage.json` by default), so a restart does not hand guests a fresh allowance.
- With `APP_PASSWORD` empty, nobody can sign in and everyone is a guest, locally too. For unlimited local use, set a password and sign in, or raise the limits.

Everyone signs in with the one password. The backend checks it and sets its own session cookie (HttpOnly, valid for 7 days), so the browser never stores the password. Changing `APP_PASSWORD` signs everyone out. Set `SESSION_SECRET` to a random string of at least 32 characters, for example the output of `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Without it, everyone has to sign in again after each restart or deploy.

After 5 wrong passwords from one IP address, sign-in is refused for 15 minutes. Still, pick a long password: it unlocks unlimited use of your Claude credits.

The frontend needs no setting of its own: it asks the backend whether signing in is possible, and what this browser has left today, when the page loads.

### Tests

```bash
cd backend
uv run pytest
```

The tests run offline: web fetches and Claude calls are replaced by fakes. For the frontend, `npx tsc --noEmit` type-checks the code.

## Deployment

### One container

The repository includes a `Dockerfile` that builds both halves into one image. Inside the container, Next.js serves the site on port 10000 and forwards every `/api` request to FastAPI, which listens only inside the container. The browser sees a single site, so there is no CORS setup and no API URL to configure. Sessions, the retrieval index and guests' daily usage are written to `/data`, so mount a persistent volume there.

To try the image locally: `docker build -t interview-ready-ai .` then `docker run -p 10000:10000 -e ANTHROPIC_API_KEY=... -v irai-data:/data interview-ready-ai`, and open `http://localhost:10000`.

### Northflank (free)

Northflank's free Sandbox runs the image with a persistent volume and keeps it running (no sleeping). It is meant for demos and testing rather than production. Northflank may ask for a card to verify your account; the Sandbox itself is free. Button names below may differ slightly in the dashboard.

1. Push the repository to GitHub, and sign up at [northflank.com](https://northflank.com) (signing up with GitHub links your repositories in one step).
2. Create a project. The free Sandbox allows 2 projects and 2 services.
3. In the project, choose **Create new > Service**, then **Combined service** (it builds and deploys from a repository).
   - **Repository:** this repository, branch `main`.
   - **Build type:** Dockerfile, with Dockerfile path `/Dockerfile` and build context `/`.
   - **Compute plan:** the largest the Sandbox offers, at least 0.2 vCPU and 512 MB (Node and Python run side by side).
   - **Ports:** Northflank reads port 10000 from the Dockerfile. Check that it is set to HTTP and **Public**.
4. Before the first deploy finishes, open the service's **Environment** page and add the runtime variables `ANTHROPIC_API_KEY`, `APP_PASSWORD` and `SESSION_SECRET` (see [Sign-in and daily limits](#sign-in-and-daily-limits)). Anyone who finds the URL can use the app as a guest, within the daily limits; `APP_PASSWORD` is what lets you sign in for unlimited use. To change the limits, add `GUEST_DAILY_ANALYSES` and `GUEST_DAILY_REVISIONS` too.
5. On the **Volumes** page, add a volume (Single Read/Write, the smallest size) with container mount path `/data`. Without it, sessions and guests' daily usage are lost on every restart and deploy. A volume can only grow later, never shrink.
6. On the **Health checks** page, add a readiness check: HTTP, path `/api/health`, port 10000.
7. Open the public URL (it ends in `.code.run`) from the service's header once the deploy is running.

New commits on `main` rebuild and redeploy automatically while CI is turned on for the service. Change `APP_PASSWORD` or `SESSION_SECRET` on the **Environment** page; the service restarts with the new value. Changing either signs everyone out. `GOOGLE_CLIENT_ID` from earlier versions is no longer used, so you can delete it.

### Separate frontend and backend

The two halves can also be deployed on their own hosts:

- **Backend:** any host that runs a long-lived Python process. An analysis can stream for a few minutes, so avoid serverless functions with short time limits. Sessions, the retrieval index and guests' daily usage are files, so attach a persistent disk and point `SESSION_STORE_PATH`, `CHROMA_PERSIST_DIR` and `USAGE_STORE_PATH` at it; without one, sessions and guests' daily usage are lost on every restart. Install with `uv sync --frozen` and start with `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **Frontend:** any host that runs `npm run build` then `npm start`. Have the browser call the backend directly as below, rather than forwarding `/api` through the frontend host, whose proxy may cut off a long analysis.

| Where | Setting | Value |
| --- | --- | --- |
| Backend | `ANTHROPIC_API_KEY` | Your Claude API key |
| Backend | `ALLOWED_ORIGINS` | The frontend's URL, for example `https://interview-ready.example.com` |
| Backend | `APP_PASSWORD` | The owner password, for unlimited use. Optional: empty means nobody can sign in and everyone is a guest |
| Backend | `GUEST_DAILY_ANALYSES`, `GUEST_DAILY_REVISIONS` | Guests' daily limits (defaults 3 and 30). `0` means guests need the password |
| Backend | `SESSION_SECRET` | A random string of at least 32 characters that signs the session cookie |
| Frontend | `NEXT_PUBLIC_API_BASE_URL` | The backend's URL plus `/api`. It is built into the page, so rebuild the frontend after changing it |

Set these in the host's environment settings rather than committing a `.env` file.

With an app password, the browser sends the session cookie to the backend only when both halves are on the same site, for example `app.example.com` and `api.example.com`. On unrelated domains the cookie is not sent, so even after signing in every call counts as a guest's; use the one-container image there instead.
