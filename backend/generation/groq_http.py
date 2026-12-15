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
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
GROQ_USER_AGENT = "OficioClaro/1.0"

_SAFE_CODE_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,48}$")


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
    raw = (os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip()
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


def groq_chat_completion(
    *,
    messages: list[dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 300,
    timeout: float = 15.0,
    response_format: dict[str, Any] | None = None,
) -> tuple[str | None, str | None]:
    """Chama chat/completions na Groq e retorna (texto, codigo_erro_seguro)."""
    api_key = clean_groq_api_key()
    if not api_key:
        return None, "no_key"

    model = clean_groq_model()
    models_to_try = [model]
    if model != DEFAULT_GROQ_MODEL:
        models_to_try.append(DEFAULT_GROQ_MODEL)

    last_err: str | None = None
    for idx, candidate_model in enumerate(models_to_try):
        body: dict[str, Any] = {
            "model": candidate_model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if response_format:
            body["response_format"] = response_format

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
            if not text:
                return None, "empty_response"
            return text, None
        except urllib.error.HTTPError as exc:
            last_err = _extract_http_error_code(exc)
            logger.warning("Groq API HTTP error (%s) model=%s", last_err, candidate_model)
            # Se um GROQ_MODEL customizado estiver obsoleto, tenta o modelo padrão.
            if idx == 0 and len(models_to_try) > 1 and exc.code in (400, 404):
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
