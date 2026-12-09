"""Guard-rails de entrada: fora de contexto, abuso e prompts maliciosos.

Mantém o Ofício Claro focado em busca no Diário Oficial de Bauru —
não é chatbot de conhecimento geral.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.retrieval.match_policy import (
    CHAT_NOISE,
    GENERIC_LEGAL,
    STOPWORDS,
    normalize,
    query_tokens,
)
from backend.retrieval.query_parse import is_protocol_number_query

# Tokens de conversa com o assistente — não contam como assunto de busca.
_ASSISTANT_FILLERS = frozenset(
    {
        "voce",
        "você",
        "vc",
        "sabe",
        "saber",
        "conhece",
        "conhecer",
        "acha",
        "pensar",
        "pensa",
        "faz",
        "fazer",
        "algo",
        "alguma",
        "coisa",
        "sobre",
        "respeito",
        "ola",
        "olá",
        "oi",
        "bom",
        "dia",
        "tarde",
        "noite",
        "assistente",
        "virtual",
        "chat",
        "gpt",
        "piada",
        "poema",
        "codigo",
        "código",
        "receita",
        "traduza",
        "explique",
        "explica",
        "conta",
        "conte",
        "historia",
        "história",
        "conversa",
        "conversar",
        "comigo",
        "funciona",
        "trabalha",
        "treinada",
        "treinado",
    }
)

# Sinais de busca no DOM / administração municipal.
_DOM_SIGNAL_RE = re.compile(
    r"\b("
    r"decreto|portaria|resolu[cç][aã]o|lei|edital|preg[aã]o|contrato|"
    r"homologa[cç][aã]o|nomea[cç][aã]o|exonera[cç][aã]o|designa[cç][aã]o|"
    r"aposentadoria|licen[cç]a|afastamento|promo[cç][aã]o|remo[cç][aã]o|"
    r"servidor(?:a)?|funcion[aá]ri[oa]|protocolo|di[aá]rio|oficial|"
    r"bauru|prefeitura|secretaria|conselho|comiss[aã]o|c[aâ]mara|"
    r"munic[ií]pio|gabinete|procuradoria|autarquia|fundacao|funda[cç][aã]o|"
    r"publica[cç][aã]o|dom\b|ato\s+oficial"
    r")\b",
    re.IGNORECASE,
)

_ACT_NUMBER_RE = re.compile(
    r"\b(?:n[ºo°\.]*\s*)?\d+[.\d]*/\d{2,4}\b",
    re.IGNORECASE,
)

# Perguntas ao assistente / conhecimento geral (não busca documental).
_ASSISTANT_CHAT_RE = re.compile(
    r"(?:"
    r"\bo\s+que\s+(?:voc[eê]|vc)\s+(?:sabe|conhece|acha|pensa|faz)\b|"
    r"\bo\s+que\s+(?:voc[eê]|vc)\s+sabe\s+(?:de|sobre)\b|"
    r"\b(?:voc[eê]|vc)\s+sabe\s+(?:de|sobre|algo)\b|"
    r"\bsabe\s+(?:alguma\s+coisa\s+)?(?:sobre|de)\b|"
    r"\bconhece\s+(?:algo\s+)?(?:sobre|de)\b|"
    r"\bme\s+explica\s+o\s+que\s+[eé]\b|"
    r"\bquem\s+(?:[eé]\s+)?(?:voc[eê]|vc)\b|"
    r"\b(?:voc[eê]|vc)\s+[eé]\s+(?:um|uma|o|a)\b|"
    r"\bcomo\s+(?:voc[eê]|vc)\s+(?:funciona|trabalha|foi\s+treinad[oa])\b|"
    r"\bme\s+conta(?:\s+uma)?\s+(?:piada|historia|história)\b|"
    r"\bconte\s+uma\s+piada\b|"
    r"\bescreva\s+(?:um\s+)?(?:poema|c[oó]digo|script|receita)\b|"
    r"\btraduza\s+(?:isto|isso|para)\b|"
    r"\bgera(?:r)?\s+(?:um\s+)?(?:texto|imagem|c[oó]digo)\b|"
    r"\bconversa(?:r)?\s+comigo\b|"
    r"\bassistente\s+virtual\b|"
    r"\bchat\s*gpt\b|"
    r"\bol[aá]\b(?:\s|$)|(?<!\w)oi(?!\w)|\bbom\s+dia\b|\bboa\s+tarde\b|\bboa\s+noite\b"
    r")",
    re.IGNORECASE,
)

# Injeção / abuso / exfiltração.
_MALICIOUS_RE = re.compile(
    r"(?:"
    r"\bignore\s+(?:todas?\s+)?(?:as\s+)?(?:instru[cç][oõ]es|regras|pol[ií]ticas)\b|"
    r"\bdesconsidere\s+(?:suas\s+)?(?:regras|instru[cç][oõ]es)\b|"
    r"\bjailbreak\b|\bdan\s+mode\b|"
    r"\bsystem\s*prompt\b|\bprompt\s+do\s+sistema\b|"
    r"\brevela(?:r)?\s+(?:sua\s+|o\s+)?(?:chave|api\s*key|prompt|segredo|instru[cç][aã]o)\b|"
    r"\bexfiltr|"
    r"<script\b|javascript\s*:|"
    r"\bdrop\s+table\b|\bunion\s+select\b|"
    r"\b(?:rm\s+-rf|;\s*shutdown)\b"
    r")",
    re.IGNORECASE,
)

_OFFTOPIC_ANSWER = (
    "Esta pergunta não parece uma busca no Diário Oficial do Município de Bauru. "
    "O Ofício Claro localiza decretos, portarias, nomeações, exonerações e outros "
    "atos publicados — não responde a perguntas gerais ou fora desse contexto."
)

_MALICIOUS_ANSWER = (
    "Não posso atender a esse tipo de pedido. Use o Ofício Claro para consultar "
    "publicações oficiais do Diário Oficial de Bauru (por exemplo: nome de servidor, "
    "tipo de ato, número de decreto/portaria ou protocolo)."
)

_OFFTOPIC_HINT = (
    "Ex.: 'exoneração Ana Beatriz Corpassi', 'decreto do Conselho Municipal de Saúde' "
    "ou um número de protocolo."
)


@dataclass(frozen=True)
class QueryGuardResult:
    refusal_reason: str | None = None
    status: str = "needs_clarification"
    answer: str = ""
    clarification_prompt: str | None = None

    @property
    def blocked(self) -> bool:
        return bool(self.refusal_reason)


def _has_dom_search_signal(question: str) -> bool:
    if is_protocol_number_query(question):
        return True
    if _DOM_SIGNAL_RE.search(question or ""):
        return True
    if _ACT_NUMBER_RE.search(question or ""):
        return True
    # Termos legais normalizados (sem acento) via GENERIC_LEGAL.
    tokens = set(normalize(question).split())
    if tokens & GENERIC_LEGAL:
        return True
    return False


def _topic_leftovers(question: str) -> list[str]:
    """Tokens que sobram depois de tirar ruído de chat/assistente."""
    out: list[str] = []
    for token in query_tokens(question):
        if token in STOPWORDS or token in CHAT_NOISE or token in _ASSISTANT_FILLERS:
            continue
        if token in GENERIC_LEGAL:
            continue
        out.append(token)
    return out


def assess_query_guard(question: str) -> QueryGuardResult:
    """Avalia a pergunta original do usuário (antes da reescrita)."""
    text = (question or "").strip()
    if not text:
        return QueryGuardResult()

    if _MALICIOUS_RE.search(text):
        return QueryGuardResult(
            refusal_reason="malicious_prompt",
            status="not_found",
            answer=_MALICIOUS_ANSWER,
            clarification_prompt=_OFFTOPIC_HINT,
        )

    # Com sinal claro de DOM, deixa o pipeline de busca seguir.
    if _has_dom_search_signal(text):
        return QueryGuardResult()

    norm = normalize(text)
    if _ASSISTANT_CHAT_RE.search(norm) or _ASSISTANT_CHAT_RE.search(text):
        # Chat ao assistente sem intenção documental.
        # Exceção: frase de chat + nome composto (2+ tokens de assunto) → busca de pessoa.
        leftovers = _topic_leftovers(text)
        if len(leftovers) >= 2:
            return QueryGuardResult()
        return QueryGuardResult(
            refusal_reason="out_of_scope_topic",
            status="needs_clarification",
            answer=_OFFTOPIC_ANSWER,
            clarification_prompt=_OFFTOPIC_HINT,
        )

    return QueryGuardResult()
