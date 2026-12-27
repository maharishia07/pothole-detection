"""One JSON log line per request, with an id the caller also gets. Never logs tokens, bodies,
query strings or coordinates."""

import json
import logging
import re
import time
from contextvars import ContextVar
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

request_id: ContextVar[str] = ContextVar("request_id", default="-")
log = logging.getLogger("app")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"at": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname,
                "message": record.getMessage(), "request_id": request_id.get(), **getattr(record, "fields", {})}
        if record.exc_info:
            line["error"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


def set_up_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    log.handlers, log.propagate = [handler], False
    log.setLevel(logging.INFO)


def add_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def wrap(request: Request, call_next):
        sent = request.headers.get("x-request-id", "")
        rid = sent if re.fullmatch(r"[A-Za-z0-9-]{8,64}", sent) else str(uuid4())
        token, start = request_id.set(rid), time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled error", extra={"fields": {"path": request.url.path}})
                response = JSONResponse({"detail": "Something went wrong on our side.", "request_id": rid}, 500)
            response.headers["X-Request-ID"] = rid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
            route = request.scope.get("route")
            log.info("request", extra={"fields": {
                "method": request.method, "route": getattr(route, "path", "unmatched"), "status": response.status_code,
                "ms": round((time.perf_counter() - start) * 1000, 1), "user": getattr(request.state, "user_id", None)}})
            return response
        finally:
            request_id.reset(token)
