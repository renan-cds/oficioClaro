"""Classificação leve de tipo de ato por página/trecho (I6)."""

from __future__ import annotations

import re

_EXONER = re.compile(r"\bexoner", re.IGNORECASE)
_NOMEAC = re.compile(r"\bnomea|\bnomeaç|\bnomeac", re.IGNORECASE)
_PORTARIA = re.compile(r"\bportaria\b", re.IGNORECASE)
_DECRETO = re.compile(r"\bdecreto\b", re.IGNORECASE)
_ATA = re.compile(r"\bata\b", re.IGNORECASE)


def classify_act_kind(text: str) -> str:
    t = text or ""
    if _EXONER.search(t):
        return "exoneracao"
    if _NOMEAC.search(t):
        return "nomeacao"
    if _PORTARIA.search(t):
        return "portaria"
    if _DECRETO.search(t):
        return "decreto"
    if _ATA.search(t):
        return "ata"
    return "outro"