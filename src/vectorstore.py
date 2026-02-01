import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

import faiss
import numpy as np

logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self, index_path: Path, meta_path: Path, dim: int = 384) -> None:
        self.index_path = index_path
        self.meta_path = meta_path
        self.dim = dim
        self.index = faiss.IndexFlatIP(dim)
        self.meta: List[Dict[str, Any]] = []

    def load(self) -> None:
        if self.index_path.exists() and self.meta_path.exists():
            self.index = faiss.read_index(str(self.index_path))
            meta_raw = self.meta_path.read_text(encoding="utf-8")
            self.meta = json.loads(meta_raw)
            logger.info("Loaded FAISS index and metadata.")
        else:
            self.index = faiss.IndexFlatIP(self.dim)
            self.meta = []
            logger.info("Initialized new FAISS index.")

    def save(self) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(self.index_path))
        self.meta_path.write_text(json.dumps(self.meta, ensure_ascii=True, indent=2), encoding="utf-8")
        logger.info("Saved FAISS index and metadata.")

    def add(self, embeddings: np.ndarray, metadatas: List[Dict[str, Any]]) -> None:
        if embeddings.ndim != 2 or embeddings.shape[1] != self.dim:
            raise ValueError("Invalid embedding dimensions.")
        self.index.add(embeddings.astype("float32"))
        self.meta.extend(metadatas)

    def search(self, query_embedding: np.ndarray, top_k: int) -> Tuple[List[float], List[int]]:
        if self.index.ntotal == 0:
            return [], []
        if query_embedding.ndim == 1:
            query_embedding = query_embedding.reshape(1, -1)
        scores, idxs = self.index.search(query_embedding.astype("float32"), top_k)
        return scores[0].tolist(), idxs[0].tolist()

    def clear(self) -> None:
        self.index = faiss.IndexFlatIP(self.dim)
        self.meta = []
        if self.index_path.exists():
            self.index_path.unlink()
        if self.meta_path.exists():
            self.meta_path.unlink()
        logger.info("Cleared FAISS index and metadata.")
