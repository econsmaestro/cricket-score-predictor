"""Spam protection for the public bug-report / feedback form.

Layers (all invisible to real visitors): a hidden honeypot field, a signed form token that proves the page was loaded a few seconds before submitting,
a per-address rate limit, and conservative content checks. Suspected spam is still saved (category "Spam (quarantined)") so nothing a real person wrote is lost, but it never
emails the owner and never triggers an auto-reply to the address given."""
import re
import threading
import time

from flask import request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

MIN_FILL_SECONDS = 3          # a person cannot read and fill the form faster than this
MAX_AGE_SECONDS = 2 * 3600    # tokens older than this are treated as stale
RATE_LIMIT = 5                # submissions per address per window
RATE_WINDOW = 3600
OWNER_EMAILS_PER_HOUR = 12    # hard cap on owner notifications, whatever the source

HONEYPOT_FIELD = "website"
SPAM_PHRASES = (
    "outreach", "backlink", "seo ", " seo", "lead generation", "cold email", "guest post", "link building", "web design", "video to advertise", "explainer video",
    "100m+", "400m+", "b2b data", "free trial of our", "promote your", "increase your traffic", "rank your site", "casino", "viagra", "crypto", "loan offer",
)
URL_RE = re.compile(r"(https?://|www\.)\S+", re.I)

_hits = {}
_owner_sent = []
_lock = threading.Lock()


def _serializer(secret):
    return URLSafeTimedSerializer(secret, salt="bug-report-form")


def make_token(secret):
    return _serializer(secret).dumps("bug-report")


def token_age(token, secret):
    """Seconds since the token was issued, or None if missing, forged or too old."""
    if not token:
        return None
    try:
        _, issued = _serializer(secret).loads(token, max_age=MAX_AGE_SECONDS, return_timestamp=True)
    except (BadSignature, SignatureExpired):
        return None
    return time.time() - issued.timestamp()


def client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    return (forwarded.split(",")[0].strip() or request.remote_addr or "unknown")


def rate_limited(key, limit=None, window=None):
    """True once `key` has made `limit` submissions inside the window."""
    limit = RATE_LIMIT if limit is None else limit
    window = RATE_WINDOW if window is None else window
    now = time.time()
    with _lock:
        hits = [t for t in _hits.get(key, []) if now - t < window]
        limited = len(hits) >= limit
        if not limited:
            hits.append(now)
        _hits[key] = hits
        return limited


def owner_notification_allowed():
    """Global safety valve: never send the owner more than OWNER_EMAILS_PER_HOUR messages an hour."""
    now = time.time()
    with _lock:
        _owner_sent[:] = [t for t in _owner_sent if now - t < 3600]
        if len(_owner_sent) >= OWNER_EMAILS_PER_HOUR:
            return False
        _owner_sent.append(now)
        return True


def classify(form, secret, signed_in, ip):
    """Return (verdict, reason): 'ok', 'drop' (silent, not even stored) or 'quarantine' (stored, no emails)."""
    if (form.get(HONEYPOT_FIELD) or "").strip():
        return "drop", "honeypot filled"
    if not signed_in:
        age = token_age(form.get("form_token"), secret)
        if age is None:
            return "quarantine", "missing or invalid form token"
        if age < MIN_FILL_SECONDS:
            return "quarantine", "submitted faster than a person can"
    if rate_limited(("bug", ip)):
        return "quarantine", "rate limit"
    text = f"{form.get('title', '')} {form.get('description', '')}".lower()
    if any(p in text for p in SPAM_PHRASES):
        return "quarantine", "spam phrase"
    if not signed_in and len(URL_RE.findall(text)) >= 2:
        return "quarantine", "several links"
    return "ok", ""
