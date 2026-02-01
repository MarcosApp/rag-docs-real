import logging
import os
from typing import Any, Dict

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

logger = logging.getLogger(__name__)

load_dotenv()

PROVIDER = os.getenv("PROVIDER", "openai").lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")


def generate(prompt: str) -> str:
    if PROVIDER not in {"openai", "openrouter"}:
        raise HTTPException(status_code=500, detail="Invalid LLM provider configuration.")

    if PROVIDER == "openai" and not OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="Missing OPENAI_API_KEY.")
    if PROVIDER == "openrouter" and not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="Missing OPENROUTER_API_KEY.")

    if PROVIDER == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
    else:
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}"}

    payload: Dict[str, Any] = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": "Answer ONLY using the provided context. If insufficient, say you don't know."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }

    try:
        with httpx.Client(timeout=20.0) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else "n/a"
        body = exc.response.text if exc.response is not None else ""
        logger.error("LLM request failed status=%s body=%s", status, body[:2000])
        raise HTTPException(status_code=502, detail="LLM provider error.") from exc
    except httpx.HTTPError as exc:
        logger.exception("LLM request failed.")
        raise HTTPException(status_code=502, detail="LLM provider error.") from exc

    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        logger.exception("Unexpected LLM response format.")
        raise HTTPException(status_code=502, detail="Invalid LLM response format.") from exc
