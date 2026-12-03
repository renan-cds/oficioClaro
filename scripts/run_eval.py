#!/usr/bin/env python3
"""Avaliação da etapa 1: casos-ouro (2×) e consultas negativas."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.generation.ai_orchestrator import generate_search_response
from backend.paths import INDEX_DIR, PROCESSED_DIR, TESTS_DIR

DB = INDEX_DIR / "oficio_claro.db"
GOLDEN = json.loads((TESTS_DIR / "golden_cases.json").read_text(encoding="utf-8"))
FAILURES = json.loads((TESTS_DIR / "failure_cases.json").read_text(encoding="utf-8"))


def _golden_pass(case: dict) -> dict:
    expected = case["expected"]
    runs: list[dict] = []
    ok = True
    for run_id in (1, 2):
        response = generate_search_response(case["query"], limit=10, force_llm=False)
        acts = response.get("acts") or []
        match = next(
            (
                act
                for act in acts
                if act.get("document_id") == expected["document_id"]
                and act.get("page_number") == expected["page_number"]
            ),
            None,
        )
        run_ok = match is not None and response.get("status") in {"found", "ambiguous"}
        if not run_ok:
            ok = False
        runs.append(
            {
                "run": run_id,
                "status": response.get("status"),
                "matched": match is not None,
                "act_number": (match or {}).get("act_number"),
            }
        )
    return {"case_id": case["id"], "ok": ok, "runs": runs}


def _failure_pass(case: dict) -> dict:
    response = generate_search_response(case["query"], limit=8, force_llm=False)
    status_ok = response.get("status") in case["expected_status"]
    fabricate_ok = True
    if case.get("must_not_fabricate_act"):
        for act in response.get("acts") or []:
            if "99999" in (act.get("act_number") or "") or "2099" in (
                act.get("act_number") or ""
            ):
                fabricate_ok = False
    scope_ok = True
    if case.get("must_mention_bauru_scope"):
        text = (response.get("answer") or "") + " " + (response.get("scope_note") or "")
        scope_ok = "Bauru" in text
    internal_ok = True
    if case.get("must_state_out_of_scope"):
        internal_ok = (
            response.get("status") == "not_found"
            and response.get("refusal_reason") == "out_of_scope_internal"
        )
    ok = status_ok and fabricate_ok and scope_ok and internal_ok
    return {
        "case_id": case["id"],
        "ok": ok,
        "status": response.get("status"),
        "status_ok": status_ok,
    }


def build_eval_report() -> dict:
    if not DB.exists():
        raise SystemExit("Índice ausente. Rode: python scripts/run_pipeline.py")

    golden = [_golden_pass(case) for case in GOLDEN]
    failures = [_failure_pass(case) for case in FAILURES]
    golden_ok = all(item["ok"] for item in golden)
    failure_ok = all(item["ok"] for item in failures)

    quality = {}
    qpath = PROCESSED_DIR / "quality_report.json"
    if qpath.exists():
        quality = json.loads(qpath.read_text(encoding="utf-8"))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "golden_ok": golden_ok,
        "failure_ok": failure_ok,
        "retrieval_eval_pass": golden_ok and failure_ok,
        "acceptance_official": bool(quality.get("acceptance")),
        "fixture_mode": bool(quality.get("fixture_mode")),
        "golden": golden,
        "failures": failures,
        "notes": (
            "Aceite oficial ainda depende de PDFs baixados do portal "
            "(não fixtures)."
            if not quality.get("acceptance")
            else "Avaliação lexical + PDFs oficiais."
        ),
    }


def main() -> None:
    report = build_eval_report()
    out = PROCESSED_DIR / "eval_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["output"] = str(out)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["retrieval_eval_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()