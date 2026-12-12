"""Shared Unicode normalization for catalog and query text."""

import re
import unicodedata


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", text.replace("’", "").replace("'", "")))
