"""Email the site owner when someone submits feedback or a bug report.

Notifications go to OWNER_NOTIFICATION_EMAIL if set, otherwise to the Gmail
account the app already sends from. They are sent on a background thread so
the visitor's form submission is never slowed down or broken by email.
"""
import html
import logging
import os
import threading
import time

logger = logging.getLogger(__name__)

# Bots often submit the same text many times in a row; notify once per hour.
_DEDUPE_SECONDS = 3600
_recent = {}
_recent_lock = threading.Lock()


def _owner_email():
    configured = os.environ.get("OWNER_NOTIFICATION_EMAIL", "").strip()
    if configured:
        return configured
    from gmail_helper import _get_access_token, _get_sender_email
    return _get_sender_email(_get_access_token())


def _seen_recently(key):
    now = time.time()
    with _recent_lock:
        for k, t in list(_recent.items()):
            if now - t > _DEDUPE_SECONDS:
                del _recent[k]
        if key in _recent:
            return True
        _recent[key] = now
        return False


def _send(subject, rows, body_text):
    try:
        from gmail_helper import send_email
        to = _owner_email()
        table = "".join(
            f"<tr><td style='padding:4px 12px 4px 0;color:#555;vertical-align:top'><b>{html.escape(k)}</b></td>"
            f"<td style='padding:4px 0'>{html.escape(str(v))}</td></tr>"
            for k, v in rows
        )
        html_body = (
            "<div style='font-family:Arial,sans-serif;font-size:14px'>"
            f"<table>{table}</table>"
            "<p style='white-space:pre-wrap;border-left:3px solid #1a365d;padding-left:10px'>"
            f"{html.escape(body_text or '(no text)')}</p></div>"
        )
        plain = "\n".join(f"{k}: {v}" for k, v in rows) + "\n\n" + (body_text or "(no text)")
        if not send_email(to, subject, html_body, plain_body=plain):
            logger.error("Owner notification email was not sent: %s", subject)
    except Exception:
        logger.exception("Owner notification failed: %s", subject)


def _dispatch(subject, rows, body_text):
    threading.Thread(target=_send, args=(subject, rows, body_text), daemon=True).start()


def notify_new_bug_report(category, title, description, contact_email, has_screenshot, username):
    """Queue an owner email for a new bug report. Returns True if one was queued."""
    from email_responder import _is_spam
    if _is_spam(description):
        return False
    if _seen_recently(("bug", (title or "").strip().lower(), (description or "").strip().lower())):
        return False
    rows = [
        ("Type", f"Bug report / feedback form ({category})"),
        ("Title", title),
        ("From", username or "Not signed in"),
        ("Reply-to email", contact_email or "None given"),
        ("Screenshot", "Attached (stored in App Storage)" if has_screenshot else "None"),
    ]
    _dispatch(f"New feedback: {(title or '')[:60]}", rows, description)
    return True


def notify_new_prediction_feedback(is_positive, reasons, feedback_text, venue, match_format,
                                   predicted_score, contact_email, username):
    """Queue an owner email for a new thumbs up/down on a prediction."""
    rows = [
        ("Type", "Prediction rating: " + ("thumbs up" if is_positive else "thumbs down")),
        ("Reasons", ", ".join(reasons) if reasons else "None ticked"),
        ("Match", " / ".join(str(x) for x in (venue, match_format) if x) or "Unknown"),
        ("Predicted score", predicted_score if predicted_score is not None else "Unknown"),
        ("From", username or "Unknown"),
        ("Reply-to email", contact_email or "None given"),
    ]
    verdict = "thumbs up" if is_positive else "thumbs down"
    _dispatch(f"New prediction feedback: {verdict}", rows, feedback_text)
    return True
