import hashlib
import secrets


API_KEY_PREFIX_LENGTH = 18


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> str:
    return f"mpk_{secrets.token_urlsafe(32)}"


def get_key_prefix(raw_key: str) -> str:
    return raw_key[:API_KEY_PREFIX_LENGTH]


def secure_compare(left: str, right: str) -> bool:
    return secrets.compare_digest(left, right)
