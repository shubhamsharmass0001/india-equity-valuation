"""ASGI wrapper around the MCP application. Standard library only (no ``mcp`` / ``starlette`` import).

Every HTTP request must carry ``Authorization: Bearer <token>``; the check runs before anything else and uses a
constant-time comparison (``security.TokenSet``). Two routes are answered here, the rest goes to the wrapped app:

* ``GET /``, ``GET /ui``            no token; serves the self-contained web UI (no secrets embedded)
* ``GET /healthz``                 no token; returns ``{"status": "ok"}`` only (for load balancers and Docker)
* ``GET/POST /api/*``              token required; JSON API backing the web UI (``draft``, ``status``, ``summary``, ``reports``)
* ``GET /files/<TICKER>/<key>``    token required; one of the ticker's output files (key or file name as listed by
                                   ``get_summary_and_files``), or ``/files/_batch/<key>`` for batch coverage files
                                   (``coverage_json``, ``coverage_excel``, ``coverage_pdf``), confined inside the
                                   authenticated token's workspace.

The id of the token that made the request is stored in ``scope["equity_agent.token_id"]`` and in the context
variable ``current_token_id`` for the rate limit.
"""
from __future__ import annotations

import asyncio
import contextvars
import json
from typing import Optional

from .security import SecurityError, TokenSet, normalise_ticker, token_workspace
from .service import batch_file, output_file
from .ui import UI_HTML

current_token_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("equity_agent_token_id", default=None)
SCOPE_KEY = "equity_agent.token_id"
CHUNK = 1 << 16
DEFAULT_MAX_REQUEST_BYTES = 2 * 512 * 1024 + 65536


class _RequestTooLarge(Exception):
    """Raised internally when streaming request chunks exceed ``max_request_bytes``."""


def _parse_content_length(scope) -> Optional[int]:
    raw_values = [v.decode("latin-1") for k, v in (scope.get("headers") or ()) if k.lower() == b"content-length"]
    if not raw_values:
        return None
    parts = [p.strip() for raw in raw_values for p in raw.split(",")]
    if not parts or any(not (p.isascii() and p.isdigit()) for p in parts):
        raise ValueError("Malformed Content-Length header.")
    values = {int(p) for p in parts}
    if len(values) != 1:
        raise ValueError("Conflicting Content-Length headers.")
    return values.pop()


async def _send_json(send, status: int, body: dict, headers=()) -> None:
    data = json.dumps(body).encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode()),
                            (b"cache-control", b"no-store"), *headers]})
    await send({"type": "http.response.body", "body": data})


async def _send_html(send, status: int, html: str, head_only: bool = False) -> None:
    data = html.encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"text/html; charset=utf-8"),
                            (b"content-length", str(len(data)).encode()),
                            (b"cache-control", b"no-cache"),
                            (b"x-content-type-options", b"nosniff")]})
    await send({"type": "http.response.body", "body": b"" if head_only else data})


async def _read_body_limited(receive, max_bytes: int) -> bytes:
    chunks = []
    total = 0
    while True:
        msg = await receive()
        if msg.get("type") != "http.request":
            break
        chunk = msg.get("body") or b""
        total += len(chunk)
        if total > max_bytes:
            raise _RequestTooLarge()
        chunks.append(chunk)
        if not msg.get("more_body"):
            break
    return b"".join(chunks)


def _list_reports(output_dir, tid: str) -> list:
    ws = token_workspace(output_dir, tid)
    if not ws.exists():
        return []
    found = []
    for p in ws.glob("*_summary.json"):
        sym = p.name[:-len("_summary.json")].upper()
        item = {"symbol": sym, "updated_at": int(p.stat().st_mtime * 1000)}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                item["company_name"] = data.get("company_name") or data.get("company")
                item["rating"] = data.get("rating") or data.get("recommendation")
                item["target_price"] = data.get("target_price") or data.get("fair_value")
        except Exception:
            pass
        found.append(item)
    found.sort(key=lambda x: x["updated_at"], reverse=True)
    return found


