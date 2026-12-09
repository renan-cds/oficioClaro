"""Reescrita de perguntas em tom de chat → termos de busca.

1) Limpeza determinística (sempre).
2) Opcional: Groq (GROQ_API_KEY) para frases longas/ambíguas.
A chave nunca deve ir no código — só em secret/env da app.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from backend.retrieval.match_policy import (
    GENERIC_LEGAL,
    STOPWORDS,
    distinctive_tokens,
    normalize,
    query_tokens,
)

# Prefácios conversacionais comuns em PT.
_CHAT_PREFIXES = [
    r"me\s+fala(?:r)?(?:\s+de|\s+sobre|\s+a\s+respeito\s+de)?",
    r"me\s+explica(?:r)?(?:\s+sobre)?",
    r"me\s+mostra(?:r)?",
    r"diga\s+mais(?:\s+sobre|\s+do|\s+da|\s+de|\s+a\s+respeito\s+de|\s+publico|\s+público)?",
    r"diz\s+mais(?:\s+sobre|\s+do|\s+da|\s+de)?",
    r"fale\s+mais(?:\s+sobre|\s+do|\s+da|\s+de)?",
    r"quero(?:\s+ver|\s+encontrar|\s+buscar|\s+saber)?(?:\s+os|\s+as|\s+o|\s+a)?",
    r"preciso(?:\s+de|\s+dos|\s+das|\s+encontrar|\s+buscar)?",
    r"busca(?:r)?(?:\s+por|\s+sobre)?",
    r"procure(?:\s+por)?",
    r"acha(?:r)?(?:\s+para\s+mim)?",
    r"tem\s+(?:algo|algum|alguma|documento|arquivos?)\s+(?:sobre|de|relacionad[oa]s?\s+a[o]?)?",
    r"arquivos?\s+relacionad[oa]s?\s+a[o]?",
    r"documentos?\s+relacionad[oa]s?\s+a[o]?",
    r"informa(?:c|ç)(?:a|ã)o(?:es|ões)?\s+(?:sobre|de)",
    r"fala(?:r)?\s+(?:de|sobre)",
    r"sobre\s+",
]

_CHAT_FILLERS = frozenset(
    {
        "fala",
        "falar",
        "fale",
        "diga",
        "dizer",
        "diz",
        "mais",
        "publico",
        "público",
        "quero",
        "precisa",
        "preciso",
        "arquivo",
        "arquivos",
        "documento",
        "documentos",
        "relacionado",
        "relacionada",
        "relacionados",
        "relacionadas",
        "respeito",
        "mostra",
        "mostrar",
        "explica",
        "explicar",
        "busca",
        "buscar",
        "procure",
        "procurar",
        "acha",
        "achar",
        "algo",
        "algum",
        "alguma",
        "sobre",
        "voce",
        "você",
        "pode",
        "poderia",
        "gostaria",
        "ver",
        "encontrar",
        "saber",
        "tem",
        "ter",
        "mim",
        "aqui",
        "ai",
        "aí",
        "por",
        "favor",
        "pf",
        "pfv",
        "obrigado",
        "obrigada",
        "servidora",
        "servidor",
        "funcionario",
        "funcionaria",
        "funcionário",
        "funcionária",
    }
)

_PREFIX_RE = re.compile(
    r"^\s*(?:" + "|".join(f"(?:{_p})" for _p in _CHAT_PREFIXES) + r")\s+",
    re.IGNORECASE,
)
_PUNCT_RE = re.compile(r"[^\w\s/.-]+", re.UNICODE)
_MULTI_SPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class RewriteResult:
    original: str
    query: str
    method: str  # identity | deterministic | groq
    changed: bool


def _strip_punct(text: str) -> str:
    # Mantém / e . para atos tipo 11.579/2017
    cleaned = _PUNCT_RE.sub(" ", text or "")
    return _MULTI_SPACE.sub(" ", cleaned).strip()


def _drop_chat_tokens(text: str) -> str:
    tokens = []
    for raw in text.split():
        t = normalize(raw)
        if not t:
            continue
        if t in STOPWORDS or t in _CHAT_FILLERS:
            continue
        if len(t) <= 2 and not t.isdigit():
            continue
        tokens.append(raw.strip())
    return _MULTI_SPACE.sub(" ", " ".join(tokens)).strip()


def rewrite_deterministic(question: str) -> RewriteResult:
    original = (question or "").strip()
    if not original:
        return RewriteResult(original="", query="", method="identity", changed=False)

    text = original
    # Remove prefixos conversacionais em loop curto.
    for _ in range(3):
        nxt = _PREFIX_RE.sub("", text).strip()
        if nxt == text:
            break
        text = nxt

    text = _strip_punct(text)
    text = _drop_chat_tokens(text)

    # Se sobrou pouco demais, cair para tokens distintivos da original.
    if len(query_tokens(text)) < 1:
        dist = distinctive_tokens(original)
        # Remover fillers que vazaram para distinctive (ex.: "fala")
        dist = [t for t in dist if t not in _CHAT_FILLERS and t not in GENERIC_LEGAL]
        text = " ".join(dist) if dist else _strip_punct(original)

    text = text.strip(" .,-")
    if not text:
        text = _strip_punct(original)
    changed = normalize(text) != normalize(original)
    return RewriteResult(
        original=original,
        query=text or original,
        method="deterministic" if changed else "identity",
        changed=changed,
    )


def _groq_enabled() -> bool:
    if os.getenv("OFICIO_GROQ_REWRITE", "1").strip().lower() in ("0", "false", "no"):
        return False
    return bool((os.getenv("GROQ_API_KEY") or "").strip())


def _groq_rewrite(question: str, fallback: str) -> str | None:
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        return None
    model = (os.getenv("GROQ_MODEL") or "llama-3.1-8b-instant").strip()
    system = (
        "Você extrai termos de busca para o Diário Oficial de Bauru. "
        "Recebe uma frase em português (pode ser informal/chat) e devolve "
        "APENAS um JSON: {\"query\":\"...\"}. "
        "A query deve conter nome da pessoa e/ou ato (exoneração, portaria, "
        "decreto, protocolo) sem palavreado conversacional "
        "(quero, me fala, arquivos relacionados, etc). "
        "Não invente nomes. Máximo 12 palavras."
    )
    body = {
        "model": model,
        "temperature": 0,
        "max_tokens": 80,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": question},
        ],
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        content = (
            (((payload.get("choices") or [{}])[0]).get("message") or {}).get("content")
            or ""
        )
        data = json.loads(content)
        query = _strip_punct(str(data.get("query") or "")).strip()
        query = _drop_chat_tokens(query)
        if len(query_tokens(query)) >= 1:
            return query
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, TypeError, ValueError):
        return None
    return None


def looks_chatty(question: str) -> bool:
    """Heurística: vale tentar Groq se a frase parece conversa."""
    text = (question or "").strip()
    if len(text.split()) < 5:
        return False
    norm = normalize(text)
    if _PREFIX_RE.match(text):
        return True
    chat_hits = sum(1 for w in norm.split() if w in _CHAT_FILLERS)
    return chat_hits >= 2


def rewrite_query(question: str) -> RewriteResult:
    """Sempre aplica limpeza determinística; Groq só se chatty + chave presente."""
    base = rewrite_deterministic(question)
    if not _groq_enabled() or not looks_chatty(question):
        return base
    groq_q = _groq_rewrite(question, base.query)
    if not groq_q:
        return base
    return RewriteResult(
        original=base.original,
        query=groq_q,
        method="groq",
        changed=normalize(groq_q) != normalize(base.original),
    )
