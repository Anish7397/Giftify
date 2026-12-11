"""Exact nearest-neighbor search over the active catalog."""

import numpy as np

from backend.schemas import Product
from .embeddings import Encoder


class SemanticIndex:
    def __init__(self, products: list[Product]):
        import faiss

        self.encoder = Encoder()
        vectors = self.encoder.encode([
            f"{p.title}. {p.category}. {p.description}" for p in products
        ])
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

    def scores(self, query: str) -> np.ndarray:
        distances, positions = self.index.search(self.encoder.encode([query]), self.index.ntotal)
        aligned = np.zeros(self.index.ntotal, dtype=np.float32)
        aligned[positions[0]] = distances[0]
        return aligned
