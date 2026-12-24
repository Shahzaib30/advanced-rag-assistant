"""HTTP API for the chat widget and the admin dashboard."""

import json
import logging
import os
import secrets
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field, StringConstraints
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .database import Database
from .documents import SUPPORTED_EXTENSIONS, UnreadableDocument, load_pages
from .graph import build_graph
from .knowledge_base import KnowledgeBase
from .providers import get_chat_model, get_embeddings, get_helper_model, get_reranker
from .ratelimit import RateLimiter
from .schemas import Lead
from .titles import generate_title

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_BODY_BYTES = MAX_UPLOAD_BYTES + 1024 * 1024  # room for the multipart wrapping
CHAT_ERROR = "Sorry, I can't answer right now. Please try again in a moment."


@dataclass
class Services:
    db: Database
    kb: KnowledgeBase
    llm: BaseChatModel
    helper_llm: BaseChatModel | None = None


def build_services(settings: Settings) -> Services:
    env = os.environ
    llm = get_chat_model(env)
    db = Database(settings.database_url)
    db.open()
    db.create_schema()
    embeddings = get_embeddings(env)
    kb = KnowledgeBase(
        default_document=BASE_DIR / "docs" / "business_info.txt",
        uploads=BASE_DIR / "knowledge_base_uploads",
        index_directory=BASE_DIR / "vector_db",
        embeddings=embeddings,
        embedding_name=embeddings.model,
        reranker=get_reranker(env),
    )
    kb.refresh()
    return Services(db=db, kb=kb, llm=llm, helper_llm=get_helper_model(env))


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ChatRequest(BaseModel):
    message: Text
    # A random UUID doubles as the key to the conversation, so guessable ids are not accepted.
    session_id: UUID


class LeadRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    message: Text


def _event(**payload) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _public_document(document: dict) -> dict:
    path = Path(document["file_path"])
    return {
        "id": document["id"],
        "original_name": document["original_name"],
        "file_type": document["file_type"],
        "created_at": document["created_at"],
        "source": "upload",
        "size": path.stat().st_size if path.exists() else 0,
        "can_delete": True,
    }


