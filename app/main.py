"""
AgentOps Platform — Runtime FastAPI Application.

Provides authenticated endpoints for agent execution runtime.
All protected routes enforce asymmetric cryptographic JWT verification
and persistent tenant-isolated identity resolution.
Includes standard RFC 7807 Problem Details exception handlers.
"""

import asyncio
import http
import logging
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Optional

from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.evals.router import router as evals_router
from app.decision_models.router import router as decision_models_router
from app.guard.router import console_router as guard_console_router
from app.guard.router import grants_router
from app.guard.router import router as guard_router
from app.live_ops import live_dashboard_enabled
from app.observability.event_relay import active_relay, start_event_relay, stop_event_relay
from app.observability.events import EVENT_BUS
from app.observability.telemetry import TELEMETRY
from app.live_ops import router as live_ops_router
from app.router.tasks import router as tasks_router
from app.security import operator_auth
from app.guard.public_try import TryRequest as PublicTryRequest
from app.contact import ContactRequest
from app.security.client_ip import client_ip as _client_ip
from app.security.headers import SecurityHeadersMiddleware
from app.security.rate_limit import RateLimitMiddleware

from app.security.dependencies import (
    get_current_agent,
    get_current_tenant_id,
    require_permissions,
)
from app.security.identity import AgentIdentity

from app.observability.error_tracking import init_error_tracking
from app.integrations.slack import router as slack_router

logger = logging.getLogger("agentops.runtime")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # SSE delivery from relay threads needs the server's event loop.
    EVENT_BUS.bind_loop(asyncio.get_running_loop())
    # Events from other API servers and from scripts/run_worker.py (AGENTOPS_EVENT_RELAY).
    await asyncio.to_thread(start_event_relay)
    # OpenTelemetry export (AGENTOPS_OTEL_ENABLED); off unless configured.
    TELEMETRY.setup_from_env(service_version=_app.version)
    # Data retention (AGENTOPS_RETENTION_DAYS); does nothing unless set.
    from app import retention

    retention_task = asyncio.create_task(retention.scheduler())
    try:
        yield
    finally:
        retention_task.cancel()
        await asyncio.to_thread(stop_event_relay)
        await asyncio.to_thread(TELEMETRY.shutdown)


# Sentry (SENTRY_DSN); off unless configured. Must run before the app is created.
init_error_tracking(service_version="0.2.4")

app = FastAPI(
    lifespan=lifespan,
    title="AgentOps Runtime Platform",
    version="0.2.4",
    description="Enterprise multi-model agent runtime platform with cryptographic identity & persistent RLS security.",
)
app.add_middleware(RateLimitMiddleware)
# Added last so it wraps everything, including 429 replies from the rate limiter.
app.add_middleware(SecurityHeadersMiddleware)
app.include_router(live_ops_router)
app.include_router(evals_router)
app.include_router(tasks_router)
app.include_router(guard_router)
app.include_router(grants_router)
app.include_router(guard_console_router)
app.include_router(decision_models_router)
app.include_router(slack_router)


_STATIC_DIR = Path(__file__).resolve().parent / "static"


@lru_cache(maxsize=8)
def _static_html(name: str) -> str:
    return (_STATIC_DIR / name).read_text(encoding="utf-8")


def _dashboard_html() -> str:
    return _static_html("index.html")


_CONSOLE_PAGES = {
    "/": "index.html",
    "/evals": "evals.html",
    "/architecture": "architecture.html",
    "/evidence": "evidence.html",
}
_NO_STORE = {"Cache-Control": "no-store"}


class ConsoleSignupRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=12, max_length=256)
    tenant_id: Optional[str] = Field(default=None, max_length=128)


def _require_console_enabled() -> None:
    if not live_dashboard_enabled():
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def _serve_page(path: str, request: Request) -> Response:
    """Console pages: 404 when the consoles are off, a redirect to /login when not signed in."""
    _require_console_enabled()
    if operator_auth.auth_enabled() and operator_auth.current_operator(request) is None:
        return RedirectResponse(url=f"/login?next={path}", status_code=status.HTTP_303_SEE_OTHER, headers=_NO_STORE)
    return HTMLResponse(content=_static_html(_CONSOLE_PAGES[path]), headers=_NO_STORE)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def serve_live_dashboard(request: Request) -> Response:
    """Serve the live interactive AgentOps execution & observability dashboard."""
    return _serve_page("/", request)


@app.get("/evals", response_class=HTMLResponse, include_in_schema=False)
def serve_eval_loop(request: Request) -> Response:
    """Serve the eval-driven loop console (dataset, experiments, judges, human review)."""
    return _serve_page("/evals", request)


@app.get("/architecture", response_class=HTMLResponse, include_in_schema=False)
def serve_architecture(request: Request) -> Response:
    """Serve the one-page visual overview of how AgentOps works."""
    return _serve_page("/architecture", request)


@app.get("/evidence", response_class=HTMLResponse, include_in_schema=False)
def serve_evidence(request: Request) -> Response:
    """Printable compliance evidence pack for the signed-in tenant (admins)."""
    return _serve_page("/evidence", request)


