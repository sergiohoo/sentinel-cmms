"""Symmetric encryption helpers for SAP credentials (Fernet)."""
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _get_cipher() -> Fernet:
    key = getattr(settings, 'SAP_FERNET_KEY', '')
    if not key:
        raise ImproperlyConfigured(
            'SAP_FERNET_KEY is not configured. Generate one with '
            '`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` '
            'and set it in your .env file.'
        )
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a credential. Returns base64 ciphertext (str)."""
    if not plaintext:
        return ''
    return _get_cipher().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a credential. Returns plaintext or '' on empty/invalid input."""
    if not ciphertext:
        return ''
    try:
        return _get_cipher().decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        return ''


def is_encrypted(value: str) -> bool:
    """Return True if value looks like a valid Fernet ciphertext for the current key."""
    if not value:
        return False
    try:
        _get_cipher().decrypt(value.encode())
        return True
    except InvalidToken:
        return False
