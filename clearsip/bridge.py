"""LiveKit Agents v1.8 voice/SIP session bridge with mid-call HITL step-up pause and v0.2.2 receipts."""

from __future__ import annotations

import datetime
import hashlib
import json
import threading
import uuid
from typing import Any, Dict, Iterable, Optional, Set

from . import __version__
from .compliance import build_mandatory_disclosure, normalize_phone_digits, scrub_dtmf_transcript, validate_audio_persistence, validate_caller_id

SUPPORTED_TRANSPORTS = ("livekit-v1.8", "pipecat-ws")
from .errors import ClearsipError

HIGH_RISK_CALL_INTENTS = frozenset({"payment", "deposit", "reservation_confirm", "cancellation", "contract_accept"})


def jcs_dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def jcs_sha256(obj: Any) -> str:
    return "sha256:" + hashlib.sha256(jcs_dumps(obj).encode("utf-8")).hexdigest()


class ClearsipBridge:
    def __init__(self, *, verified_trunks: Optional[Iterable[str]] = None):
        self.verified_trunks: Set[str] = {normalize_phone_digits(t) for t in (verified_trunks or ()) if t}
        self._lock = threading.Lock()
        self._calls: Dict[str, Dict[str, Any]] = {}
        self._prev_receipt_digest = "sha256:" + ("0" * 64)

    def create_call_session(
        self,
        *,
        caller_id: str,
        callee_number: str,
        purpose: str,
        locale: str = "ko-KR",
        ai_disclosure: bool = True,
        record_raw_audio: bool = False,
        consent_receipt_id: Optional[str] = None,
        livekit_room_prefix: str = "csip",
        transport: str = "livekit-v1.8",
    ) -> Dict[str, Any]:
        verified_caller = validate_caller_id(caller_id, verified_trunks=self.verified_trunks)
        norm_callee = normalize_phone_digits(callee_number)
        if not norm_callee or len(norm_callee) < 8:
            raise ClearsipError("Invalid callee_number", 400, "invalid_callee", "Bad Request", retryable=False)

        disclosure = build_mandatory_disclosure(locale=locale, ai_disclosure_enabled=ai_disclosure)
        persist_audio = validate_audio_persistence(record_raw_audio=record_raw_audio, consent_receipt_id=consent_receipt_id)

        call_id = f"vox_{uuid.uuid4().hex[:12]}"
        room_name = f"{livekit_room_prefix}-{call_id}"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        eff_transport = str(transport or "livekit-v1.8").strip().lower()
        if eff_transport not in SUPPORTED_TRANSPORTS:
            raise ClearsipError("Unsupported transport", 400, "invalid_transport", "Bad Request", retryable=False)
        session = {
            "callId": call_id,
            "engine": "livekit-agents-v1.8-bridge" if eff_transport == "livekit-v1.8" else "pipecat-ws-bridge",
            "transport": eff_transport,
            "roomName": room_name,
            "status": "dispatched_opening_disclosure",
            "bargeInAllowed": False,
            "callerId": verified_caller,
            "calleeDigest": "sha256:" + hashlib.sha256(norm_callee.encode("utf-8")).hexdigest(),
            "purpose": str(purpose or "general_inquiry")[:200],
            "mandatoryDisclosure": disclosure,
            "sipHeaders": {
                "X-AI-Generated": disclosure["X-AI-Generated"],
                "X-AI-Disclosure-Version": disclosure["X-AI-Disclosure-Version"],
                "X-AI-Disclosure-Jurisdiction": disclosure["X-AI-Disclosure-Jurisdiction"],
            },
            "rawAudioPersistence": persist_audio,
            "createdAt": now_iso,
            "committedIntents": [],
        }
        with self._lock:
            self._calls[call_id] = session
        return dict(session)

    def ack_disclosure(self, call_id: str) -> Dict[str, Any]:
        """Unlock caller barge-in only after the mandatory opening AI disclosure finishes playing."""
        with self._lock:
            c = self._calls.get(call_id)
            if not c:
                raise ClearsipError("Call session not found", 404, "call_not_found", "Not Found", retryable=False)
            c["bargeInAllowed"] = True
            c["status"] = "active"
            return dict(c)

    def get_call(self, call_id: str) -> Dict[str, Any]:
        with self._lock:
            c = self._calls.get(call_id)
            if not c:
                raise ClearsipError("Call session not found", 404, "call_not_found", "Not Found", retryable=False)
            return dict(c)

    def commit_mid_call_intent(
        self,
        call_id: str,
        *,
        intent: str,
        summary: str,
        knokup_approval_receipt: Optional[str] = None,
        actor_urn: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Mid-call HITL step-up gate: high-risk commitments pause & require a knokup/vestmd approval receipt."""
        norm_intent = str(intent or "").strip().lower()
        if not norm_intent:
            raise ClearsipError("intent is required", 400, "missing_intent", "Bad Request", retryable=False)

        with self._lock:
            call = self._calls.get(call_id)
            if not call:
                raise ClearsipError("Call session not found", 404, "call_not_found", "Not Found", retryable=False)

            needs_hitl = norm_intent in HIGH_RISK_CALL_INTENTS
            if needs_hitl and not (knokup_approval_receipt and str(knokup_approval_receipt).strip()):
                call["status"] = "paused_awaiting_hitl"
                return {
                    "callId": call_id,
                    "committed": False,
                    "stepUpRequired": True,
                    "status": "paused_awaiting_hitl",
                    "holdUtterance": "잠시만 기다려 주십시오. 최종 확정을 위해 사용자 승인을 확인 중입니다.",
                    "requiredBroker": "urn:x-sysruna:adapter:sysruna/knokup@0.2.2",
                }

            issued_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            rcpt_id = f"vxr_{uuid.uuid4().hex[:12]}"
            payload_digest = jcs_sha256({
                "call_id": call_id,
                "hitl_verified": bool(knokup_approval_receipt),
                "intent": norm_intent,
                "raw_audio_persisted": bool(call["rawAudioPersistence"]),
                "summary_digest": hashlib.sha256(scrub_dtmf_transcript(str(summary or "")).encode("utf-8")).hexdigest(),
            })
            receipt: Dict[str, Any] = {
                "receipt_version": "0.2.2",
                "receipt_id": rcpt_id,
                "receipt_type": "execution",
                "issued_at": issued_at,
                "actor_urn": actor_urn or f"urn:x-sysruna:agent:sysruna/clearsip@{__version__}",
                "target_urn": f"urn:x-sysruna:adapter:sysruna/clearsip@{__version__}",
                "outcome": "ok",
                "payload_digest": payload_digest,
                "prev_receipt_digest": self._prev_receipt_digest,
                "trace_id": trace_id or f"tr_{uuid.uuid4().hex[:16]}",
                "counters": {
                    "hitl_verified": bool(knokup_approval_receipt),
                    "raw_audio_persisted": bool(call["rawAudioPersistence"]),
                },
            }
            self._prev_receipt_digest = jcs_sha256(receipt)
            call["status"] = "active"
            call["committedIntents"].append({"intent": norm_intent, "receiptId": rcpt_id, "at": issued_at})

        return {
            "callId": call_id,
            "committed": True,
            "stepUpRequired": False,
            "status": "active",
            "receipt": receipt,
        }
