"""Stateless MCP 2026-07-28 + stdio JSON-RPC 2.0 server for clearsip (LiveKit v1.8 & Pipecat WS)."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, TextIO

from . import __version__
from .bridge import ClearsipBridge
from .errors import ClearsipError

MCP_PROTOCOL_VERSION = "2026-07-28"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "clearsip_start_call",
        "description": "Dispatch a SIP/voice session with 010 anti-spoofing, mandatory AI opening disclosure, and barge-in lock.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "callerId": {"type": "string"},
                "calleeNumber": {"type": "string"},
                "purpose": {"type": "string"},
                "locale": {"type": "string", "enum": ["ko-KR", "en-US", "ja-JP"]},
                "transport": {"type": "string", "enum": ["livekit-v1.8", "pipecat-ws"]},
            },
            "required": ["callerId", "calleeNumber", "purpose"],
            "additionalProperties": False,
        },
    },
    {
        "name": "clearsip_ack_disclosure",
        "description": "Confirm mandatory AI opening disclosure playback completed and unlock barge-in.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"callId": {"type": "string"}},
            "required": ["callId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "clearsip_commit_intent",
        "description": "Evaluate mid-call commitment intent with HITL step-up pause (knokup) and emit a v0.2.2 receipt.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "callId": {"type": "string"},
                "intent": {"type": "string"},
                "summary": {"type": "string"},
                "knokupApprovalReceipt": {"type": "string"},
            },
            "required": ["callId", "intent"],
            "additionalProperties": False,
        },
    },
]


class ClearsipMCPServer:
    def __init__(self, bridge: ClearsipBridge):
        self.bridge = bridge

    def discover_payload(self) -> Dict[str, Any]:
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "stateless": True,
            "contractsVersion": "0.2.2",
            "serverInfo": {
                "name": "clearsip",
                "version": __version__,
                "serviceUrn": f"urn:x-sysruna:adapter:sysruna/clearsip@{__version__}",
            },
            "capabilities": {"tools": {"listChanged": False}, "statelessDiscovery": True},
            "oauthProtectedResource": "/.well-known/oauth-protected-resource",
            "tools": TOOLS,
        }

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "notifications/initialized":
            return None
        if method == "server/discover":
            return {"jsonrpc": "2.0", "id": mid, "result": self.discover_payload()}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "serverInfo": {"name": "clearsip", "version": __version__},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            try:
                if name == "clearsip_start_call":
                    res = self.bridge.create_call_session(
                        caller_id=str(args.get("callerId") or ""),
                        callee_number=str(args.get("calleeNumber") or ""),
                        purpose=str(args.get("purpose") or ""),
                        locale=str(args.get("locale") or "ko-KR"),
                        transport=str(args.get("transport") or "livekit-v1.8"),
                    )
                elif name == "clearsip_ack_disclosure":
                    res = self.bridge.ack_disclosure(str(args.get("callId") or ""))
                elif name == "clearsip_commit_intent":
                    res = self.bridge.commit_mid_call_intent(
                        str(args.get("callId") or ""),
                        intent=str(args.get("intent") or ""),
                        summary=str(args.get("summary") or ""),
                        knokup_approval_receipt=args.get("knokupApprovalReceipt"),
                    )
                else:
                    raise ClearsipError(f"Unknown tool: {name}", 404, "unknown_tool", retryable=False)
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False}}
            except ClearsipError as exc:
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(exc.to_problem())}], "isError": True}}
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            resp = self.handle_message(json.loads(line))
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()
