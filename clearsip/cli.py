"""CLI entrypoint for clearsip."""

from __future__ import annotations

import argparse
import os

from .bridge import ClearsipBridge
from .mcp_server import ClearsipMCPServer
from .server import create_server


def main() -> int:
    p = argparse.ArgumentParser(prog="clearsip", description="Compliant LiveKit Agents v1.8 voice & SIP control bridge.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("serve")
    sp.add_argument("--host", default=os.environ.get("CLEARSIP_HOST", "127.0.0.1"))
    sp.add_argument("--port", type=int, default=int(os.environ.get("CLEARSIP_PORT", "8798")))
    sub.add_parser("mcp")
    args = p.parse_args()

    trunks = [x.strip() for x in os.environ.get("CLEARSIP_VERIFIED_TRUNKS", "").split(",") if x.strip()]
    bridge = ClearsipBridge(verified_trunks=trunks)
    if args.cmd == "mcp":
        ClearsipMCPServer(bridge).serve_stdio()
        return 0
    srv = create_server(bridge, host=args.host, port=args.port, api_token=os.environ.get("CLEARSIP_API_TOKEN") or None)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