@app.get("/assets/console.css", include_in_schema=False)
def serve_console_css() -> Response:
    """Shared design system for the console pages (public: the sign-in page uses it too)."""
    _require_console_enabled()
    return Response(
        content=_static_html("console.css"),
        media_type="text/css",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/landing", response_class=HTMLResponse, include_in_schema=False)
def serve_landing() -> HTMLResponse:
    """Public product landing page for the AgentOps Platform."""
    _require_console_enabled()
    return HTMLResponse(content=_static_html("landing.html"), headers=_NO_STORE)


@app.get("/assets/hero-robot.jpg", include_in_schema=False)
def serve_hero_robot() -> Response:
    """3D AI governance robot asset used on the public landing page."""
    _require_console_enabled()
    return Response(
        content=(_STATIC_DIR / "hero-robot.jpg").read_bytes(),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def serve_login(request: Request, next: str = "/") -> Response:
    """Operator sign-in page for the consoles."""
    _require_console_enabled()
    target = next if next in _CONSOLE_PAGES else "/"
    if not operator_auth.auth_enabled() or operator_auth.current_operator(request):
        return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER, headers=_NO_STORE)
    return HTMLResponse(content=_static_html("login.html"), headers=_NO_STORE)


@app.get("/verify", response_class=HTMLResponse, include_in_schema=False)
def serve_verify() -> HTMLResponse:
    """Public: check an exported audit log in the browser. Nothing is uploaded."""
    _require_console_enabled()
    return HTMLResponse(content=_static_html("verify.html"), headers=_NO_STORE)


@app.get("/terms", response_class=HTMLResponse, include_in_schema=False)
def serve_terms() -> HTMLResponse:
    _require_console_enabled()
    return HTMLResponse(content=_static_html("terms.html"), headers=_NO_STORE)


@app.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
def serve_privacy() -> HTMLResponse:
    _require_console_enabled()
    return HTMLResponse(content=_static_html("privacy.html"), headers=_NO_STORE)


@app.get("/dpa", response_class=HTMLResponse, include_in_schema=False)
def serve_dpa() -> HTMLResponse:
    _require_console_enabled()
    return HTMLResponse(content=_static_html("dpa.html"), headers=_NO_STORE)


@app.get("/signup", response_class=HTMLResponse, include_in_schema=False)
def serve_signup(request: Request) -> Response:
    """Public sign-up page (requires AGENTOPS_PUBLIC_SIGNUP=on)."""
    _require_console_enabled()
    from app.security.signup import signup_enabled

    if not signup_enabled():
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    if operator_auth.auth_enabled() and operator_auth.current_operator(request):
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER, headers=_NO_STORE)
    return HTMLResponse(content=_static_html("signup.html"), headers=_NO_STORE)


@app.get("/join", response_class=HTMLResponse, include_in_schema=False)
def serve_join() -> HTMLResponse:
    """Where an invited person picks their sign-in. The token is after '#', so we never see it here."""
    _require_console_enabled()
    return HTMLResponse(content=_static_html("join.html"), headers={**_NO_STORE, "Referrer-Policy": "no-referrer"})


class ConsoleInvitePreviewRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class ConsoleLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ConsoleAcceptInviteRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256)
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=12, max_length=256)


class ConsolePasswordResetRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)


class ConsolePasswordResetConfirm(BaseModel):
    token: str = Field(min_length=8, max_length=256)
    password: str = Field(min_length=12, max_length=256)


@app.get("/api/v1/console/signup/enabled", tags=["Console Auth"], summary="Whether public sign-up is on")
def console_signup_enabled() -> dict[str, Any]:
    _require_console_enabled()
    from app.security.signup import signup_enabled

    return {"enabled": signup_enabled()}


@app.post("/api/v1/console/signup", tags=["Console Auth"], summary="Create a tenant + admin (public sign-up)")
def console_signup(body: ConsoleSignupRequest, request: Request) -> dict[str, Any]:
    _require_console_enabled()
    if operator_auth.auth_enabled() and not operator_auth._same_origin(request):
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    from app.security.signup import register, signup_enabled

    if not signup_enabled():
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Public sign-up is disabled.")
    try:
        return register(
            username=body.username,
            password=body.password,
            company_name=body.company_name,
            tenant_id=body.tenant_id,
        )
    except PermissionError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("sign-up failed")
        raise StarletteHTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Sign-up unavailable."
        ) from exc


@app.get("/api/v1/console/invites/preview", tags=["Console Auth"], summary="Preview an open invite (public)")
def console_invite_preview(token: str = "") -> dict[str, Any]:
    _require_console_enabled()
    from app.security.invites import preview_invite

    if not token.strip():
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="token required")
    try:
        return preview_invite(token)
    except LookupError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.post("/api/v1/console/invites/preview", tags=["Console Auth"], summary="Preview an invite, token in the body")
def console_invite_preview_post(body: ConsoleInvitePreviewRequest) -> dict[str, Any]:
    return console_invite_preview(body.token)


