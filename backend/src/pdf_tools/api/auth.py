import time
from contextlib import suppress
from ipaddress import ip_address

from fastapi import HTTPException, Request
from starlette.responses import RedirectResponse

from pdf_tools.config.settings import Settings
from pdf_tools.domain.sessions import Sessions

COOKIE = "pdf_tools_session"


class Auth:
    """Manage session cookies and per-IP login limits for one application."""

    def __init__(self, settings: Settings) -> None:
        """Configure session signing and proxy trust with an empty login history."""
        self.sessions = Sessions(
            settings.app_username,
            settings.app_password.get_secret_value(),
            settings.session_secret.get_secret_value().encode(),
        )
        self.trust_proxy = settings.trust_proxy_headers
        self.secure = settings.cookie_secure
        self.recovery: dict[str, float] = {}
        self.last_prune = 0.0

    def signed_in(self, request: Request) -> bool:
        """Check whether the request carries a valid session cookie."""
        return self.sessions.valid(request.cookies.get(COOKIE, ""), int(time.time()))

    async def require(self, request: Request) -> None:
        """Reject unauthenticated API requests with HTTP 401."""
        if not self.signed_in(request):
            raise HTTPException(401, "Unauthorized")

    def client_ip(self, request: Request) -> str:
        """Use the rightmost valid forwarded address only when proxy headers are trusted."""
        if self.trust_proxy:
            for address in reversed(request.headers.get("x-forwarded-for", "").split(",")):
                with suppress(ValueError):
                    return str(ip_address(address.strip()))

        return request.client.host if request.client else "unknown"

    async def throttle(self, request: Request) -> None:
        """Allow five login attempts per IP, then restore one attempt every two seconds."""
        now = time.monotonic()

        # Prune idle addresses at most once a minute.
        if now - self.last_prune >= 60:
            self.recovery = {key: until for key, until in self.recovery.items() if until > now}
            self.last_prune = now

        ip = self.client_ip(request)
        until = max(self.recovery.get(ip, now), now) + 2
        if until > now + 10:
            raise HTTPException(429, "Too Many Requests", headers={"Retry-After": "2"})
        self.recovery[ip] = until

    def redirect(self, request: Request, *, login: bool) -> RedirectResponse:
        """Set or clear the session cookie and redirect to the home page."""
        # Account for HTTPS terminated at a trusted proxy.
        secure = self.secure
        if secure == "auto":
            secure = request.scope.get("scheme") == "https" or (
                self.trust_proxy
                and (
                    request.headers.get("x-forwarded-proto", "").partition(",")[0].strip().lower() == "https"
                    or "proto=https" in request.headers.get("forwarded", "").lower()
                )
            )

        response = RedirectResponse("/", 303)
        if login:
            response.set_cookie(COOKIE, self.sessions.issue(int(time.time())), secure=secure, httponly=True)
        else:
            response.delete_cookie(COOKIE, secure=secure, httponly=True)

        return response
