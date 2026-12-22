"""Telecom caller-ID anti-spoofing (010 block), mandatory AI voice disclosure (KR Art. 31 / EU Art. 50), and zero-audio-persistence guards."""

from __future__ import annotations

import re
from typing import Dict, Iterable, Optional, Set

from .errors import ClearsipError

# Korean mobile prefixes (010, 011, 016, 017, 018, 019 and +82-10 equivalents) — STRICTLY FORBIDDEN for SIP caller-ID spoofing
KR_MOBILE_SPOOF_RE = re.compile(r"^(?:\+?82[-\s.]?0?1[016789]|01[016789])\d{7,8}$")

# Permitted registered business / VoIP / landline Korean trunk prefixes (070, 02, 031..064, 15xx/16xx/18xx)
KR_REGISTERED_TRUNK_RE = re.compile(
    r"^(?:(?:\+?82[-\s.]?0?)(?:70|2|3[1-3]|4[1-4]|5[1-5]|6[1-4])\d{7,8}|"
    r"0(?:70|2|3[1-3]|4[1-4]|5[1-5]|6[1-4])\d{7,8}|"
    r"1(?:544|566|577|588|599|600|644|661|666|670|688|800|833|855|877|899)\d{4})$"
)

OPENING_DISCLOSURES: Dict[str, str] = {
    "ko-KR": "안녕하세요. 본 통화는 인공지능 에이전트가 발신한 자동 안내 및 업무 보조 통화입니다.",
    "en-US": "Hello. This call is placed by an automated AI assistant acting on behalf of its owner.",
    "ja-JP": "こんにちは。この通話はAIアシスタントによる自動音声通話です。",
}


def normalize_phone_digits(raw: str) -> str:
    s = str(raw or "").strip()
    plus = "+" if s.startswith("+") else ""
    digits = re.sub(r"[^\d]", "", s)
    return plus + digits


def validate_caller_id(caller_id: str, *, verified_trunks: Optional[Iterable[str]] = None) -> str:
    """Enforce KR Telecommunications Business Act Art. 84-2: hard-block 010 mobile caller-ID spoofing."""
    norm = normalize_phone_digits(caller_id)
    if not norm:
        raise ClearsipError("caller_id is required for SIP dispatch", 400, "missing_caller_id", "Bad Request", retryable=False)

    if KR_MOBILE_SPOOF_RE.match(norm):
        raise ClearsipError(
            f"Caller-ID '{caller_id}' rejected: personal 010 mobile number spoofing is strictly prohibited.",
            status=403,
            code="mobile_caller_id_spoofing_blocked",
            title="Caller-ID Spoofing Blocked",
            retryable=False,
            tos_tier=2,
        )

    allow_set: Set[str] = {normalize_phone_digits(t) for t in (verified_trunks or ()) if t}
    if norm in allow_set or KR_REGISTERED_TRUNK_RE.match(norm):
        return norm

    raise ClearsipError(
        f"Caller-ID '{caller_id}' is not a registered 070/landline/enterprise SIP trunk.",
        status=403,
        code="unverified_sip_trunk",
        title="Unverified SIP Trunk",
        retryable=False,
    )


def build_mandatory_disclosure(locale: str = "ko-KR", *, ai_disclosure_enabled: bool = True) -> Dict[str, str]:
    """Enforce non-skippable opening AI voice disclosure (KR AI Basic Act Art. 31 & EU AI Act Art. 50)."""
    if not ai_disclosure_enabled:
        raise ClearsipError(
            "Disabling opening AI voice disclosure is prohibited under KR AI Basic Act Art. 31 & EU AI Act Art. 50.",
            status=403,
            code="mandatory_ai_disclosure_required",
            title="Mandatory AI Disclosure Required",
            retryable=False,
        )
    loc = locale if locale in OPENING_DISCLOSURES else "ko-KR"
    return {
        "locale": loc,
        "openingUtterance": OPENING_DISCLOSURES[loc],
        "X-AI-Generated": "true",
        "X-AI-Disclosure-Version": "1",
        "X-AI-Disclosure-Jurisdiction": "KR-AI-Basic-Act-Art31,EU-AI-Act-Art50",
    }


def validate_audio_persistence(*, record_raw_audio: bool = False, consent_receipt_id: Optional[str] = None) -> bool:
    """Default zero raw-audio persistence; raw recording requires an explicit two-party consent receipt."""
    if not record_raw_audio:
        return False
    if not (consent_receipt_id and str(consent_receipt_id).strip()):
        raise ClearsipError(
            "Raw audio persistence is disabled by default; an explicit two-party consent_receipt_id is required.",
            status=403,
            code="raw_audio_persistence_denied",
            title="Raw Audio Persistence Denied",
            retryable=False,
        )
    return True


DTMF_SEQUENCE_RE = re.compile(r"(?:\b(?:dtmf|pin|keypad|비밀번호|인증번호)\s*[:=]?\s*|[#*])?[0-9#*]{4,}(?:\b|#)", re.IGNORECASE)


def scrub_dtmf_transcript(text: str) -> str:
    """Redact 4+ digit keypad/DTMF PIN or card sequences from call transcripts."""
    def _repl(m: re.Match[str]) -> str:
        tok = m.group(0)
        if re.search(r"\b(?:202[0-9]|19[0-9]{2})\b", tok) and len(re.sub(r"\D", "", tok)) == 4 and "#" not in tok and "*" not in tok:
            return tok
        return "[REDACTED:DTMF]"
    return DTMF_SEQUENCE_RE.sub(_repl, str(text or ""))
