"""Shared fakes. Only Gemini and Supabase Storage are faked; PostgreSQL is real."""
import io
import math
import os
import re
import zlib

import pytest
from reportlab.pdfgen import canvas

for key, value in {
    "DATABASE_URL": "postgresql://unused",
    "SUPABASE_URL": "http://unused",
    "SUPABASE_SERVICE_KEY": "unused",
    "GEMINI_API_KEY": "unused",
}.items():
    os.environ.setdefault(key, value)

from app.ai import LLMAnswer  # noqa: E402


def make_pdf(*pages: str) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for text in pages:
        for line_number, line in enumerate(text.split("\n")):
            pdf.drawString(50, 780 - 16 * line_number, line)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class FakeAI:
    """Word-count vectors: texts sharing words are similar. No network."""

    def __init__(self):
        self.prompts = []
        self.reply = LLMAnswer(found=True, answer="From the document [1].", cited_sources=[1])

    def _vector(self, text):
        v = [0.0] * 768
        for word in re.findall(r"[a-z]+", text.lower()):
            if len(word) > 3:
                v[zlib.crc32(word.encode()) % 768] += 1
        if not any(v):
            v[0] = 1.0
        length = math.sqrt(sum(x * x for x in v))
        return [x / length for x in v]

    def embed_documents(self, texts):
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        return self._vector(text)

    def generate(self, system, prompt):
        self.prompts.append(prompt)
        return self.reply


class FakeStorage:
    def __init__(self):
        self.files = {}

    def upload(self, path, data):
        self.files[path] = data

    def delete(self, path):
        self.files.pop(path, None)

    def signed_url(self, path, expires_in=3600):
        return f"https://storage.test/{path}?token=t"


@pytest.fixture
def ai():
    return FakeAI()