@app.post("/api/v1/console/invites/accept", tags=["Console Auth"], summary="Accept an invite and create a console user")
def console_invite_accept(body: ConsoleAcceptInviteRequest, request: Request) -> dict[str, Any]:
    _require_console_enabled()
    if operator_auth.auth_enabled() and not operator_auth._same_origin(request):
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    from app.security.invites import accept_invite

    try:
        return accept_invite(body.token, body.username, body.password)
    except LookupError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post(
    "/api/v1/console/password-reset/request",
    tags=["Console Auth"],
    summary="Request a password reset token (DB console users)",
)
def console_password_reset_request(
    body: ConsolePasswordResetRequest, request: Request
) -> dict[str, Any]:
    _require_console_enabled()
    if operator_auth.auth_enabled() and not operator_auth._same_origin(request):
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    from app.security.password_reset import request_reset

    return request_reset(body.username, client_ip=_client_ip(request))


@app.post(
    "/api/v1/console/password-reset/confirm",
    tags=["Console Auth"],
    summary="Set a new password with a reset token",
)
def console_password_reset_confirm(
    body: ConsolePasswordResetConfirm, request: Request
) -> dict[str, Any]:
    _require_console_enabled()
    if operator_auth.auth_enabled() and not operator_auth._same_origin(request):
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    from app.security.password_reset import confirm_reset

    try:
        return confirm_reset(body.token, body.password)
    except LookupError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise StarletteHTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Password reset isn't available on this server."
        ) from exc


@app.post("/api/v1/console/login", tags=["Console Auth"], summary="Operator sign-in (sets a session cookie)")
def console_login(body: ConsoleLoginRequest, request: Request, response: Response) -> dict[str, Any]:
    _require_console_enabled()
    if not operator_auth.auth_enabled():
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Console login is turned off.")
    if not operator_auth._same_origin(request):
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    if not operator_auth.accounts_configured():
        raise StarletteHTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No operator accounts are configured. Run scripts/create_dashboard_user.py "
                "or scripts/create_tenant_user.py."
            ),
        )
    client_ip = _client_ip(request)
    result = operator_auth.authenticate(body.username, body.password, client_ip)
    if result.locked:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-ins. Try again in 15 minutes.",
            headers={"Retry-After": str(operator_auth.LOCKOUT_SECONDS)},
        )
    if result.username is None or not result.password_hash:
        raise StarletteHTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong username or password.")
    return _sign_in(result, response)


def _sign_in(result: operator_auth.LoginResult, response: Response) -> dict[str, Any]:
    """After the password or Google: a session, or the second step if this user has one."""
    from app.security import mfa

    try:
        second_step = mfa.required(result)
    except Exception as exc:  # noqa: BLE001 - if we can't tell, nobody gets in
        logger.exception("Two-step check failed.")
        raise StarletteHTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Sign-in isn't available right now. Try again soon."
        ) from exc
    if not second_step:
        return _start_session(result, response)
    response.set_cookie(
        mfa.COOKIE, mfa.pending_cookie(result), max_age=mfa.PENDING_SECONDS, httponly=True,
        samesite="strict", secure=operator_auth.cookie_secure(), path=mfa.COOKIE_PATH,
    )
    return {"mfa_required": True}


def _start_session(result: operator_auth.LoginResult, response: Response) -> dict[str, Any]:
    token, max_age = operator_auth.issue_session(
        result.username or "",
        password_hash=result.password_hash or "",
        tenant_id=result.tenant_id,
        role=result.role,
        source=result.source,
    )
    response.set_cookie(
        operator_auth.SESSION_COOKIE, token, max_age=max_age, httponly=True,
        samesite="strict", secure=operator_auth.cookie_secure(), path="/",
    )
    return {
        "username": result.username,
        "expires_in": max_age,
        "tenant_id": result.tenant_id,
        "role": result.role,
    }


class ConsoleChangePasswordRequest(BaseModel):
    current: str = Field(min_length=1, max_length=256)
    new: str = Field(min_length=12, max_length=256)


@app.post("/api/v1/console/password", tags=["Console Auth"], summary="Change my own password")
def console_change_password(
    body: ConsoleChangePasswordRequest, request: Request, response: Response
) -> dict[str, Any]:
    _require_console_enabled()
    operator_auth.require_operator(request)
    from app.security import team

    session = operator_auth.current_operator_session(request)
    try:
        if session is None:
            raise LookupError("Sign-in is off on this server.")
        result = team.change_password(session, body.current, body.new, _client_ip(request))
    except PermissionError as exc:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc),
            headers={"Retry-After": str(operator_auth.LOCKOUT_SECONDS)},
        ) from exc
    except (LookupError, ValueError) as exc:
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _start_session(result, response)


# ----------------------------------------------------------------- two-step sign-in
class MfaCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class MfaSetupRequest(BaseModel):
    password: str = Field(default="", max_length=256)


