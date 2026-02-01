import logging
import os
import math
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .chunking import chunk_text_iter
from .ingest import SUPPORTED_EXTENSIONS, extract_text_from_file
from .qa import QAEngine
from .schemas import AskRequest, AskResponse, MindmapRequest, MindmapResponse
from .vectorstore import VectorStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
INDEX_DIR = DATA_DIR / "index"
FAISS_PATH = INDEX_DIR / "faiss.index"
META_PATH = INDEX_DIR / "meta.json"

app = FastAPI(title="rag-docs-real", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

vector_store = VectorStore(index_path=FAISS_PATH, meta_path=META_PATH)
qa_engine = QAEngine(vector_store)


@app.on_event("startup")
def startup() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    vector_store.load()


@app.post("/upload")
async def upload(file: UploadFile = File(...)) -> JSONResponse:
    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file type.")

    doc_id = uuid.uuid4().hex
    safe_name = os.path.basename(file.filename)
    target_path = UPLOAD_DIR / f"{doc_id}_{safe_name}"

    content = await file.read()
    target_path.write_bytes(content)

    return JSONResponse(
        {
            "doc_id": doc_id,
            "filename": safe_name,
            "path": str(target_path),
        }
    )


@app.post("/index/{doc_id}")
def index_document(doc_id: str) -> JSONResponse:
    matching = list(UPLOAD_DIR.glob(f"{doc_id}_*"))
    if not matching:
        raise HTTPException(status_code=404, detail="Document not found.")

    file_path = matching[0]
    logger.info("Index start doc_id=%s file=%s", doc_id, file_path.name)
    t0 = time.time()
    text = extract_text_from_file(file_path)
    if not text.strip():
        raise HTTPException(status_code=400, detail="Extracted text is empty.")
    logger.info("Text extracted len=%d in %.2fs", len(text), time.time() - t0)

    t1 = time.time()
    chunk_size = 1400
    overlap = 200
    logger.info("Estimating chunks... (chunk_size=%d overlap=%d)", chunk_size, overlap)
    if len(text) <= chunk_size:
        est_chunks = 1
    else:
        step = max(1, chunk_size - overlap)
        est_chunks = 1 + math.ceil((len(text) - chunk_size) / step)
    if est_chunks <= 0:
        raise HTTPException(status_code=400, detail="No chunks created from text.")
    logger.info("Estimated chunks=%d", est_chunks)
    chunk_iter = chunk_text_iter(text, chunk_size=chunk_size, overlap=overlap)
    batch_texts: list[str] = []
    batch_meta: list[dict[str, object]] = []
    batch_size = 64
    max_chunks = 500
    total_chunks = 0
    chunk_id = 0
    batch_idx = 0

    for chunk in chunk_iter:
        batch_texts.append(chunk)
        batch_meta.append({"doc_id": doc_id, "chunk_id": chunk_id, "text": chunk})
        chunk_id += 1

        if len(batch_texts) >= batch_size:
            embeddings = qa_engine._embed_texts(batch_texts)
            vector_store.add(embeddings, batch_meta)
            total_chunks += len(batch_texts)
            batch_idx += 1
            elapsed = time.time() - t1
            rate = total_chunks / elapsed if elapsed > 0 else 0.0
            remaining = max(0, est_chunks - total_chunks)
            eta = remaining / rate if rate > 0 else 0.0
            logger.info(
                "Batch %d indexed size=%d total=%d/%d (%.0f%%) ETA %.0fs",
                batch_idx,
                batch_size,
                total_chunks,
                est_chunks,
                (total_chunks / est_chunks) * 100,
                eta,
            )
            batch_texts = []
            batch_meta = []

        if total_chunks + len(batch_texts) >= max_chunks:
            logger.warning("Max chunks limit reached (%d). Stopping early.", max_chunks)
            break

    if batch_texts and total_chunks < max_chunks:
        embeddings = qa_engine._embed_texts(batch_texts)
        vector_store.add(embeddings, batch_meta)
        total_chunks += len(batch_texts)
        batch_idx += 1
        elapsed = time.time() - t1
        rate = total_chunks / elapsed if elapsed > 0 else 0.0
        remaining = max(0, est_chunks - total_chunks)
        eta = remaining / rate if rate > 0 else 0.0
        logger.info(
            "Batch %d indexed size=%d total=%d/%d (%.0f%%) ETA %.0fs",
            batch_idx,
            len(batch_texts),
            total_chunks,
            est_chunks,
            (total_chunks / est_chunks) * 100,
            eta,
        )

    if total_chunks == 0:
        raise HTTPException(status_code=400, detail="No chunks created from text.")

    logger.info("Chunks created count=%d in %.2fs", total_chunks, time.time() - t1)

    t3 = time.time()
    vector_store.save()
    logger.info("Index saved in %.2fs total=%.2fs", time.time() - t3, time.time() - t0)

    return JSONResponse({"doc_id": doc_id, "chunks_indexed": total_chunks})


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    return qa_engine.answer(
        question=request.question,
        top_k=request.top_k,
        max_context_chunks=request.max_context_chunks,
    )


@app.post("/reset")
def reset_index() -> JSONResponse:
    vector_store.clear()
    return JSONResponse({"status": "ok", "message": "Index cleared."})


@app.post("/mindmap", response_model=MindmapResponse)
def mindmap(request: MindmapRequest) -> MindmapResponse:
    return qa_engine.mindmap(
        doc_id=request.doc_id,
        top_k=request.top_k,
        max_context_chunks=request.max_context_chunks,
    )
