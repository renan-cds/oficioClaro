#!/usr/bin/env python3
"""
Teste de PROXIMIDADE Ofício Claro ↔ portal PMB.

Importante: o retorno da prefeitura NÃO é gabarito.
- Serve para ver sobreposição de URLs/edições na janela recente do portal (~50).
- Casos históricos (fora da janela) podem existir só no espelho — isso é esperado.
- Homônimos filtrados por nós e listados pelo portal também são esperados.

Uso:
  python scripts/proximity_pmb_check.py
  python scripts/proximity_pmb_check.py https://oficio-claro-bauru.fly.dev
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://oficio-claro-bauru.fly.dev").rstrip(
    "/"
)

CASES = [
    {
        "id": "protocol_37135",
        "kind": "locate",
        "q": "37135",
        "note": "Paridade numérica de protocolo (proximidade forte).",
        "min_overlap_ratio": 0.8,
        "expect_pmb_min": 18,
    },
    {
        "id": "nome_renan",
        "kind": "search",
        "q": "renan costa dos santos",
        "note": "Portal é janela curta/OR; espelho pode ter mais. Proximidade = overlap de PDFs quando ambos têm.",
        "min_our": 1,
    },
    {
        "id": "exo_renan",
        "kind": "search",
        "q": "exoneração renan costa dos santos",
        "note": "Política estrita pode filtrar HTML do portal; 4099 pode estar só no espelho.",
        "min_our": 1,
        "prefer_url_substr": "do_20260228_4099.pdf",
    },
    {
        "id": "exo_corpassi",
        "kind": "search",
        "q": "exoneração ana beatriz corpassi",
        "note": "Proximidade com portal se 4151 ainda na janela; senão espelho/enrich.",
        "min_our": 1,
        "prefer_url_substr": "do_20260709_4151.pdf",
    },
]


def _http_json(
    method: str,
    url: str,
    body: dict | None = None,
    timeout: int = 180,
    retries: int = 3,
) -> dict:
    import time

    data = None
    headers = {"Accept": "application/json", "User-Agent": "oficioClaro-proximity/1"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            msg = str(exc)
            # Fly auto-stop / cold start / gateway — retry
            if attempt + 1 < retries and any(
                x in msg for x in ("502", "503", "504", "timed out", "Timeout")
            ):
                time.sleep(2 ** attempt)
                continue
            raise
    assert last_err is not None
    raise last_err


def _pdf_key(url: str) -> str:
    path = (url or "").split("?")[0].split("#")[0]
    name = path.rsplit("/", 1)[-1].lower()
    return name


def _our_urls(payload: dict) -> list[str]:
    acts = payload.get("acts") or []
    return [a.get("source_url") or "" for a in acts]


def _locate(q: str) -> dict:
    return _http_json(
        "GET", f"{BASE}/api/locate?q={urllib.parse.quote(q)}&limit=80", timeout=120
    )


def _search(q: str) -> dict:
    return _http_json(
        "POST",
        f"{BASE}/api/search",
        {
            "query": q,
            "limit": 20,
            "fast": True,
            "use_llm": False,
        },
        timeout=180,
    )


def main() -> int:
    print(f"proximity_pmb_check → {BASE}")
    print(
        "AVISO: PMB não é gabarito — só proximidade na janela do portal; "
        "espelho pode (e deve) cobrir histórico filtrado.\n"
    )
    rows = []
    fail = 0
    for case in CASES:
        q = case["q"]
        try:
            if case["kind"] == "locate":
                loc = _locate(q)
                pmb_n = int(loc.get("pmb_hit_count") or 0)
                our_n = int(loc.get("hit_count") or len(loc.get("acts") or []))
                # locate acts are primarily PMB
                our_keys = {_pdf_key(u) for u in _our_urls(loc) if u}
                # For locate, pmb_hit_count is the portal proximity signal
                ok = pmb_n >= int(case.get("expect_pmb_min") or 1) and our_n >= int(
                    case.get("expect_pmb_min") or 1
                )
                ratio = (our_n / pmb_n) if pmb_n else 0.0
                if case.get("min_overlap_ratio") and ratio < float(
                    case["min_overlap_ratio"]
                ):
                    # still OK if we returned at least min and portal is source
                    if "pmb" not in " ".join(loc.get("sources_used") or []).lower() and "locator" not in (
                        loc.get("mode") or ""
                    ):
                        ok = False
                row = {
                    "id": case["id"],
                    "ok": ok,
                    "pmb_hits": pmb_n,
                    "our_hits": our_n,
                    "overlap_pdfs": len(our_keys),
                    "ratio_our_over_pmb": round(ratio, 2),
                    "status": loc.get("status"),
                    "mode": loc.get("mode"),
                    "note": case["note"],
                    "top": list(our_keys)[:5],
                }
            else:
                search = _search(q)
                # Also pull locate-style portal window for the same string when useful
                loc = _locate(q)
                pmb_n = int(loc.get("pmb_hit_count") or 0)
                pmb_keys = {_pdf_key(u) for u in _our_urls(loc) if u}
                our_urls = _our_urls(search)
                our_keys = {_pdf_key(u) for u in our_urls if u}
                overlap = our_keys & pmb_keys
                prefer = case.get("prefer_url_substr")
                prefer_ok = True
                if prefer:
                    prefer_ok = any(prefer.lower() in (u or "").lower() for u in our_urls)
                ok = len(our_keys) >= int(case.get("min_our") or 1) and prefer_ok
                row = {
                    "id": case["id"],
                    "ok": ok,
                    "pmb_window_hits": pmb_n,
                    "pmb_window_pdfs": len(pmb_keys),
                    "our_hits": len(our_keys),
                    "overlap_with_pmb_window": len(overlap),
                    "overlap_pdfs": sorted(overlap)[:8],
                    "only_ours": sorted(our_keys - pmb_keys)[:8],
                    "status": search.get("status"),
                    "mode": search.get("mode"),
                    "sources": search.get("sources_used"),
                    "pmb_raw": search.get("pmb_raw_count"),
                    "pmb_after_filter": search.get("pmb_after_filter"),
                    "prefer_ok": prefer_ok,
                    "prefer": prefer,
                    "note": case["note"],
                    "top_ours": sorted(our_keys)[:8],
                }
                # Soft signal: if portal had distinctive matches and we have zero overlap,
                # flag but don't always fail (window vs policy).
                if pmb_n >= 5 and len(our_keys) >= 1 and len(overlap) == 0:
                    row["proximity"] = "baixa_na_janela"
                elif len(overlap) > 0:
                    row["proximity"] = "parcial_ou_alta"
                else:
                    row["proximity"] = "espelho_ou_fora_janela"
        except Exception as exc:  # noqa: BLE001
            ok = False
            row = {"id": case["id"], "ok": False, "error": str(exc), "note": case["note"]}
        rows.append(row)
        mark = "OK  " if row.get("ok") else "FAIL"
        if not row.get("ok"):
            fail += 1
        print(f"{mark} {case['id']}: {json.dumps(row, ensure_ascii=False)[:500]}")

    print("\n=== RESUMO (proximidade, não gabarito) ===")
    for row in rows:
        print(
            f"- {row['id']}: ok={row.get('ok')} proximity={row.get('proximity')} "
            f"our={row.get('our_hits')} pmb_window={row.get('pmb_window_hits') or row.get('pmb_hits')}"
        )
    out = ROOT / "docs" / "proximity_last_run.json"
    # Prefer writing under /tmp if docs not writable in some envs — still print.
    try:
        out.write_text(json.dumps({"base": BASE, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSalvo: {out}")
    except OSError:
        tmp = Path("/tmp/proximity_last_run.json")
        tmp.write_text(json.dumps({"base": BASE, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSalvo: {tmp}")

    # Fail only hard functional misses (zero results / prefer URL missing / protocol parity).
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
