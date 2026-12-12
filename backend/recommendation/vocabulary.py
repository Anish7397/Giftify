"""Link free-form queries to terms drawn from the current product titles."""

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from backend.schemas import Product

from .embeddings import VOCAB_DIR, VOCAB_FILES, Encoder
from .text import clean


class CatalogVocabulary:
    def __init__(self, products: list[Product]):
        self.encoder = Encoder(VOCAB_DIR, VOCAB_FILES, pad_token="<pad>")
        self.terms = sorted(
            {
                word
                for product in products
                for word in clean(product.title).split()
                if len(word) > 2 and word not in ENGLISH_STOP_WORDS
            }
        )
        self.matrix = self.encoder.encode([f"passage: {term}" for term in self.terms])

    def match(self, query: str) -> str | None:
        if len(self.terms) < 2 or not query:
            return None
        # The multilingual tokenizer is case sensitive, including for event names.
        text = query.capitalize() if len(query.split()) == 1 else query
        scores = self.matrix @ self.encoder.encode([f"query: {text}"])[0]
        first, second = np.argsort(-scores, kind="stable")[:2]
        # E5 cosine values cluster closely. Require a clear lead over alternatives.
        if scores[first] >= 0.84 and scores[first] - scores[second] >= 0.012:
            return self.terms[first]
        return None
