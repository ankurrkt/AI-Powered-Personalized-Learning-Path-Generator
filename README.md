# AI-Powered Personalized Learning Path Generator

The learner workflow is focused on planning and completing a course: describe a learning goal, receive a source-grounded staged syllabus, study curated website and YouTube resources, pass an in-site assessment for each stage, and review detailed results before continuing.

## Architecture

```text
Browser (React + TypeScript + Vite)
        │ HTTP /api
        ▼
Flask REST API ─── SQLAlchemy ─── SQLite
```

- `frontend/` contains the goal planner, staged learning map, assessment/review pages, account pages, and API client.
- `backend/app/` contains the Flask API, course and learner progress models, RAG retrieval/generation, YouTube Data API integration, and SQLite migrations.
- Course templates are cached for reuse; enrollments and assessment attempts are scoped to the learner. Assessments are graded deterministically on the server and each stage is unlocked only after passing the prior stage.
- Course plans are grounded in the approved learning sources configured in `backend/app/rag/sources.py`. Run the source sync before generating plans. The default local Ollama provider avoids paid model API usage.
- YouTube recommendations use the official YouTube Data API. Configure a server-side API key to populate or refresh video recommendations; without it, course plans and approved website resources remain available.
- The generated syllabus PDF contains the course plan and linked resource metadata. It does not copy source PDFs, course material, or video transcripts.
- SQLite is initialized and upgraded on backend startup. The default database is `backend/instance/sih_learning.db`.
- The frontend uses `VITE_API_BASE_URL` to select the API origin. In local development Vite proxies `/api` to Flask on port 5000.

## Requirements

- Node.js 20.19+ or 22.12+ (Node 24 is supported)
- Python 3.10+
- npm

## Run locally

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

The API runs at `http://127.0.0.1:5000`. Check `http://127.0.0.1:5000/api/health` for API and database status.

For public HTTPS deployments, set `SESSION_COOKIE_SECURE=true` and provide a strong `SECRET_KEY`. The default cookie settings are intended for local development.

### Frontend

In a second terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (normally `http://localhost:5173`). The Vite development proxy forwards `/api` calls to Flask. To use another API origin, set `VITE_API_BASE_URL` in `frontend/.env.local` (see `.env.example`).

## Verification

From the repository root:

```powershell
cd frontend; npm run build
cd ..\backend; python -m unittest discover -s tests -v
```

The backend tests cover the existing API plus course generation/cache reuse, RAG source validation, PDF export, YouTube API response handling and cache refresh, learner ownership, stage gating, deterministic grading, answer privacy, and line-by-line result review.

## Learning workflow

- Sign in, enter a goal in the planner, and generate a staged course from retrieved, approved learning sources.
- Open the learning map to follow stage outcomes, estimated study time, source links, and available videos. Download the generated syllabus PDF from the course page.
- Start the exam for the available stage. Answers and explanations remain hidden until submission; grading is deterministic.
- Passing the configured threshold unlocks the next stage. Review the score, each answer, correct option, explanation, topic accuracy, and weak topics before continuing.
- Course templates are cached for reuse. Learner enrollments and their attempts are account-scoped. The cache refreshes YouTube recommendations when a server-side key becomes available.

## Configuration

Backend settings are read from environment variables (see `backend/.env.example`):

- Set local backend values in `backend/.env` (ignored by Git); add your YouTube Data API key as `YOUTUBE_API_KEY=...`.
- `RAG_PROVIDER` (default `ollama`; `openai_compatible` or `gemini` enables a remote provider)
- `RAG_OLLAMA_BASE_URL`, `RAG_OLLAMA_CHAT_MODEL`, and `RAG_OLLAMA_EMBEDDING_MODEL` (local inference defaults)
- `RAG_API_KEY`, `RAG_API_BASE_URL`, `RAG_CHAT_MODEL`, and `RAG_EMBEDDING_MODEL` (optional remote provider; keep keys server-side)
- `RAG_GEMINI_BASE_URL` (Gemini API root; defaults to Google's `v1beta` endpoint)
- `RAG_REQUEST_TIMEOUT_SECONDS` (default 300 for local model generation)
- `RAG_OLLAMA_CONTEXT_WINDOW` (default 8192 tokens; lower it if local memory is constrained)
- `YOUTUBE_API_KEY` (optional server-side YouTube Data API key; no YouTube results are returned until configured)
- `COURSE_STAGE_PASS_PERCENT` (stage pass threshold, default 70; accepted range 50–100)
- `DATABASE_URL` (default SQLite database under `backend/instance/`)
- `SECRET_KEY` (set a strong random value before deployment)
- `SESSION_COOKIE_SECURE` (set `true` for HTTPS deployments)

Frontend settings are read from `frontend/.env.local`; see `frontend/.env.example`. YouTube API usage is subject to Google's quota and terms. Without its key, planning, approved website resources, exams, review, and PDF export still work.

## Configure RAG sources

1. Install [Ollama](https://ollama.com/) and pull the default models if using the local provider:

   ```powershell
   ollama pull qwen3:4b
   ollama pull nomic-embed-text
   ```

   Keep the Ollama app running while using the planner, or start `ollama serve` in a separate terminal. Verify the models are available with `ollama list`.

2. With the chosen provider configured (and Ollama running for local mode) and the backend environment active, sync the fixed HTTPS sources allowlisted in `backend/app/rag/sources.py`:

   ```powershell
   cd backend
   .\.venv\Scripts\Activate.ps1
   python sync_rag_sources.py
   ```

   Source sync downloads and indexes approved documentation, retaining source links and license attribution. It is an explicit command, not an automatic startup download. Run it again when refreshing the knowledge base.

For Gemini, set `RAG_PROVIDER=gemini`, `RAG_API_KEY`, `RAG_CHAT_MODEL=gemini-3.5-flash-lite`, and `RAG_EMBEDDING_MODEL=gemini-embedding-001` in `backend/.env`. After changing the embedding provider or model, run the source sync again to rebuild the index with compatible embeddings.

The local Ollama option does not require paid model API calls, but uses local compute and network bandwidth for source downloads. A remote model provider may charge for its API usage. Never put API keys in frontend code or commit them to the repository.
