#!/usr/bin/env python3
"""
Certificação viva da API (Fly/produção) — não é fixture unitária.

Uso:
  python scripts/certify_live_search.py
  python scripts/certify_live_search.py https://oficio-claro-bauru.fly.dev

Critério: cada caso em tests/live_certification_cases.json precisa passar.
Casos retidos (held-out) e negativos existem para evitar overfitting a um gabarito.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (ROOT / "tests" / "live_certification_cases.json").read_text(encoding="utf-8")
)


def _http_json(method: str, url: str, body: dict | None = None, timeout: int = 120) -> dict:
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower())


def _check_search(base: str, case: dict) -> list[str]:
    errors: list[str] = []
    payload = _http_json(
        "POST",
        f"{base.rstrip('/')}/api/search",
        {
            "query": case["query"],
            "limit": max(10, int(case.get("top_n") or 5)),
            "fast": True,
            "use_llm": False,
        },
    )
    status = payload.get("status")
    if case.get("must_status") and status not in case["must_status"]:
        errors.append(f"status={status} expected {case['must_status']}")
    if case.get("must_refusal"):
        if payload.get("refusal_reason") != case["must_refusal"]:
            errors.append(
                f"refusal={payload.get('refusal_reason')!r} "
                f"expected {case['must_refusal']!r}"
            )
        return errors

    acts = payload.get("acts") or []
    top_n = int(case.get("top_n") or 5)
    top = acts[:top_n]
    urls = " ".join(a.get("source_url") or "" for a in top)
    excerpts = " ".join(
        f"{a.get('excerpt') or ''} {a.get('title') or ''}" for a in top
    )
    blob = _norm(excerpts)

    for needle in case.get("must_url_substr") or []:
        if needle not in urls:
            errors.append(f"missing url substr {needle!r} in top {top_n}: {urls[:200]}")
    for needle in case.get("must_not_url_substr") or []:
        if needle in urls:
            errors.append(f"forbidden url substr {needle!r} present")
    for term in case.get("must_excerpt_terms") or []:
        if _norm(term) not in blob:
            errors.append(f"missing excerpt term {term!r}")
    for term in case.get("must_not_excerpt_terms") or []:
        if _norm(term) in blob:
            errors.append(f"forbidden excerpt term {term!r}")
    for stem in case.get("must_excerpt_stems") or []:
        if not re.search(rf"(?<![a-z0-9]){re.escape(_norm(stem))}", blob):
            errors.append(f"missing excerpt stem {stem!r}")
    return errors


def _check_locate(base: str, case: dict) -> list[str]:
    errors: list[str] = []
    q = urllib.parse.quote(case["query"])
    payload = _http_json(
        "GET", f"{base.rstrip('/')}/api/locate?q={q}&limit=80", timeout=90
    )
    n = int(payload.get("pmb_hit_count") or payload.get("hit_count") or 0)
    need = int(case.get("min_pmb_hits") or 1)
    if n < need:
        errors.append(f"pmb_hit_count={n} expected>={need}")
    return errors


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "https://oficio-claro-bauru.fly.dev"
    print(f"certify_live_search → {base}")
    failed = 0
    for case in CASES:
        cid = case["id"]
        role = case.get("role")
        try:
            if case.get("endpoint") == "locate":
                errors = _check_locate(base, case)
            else:
                errors = _check_search(base, case)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            errors = [f"request error: {exc}"]
        if errors:
            failed += 1
            print(f"FAIL {cid} ({role}): {case['query']!r}")
            for err in errors:
                print(f"  - {err}")
        else:
            print(f"OK   {cid} ({role}): {case['query']!r}")
    if failed:
        print(f"FAILED {failed}/{len(CASES)}")
        return 1
    print(f"PASSED {len(CASES)}/{len(CASES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
