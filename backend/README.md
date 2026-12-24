# Backend

The FastAPI service behind the chat and the admin dashboard.

| File | Purpose |
|---|---|
| `app/main.py` | HTTP API |
| `app/graph.py` | Conversation workflow (LangGraph) and prompts |
| `app/knowledge_base.py` | Indexing and hybrid search |
| `app/documents.py` | File reading and heading-aware chunking |
| `app/leads.py` | Contact detail extraction |
| `app/providers.py` | Chat, embedding and reranker models |
| `app/database.py` | PostgreSQL storage |
| `evals/` | Test questions, scoring, and the original pipeline as the baseline |

## Run

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload --port 8000
```

Settings are read from the environment or a `.env` file. `DATABASE_URL`, `ADMIN_API_TOKEN` and your model's API key are required; [`.env.example`](../.env.example) lists the rest.

## Test

```bash
docker run -d --name rag-test-db -p 127.0.0.1:55432:5432 \
  -e POSTGRES_USER=rag -e POSTGRES_PASSWORD=rag -e POSTGRES_DB=rag_test postgres:16-alpine
TEST_DATABASE_URL=postgresql://rag:rag@127.0.0.1:55432/rag_test pytest
```

The tests delete all tables in that database, so never point them at real data. Without `TEST_DATABASE_URL`, the database and API tests are skipped.

## Endpoints

`POST /chat` streams server-sent events: `token`, then `sources`, then `done`, or `error`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | 200 when the database is reachable, otherwise 503 |
| `POST /chat` | Send a message |
| `GET /chat/{session_id}/history` | Restore a conversation |
| `POST /leads` | Save a lead from a form |
| `GET /admin/metrics`, `/admin/leads`, `/admin/transcripts`, `/admin/sessions`, `/admin/knowledge-base` | Dashboard data |
| `POST /admin/knowledge-base/upload` | Add a TXT, MD or PDF file |
| `DELETE /admin/leads/{id}`, `DELETE /admin/knowledge-base/{id}` | Delete |

Admin endpoints need the `X-Admin-Token` header.
