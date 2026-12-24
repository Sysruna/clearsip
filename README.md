# clearsip

> **Compliant voice & SIP telephony control bridge (LiveKit v1.8 & Pipecat WS) — 010 anti-spoofing, opening AI disclosure barge-in lock, DTMF PII scrub, and mid-call HITL pause.**

[![CI](https://github.com/Sysruna/clearsip/actions/workflows/ci.yml/badge.svg)](https://github.com/Sysruna/clearsip/actions/workflows/ci.yml)
[![Contracts](https://github.com/Sysruna/clearsip/actions/workflows/contracts.yml/badge.svg)](https://github.com/Sysruna/clearsip/actions/workflows/contracts.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

## Key Capabilities

- **Caller-ID Anti-Spoofing (KR Telecom Business Act Art. 84-2)**: hard-blocks `010` personal mobile spoofing fail-closed (`403`, `tos_tier: 2`), allowing only registered `070`/landline/verified SIP trunks.
- **Mandatory Opening AI Voice Disclosure + Barge-In Lock (KR Art. 31 / EU Art. 50)**: keeps `bargeInAllowed: false` until `POST /v1/calls/<id>/disclosure-ack` confirms the disclosure played.
- **Transport-Neutral Profiles**: supports both `livekit-v1.8` and `pipecat-ws` pipelines with zero raw-audio persistence by default.
- **DTMF Keypad PII Scrubber**: masks 4+ digit keypad/PIN entries as `[REDACTED:DTMF]` before receipt digesting.
- **Mid-Call HITL Step-Up Gate**: pauses high-risk commitments (`payment`, `deposit`, `reservation_confirm`) for [`Sysruna/knokup`](https://github.com/Sysruna/knokup) approval.

## Architecture & Ecosystem Boundaries

- **Identity & Sessions**: [`Sysruna/ufq-id`](https://github.com/Sysruna/ufq-id)
- **Persistent Secrets**: [`Sysruna/safedok`](https://github.com/Sysruna/safedok)
- **Policy & Delegation**: [`Sysruna/rolemd`](https://github.com/Sysruna/rolemd) · [`Sysruna/vestmd`](https://github.com/Sysruna/vestmd)
- **1-Tap HITL & Ephemeral OTP**: [`Sysruna/knokup`](https://github.com/Sysruna/knokup)
- **1-Shot Handoff & Docking**: [`Sysruna/syncdok`](https://github.com/Sysruna/syncdok)
- **MSA Orchestrator**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon)

## Benchmarked OSS Patterns

- **`livekit/agents` (`Apache-2.0`) & `pipecat-ai/pipecat` (`BSD-2-Clause`)**: inspired transport-neutral voice pipeline profiles (`livekit-v1.8` | `pipecat-ws`), opening disclosure barge-in locking, and DTMF redaction.
- **`PrefectHQ/fastmcp` (`Apache-2.0`)**: inspired MCP tool `annotations` and `/ready` probes.

## Quickstart & Verification

```bash
python3 -m py_compile clearsip/*.py tests/*.py
PYTHONPATH=. python3 -m unittest discover -s tests -v
python3 tools/verify_contracts.py
python3 -m clearsip.cli serve --host 127.0.0.1 --port 8798
```

## License

Licensed under the [Apache License 2.0](LICENSE).

---

Homepage: https://www.sysruna.com · Latest Release: [v0.2.2](https://github.com/Sysruna/clearsip/releases/tag/v0.2.2)
