"""End-to-end API tests against a real PostgreSQL + pgvector database.

Set TEST_DATABASE_URL to a throwaway database that has supabase/schema.sql applied.
"""
import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app.ai import AIError, LLMAnswer
from app.config import get_settings
from app.db import Database
from app.main import Services, app, get_services
from app.rag import NOT_FOUND
from conftest import FakeStorage, make_pdf

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL not set")

LEAVE = "Employees receive twenty four days of annual leave."
TRAVEL = "Travel reimbursement claims need original receipts."


@pytest.fixture(scope="module")
def db():
    database = Database(DB_URL)
    yield database
    database.close()


@pytest.fixture
def env(db, ai, monkeypatch):
    with db.connection() as conn:
        conn.execute("truncate documents, chunks, chat_messages cascade")
    monkeypatch.setattr(get_settings(), "min_similarity", 0.2)
    services = Services(db=db, storage=FakeStorage(), ai=ai)
    app.dependency_overrides[get_services] = lambda: services
    # No "with" block: the real startup (Gemini, Supabase) is not run.
    yield TestClient(app), services
    app.dependency_overrides.clear()


def headers(session=None):
    return {"X-Session-Id": str(session or uuid.uuid4())}


def upload(client, h, data, name="policy.pdf"):
    return client.post("/api/documents", headers=h, files={"file": (name, data)})


def ask(client, h, question, **extra):
    return client.post("/api/chat", headers=h, json={"question": question, **extra})


def test_health(env):
    assert env[0].get("/health").json() == {"status": "ok"}


def test_upload_processes_document(env):
    client, services = env
    h = headers()
    response = upload(client, h, make_pdf(LEAVE, TRAVEL))
    assert response.status_code == 202
    [doc] = client.get("/api/documents", headers=h).json()
    assert (doc["status"], doc["page_count"], doc["chunk_count"]) == ("ready", 2, 2)
    assert "storage_path" not in doc
    assert len(services.storage.files) == 1


def test_answer_cites_correct_file_and_page(env, ai):
    client, _ = env
    h = headers()
    upload(client, h, make_pdf(LEAVE, TRAVEL))
    body = ask(client, h, "What do travel reimbursement claims need?").json()
    assert body["found"] is True
    assert body["sources"][0]["filename"] == "policy.pdf"
    assert body["sources"][0]["page"] == 2
    assert "original receipts" in ai.prompts[0]


def test_unrelated_question_does_not_call_llm(env, ai):
    client, _ = env
    h = headers()
    upload(client, h, make_pdf(LEAVE))
    body = ask(client, h, "Explain quantum chromodynamics").json()
    assert body == {"found": False, "answer": NOT_FOUND, "sources": []}
    assert ai.prompts == []


@pytest.mark.parametrize(
    "reply",
    [
        LLMAnswer(found=False, answer="x", cited_sources=[]),
        LLMAnswer(found=True, answer="Made up [9].", cited_sources=[9]),
        LLMAnswer(found=True, answer="No citation at all.", cited_sources=[]),
    ],
)
def test_ungrounded_model_answers_are_rejected(env, ai, reply):
    client, _ = env
    h = headers()
    upload(client, h, make_pdf(LEAVE))
    ai.reply = reply
    body = ask(client, h, "How many days of annual leave?").json()
    assert body["found"] is False and body["answer"] == NOT_FOUND


def test_sessions_cannot_see_each_other(env, ai):
    client, _ = env
    owner, other = headers(), headers()
    doc_id = upload(client, owner, make_pdf(LEAVE)).json()["id"]
    assert client.get("/api/documents", headers=other).json() == []
    assert client.delete(f"/api/documents/{doc_id}", headers=other).status_code == 404
    assert client.get(f"/api/documents/{doc_id}/url", headers=other).status_code == 404
    body = ask(client, other, "How many days of annual leave?", document_ids=[doc_id]).json()
    assert body["found"] is False and ai.prompts == []


def test_document_filter_limits_search(env, ai):
    client, _ = env
    h = headers()
    upload(client, h, make_pdf(LEAVE), "leave.pdf")
    travel_id = upload(client, h, make_pdf(TRAVEL), "travel.pdf").json()["id"]
    ask(client, h, "annual leave and travel receipts", document_ids=[travel_id])
    assert 'file="travel.pdf"' in ai.prompts[0]
    assert 'file="leave.pdf"' not in ai.prompts[0]


def test_delete_removes_file_row_and_chunks(env):
    client, services = env
    h = headers()
    doc_id = upload(client, h, make_pdf(LEAVE)).json()["id"]
    assert client.delete(f"/api/documents/{doc_id}", headers=h).status_code == 204
    assert services.storage.files == {}
    with services.db.connection() as conn:
        assert conn.execute("select count(*) as n from chunks").fetchone()["n"] == 0


def test_history_is_saved(env):
    client, _ = env
    h = headers()
    upload(client, h, make_pdf(LEAVE))
    ask(client, h, "How many days of annual leave?")
    [message] = client.get("/api/chat/history", headers=h).json()
    assert message["question"] == "How many days of annual leave?"
    assert message["sources"][0]["page"] == 1


def test_duplicate_upload_is_rejected(env):
    client, _ = env
    h = headers()
    data = make_pdf(LEAVE)
    upload(client, h, data)
    assert upload(client, h, data).status_code == 409


def test_failed_processing_is_reported_and_can_be_retried(env, ai, monkeypatch):
    client, _ = env
    h = headers()
    data = make_pdf(LEAVE)

    def fail(texts):
        raise AIError("down")

    with monkeypatch.context() as m:
        m.setattr(ai, "embed_documents", fail)
        upload(client, h, data)
    assert client.get("/api/documents", headers=h).json()[0]["status"] == "failed"
    assert upload(client, h, data).status_code == 202
    assert client.get("/api/documents", headers=h).json()[0]["status"] == "ready"


def test_scanned_pdf_is_marked_failed(env):
    client, _ = env
    h = headers()
    upload(client, h, make_pdf(""))
    [doc] = client.get("/api/documents", headers=h).json()
    assert doc["status"] == "failed" and "OCR" in doc["error"]


def test_non_pdf_is_rejected(env):
    client, _ = env
    assert upload(client, headers(), b"hello", "x.pdf").status_code == 415


def test_large_file_is_rejected(env, monkeypatch):
    client, _ = env
    monkeypatch.setattr(get_settings(), "max_file_mb", 1)
    data = b"%PDF-" + b"0" * (1024 * 1024)
    assert upload(client, headers(), data).status_code == 413


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_invalid_questions_are_rejected(env, question):
    assert ask(env[0], headers(), question).status_code == 422


def test_session_header_is_required(env):
    client, _ = env
    assert client.get("/api/documents").status_code == 422
    assert client.get("/api/documents", headers={"X-Session-Id": "abc"}).status_code == 400


def test_ai_failure_during_chat_returns_502(env, ai, monkeypatch):
    client, _ = env

    def fail(text):
        raise AIError("down")

    monkeypatch.setattr(ai, "embed_query", fail)
    assert ask(client, headers(), "hello there").status_code == 502
