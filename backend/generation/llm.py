"""Integração opcional com Ollama (geração local, custo R$ 0,00)."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.generation.prompts import SYSTEM_PROMPT, build_user_prompt

DEFAULT_MODEL = os.getenv("OFICIO_CLARO_OLLAMA_MODEL", "tinyllama")


def ollama_base_url() -> str:
    """
    URL do chat Ollama.
    Padrão: processo local. Em VM pequena (Fly 2GB) deixe AUTO_LLM=0 e,
    se quiser texto polido, aponte OFICIO_CLARO_OLLAMA_URL para outra máquina.
    """
    raw = (os.getenv("OFICIO_CLARO_OLLAMA_URL") or "").strip()
    if not raw:
        return "http://127.0.0.1:11434/api/chat"
    if raw.endswith("/api/chat"):
        return raw
    return raw.rstrip("/") + "/api/chat"


def _tags_url(chat_url: str) -> str:
    if chat_url.endswith("/api/chat"):
        return chat_url[: -len("/api/chat")] + "/api/tags"
    parsed = urlparse(chat_url)
    return f"{parsed.scheme}://{parsed.netloc}/api/tags"


class LLMUnavailableError(RuntimeError):
    pass


def llm_mode() -> str:
    """
    off | polish | full
    - off: nunca chama Ollama (padrão na Fly)
    - polish: só reescreve o texto da resposta determinística
    - full: tenta JSON estruturado e cai para polish
    """
    explicit = (os.getenv("OFICIO_CLARO_LLM_MODE") or "").strip().lower()
    if explicit in {"off", "polish", "full"}:
        return explicit
    if os.getenv("OFICIO_CLARO_AUTO_LLM", "0") == "1":
        return "polish"
    return "off"


def ollama_available(base_url: str | None = None) -> bool:
    return ollama_status(base_url=base_url)["available"]


def ollama_status(base_url: str | None = None) -> dict[str, Any]:
    """Diagnóstico honesto para /api/health e ops."""
    mode = llm_mode()
    chat = base_url or ollama_base_url()
    info: dict[str, Any] = {
        "available": False,
        "mode": mode,
        "url": chat,
        "model": DEFAULT_MODEL,
        "reason": None,
    }
    if mode == "off":
        info["reason"] = (
            "OFICIO_CLARO_AUTO_LLM=0 / LLM_MODE=off — busca não depende de LLM; "
            "Fly free (2GB + auto-stop) não comporta Ollama sempre ligado."
        )
        return info
    try:
        response = httpx.get(_tags_url(chat), timeout=2.0)
        if response.status_code != 200:
            info["reason"] = f"tags HTTP {response.status_code}"
            return info
        info["available"] = True
        info["reason"] = "ok"
        return info
    except Exception as exc:  # noqa: BLE001
        info["reason"] = f"unreachable: {exc}"
        return info


def polish_answer_with_ollama(
    question: str,
    draft: dict[str, Any],
    *,
    model: str = DEFAULT_MODEL,
    base_url: str | None = None,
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
        response = httpx.post(
            base_url or ollama_base_url(), json=payload, timeout=90.0
        )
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
    base_url: str | None = None,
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
        response = httpx.post(
            base_url or ollama_base_url(), json=payload, timeout=120.0
        )
        response.raise_for_status()
        content = response.json()["message"]["content"]
        return json.loads(content)
    except Exception as exc:  # noqa: BLE001
        raise LLMUnavailableError(str(exc)) from exc
