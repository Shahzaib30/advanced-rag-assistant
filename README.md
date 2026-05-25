# Advanced RAG Assistant

Advanced RAG Assistant is a production-style customer support chatbot built with a Next.js frontend, a FastAPI backend, LangChain/LangGraph orchestration, and a persistent knowledge base. The system is designed to answer business questions from curated documents, stream responses in real time, capture leads, and expose an admin console for monitoring and content management.

## Highlights

- Real-time chat experience with streamed assistant responses.
- Retrieval-augmented generation backed by a default knowledge base and uploaded documents.
- Protected admin dashboard for lead review, transcripts, analytics, and knowledge-base management.
- Support for TXT, MD, and PDF uploads.
- Session tracking and automatic conversation titling.
- LangGraph-powered routing with a visible workflow architecture.

## Screenshots

### Customer Chat

![Customer chat experience](docs/screenshots/frontend-overview.png)

### Streaming Conversation

![Streaming support chat](docs/screenshots/chat-ui.png)

### Admin Access

![Locked admin dashboard](docs/screenshots/admin-lock-screen.png)

### Knowledge Base Management

![Knowledge base management view](docs/screenshots/knowledge-base.png)

### LangGraph Workflow

![LangGraph architecture](docs/screenshots/langgraph-architecture.png)

## Tech Stack

- Frontend: Next.js, React, Tailwind CSS, Framer Motion, Lucide React.
- Backend: FastAPI, LangChain, LangGraph, ChromaDB, PostgreSQL.
- AI stack: Ollama embeddings and LLM orchestration.

## Project Structure

```text
backend/
  app/
    main.py              # FastAPI app and API endpoints
    logic.py             # RAG pipeline, routing, and graph setup
    database.py          # PostgreSQL persistence helpers
    docs/business_info.txt
    knowledge_base_uploads/
    vector_db/
frontend/
  app/
    page.tsx             # Chat experience
    dashboard/page.tsx    # Admin dashboard
docs/screenshots/
  frontend-overview.png
  chat-ui.png
  admin-lock-screen.png
  knowledge-base.png
  langgraph-architecture.png
```

## Prerequisites

- Node.js 20+.
- Python 3.10+.
- PostgreSQL.
- Ollama with the default models configured in the backend.

The backend expects the following models by default:

- `qwen2.5-coder:7b`
- `nomic-embed-text:latest`

## Backend Setup

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment, then install the dependencies:

```bash
pip install -r requirements.txt
```

Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

## Frontend Setup

```bash
cd frontend
npm install
```

Create a `.env.local` file in `frontend/`:

```env
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
```

Run the client:

```bash
npm run dev
```

## Environment Variables

Backend:

- `DATABASE_URL` - PostgreSQL connection string.
- `ADMIN_API_TOKEN` - Token required to unlock the dashboard.

Frontend:

- `NEXT_PUBLIC_BACKEND_URL` - Base URL of the FastAPI backend.

## API Overview

- `GET /health` - Health and environment status.
- `POST /chat` - Streaming assistant chat endpoint.
- `POST /leads` - Stores lead submissions.
- `GET /admin/metrics` - Dashboard metrics.
- `GET /admin/leads` - Lead list.
- `GET /admin/transcripts` - Conversation transcripts.
- `GET /admin/sessions` - Session history.
- `GET /admin/knowledge-base` - Knowledge-base documents.
- `POST /admin/knowledge-base/upload` - Upload a new source document.
- `DELETE /admin/leads/{lead_id}` - Remove a lead.
- `DELETE /admin/knowledge-base/{document_id}` - Remove an uploaded document.

## Notes

- The default knowledge base lives at `backend/app/docs/business_info.txt`.
- Uploaded documents are stored in `backend/app/knowledge_base_uploads/`.
- Vector data is persisted in `backend/app/vector_db/`.
