"""Planejador conversacional multi-ato e recuperação em duas ondas (Ofício Claro v2)."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import backend.indexing.database as db_mod
from backend.generation.groq_http import clean_groq_api_key, groq_chat_completion
from backend.indexing.name_index import lookup_docs_for_tokens
from backend.indexing.scope import corpus_coverage
from backend.ingestion.pmb_search import pmb_hits_as_evidences
from backend.ingestion.pmb_site_search import search_pmb_site
from backend.processing.identifiers import extract_from_text
from backend.retrieval.lexical_search import search_lexical
from backend.retrieval.local_mirror_scan import scan_extracted_for_query
from backend.retrieval.locate import locate_as_evidences
from backend.retrieval.match_policy import (
    CHAT_NOISE,
    GENERIC_LEGAL,
    STOPWORDS,
    distinctive_tokens,
    normalize,
    query_tokens,
)
from backend.retrieval.pmb_augment import pmb_search_enabled
from backend.retrieval.pmb_enrich import enrich_pmb_hits
from backend.retrieval.query_guard import assess_query_guard
from backend.retrieval.query_parse import is_protocol_number_query, parse_query_filters
from backend.retrieval.query_rewrite import rewrite_deterministic
from backend.retrieval.query_router import ACT_NUMBER_RE
from backend.retrieval.temporal_reconciler import (
    extract_person_names,
    reconcile_timeline,
)

logger = logging.getLogger(__name__)

StageCallback = Callable[[str, dict[str, Any] | None], None]

MUNICIPAL_ACRONYMS: dict[str, list[str]] = {
    "acs": ["agente comunitario de saude", "agentes comunitarios de saude"],
    "ace": ["agente de combate a endemias", "agentes de combate as endemias"],
    "sta edwirges": ["santa edwirges"],
    "sta. edwirges": ["santa edwirges"],
    "sms": ["secretaria municipal de saude"],
    "ubs": ["unidade basica de saude"],
    "usf": ["unidade de saude da familia"],
    "upa": ["unidade de pronto atendimento"],
    "esf": ["estrategia saude da familia"],
    "cta": ["centro de testagem e aconselhamento"],
    "caps": ["centro de atencao psicossocial"],
    "cms": ["conselho municipal de saude"],
    "samu": ["servico de atendimento movel de urgencia"],
    "funprev": ["fundacao de previdencia dos servidores"],
    "dae": ["departamento de agua e esgoto"],
    "emdurb": ["empresa municipal de desenvolvimento urbano"],
}

_UNIT_WORDS = frozenset(
    {
        "santa",
        "edwirges",
        "sta",
        "ubs",
        "usf",
        "upa",
        "esf",
        "cta",
        "sms",
        "caps",
        "samu",
        "funprev",
        "dae",
        "emdurb",
        "cms",
        "acs",
        "ace",
        "saude",
        "unidade",
        "basica",
        "posto",
        "centro",
        "nucleo",
        "vila",
        "jardim",
        "parque",
        "bela",
        "vista",
        "mary",
        "dota",
        "geisel",
        "falcao",
        "independencia",
        "reduzino",
        "godoy",
    }
)

_ROSTER_CUES_RE = re.compile(
    r"\b(lista|listagem|rela[cç][aã]o|quadro|equipe|lotad[oa]s?|atuam|"
    r"trabalham|quem\s+(?:s[aã]o|atua|trabalha|est[aá]|foi)|"
    r"ativos?|exonerados?|acs|ace|ubs|usf|upa|esf|cta|sta\.?\s+edwirges|santa\s+edwirges)\b",
    re.IGNORECASE,
)
_PERSON_CUES_RE = re.compile(
    r"\b(hist[oó]rico|trajet[oó]ria|situa[cç][aã]o|vida\s+funcional|"
    r"servidor(?:a)?|funcion[aá]ri[oa]|exonera[cç][aã]o\s+de|nomea[cç][aã]o\s+de|"
    r"posse\s+de|aposentadoria\s+de)\b",
    re.IGNORECASE,
)
_NORMATIVE_CUES_RE = re.compile(
    r"\b(regra(?:s)?|norma(?:s|tiva)?|lei(?:s)?|decreto(?:s)?|portaria(?:s)?|"
    r"resolu[cç][aã]o|contrato(?:s)?|licita[cç][aã]o|preg[aã]o|dispensa|"
    r"aposentadoria|isen[cç][aã]o|al[ií]quota|conselho|estatuto|c[oó]digo|calend[aá]rio)\b",
    re.IGNORECASE,
)
_FOLLOWUP_RE = re.compile(
    r"^\s*(?:e\s+(?:os?|as?|quem|qual|quais|ele|ela|eles|elas|em\s+\d{4})|"
    r"(?:mas|agora|dess[ea]s?|ness[ea]s?|del[ea]s?|quais\s+(?:os\s+)?pdfs?|"
    r"mostr[ae]\s+(?:os\s+)?(?:pdfs?|ativos?|exonerados?)|"
    r"filtr[ae]|apenas\s+(?:os\s+)?(?:ativos?|exonerados?)|qual\s+a\s+matr[ií]cula))\b",
    re.IGNORECASE,
)

_UNIT_EXTRACTOR_RE = re.compile(
    r"\b((?:ubs|usf|upa|esf|cta|caps|posto(?:\s+de\s+sa[uú]de)?|unidade(?:\s+b[aá]sica)?)\s+"
    r"[A-Za-zÀ-ÿ]+(?:\s+[A-Za-zÀ-ÿ]+){0,2}|santa\s+edwirges|sta\.?\s+edwirges)\b",
    re.IGNORECASE,
)
_PROTOCOL_TEXT_RE = re.compile(
    r"\b(?:protocolo|processo)\s*(?:n[ºo°\.]*\s*)?(\d{4,}(?:[./-]\d{2,4})?)\b",
    re.IGNORECASE,
)

_PLANNER_SYSTEM_PROMPT = """Você é o planejador de buscas do Ofício Claro sobre atos oficiais da Prefeitura Municipal de Bauru (DOM e portal oficial).

