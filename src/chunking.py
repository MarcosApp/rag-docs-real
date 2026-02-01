from typing import Iterator, List


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> List[str]:
    return list(chunk_text_iter(text, chunk_size, overlap))


def chunk_text_iter(text: str, chunk_size: int = 900, overlap: int = 150) -> Iterator[str]:
    if not text:
        return

    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        start = max(0, end - overlap)

        if start >= text_len:
            break
