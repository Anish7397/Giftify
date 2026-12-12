"""Resolve explicit price limits and product exclusions before ranking."""

import re
from dataclasses import dataclass

from backend.llm.prompts import Intent

from .text import clean

AMOUNT = re.compile(
    r"(?:(?:\b(?:under|below|less than|up to|upto|max(?:imum)?|within|budget(?: of)?)\s*:?\s*|<=?\s*)"
    r"(?:₹|inr|rs\.?)?\s*|(?:₹|inr\b|\brs\.?)\s*)"
    r"(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", re.IGNORECASE
)
EXCLUDE = re.compile(r"\b(?:no|without|avoid|except|excluding)\s+([a-zA-Z]+)", re.IGNORECASE)


@dataclass(frozen=True)
class Preferences:
    query: str
    event: str
    keywords: tuple[str, ...]
    excluded: tuple[str, ...]
    ceiling: float | None

    @classmethod
    def parse(cls, text: str, intent: Intent | None = None):
        prices = []
        for match in AMOUNT.finditer(text):
            amount = float(match[1].replace(",", "")) * (1000 if match[2] else 1)
            if match[0].lower().startswith(("under", "below", "less than")) or (
                match[0].startswith("<") and not match[0].startswith("<=")
            ):
                amount = round(amount - .01, 2)
            prices.append(amount)
        if intent and intent.max_price is not None:
            prices.append(intent.max_price)
        excluded = [clean(word) for word in EXCLUDE.findall(text)]
        if intent:
            excluded.extend(clean(word) for word in intent.exclude)
        return cls(
            query=clean(EXCLUDE.sub(" ", AMOUNT.sub(" ", text))),
            event=clean(intent.occasion) if intent and intent.occasion else "",
            keywords=tuple(clean(word) for word in intent.keywords if clean(word)) if intent else (),
            excluded=tuple(dict.fromkeys(w for w in excluded if w)),
            ceiling=min(prices) if prices else None,
        )

    def permits(self, price: float | None, title_category: str) -> bool:
        if self.ceiling is not None and (price is None or price > self.ceiling):
            return False
        return not any(
            re.search(r"\b" + re.escape(word.removesuffix("s")) + r"s?\b", title_category)
            for word in self.excluded
        )
