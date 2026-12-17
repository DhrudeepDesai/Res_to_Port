"""Optional LLM-based parsing (Gemini, OpenAI or Anthropic), called over plain HTTPS.

Enabled only when LLM_PROVIDER and the matching API key are set. Any failure
(network, bad JSON, schema mismatch) raises LLMError so the caller can fall
back to the rule-based parser; the upload never fails because of the LLM.
"""
from __future__ import annotations

import json
import logging
import re

import requests
from pydantic import ValidationError

from ..config import Config
from ..models import Profile

log = logging.getLogger(__name__)

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-5-5",
}

SCHEMA_HINT = {
    "name": "string|null",
    "headline": "string|null  (professional title exactly as written, e.g. 'Full Stack Developer')",
    "summary": "string|null  (only if the resume has a summary/objective/about text)",
    "contact": {"email": "string|null", "phone": "string|null", "location": "string|null",
                "linkedin": "url|null", "github": "profile url|null", "website": "url|null",
                "other_links": [{"label": "string", "url": "url"}]},
    "education": [{"institution": "string", "degree": "string|null", "dates": "string|null",
                   "score": "string|null (CGPA/percentage as written)", "location": "string|null",
                   "details": ["string"]}],
    "experience": [{"title": "string", "organization": "string|null", "dates": "string|null",
                    "location": "string|null", "highlights": ["string"]}],
    "projects": [{"name": "string", "description": "string|null", "tech": ["string"], "link": "url|null",
                  "dates": "string|null", "highlights": ["string"]}],
    "skills": [{"category": "string|null", "items": ["string"]}],
    "certifications": ["string"],
    "achievements": ["string  (awards, competitions, positions of responsibility)"],
}

PROMPT = """You extract structured data from resume text for a portfolio website.
Return ONLY a JSON object with exactly this shape:
{schema}

Rules:
- Copy facts from the resume only. Never invent, infer or embellish anything.
- If something is missing, use null or an empty list.
- Keep bullet points as written (you may fix broken line-wrapping and spacing).
- Keep dates as written (e.g. "Jun 2024 – Aug 2024").

RESUME TEXT:
\"\"\"
{text}
\"\"\"
"""


class LLMError(RuntimeError):
    pass


def llm_enabled(cfg: Config) -> bool:
    return cfg.llm_provider in DEFAULT_MODELS and bool(_api_key(cfg))


def _api_key(cfg: Config) -> str:
    return {"gemini": cfg.gemini_api_key, "openai": cfg.openai_api_key,
            "anthropic": cfg.anthropic_api_key}.get(cfg.llm_provider, "")


def parse_with_llm(text: str, cfg: Config) -> Profile:
    prompt = PROMPT.format(schema=json.dumps(SCHEMA_HINT, indent=1), text=text[:20000])
    model = cfg.llm_model or DEFAULT_MODELS[cfg.llm_provider]
    try:
        raw = _CALLERS[cfg.llm_provider](prompt, model, _api_key(cfg), cfg.llm_timeout)
    except requests.RequestException as exc:
        raise LLMError(f"LLM request failed: {exc.__class__.__name__}") from exc
    try:
        data = json.loads(_extract_json(raw))
        return Profile.model_validate(data)
    except (ValueError, ValidationError) as exc:
        raise LLMError("LLM returned data that did not match the profile schema") from exc


def _extract_json(raw: str) -> str:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in LLM response")
    return raw[start:end + 1]


def _post(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    if resp.status_code >= 400:
        log.warning("LLM HTTP %s: %s", resp.status_code, resp.text[:300])
        raise requests.HTTPError(f"HTTP {resp.status_code}")
    return resp.json()


def _call_gemini(prompt: str, model: str, key: str, timeout: int) -> str:
    data = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {"contents": [{"parts": [{"text": prompt}]}],
         "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}},
        {"x-goog-api-key": key, "Content-Type": "application/json"}, timeout)
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise LLMError("Unexpected Gemini response") from exc


def _call_openai(prompt: str, model: str, key: str, timeout: int) -> str:
    data = _post(
        "https://api.openai.com/v1/chat/completions",
        {"model": model, "temperature": 0, "response_format": {"type": "json_object"},
         "messages": [{"role": "user", "content": prompt}]},
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, timeout)
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise LLMError("Unexpected OpenAI response") from exc


def _call_anthropic(prompt: str, model: str, key: str, timeout: int) -> str:
    data = _post(
        "https://api.anthropic.com/v1/messages",
        {"model": model, "max_tokens": 4096, "temperature": 0,
         "messages": [{"role": "user", "content": prompt}]},
        {"x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}, timeout)
    try:
        return "".join(block.get("text", "") for block in data["content"])
    except (KeyError, TypeError) as exc:
        raise LLMError("Unexpected Anthropic response") from exc


_CALLERS = {"gemini": _call_gemini, "openai": _call_openai, "anthropic": _call_anthropic}
