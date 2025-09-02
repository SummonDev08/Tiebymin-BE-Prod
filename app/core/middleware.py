from fastapi import Request
from starlette.responses import JSONResponse
from app.core.config import settings

def setup_middleware(app):
    API_PREFIX = settings.API_V1_STR.rstrip("/")

    EXEMPT_PATHS = {
        "/",                           
        f"{API_PREFIX}/auth/login",     
        f"{API_PREFIX}/auth/register",  
        "/docs", "/openapi.json", "/redoc",
    }

    EXEMPT_PREFIXES = (
        f"{API_PREFIX}/auth/google",    
        f"{API_PREFIX}/health",      
    )

    @app.middleware("http")
    async def bearer_token_middleware(request: Request, call_next):
        path = request.url.path

        if (
            request.method.upper() == "OPTIONS"
            or path in EXEMPT_PATHS
            or any(path.startswith(prefix) for prefix in EXEMPT_PREFIXES)
        ):
            return await call_next(request)

        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return JSONResponse(
                {"detail": "Missing or invalid Authorization header"},
                status_code=401,
            )

        request.state.token = auth_header.split(" ", 1)[1]

        return await call_next(request)
