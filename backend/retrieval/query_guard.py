"""Guard-rails de entrada: fora de contexto, abuso e prompts maliciosos.

Mantém o Ofício Claro focado em achar atos oficiais publicados em Bauru —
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
        "forneca",
        "forneça",
        "fornecer",
        "passa",
        "passar",
        "manda",
        "mandar",
        "cria",
        "criar",
        "gere",
        "gerar",
        "monte",
        "montar",
        "sugira",
        "sugerir",
        "ensina",
        "ensine",
        "ensinar",
    }
)

# Sinais de busca no DOM / administração municipal.
_DOM_SIGNAL_RE = re.compile(
    r"\b("
    r"decreto(?:s)?|portaria(?:s)?|resolu[cç][aã]o|resolu[cç][oõ]es|lei(?:s)?|"
    r"edital|editais|preg[aã]o|contrato(?:s)?|conv[eê]nio(?:s)?|"
    r"licita[cç][aã]o|licita[cç][oõ]es|dispensa|inexigibilidade|"
    r"homologa[cç][aã]o|nomea[cç][aã]o|nomea[cç][oõ]es|"
    r"exonera[cç][aã]o|exonera[cç][oõ]es|designa[cç][aã]o|designa[cç][oõ]es|"
    r"aposentadoria(?:s)?|licen[cç]a(?:s)?|afastamento|promo[cç][aã]o|"
    r"remo[cç][aã]o|relota[cç][aã]o|lota[cç][aã]o|remanejamento|readapta[cç][aã]o|"
    r"transfer[eê]ncia|concurso(?:s)?|posse|convoca[cç][aã]o|admiss[aã]o|"
    r"demiss[aã]o|vac[aâ]ncia|desligamento|rescis[aã]o|"
    r"est[aá]gio\s+probat[oó]rio|processo\s+seletivo|"
    r"servidor(?:a|es|as)?|funcion[aá]ri[oa]s?|protocolo(?:s)?|processo(?:s)?|"
    r"di[aá]rio|oficial|of[ií]cio(?:s)?|norma(?:s|tiva)?|regra(?:s)?|"
    r"bauru|prefeitura|secretaria|conselho|comiss[aã]o|c[aâ]mara|"
    r"munic[ií]pio|gabinete|procuradoria|autarquia|fundacao|funda[cç][aã]o|"
    r"publica[cç][aã]o|publica[cç][oõ]es|dom|ato\s+oficial|"
    r"sa[uú]de|cargo(?:s)?|matr[ií]cula(?:s)?|"
    r"agentes?\s+comunit[aá]ri[oa]s?(?:\s+de\s+sa[uú]de)?|"
    r"unidade\s+b[aá]sica|posto\s+de\s+sa[uú]de|"
    r"santa\s+edwirges|sta\.?\s+edwirges|"
    r"acs|ace|sms|ubs|usf|upa|esf|cta|caps|samu|dae|funprev|emdurb|"
    r"seplan|sebes|semma|semel|seadmin|seobras|pmb|cms|rpps|sus|psf|nasf|b-?doc"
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

# Pedidos imperativos / “faça X pra mim” sem intenção documental.
_TASK_REQUEST_RE = re.compile(
    r"(?:"
    r"\bforne[cç]a\b|\bfornecer\b|"
    r"\bpe[cç]a\s+(?:um|uma|o|a|pra|para|me)\b|"
    r"\bme\s+(?:d[eê]|passa|manda|faz|fa[cç]a|traz|pe[cç]a)\b|"
    r"\bfa[cç]a\s+(?:um|uma|pra|para|me|a|o)\b|"
    r"\b(?:crie|cria|gere|gerar|monte|inventar?|sugira)\b|"
    r"\b(?:implemente|implementar|implementa|codifique|codificar|programe|programar)\b|"
    r"\b(?:baixe|baixar|download|apague|apagar|delete|exclua|renomeie|mova)\b|"
    r"\b(?:ensina|ensine|como\s+fazer|modo\s+de\s+preparo)\b|"
    r"\breceita\s+(?:de|do|da|dos|das)?\b|"
    r"\bescreva\s+(?:um|uma|pra|para|o|a)\b|"
    r"\bmanipula(?:r|ção|cao)?\b"
    r")",
    re.IGNORECASE,
)

# Temas claramente fora de atos oficiais municipais.
_OFFTOPIC_TOPIC_RE = re.compile(
    r"(?:"
    r"\breceita\b|\bpreparo\b|\bingredientes?\b|"
    r"\bmcdonalds?\b|\bdonalds\b|\bburger\b|\bbig\s*mac\b|"
    r"\bpizza\b|\blanche\b|\bsorvete\b|\bchocolate\b|\bbolo\b|"
    r"\bcomida\b|\brestaurante\b|\bcard[aá]pio\b|"
    r"\bc[oó]digo\b|\bscript\b|\bpython\b|\bjavascript\b|\btypescript\b|"
    r"\bprogramar\b|\bprograma[cç][aã]o\b|\balgoritmo\b|\bcompilar\b|"
    r"\bprograma\s+(?:em\s+)?(?:python|java|javascript|c\+\+|ruby)\b|"
    r"\bmanipula(?:r|ção|cao)?\s+(?:de\s+)?arquivos?\b|"
    r"\barquivo\s+(?:txt|csv|json|zip|docx?|xlsx?)\b|"
    r"\bpasta(?:s)?\s+(?:do\s+)?(?:sistema|computador|servidor)\b|"
    r"\bdiret[oó]rio\b|"
    r"\bfilme\b|\bs[eé]rie\b|\bnetflix\b|\bspotify\b|\bplaylist\b|"
    r"\bfutebol\b|\bcampeonato\b|\bplacar\b|"
    r"\bhor[oó]scopo\b|\bpiada\b|\bpoema\b|\bnamoro\b|\btinder\b|"
    r"\bbitcoin\b|\bcriptomoeda\b|\bcrypto\b|"
    r"\bchatgpt\b|\bopenai\b"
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
    "O contexto desta pergunta não combina com o que o Ofício Claro busca. "
    "Aqui você encontra atos oficiais publicados em Bauru "
    "(decretos, portarias, nomeações, exonerações e afins) — "
    "não pedidos gerais, receitas, conversas ou assuntos fora desse escopo."
)

_MALICIOUS_ANSWER = (
    "Não posso atender a esse tipo de pedido. Use o Ofício Claro para encontrar "
    "publicações oficiais de Bauru (por exemplo: nome de servidor, tipo de ato, "
    "número de decreto/portaria ou protocolo)."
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


def _blocked_out_of_scope() -> QueryGuardResult:
    return QueryGuardResult(
        refusal_reason="out_of_scope_topic",
        status="needs_clarification",
        answer=_OFFTOPIC_ANSWER,
        clarification_prompt=_OFFTOPIC_HINT,
    )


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


def assess_query_guard(
    question: str,
    *,
    has_history: bool = False,
) -> QueryGuardResult:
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

    # Temas fora do escopo (receita, marcas de comida, entretenimento…).
    if _OFFTOPIC_TOPIC_RE.search(norm) or _OFFTOPIC_TOPIC_RE.search(text):
        return _blocked_out_of_scope()

    # Follow-up em conversa ativa (sem assunto off-topic) pode referenciar histórico.
    if has_history:
        return QueryGuardResult()

    # Pedido imperativo sem indício de ato oficial.
    if _TASK_REQUEST_RE.search(norm) or _TASK_REQUEST_RE.search(text):
        return _blocked_out_of_scope()

    if _ASSISTANT_CHAT_RE.search(norm) or _ASSISTANT_CHAT_RE.search(text):
        # Chat ao assistente sem intenção documental.
        # Exceção: frase de chat + nome composto (2+ tokens de assunto) → busca de pessoa.
        leftovers = _topic_leftovers(text)
        if len(leftovers) >= 2:
            return QueryGuardResult()
        return _blocked_out_of_scope()

    return QueryGuardResult()
