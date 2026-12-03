"""Integração opcional com Ollama (geração local, custo R$ 0,00)."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from backend.generation.prompts import SYSTEM_PROMPT, build_user_prompt

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODEL = os.getenv("OFICIO_CLARO_OLLAMA_MODEL", "tinyllama")


class LLMUnavailableError(RuntimeError):
    pass


def ollama_available(base_url: str = DEFAULT_OLLAMA_URL) -> bool:
    try:
        root = base_url.replace("/api/chat", "/api/tags")
        response = httpx.get(root, timeout=2.0)
        return response.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def polish_answer_with_ollama(
    question: str,
    draft: dict[str, Any],
    *,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
) -> str | None:
    """Reescreve só o texto da resposta; fatos e atos vêm do motor determinístico."""
    answer = (draft.get("answer") or "").strip()
    if not answer:
        return None
    acts = draft.get("acts") or []
    act_lines = []
    for act in acts[:3]:
        label = " ".join(
            part for part in (act.get("act_type"), act.get("act_number")) if part
        )
        act_lines.append(
            f"- {label or 'Ato'} | ed. {act.get('edition')} p. {act.get('page_number')}"
        )
    user = (
        f"Pergunta: {question}\n"
        f"Status: {draft.get('status')}\n"
        f"Rascunho (não altere fatos):\n{answer}\n"
    )
    if act_lines:
        user += "\nAtos validados (não invente outros):\n" + "\n".join(act_lines)
    user += (
        "\nReescreva em português claro, 2–4 frases, cite página/edição quando houver. "
        "Não invente números, datas ou atos."
    )
    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 160},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ],
    }
    try:
        response = httpx.post(base_url, json=payload, timeout=90.0)
        response.raise_for_status()
        text = (response.json().get("message") or {}).get("content", "").strip()
        return text or None
    except Exception:  # noqa: BLE001
        return None


_ALLOWED_LLM_STATUS = frozenset(
    {"found", "ambiguous", "not_found", "needs_clarification", "error"}
)


def llm_structured_response_sane(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    if raw.get("status") not in _ALLOWED_LLM_STATUS:
        return False
    if not isinstance(raw.get("answer"), str):
        return False
    if not isinstance(raw.get("acts"), list):
        return False
    return True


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
