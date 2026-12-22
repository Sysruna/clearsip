"""HTTP API server for clearsip (LiveKit Agents v1.8 control bridge, 010 anti-spoofing, mandatory AI disclosure, MCP 2026-07-28)."""

from __future__ import annotations

import hmac
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple

from . import __version__
from .bridge import ClearsipBridge
from .errors import ClearsipError
from .mcp_server import ClearsipMCPServer

CALL_GET_RE = re.compile(r"^/v1/calls/([A-Za-z0-9_.-]+)$")
CALL_COMMIT_RE = re.compile(r"^/v1/calls/([A-Za-z0-9_.-]+)/commit$")
CALL_ACK_RE = re.compile(r"^/v1/calls/([A-Za-z0-9_.-]+)/disclosure-ack$")


def build_manifest() -> Dict[str, Any]:
    return {
        "name": "clearsip",
        "service_urn": f"urn:x-sysruna:adapter:sysruna/clearsip@{__version__}",
        "version": __version__,
        "contracts_version": "0.2.2",
        "mcp_protocol_version": "2026-07-28",
        "status": "public",
        "layer": "voice",
        "repository": "https://github.com/Sysruna/clearsip",
        "license": "Apache-2.0",
        "summary": "Compliant real-time voice and SIP telephony control bridge for LiveKit Agents v1.8 with 010 anti-spoofing and mandatory AI disclosure.",
        "interfaces": ["http", "mcp"],
        "healthPath": "/health",
        "readyPath": "/ready",
        "mcpEndpoint": "/mcp",
        "authModes": ["bearer", "ufq-id", "oauth2.1"],
        "mcpTools": ["clearsip_start_call", "clearsip_ack_disclosure", "clearsip_commit_intent"],
    }


class _ClearsipServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        addr: Tuple[str, int],
        handler_cls,
        bridge: ClearsipBridge,
        *,
        api_token: Optional[str] = None,
        ufq_verifier: Optional[Callable[[str, str], bool]] = None,
    ):
        self.bridge = bridge
        self.mcp = ClearsipMCPServer(bridge)
        self.api_token = api_token
        self.ufq_verifier = ufq_verifier
        super().__init__(addr, handler_cls)


class ClearsipHandler(BaseHTTPRequestHandler):
    server: _ClearsipServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _base_url(self) -> str:
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",", 1)[0].strip()
        host = (self.headers.get("Host") or "localhost").strip()
        return f"{proto}://{host}"

    def _send(self, status: int, obj: Dict[str, Any], content_type: str = "application/json; charset=utf-8", extra_headers: Optional[Dict[str, str]] = None) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for hk, hv in (extra_headers or {}).items():
            self.send_header(hk, hv)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        if n > 262_144:
            raise ClearsipError("Payload too large", 413, "payload_too_large", "Payload Too Large", retryable=False)
        try:
            obj = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception as exc:
            raise ClearsipError("Invalid JSON body", 400, "invalid_json", "Bad Request", retryable=False) from exc
        if not isinstance(obj, dict):
            raise ClearsipError("JSON body must be an object", 400, "invalid_json", "Bad Request", retryable=False)
        return obj

    def _check_auth(self) -> None:
        ufq_id = (self.headers.get("X-UFQ-ID") or "").strip()
        ufq_sess = (self.headers.get("X-UFQ-Session") or "").strip()
        if ufq_id or ufq_sess:
            if self.server.ufq_verifier and self.server.ufq_verifier(ufq_sess, ufq_id):
                return
            raise ClearsipError("Invalid UFQ-ID session", 401, "unauthorized", "Unauthorized", retryable=False)
        if self.server.api_token:
            auth = (self.headers.get("Authorization") or "").strip()
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(tok, self.server.api_token):
                raise ClearsipError("Authentication required", 401, "unauthorized", "Unauthorized", retryable=False)

    def _dispatch(self, method: str) -> None:
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        try:
            if method == "GET" and path in ("/health", "/healthz"):
                self._send(200, {"ok": True, "service": "clearsip", "version": __version__, "contractsVersion": "0.2.2", "transports": ["livekit-v1.8", "pipecat-ws"]})
                return
            if method == "GET" and path in ("/ready", "/readyz"):
                self._send(200, {"ok": True, "ready": True, "service": "clearsip", "version": __version__})
                return
            if method == "GET" and path == "/.well-known/sysruna-service.json":
                self._send(200, build_manifest())
                return
            if method == "GET" and path == "/.well-known/oauth-protected-resource":
                self._send(200, {
                    "resource": self._base_url(),
                    "bearer_methods_supported": ["header"],
                    "scopes_supported": ["clearsip:call", "clearsip:commit"],
                    "mcp_protocol_version": "2026-07-28",
                    "resource_documentation": "https://github.com/Sysruna/clearsip",
                })
                return
            if method == "POST" and path == "/mcp":
                b = self._read_json()
                if b.get("method") != "server/discover":
                    self._check_auth()
                resp = self.server.mcp.handle_message(b)
                self._send(200, resp or {"jsonrpc": "2.0", "result": None})
                return

            self._check_auth()
            if method == "POST" and path == "/v1/calls":
                b = self._read_json()
                res = self.server.bridge.create_call_session(
                    caller_id=str(b.get("callerId") or ""),
                    callee_number=str(b.get("calleeNumber") or ""),
                    purpose=str(b.get("purpose") or ""),
                    locale=str(b.get("locale") or "ko-KR"),
                    ai_disclosure=bool(b.get("aiDisclosure", True)),
                    record_raw_audio=bool(b.get("recordRawAudio", False)),
                    consent_receipt_id=b.get("consentReceiptId"),
                    transport=str(b.get("transport") or "livekit-v1.8"),
                )
                self._send(201, res)
                return
            m_ack = CALL_ACK_RE.match(path)
            if method == "POST" and m_ack:
                self._send(200, self.server.bridge.ack_disclosure(m_ack.group(1)))
                return
            m_com = CALL_COMMIT_RE.match(path)
            if method == "POST" and m_com:
                b = self._read_json()
                trace_hdr = (self.headers.get("X-Trace-Id") or self.headers.get("X-Request-Id") or "").strip() or None
                res = self.server.bridge.commit_mid_call_intent(
                    m_com.group(1),
                    intent=str(b.get("intent") or ""),
                    summary=str(b.get("summary") or ""),
                    knokup_approval_receipt=b.get("knokupApprovalReceipt"),
                    actor_urn=b.get("actorUrn"),
                    trace_id=b.get("traceId") or trace_hdr,
                )
                self._send(200, res)
                return
            m_get = CALL_GET_RE.match(path)
            if method == "GET" and m_get:
                self._send(200, self.server.bridge.get_call(m_get.group(1)))
                return
            raise ClearsipError("Not found", 404, "not_found", "Not Found", retryable=False)
        except ClearsipError as exc:
            extra = {"WWW-Authenticate": 'Bearer realm="clearsip"'} if exc.status == 401 else None
            self._send(exc.status, exc.to_problem(path), content_type="application/problem+json; charset=utf-8", extra_headers=extra)
        except Exception:
            err = ClearsipError("Internal server error", 500, "internal_error", "Internal Server Error", retryable=True)
            self._send(500, err.to_problem(path), content_type="application/problem+json; charset=utf-8")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def create_server(bridge: ClearsipBridge, host: str = "127.0.0.1", port: int = 8798, **kwargs: Any) -> _ClearsipServer:
    return _ClearsipServer((host, port), ClearsipHandler, bridge, **kwargs)
