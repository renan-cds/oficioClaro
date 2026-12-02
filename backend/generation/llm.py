"""Integração opcional com Ollama (geração local, custo R$ 0,00)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from backend.generation.prompts import SYSTEM_PROMPT, build_user_prompt

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODEL = "llama3.2"


class LLMUnavailableError(RuntimeError):
    pass


def ollama_available(base_url: str = DEFAULT_OLLAMA_URL) -> bool:
    try:
        root = base_url.replace("/api/chat", "/api/tags")
        response = httpx.get(root, timeout=2.0)
        return response.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def generate_with_ollama(
    question: str,
    evidences: list[dict[str, Any]],
    *,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
) -> dict[str, Any]:
    if not evidences:
        return {
            "status": "not_found",
            "answer": (
                "Não encontrei evidência suficiente no corpus indexado do "
                "Diário Oficial do Município de Bauru."
            ),
            "acts": [],
            "confidence": "none",
            "refusal_reason": "no_evidence",
            "scope_note": "DOM Bauru — corpus da etapa 1",
        }

    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(question, evidences)},
        ],
    }
    try:
        response = httpx.post(base_url, json=payload, timeout=120.0)
        response.raise_for_status()
        content = response.json()["message"]["content"]
        return json.loads(content)
    except Exception as exc:  # noqa: BLE001
        raise LLMUnavailableError(str(exc)) from exc
