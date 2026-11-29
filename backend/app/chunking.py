from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    page_number: int
    chunk_index: int
    content: str


def split_text(text: str, size: int, overlap: int) -> list[str]:
    """Split text into pieces of at most `size` characters that overlap.

    A cut is made at the last paragraph, line, sentence or word break in the
    second half of the window, so that words are not split in the middle.
    """
    if overlap >= size // 2:
        raise ValueError("overlap must be smaller than half of size")

    pieces = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            for separator in ("\n\n", "\n", ". ", " "):
                cut = text.rfind(separator, start + size // 2, end)
                if cut != -1:
                    end = cut + len(separator)
                    break
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = end - overlap
        # Move forward to the next word so a chunk does not begin mid-word.
        space = text.find(" ", start, end)
        if space != -1:
            start = space + 1
    return pieces


def chunk_pages(pages: list[tuple[int, str]], size: int, overlap: int) -> list[Chunk]:
    """Chunk each page on its own, so every chunk has exactly one page number."""
    chunks: list[Chunk] = []
    for page_number, text in pages:
        for piece in split_text(text, size, overlap):
            chunks.append(Chunk(page_number, len(chunks), piece))
    return chunks
