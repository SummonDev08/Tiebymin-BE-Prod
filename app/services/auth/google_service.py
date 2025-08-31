# app/services/auth/google_service.py
import uuid
import secrets
import requests
import base64
import hmac
import hashlib
import time
from typing import Optional, List
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl

from fastapi import HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate
from app.utils.password_utils import get_password_hash
from app.services.auth.token_service import create_access_token

GOOGLE_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URI = "https://www.googleapis.com/oauth2/v3/userinfo"

SCOPES = ["openid", "email", "profile"]
STATE_COOKIE_NAME = "g_state"
REDIRECT_COOKIE_NAME = "g_redirect"
COOKIE_DOMAIN: Optional[str] = None
STATE_TTL_SECONDS = 600


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64url(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def _sign_state(nonce: str, issued_at: int) -> str:
    msg = f"{nonce}.{issued_at}".encode("utf-8")
    key = settings.SECRET_KEY.encode("utf-8")
    sig = hmac.new(key, msg, hashlib.sha256).digest()
    return _b64url(sig)


def create_state() -> str:
    nonce = secrets.token_urlsafe(16)
    issued_at = int(time.time())
    sig = _sign_state(nonce, issued_at)
    return f"{nonce}.{issued_at}.{sig}"


def verify_state(state: str) -> bool:
    try:
        nonce, ts_str, sig = state.split(".", 2)
        issued_at = int(ts_str)
    except Exception:
        return False
    if int(time.time()) - issued_at > STATE_TTL_SECONDS:
        return False
    expected_sig = _sign_state(nonce, issued_at)
    return hmac.compare_digest(sig, expected_sig)


def build_google_url(state: str) -> str:
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="Google Client ID not configured")
    if not settings.GOOGLE_REDIRECT_URI:
        raise HTTPException(status_code=500, detail="Google Redirect URI not configured")
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URI}?{urlencode(params)}"


def _set_cookie_common(resp: Response, name: str, value: str, max_age: int) -> None:
    resp.set_cookie(
        name,
        value,
        httponly=True,
        max_age=max_age,
        samesite="none",
        secure=True,
        path="/",
        domain=COOKIE_DOMAIN,
    )


def _set_state_cookie(resp: Response, state: str) -> None:
    _set_cookie_common(resp, STATE_COOKIE_NAME, state, STATE_TTL_SECONDS)


def _set_redirect_cookie(resp: Response, redirect_to: str) -> None:
    _set_cookie_common(resp, REDIRECT_COOKIE_NAME, _b64url(redirect_to.encode("utf-8")), STATE_TTL_SECONDS)


def _pop_redirect_cookie_value(request: Request) -> Optional[str]:
    raw = request.cookies.get(REDIRECT_COOKIE_NAME)
    if not raw:
        return None
    try:
        return _unb64url(raw).decode("utf-8")
    except Exception:
        return None


def _allowed_redirects() -> List[str]:
    allow = getattr(settings, "GOOGLE_ALLOWED_REDIRECTS", None)
    if not allow:
        return []
    if isinstance(allow, str):
        return [s.strip() for s in allow.split(",") if s.strip()]
    return list(allow)


def _is_allowed_redirect(url: str) -> bool:
    if not url:
        return False
    try:
        u = urlparse(url)
    except Exception:
        return False
    if not u.scheme or not u.netloc:
        return False
    allow_prefixes = _allowed_redirects()
    default_target = getattr(settings, "GOOGLE_POST_LOGIN_REDIRECT", None)
    if default_target:
        allow_prefixes.append(default_target)
    for prefix in allow_prefixes:
        if url.startswith(prefix):
            return True
    return False


def _append_token_fragment(redirect_url: str, jwt_token: str) -> str:
    u = urlparse(redirect_url)
    frag_params = dict(parse_qsl(u.fragment))
    frag_params["access_token"] = jwt_token
    frag_params["token_type"] = "bearer"
    new_fragment = urlencode(frag_params)
    return urlunparse((u.scheme, u.netloc, u.path, u.params, u.query, new_fragment))


