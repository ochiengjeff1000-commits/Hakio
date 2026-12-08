"""Groq client (OpenAI-compatible chat completions). Swappable via AI_CLIENT_CLASS."""
from __future__ import annotations

import json
import re

import requests
from django.conf import settings
from django.utils.module_loading import import_string


class AIError(Exception):
    pass


class BaseAI:
    def is_configured(self) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def chat(self, messages, *, json_mode=False, vision=False, max_tokens=800, temperature=0.2) -> str:  # pragma: no cover
        raise NotImplementedError


class GroqClient(BaseAI):
    def is_configured(self) -> bool:
        return bool(settings.GROQ_API_KEY)

    def chat(self, messages, *, json_mode=False, vision=False, max_tokens=800, temperature=0.2) -> str:
        body = {"model": settings.GROQ_VISION_MODEL if vision else settings.GROQ_MODEL, "messages": messages,
                "temperature": temperature, "max_tokens": max_tokens}
        if json_mode and not vision:
            body["response_format"] = {"type": "json_object"}
        try:
            r = requests.post(f"{settings.GROQ_BASE_URL.rstrip('/')}/chat/completions", json=body, timeout=settings.AI_TIMEOUT,
                              headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}", "Content-Type": "application/json"})
        except requests.RequestException as exc:
            raise AIError(f"network:{exc.__class__.__name__}")
        if r.status_code == 429:
            raise AIError("rate_limited")
        if r.status_code != 200:
            raise AIError(f"http_{r.status_code}")
        try:
            return r.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError):
            raise AIError("bad_response")


def get_client() -> BaseAI:
    return import_string(settings.AI_CLIENT_CLASS)()


def parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in fences or prose; extract the first object. Anything else is an error, never a guess."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        data = json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise AIError("not_json")
        try:
            data = json.loads(m.group(0))
        except ValueError:
            raise AIError("not_json")
    if not isinstance(data, dict):
        raise AIError("not_json")
    return data
