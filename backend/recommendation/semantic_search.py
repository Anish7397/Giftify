"""Exact nearest-neighbor search over the active catalog using FAISS."""

import hashlib
from pathlib import Path

import numpy as np

from backend.config import INDEX_DIR
from backend.schemas import Product

from .embeddings import REVISION, Encoder


def _product_text(product: Product) -> str:
    return f"{product.title}. {product.category}. {product.description}"


def _catalog_digest(texts: list[str]) -> str:
    hasher = hashlib.sha256(REVISION.encode("utf-8"))
    for text in texts:
        hasher.update(b"\0")
        hasher.update(text.encode("utf-8"))
    return hasher.hexdigest()


class SemanticIndex:
    """FAISS IndexFlatIP index over L2-normalized MiniLM product embeddings."""

    def __init__(self, products: list[Product], index_dir: Path | None = INDEX_DIR):
        import faiss

        self.encoder = Encoder()
        texts = [_product_text(p) for p in products]
        if not texts:
            self.index = faiss.IndexFlatIP(384)
            return

        digest = _catalog_digest(texts)
        if index_dir is not None:
            index_path = index_dir / "catalog.faiss"
            digest_path = index_dir / "catalog.sha256"
            if (
                index_path.is_file()
                and digest_path.is_file()
                and digest_path.read_text(encoding="utf-8").strip() == digest
            ):
                cached = faiss.read_index(str(index_path))
                if cached.ntotal == len(texts):
                    self.index = cached
                    return

        vectors = self.encoder.encode(texts)
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

        if index_dir is not None:
            index_dir.mkdir(parents=True, exist_ok=True)
            faiss.write_index(self.index, str(index_dir / "catalog.faiss"))
            (index_dir / "catalog.sha256").write_text(digest, encoding="utf-8")

    def scores(self, query: str) -> np.ndarray:
        if self.index.ntotal == 0 or not query.strip():
            return np.zeros(self.index.ntotal, dtype=np.float32)
        distances, positions = self.index.search(self.encoder.encode([query]), self.index.ntotal)
        aligned = np.zeros(self.index.ntotal, dtype=np.float32)
        aligned[positions[0]] = distances[0]
        return aligned
