"""Browser security headers on every response.

* X-Content-Type-Options: nosniff  - no guessing a file's type.
* X-Frame-Options: DENY            - the console can't be framed (clickjacking on Approve).
* Referrer-Policy                  - no full URLs leak to other sites.
* Permissions-Policy               - no camera, microphone or location.
* Strict-Transport-Security        - only when cookies are marked Secure (served over HTTPS).

No Content-Security-Policy yet: the pages use inline scripts, so a CSP needs nonces first.
A header the route already set is left alone.
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_BASE = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        for name, value in _BASE.items():
            response.headers.setdefault(name, value)
        from app.security.operator_auth import cookie_secure

        if cookie_secure():
            response.headers.setdefault("Strict-Transport-Security", HSTS)
        return response
