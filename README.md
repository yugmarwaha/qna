# QnA

A course question-and-answer board with an AI auto-responder. Students post questions, course
staff and other students answer them, and every question is the root of a discussion thread
that stays open until staff close it. When a new question matches the course's own material
(syllabus, schedule, repositories, earlier threads), a local RAG pipeline posts a labeled AI
answer with citations that link back to the exact source.

## Features

- **Three apps** behind one Nginx: student (ask, browse, search), staff (answer, verify,
  categories, close/reopen, RAG settings) and admin (courses, rosters, users).
- **Course-scoped access**: per-course `STUDENT` and `STAFF` roles, roster import from a Canvas
  gradebook CSV, and staff import from CSV.
- **AI auto-answers (RAG)**: ingestion of web pages (by URL or upload), GitLab repositories (by
  shallow clone or zip upload) and closed or accepted Q&A threads. Answers come only above a
  similarity threshold, run fully local (Ollama, Infinity, ChromaDB), and carry citations to a
  line range, PDF page or Text Fragment highlight.
- **Ingestion profiles**: named chunking and embedding configurations that coexist as separate
  ChromaDB collections, so configurations can be compared side by side.
- **Evaluation kit**: a staff dry-run endpoint (`/rag/compare`) and a one-factor-at-a-time
  harness that compares chunking, embedding model, threshold, system prompt and generation model.
- **Light and dark themes** built on semantic color tokens.

## Stack

React, TypeScript, Vite and Tailwind on the frontend. FastAPI, Pydantic, async SQLAlchemy and
Alembic on the backend, with MySQL and Redis. Ollama, Infinity and ChromaDB for RAG. Everything
runs in Docker Compose.

## Setup

Prerequisites: Docker, Node.js 20+, Python 3.10+.

1. Copy the environment file and set the admin account:
   ```bash
   cp .env.template .env
   ```
2. Create the Python virtual environment (used for scripts and tests):
   ```bash
   bash scripts/setup_venv.sh
   source .venv/bin/activate
   ```
3. (Optional) Generate JWT signing keys and paste them into `.env`. Without them the backend
   uses an in-memory key pair and logins do not survive a restart.
   ```bash
   python backend/scripts/generate_keys.py
   ```
4. Install the frontend dependencies:
   ```bash
   npm install
   npm run install:all
   ```
5. Start the stack and run the migrations:
   ```bash
   docker compose up
   docker compose run --rm backend alembic upgrade head
   ```
6. Pull a generation model for the AI answers:
   ```bash
   docker compose exec ollama ollama pull qwen2.5:1.5b
   ```
7. (Optional) Seed two demo courses:
   ```bash
   python scripts/seed_demo.py
   ```

| Service | URL |
|---|---|
| Student app | http://localhost:8080/student/ |
| Staff app | http://localhost:8080/staff/ |
| Admin app | http://localhost:8080/admin/ |
| API | http://localhost:8000 (docs at `/api/docs`) |

## Development

```bash
docker compose up        # backend, databases and RAG services
npm run dev              # all three Vite dev servers (ports 5173, 5174, 5175)
npm run dev:student      # or one app at a time
```

Database migrations:

```bash
docker compose exec backend alembic revision --autogenerate -m "describe change"
docker compose exec backend alembic upgrade head
```

Tests and checks:

```bash
cd tests/unit && pytest                     # unit tests, no stack needed
python -m pytest tests/integration/ -q      # integration tests, against the running stack
ruff check backend/ scripts/ eval/
npm run build                               # type checks and builds the three apps
```

To ingest content, open the staff app's **Resources** page, add a page, repository or upload,
and click **Sync**. Turn on auto-answers on the **RAG settings** page. For private GitLab
repositories, set `GITLAB_HOST` and a read-only `GITLAB_TOKEN` in `.env`.

## Layout

```
backend/            FastAPI app (models, schemas, routers, services, migrations)
frontend/           student, staff and admin React apps
eval/               RAG evaluation kit (synthetic corpus, ground truth, harness)
scripts/            venv setup, demo seed, embedding check, eval zip builder
tests/              unit and integration test suites
docs/               RAG design document and UI screenshots
nginx/              reverse-proxy config and image
infinity/           Infinity embedding image
mysql-init/         SQL run by MySQL on first startup
sample_rosters/     example roster and staff CSV files
docker-compose.yml  development stack
docker-compose.prod.yml  single-VM production stack
```

Each source directory has its own `README.md` with details. The RAG design is in
[`docs/design-rag.md`](docs/design-rag.md).
