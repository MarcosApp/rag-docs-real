import logging
from typing import List
import re

import numpy as np
from fastapi import HTTPException
from sentence_transformers import SentenceTransformer

from .schemas import AskResponse, MindmapResponse, SourceChunk
from .vectorstore import VectorStore
from .llm import generate

logger = logging.getLogger(__name__)

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class QAEngine:
    def __init__(self, vector_store: VectorStore) -> None:
        self.vector_store = vector_store
        self._model: SentenceTransformer | None = None

    def answer(self, question: str, top_k: int, max_context_chunks: int) -> AskResponse:
        if self.vector_store.index.ntotal == 0:
            raise HTTPException(status_code=400, detail="No index available. Please index documents first.")

        query_embedding = self._embed_texts([question])
        scores, idxs = self.vector_store.search(query_embedding[0], top_k)

        sources: List[SourceChunk] = []
        for score, idx in zip(scores, idxs):
            if idx < 0 or idx >= len(self.vector_store.meta):
                continue
            meta = self.vector_store.meta[idx]
            text = meta.get("text", "")
            sources.append(
                SourceChunk(
                    doc_id=meta.get("doc_id", ""),
                    chunk_id=int(meta.get("chunk_id", -1)),
                    text=_truncate(text, 800),
                    score=float(score),
                )
            )

        confidence = _clamp_0_1(float(np.mean(scores)) if scores else 0.0)

        if confidence < 0.25:
            return AskResponse(
                answer="I don't have enough information in the indexed documents to answer that confidently.",
                confidence=confidence,
                sources=sources,
            )

        context_chunks = sources[:max_context_chunks]
        prompt = _build_prompt(question, context_chunks)
        answer = generate(prompt)

        return AskResponse(answer=answer, confidence=confidence, sources=sources)

    def _embed_texts(self, texts: List[str]) -> np.ndarray:
        if self._model is None:
            # Lazy load to avoid heavy startup cost and reduce memory spikes
            self._model = SentenceTransformer(EMBEDDING_MODEL_NAME)
        return self._model.encode(texts, normalize_embeddings=True, batch_size=8)

    def mindmap(self, doc_id: str, top_k: int, max_context_chunks: int) -> MindmapResponse:
        if self.vector_store.index.ntotal == 0:
            raise HTTPException(status_code=400, detail="No index available. Please index documents first.")

        sources: List[SourceChunk] = []
        for meta in self.vector_store.meta:
            if meta.get("doc_id") != doc_id:
                continue
            text = meta.get("text", "")
            sources.append(
                SourceChunk(
                    doc_id=meta.get("doc_id", ""),
                    chunk_id=int(meta.get("chunk_id", -1)),
                    text=_truncate(text, 800),
                    score=1.0,
                )
            )

        if not sources:
            raise HTTPException(status_code=404, detail="No chunks found for the specified doc_id.")

        # Cap sources to avoid huge prompts
        sources = sorted(sources, key=lambda s: s.chunk_id)
        context_limit = max(1, min(max_context_chunks, top_k))
        context_chunks = sources[:context_limit]
        mermaid = _build_flowchart_from_chunks(context_chunks)

        return MindmapResponse(mermaid=mermaid, sources=sources)


def _build_prompt(question: str, chunks: List[SourceChunk]) -> str:
    context_parts: List[str] = []
    for chunk in chunks:
        label = f"[{chunk.doc_id}:{chunk.chunk_id}]"
        context_parts.append(f"{label}\n{chunk.text}")

    context_str = "\n\n---\n\n".join(context_parts)

    return (
        "Use ONLY the context below to answer the question.\n"
        "If the context is insufficient, say you don't know.\n"
        "Cite sources as [doc_id:chunk_id] at the end of relevant sentences.\n\n"
        f"Context:\n{context_str}\n\n"
        f"Question: {question}\n"
        "Answer:"
    )


def _build_mindmap_prompt(chunks: List[SourceChunk]) -> str:
    context_parts: List[str] = []
    for chunk in chunks:
        label = f"[{chunk.doc_id}:{chunk.chunk_id}]"
        context_parts.append(f"{label}\n{chunk.text}")

    context_str = "\n\n---\n\n".join(context_parts)

    return (
        "Create a Mermaid flowchart with boxes connected by arrows (left to right).\n"
        "Output ONLY the Mermaid code (no code fences, no extra text).\n"
        "Use square-bracket node labels (e.g., A[Label]).\n"
        "Include citations at the end of labels like doc_id:chunk_id (no brackets or parentheses).\n"
        "Prefer 6-12 nodes maximum. Avoid duplicates.\n\n"
        f"Context:\n{context_str}\n\n"
        "Mermaid flowchart:"
    )


def _normalize_flowchart(raw: str) -> str:
    text = raw.strip()
    labels: List[str] = []

    # Extract labels inside brackets or parentheses
    for m in re.finditer(r"\[([^\]]+)\]", text):
        labels.append(m.group(1).strip())
    for m in re.finditer(r"\(([^)]+)\)", text):
        labels.append(m.group(1).strip())

    # Fallback: extract from lines like "A -> B"
    for line in text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith("flowchart"):
            continue
        # Try to capture "X --> Y" raw labels
        if "-->" in line:
            parts = [p.strip() for p in line.split("-->")]
            if len(parts) >= 2:
                labels.extend(parts[:2])

    # Deduplicate while preserving order
    seen = set()
    ordered: List[str] = []
    for label in labels:
        if not label:
            continue
        if label not in seen:
            seen.add(label)
            ordered.append(label)

    if not ordered:
        return "flowchart LR\nA[\"No content\"]"

    lines = ["flowchart TD"]
    for i, label in enumerate(ordered, start=1):
        safe = label.replace('"', "'")
        lines.append(f"N{i}[\"{safe}\"]")
        if i > 1:
            lines.append(f"N{i-1} --> N{i}")
    return "\n".join(lines)


def _build_flowchart_from_chunks(chunks: List[SourceChunk]) -> str:
    # Simple heuristic: take headings/lines from chunks to form nodes
    labels: List[str] = []
    for chunk in chunks:
        for line in chunk.text.splitlines():
            line = line.strip().lstrip("-").strip()
            if not line:
                continue
            if len(line) > 80:
                continue
            labels.append(line)

    # Deduplicate while preserving order
    seen = set()
    ordered: List[str] = []
    for label in labels:
        if label not in seen:
            seen.add(label)
            ordered.append(label)

    if not ordered:
        return "flowchart LR\nA[\"No content\"]"

    lines = ["flowchart LR"]
    for i, label in enumerate(ordered[:12], start=1):
        safe = label.replace('"', "'")
        if len(safe) > 60:
            safe = safe[:57] + "..."
        lines.append(f"N{i}[\"{safe}\"]")
        if i > 1:
            lines.append(f"N{i-1} --> N{i}")
    return "\n".join(lines)


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[:max_len].rstrip() + "..."


def _clamp_0_1(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value
