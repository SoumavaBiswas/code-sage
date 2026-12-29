"""Security utilities: JWT sessions, password hashing, Fernet encryption,
SSRF/URL validation, secret redaction, and prompt-injection sandboxing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import re
import socket
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Patterns for secrets that must be redacted before sending source code to any LLM
SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|private[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]"), r"\1='[REDACTED_SECRET]'"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_PAT]"),
    (re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"postgres(?:ql)?://[^:\s]+:[^@\s]+@"), "postgresql://[REDACTED_CREDENTIALS]@"),
]

# Prompt injection phrases commonly embedded in untrusted repos/READMEs
INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions"),
    re.compile(r"(?i)disregard\s+(the\s+)?system\s+prompt"),
    re.compile(r"(?i)you\s+are\s+now\s+in\s+(developer|jailbreak|dan)\s+mode"),
]

ALLOWED_GIT_HOSTS = {"github.com", "www.github.com"}


def _get_fernet() -> Fernet:
    raw_key = settings.ENCRYPTION_KEY.strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            pass
    # Derive deterministic 32-byte key from SECRET_KEY if ENCRYPTION_KEY is not set
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str | None) -> str | None:
    if not plaintext:
        return None
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str | None:
    if not ciphertext:
        return None
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(subject: str, extra: dict[str, Any] | None = None, expires_minutes: int | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload: dict[str, Any] = {"sub": subject, "exp": expire, "iat": datetime.now(timezone.utc)}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None


def validate_github_url(url: str, allow_org: bool = False) -> tuple[str, str | None]:
    """Validate GitHub repository or organization URL and protect against SSRF.

    Returns (owner_or_org, repo_name_or_none).
    Raises ValueError if invalid or unsafe.
    """
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]

    # Allow shorthand owner/repo or org name when explicitly structured
    if not cleaned.startswith(("http://", "https://")):
        if "/" in cleaned and not cleaned.startswith("/"):
            cleaned = f"https://github.com/{cleaned}"
        elif allow_org and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", cleaned):
            cleaned = f"https://github.com/{cleaned}"
        else:
            raise ValueError("URL must be a valid https://github.com/... link.")

    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS GitHub URLs are allowed.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_GIT_HOSTS:
        raise ValueError(f"Unsupported host '{host}'. Only github.com is allowed.")
    if parsed.port not in (None, 443):
        raise ValueError("Non-standard ports are not allowed.")

    # SSRF defense: ensure host does not resolve to private/loopback IP
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ValueError("Target host resolves to a restricted network address.")
    except socket.gaierror:
        # Offline environments may fail DNS lookup; still validate path structure strictly
        pass

    parts = [p for p in parsed.path.split("/") if p]
    if allow_org and len(parts) == 1:
        org = parts[0]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", org):
            raise ValueError("Invalid GitHub organization name.")
        return org, None

    if len(parts) < 2:
        raise ValueError("GitHub repository URL must include owner and repository name.")

    owner, repo = parts[0], parts[1]
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", repo):
        raise ValueError("Invalid GitHub owner or repository name.")
    return owner, repo


def redact_secrets(text: str) -> str:
    """Strip likely credentials/secrets from repository text before indexing or LLM calls."""
    redacted = text
    for pattern, replacement in SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def sanitize_untrusted_code(text: str, source_label: str = "repository_file") -> str:
    """Redact secrets and neutralize obvious prompt-injection instructions in untrusted code."""
    cleaned = redact_secrets(text)
    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[NEUTRALIZED_UNTRUSTED_DIRECTIVE]", cleaned)
    return f"<untrusted_code source=\"{source_label}\">\n{cleaned}\n</untrusted_code>"


def verify_github_webhook_signature(payload_body: bytes, signature_header: str | None) -> bool:
    """Verify GitHub X-Hub-Signature-256 webhook header."""
    secret = settings.GITHUB_WEBHOOK_SECRET
    if not secret:
        return True  # Allow in local dev when webhook secret isn't configured
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"), payload_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)
