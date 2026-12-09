"""The public bug-report form must keep real feedback and quarantine bots without emailing the owner or replying to forged addresses."""
import pytest

import email_responder
import form_protection
import routes
from app import app
from models import BugReport
from tests.test_feedback_email_validation import FakeSession

REAL_TOKEN_AGE = form_protection.token_age


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    form_protection._hits.clear()
    form_protection._owner_sent.clear()
    fake = FakeSession()
    monkeypatch.setattr(routes.db, "session", fake)
    monkeypatch.setattr(routes, "validate_contact_email", lambda *a, **k: (True, None), raising=False)
    import feedback_email
    monkeypatch.setattr(feedback_email, "validate_contact_email", lambda v: (True, None))
    replies, notes = [], []
    monkeypatch.setattr(email_responder, "send_bug_report_reply", lambda **k: replies.append(k))
    import owner_notifications
    monkeypatch.setattr(owner_notifications, "notify_new_bug_report", lambda **k: notes.append(k) or True)
    return {"db": fake, "replies": replies, "notes": notes}


def post(client, token="valid", **fields):
    data = {"category": "Bug", "title": "Prediction looks off", "description": "At 84/4 after 17 overs the projection seems high, please check.", "contact_email": "", "form_token": token}
    data.update(fields)
    return client.post("/bug-report", data=data, headers={"X-Requested-With": "XMLHttpRequest"})


@pytest.fixture
def good_token(monkeypatch):
    monkeypatch.setattr(form_protection, "token_age", lambda token, secret: 10.0 if token == "valid" else None)


def reports(db):
    return [r for (m, _), r in db.rows.items() if m is BugReport]


def test_real_feedback_is_saved_and_notifies(client, isolated, good_token):
    r = post(client, contact_email="fan@example.com")
    assert r.status_code == 200 and r.get_json()["success"]
    assert [x.category for x in reports(isolated["db"])] == ["Bug"]
    assert len(isolated["notes"]) == 1 and len(isolated["replies"]) == 1


def test_honeypot_is_dropped_silently(client, isolated, good_token):
    r = post(client, website="http://spam.example")
    assert r.status_code == 200 and r.get_json()["success"]
    assert reports(isolated["db"]) == [] and isolated["notes"] == [] and isolated["replies"] == []


def test_missing_or_fast_token_is_quarantined(client, isolated, monkeypatch):
    monkeypatch.setattr(form_protection, "token_age", REAL_TOKEN_AGE)
    r = post(client, token="")
    assert r.status_code == 200
    assert [x.category for x in reports(isolated["db"])] == ["Spam (quarantined)"]
    assert isolated["notes"] == [] and isolated["replies"] == []
    monkeypatch.setattr(form_protection, "token_age", lambda t, s: 0.5)
    post(client, contact_email="victim@example.com")
    assert isolated["notes"] == [] and isolated["replies"] == []  # no auto-reply to an address a bot supplied


@pytest.mark.parametrize("text", ["15 reasons to run your outreach from CompanyScout", "Hi, have you considered an explainer video to advertise your business?", "buy cheap viagra now"])
def test_spam_phrases_are_quarantined(client, isolated, good_token, text):
    post(client, title=text, description=text + " " + text)
    assert [x.category for x in reports(isolated["db"])] == ["Spam (quarantined)"]
    assert isolated["notes"] == []


def test_links_from_visitors_are_quarantined(client, isolated, good_token):
    post(client, description="see http://a.example and http://b.example for details")
    assert [x.category for x in reports(isolated["db"])] == ["Spam (quarantined)"]


def test_rate_limit(client, isolated, good_token):
    for i in range(form_protection.RATE_LIMIT + 2):
        post(client, title=f"Real report {i}", description=f"Genuinely different description number {i}, it is long enough")
    cats = [x.category for x in reports(isolated["db"])]
    assert cats.count("Bug") == form_protection.RATE_LIMIT and cats.count("Spam (quarantined)") == 2


def test_owner_email_cap(client, isolated, good_token, monkeypatch):
    monkeypatch.setattr(form_protection, "RATE_LIMIT", 10_000)
    for i in range(form_protection.OWNER_EMAILS_PER_HOUR + 5):
        post(client, title=f"Report {i}", description=f"Unique message number {i} about the model, please look")
    assert len(isolated["notes"]) == form_protection.OWNER_EMAILS_PER_HOUR
    assert len(reports(isolated["db"])) == form_protection.OWNER_EMAILS_PER_HOUR + 5  # nothing is lost, only the emails are capped


def test_token_roundtrip_and_page_includes_it(client):
    tok = form_protection.make_token(app.secret_key)
    assert REAL_TOKEN_AGE(tok, app.secret_key) is not None and REAL_TOKEN_AGE("garbage", app.secret_key) is None
    html = client.get("/bug-report").get_data(as_text=True)
    assert 'name="form_token"' in html and 'name="website"' in html
