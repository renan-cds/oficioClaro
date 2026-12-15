"""Cliente HTTP enxuto e seguro para chamadas à API da Groq."""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
FALLBACK_GROQ_MODELS = (
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
)
GROQ_USER_AGENT = "OficioClaro/1.0"

_SAFE_CODE_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,48}$")
_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL | re.IGNORECASE)
_EXCLUDED_MODEL_PARTS = (
    "whisper",
    "guard",
    "safeguard",
    "orpheus",
    "tts",
    "embed",
    "compound",
    "playai",
    "distil-whisper",
)

_CACHED_WORKING_MODEL: str | None = None


def clean_groq_api_key() -> str:
    """Lê GROQ_API_KEY removendo aspas ou prefixos colados por engano."""
    raw = (os.getenv("GROQ_API_KEY") or "").strip()
    if not raw:
        return ""
    if raw.upper().startswith("GROQ_API_KEY="):
        raw = raw.split("=", 1)[1].strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        raw = raw[1:-1].strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    return raw


def clean_groq_model() -> str:
    raw = (os.getenv("GROQ_MODEL") or "").strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        raw = raw[1:-1].strip()
    return raw or DEFAULT_GROQ_MODEL


def _extract_http_error_code(exc: urllib.error.HTTPError) -> str:
    status = getattr(exc, "code", 0) or 0
    subcode = ""
    try:
        raw = exc.read().decode("utf-8", errors="ignore")[:500]
        data = json.loads(raw)
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            cand = str(err.get("code") or err.get("type") or "").strip()
            if _SAFE_CODE_RE.match(cand):
                subcode = cand
    except Exception:
        pass
    return f"http_{status}:{subcode}" if subcode else f"http_{status}"


def _discover_chat_models(api_key: str, *, timeout: float = 6.0) -> list[str]:
    """Consulta /openai/v1/models na Groq caso os modelos padrão tenham sido rotacionados."""
    req = urllib.request.Request(
        GROQ_MODELS_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "User-Agent": GROQ_USER_AGENT,
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        items = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            return []
        candidates: list[str] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            mid = str(item.get("id") or "").strip()
            if not mid:
                continue
            low = mid.lower()
            if any(part in low for part in _EXCLUDED_MODEL_PARTS):
                continue
            if item.get("active") is False:
                continue
            candidates.append(mid)

        # Prioriza modelos rápidos de produção (gpt-oss-20b, qwen, llama-4, etc.).
        def _rank(mid: str) -> tuple[int, str]:
            low = mid.lower()
            if "gpt-oss-20b" in low:
                return (0, mid)
            if "qwen3" in low:
                return (1, mid)
            if "gpt-oss-120b" in low:
                return (2, mid)
            if "llama-4" in low:
                return (3, mid)
            if "llama" in low:
                return (4, mid)
            return (5, mid)

        candidates.sort(key=_rank)
        return candidates[:4]
    except Exception:
        return []


def _build_request_body(
    *,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
    response_format: dict[str, Any] | None,
) -> dict[str, Any]:
    low = model.lower()
    body: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": messages,
    }
    if low.startswith("openai/gpt-oss-"):
        # Modelos de raciocínio GPT-OSS usam max_completion_tokens e incluem
        # tokens de raciocínio nesse limite; effort="low" + include_reasoning=False
        # mantém latência baixa e garante conteúdo útil.
        body["max_completion_tokens"] = max(max_tokens * 3, 900)
        body["reasoning_effort"] = "low"
        body["include_reasoning"] = False
    elif "qwen3" in low:
        body["max_completion_tokens"] = max(max_tokens * 2, 500)
        body["reasoning_effort"] = "none"
    else:
        body["max_completion_tokens"] = max_tokens

    if response_format:
        body["response_format"] = response_format
    return body


def groq_chat_completion(
    *,
    messages: list[dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 300,
    timeout: float = 15.0,
    response_format: dict[str, Any] | None = None,
) -> tuple[str | None, str | None]:
    """Chama chat/completions na Groq e retorna (texto, codigo_erro_seguro)."""
    global _CACHED_WORKING_MODEL

    api_key = clean_groq_api_key()
    if not api_key:
        return None, "no_key"

    env_model = (os.getenv("GROQ_MODEL") or "").strip().strip("'\"")
    models_to_try: list[str] = []
    for candidate in (env_model, _CACHED_WORKING_MODEL, *FALLBACK_GROQ_MODELS):
        if candidate and candidate not in models_to_try:
            models_to_try.append(candidate)

    tried: set[str] = set()
    discovered_once = False
    last_err: str | None = None
    idx = 0
    while idx < len(models_to_try):
        candidate_model = models_to_try[idx]
        idx += 1
        if candidate_model in tried:
            continue
        tried.add(candidate_model)

        body = _build_request_body(
            model=candidate_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
        )
        req = urllib.request.Request(
            GROQ_CHAT_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": GROQ_USER_AGENT,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            text = (
                (((payload.get("choices") or [{}])[0]).get("message") or {}).get("content")
                or ""
            ).strip()
            if text and "<think>" in text.lower():
                text = _THINK_TAG_RE.sub("", text).strip()
            if not text:
                last_err = "empty_response"
                continue
            _CACHED_WORKING_MODEL = candidate_model
            return text, None
        except urllib.error.HTTPError as exc:
            last_err = _extract_http_error_code(exc)
            logger.warning("Groq API HTTP error (%s) model=%s", last_err, candidate_model)
            if exc.code in (400, 404):
                if _CACHED_WORKING_MODEL == candidate_model:
                    _CACHED_WORKING_MODEL = None
                if idx >= len(models_to_try) and not discovered_once:
                    discovered_once = True
                    for extra in _discover_chat_models(api_key):
                        if extra not in tried and extra not in models_to_try:
                            models_to_try.append(extra)
                continue
            return None, last_err
        except TimeoutError:
            logger.warning("Groq API timeout model=%s", candidate_model)
            return None, "timeout"
        except urllib.error.URLError as exc:
            reason = exc.reason
            code = "timeout" if isinstance(reason, TimeoutError) else "network_error"
            logger.warning("Groq API URL error (%s) model=%s", code, candidate_model)
            return None, code
        except (json.JSONDecodeError, TypeError, ValueError, KeyError):
            return None, "invalid_json"

    return None, last_err or "unknown_error"
