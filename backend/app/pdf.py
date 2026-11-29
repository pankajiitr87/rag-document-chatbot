import io
import re

from pypdf import PdfReader


class PdfError(ValueError):
    """A problem with the uploaded file that is safe to show to the user."""


def extract_pages(data: bytes, max_pages: int) -> list[tuple[int, str]]:
    """Return [(page_number, text)] for every page that has text. Pages start at 1."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise PdfError("Password-protected PDFs are not supported.")
        total = len(reader.pages)
        if total > max_pages:
            raise PdfError(f"PDF has {total} pages; the limit is {max_pages}.")
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            text = clean_text(page.extract_text() or "")
            if text:
                pages.append((number, text))
    except PdfError:
        raise
    except Exception as exc:
        raise PdfError("The file could not be read as a PDF.") from exc

    if not pages:
        raise PdfError("No text found. Scanned PDFs need OCR, which is not supported.")
    return pages


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")  # PostgreSQL rejects NUL bytes
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
