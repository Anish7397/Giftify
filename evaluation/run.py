"""Run a small, offline retrieval benchmark. Start with python -m evaluation.run."""

import json
import math
from pathlib import Path

from backend.config import CATALOG
from backend.recommendation.embeddings import Reranker
from backend.recommendation.engine import Recommender
from backend.recommendation.semantic_search import SemanticIndex
from backend.recommendation.vocabulary import CatalogVocabulary
from backend.utils.data_loader import load_products


def evaluate(engine, cases, k):
    totals = [0.0, 0.0, 0.0]
    catalog = {p.title for p in engine.products}
    for case in cases:
        relevant = set(case["relevant"])
        if not relevant or not relevant <= catalog:
            raise ValueError(f"Review catalog labels for {case['query']!r}")
        ranked = engine.search(case["query"])[:k]
        # Score each judged title once if vendors list duplicate titles.
        seen = set()
        hits = []
        for position, product in enumerate(ranked, 1):
            if product.title in relevant and product.title not in seen:
                hits.append(position)
                seen.add(product.title)
        dcg = sum(1 / math.log2(i + 1) for i in hits)
        ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
        totals[0] += len(hits) / k
        totals[1] += len(hits) / len(relevant)
        totals[2] += dcg / ideal
    return [round(value / len(cases), 3) for value in totals]


if __name__ == "__main__":
    products = load_products(CATALOG)
    cases = json.loads(Path(__file__).with_name("queries.json").read_text(encoding="utf-8"))
    baseline = Recommender(products)
    hybrid = Recommender(products, SemanticIndex(products), Reranker(), CatalogVocabulary(products))
    print(f"{len(cases)} manually judged queries, {len(products)} products")
    print("System   Precision@3   Recall@3   nDCG@3")
    for name, engine in [("Lexical", baseline), ("Hybrid", hybrid)]:
        print(name, *evaluate(engine, cases, 3), sep="    ")
