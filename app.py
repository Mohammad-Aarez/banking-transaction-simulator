"""Local-only HTTP interface for the Ledgerline banking simulator."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from banking.service import BankingError, BankingService

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "data" / "ledgerline.sqlite3"
STATIC_FILES = {
    "/": ("web/index.html", "text/html; charset=utf-8"),
    "/index.html": ("web/index.html", "text/html; charset=utf-8"),
    "/styles.css": ("web/styles.css", "text/css; charset=utf-8"),
    "/app.js": ("web/app.js", "text/javascript; charset=utf-8"),
}

class Handler(BaseHTTPRequestHandler):
    server_version = "LedgerlineDemo/1.0"

    @property
    def service(self) -> BankingService:
        return BankingService(DATABASE)

    def _send(self, status: int, payload: object, content_type: str = "application/json; charset=utf-8") -> None:
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0 or size > 16384:
                raise BankingError("Request body is empty or too large.")
            payload = json.loads(self.rfile.read(size))
        except (ValueError, json.JSONDecodeError) as error:
            raise BankingError("Request body must be valid JSON.") from error
        if not isinstance(payload, dict):
            raise BankingError("Request body must be a JSON object.")
        return payload

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/dashboard":
            return self._send(200, self.service.snapshot())
        if path in STATIC_FILES:
            relative, content_type = STATIC_FILES[path]
            return self._send(200, (ROOT / relative).read_bytes(), content_type)
        return self._send(404, {"error": "Page not found."})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        try:
            payload = self._read_json()
            if path == "/api/accounts":
                return self._send(201, self.service.create_account(payload.get("name"), payload.get("kind")))
            if path == "/api/deposit":
                result = self.service.deposit(payload.get("accountId"), payload.get("amount"), payload.get("note", ""))
                return self._send(200, result)
            if path == "/api/withdraw":
                result = self.service.withdraw(payload.get("accountId"), payload.get("amount"), payload.get("note", ""))
                return self._send(200, result)
            if path == "/api/transfer":
                result = self.service.transfer(payload.get("fromAccountId"), payload.get("toAccountId"),
                                               payload.get("amount"), payload.get("note", ""))
                return self._send(200, result)
            return self._send(404, {"error": "Action not found."})
        except BankingError as error:
            return self._send(400, {"error": str(error)})
        except Exception:
            return self._send(500, {"error": "The operation could not be completed. No partial update was saved."})

    def log_message(self, format: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {format % args}")

def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"Ledgerline is running at http://127.0.0.1:{port}")
    print("This local simulation is for learning and uses fictional demo accounts.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Ledgerline.")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()