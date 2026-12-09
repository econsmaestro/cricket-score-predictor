"""Cloudflare Turnstile human check for the public bug-report form.

Needs two secrets (Replit -> Secrets): TURNSTILE_SITE_KEY (public, goes in the page) and TURNSTILE_SECRET_KEY (private, used here).
Without both, the check is off and the form behaves as before. If Cloudflare cannot be reached or answers with a server error, the submission is ACCEPTED
(fail open) so a real message is never lost to an outage; only an explicit "not human" answer, or a missing token while the check is on, is refused."""
import logging
import os

import requests

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT_SECONDS = 4
log = logging.getLogger(__name__)


def site_key():
    return os.environ.get("TURNSTILE_SITE_KEY", "").strip()


def enabled():
    return bool(site_key() and os.environ.get("TURNSTILE_SECRET_KEY", "").strip())


def check(token, remote_ip=None):
    """Return 'ok' (verified), 'fail' (refuse) or 'unavailable' (check off or Cloudflare unreachable: accept)."""
    if not enabled():
        return "unavailable"
    if not (token or "").strip():
        return "fail"
    try:
        data = {"secret": os.environ["TURNSTILE_SECRET_KEY"].strip(), "response": token.strip()}
        if remote_ip:
            data["remoteip"] = remote_ip
        resp = requests.post(VERIFY_URL, data=data, timeout=TIMEOUT_SECONDS)
        if resp.status_code >= 500:
            log.warning("Turnstile verification unavailable (HTTP %s); accepting the submission", resp.status_code)
            return "unavailable"
        body = resp.json()
    except (requests.RequestException, ValueError):
        log.warning("Turnstile verification unreachable; accepting the submission", exc_info=True)
        return "unavailable"
    if body.get("success") is True:
        return "ok"
    codes = body.get("error-codes") or []
    if any(c in ("internal-error", "invalid-input-secret", "missing-input-secret", "bad-request") for c in codes):
        log.error("Turnstile is misconfigured or erroring (%s); accepting the submission", codes)  # a bad secret must not lock real users out
        return "unavailable"
    return "fail"
