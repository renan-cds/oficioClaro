"""Ordenação cronológica e reconciliação temporal multi-ato (Ofício Claro v2)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from backend.ingestion.metadata import format_edition_display
from backend.ingestion.pmb_search import extract_pdf_url_metadata
from backend.processing.act_kind import (
    LIFECYCLE_LABELS,
    LIFECYCLE_STAGE_ORDER,
    classify_lifecycle_event,
)
from backend.processing.identifiers import MATRICULA_RE

_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_BR_DATE_RE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_DOC_DATE_RE = re.compile(r"dom_(\d{4})(\d{2})(\d{2})_", re.IGNORECASE)
_URL_DATE_RE = re.compile(r"do_(\d{4})(\d{2})(\d{2})_", re.IGNORECASE)

_PARTICLES = frozenset({"da", "de", "do", "das", "dos", "e"})

_UPPER_NAME_RE = re.compile(
    r"(?:^|[^A-Za-zÀ-ÿ])"
    r"([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ]{2,}(?:\s+(?:da|de|do|das|dos|e|DA|DE|DO|DAS|DOS|E|[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ]{2,})){1,5})"
    r"(?=[^A-Za-zÀ-ÿ]|$)"
)
_TITLE_NAME_RE = re.compile(
    r"\b([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][a-záàâãéêíóôõúç]{2,}"
    r"(?:\s+(?:da|de|do|das|dos|e|[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][a-záàâãéêíóôõúç]{2,})){1,5})\b"
)

_LEADING_CUES = frozenset(
    {
        "servidor",
        "servidora",
        "servidores",
        "funcionario",
        "funcionaria",
        "candidato",
        "candidata",
        "nomeia",
        "nomear",
        "nomeado",
        "nomeada",
        "exonera",
        "exonerar",
        "exonerado",
        "exonerada",
        "empossa",
        "empossado",
        "empossada",
        "aposenta",
        "aposentado",
        "aposentada",
        "designa",
        "designado",
        "designada",
        "convoca",
        "convocado",
        "convocada",
        "aprovado",
        "aprovada",
        "classificado",
        "classificada",
        "habilitado",
        "habilitada",
        "fica",
        "sr",
        "sra",
        "dr",
        "dra",
    }
)

_NON_PERSON_TOKENS = frozenset(
    {
        "prefeitura",
        "municipal",
        "municipio",
        "diario",
        "oficial",
        "secretaria",
        "saude",
        "administracao",
        "financas",
        "planejamento",
        "estado",
        "paulo",
        "bauru",
        "brasil",
        "republica",
        "gabinete",
        "procuradoria",
        "conselho",
        "comissao",
        "camara",
        "departamento",
        "divisao",
        "secao",
        "setor",
        "coordenadoria",
        "diretoria",
        "gerencia",
        "fundacao",
        "autarquia",
        "funprev",
        "emdurb",
        "samu",
        "dae",
        "unidade",
        "basica",
        "posto",
        "estrategia",
        "familia",
        "agente",
        "agentes",
        "comunitario",
        "comunitaria",
        "comunitarios",
        "comunitarias",
        "combate",
        "endemias",
        "enfermeiro",
        "enfermeira",
        "medico",
        "medica",
        "tecnico",
        "tecnica",
        "auxiliar",
        "cargo",
        "cargos",
        "efetivo",
        "efetiva",
        "temporario",
        "temporaria",
        "contrato",
        "contratos",
        "processo",
        "seletivo",
        "concurso",
        "publico",
        "publica",
        "publicacoes",
        "publicacao",
        "edital",
        "editais",
        "portaria",
        "portarias",
        "decreto",
        "decretos",
        "resolucao",
        "termo",
        "posse",
        "nomeacao",
        "exoneracao",
        "aposentadoria",
        "homologacao",
        "homologa",
        "classificacao",
        "lista",
        "relacao",
        "quadro",
        "anexo",
        "matricula",
        "ubs",
        "usf",
        "upa",
        "esf",
        "cta",
        "sms",
        "acs",
        "ace",
        "caps",
        "cms",
        "rpps",
        "sus",
        "psf",
        "nasf",
        "pmb",
        "santa",
        "edwirges",
        "eduvirges",
        "nucleo",
        "vila",
        "jardim",
        "parque",
        "residencial",
        "centro",
        "distrito",
        "estagio",
        "probatorio",
        "pedido",
        "oficio",
        "virtude",
        "decorrente",
        "substituicao",
        "vaga",
        "servidor",
        "servidora",
        "servidores",
        "funcionario",
        "funcionaria",
        "candidato",
        "candidata",
        "classificado",
        "classificada",
        "aprovado",
        "aprovada",
        "habilitado",
        "habilitada",
        "convocado",
        "convocada",
        "empossado",
        "empossada",
        "exonerado",
        "exonerada",
        "aposentado",
        "aposentada",
        "demitido",
        "demitida",
        "demissao",
        "vacancia",
        "desligamento",
        "rescisao",
        "remocao",
        "relotacao",
        "lotacao",
        "lotado",
        "lotada",
        "designacao",
        "designa",
        "nomeia",
        "exonera",
        "empossa",
        "aposenta",
        "lei",
        "leis",
        "artigo",
        "paragrafo",
        "inciso",
        "item",
        "geral",
        "pessoal",
        "recursos",
        "humanos",
        "sistema",
        "unico",
        "vigilancia",
        "epidemiologica",
        "sanitaria",
        "atencao",
        "primaria",
        "hospital",
        "pronto",
        "atendimento",
        "regulamento",
        "norma",
        "normativa",
        "aviso",
        "comunicado",
        "errata",
        "extrato",
        "ata",
        "sessao",
        "ordinaria",
        "extraordinaria",
        "janeiro",
        "fevereiro",
        "marco",
        "abril",
        "maio",
        "junho",
        "julho",
        "agosto",
        "setembro",
        "outubro",
        "novembro",
        "dezembro",
        "segunda",
        "terca",
        "quarta",
        "quinta",
        "sexta",
        "sabado",
        "domingo",
        "fica",
        "torna",
        "sem",
        "efeito",
        "resolve",
        "decreta",
        "concede",
        "autoriza",
        "exercicio",
        "jornada",
        "semanal",
        "horas",
        "salario",
        "vencimento",
        "referencia",
        "padrao",
        "regime",
        "estatutario",
        "celetista",
        "testagem",
        "aconselhamento",
        "servico",
        "movel",
        "urgencia",
    }
)


def _strip_accents_lower(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()


def _format_display_name(raw: str) -> str:
    words = [w for w in raw.strip().split() if w]
    out: list[str] = []
    for i, w in enumerate(words):
        low = w.lower()
        if i > 0 and low in _PARTICLES:
            out.append(low)
        else:
            out.append(w[0].upper() + w[1:].lower())
    return " ".join(out)


def format_date_br(raw: str | None) -> str | None:
    if not raw:
        return None
    text = str(raw).strip()
    m = _ISO_DATE_RE.match(text)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    bm = _BR_DATE_RE.search(text)
    if bm:
        return f"{bm.group(1)}/{bm.group(2)}/{bm.group(3)}"
    return text or None


def extract_iso_date(item: dict[str, Any]) -> str:
    """Extrai data ISO YYYY-MM-DD de publication_date, document_id, source_url ou title."""
    raw = str(item.get("publication_date") or "").strip()
    m = _ISO_DATE_RE.match(raw)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    mb = _BR_DATE_RE.search(raw)
    if mb:
        return f"{mb.group(3)}-{mb.group(2)}-{mb.group(1)}"
    doc_id = str(item.get("document_id") or "")
    md = _DOC_DATE_RE.search(doc_id)
    if md:
        return f"{md.group(1)}-{md.group(2)}-{md.group(3)}"
    url = str(item.get("source_url") or item.get("pdf_url") or "")
    mu = _URL_DATE_RE.search(url)
    if mu:
        return f"{mu.group(1)}-{mu.group(2)}-{mu.group(3)}"
    title = str(item.get("title") or "")
    mt = _BR_DATE_RE.search(title)
    if mt:
        return f"{mt.group(3)}-{mt.group(2)}-{mt.group(1)}"
    return ""


def _clean_person_candidate(candidate: str) -> str | None:
    words = [w.strip(".,;:()-") for w in (candidate or "").split() if w.strip(".,;:()-")]
    while words and _strip_accents_lower(words[0]) in (_LEADING_CUES | _PARTICLES):
        words.pop(0)
    while words and _strip_accents_lower(words[-1]) in (_LEADING_CUES | _PARTICLES):
        words.pop()
    if len(words) < 2 or len(words) > 6:
        return None
    non_particles = 0
    for w in words:
        norm = _strip_accents_lower(w)
        if not norm or any(ch.isdigit() for ch in norm):
            return None
        if norm in _PARTICLES:
            continue
        if len(norm) < 2 or norm in _NON_PERSON_TOKENS:
            return None
        non_particles += 1
    if non_particles < 2:
        return None
    return _format_display_name(" ".join(words))


def extract_person_names(text: str) -> list[str]:
    """Extrai nomes próprios prováveis de servidores/candidatos no texto do DOM."""
    raw = text or ""
    found: dict[str, str] = {}

    for pattern in (_UPPER_NAME_RE, _TITLE_NAME_RE):
        for match in pattern.finditer(raw):
            cleaned = _clean_person_candidate(match.group(1))
            if not cleaned:
                continue
            key = _strip_accents_lower(cleaned)
            if key not in found:
                found[key] = cleaned

    return list(found.values())


def _extract_nearby_matriculas(text: str, entity_name: str) -> list[str]:
    norm_text = _strip_accents_lower(text)
    norm_ent = re.sub(r"\s+", " ", _strip_accents_lower(entity_name)).strip()
    if not norm_ent:
        return []
    out: list[str] = []
    start = 0
    while True:
        idx = norm_text.find(norm_ent, start)
        if idx < 0:
            break
        end = idx + len(norm_ent)
        after = text[end : min(len(text), end + 55)]
        after_cut = re.split(r"[;\n]|\s+e\s+[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ]", after, maxsplit=1)[0]
        m_after = MATRICULA_RE.search(after_cut)
        if m_after:
            digits = re.sub(r"\D", "", m_after.group(1)).lstrip("0") or m_after.group(1)
            if digits and digits not in out:
                out.append(digits)
        else:
            before = text[max(0, idx - 35) : idx]
            before_parts = re.split(r"[;.\n]|\s+e\s+", before)
            before_clause = before_parts[-1] if before_parts else before
            matches_before = list(MATRICULA_RE.finditer(before_clause))
            if matches_before:
                m_before = matches_before[-1]
                digits = re.sub(r"\D", "", m_before.group(1)).lstrip("0") or m_before.group(1)
                if digits and digits not in out:
                    out.append(digits)
        start = end
    return out


def _dedupe_merge_key(item: dict[str, Any]) -> tuple[str, int]:
    doc_id = (item.get("document_id") or "").strip()
    url = (item.get("source_url") or item.get("pdf_url") or "").split("#")[0].strip()
    page = item.get("page_number")
    page_num = int(page) if isinstance(page, int) or (isinstance(page, str) and page.isdigit()) else 0
    return (doc_id or url or str(item.get("chunk_id") or id(item)), page_num)


def sort_evidences_chronological(evidences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Deduplica por (documento/URL, página) preservando o texto mais rico e ordena
    cronologicamente do mais antigo para o mais recente.
    """
    merged: dict[tuple[str, int], dict[str, Any]] = {}
    for raw in evidences:
        item = dict(raw)
        url = str(item.get("source_url") or item.get("pdf_url") or "")
        if url:
            url_meta = extract_pdf_url_metadata(url, label=str(item.get("title") or ""))
            if not item.get("document_id") and url_meta["document_id"]:
                item["document_id"] = url_meta["document_id"]
            if not item.get("publication_date") and url_meta["publication_date"]:
                item["publication_date"] = url_meta["publication_date"]
            if item.get("edition") is None and url_meta["edition"] is not None:
                item["edition"] = url_meta["edition"]
            if item.get("edition_label") is None and url_meta["edition_label"] is not None:
                item["edition_label"] = url_meta["edition_label"]

        key = _dedupe_merge_key(item)
        existing = merged.get(key)
        if existing is None:
            merged[key] = item
        else:
            if len(str(item.get("text") or "")) > len(str(existing.get("text") or "")):
                existing["text"] = item["text"]
            for field in (
                "document_id",
                "publication_date",
                "edition",
                "edition_label",
                "title",
                "act_number",
                "page_count",
                "source_url",
                "pdf_url",
            ):
                if not existing.get(field) and item.get(field):
                    existing[field] = item[field]
            old_q = list(existing.get("matched_queries") or [])
            for q in item.get("matched_queries") or []:
                if q not in old_q:
                    old_q.append(q)
            if old_q:
                existing["matched_queries"] = old_q
            existing["score"] = max(
                float(existing.get("score") or 0.0),
                float(item.get("score") or 0.0),
            )

    items = list(merged.values())

    def _sort_key(item: dict[str, Any]) -> tuple[int, str, int, int, int]:
        iso = extract_iso_date(item)
        has_date_rank = 0 if iso else 1
        raw_ed = item.get("edition")
        ed_num = (
            int(raw_ed)
            if isinstance(raw_ed, int) or (isinstance(raw_ed, str) and raw_ed.isdigit())
            else 999999
        )
        raw_pg = item.get("page_number")
        pg_num = (
            int(raw_pg)
            if isinstance(raw_pg, int) or (isinstance(raw_pg, str) and raw_pg.isdigit())
            else 999999
        )
        lc = classify_lifecycle_event(str(item.get("text") or item.get("excerpt") or ""))
        return (has_date_rank, iso, ed_num, pg_num, int(lc["stage_rank"]))

    items.sort(key=_sort_key)
    return items


