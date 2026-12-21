"""A small local JSON API for the browser extension (decision 75).

Python's threaded stdlib server, bound to 127.0.0.1 only. Every request must:

- carry `Authorization: Bearer <token>`; the token is random, made on first run and
  kept in a file only the user reads;
- name this server in its Host header (127.0.0.1 or localhost and the port), which
  stops DNS-rebinding pages from reaching it;
- come from an allowed origin when it has an Origin header: by default any
  `chrome-extension://` origin, never a web page.

Bodies are JSON, at most 256 KB, validated by the route. Errors return a short JSON
message; internals and exception text stay in the server's own log.
"""

import contextlib
import hmac
import json
import logging
import secrets
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

MAX_BODY = 256 * 1024
MAX_DRAIN = 1024 * 1024
"""Bodies over MAX_BODY up to this size are read and dropped; bigger ones close the connection."""
EXTENSION_SCHEME = "chrome-extension://"

Json = dict[str, Any]


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class Route:
    handler: Callable[[Any], Json]
    """Takes the validated body (or None for GET) and returns the JSON reply."""
    body: type[BaseModel] | None = None


@dataclass
class Api:
    routes: dict[tuple[str, str], Route] = field(default_factory=dict)

    def get(self, path: str, handler: Callable[[None], Json]) -> None:
        self.routes[("GET", path)] = Route(handler)

    def post(self, path: str, body: type[BaseModel], handler: Callable[[Any], Json]) -> None:
        self.routes[("POST", path)] = Route(handler, body)

    def paths(self) -> set[str]:
        return {path for _, path in self.routes}


def load_or_create_token(path: Path) -> str:
    """The token in `path`, made with 32 random bytes the first time."""
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if len(token) >= 32:
            return token
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    path.write_text(token + "\n", encoding="utf-8")
    with contextlib.suppress(OSError):  # Windows ignores most mode bits
        path.chmod(0o600)
    return token


def origin_allowed(origin: str | None, allowed: Sequence[str]) -> bool:
    """No Origin (curl, the CLI) is fine; otherwise an exact match, or any extension
    origin when `allowed` is empty."""
    if origin is None:
        return True
    if allowed:
        return origin in allowed
    return origin.startswith(EXTENSION_SCHEME) and len(origin) > len(EXTENSION_SCHEME)


def make_server(
    api: Api,
    token: str,
    port: int,
    *,
    origins: Sequence[str] = (),
) -> ThreadingHTTPServer:
    """A server on 127.0.0.1:`port` (0 picks a free port). Call `serve_forever()`."""
    expected = token.encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "doclens"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:
            log.info("%s %s", self.address_string(), format % args)

        # -- plumbing ---------------------------------------------------------

        def _origin(self) -> str | None:
            return self.headers.get("Origin")

        def _send(self, status: HTTPStatus, payload: Json | None) -> None:
            body = b"" if payload is None else json.dumps(payload).encode()
            self.send_response(status)
            origin = self._origin()
            if origin and origin_allowed(origin, origins):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            if payload is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _check_request(self) -> None:
            bound = self.server.server_address[1]
            host_header = (self.headers.get("Host") or "").lower()
            if host_header not in {f"127.0.0.1:{bound}", f"localhost:{bound}"}:
                raise ApiError(HTTPStatus.FORBIDDEN, "unexpected Host header")
            if not origin_allowed(self._origin(), origins):
                raise ApiError(HTTPStatus.FORBIDDEN, "origin not allowed")

        def _check_token(self) -> None:
            given = self.headers.get("Authorization") or ""
            scheme, _, value = given.partition(" ")
            if scheme.lower() != "bearer" or not hmac.compare_digest(
                value.strip().encode(), expected
            ):
                raise ApiError(HTTPStatus.UNAUTHORIZED, "missing or wrong token")

        def _body(self, model: type[BaseModel]) -> BaseModel:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                if length <= MAX_DRAIN:  # read it, so the client sees the 413, not a reset
                    self.rfile.read(length)
                else:
                    self.close_connection = True
                raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "body too large")
            raw = self.rfile.read(length)
            try:
                return model.model_validate_json(raw or b"{}")
            except ValidationError as error:
                problems = "; ".join(
                    f"{'.'.join(str(p) for p in e['loc']) or 'body'}: {e['msg']}"
                    for e in error.errors()
                )
                raise ApiError(HTTPStatus.BAD_REQUEST, problems) from None

        def _handle(self, method: str) -> None:
            try:
                self._check_request()
                self._check_token()
                path = self.path.split("?", 1)[0]
                route = api.routes.get((method, path))
                if route is None:
                    if path in api.paths():
                        raise ApiError(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")
                    raise ApiError(HTTPStatus.NOT_FOUND, "no such endpoint")
                body = self._body(route.body) if route.body else None
                self._send(HTTPStatus.OK, route.handler(body))
            except ApiError as error:
                self._send(error.status, {"error": error.message})
            except Exception:
                log.exception("request failed: %s %s", method, self.path)
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal error"})

        # -- methods ------------------------------------------------------------

        def do_GET(self) -> None:
            self._handle("GET")

        def do_POST(self) -> None:
            self._handle("POST")

        def do_OPTIONS(self) -> None:
            """CORS preflight: no token needed, but the Host and origin checks still apply."""
            try:
                self._check_request()
            except ApiError as error:
                self._send(error.status, {"error": error.message})
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            origin = self._origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


class Serialised:
    """Runs one call at a time: the local models are not safe to share across threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def __call__(self, function: Callable[..., Json]) -> Callable[..., Json]:
        def run(*args: Any) -> Json:
            with self._lock:
                return function(*args)

        return run
