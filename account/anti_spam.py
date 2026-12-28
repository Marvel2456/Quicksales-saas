import logging
import re
import time
import requests
from django.conf import settings
from django.core.cache import cache
from django.core.signing import BadSignature, Signer

logger = logging.getLogger(__name__)

_FORM_SIGNER = Signer(salt="owner-register-form-ts")

_SPAM_COMMON_RE = re.compile(
    r"(https?://|www\.|://|\.php\b|\*[\s\*]{2,}\*|\bclick\s+here\b|[\r\n])",
    re.IGNORECASE,
)

_BARE_DOMAIN_RE = re.compile(
    r"\b[a-z0-9][a-z0-9-]{1,}\."
    r"(com|org|net|io|ru|xyz|top|click|info|biz|me|ly|gg|co|ng|uk|us|app|shop|online|site|store|pro|live|link|php)\b",
    re.IGNORECASE,
)

_PHONE_CHARS_RE = re.compile(r"^[+\d\s\-()]+$")


def get_client_ip(request) -> str:
    """Return the real client IP, preferring Cloudflare's header when present."""
    cf_ip = request.META.get("HTTP_CF_CONNECTING_IP")
    if cf_ip:
        return cf_ip.strip()
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return (request.META.get("REMOTE_ADDR") or "unknown").strip()


def check_registration_rate_limit(
    request,
    scope: str = "register",
    burst_limit: int = 3,
    burst_window: int = 600,
    hourly_limit: int = 5,
    hourly_window: int = 3600,
):
    """
    Redis/cache-backed IP rate limiter for registration and verification endpoints.
    Returns (allowed: bool, retry_after_seconds: int).
    """
    ip = get_client_ip(request)
    burst_key = f"antispam:{scope}:burst:{ip}"
    hour_key = f"antispam:{scope}:hour:{ip}"

    try:
        cache.add(burst_key, 0, timeout=burst_window)
        burst_count = cache.incr(burst_key)

        cache.add(hour_key, 0, timeout=hourly_window)
        hour_count = cache.incr(hour_key)
    except Exception as exc:
        logger.warning("Rate-limit cache unavailable (%s); allowing request.", exc)
        return True, 0

    if burst_count > burst_limit:
        return False, burst_window
    if hour_count > hourly_limit:
        return False, hourly_window
    return True, 0


def make_form_token(timestamp: float | None = None) -> str:
    """Create a signed timestamp token embedded in the registration form."""
    ts = int(time.time() if timestamp is None else timestamp)
    return _FORM_SIGNER.sign(str(ts))


def verify_form_token(token: str, min_seconds: int = 3, max_age: int = 7200) -> bool:
    """
    Verify that the signed form token is authentic, not expired,
    and that at least `min_seconds` elapsed since the form was loaded.
    """
    if not token:
        return False
    try:
        raw_ts = _FORM_SIGNER.unsign(token)
        loaded_ts = int(raw_ts)
    except (BadSignature, ValueError, TypeError):
        return False

    elapsed = time.time() - loaded_ts
    return min_seconds <= elapsed <= max_age


def is_turnstile_enabled() -> bool:
    return bool(
        getattr(settings, "TURNSTILE_SITE_KEY", "")
        and getattr(settings, "TURNSTILE_SECRET_KEY", "")
    )


def verify_turnstile_token(token: str, remote_ip: str | None = None) -> bool:
    """
    Verify a Cloudflare Turnstile response token.
    Returns True automatically if Turnstile keys are not configured.
    """
    if not is_turnstile_enabled():
        return True
    if not token:
        return False

    payload = {
        "secret": settings.TURNSTILE_SECRET_KEY,
        "response": token,
    }
    if remote_ip and remote_ip != "unknown":
        payload["remoteip"] = remote_ip

    try:
        resp = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data=payload,
            timeout=5,
        )
        data = resp.json()
        ok = bool(data.get("success"))
        if not ok:
            logger.warning("Turnstile verification failed: %s", data.get("error-codes"))
        return ok
    except Exception as exc:
        logger.error("Turnstile verification error: %s", exc)
        return False


def contains_spam_or_url(value: str, allow_tld_only: bool = False) -> bool:
    """
    Detect URLs, links, and common spam payload patterns in registration text fields.
    When `allow_tld_only=True`, legitimate business names like 'CART IT.NG' are allowed
    while full URLs (http://, www., .php, click here, * * *) are still blocked.
    """
    if not value:
        return False
    if _SPAM_COMMON_RE.search(value):
        return True
    if not allow_tld_only and _BARE_DOMAIN_RE.search(value):
        return True
    return False


def is_valid_phone_number(value: str) -> bool:
    """Validate that a phone number contains only phone characters and 7-15 digits."""
    if not value:
        return False
    if not _PHONE_CHARS_RE.match(value):
        return False
    digits = re.sub(r"\D", "", value)
    return 7 <= len(digits) <= 15
