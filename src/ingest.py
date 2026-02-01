import logging
from pathlib import Path
from typing import Set

import pandas as pd
from fastapi import HTTPException
from pypdf import PdfReader

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: Set[str] = {".pdf", ".txt", ".md", ".csv"}


def extract_text_from_file(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file type.")

    if ext == ".pdf":
        return _extract_pdf(file_path)
    if ext in {".txt", ".md"}:
        return _extract_text(file_path)
    if ext == ".csv":
        return _extract_csv(file_path)

    raise HTTPException(status_code=415, detail="Unsupported file type.")


def _extract_pdf(file_path: Path) -> str:
    try:
        reader = PdfReader(str(file_path))
        pages_text = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages_text).strip()
    except Exception as exc:
        logger.exception("Failed to read PDF: %s", file_path)
        raise HTTPException(status_code=400, detail="Failed to extract PDF text.") from exc


def _extract_text(file_path: Path) -> str:
    try:
        return file_path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        logger.exception("Failed to read text file: %s", file_path)
        raise HTTPException(status_code=400, detail="Failed to read text file.") from exc


def _extract_csv(file_path: Path) -> str:
    try:
        df = pd.read_csv(file_path)
        return df.to_csv(index=False).strip()
    except Exception as exc:
        logger.exception("Failed to read CSV file: %s", file_path)
        raise HTTPException(status_code=400, detail="Failed to read CSV file.") from exc
