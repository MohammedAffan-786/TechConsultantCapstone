from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings

# Approximate USD per 1M tokens (input, output) for cost tracking
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gpt-4o-mini": (0.15, 0.60),
    "ollama/llama3.2": (0.0, 0.0),
    "mock-extractive": (0.0, 0.0),
}


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    in_price, out_price = MODEL_PRICING.get(model, (1.0, 5.0))
    return round((input_tokens * in_price + output_tokens * out_price) / 1_000_000, 6)


def parse_json_object(raw: str) -> dict[str, Any] | None:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.S)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                return None
    return None


async def call_claude(
    prompt: str,
    system: str = "",
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.1,
    image_b64: str | None = None,
    image_media_type: str = "image/png",
) -> LLMResponse:
    chosen_model = model or settings.claude_primary_model
    t0 = time.perf_counter()
    content: list[dict[str, Any]] = []
    if image_b64:
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image_media_type,
                    "data": image_b64,
                },
            }
        )
    content.append({"type": "text", "text": prompt})

    payload: dict[str, Any] = {
        "model": chosen_model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": content}],
    }
    if system:
        payload["system"] = system

    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    text = "".join(
        block.get("text", "")
        for block in data.get("content", [])
        if block.get("type") == "text"
    )
    usage = data.get("usage", {})
    in_tok = int(usage.get("input_tokens", 0))
    out_tok = int(usage.get("output_tokens", 0))
    latency = int((time.perf_counter() - t0) * 1000)
    return LLMResponse(
        text=text,
        model=chosen_model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=estimate_cost(chosen_model, in_tok, out_tok),
        latency_ms=latency,
    )


async def call_gemini(
    prompt: str,
    system: str = "",
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.1,
) -> LLMResponse:
    chosen_model = model or settings.gemini_compare_model
    t0 = time.perf_counter()
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{chosen_model}:generateContent?key={settings.gemini_api_key}"
    )
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}

    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

    candidates = data.get("candidates", [])
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    text = "".join(p.get("text", "") for p in parts)
    meta = data.get("usageMetadata", {})
    in_tok = int(meta.get("promptTokenCount", 0))
    out_tok = int(meta.get("candidatesTokenCount", 0))
    latency = int((time.perf_counter() - t0) * 1000)
    return LLMResponse(
        text=text,
        model=chosen_model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=estimate_cost(chosen_model, in_tok, out_tok),
        latency_ms=latency,
    )


async def call_ollama(
    prompt: str,
    system: str = "",
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.1,
) -> LLMResponse:
    chosen_model = model or settings.ollama_model
    t0 = time.perf_counter()
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{settings.ollama_base_url}/api/chat",
            json={
                "model": chosen_model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
            },
        )
        resp.raise_for_status()
        data = resp.json()

    text = str(data.get("message", {}).get("content", "")).strip()
    in_tok = int(data.get("prompt_eval_count", 0))
    out_tok = int(data.get("eval_count", 0))
    latency = int((time.perf_counter() - t0) * 1000)
    return LLMResponse(
        text=text,
        model=f"ollama/{chosen_model}",
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=0.0,
        latency_ms=latency,
    )


async def generate_completion(
    prompt: str,
    system: str = "",
    provider: str = "auto",
    fast: bool = False,
    max_tokens: int = 1024,
) -> LLMResponse | None:
    """Route across Claude (primary), Gemini, Ollama (Llama), or return None for mock fallback."""
    if provider == "mock":
        return None

    if provider in ("auto", "claude") and settings.anthropic_api_key:
        model = settings.claude_fast_model if fast else settings.claude_primary_model
        try:
            return await call_claude(prompt, system=system, model=model, max_tokens=max_tokens)
        except Exception:
            if provider == "claude":
                raise

    if provider in ("auto", "gemini") and settings.gemini_api_key:
        try:
            return await call_gemini(prompt, system=system, max_tokens=max_tokens)
        except Exception:
            if provider == "gemini":
                raise

    if provider in ("auto", "ollama"):
        try:
            return await call_ollama(prompt, system=system, max_tokens=max_tokens)
        except Exception:
            if provider == "ollama":
                raise

    return None


async def describe_image_from_url(
    image_url: str,
    article_title: str,
    alt_text: str = "",
) -> str:
    """Use Claude Vision (or Gemini / deterministic fallback) to describe a help center screenshot."""
    if not settings.anthropic_api_key:
        hint = alt_text.strip() or "UI configuration screenshot"
        return f"Screenshot in '{article_title}': {hint} (source: {image_url.split('/')[-1]})"

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            img_resp = await client.get(image_url, headers={"User-Agent": "Mozilla/5.0"})
            img_resp.raise_for_status()
            ctype = img_resp.headers.get("content-type", "image/png").split(";")[0].strip()
            if ctype not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
                ctype = "image/png"
            b64 = base64.b64encode(img_resp.content).decode("ascii")

        resp = await call_claude(
            prompt=(
                f"This screenshot is from the Brilliant Directories help article '{article_title}' "
                f"(alt text: '{alt_text}'). Describe every visible UI element, menu path, tab, "
                "setting label, toggle, or instruction shown so someone searching for how to use "
                "this feature can find the exact answer."
            ),
            system="You are a technical documentation analyst. Be concise, accurate, and specific.",
            model=settings.claude_fast_model,
            max_tokens=300,
            image_b64=b64,
            image_media_type=ctype,
        )
        return resp.text.strip()
    except Exception:
        hint = alt_text.strip() or "UI configuration screenshot"
        return f"Screenshot in '{article_title}': {hint}"
