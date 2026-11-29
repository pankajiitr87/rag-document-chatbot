import hashlib
import logging
import os
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import (BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Request,
                     Response, UploadFile)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .ai import AIError, GeminiClient
from .config import get_settings
from .db import Database
from .rag import answer_question, ingest
from .storage import StorageError, SupabaseStorage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("api")


@dataclass
class Services:
    db: Database
    storage: SupabaseStorage
    ai: GeminiClient


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    db = Database(s.database_url)
    db.fail_stale_documents()
    app.state.services = Services(
        db=db,
        storage=SupabaseStorage(s.supabase_url, s.supabase_service_key, s.supabase_bucket),
        ai=GeminiClient(
            s.gemini_api_key,
            s.gemini_chat_model,
            s.gemini_embed_model,
            s.embed_dim,
            fallback_models=[m.strip() for m in s.gemini_fallback_models.split(",") if m.strip()],
            timeout_s=s.gemini_timeout_s,
        ),
    )
    yield
    db.close()


app = FastAPI(title="RAG Document Chatbot API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip("/") for o in get_settings().allowed_origins.split(",")],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-Session-Id"],
)


def get_services(request: Request) -> Services:
    return request.app.state.services


def get_session_id(x_session_id: str = Header()) -> uuid.UUID:
    """Separates one browser's documents from another's. This is not authentication."""
    try:
        return uuid.UUID(x_session_id)
    except ValueError:
        raise HTTPException(400, "X-Session-Id must be a UUID")


@app.exception_handler(AIError)
def handle_ai_error(_request, exc: AIError):
    log.error("AI error: %s", exc)
    return JSONResponse({"detail": "The AI service failed. Please try again."}, status_code=502)


@app.exception_handler(StorageError)
def handle_storage_error(_request, exc: StorageError):
    log.error("storage error: %s", exc.__cause__)
    return JSONResponse({"detail": "File storage failed. Please try again."}, status_code=502)


def public(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k != "storage_path"}


@app.get("/health")
def health(services: Services = Depends(get_services)):
    services.db.ping()
    return {"status": "ok"}


@app.post("/api/documents", status_code=202)
def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(),
    session_id: uuid.UUID = Depends(get_session_id),
    services: Services = Depends(get_services),
):
    settings = get_settings()
    limit = settings.max_file_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {settings.max_file_mb} MB.")
    # Check the file's content, not just its name.
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "Only PDF files are accepted.")

    file_hash = hashlib.sha256(data).hexdigest()
    existing = services.db.find_by_hash(session_id, file_hash)
    if existing:
        if existing["status"] != "failed":
            raise HTTPException(409, f"This file is already uploaded as {existing['filename']}.")
        services.db.delete_document(session_id, existing["id"])

    doc_id = uuid.uuid4()
    filename = os.path.basename((file.filename or "document.pdf").replace("\\", "/"))[:200]
    path = f"{session_id}/{doc_id}.pdf"  # the user's file name is never used in the path
    services.storage.upload(path, data)
    doc = services.db.create_document(doc_id, session_id, filename, path, file_hash, len(data))
    background.add_task(ingest, doc_id, data, services.db, services.ai, settings)
    return public(doc)


@app.get("/api/documents")
def list_documents(
    session_id: uuid.UUID = Depends(get_session_id),
    services: Services = Depends(get_services),
):
    return [public(d) for d in services.db.list_documents(session_id)]


def owned_document(services: Services, session_id: uuid.UUID, doc_id: uuid.UUID) -> dict:
    doc = services.db.get_document(session_id, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@app.get("/api/documents/{doc_id}/url")
def document_url(
    doc_id: uuid.UUID,
    session_id: uuid.UUID = Depends(get_session_id),
    services: Services = Depends(get_services),
):
    doc = owned_document(services, session_id, doc_id)
    return {"url": services.storage.signed_url(doc["storage_path"])}


@app.delete("/api/documents/{doc_id}", status_code=204)
def delete_document(
    doc_id: uuid.UUID,
    session_id: uuid.UUID = Depends(get_session_id),
    services: Services = Depends(get_services),
):
    doc = owned_document(services, session_id, doc_id)
    services.storage.delete(doc["storage_path"])
    services.db.delete_document(session_id, doc_id)  # chunks are removed by cascade
    return Response(status_code=204)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


@app.post("/api/chat")
def chat(
    body: ChatRequest,
    session_id: uuid.UUID = Depends(get_session_id),
    services: Services = Depends(get_services),
):
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "Question is empty")
    result = answer_question(
        session_id, question, body.document_ids, services.db, services.ai, get_settings()
    )
    services.db.save_message(session_id, question, **result)
    return result


@app.get("/api/chat/history")
def history(
    session_id: uuid.UUID = Depends(get_session_id),
    services: Services = Depends(get_services),
):
    return services.db.list_messages(session_id)
