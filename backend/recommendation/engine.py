"""Combine lexical and dense similarity, intent, occasion cues and diversity."""

from collections import Counter

from sklearn.feature_extraction.text import TfidfVectorizer

from backend.schemas import Product

from .occasions import clean, contains, expand
from .preferences import Preferences
from .semantic_search import SemanticIndex

FILLER = {
    "gift",
    "gifts",
    "ideas",
    "idea",
    "for",
    "the",
    "a",
    "an",
    "my",
    "on",
    "day",
    "happy",
    "party",
    "occasion",
    "please",
    "suggest",
    "best",
    "to",
    "and",
    "of",
}


class Recommender:
    def __init__(self, products: list[Product], semantic: SemanticIndex | None = None):
        self.products = products
        self.semantic = semantic
        self.titles = [clean(p.title) for p in products]
        self.documents = [
            clean(f"{p.title} {p.title} {p.category} {p.description} {p.brand}")
            for p in products
        ]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        if products:
            self.matrix = self.vectorizer.fit_transform(self.documents)

    def search(self, occasion: str) -> list[Product]:
        return self.rank(Preferences.parse(occasion))

    def rank(self, prefs: Preferences) -> list[Product]:
        query = prefs.query
        words = [word for word in query.split() if word not in FILLER]
        aliases, terms = expand(query)
        if prefs.event and not terms:
            aliases, terms = expand(prefs.event)
        if not self.products or not (words or aliases or terms or prefs.keywords):
            return []

        # Both vectors have unit length, so the dot product is cosine similarity.
        vector = self.vectorizer.transform([" ".join([*words, *terms, *prefs.keywords])])
        similarities = (self.matrix @ vector.T).toarray().ravel()
        semantic_query = " ".join([*words, *prefs.keywords])
        dense = self.semantic.scores(semantic_query) if self.semantic and semantic_query else None
        # Require both absolute evidence and proximity to the best semantic hit.
        cutoff = max(0.38, float(dense.max()) - 0.09) if dense is not None else 1
        candidates = []
        for i, product in enumerate(self.products):
            title, doc = self.titles[i], self.documents[i]
            label = f"{title} {clean(product.category)}"
            if not prefs.permits(product.price, label):
                continue
            semantic = float(dense[i]) if dense is not None else 0
            preference = any(contains(label, term) for term in prefs.keywords)
            contextual = semantic >= cutoff and (not terms or len(words) >= 3 or prefs.keywords)
            direct = any(contains(title, alias) for alias in aliases)
            mention = any(contains(doc, alias) for alias in aliases)
            affinity = next(
                (
                    max(0.2, 1 - rank * 0.045)
                    for rank, term in enumerate(terms)
                    if contains(title, term)
                ),
                0,
            )
            literal = not terms and words and all(contains(doc, word) for word in words)
            if not (direct or mention or affinity or preference or contextual or literal):
                continue
            score = (
                3 * direct
                + 1.15 * mention
                + affinity
                + 0.6 * similarities[i]
                + 0.4 * contains(title, query)
                + 0.9 * semantic
                + 1.6 * preference
                + 0.85 * bool(contextual)
                + 0.55 * bool(literal)
            )
            candidates.append((float(score), product))

        # Re-rank greedily to keep many near-identical categories out of the first row.
        seen = Counter()
        ranked = []
        while candidates:
            best = max(
                range(len(candidates)),
                key=lambda i: candidates[i][0] - 0.16 * seen[candidates[i][1].category],
            )
            _, product = candidates.pop(best)
            seen[product.category] += 1
            ranked.append(product)
        return ranked
