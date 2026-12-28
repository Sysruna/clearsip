# SPDX-License-Identifier: Apache-2.0
"""Outbound call hard kill switch, recording-refusal hangup guard & TTS numeric normalizer."""
from __future__ import annotations
import os, re
from typing import Any

_KO_DIGITS = ["\uc601", "\uc77c", "\uc774", "\uc0bc", "\uc0ac", "\uc624", "\uc721", "\uce60", "\ud314", "\uad6c"]

def check_outbound_policy(env: dict[str, str] | None = None, recording_consent: bool = True) -> dict[str, Any]:
    src = env if env is not None else os.environ
    kill = str(src.get("OUTBOUND_CALL_KILL_SWITCH") or "").strip().lower() in ("1", "true", "yes", "on")
    if kill:
        return {"allow": False, "action": "block", "reason": "outbound_call_kill_switch_enabled"}
    if not recording_consent:
        return {"allow": False, "action": "hangup_immediately", "reason": "recording_consent_refused"}
    return {"allow": True, "action": "proceed", "reason": "ok"}

def normalize_digits_for_tts(text: str) -> str:
    """Spell out standalone digit groups with localized digit words to lower TTS pronunciation error."""
    def _repl(m: re.Match[str]) -> str:
        raw = m.group(0).replace(",", "")
        return "".join(_KO_DIGITS[int(ch)] for ch in raw)
    return re.sub(r"\b\d[\d,]*\b", _repl, str(text or ""))