Dada a pergunta do usuário e o histórico recente, devolva APENAS JSON válido:
{
  "intent": "temporal_roster | person_history | normative_lookup | protocol_lookup | followup",
  "target_unit": "nome da unidade/local ou null",
  "target_role": "cargo/função ou null",
  "target_entities": ["Nomes de pessoas citados"],
  "sub_queries": ["termos objetivos para busca lexical no DOM (máx. 5)"],
  "pmb_terms": ["termos curtos para busca direta no site da PMB (máx. 3)"]
}

Regras:
1. Expanda siglas municipais conhecidas (ACS -> Agente Comunitário de Saúde, Sta Edwirges -> Santa Edwirges, SMS -> Secretaria Municipal de Saúde, UBS -> Unidade Básica de Saúde, UPA, ESF, CTA).
2. Para temporal_roster ou person_history, inclua variações por ciclo de vida (concurso/edital, nomeação/posse, exoneração/aposentadoria).
3. Nunca invente nomes, números de decreto ou datas que não existam na pergunta ou no histórico.
"""


@dataclass(frozen=True)
class SubQuery:
    query: str
    category: str
    use_local: bool = True
    use_pmb: bool = False


@dataclass
class ChatPlan:
    intent: str
    original_query: str
    resolved_query: str
    blocked: bool = False
    refusal_reason: str | None = None
    guard_answer: str = ""
    guard_clarification: str | None = None
    target_unit: str | None = None
    target_role: str | None = None
    target_entities: list[str] = field(default_factory=list)
    acronym_expansions: dict[str, list[str]] = field(default_factory=dict)
    sub_queries: list[SubQuery] = field(default_factory=list)
    pmb_terms: list[str] = field(default_factory=list)
    temporal_mode: bool = True
    year_filter: str | None = None
    planner_mode: str = "deterministic"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


def expand_municipal_acronyms(text: str) -> dict[str, Any]:
    """Identifica e expande siglas municipais de Bauru / saúde sem perder os termos originais."""
    norm = normalize(text)
    matched: dict[str, list[str]] = {}
    expanded_terms: list[str] = []

    for abbr, expansions in MUNICIPAL_ACRONYMS.items():
        norm_abbr = normalize(abbr)
        if re.search(rf"(?<![a-z0-9]){re.escape(norm_abbr)}(?![a-z0-9])", norm):
            matched[abbr.upper()] = list(expansions)
            for exp in expansions:
                if exp not in expanded_terms:
                    expanded_terms.append(exp)

    expanded_query = (text or "").strip()
    if expanded_terms:
        expanded_query = f"{expanded_query} {' '.join(expanded_terms[:3])}".strip()

    return {
        "matched_acronyms": matched,
        "expanded_terms": expanded_terms,
        "expanded_query": expanded_query,
    }


def _extract_history_anchor(history: list[dict[str, str]] | None) -> str:
    if not history:
        return ""
    for turn in reversed(history):
        if (turn.get("role") or "").strip().lower() == "user":
            content = (turn.get("content") or "").strip()
            if content:
                return content
    return ""


def _detect_unit_and_role(text: str, expansions: dict[str, list[str]]) -> tuple[str | None, str | None]:
    unit: str | None = None
    m = _UNIT_EXTRACTOR_RE.search(text or "")
    if m:
        raw_u = re.sub(r"\s+", " ", m.group(1)).strip()
        raw_u = re.sub(r"\bsta\.?\s+edwirges\b", "Santa Edwirges", raw_u, flags=re.IGNORECASE)
        unit = raw_u

    role: str | None = None
    if "ACS" in expansions or re.search(r"\bagentes?\s+comunit[aá]ri[oa]s?\b", text or "", re.I):
        role = "Agente Comunitário de Saúde"
    elif "ACE" in expansions or re.search(r"\bagentes?\s+de\s+combate\b", text or "", re.I):
        role = "Agente de Combate às Endemias"

    return unit, role


def _extract_target_entities(text: str, intent: str) -> list[str]:
    names = extract_person_names(text)
    if names:
        return names
    if intent == "person_history":
        cleaned = rewrite_deterministic(text).query
        dist = [
            t
            for t in distinctive_tokens(cleaned)
            if t not in _UNIT_WORDS and t not in GENERIC_LEGAL and t not in CHAT_NOISE
        ]
        if len(dist) >= 2:
            # Preserva frase do nome sem stopwords de unidade.
            words = [
                w
                for w in cleaned.split()
                if normalize(w) not in STOPWORDS
                and normalize(w) not in GENERIC_LEGAL
                and normalize(w) not in CHAT_NOISE
                and normalize(w) not in _UNIT_WORDS
            ]
            if len(words) >= 2:
                return [" ".join(words[:4])]
    return []


def _classify_intent(
    message: str,
    *,
    has_history: bool,
    expansions: dict[str, list[str]],
) -> str:
    clean = (message or "").strip()
    if is_protocol_number_query(clean) or _PROTOCOL_TEXT_RE.search(clean):
        return "protocol_lookup"
    if has_history and _FOLLOWUP_RE.search(clean):
        return "followup"
    if ACT_NUMBER_RE.search(clean):
        return "normative_lookup"
    if _ROSTER_CUES_RE.search(clean):
        return "temporal_roster"
    if _NORMATIVE_CUES_RE.search(clean) and not _PERSON_CUES_RE.search(clean):
        # "aposentadoria de Ana" é person_history; "regras de aposentadoria" é normative_lookup.
        if not extract_person_names(clean):
            return "normative_lookup"
    if _PERSON_CUES_RE.search(clean) or extract_person_names(clean):
        return "person_history"
    dist = [t for t in distinctive_tokens(clean) if t not in _UNIT_WORDS]
    if len(dist) >= 2 and not expansions:
        return "person_history"
    if expansions:
        return "temporal_roster"
    return "normative_lookup"


def _build_sub_queries(
    *,
    intent: str,
    clean_query: str,
    unit: str | None,
    role: str | None,
    entities: list[str],
    expansions: dict[str, list[str]],
) -> tuple[list[SubQuery], list[str]]:
    subs: list[SubQuery] = []
    pmb_terms: list[str] = []
    seen_q: set[str] = set()

    def add_sub(q: str, category: str, *, use_local: bool = True, use_pmb: bool = False) -> None:
        val = re.sub(r"\s+", " ", (q or "").strip())
        if not val:
            return
        key = (val.lower(), use_local, use_pmb)
        key_q = val.lower()
        if key_q in seen_q:
            return
        seen_q.add(key_q)
        subs.append(SubQuery(query=val, category=category, use_local=use_local, use_pmb=use_pmb))
        if use_pmb and val not in pmb_terms:
            pmb_terms.append(val)

    if intent == "protocol_lookup":
        m = _PROTOCOL_TEXT_RE.search(clean_query)
        proto = m.group(1) if m else clean_query.strip()
        add_sub(proto, "protocol", use_local=True, use_pmb=True)
        return subs, pmb_terms

    if intent == "temporal_roster":
        # Âncora mais forte: unidade (ex.: Santa Edwirges) + cargo expandido ou sigla.
        anchor_unit = unit or ""
        role_full = role or (expansions.get("ACS", [""])[0] if "ACS" in expansions else "")
        base = f"{role_full} {anchor_unit}".strip() or clean_query
        add_sub(base, "base_expanded", use_local=True, use_pmb=True)
        if anchor_unit:
            add_sub(anchor_unit, "unit_broad", use_local=True, use_pmb=True)
            if "ACS" in expansions:
                add_sub(f"ACS {anchor_unit}", "acronym_unit", use_local=True, use_pmb=False)
            add_sub(f"concurso {anchor_unit}", "concurso", use_local=True, use_pmb=False)
            add_sub(f"nomeacao {anchor_unit}", "nomeacao", use_local=True, use_pmb=False)
            add_sub(f"posse {anchor_unit}", "posse", use_local=True, use_pmb=False)
            add_sub(f"exoneracao {anchor_unit}", "exoneracao", use_local=True, use_pmb=False)
        else:
            add_sub(f"concurso {base}", "concurso", use_local=True, use_pmb=False)
            add_sub(f"nomeacao {base}", "nomeacao", use_local=True, use_pmb=False)
            add_sub(f"posse {base}", "posse", use_local=True, use_pmb=False)
            add_sub(f"exoneracao {base}", "exoneracao", use_local=True, use_pmb=False)
        return subs, pmb_terms

    if intent == "person_history":
        target = entities[0] if entities else clean_query
        add_sub(target, "person_base", use_local=True, use_pmb=True)
        add_sub(f"nomeacao {target}", "nomeacao", use_local=True, use_pmb=False)
        add_sub(f"posse {target}", "posse", use_local=True, use_pmb=False)
        add_sub(f"exoneracao {target}", "exoneracao", use_local=True, use_pmb=False)
        add_sub(f"aposentadoria {target}", "aposentadoria", use_local=True, use_pmb=False)
        return subs, pmb_terms

    # normative_lookup or followup
    add_sub(clean_query, "normative_base", use_local=True, use_pmb=True)
    for exp_list in list(expansions.values())[:2]:
        if exp_list:
            expanded = f"{clean_query} {exp_list[0]}".strip()
            add_sub(expanded, "acronym_expanded", use_local=True, use_pmb=False)
    for ent in entities[:2]:
        add_sub(ent, "entity_anchor", use_local=True, use_pmb=True)
    return subs, pmb_terms


def _groq_plan_refinement(
    message: str,
    *,
    history: list[dict[str, str]] | None,
    base_plan: ChatPlan,
) -> ChatPlan | None:
    if not clean_groq_api_key():
        return None
    if os.getenv("OFICIO_CHAT_GROQ", "1").strip().lower() in ("0", "false", "no"):
        return None

    hist_lines = []
    for turn in (history or [])[-4:]:
        role = (turn.get("role") or "").strip()
        content = (turn.get("content") or "").strip()[:240]
        if role and content:
            hist_lines.append(f"{role}: {content}")
    hist_ctx = "\n".join(hist_lines) if hist_lines else "(sem histórico)"

    content, err = groq_chat_completion(
        messages=[
            {"role": "system", "content": _PLANNER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Histórico:\n{hist_ctx}\n\nPergunta atual: {message.strip()}",
            },
        ],
        temperature=0.0,
        max_tokens=280,
        timeout=8.0,
        response_format={"type": "json_object"},
    )
    if err or not content:
        return None
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    valid_intents = {
        "temporal_roster",
        "person_history",
        "normative_lookup",
        "protocol_lookup",
        "followup",
    }
    intent = str(data.get("intent") or "").strip()
    if intent not in valid_intents:
        intent = base_plan.intent

    # Protocolo explícito determinístico nunca deve perder o roteamento de protocolo.
    if base_plan.intent == "protocol_lookup":
        intent = "protocol_lookup"

    target_unit = data.get("target_unit") or base_plan.target_unit
    if isinstance(target_unit, str):
        target_unit = target_unit.strip()[:120] or base_plan.target_unit
    else:
        target_unit = base_plan.target_unit

    target_role = data.get("target_role") or base_plan.target_role
    if isinstance(target_role, str):
        target_role = target_role.strip()[:120] or base_plan.target_role
    else:
        target_role = base_plan.target_role

    raw_entities = data.get("target_entities")
    entities = list(base_plan.target_entities)
    if isinstance(raw_entities, list):
        for ent in raw_entities:
            s = str(ent or "").strip()
            if len(s) >= 4 and s not in entities:
                entities.append(s)

    existing_qs = {sq.query.lower(): sq for sq in base_plan.sub_queries}
    merged_subs = list(base_plan.sub_queries)
    raw_subs = data.get("sub_queries")
    if isinstance(raw_subs, list):
        for item in raw_subs[:5]:
            q = re.sub(r"\s+", " ", str(item or "").strip())
            if len(q) >= 3 and q.lower() not in existing_qs:
                existing_qs[q.lower()] = SubQuery(query=q, category="groq_subquery", use_local=True)
                merged_subs.append(existing_qs[q.lower()])

    pmb_terms = list(base_plan.pmb_terms)
    raw_pmb = data.get("pmb_terms")
    if isinstance(raw_pmb, list):
        for item in raw_pmb[:3]:
            t = re.sub(r"\s+", " ", str(item or "").strip())
            if len(t) >= 3 and t not in pmb_terms:
                pmb_terms.append(t)

    return ChatPlan(
        intent=intent,
        original_query=base_plan.original_query,
        resolved_query=base_plan.resolved_query,
        blocked=False,
        target_unit=target_unit,
        target_role=target_role,
        target_entities=entities[:8],
        acronym_expansions=base_plan.acronym_expansions,
        sub_queries=merged_subs[:8],
        pmb_terms=pmb_terms[:4],
        temporal_mode=intent in {"temporal_roster", "person_history", "followup"},
        year_filter=base_plan.year_filter,
        planner_mode="groq",
    )


def plan_chat_query(
    message: str,
    *,
    history: list[dict[str, str]] | None = None,
    year: str | None = None,
    use_llm: bool | None = None,
) -> ChatPlan:
    """Planeja intenção, expansão de siglas e sub-queries para recuperação multi-ato."""
    original = (message or "").strip()
    guard = assess_query_guard(original, has_history=bool(history))
    if guard.blocked:
        return ChatPlan(
            intent="guard",
            original_query=original,
            resolved_query=original,
            blocked=True,
            refusal_reason=guard.refusal_reason,
            guard_answer=guard.answer,
            guard_clarification=guard.clarification_prompt,
            temporal_mode=False,
            year_filter=year,
            planner_mode="guard",
        )

    anchor_from_history = _extract_history_anchor(history)
    acronyms_info = expand_municipal_acronyms(original)
    expansions = acronyms_info["matched_acronyms"]

    intent = _classify_intent(
        original,
        has_history=bool(history),
        expansions=expansions,
    )

    effective_text = original
    if intent == "followup" and anchor_from_history:
        effective_text = f"{anchor_from_history} {original}".strip()
        acronyms_info = expand_municipal_acronyms(effective_text)
        expansions = acronyms_info["matched_acronyms"]

    rewritten = rewrite_deterministic(effective_text)
    clean_query = rewritten.query or effective_text
    years_in_text = re.findall(r"\b(?:19|20)\d{2}\b", effective_text)
    if year:
        effective_year = year
    elif len(set(years_in_text)) == 1 and not ACT_NUMBER_RE.search(effective_text):
        parsed = parse_query_filters(effective_text, {"year": year})
        effective_year = parsed.get("year")
    else:
        effective_year = None

    unit, role = _detect_unit_and_role(effective_text, expansions)
    entities = _extract_target_entities(effective_text, intent)

    sub_queries, pmb_terms = _build_sub_queries(
        intent=intent,
        clean_query=clean_query,
        unit=unit,
        role=role,
        entities=entities,
        expansions=expansions,
    )

    base_plan = ChatPlan(
        intent=intent,
        original_query=original,
        resolved_query=clean_query,
        blocked=False,
        target_unit=unit,
        target_role=role,
        target_entities=entities,
        acronym_expansions=expansions,
        sub_queries=sub_queries,
        pmb_terms=pmb_terms,
        temporal_mode=intent in {"temporal_roster", "person_history", "followup"},
        year_filter=effective_year,
        planner_mode="deterministic",
    )

    if use_llm is not False:
        refined = _groq_plan_refinement(original, history=history, base_plan=base_plan)
        if refined is not None:
            return refined

    return base_plan


def _fetch_chunks_for_doc_ids(
    conn: sqlite3.Connection,
    doc_ids: list[str],
    *,
    tokens_or_terms: list[str],
    municipality: str | None = "Bauru",
    year: str | None = None,
    limit: int = 80,
) -> list[dict[str, Any]]:
    if not doc_ids:
        return []
    placeholders = ",".join("?" for _ in doc_ids)
    clauses = [f"c.document_id IN ({placeholders})"]
    params: list[Any] = [*doc_ids]
    if municipality:
        clauses.append("c.municipality = ?")
        params.append(municipality)
    if year:
        clauses.append("c.publication_date LIKE ?")
        params.append(f"{year}%")

    sql = f"""
        SELECT
            c.chunk_id,
            c.document_id,
            c.municipality,
            c.edition,
            c.publication_date,
            c.page_number,
            c.text,
            c.source_url,
            c.extraction_method,
            c.act_type,
            c.act_number,
            c.department,
            c.metadata_confidence,
            c.edition_label,
            c.publication_type,
            d.page_count
        FROM chunks c
        JOIN documents d ON d.document_id = c.document_id
        WHERE {" AND ".join(clauses)}
        ORDER BY c.publication_date ASC, c.page_number ASC
    """
    rows = conn.execute(sql, params).fetchall()
    norm_terms = [normalize(t) for t in tokens_or_terms if normalize(t)]
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        blob = normalize(item.get("text") or "")
        if norm_terms and not any(t in blob for t in norm_terms):
            continue
        item["score"] = 90.0
        item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
        item["provenance"] = "local"
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _run_wave2_entity_hopping(
    conn: sqlite3.Connection,
    wave1_evidences: list[dict[str, Any]],
    plan: ChatPlan,
    *,
    municipality: str | None = "Bauru",
    year: str | None = None,
    limit: int = 80,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """
    2ª onda (entity-hopping): a partir das pessoas e matrículas encontradas na 1ª onda,
    busca TODOS os outros atos que citam essas entidades em name_mentions e identifiers.
    """
    discovered_names: list[str] = list(plan.target_entities)
    seen_name_keys = {normalize(n) for n in discovered_names if normalize(n)}
    discovered_ids: list[str] = []
    seen_ids: set[str] = set()

    for ev in wave1_evidences:
        blob = str(ev.get("text") or ev.get("excerpt") or "")
        for name in extract_person_names(blob):
            key = normalize(name)
            if key and key not in seen_name_keys:
                seen_name_keys.add(key)
                discovered_names.append(name)
        for kind, _raw, norm_val in extract_from_text(blob):
            if kind == "matricula" and norm_val not in seen_ids:
                seen_ids.add(norm_val)
                discovered_ids.append(norm_val)

    hopped_docs: list[str] = []
    seen_docs: set[str] = set()

    def _add_doc(did: str) -> None:
        if did and did not in seen_docs:
            seen_docs.add(did)
            hopped_docs.append(did)

    # 1) Lookup em name_mentions (+ fallback chunks_fts interno de lookup_docs_for_tokens)
    for name in discovered_names[:30]:
        tokens = [
            t
            for t in normalize(name).split()
            if len(t) >= 3 and t not in STOPWORDS
        ]
        if len(tokens) < 2:
            continue
        docs = lookup_docs_for_tokens(conn, tokens, limit=50)
        for did in docs:
            _add_doc(did)

    # 2) Lookup direto na tabela identifiers (matrículas encontradas na Wave 1)
    if discovered_ids:
        has_ids = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='identifiers'"
        ).fetchone()
        if has_ids:
            placeholders = ",".join("?" for _ in discovered_ids)
            rows = conn.execute(
                f"SELECT DISTINCT document_id FROM identifiers WHERE value_norm IN ({placeholders})",
                discovered_ids,
            ).fetchall()
            for r in rows:
                _add_doc(str(r[0] if not hasattr(r, "keys") else r["document_id"]))

    if not hopped_docs:
        return [], discovered_names, discovered_ids

    match_terms = [*discovered_names, *discovered_ids]
    hopped_evidences = _fetch_chunks_for_doc_ids(
        conn,
        hopped_docs,
        tokens_or_terms=match_terms,
        municipality=municipality,
        year=year,
        limit=limit,
    )
    return hopped_evidences, discovered_names, discovered_ids


def execute_chat_retrieval(
    plan: ChatPlan,
    *,
    municipality: str | None = "Bauru",
    year: str | None = None,
    use_pmb_live: bool | None = None,
    on_stage: StageCallback | None = None,
    db_conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """
    Executa recuperação multi-ato (sem teto de 20 recentes):
    - Wave 1 local (todas as sub-queries) + Wave 1 PMB ao vivo (em paralelo quando habilitado)
    - Wave 2 entity-hopping em name_mentions + identifiers
    - Pré-reconciliação cronológica
    """
    started = time.perf_counter()
    stages: list[dict[str, Any]] = []

    def stage(name: str, detail: dict[str, Any] | None = None) -> None:
        entry: dict[str, Any] = {
            "stage": name,
            "t_ms": int((time.perf_counter() - started) * 1000),
        }
        if detail:
            entry["detail"] = detail
        stages.append(entry)
        if on_stage:
            on_stage(name, detail)

    if plan.blocked:
        stage("guard", {"reason": plan.refusal_reason})
        return {
            "plan": plan,
            "reconciled": reconcile_timeline([], query=plan.original_query, intent="guard"),
            "sources_used": [],
            "pmb_live_status": "skipped",
            "stages": stages,
            "duration_ms": int((time.perf_counter() - started) * 1000),
        }

    stage(
        "plan",
        {
            "intent": plan.intent,
            "planner_mode": plan.planner_mode,
            "sub_queries": len(plan.sub_queries),
            "acronyms": list(plan.acronym_expansions.keys()),
        },
    )

    effective_year = year or plan.year_filter
    pmb_enabled = pmb_search_enabled() if use_pmb_live is None else bool(use_pmb_live)
    sources_used: list[str] = []
    local_evidences: list[dict[str, Any]] = []
    pmb_evidences: list[dict[str, Any]] = []
    pmb_live_status = "disabled"
    per_query_limit = 80 if plan.temporal_mode else 40

    owns_conn = db_conn is None
    conn: sqlite3.Connection | None = db_conn
    if conn is None:
        try:
            path = db_mod.db_path()
            if path.is_file():
                conn = db_mod.connect(path)
        except (OSError, sqlite3.Error):
            conn = None

    def _run_wave1_local() -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        if conn is None:
            return collected
        for sq in plan.sub_queries:
            if not sq.use_local:
                continue
            if plan.intent == "protocol_lookup":
                if db_conn is None:
                    hits = locate_as_evidences(
                        sq.query, limit=per_query_limit, municipality=municipality
                    )
                else:
                    hits = _fetch_chunks_for_doc_ids(
                        conn,
                        [
                            str(r[0])
                            for r in conn.execute(
                                "SELECT DISTINCT document_id FROM identifiers WHERE value_norm = ?",
                                (re.sub(r"\D", "", sq.query).lstrip("0") or sq.query,),
                            ).fetchall()
                        ],
                        tokens_or_terms=[sq.query],
                        municipality=municipality,
                        year=effective_year,
                        limit=per_query_limit,
                    )
            else:
                hits = search_lexical(
                    sq.query,
                    limit=per_query_limit,
                    municipality=municipality,
                    year=effective_year,
                    conn=conn,
                )
            for h in hits:
                row = dict(h)
                row["provenance"] = "local"
                row["matched_queries"] = [sq.query]
                collected.append(row)
        if not collected and db_conn is None:
            mirror = scan_extracted_for_query(plan.resolved_query, limit=25)
            if mirror:
                for ev in pmb_hits_as_evidences(
                    mirror, limit=25, municipality=municipality or "Bauru"
                ):
                    ev["provenance"] = "local"
                    collected.append(ev)
        return collected

    def _run_wave1_pmb() -> dict[str, Any]:
        terms = plan.pmb_terms or [plan.resolved_query]
        return search_pmb_site(
            terms,
            intent=plan.intent,
            include_dom=True,
            include_sections=True,
            timeout=10.0,
            budget_s=14.0,
            max_hits=60,
        )

    try:
        stage("wave1_retrieval", {"pmb_live": pmb_enabled})
        if pmb_enabled:
            with ThreadPoolExecutor(max_workers=2) as pool:
                loc_fut = pool.submit(_run_wave1_local)
                pmb_fut = pool.submit(_run_wave1_pmb)
                try:
                    local_evidences = loc_fut.result(timeout=18.0) or []
                except FuturesTimeoutError:
                    logger.warning("chat_planner wave1 local timeout")
                    local_evidences = []
                try:
                    pmb_res = pmb_fut.result(timeout=18.0)
                except FuturesTimeoutError:
                    pmb_res = {"status": "unavailable", "hits": []}
                except Exception:  # noqa: BLE001
                    pmb_res = {"status": "unavailable", "hits": []}
        else:
            local_evidences = _run_wave1_local()
            pmb_res = {"status": "disabled", "hits": []}

        if local_evidences:
            sources_used.append("local_index")

        pmb_live_status = str(pmb_res.get("status") or "disabled")
        raw_pmb_hits = list(pmb_res.get("hits") or [])
        if raw_pmb_hits:
            sources_used.append("pmb_portal")
            if pmb_res.get("section_hits"):
                sources_used.append("pmb_site_sections")
            # Tenta enriquecer com JSON/PDF quando o trecho HTML veio curto
            enriched_pmb = enrich_pmb_hits(
                plan.resolved_query,
                raw_pmb_hits,
                max_scan=8,
                max_downloads=4,
            )
            chosen_pmb = enriched_pmb or raw_pmb_hits
            pmb_evidences = pmb_hits_as_evidences(
                chosen_pmb, limit=60, municipality=municipality or "Bauru"
            )
            for ev in pmb_evidences:
                ev["provenance"] = "pmb"

        wave1_pool = [*local_evidences, *pmb_evidences]
        stage(
            "wave1_done",
            {
                "local_hits": len(local_evidences),
                "pmb_hits": len(pmb_evidences),
                "pmb_status": pmb_live_status,
            },
        )

        # Wave 2 — Entity-hopping em name_mentions / identifiers
        wave2_evidences: list[dict[str, Any]] = []
        hopped_names: list[str] = []
        hopped_ids: list[str] = []
        if conn is not None and plan.temporal_mode and (wave1_pool or plan.target_entities):
            stage("wave2_entity_hopping")
            wave2_evidences, hopped_names, hopped_ids = _run_wave2_entity_hopping(
                conn,
                wave1_pool,
                plan,
                municipality=municipality,
                year=effective_year,
                limit=80,
            )
            if wave2_evidences and "local_index" not in sources_used:
                sources_used.append("local_index")
            if wave2_evidences:
                sources_used.append("entity_hopping")
            stage(
                "wave2_done",
                {
                    "entities": len(hopped_names),
                    "matriculas": len(hopped_ids),
                    "hopped_hits": len(wave2_evidences),
                },
            )

        # Wave 2 opcional no portal PMB para entidades descobertas (se portal OK e pouca cobertura local)
        if (
            pmb_enabled
            and pmb_live_status in {"ok", "empty"}
            and hopped_names
            and len(wave2_evidences) == 0
            and (time.perf_counter() - started) < 12.0
        ):
            extra_pmb = search_pmb_site(
                hopped_names[:2],
                intent="person_history",
                include_dom=True,
                include_sections=False,
                timeout=8.0,
                budget_s=8.0,
                max_hits=20,
            )
            if extra_pmb.get("hits"):
                extra_ev = pmb_hits_as_evidences(
                    extra_pmb["hits"], limit=20, municipality=municipality or "Bauru"
                )
                for ev in extra_ev:
                    ev["provenance"] = "pmb"
                pmb_evidences.extend(extra_ev)

        cov: dict[str, Any] | None = None
        if conn is not None:
            try:
                cov = corpus_coverage(conn)
            except sqlite3.Error:
                cov = None

        all_evidences = [*local_evidences, *pmb_evidences, *wave2_evidences]
        stage("reconcile_timeline", {"pool_size": len(all_evidences)})
        reconciled = reconcile_timeline(
            all_evidences,
            query=plan.original_query,
            intent=plan.intent,
            target_unit=plan.target_unit,
            target_entities=plan.target_entities,
            corpus_cov=cov,
            pmb_live_status=pmb_live_status,
            max_evidences=80,
        )
        stage(
            "done",
            {
                "evidences": reconciled["total_evidences"],
                "entities": len(reconciled["entities"]),
            },
        )
        return {
            "plan": plan,
            "reconciled": reconciled,
            "sources_used": list(dict.fromkeys(sources_used)),
            "pmb_live_status": pmb_live_status,
            "stages": stages,
            "duration_ms": int((time.perf_counter() - started) * 1000),
        }
    finally:
        if owns_conn and conn is not None:
            conn.close()
