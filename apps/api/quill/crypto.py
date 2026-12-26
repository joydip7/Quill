import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from quill.config import Settings


class TokenBox:
    """Encrypts Gmail access. The first key encrypts, older keys can still decrypt."""

    def __init__(self, settings: Settings):
        keys = [k.strip() for k in settings.token_keys.get_secret_value().split(",") if k.strip()]
        self._box = MultiFernet([Fernet(key) for key in keys]) if keys else None

    def seal(self, value: str) -> str:
        if self._box is None:
            raise RuntimeError("TOKEN_KEYS is not set")
        return self._box.encrypt(value.encode()).decode()

    def open(self, sealed: str) -> str | None:
        """None when no current key fits, so the person has to connect again."""
        try:
            return self._box.decrypt(sealed.encode()).decode() if self._box else None
        except InvalidToken:
            return None


def fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
