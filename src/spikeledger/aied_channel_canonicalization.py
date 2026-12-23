"""Normalize a contact label only after establishing its signal role."""

from __future__ import annotations

import re


def _normalize_text(raw: object) -> str:
    s = str("" if raw is None else raw).strip().upper()
    s = s.replace("\ufeff", "")
    s = s.replace("–", "-").replace("—", "-")
    return s


def canonicalize_channel_label(raw: object) -> str:
    s = _normalize_text(raw)
    if not s:
        return ""

    s = re.sub(r"^EEG[\s_:\-]*", "", s)
    s = re.sub(r"[\s_:\-]*REF(?:ERENCE)?(?:[\s_:\-]*0+)?$", "", s)
    s = s.strip()

    m = re.fullmatch(r"POL[\s_:\-]*([A-Z]{1,3})[\s_:\-]*(\d+)", s)
    if m:
        return f"{m.group(1)}{int(m.group(2))}"

    m = re.fullmatch(r"([A-Z]{1,3})[\s_:\-]*SEEG[\s_:\-]*(\d+)", s)
    if m:
        return f"{m.group(1)}{int(m.group(2))}"

    m = re.fullmatch(r"([A-Z]{1,3})[\s_:\-]*(\d+)", s)
    if m:
        return f"{m.group(1)}{int(m.group(2))}"

    m = re.fullmatch(r"([A-Z]{1,3})[\s_:\-]+.*?(\d+)", s)
    if m:
        return f"{m.group(1)}{int(m.group(2))}"

    compact = re.sub(r"[\s_:\-]+", "", s)

    m = re.fullmatch(r"([A-Z])(?:[A-Z]{2,})(\d+)", compact)
    if m:
        return f"{m.group(1)}{int(m.group(2))}"

    m = re.fullmatch(r"([A-Z]{1,3}).*?(\d+)", compact)
    if m:
        return f"{m.group(1)}{int(m.group(2))}"

    return compact


def validate_ref0_canonicalization(raw: object, canonical: str) -> None:
    s = _normalize_text(raw)
    s = re.sub(r"^EEG[\s_:\-]*", "", s)
    m = re.fullmatch(r"([A-Z]{1,3})[\s_:\-]*(\d+)[\s_:\-]*REF[\s_:\-]*0+", s)
    if not m:
        return
    expected = f"{m.group(1)}{int(m.group(2))}"
    if canonical != expected:
        raise ValueError(
            f"Ref-0 canonicalization mismatch: raw={raw!r} canonical={canonical!r} expected={expected!r}"
        )
