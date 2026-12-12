"""Catalog-fitted lexical retrieval, dense retrieval and learned pairwise scoring."""

from collections import Counter, defaultdict
from itertools import zip_longest

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from backend.schemas import Product

from .embeddings import Reranker
from .preferences import Preferences
from .semantic_search import SemanticIndex
from .text import clean
from .vocabulary import CatalogVocabulary

# Generic shopping words carry no product/occasion meaning on their own.
STOP_WORDS = ENGLISH_STOP_WORDS | {
    "gift",
    "gifts",
    "idea",
    "ideas",
    "occasion",
    "suggest",
}
CANDIDATES_PER_CHANNEL = 24
MIN_DENSE_SIMILARITY = 0.38
MIN_PAIR_LOGIT = -4.0


class Recommender:
    def __init__(
        self,
        products: list[Product],
        semantic: SemanticIndex | None = None,
        reranker: Reranker | None = None,
        vocabulary: CatalogVocabulary | None = None,
    ):
        self.products = products
        self.semantic = semantic
        self.reranker = reranker
        self.vocabulary = vocabulary
        self.labels = [clean(f"{p.title} {p.category}") for p in products]
        repeated = Counter(p.short_description for p in products)
        self.documents = [
            ". ".join(
                dict.fromkeys(
                    filter(
                        None,
                        (
                            p.title,
                            p.category,
                            p.description,
                            p.short_description
                            if repeated[p.short_description] == 1
                            else "",
                            p.brand,
                        ),
                    )
                )
            )
            for p in products
        ]
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b"
        )
        if products:
            self.matrix = self.vectorizer.fit_transform(
                clean(f"{p.title} {doc}") or "product"
                for p, doc in zip(products, self.documents)
            )

    def featured(self) -> list[Product]:
        """Interleave typical products from each catalog category."""
        groups = defaultdict(list)
        for i, product in enumerate(self.products):
            groups[product.category].append(i)
        shelves = []
        for positions in groups.values():
            rows = self.matrix[positions]
            center = np.asarray(rows.mean(axis=0)).ravel()
            typicality = np.asarray(rows @ center).ravel()
            shelves.append(
                [
                    self.products[positions[i]]
                    for i in np.argsort(-typicality, kind="stable")
                ]
            )
        return [p for row in zip_longest(*shelves) for p in row if p is not None]

    def search(self, occasion: str) -> list[Product]:
        return self.rank(Preferences.parse(occasion))

    def rank(self, prefs: Preferences) -> list[Product]:
        phrases = list(
            dict.fromkeys(filter(None, (prefs.query, prefs.event, *prefs.keywords)))
        )
        words = [w for phrase in phrases for w in phrase.split() if w not in STOP_WORDS]
        eligible = np.array(
            [
                i
                for i, p in enumerate(self.products)
                if prefs.permits(p.price, self.labels[i])
            ],
            dtype=int,
        )
        if not eligible.size:
            return []
        if not words:
            if prefs.ceiling is not None or prefs.excluded:
                allowed = {self.products[i].id for i in eligible}
                return [p for p in self.featured() if p.id in allowed]
            return []
        if all(len(set(word)) == 1 and len(word) > 3 for word in words):
            return []
        if self.vocabulary and not prefs.keywords:
            concept = self.vocabulary.match(prefs.event or prefs.query)
            if concept and concept not in phrases and self.semantic:
                source, target = self.semantic.encoder.encode(
                    [prefs.event or prefs.query, concept]
                )
                if source @ target >= 0.30:
                    phrases.append(concept)

        # Retrieve independently for each interpreted concept. A long request should
        # not dilute a specific preference identified by the language model.
        vectors = self.vectorizer.transform(phrases)
        lexical = (self.matrix @ vectors.T).toarray().max(axis=1)
        by_phrase = (
            np.array([self.semantic.scores(q) for q in phrases])
            if self.semantic
            else np.zeros((len(phrases), len(self.products)))
        )
        dense = by_phrase.max(axis=0)
        best = by_phrase.argmax(axis=0)
        pool = set()
        for channel in (lexical, dense):
            order = np.argsort(-channel[eligible], kind="stable")
            pool.update(eligible[order[:CANDIDATES_PER_CHANNEL]])
        candidates = sorted(pool)
        logits = np.full(len(candidates), -np.inf)
        if self.reranker:
            for k in np.unique(best[candidates]):
                rows = [n for n, i in enumerate(candidates) if best[i] == k]
                logits[rows] = self.reranker.scores(
                    f"What is a good gift for {phrases[k]}?",
                    [self.documents[candidates[n]] for n in rows],
                )

        floors = np.maximum(
            MIN_DENSE_SIMILARITY, by_phrase[:, eligible].max(axis=1) - 0.10
        )
        runners = (
            np.partition(by_phrase[:, eligible], -2, axis=1)[:, -2]
            if len(eligible) > 1
            else np.zeros(len(phrases))
        )
        scores = []
        lexical_words = set(words)
        for i, logit in zip(candidates, logits):
            document_words = set(clean(self.documents[i]).split())
            coverage = len(lexical_words & document_words) / len(lexical_words)
            literal = coverage == 1 or (lexical[i] >= 0.12 and coverage >= 0.5)
            exact = any(
                f" {q} " in f" {clean(self.products[i].title)} " for q in phrases
            )
            k = best[i]
            semantic_hit = dense[i] >= floors[k] and (
                self.reranker is None or logit > -7
                or (dense[i] >= .5 and dense[i] - runners[k] >= .1)
            )
            if not (literal or exact or semantic_hit or logit >= MIN_PAIR_LOGIT):
                continue
            pair_score = 1 / (1 + np.exp(-np.clip(logit, -40, 40) / 2))
            score = lexical[i] + dense[i] + pair_score + 0.35 * exact
            scores.append((float(score), self.products[i]))
        scores.sort(key=lambda row: -row[0])
        return [product for _, product in scores]