def _mfa_call(fn: Any, *args: Any) -> Any:
    from app.security import mfa

    try:
        return fn(*args)
    except mfa.MfaLocked as exc:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc),
            headers={"Retry-After": str(operator_auth.LOCKOUT_SECONDS)},
        ) from exc
    except (LookupError, ValueError) as exc:
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _db_username(request: Request) -> str:
    _require_console_enabled()
    operator_auth.require_operator(request)
    session = operator_auth.current_operator_session(request)
    if session is None or session.source != "db":
        raise StarletteHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Two-step sign-in is for accounts kept in the database."
        )
    return session.username


@app.post("/api/v1/console/mfa/verify", tags=["Console Auth"], summary="Second step of signing in")
def mfa_verify(body: MfaCodeRequest, request: Request, response: Response) -> dict[str, Any]:
    _require_console_enabled()
    if not operator_auth._same_origin(request):  # noqa: SLF001
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    from app.security import mfa

    try:
        result = _mfa_call(mfa.finish_sign_in, request.cookies.get(mfa.COOKIE), body.code)
    except StarletteHTTPException as exc:
        if isinstance(exc.__cause__, LookupError):
            raise StarletteHTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.detail) from exc
        raise
    response.delete_cookie(mfa.COOKIE, path=mfa.COOKIE_PATH)
    return _start_session(result, response)


@app.get("/api/v1/console/mfa", tags=["Console Auth"], summary="My two-step sign-in")
def mfa_state(request: Request) -> dict[str, Any]:
    _require_console_enabled()
    from app.security import mfa

    session = operator_auth.current_operator_session(request)
    if session is None or session.source != "db" or not mfa.available():
        return {"available": False}
    return {"available": True, "needs_password": mfa.needs_password(session.username), **mfa.state(session.username)}


@app.post("/api/v1/console/mfa/setup", tags=["Console Auth"], summary="Start setting up an authenticator app")
def mfa_setup(body: MfaSetupRequest, request: Request, response: Response) -> dict[str, str]:
    from app.security import mfa

    response.headers["Cache-Control"] = "no-store"
    return _mfa_call(mfa.setup, _db_username(request), body.password, _client_ip(request))


@app.post("/api/v1/console/mfa/enable", tags=["Console Auth"], summary="Turn on two-step sign-in")
def mfa_enable(body: MfaCodeRequest, request: Request, response: Response) -> dict[str, Any]:
    from app.security import mfa

    response.headers["Cache-Control"] = "no-store"
    return {"enabled": True, "recovery_codes": _mfa_call(mfa.enable, _db_username(request), body.code)}


@app.post("/api/v1/console/mfa/disable", tags=["Console Auth"], summary="Turn off two-step sign-in")
def mfa_disable(body: MfaCodeRequest, request: Request) -> dict[str, Any]:
    from app.security import mfa

    _mfa_call(mfa.disable, _db_username(request), body.code)
    return {"enabled": False}


# ----------------------------------------------------------------- Google sign-in
class GoogleJoinRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256)


class GoogleSignupRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)


def _require_google() -> None:
    _require_console_enabled()
    from app.security import google_login

    if not google_login.enabled():
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Google sign-in is off.")


def _google_cookie(response: Response, name: str, value: str, seconds: int, samesite: Any) -> None:
    from app.security import google_login

    response.set_cookie(
        name, value, max_age=seconds, httponly=True, samesite=samesite,
        secure=operator_auth.cookie_secure(), path=google_login.COOKIE_PATH,
    )


def _continue_to(path: str) -> HTMLResponse:
    """A small page of ours that moves on to `path` (always one of our own fixed paths).

    Not a redirect: coming back from Google, a redirect still counts as cross-site and the
    browser would hold back the SameSite=Strict session cookie."""
    from app.security import google_login

    page = HTMLResponse(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={path}">'
        f'<title>Signing in</title><p style="font-family:sans-serif">Signing in. <a href="{path}">Continue</a></p></html>',
        headers={**_NO_STORE, "Referrer-Policy": "no-referrer"},
    )
    page.delete_cookie(google_login.STATE_COOKIE, path=google_login.COOKIE_PATH)
    return page


@app.get("/api/v1/console/google", tags=["Console Auth"], summary="Whether Google sign-in is on, and connected")
def google_status(request: Request) -> dict[str, Any]:
    _require_console_enabled()
    from app.security import google_login

    out: dict[str, Any] = {"enabled": google_login.enabled()}
    session = operator_auth.current_operator_session(request)
    if out["enabled"] and session and session.source == "db":
        out["can_connect"] = True
        found = google_login.linked(session.username)
        out["email"] = found["email"] if found else None
        out["can_disconnect"] = bool(found and not found["created_account"])
    return out


