"""FastAPI gateway. Single trusted workspace; use separate deployments for isolation."""

import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .engine import Engine
from .schema import BackendError, Chat, Memory, Policy, Rejected


def create_app(
    policy: Policy | None = None, state: str | None = None, token: str | None = None, transport=None
):
    policy = policy or Policy.load(os.getenv("NEXUS_CONFIG"))
    state = state or os.getenv("NEXUS_STATE")
    token = token or os.getenv("NEXUS_API_KEY")
    if not token and any(r.backend != "demo" for r in policy.routes):
        raise RuntimeError("set NEXUS_API_KEY before enabling inference")
    engine = Engine(policy, state, transport)

    @asynccontextmanager
    async def lifespan(app):
        yield
        await engine.client.aclose()

    app = FastAPI(title="NEXUS AI", version="1.0.0rc1", lifespan=lifespan)
    app.state.engine = engine

    async def auth(request: Request):
        if token and not secrets.compare_digest(
            request.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            raise HTTPException(401, "Bearer key required", headers={"WWW-Authenticate": "Bearer"})

    secure = [Depends(auth)]

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "message": "Invalid request. Check the schema at /docs.",
                    "fields": [list(e["loc"]) for e in exc.errors()],
                }
            },
        )

    @app.exception_handler(Rejected)
    async def reject(request, exc):
        return JSONResponse(status_code=422, content={"error": {"message": str(exc)}})

    @app.exception_handler(BackendError)
    async def failed(request, exc):
        return JSONResponse(
            status_code=502,
            content={
                "error": {"message": "Inference failed. Check the configured provider and limits."}
            },
        )

    @app.get("/healthz")
    async def health():
        return {"status": "ok"}

    @app.get("/v1/models", dependencies=secure)
    async def models():
        return {
            "object": "list",
            "data": [
                {"id": name, "object": "model", "created": 0, "owned_by": "nexus"}
                for name in ["auto", *(r.name for r in policy.routes)]
            ],
        }

    @app.post("/v1/plan", dependencies=secure)
    async def plan(body: Chat):
        return engine.plan(body).info

    @app.post("/v1/chat/completions", dependencies=secure)
    async def chat(body: Chat):
        return await engine.chat(body)

    @app.post("/v1/memory", dependencies=secure)
    async def remember(m: Memory):
        engine.cortex.remember(m)
        engine.cache.entries.clear()
        return {"key": m.key}

    @app.get("/v1/activity", dependencies=secure)
    async def activity():
        return {
            "routes": [dict(name=r.name, backend=r.backend) for r in policy.routes],
            "events": list(engine.history),
        }

    @app.get("/metrics", dependencies=secure)
    async def metrics():
        return Response(generate_latest(engine.registry), media_type=CONTENT_TYPE_LATEST)

    static = Path(__file__).with_name("static")
    if (static / "index.html").is_file():
        app.mount("/", StaticFiles(directory=static, html=True), name="dashboard")
    return app