def login_google(response: Response, redirect_to: Optional[str] = None):
    try:
        state = create_state()
        url = build_google_url(state)
        resp = RedirectResponse(url=url, status_code=302)
        _set_state_cookie(resp, state)
        target = redirect_to or getattr(settings, "GOOGLE_POST_LOGIN_REDIRECT", None)
        if target and _is_allowed_redirect(target):
            _set_redirect_cookie(resp, target)
        return resp
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initiate Google login: {str(e)}")


def login_google_with_request(request: Request, response: Response, return_url: bool = False):
    try:
        state = create_state()
        url = build_google_url(state)
        redirect_to = request.query_params.get("redirect") or request.query_params.get("next")
        if redirect_to:
            if not _is_allowed_redirect(redirect_to):
                raise HTTPException(status_code=400, detail="Invalid redirect target")
        else:
            redirect_to = getattr(settings, "GOOGLE_POST_LOGIN_REDIRECT", None)
        if return_url:
            return {
                "google_oauth_url": url,
                "state": state,
                "redirect_to": redirect_to,
                "message": "Open this URL in your browser to complete OAuth",
            }
        resp = RedirectResponse(url=url, status_code=302)
        _set_state_cookie(resp, state)
        if redirect_to and _is_allowed_redirect(redirect_to):
            _set_redirect_cookie(resp, redirect_to)
        return resp
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initiate Google login: {str(e)}")


def callback_google(request: Request, code: str, state: str, user_repo: UserRepository):
    try:
        cookie_state = request.cookies.get(STATE_COOKIE_NAME)
        if cookie_state:
            if cookie_state != state:
                raise HTTPException(status_code=400, detail="Invalid state parameter (cookie mismatch)")
        else:
            if not verify_state(state):
                raise HTTPException(status_code=400, detail="Invalid state parameter")
        token_data = {
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        }
        token_resp = requests.post(
            GOOGLE_TOKEN_URI,
            data=token_data,
            timeout=15,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail=f"Failed to get access token from Google: {token_resp.text}")
        token_json = token_resp.json()
        if "error" in token_json:
            raise HTTPException(
                status_code=400,
                detail=f"Google OAuth error: {token_json.get('error_description', token_json['error'])}",
            )
        access_token = token_json.get("access_token")
        if not access_token:
            raise HTTPException(status_code=400, detail="Access token not received from Google")
        headers = {"Authorization": f"Bearer {access_token}"}
        userinfo_resp = requests.get(GOOGLE_USERINFO_URI, headers=headers, timeout=15)
        if userinfo_resp.status_code != 200:
            raise HTTPException(status_code=400, detail=f"Failed to get user info from Google: {userinfo_resp.text}")
        userinfo = userinfo_resp.json()
        email = userinfo.get("email")
        google_id = userinfo.get("sub")
        if not email:
            raise HTTPException(status_code=400, detail="Email not provided by Google")
        if not google_id:
            raise HTTPException(status_code=400, detail="Google ID not provided by Google")
        user = user_repo.get_by_email(email=email)
        if not user:
            user_to_create = UserCreate(
                email=email,
                first_name=userinfo.get("given_name", ""),
                last_name=userinfo.get("family_name", ""),
                google_id=google_id,
                password_hash=get_password_hash(str(uuid.uuid4())),
            )
            user = user_repo.create(user_to_create)
        elif not getattr(user, "google_id", None):
            user_repo.update_google_id(user.id, google_id)
            user.google_id = google_id
        jwt_token = create_access_token(data={"sub": str(user.id)})
        redirect_url = _pop_redirect_cookie_value(request) or getattr(settings, "GOOGLE_POST_LOGIN_REDIRECT", None)
        if redirect_url and _is_allowed_redirect(redirect_url):
            final_url = _append_token_fragment(redirect_url, jwt_token)
            resp = RedirectResponse(url=final_url, status_code=302)
            resp.delete_cookie(STATE_COOKIE_NAME, path="/", samesite="none", domain=COOKIE_DOMAIN)
            resp.delete_cookie(REDIRECT_COOKIE_NAME, path="/", samesite="none", domain=COOKIE_DOMAIN)
            return resp
        return {"access_token": jwt_token, "token_type": "bearer"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error during Google authentication: {str(e)}")