@app.get("/api/v1/console/google/start", include_in_schema=False)
def google_start(request: Request, next: str = "/", connect: bool = False) -> Response:
    _require_google()
    from app import shared_state
    from app.security import google_login

    allowed, _ = shared_state.throttle(f"google-login:{_client_ip(request)}", 30, 600)
    if not allowed:
        return RedirectResponse("/login?google=busy", status_code=status.HTTP_303_SEE_OTHER, headers=_NO_STORE)
    link_user = None
    if connect:
        # The Strict session cookie is not sent from other sites, so only our own page gets past this.
        session = operator_auth.current_operator_session(request)
        if session is None or session.source != "db":
            return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER, headers=_NO_STORE)
        link_user = session.username
    url, cookie = google_login.begin(next_path=next if next in _CONSOLE_PAGES else "/", link_user=link_user)
    response = RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER, headers=_NO_STORE)
    # Lax: the browser must send it back when Google returns the person to us.
    _google_cookie(response, google_login.STATE_COOKIE, cookie, google_login.STATE_SECONDS, "lax")
    return response


@app.post("/api/v1/console/google/join", tags=["Console Auth"], summary="Accept a team invite with Google")
def google_join(body: GoogleJoinRequest, request: Request, response: Response) -> dict[str, Any]:
    """Returns the Google address to open. A POST so the invite token never appears in a URL we log."""
    _require_google()
    from app import shared_state
    from app.security import google_login
    from app.security.invites import preview_invite

    if not operator_auth._same_origin(request):  # noqa: SLF001
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    allowed, retry = shared_state.throttle(f"google-login:{_client_ip(request)}", 30, 600)
    if not allowed:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many tries. Wait a few minutes.",
            headers={"Retry-After": str(retry)},
        )
    try:
        preview_invite(body.token)
    except LookupError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    url, cookie = google_login.begin(next_path="/", invite=body.token.strip())
    _google_cookie(response, google_login.STATE_COOKIE, cookie, google_login.STATE_SECONDS, "lax")
    return {"url": url}


@app.get("/api/v1/console/google/callback", include_in_schema=False)
def google_callback(request: Request, code: str = "", state: str = "", error: str = "") -> Response:
    _require_google()
    from app.security import google_login
    from app.security.signup import signup_enabled

    try:
        if error:
            raise google_login.GoogleLoginError("cancelled" if error == "access_denied" else "failed", error[:60])
        identity, saved = google_login.finish(
            code=code, state=state, cookie=request.cookies.get(google_login.STATE_COOKIE)
        )
        if saved.get("link"):
            try:
                google_login.link(saved["link"], identity)
            except ValueError as exc:
                raise google_login.GoogleLoginError("taken", str(exc)) from exc
            return _continue_to("/?google=connected#settings")
        if saved.get("invite"):
            try:
                result = google_login.join(saved["invite"], identity)
            except ValueError as exc:
                raise google_login.GoogleLoginError("has_account", str(exc)) from exc
            except LookupError as exc:
                raise google_login.GoogleLoginError("invite", str(exc)) from exc
        else:
            result = google_login.resolve(identity)
        if result is None and not signup_enabled():
            raise google_login.GoogleLoginError("no_account", "no account for this Google account")
    except google_login.GoogleLoginError as exc:
        logger.warning("Google sign-in refused (%s): %r", exc.code, str(exc))
        return _continue_to(f"/login?google={exc.code}")
    if result is None:
        page = _continue_to("/signup?google=1")
        pending = google_login.seal(
            "pending", {"sub": identity.subject, "email": identity.email}, google_login.PENDING_SECONDS
        )
        _google_cookie(page, google_login.PENDING_COOKIE, pending, google_login.PENDING_SECONDS, "strict")
        return page
    target = saved["next"] if saved["next"] in _CONSOLE_PAGES else "/"
    page = _continue_to(target)
    if _sign_in(result, page).get("mfa_required"):
        # Same cookies, but on to the code instead of the console.
        second = _continue_to(f"/login?code=1&next={target}")
        page.body, page.headers["content-length"] = second.body, second.headers["content-length"]
    logger.info("Google sign-in for %r.", result.username)
    return page


@app.get("/api/v1/console/google/pending", include_in_schema=False)
def google_pending(request: Request) -> dict[str, Any]:
    """The Google account waiting for a workspace name (from this browser's signed cookie)."""
    _require_google()
    from app.security import google_login

    data = google_login.unseal("pending", request.cookies.get(google_login.PENDING_COOKIE))
    return {"email": data["email"] if data else None}


@app.post("/api/v1/console/google/signup", tags=["Console Auth"], summary="Create a workspace with a Google account")
def google_signup(body: GoogleSignupRequest, request: Request, response: Response) -> dict[str, Any]:
    _require_google()
    from app import shared_state
    from app.security import google_login

    if not operator_auth._same_origin(request):  # noqa: SLF001
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    data = google_login.unseal("pending", request.cookies.get(google_login.PENDING_COOKIE))
    if data is None:
        raise StarletteHTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="That took too long. Continue with Google again."
        )
    allowed, retry = shared_state.throttle(f"google-signup:{_client_ip(request)}", 10, 3600)
    if not allowed:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many sign-ups from here. Try again later.",
            headers={"Retry-After": str(retry)},
        )
    try:
        result = google_login.register(subject=data["sub"], email=data["email"], company_name=body.company_name)
    except PermissionError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    response.delete_cookie(google_login.PENDING_COOKIE, path=google_login.COOKIE_PATH)
    return _start_session(result, response)


