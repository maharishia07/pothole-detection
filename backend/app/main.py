from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import analytics, auth, complaints, misc, monitoring, verification
from app.core.config import get_settings
from app.core.observability import add_request_logging, log, set_up_logging

MAX_BODY = 4_500_000  # the same limit as Vercel, so every host behaves alike


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if getattr(app.state, "detector", None) is None:
        from app.ml.detector import OnnxDetector

        s = get_settings()
        # A missing or broken model stops the start, so a bad release never takes traffic.
        app.state.detector = OnnxDetector(s.model_path, s.confidence_threshold, s.nms_iou, s.inference_threads)
        log.info("model loaded", extra={"fields": {"version": app.state.detector.version, "provider": app.state.detector.provider}})
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    set_up_logging()
    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(settings.sentry_dsn, release=settings.release, environment=settings.app_env,
                        send_default_pii=False, max_request_body_size="never", traces_sample_rate=0.05)
    docs = None if settings.is_production else "/docs"
    app = FastAPI(title="Pothole detection API", version="1.0.0", lifespan=lifespan, docs_url=docs, redoc_url=None,
                  openapi_url=None if settings.is_production else "/openapi.json")

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        size = request.headers.get("content-length", "0")
        if not size.isdigit() or int(size) > MAX_BODY or "chunked" in request.headers.get("transfer-encoding", ""):
            return JSONResponse({"detail": "The request is too large or has no length."}, 413)
        return await call_next(request)

    add_request_logging(app)
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                       allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
                       expose_headers=["X-Request-ID", "Retry-After"])
    for module in (auth, monitoring, complaints, verification, analytics, misc):
        app.include_router(module.router)
    return app


app = create_app()
