import pytest
from google.genai import errors

from app import ai as ai_module
from app.chunking import chunk_pages, split_text
from app.pdf import PdfError, extract_pages
from conftest import make_pdf

TEXT = " ".join(f"word{i}." for i in range(600))


def test_chunks_respect_size_and_keep_all_words():
    pieces = split_text(TEXT, 500, 100)
    assert all(len(p) <= 500 for p in pieces)
    joined = " ".join(pieces)
    assert all(f"word{i}." in joined for i in range(600))


def test_neighbouring_chunks_overlap():
    first, second = split_text(TEXT, 500, 100)[:2]
    assert second.split()[0] in first


def test_text_without_spaces_still_terminates():
    assert len(split_text("a" * 3000, 500, 100)) > 1


def test_overlap_must_be_small():
    with pytest.raises(ValueError):
        split_text(TEXT, 100, 60)


def test_each_chunk_keeps_its_page_number():
    chunks = chunk_pages([(1, "alpha"), (3, "beta")], 500, 100)
    assert [(c.page_number, c.chunk_index) for c in chunks] == [(1, 0), (3, 1)]


def test_pdf_pages_are_extracted_with_numbers():
    pages = extract_pages(make_pdf("First page", "", "Third page"), max_pages=10)
    assert [n for n, _ in pages] == [1, 3]
    assert "Third page" in pages[1][1]


@pytest.mark.parametrize(
    "data, message",
    [
        (b"%PDF-1.4 broken", "could not be read"),
        (make_pdf(""), "No text found"),
        (make_pdf("a", "b", "c"), "limit is 2"),
    ],
)
def test_bad_pdfs_give_clear_errors(data, message):
    with pytest.raises(PdfError, match=message):
        extract_pages(data, max_pages=2)


def test_normalize_gives_unit_length():
    assert ai_module.normalize([3.0, 4.0]) == [0.6, 0.8]


def api_error(code):
    return errors.APIError(code, {"error": {"message": "x"}})


def test_rate_limit_is_retried(monkeypatch):
    monkeypatch.setattr(ai_module.time, "sleep", lambda s: None)
    outcomes = [api_error(429), "ok"]

    def call():
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert ai_module.with_retry(call) == "ok"


def test_busy_chat_model_falls_back_to_next_model(monkeypatch):
    monkeypatch.setattr(ai_module.time, "sleep", lambda s: None)
    tried = []

    class Response:
        text = '{"found": true, "answer": "24 days [1]", "cited_sources": [1]}'

    class Models:
        def generate_content(self, model, contents, config):
            tried.append(model)
            if model == "busy-model":
                raise api_error(503)
            return Response()

    client = ai_module.GeminiClient.__new__(ai_module.GeminiClient)
    client.client = type("C", (), {"models": Models()})()
    client.chat_models = ["busy-model", "spare-model"]

    answer = client.generate("system", "prompt")
    assert answer.cited_sources == [1]
    assert tried == ["busy-model"] * ai_module.ATTEMPTS_PER_CHAT_MODEL + ["spare-model"]


def test_stuck_call_is_abandoned_after_deadline():
    import threading
    import time

    release = threading.Event()
    start = time.monotonic()
    with pytest.raises(ai_module.AIError):
        ai_module.with_retry(lambda: release.wait(30), attempts=1, timeout=0.2)
    assert time.monotonic() - start < 5
    release.set()


def test_bad_request_is_not_retried():
    calls = []

    def call():
        calls.append(1)
        raise api_error(400)

    with pytest.raises(ai_module.AIError):
        ai_module.with_retry(call)
    assert len(calls) == 1