def create_app(
    settings: Settings | None = None, make_services: Callable[[Settings], Services] = build_services
) -> FastAPI:
    load_dotenv()
    settings = settings or Settings.from_env(os.environ)
    chat_limit = RateLimiter(limit=20, seconds=60)
    lead_limit = RateLimiter(limit=5, seconds=60)
    failed_login_limit = RateLimiter(limit=10, seconds=60)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        services = await run_in_threadpool(make_services, settings)
        app.state.services = services
        app.state.graph = build_graph(services.llm, services.kb, services.db, services.helper_llm)
        yield
        if make_services is build_services:
            services.db.close()

    app = FastAPI(title="Advanced RAG Assistant", version="2.0", lifespan=lifespan)

    @app.middleware("http")
    async def refuse_large_bodies(request: Request, call_next):
        length = request.headers.get("content-length")
        if length is not None and int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "The request is too large."}, status_code=413)
        if length is None and "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "A Content-Length header is required."}, status_code=411)
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Admin-Token"],
    )

    def get_services() -> Services:
        return app.state.services

    ServicesDep = Annotated[Services, Depends(get_services)]

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def limit(limiter: RateLimiter, request: Request) -> None:
        if not limiter.allow(client_ip(request)):
            raise HTTPException(429, "Too many requests. Please wait a minute and try again.")

    def require_admin(request: Request, x_admin_token: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(x_admin_token.encode(), settings.admin_api_token.encode()):
            limit(failed_login_limit, request)
            raise HTTPException(403, "Invalid admin token.")

    admin_only = [Depends(require_admin)]

    # ---------------------------------------------------------------- Public
    @app.get("/health")
    def health(services: ServicesDep):
        try:
            services.db.ping()
        except Exception:
            logger.exception("Health check failed")
            return JSONResponse({"status": "unavailable", "database": "unavailable"}, status_code=503)
        return {"status": "online", "database": "ok"}

    def save_title(services: Services, session_id: str) -> None:
        if services.db.get_session_title(session_id):
            return
        history = services.db.get_history(session_id)
        if sum(message["role"] == "user" for message in history) >= 2:
            services.db.set_session_title(session_id, generate_title(services.llm, history))

    @app.post("/chat")
    async def chat(body: ChatRequest, request: Request, services: ServicesDep):
        limit(chat_limit, request)
        session_id = str(body.session_id)
        history = await run_in_threadpool(services.db.get_history, session_id)
        await run_in_threadpool(services.db.save_message, session_id, "user", body.message)

        async def stream() -> AsyncGenerator[str, None]:
            answer, sources = "", None
            state = {"session_id": session_id, "question": body.message, "history": history}
            try:
                async for event in app.state.graph.astream(state, stream_mode="custom"):
                    if event["type"] == "token":
                        answer += event["text"]
                    elif event["type"] == "sources":
                        sources = event["sources"]
                    yield _event(**event)
                await run_in_threadpool(services.db.save_message, session_id, "assistant", answer, sources)
                yield _event(type="done")
            except Exception:
                logger.exception("Chat failed for session %s", session_id)
                yield _event(type="error", message=CHAT_ERROR)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            background=BackgroundTask(save_title, services, session_id),
        )

    @app.get("/chat/{session_id}/history")
    def chat_history(session_id: UUID, services: ServicesDep):
        history = services.db.get_history(str(session_id))
        return {"messages": [{key: m[key] for key in ("id", "role", "content", "sources")} for m in history]}

    @app.post("/leads")
    def save_lead(body: LeadRequest, request: Request, services: ServicesDep):
        limit(lead_limit, request)
        services.db.upsert_lead(None, Lead(name=body.name, email=body.email), body.message)
        return {"message": "Lead information saved successfully."}

    # ---------------------------------------------------------------- Admin
    @app.get("/admin/metrics", dependencies=admin_only)
    def admin_metrics(services: ServicesDep):
        metrics = services.db.get_metrics()
        metrics["knowledge_base_documents"] += int(services.kb.default_document.exists())
        return metrics

    @app.get("/admin/leads", dependencies=admin_only)
    def admin_leads(services: ServicesDep):
        return {"leads": services.db.list_leads()}

    @app.delete("/admin/leads/{lead_id}", dependencies=admin_only)
    def admin_delete_lead(lead_id: int, services: ServicesDep):
        if not services.db.delete_lead(lead_id):
            raise HTTPException(404, "Lead not found.")
        return {"message": "Lead deleted successfully."}

    @app.get("/admin/transcripts", dependencies=admin_only)
    def admin_transcripts(services: ServicesDep):
        return {"transcripts": services.db.list_transcripts()}

    @app.get("/admin/sessions", dependencies=admin_only)
    def admin_sessions(services: ServicesDep):
        return {"sessions": services.db.list_sessions()}

    @app.get("/admin/knowledge-base", dependencies=admin_only)
    def admin_documents(services: ServicesDep):
        documents = [_public_document(document) for document in services.db.list_documents()]
        default = services.kb.default_document
        if default.exists():
            documents.insert(
                0,
                {
                    "id": 0,
                    "original_name": default.name,
                    "file_type": default.suffix.lstrip("."),
                    "created_at": None,
                    "source": "default",
                    "size": default.stat().st_size,
                    "can_delete": False,
                },
            )
        return {"documents": documents}

    @app.post("/admin/knowledge-base/upload", dependencies=admin_only)
    def admin_upload(services: ServicesDep, file: Annotated[UploadFile, File()]):
        name = Path(file.filename or "document").name
        extension = Path(name).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise HTTPException(400, "Only .txt, .md, and .pdf files are supported.")
        content = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "The file is larger than 10 MB.")

        # File systems allow 255 bytes per name; keep room for the unique prefix.
        name = Path(name).stem[:50] + extension if len(name.encode()) > 200 else name
        path = services.kb.uploads / f"{uuid4().hex}_{name}"
        path.write_bytes(content)
        document = None
        try:
            load_pages(path)
            document = services.db.save_document(name, path.name, str(path), extension.lstrip("."))
            services.kb.refresh()
        except Exception as exc:
            path.unlink(missing_ok=True)
            if document:
                services.db.delete_document(document["id"])
            if isinstance(exc, UnreadableDocument):
                raise HTTPException(422, str(exc)) from exc
            logger.exception("Could not index %s", name)
            raise HTTPException(500, "The document could not be indexed.") from exc
        return {"document": _public_document(document)}

    @app.delete("/admin/knowledge-base/{document_id}", dependencies=admin_only)
    def admin_delete_document(document_id: int, services: ServicesDep):
        document = services.db.delete_document(document_id)
        if document is None:
            raise HTTPException(404, "Document not found.")
        Path(document["file_path"]).unlink(missing_ok=True)
        services.kb.refresh()
        return {"message": "Document deleted successfully."}

    return app
