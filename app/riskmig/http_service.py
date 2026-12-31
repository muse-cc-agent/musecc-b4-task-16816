"""HTTP interface over a real TCP server.

The handler is built by a factory that receives the service context
as an injected dependency. It never imports the migration engine
directly; the context carries a late bound callback into whichever
engine build is installed, so HTTP behavior always matches the
library behavior of the same build.

Routes:
    GET  /health          store and cache round trip report
    GET  /summary         metrics and last migration summary
    GET  /records         paginated recently migrated events
    GET  /records/<txn>   one event by transaction id
    POST /migrate         JSON body with a records list
    POST /records         one legacy record as a JSON body
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .pagination import parse_page
from .serialization import dumps_canonical

ROUTES = (
    ("GET", "/health"),
    ("GET", "/summary"),
    ("GET", "/records"),
    ("GET", "/records/<txn_id>"),
    ("POST", "/migrate"),
    ("POST", "/records"),
)

MAX_BODY_BYTES = 8 * 1024 * 1024


def route_table():
    return [{"method": method, "path": path} for method, path in ROUTES]


def make_handler(context):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "riskmig/3.0"

        def log_message(self, fmt, *args):
            pass

        def _send(self, status, payload):
            body = (dumps_canonical(payload) + "\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY_BYTES:
                raise ValueError("request body size out of bounds")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                if path == "/health":
                    report = context.health()
                    self._send(200 if report["status"] == "ok" else 503,
                               report)
                elif path == "/summary":
                    self._send(200, context.summary())
                elif path == "/records":
                    page = parse_page(parse_qs(parsed.query))
                    self._send(200, context.list_events(page))
                elif path.startswith("/records/"):
                    txn_id = unquote(path[len("/records/"):])
                    row = context.get_event(txn_id)
                    if row is None:
                        self._send(404, {"error": "not_found",
                                         "txn_id": txn_id})
                    else:
                        self._send(200, row)
                else:
                    self._send(404, {"error": "not_found", "path": path})
            except ValueError as exc:
                self._send(400, {"error": "bad_request",
                                 "detail": str(exc)})
            except Exception as exc:
                self._send(500, {"error": "internal",
                                 "detail": type(exc).__name__})

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                body = self._read_json()
                if path == "/migrate":
                    records = body.get("records") if isinstance(body, dict) \
                        else None
                    if not isinstance(records, list):
                        raise ValueError("body must carry a records list")
                    self._send(200, context.migrate_records(records))
                elif path == "/records":
                    if not isinstance(body, dict):
                        raise ValueError("body must be one record object")
                    self._send(200, context.migrate_records([body]))
                else:
                    self._send(404, {"error": "not_found", "path": path})
            except ValueError as exc:
                self._send(400, {"error": "bad_request",
                                 "detail": str(exc)})
            except Exception as exc:
                self._send(500, {"error": "internal",
                                 "detail": type(exc).__name__})

    return Handler


def make_server(host, port, context):
    server = ThreadingHTTPServer((host, port), make_handler(context))
    server.daemon_threads = True
    return server


def serve(host, port, context):
    server = make_server(host, port, context)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
