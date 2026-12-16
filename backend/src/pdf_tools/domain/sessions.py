import base64
import hmac
import json
from dataclasses import dataclass, field


def encode(data: bytes) -> str:
    """Return URL-safe Base64 without trailing padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclass(frozen=True, slots=True)
class Sessions:
    """Issue and verify signed sessions for a single configured account."""

    username: str
    password: str = field(repr=False)
    key: bytes = field(repr=False)

    def _tag(self, value: str) -> str:
        return encode(hmac.digest(self.key, value.encode(), "sha256"))

    def matches(self, username: str, password: str) -> bool:
        """Compare both credentials without short-circuiting on a wrong username."""
        user_ok = hmac.compare_digest(self._tag(username), self._tag(self.username))
        password_ok = hmac.compare_digest(self._tag(password), self._tag(self.password))
        return user_ok and password_ok

    def issue(self, now: int) -> str:
        """Sign a session token that expires 24 hours after the given Unix timestamp."""
        payload = json.dumps({"u": self.username, "exp_unix": now + 86400}, separators=(",", ":"))
        body = encode(payload.encode())
        return f"v1.{body}.{self._tag(body)}"

    def valid(self, token: str, now: int) -> bool:
        """Check the token's signature, account, and expiry at the given Unix timestamp."""
        version, _, rest = token.partition(".")
        body, _, signature = rest.partition(".")

        # Authenticate the encoded body before decoding any claims.
        if version != "v1" or not token.isascii() or not hmac.compare_digest(signature, self._tag(body)):
            return False

        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return payload["u"] == self.username and payload["exp_unix"] > now