def _entity_in_text(entity_name: str, text: str) -> bool:
    norm_ent = re.sub(r"\s+", " ", _strip_accents_lower(entity_name)).strip()
    norm_text = re.sub(r"\s+", " ", _strip_accents_lower(text))
    if not norm_ent or not norm_text:
        return False
    return bool(
        re.search(rf"(?<![a-z0-9]){re.escape(norm_ent)}(?![a-z0-9])", norm_text)
    )


def _transfer_is_into_unit(text: str, entity_name: str, target_unit: str | None) -> bool:
    if not target_unit:
        return False
    norm_text = _strip_accents_lower(text)
    norm_unit = _strip_accents_lower(target_unit)
    if norm_unit not in norm_text:
        return False
    return bool(re.search(rf"\bpara\b[^.\n]{{0,80}}{re.escape(norm_unit)}", norm_text))


def _build_coverage_warning(
    ordered: list[dict[str, Any]],
    *,
    corpus_cov: dict[str, Any] | None,
    pmb_live_status: str,
) -> str:
    dated = [ev.get("publication_date_iso") for ev in ordered if ev.get("publication_date_iso")]
    parts: list[str] = []
    if dated:
        parts.append(
            f"Atos analisados cobrem de {format_date_br(dated[0])} a {format_date_br(dated[-1])} "
            f"({len(ordered)} ocorrência(s) em ordem cronológica)."
        )
    elif ordered:
        parts.append(f"Analisadas {len(ordered)} ocorrência(s) sem data estruturada completa.")
    else:
        parts.append("Nenhuma ocorrência localizada nas fontes consultadas.")

    if corpus_cov and int(corpus_cov.get("total") or 0) > 0:
        min_d = format_date_br(str(corpus_cov.get("min_date") or ""))
        max_d = format_date_br(str(corpus_cov.get("max_date") or ""))
        total = int(corpus_cov["total"])
        gaps = corpus_cov.get("gaps") or []
        gap_txt = (
            f" Lacunas locais em: {', '.join(str(g) for g in gaps)}."
            if gaps
            else ""
        )
        parts.append(f"Índice local: {total} edições ({min_d} a {max_d}).{gap_txt}")

    if pmb_live_status == "ok":
        parts.append("Pesquisa direta no portal oficial da PMB consultada ao vivo.")
    elif pmb_live_status == "unavailable":
        parts.append("Portal oficial da PMB indisponível/sem resposta nesta consulta (resultado restrito à base local).")
    elif pmb_live_status == "empty":
        parts.append("Pesquisa direta no portal oficial da PMB consultada (sem acréscimos).")
    else:
        parts.append("Consulta executada sobre o índice local.")

    parts.append(
        "A situação indicada reflete apenas as publicações oficiais recuperadas — confira os PDFs de referência."
    )
    return " ".join(parts)


