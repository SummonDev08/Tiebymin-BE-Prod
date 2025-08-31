from fastapi import Request
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

def setup_middleware(app):
    @app.middleware("http")
    async def bearer_token_middleware(request: Request, call_next):
        # Skip auth
        if request.url.path in ["/", "/v1/auth/login", "/v1/auth/register"]:
            return await call_next(request)

        # Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return JSONResponse(
                {"detail": "Missing or invalid Authorization header"},
                status_code=401,
            )

        # Get token from header
        token = auth_header.split(" ", 1)[1]
        request.state.token = token  # Save in request

        response = await call_next(request)
        return response
