from __future__ import annotations
import os
import base64
from typing import Any

from cryptography.fernet import Fernet


class SecretManager:
    """Encrypt/decrypt secrets using Fernet symmetric encryption.
    Encryption key derived from ENCRYPTION_KEY env var.
    Falls back to no-op if key is not set (development mode).
    """

    def __init__(self):
        raw_key = os.getenv("ENCRYPTION_KEY", "")
        if os.getenv("ENCRYPTION_KEY_REQUIRED", "false").lower() == "true" and not raw_key:
            raise RuntimeError("ENCRYPTION_KEY_REQUIRED is true but ENCRYPTION_KEY is not set")
        if raw_key:
            # Ensure key is valid Fernet 32-byte base64-encoded
            try:
                self._fernet = Fernet(raw_key)
            except Exception:
                # Derive key from raw string if not valid base64
                import hashlib
                # TODO: SHA-256 is not a proper KDF. Use PBKDF2 or Argon2 in production.
                key_bytes = hashlib.sha256(raw_key.encode()).digest()
                self._fernet = Fernet(base64.urlsafe_b64encode(key_bytes))
        else:
            self._fernet = None

    def encrypt(self, plaintext: str) -> str:
        if not self._fernet or not plaintext:
            return plaintext
        # Don't double-encrypt
        if plaintext.startswith("enc:"):
            return plaintext
        try:
            token = self._fernet.encrypt(plaintext.encode())
            return "enc:" + token.decode()
        except Exception:
            return plaintext

    def decrypt(self, ciphertext: str) -> str:
        if not self._fernet or not ciphertext:
            return ciphertext
        if not ciphertext.startswith("enc:"):
            return ciphertext
        try:
            token = ciphertext[4:].encode()
            return self._fernet.decrypt(token).decode()
        except Exception:
            return ciphertext

    @property
    def enabled(self) -> bool:
        return self._fernet is not None


# Global instance
secret_manager = SecretManager()
