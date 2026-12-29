
# BriefReady

BriefReady is a single-page web app that turns a vague, pasted client project request into a clear, evidence-linked, editable project brief.

Every **Confirmed** item is verified deterministically in plain Python against the original request text — never trusting raw LLM output or paraphrases.

## Features

- **Strict Evidence Classification**:
  - **Confirmed**: explicitly stated, clear, non-conflicting, and backed by an exact quote verified on word boundaries (allowing whitespace and smart/straight quote differences). Displays the client's own words.
  - **Unclear**: vague, subjective, conflicting (e.g., "one page" and "five pages"), or unverified quote.
  - **Missing**: not stated in the request; displays `"To be confirmed"` with no quote across all 8 required categories (`purpose`, `audience`, `pages`, `features`, `content_provider`, `deadline_date`, `budget`, `definition_of_completion`).
- **LangGraph Workflow with Parallel Execution**:
  1. Request Understanding
  2. Requirement Extraction (assigns stable `REQ-###` IDs before branching)
  3. Ambiguity Detection **and** Missing Information Detection (in parallel)
  4. Plain-Python Verification (word-boundary matching, negation expansion/guard, vague-phrase overlap, conflict flagging, deterministic merge)
  5. Brief Generation (every section & deliverable cites verified item IDs; unknown IDs rejected)
  6. Client Questions (`High` / `Medium` / `Low` priority linked strictly to `Unclear` or `Missing` items)
- **Clean Single-Page React UI**:
  - Character counter (5,000-character limit), sample requests, loading state, and error retention (never clears your typed text).
  - Sticky original request view beside results with click-to-highlight quotes.
  - Text labels for all statuses (never color alone).
  - Editable brief with `Draft` / `Approved` status (any edit returns it to `Draft`).
  - Deliverables checklist and **Copy Brief** / **Copy Questions** buttons (including your edits).
- **Safety & Privacy**:
  - Client text is wrapped as untrusted data (`<untrusted_client_request>`) to resist prompt injection.
  - No database, login, uploads, or chat. Request text is never logged.
  - Structured Pydantic v2 outputs with one automatic retry on invalid output.

## Project Structure

```
briefready/
├── .env.example
├── .gitignore
├── render.yaml
├── backend/
│   ├── requirements.txt
│   ├── pyproject.toml
│   ├── .env.example
│   ├── app/
│   │   ├── config.py          # Env settings (LLM_API_KEY, LLM_MODEL, CORS, timeout)
│   │   ├── schemas.py         # Pydantic v2 schemas
│   │   ├── llm_provider.py    # All Google Gemini / LangChain code in one file
│   │   ├── verifier.py        # Plain-Python verification, negation, conflict, & ID checks
│   │   ├── graph/
│   │   │   ├── state.py       # Typed shared LangGraph state + deterministic reducers
│   │   │   ├── prompts.py     # Untrusted-data-safe prompts
│   │   │   ├── nodes.py       # LangGraph node factories
│   │   │   └── workflow.py    # Compiled parallel StateGraph
│   │   ├── routes/
│   │   │   └── analyze.py     # GET /health, POST /analyze
│   │   └── main.py            # FastAPI app, CORS, error handling
│   └── tests/
│       ├── conftest.py
│       ├── test_verifier.py
│       ├── test_workflow.py
│       ├── test_api.py
│       └── test_acceptance_live.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── vercel.json
    ├── .env.example
    └── src/
        ├── api.ts
        ├── types.ts
        ├── samples.ts
        ├── utils/exportText.ts
        ├── components/
        └── App.tsx
```

## Local Setup & Run

### 1. Configure Environment

Copy `.env.example` to `.env` (and/or `backend/.env`):

```env
LLM_API_KEY=your_gemini_api_key_here
LLM_MODEL=gemini-3.5-flash-lite
LLM_TIMEOUT_SECONDS=45
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

> **Model note:** Current Google AI Studio documentation provides `gemini-3.5-flash-lite` as a fast, free-tier model for structured JSON extraction. Because newer Gemini models manage sampling internally, `llm_provider.py` explicitly passes `temperature=None`.

### 2. Run Backend (FastAPI)

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Check health: `http://localhost:8000/health`

### 3. Run Frontend (React + Vite)

Requires Node.js 20+:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`.

## Running Tests

Unit & API tests (use `FakeLLM`, no API key required):

```bash
cd backend
pytest -m "not live" -v
```

Live Gemini acceptance tests (requires `LLM_API_KEY` in `.env` or environment):

```bash
cd backend
pytest tests/test_acceptance_live.py -m live -v
```

## Deployment

### Backend on Render

1. Push this repository to GitHub.
2. In Render, create a **New Blueprint** (uses `render.yaml`) or a **Web Service** with:
   - Root Directory: `backend`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health Check Path: `/health`
3. Set environment variables in Render:
   - `LLM_API_KEY`: your Google Gemini API key
   - `LLM_MODEL`: `gemini-3.5-flash-lite`
   - `ALLOWED_ORIGINS`: your deployed Vercel frontend URL (e.g., `https://briefready.vercel.app`)

### Frontend on Vercel

1. Import the GitHub repository in Vercel.
2. Set **Root Directory** to `frontend` (`vercel.json` is preconfigured for SPA routing).
3. Add environment variable:
   - `VITE_API_URL`: your Render backend URL (e.g., `https://briefready-backend.onrender.com`)
4. Deploy, then add the live Vercel URL to `ALLOWED_ORIGINS` on Render and redeploy/restart the backend.
5. Smoke test `GET /health` on Render and run a vague + detailed request through the live Vercel site.

## Known Limitations

- Single-session in-memory editing only (refreshing clears the edited brief, by design — no database).
- Quote verification checks word boundaries, whitespace, and straight/curly quotes; paraphrased quotes returned by an LLM are conservatively downgraded to `Unclear` rather than fuzzy-matched.
- Deterministic conflict safety net specifically guards numeric/word page counts; other semantic contradictions rely on the ambiguity detection LLM node.
- On the Google AI Studio free tier, API rate limits may trigger HTTP `429` under heavy bursts (handled gracefully in the UI).

## Round 3 Improvement Ideas

1. **Diff & Revision History**: Track client request revisions alongside brief edits so agencies can see exactly what changed after clarification replies.
2. **Multi-Category Conflict Guards**: Expand plain-Python contradiction checks beyond page counts to budgets, dates, and mutually exclusive feature claims.
3. **Structured Export Formats**: Add one-click Markdown, PDF, and Shareable Read-Only Brief exports while preserving inline evidence quote citations.

# breifReady
Turn vague project requests into clear, evidence-linked, editable briefs using AI agents.

3. **Structured Export Formats**: Add one-click Markdown, PDF, and Shareable Read-Only Brief exports while preserving inline evidence quote citations.