@app.post("/api/v1/console/google/disconnect", tags=["Console Auth"], summary="Disconnect Google from my account")
def google_disconnect(request: Request) -> dict[str, Any]:
    _require_google()
    from app.security import google_login

    operator_auth.require_operator(request)
    session = operator_auth.current_operator_session(request)
    if session is None or session.source != "db":
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nothing to disconnect.")
    if not google_login.unlink(session.username):
        raise StarletteHTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account was created with Google, so Google is its way in.",
        )
    return {"status": "disconnected"}


@app.post("/api/v1/public/try", tags=["Public"], summary="Try AgentOps' checks on sample input (nothing stored)")
def public_try(body: "PublicTryRequest", request: Request) -> dict[str, Any]:
    from app import shared_state
    from app.guard import public_try as pt

    allowed, retry = shared_state.throttle(f"public-try:{_client_ip(request)}", pt.PER_MINUTE, 60)
    if not allowed:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many tries. Wait a minute and try again.",
            headers={"Retry-After": str(retry)},
        )
    return pt.evaluate(body)


@app.get("/api/v1/public/contact", tags=["Public"], summary="Whether the contact form is on")
def public_contact_enabled() -> dict[str, Any]:
    from app import contact

    return {"enabled": contact.enabled()}


@app.post("/api/v1/public/contact", tags=["Public"], summary="Send a message to the team running AgentOps")
def public_contact(body: "ContactRequest", request: Request) -> dict[str, Any]:
    from app import contact, shared_state

    if not contact.enabled():
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The contact form is off.")
    if not operator_auth._same_origin(request):  # noqa: SLF001
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    ip_ok, retry = shared_state.throttle(f"contact-ip:{_client_ip(request)}", contact.PER_IP_PER_HOUR, 3600)
    day_ok, _ = shared_state.throttle("contact-all", contact.PER_DAY, 86400)
    if not (ip_ok and day_ok):
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many messages for now. Please try again later.",
            headers={"Retry-After": str(retry or 3600)},
        )
    try:
        return contact.submit(body)
    except RuntimeError as exc:
        raise StarletteHTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@app.get("/api/v1/console/demo", tags=["Console Auth"], summary="Whether the one-click demo login is on")
def console_demo_enabled() -> dict[str, Any]:
    _require_console_enabled()
    from app.security import demo

    return {"enabled": demo.enabled() and operator_auth.auth_enabled()}


@app.post("/api/v1/console/demo-login", tags=["Console Auth"], summary="One-click, read-only demo sign-in")
def console_demo_login(request: Request, response: Response) -> dict[str, Any]:
    _require_console_enabled()
    from app import shared_state
    from app.security import demo

    if not demo.enabled() or not operator_auth.auth_enabled():
        raise StarletteHTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The demo is not available.")
    if not operator_auth._same_origin(request):
        raise StarletteHTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    client_ip = _client_ip(request)
    allowed, retry = shared_state.throttle(f"demo-login:{client_ip}", 20, 3600)
    if not allowed:
        raise StarletteHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many demo sign-ins from here. Try again later.",
            headers={"Retry-After": str(retry)},
        )
    marker = demo.session_marker()
    token, max_age = operator_auth.issue_session(
        demo.DEMO_USER,
        password_hash=marker or "",
        tenant_id=demo.tenant(),
        role=demo.ROLE,
        source=demo.SOURCE,
        max_age=demo.session_minutes() * 60,
    )
    response.set_cookie(
        operator_auth.SESSION_COOKIE, token, max_age=max_age, httponly=True,
        samesite="strict", secure=operator_auth.cookie_secure(), path="/",
    )
    import threading

    # Fresh sample activity (at most every 15 minutes); the dashboard picks it up as it refreshes.
    threading.Thread(target=demo.seed, name="demo-seed", daemon=True).start()
    return {"username": demo.DEMO_USER, "tenant_id": demo.tenant(), "role": demo.ROLE, "demo": True,
            "expires_in": max_age}


