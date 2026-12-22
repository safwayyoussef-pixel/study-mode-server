"""Model calls. Each call is a brand new conversation with no tools."""
import json
import os
import time

import httpx

# USD per million tokens (input, output), Dec 2026. Checked on vendor pages, except
# claude-haiku-5-5, which comes from third-party listings.
PRICES = {
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "gpt-6.2-sol": (2.0, 10.0),
    "gpt-6-luna": (0.10, 0.50),
}
DEFAULT_MODEL = {"anthropic": "claude-sonnet-5-6", "openai": "gpt-6.2-sol"}


class ModelError(RuntimeError):
    pass


class LLM:
    def __init__(self, provider: str, model: str | None = None, transport=None):
        if provider not in DEFAULT_MODEL:
            raise ModelError("Provider must be 'anthropic' or 'openai'.")
        self.provider = provider
        self.model = model or DEFAULT_MODEL[provider]
        self.key_name = "ANTHROPIC_API_KEY" if provider == "anthropic" else "OPENAI_API_KEY"
        self.client = httpx.Client(timeout=240, transport=transport)

    def ready(self) -> bool:
        return bool(os.environ.get(self.key_name))

    def __call__(self, role: str, system: str, user: str) -> tuple[str, dict]:
        key = os.environ.get(self.key_name)
        if not key:
            raise ModelError(f"{self.key_name} is not set on the server.")
        if self.provider == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
            body = {"model": self.model, "max_tokens": 16000, "system": system,
                    "messages": [{"role": "user", "content": user}]}
        else:
            url = "https://api.openai.com/v1/responses"
            headers = {"Authorization": f"Bearer {key}"}
            body = {"model": self.model, "max_output_tokens": 16000, "instructions": system,
                    "input": user, "store": False}
        for attempt in range(3):
            try:
                r = self.client.post(url, headers=headers, json=body)
            except httpx.HTTPError as exc:
                if attempt == 2:
                    raise ModelError(f"{self.provider} request failed: {type(exc).__name__}")
            else:
                if r.status_code == 200:
                    return self._parse(r.json())
                if r.status_code not in (429, 500, 502, 503, 529) or attempt == 2:
                    raise ModelError(f"{self.provider} API returned HTTP {r.status_code}.")
            time.sleep(2 ** attempt * 2)
        raise ModelError("unreachable")

    def _parse(self, data: dict) -> tuple[str, dict]:
        usage = data.get("usage") or {}
        u = {"model": self.model, "in": usage.get("input_tokens", 0),
             "out": usage.get("output_tokens", 0)}
        if self.provider == "anthropic":
            if data.get("stop_reason") in ("max_tokens", "refusal"):
                raise ModelError(f"Model stopped early: {data['stop_reason']}")
            text = "".join(b.get("text", "") for b in data.get("content", [])
                           if b.get("type") == "text")
        else:
            if data.get("status") != "completed":
                raise ModelError(f"Model response status: {data.get('status')}")
            text = "".join(c.get("text", "") for item in data.get("output", [])
                           if item.get("type") == "message"
                           for c in item.get("content", []) if c.get("type") == "output_text")
        return text, u


def parse_json(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object")
    obj, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(obj, dict):
        raise ValueError("not an object")
    return obj


def cost(usage: list[dict]) -> dict:
    tin = sum(u["in"] for u in usage)
    tout = sum(u["out"] for u in usage)
    known = all(u["model"] in PRICES for u in usage)
    usd = sum(u["in"] * PRICES[u["model"]][0] + u["out"] * PRICES[u["model"]][1]
              for u in usage if u["model"] in PRICES) / 1e6
    return {"calls": len(usage), "input_tokens": tin, "output_tokens": tout,
            "usd_estimate": round(usd, 4) if known else None}
