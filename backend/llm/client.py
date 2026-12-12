"""Restricted, server-side Grok client. Never forward catalog data or API errors."""

import logging
import os
import time
from threading import BoundedSemaphore

import httpx

from .prompts import SYSTEM, Intent

# ENDPOINT = "https://api.x.ai/v1/chat/completions"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"

class Grok:
    def __init__(self, key: str, model: str, enabled: bool = True, *, transport=None):
        self.model = model
        self._key = key.strip()
        self._state = "ready"
        if not enabled:
            self._state = "disabled"
        elif not self._key:
            self._state = "missing_key"
        elif self._key.startswith("grok_"):
            self._state = "cursor_key"
        self._next_try = 0.0
        self._slots = BoundedSemaphore(2)
        self._cache: dict[str, Intent] = {}
        self._client = httpx.Client(
            timeout=httpx.Timeout(12, connect=4),
            transport=transport,
            follow_redirects=False,
        )

    @classmethod
    def from_env(cls):
        from backend.config import enabled

        return cls(
            os.getenv("GROKAPI") or os.getenv("XAI_API_KEY", ""),
            os.getenv("GROK_MODEL") or "openai/gpt-oss-20b",
            enabled("GIFTIFY_LLM"),
        )

    @property
    def status(self):
        if self._next_try > time.monotonic():
            return "cooldown"
        return self._state

    def close(self):
        self._client.close()

    def interpret(self, query: str) -> tuple[Intent | None, str]:
        key = " ".join(query.casefold().split())
        if key in self._cache:
            return self._cache[key], "used"
        status = self.status
        if status != "ready":
            return None, status
        if not self._slots.acquire(blocking=False):
            return None, "busy"
        try:
            response = self._client.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._key}"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": query},
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": 650,
                    "reasoning_effort": "low",
                    "temperature": 0,
                },
            )
            if response.status_code >= 400:
                self._next_try = time.monotonic() + 60
                return None, {
                    400: "bad_request",
                    401: "unauthorized",
                    402: "credits",
                    403: "forbidden",
                    429: "rate_limited",
                }.get(response.status_code, "unavailable")
            content = response.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                return None, "invalid_response"
            content = content.strip()
            if content.startswith("```"):
                lines = content.splitlines()
                if len(lines) >= 3 and lines[-1].strip().startswith("```"):
                    content = "\n".join(lines[1:-1]).strip()
            intent = Intent.model_validate_json(content)
            if not any(
                [
                    intent.occasion,
                    intent.keywords,
                    intent.exclude,
                    intent.max_price is not None,
                ]
            ):
                return None, "no_intent"
            if len(self._cache) < 512:
                self._cache[key] = intent
                return intent, "used"
        except httpx.HTTPError:
            self._next_try = time.monotonic() + 30
            return None, "unavailable"
        except (ValueError, KeyError, IndexError, TypeError) as error:
            logging.getLogger(__name__).warning("Grok parse failed: %r | %s", error, response.text)
            return None, "invalid_response"
        finally:
            self._slots.release()
