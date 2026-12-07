#!/usr/bin/env python3
"""Diagnóstico: formulário de busca do DOM PMB (rodar na Fly)."""
from __future__ import annotations

import re
import sys

import httpx

URL = "https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx"


def main() -> None:
    term = sys.argv[1] if len(sys.argv) > 1 else "37135"
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        r = client.get(URL)
        print("GET", r.status_code, len(r.text))
        inputs = re.findall(r'name="([^"]+)"', r.text)
        print("inputs_sample", inputs[:20])
        selects = re.findall(r'<select[^>]+name="([^"]+)"', r.text, re.I)
        print("selects", selects)
        if "__VIEWSTATE" not in r.text:
            print("no viewstate")
            return
        vs = re.search(r'id="__VIEWSTATE"\s+value="([^"]*)"', r.text)
        vsg = re.search(r'id="__VIEWSTATEGENERATOR"\s+value="([^"]*)"', r.text)
        ev = re.search(r'id="__EVENTVALIDATION"\s+value="([^"]*)"', r.text)
        # guess search field
        search_name = next(
            (n for n in inputs if "pesq" in n.lower() or "txt" in n.lower() and "data" not in n.lower()),
            None,
        )
        btn = "ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$btnSearch"
        btn_val = re.search(
            rf'name="{re.escape(btn.replace("$", "\\$"))}"[^>]*value="([^"]*)"',
            r.text,
            re.I,
        )
        print("search_field", search_name, "btn", btn, "btn_val", btn_val.group(1) if btn_val else None)
        data: dict[str, str] = {
            "__VIEWSTATE": vs.group(1) if vs else "",
            "__VIEWSTATEGENERATOR": vsg.group(1) if vsg else "",
            "__EVENTVALIDATION": ev.group(1) if ev else "",
        }
        if search_name:
            data[search_name] = term
        data["ctl00$ctl00$ctl01$ExternoBody$content$content_juridico$grpPesquisaTipo"] = (
            "rbPesquisaPalavra"
        )
        if btn:
            data[btn] = "Pesquisar"
        post = client.post(URL, data=data)
        print("POST", post.status_code, len(post.text))
        from backend.ingestion.pmb_search import parse_pmb_result_html

        hits = parse_pmb_result_html(post.text, term=term)
        print("parsed_hits", len(hits))
        for hit in hits[:5]:
            print(hit.get("source_url"), (hit.get("excerpt") or "")[:80])


if __name__ == "__main__":
    main()