def reconcile_timeline(
    evidences: list[dict[str, Any]],
    *,
    query: str = "",
    intent: str = "temporal_roster",
    target_unit: str | None = None,
    target_entities: list[str] | None = None,
    corpus_cov: dict[str, Any] | None = None,
    pmb_live_status: str = "disabled",
    max_evidences: int = 80,
) -> dict[str, Any]:
    """
    Ordena evidências do mais antigo ao mais recente, atribui citações [E1]..[Ek]
    e pré-reconcilia o status funcional de cada entidade identificada.
    """
    chronological = sort_evidences_chronological(evidences)

    # Se o pool for muito grande, preserva atos de ciclo de vida acima de ruído genérico
    # antes de aplicar o teto de síntese, mantendo a ordem cronológica ao final.
    if len(chronological) > max_evidences:
        scored_keep: list[tuple[int, int, dict[str, Any]]] = []
        for idx, ev in enumerate(chronological):
            lc = classify_lifecycle_event(str(ev.get("text") or ev.get("excerpt") or ""))
            priority = 0 if lc["polarity"] in {"exit", "entry", "transfer", "concurso"} else 1
            scored_keep.append((priority, idx, ev))
        scored_keep.sort(key=lambda t: (t[0], t[1]))
        kept_indices = {idx for _, idx, _ in scored_keep[:max_evidences]}
        chronological = [ev for idx, ev in enumerate(chronological) if idx in kept_indices]

    ordered: list[dict[str, Any]] = []
    for idx, raw in enumerate(chronological, start=1):
        ev = dict(raw)
        iso = extract_iso_date(ev)
        ev["evidence_id"] = f"E{idx}"
        ev["publication_date_iso"] = iso or None
        ev["publication_date"] = ev.get("publication_date") or (iso or None)
        ev["publication_date_display"] = format_date_br(iso or ev.get("publication_date"))
        ev["edition_display"] = format_edition_display(
            ev.get("edition"), ev.get("edition_label")
        )
        lc = classify_lifecycle_event(str(ev.get("text") or ev.get("excerpt") or ""))
        ev["lifecycle_kind"] = lc["kind"]
        ev["lifecycle_label"] = lc["label"]
        ev["lifecycle_polarity"] = lc["polarity"]
        ordered.append(ev)

    # Identifica entidades (explicitamente pedidas + detectadas nos textos).
    entity_map: dict[str, str] = {}
    for name in target_entities or []:
        cleaned = _format_display_name(name)
        key = _strip_accents_lower(cleaned)
        if key:
            entity_map[key] = cleaned

    if intent != "person_history" or not entity_map:
        for ev in ordered:
            blob = str(ev.get("text") or ev.get("excerpt") or "")
            for name in extract_person_names(blob):
                key = _strip_accents_lower(name)
                if key not in entity_map:
                    entity_map[key] = name

    entities: list[dict[str, Any]] = []
    for key, display_name in entity_map.items():
        events: list[dict[str, Any]] = []
        matriculas: list[str] = []
        for ev in ordered:
            blob = str(ev.get("text") or ev.get("excerpt") or "")
            if not _entity_in_text(display_name, blob):
                continue
            for mat in _extract_nearby_matriculas(blob, display_name):
                if mat not in matriculas:
                    matriculas.append(mat)
            lc = classify_lifecycle_event(blob, entity_name=display_name)
            events.append(
                {
                    "evidence_id": ev["evidence_id"],
                    "date": ev.get("publication_date_iso"),
                    "date_display": ev.get("publication_date_display"),
                    "document_id": ev.get("document_id"),
                    "edition": ev.get("edition"),
                    "page_number": ev.get("page_number"),
                    "kind": lc["kind"],
                    "label": lc["label"],
                    "polarity": lc["polarity"],
                    "blob": blob,
                }
            )
        if not events:
            continue

        # Pré-reconciliação cronológica (events já estão antigo -> recente).
        has_entry = any(e["polarity"] == "entry" for e in events)
        has_concurso = any(e["polarity"] == "concurso" for e in events)
        meaningful = [e for e in events if e["polarity"] != "neutral"]
        last = meaningful[-1] if meaningful else events[-1]

        if last["polarity"] == "exit":
            status = "exonerado_ou_desligado"
            status_label = (
                "Aposentado/desligado"
                if last["kind"] == "aposentadoria"
                else "Exonerado/desligado"
            )
        elif last["polarity"] == "transfer":
            if _transfer_is_into_unit(last["blob"], display_name, target_unit):
                status = "ativo_segundo_dom"
                status_label = "Ativo segundo o DOM"
            else:
                status = "transferido_ou_removido"
                status_label = "Transferido/removido"
        elif has_entry:
            status = "ativo_segundo_dom"
            status_label = "Ativo segundo o DOM"
        elif has_concurso:
            status = "classificado_sem_posse_encontrada"
            status_label = "Aprovado/citado em edital sem posse localizada"
        else:
            status = "mencionado_sem_status_conclusivo"
            status_label = "Mencionado sem ato conclusivo de posse/saída"

        compact_events = [
            {k: v for k, v in e.items() if k != "blob"} for e in events
        ]
        entities.append(
            {
                "name": display_name,
                "key": key,
                "matriculas": matriculas,
                "status": status,
                "status_label": status_label,
                "last_event": compact_events[-1],
                "events": compact_events,
            }
        )

    active_entities = [e for e in entities if e["status"] == "ativo_segundo_dom"]
    exited_entities = [e for e in entities if e["status"] == "exonerado_ou_desligado"]
    transferred_entities = [
        e for e in entities if e["status"] == "transferido_ou_removido"
    ]
    pending_entities = [
        e for e in entities if e["status"] == "classificado_sem_posse_encontrada"
    ]

    dated = [ev["publication_date_iso"] for ev in ordered if ev.get("publication_date_iso")]
    date_range = {
        "from": dated[0] if dated else None,
        "to": dated[-1] if dated else None,
        "from_display": format_date_br(dated[0]) if dated else None,
        "to_display": format_date_br(dated[-1]) if dated else None,
    }

    coverage_warning = _build_coverage_warning(
        ordered,
        corpus_cov=corpus_cov,
        pmb_live_status=pmb_live_status,
    )

    return {
        "query": query,
        "intent": intent,
        "target_unit": target_unit,
        "ordered_evidences": ordered,
        "total_evidences": len(ordered),
        "entities": entities,
        "active_entities": active_entities,
        "exited_entities": exited_entities,
        "transferred_entities": transferred_entities,
        "pending_entities": pending_entities,
        "date_range": date_range,
        "coverage_warning": coverage_warning,
        "pmb_live_status": pmb_live_status,
    }