def _header(scope, name: bytes) -> Optional[str]:
    for key, value in scope.get("headers") or ():
        if key.lower() == name:
            return value.decode("latin-1")
    return None


def _resolve_download(output_dir, tid: str, sym: str, key_or_name: str):
    ws = token_workspace(output_dir, tid)
    found = output_file(ws, sym, key_or_name)
    if found is None:
        return None
    path, name, media = found
    return path, name, media, path.stat().st_size


class BearerAuth:
    """ASGI middleware: bearer check, request-body cap, health route and the authenticated download route."""

    def __init__(self, app, tokens: TokenSet, output_dir=None, max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES,
                 service=None):
        self.app = app
        self.tokens = tokens
        self.output_dir = output_dir
        self.max_request_bytes = int(max_request_bytes)
        self.service = service

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind == "lifespan":
            return await self.app(scope, receive, send)
        if kind != "http":  # websockets are not part of the streamable HTTP transport
            if kind == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return None
        path = scope.get("path", "")
        method = scope.get("method")
        if path in ("/", "/ui") and method in ("GET", "HEAD"):
            return await _send_html(send, 200, UI_HTML, head_only=(method == "HEAD"))
        if path == "/healthz" and method in ("GET", "HEAD"):
            return await _send_json(send, 200, {"status": "ok"})
        tid = self.tokens.identify_header(_header(scope, b"authorization"))
        if tid is None:
            return await _send_json(send, 401, {"error": "unauthorized",
                                                "message": "Send 'Authorization: Bearer <token>'."},
                                    headers=[(b"www-authenticate", b'Bearer realm="equity-agent"')])
        try:
            content_length = _parse_content_length(scope)
        except ValueError:
            return await _send_json(send, 400, {"ok": False, "error": "invalid_content_length",
                                                "message": "Malformed Content-Length header."})
        if content_length is not None and content_length > self.max_request_bytes:
            return await _send_json(
                send, 413,
                {"ok": False, "error": "request_too_large",
                 "message": f"Request body ({content_length:,} bytes) exceeds the {self.max_request_bytes:,}-byte limit."},
                headers=[(b"connection", b"close")],
            )
        scope[SCOPE_KEY] = tid
        reset = current_token_id.set(tid)
        try:
            if path.startswith("/api/") and self.service is not None:
                return await self._api(scope, receive, send, tid)
            if path.startswith("/files/") and self.output_dir is not None:
                return await self._download(scope, send, tid)
            return await self._forward_limited(scope, receive, send)
        finally:
            current_token_id.reset(reset)

    async def _api(self, scope, receive, send, tid: str):
        path = scope.get("path", "")
        method = scope.get("method")
        if path == "/api/reports" and method == "GET":
            if self.output_dir is None:
                return await _send_json(send, 200, {"ok": True, "reports": []})
            reports = await asyncio.to_thread(_list_reports, self.output_dir, tid)
            return await _send_json(send, 200, {"ok": True, "reports": reports})
        if path == "/api/draft" and method == "POST":
            try:
                raw = await _read_body_limited(receive, self.max_request_bytes)
            except _RequestTooLarge:
                return await _send_json(send, 413, {"ok": False, "error": "request_too_large",
                                                    "message": "Request body exceeds limit."})
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                return await _send_json(send, 400, {"ok": False, "error": "invalid_json",
                                                    "message": "Body must be valid JSON."})
            if not isinstance(payload, dict):
                return await _send_json(send, 400, {"ok": False, "error": "invalid_json",
                                                    "message": "Body must be a JSON object."})
            ticker = payload.get("ticker", "")
            refresh = bool(payload.get("refresh", False))
            res = await asyncio.to_thread(self.service.start_draft, ticker, refresh=refresh, token_id=tid)
            return await _send_json(send, 200 if res.get("ok") is not False else 400, res)
        if path.startswith("/api/status/") and method == "GET":
            job_id = path[len("/api/status/"):].strip()
            res = await asyncio.to_thread(self.service.job_status, job_id, token_id=tid)
            return await _send_json(send, 200 if res.get("ok") is not False else 404, res)
        if path.startswith("/api/summary/") and method == "GET":
            ticker = path[len("/api/summary/"):].strip()
            res = await asyncio.to_thread(self.service.get_summary_and_files, ticker=ticker, token_id=tid)
            return await _send_json(send, 200 if res.get("ok") is not False else 404, res)
        return await _send_json(send, 404, {"ok": False, "error": "not_found", "message": "Unknown API route."})

    async def _forward_limited(self, scope, receive, send):
        received = 0
        too_large = False
        response_started = False

        async def limited_receive():
            nonlocal received, too_large
            if too_large:
                raise _RequestTooLarge()
            msg = await receive()
            if msg.get("type") == "http.request":
                received += len(msg.get("body") or b"")
                if received > self.max_request_bytes:
                    too_large = True
                    raise _RequestTooLarge()
            return msg

        async def guarded_send(msg):
            nonlocal response_started
            if too_large:
                return
            if msg.get("type") == "http.response.start":
                response_started = True
            await send(msg)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)) or not too_large:
                raise
        if too_large and not response_started:
            await _send_json(
                send, 413,
                {"ok": False, "error": "request_too_large",
                 "message": f"Request body exceeds the {self.max_request_bytes:,}-byte limit."},
                headers=[(b"connection", b"close")],
            )

    async def _download(self, scope, send, tid: str):
        if scope.get("method") not in ("GET", "HEAD"):
            return await _send_json(send, 405, {"error": "method_not_allowed"}, headers=[(b"allow", b"GET, HEAD")])
        parts = scope["path"][len("/files/"):].split("/")
        is_batch = len(parts) == 2 and parts[0] == "_batch"
        try:
            if len(parts) != 2 or not parts[1]:
                raise SecurityError("not_found", "Use /files/<TICKER>/<key> or /files/_batch/<key>.")
            if is_batch:
                def _res_batch():
                    ws = token_workspace(self.output_dir, tid)
                    f = batch_file(ws, parts[1])
                    return None if f is None else (*f, f[0].stat().st_size)
                found = await asyncio.to_thread(_res_batch)
            else:
                sym = normalise_ticker(parts[0])
                found = await asyncio.to_thread(_resolve_download, self.output_dir, tid, sym, parts[1])
        except SecurityError as exc:
            status = 404 if exc.code == "not_found" else 400
            return await _send_json(send, status, {"error": exc.code, "message": exc.message})
        if found is None:
            msg = "Not one of the batch coverage files." if is_batch else "Not one of this ticker's output files."
            return await _send_json(send, 404, {"error": "not_found", "message": msg})
        path, name, media, size = found
        filename = name.rsplit("/", 1)[-1].replace('"', "")
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", media.encode()), (b"content-length", str(size).encode()),
                                (b"content-disposition", f'attachment; filename="{filename}"'.encode("latin-1", "replace")),
                                (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff")]})
        if scope.get("method") == "HEAD":
            return await send({"type": "http.response.body", "body": b""})
        if size == 0:
            return await send({"type": "http.response.body", "body": b"", "more_body": False})
        fh = await asyncio.to_thread(path.open, "rb")
        try:
            sent = 0
            while sent < size:
                chunk = await asyncio.to_thread(fh.read, min(CHUNK, size - sent))
                if not chunk:
                    break
                sent += len(chunk)
                await send({"type": "http.response.body", "body": chunk, "more_body": sent < size})
            if sent < size:  # the file shrank while it was being sent: close the body
                await send({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            await asyncio.to_thread(fh.close)
