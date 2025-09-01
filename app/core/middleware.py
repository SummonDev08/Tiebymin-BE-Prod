# app/core/middleware.py
from fastapi import Request
from starlette.responses import JSONResponse
from app.core.config import settings

_DOCS_PATHS = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}

_PUBLIC_PATHS = {
    "/",
    f"{settings.API_V1_STR}/auth/login",
    f"{settings.API_V1_STR}/auth/register",
    f"{settings.API_V1_STR}/health",
}

def _normalize(path: str) -> str:
    return (path or "/").rstrip("/") or "/"

def _should_skip(request: Request) -> bool:
    p = _normalize(request.url.path)

    if request.method == "OPTIONS":
        return True

    if p in _PUBLIC_PATHS:
        return True

    if settings.ENVIRONMENT == "development":
        if p in _DOCS_PATHS or p.startswith("/static"):
            return True

    return False

def setup_middleware(app):
    @app.middleware("http")
    async def bearer_token_middleware(request: Request, call_next):
        if _should_skip(request):
            return await call_next(request)

        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return JSONResponse(
                {"detail": "Missing or invalid Authorization header"},
                status_code=401,
            )

        token = auth_header.split(" ", 1)[1]
        request.state.token = token

        return await call_next(request)