@app.post("/api/v1/console/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["Console Auth"], summary="Operator sign-out")
def console_logout(response: Response) -> None:
    response.delete_cookie(operator_auth.SESSION_COOKIE, path="/", samesite="strict")


@app.get("/api/v1/console/me", tags=["Console Auth"], summary="Who is signed in to the console")
def console_me(request: Request) -> dict[str, Any]:
    _require_console_enabled()
    session = operator_auth.current_operator_session(request)
    return {
        "auth_enabled": operator_auth.auth_enabled(),
        "username": session.username if session else None,
        "tenant_id": session.tenant_id if session else None,
        "role": session.role if session else None,
        "demo": bool(session and session.source == "demo"),
        "can_change_password": bool(session and session.source == "db"),
        "accounts_configured": operator_auth.accounts_configured(),
    }


# -----------------------------------------------------------------------------
# RFC 7807 Problem Details Exception Handlers
# -----------------------------------------------------------------------------
@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    RFC 7807 handler for request validation failures.
    Sanitizes field-level validation errors to prevent leaking submitted inputs,
    secrets, passwords, or raw request payloads.
    """
    sanitized_errors = []
    for err in exc.errors():
        loc_parts = [str(p) for p in err.get("loc", []) if str(p) != "body"]
        field_name = ".".join(loc_parts) if loc_parts else "request"
        sanitized_errors.append({
            "field": field_name,
            "message": err.get("msg", "Validation error"),
            "type": err.get("type", "validation_error"),
        })

    problem = {
        "type": "https://agentops.dev/errors/validation-error",
        "title": "Unprocessable Entity",
        "status": status.HTTP_422_UNPROCESSABLE_CONTENT,
        "detail": "Request validation failed. One or more fields are invalid.",
        "instance": request.url.path,
        "errors": sanitized_errors,
    }
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=problem,
        headers={"content-type": "application/problem+json"},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """
    RFC 7807 handler for HTTP exceptions (including 401, 403, 404, 503).
    Preserves original HTTP status code and response headers (e.g. WWW-Authenticate).
    """
    headers = dict(exc.headers or {})
    headers["content-type"] = "application/problem+json"

    try:
        status_phrase = http.HTTPStatus(exc.status_code).phrase
    except ValueError:
        status_phrase = "HTTP Error"

    problem = {
        "type": "about:blank",
        "title": status_phrase,
        "status": exc.status_code,
        "detail": str(exc.detail) if exc.detail else status_phrase,
        "instance": request.url.path,
    }
    return JSONResponse(
        status_code=exc.status_code,
        content=problem,
        headers=headers,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """
    RFC 7807 handler for unexpected internal server errors.
    Logs the exception internally and returns a generic 500 Problem Details response.
    Never leaks stack traces, internal error messages, or secrets.
    """
    logger.error(
        "Unhandled exception during request processing: path=%s, error_type=%s",
        request.url.path,
        type(exc).__name__,
        exc_info=True,
    )
    problem = {
        "type": "https://agentops.dev/errors/internal-server-error",
        "title": "Internal Server Error",
        "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
        "detail": "An unexpected internal server error occurred.",
        "instance": request.url.path,
    }
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=problem,
        headers={"content-type": "application/problem+json"},
    )


# -----------------------------------------------------------------------------
# Domain Response Models
# -----------------------------------------------------------------------------
class AgentProfileResponse(BaseModel):
    agent_id: str
    tenant_id: str
    issuer: str
    subject_type: str
    permissions: list[str]


class ActionResponse(BaseModel):
    status: str
    agent_id: str
    tenant_id: str
    action: str


# -----------------------------------------------------------------------------
# 1. Public Unauthenticated Endpoint
# -----------------------------------------------------------------------------
@app.get(
    "/health",
    status_code=status.HTTP_200_OK,
    tags=["System"],
    summary="Public Service Health Check (liveness)",
)
def health_check() -> dict[str, str]:
    """Unauthenticated liveness probe — process is up. Use /health/ready for dependencies."""
    return {"status": "ok", "service": "agentops-runtime"}


@app.get(
    "/health/ready",
    tags=["System"],
    summary="Readiness probe (database)",
)
def readiness_check() -> JSONResponse:
    """
    Production readiness: runtime DB must accept a query.
    Returns 200 when ready, 503 when the database is unreachable.
    """
    detail: dict[str, Any] = {"status": "ok", "service": "agentops-runtime", "database": "ok"}
    try:
        from sqlalchemy import text

        from app.db.config import create_runtime_engine

        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 — surface readiness, not secrets
        logger.warning("readiness check failed: %s", type(exc).__name__)
        detail = {
            "status": "unavailable",
            "service": "agentops-runtime",
            "database": "error",
            "detail": "Database is not reachable.",
        }
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=detail)
    return JSONResponse(status_code=status.HTTP_200_OK, content=detail)


@app.get("/health/events", tags=["System"], summary="Cross-process event relay status")
def event_relay_health() -> dict[str, Any]:
    """`relay`: off (single-process SSE), connecting, or connected (events from every server and worker)."""
    relay = active_relay()
    if relay is None:
        return {"relay": "off"}
    return {
        "relay": "connected" if relay.listening.is_set() else "connecting",
        "sent": relay.sent, "received": relay.received, "dropped": relay.dropped,
    }


@app.get("/api/v1/neon/status", tags=["System"], summary="Verify all wired Neon services")
def neon_status() -> dict[str, Any]:
    """Live connectivity and configuration check for Neon Postgres, Auth, AI Gateway, Functions, and Realtime."""
    from app.neon_services import neon_services_status

    return neon_services_status()


@app.post("/api/v1/billing/webhooks/stripe", tags=["Billing"], summary="Stripe webhook receiver")
async def stripe_webhook(request: Request) -> dict[str, Any]:
    from app.billing import stripe_api

    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    if not stripe_api.verify_webhook_signature(payload, sig):
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")
    try:
        import json

        event = json.loads(payload.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StarletteHTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON") from exc
    etype = str(event.get("type") or "")
    result = None
    if etype == "checkout.session.completed":
        result = stripe_api.handle_checkout_completed(event)
    elif etype in {"customer.subscription.updated", "customer.subscription.deleted"}:
        result = stripe_api.handle_subscription_updated(event)
    try:
        from app.notify.alerts import maybe_alert_billing

        detail: dict[str, Any] = {"handled": result is not None}
        if isinstance(result, dict):
            detail.update({k: result[k] for k in list(result)[:8]})
        maybe_alert_billing(etype, detail)
    except Exception:  # noqa: BLE001
        logger.debug("billing alert skipped", exc_info=True)
    return {"received": True, "type": etype, "handled": result is not None}


@app.get("/api/v1/status", tags=["System"], summary="Public status aggregate")
def api_status() -> JSONResponse:
    from app.status import collect_status

    body = collect_status()
    code = status.HTTP_200_OK if body.get("status") == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=body)


@app.get("/status", response_class=HTMLResponse, include_in_schema=False)
def status_page() -> HTMLResponse:
    from app.status import collect_status

    body = collect_status()
    checks = body.get("checks") or {}
    rows = "".join(
        f"<tr><td>{name}</td><td class='{val}'>{val}</td></tr>"
        for name, val in checks.items()
    )
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>AgentOps status</title>
<link rel="stylesheet" href="/assets/console.css"/>
<style>
  body {{ max-width: 520px; margin: 48px auto; padding: 0 20px; }}
  h1 {{ font-size: 22px; margin-bottom: 8px; }}
  .meta {{ color: var(--muted); margin-bottom: 20px; font-size: 14px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  td {{ padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 14px; }}
  td:last-child {{ text-align: right; font-family: var(--mono); font-size: 13px; }}
  .ok, .off, .connected {{ color: var(--green-ink); }}
  .error, .degraded {{ color: #b91c1c; }}
  .connecting, .unknown {{ color: var(--amber-ink); }}
</style></head><body>
  <h1>AgentOps status</h1>
  <p class="meta">{body.get("service")} · v{body.get("version")} · <b>{body.get("status")}</b></p>
  <table>{rows}</table>
</body></html>"""
    code = status.HTTP_200_OK if body.get("status") == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
    return HTMLResponse(content=html, status_code=code, headers=_NO_STORE)


# -----------------------------------------------------------------------------
# 2. Protected Agent Identity Endpoint (Requires Authentication Only)
# -----------------------------------------------------------------------------
@app.get(
    "/api/v1/auth/me",
    response_model=AgentProfileResponse,
    status_code=status.HTTP_200_OK,
    tags=["Agent Identity"],
    summary="Get Authenticated Agent Profile",
)
def get_authenticated_agent(
    identity: Annotated[AgentIdentity, Depends(get_current_agent)],
) -> AgentProfileResponse:
    """
    Returns verified agent identity metadata.
    Never exposes private keys, raw tokens, or internal database secrets.
    """
    return AgentProfileResponse(
        agent_id=identity.agent_id,
        tenant_id=identity.tenant_id,
        issuer=identity.issuer,
        subject_type=identity.subject_type,
        permissions=sorted(list(identity.permissions)),
    )


# -----------------------------------------------------------------------------
# 3. Protected Authorization Probe (Requires Specific Permission)
# -----------------------------------------------------------------------------
@app.get(
    "/api/v1/auth/probe-permission",
    response_model=ActionResponse,
    status_code=status.HTTP_200_OK,
    tags=["Authorization Probe"],
    summary="Probe Single Permission Requirement",
)
def probe_single_permission(
    identity: Annotated[AgentIdentity, Depends(require_permissions("tools:execute"))],
) -> ActionResponse:
    """
    Authorization probe endpoint requiring authoritative 'tools:execute' permission.
    Rejects unauthorized callers with HTTP 403 Forbidden.
    Does NOT execute tools (tool execution is governed by ToolExecutor).
    """
    return ActionResponse(
        status="authorized",
        agent_id=identity.agent_id,
        tenant_id=identity.tenant_id,
        action="tools:execute",
    )


# -----------------------------------------------------------------------------
# 4. Multi-Permission Protected Probe (Requires Multiple Permissions)
# -----------------------------------------------------------------------------
@app.get(
    "/api/v1/auth/probe-multi-permission",
    response_model=ActionResponse,
    status_code=status.HTTP_200_OK,
    tags=["Authorization Probe"],
    summary="Probe Multi-Permission Requirement",
)
def probe_multi_permission(
    identity: Annotated[AgentIdentity, Depends(require_permissions("audit:read", "audit:export"))],
) -> ActionResponse:
    """
    Authorization probe endpoint requiring both 'audit:read' and 'audit:export' permissions.
    """
    return ActionResponse(
        status="authorized",
        agent_id=identity.agent_id,
        tenant_id=identity.tenant_id,
        action="audit:read+audit:export",
    )
