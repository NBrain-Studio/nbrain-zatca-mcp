"""Vercel Serverless Streamable HTTP MCP Endpoint for NBrain Saudi ZATCA & UAE PINT-AE."""
from http.server import BaseHTTPRequestHandler
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from nbrain_zatca_mcp.server import TOOLS, handle_rpc_message  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps({
            "name": "io.github.NBrain-Studio/nbrain-zatca-mcp",
            "version": "1.1.0",
            "tools": TOOLS,
            "webTool": "https://nbra.in/tools/zatca-qr-inspector",
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            req = json.loads(raw.decode("utf-8"))
            resp = handle_rpc_message(req) if isinstance(req, dict) else {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        body = json.dumps(resp or {}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)
