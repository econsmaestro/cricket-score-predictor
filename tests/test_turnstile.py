"""Turnstile human check on the public bug-report form: refuse only an explicit 'not human' or a missing token; otherwise accept (fail open)."""
import pytest
import requests

import email_responder
import feedback_email
import routes
import turnstile
from models import BugReport
from tests.test_feedback_email_validation import FakeSession


class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body if body is not None else {}

    def json(self):
        return self._body


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "site-key")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "secret-key")


@pytest.fixture
def isolated(monkeypatch):
    fake = FakeSession()
    monkeypatch.setattr(routes.db, "session", fake)
    monkeypatch.setattr(feedback_email, "validate_contact_email", lambda v: (True, None))
    monkeypatch.setattr(email_responder, "send_bug_report_reply", lambda **k: None)
    return fake


def saved(fake):
    return [r for (m, _), r in fake.rows.items() if m is BugReport]


def post(client, **extra):
    data = {"category": "Bug", "title": "Prediction looks off", "description": "At 84/4 after 17 overs the projection seems high, please check.", "contact_email": ""}
    data.update(extra)
    return client.post("/bug-report", data=data, headers={"X-Requested-With": "XMLHttpRequest"})


def test_check_is_off_without_keys(monkeypatch):
    monkeypatch.delenv("TURNSTILE_SITE_KEY", raising=False)
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    assert not turnstile.enabled() and turnstile.check("anything") == "unavailable"


def test_missing_token_fails_when_enabled(keys):
    assert turnstile.check("") == "fail" and turnstile.check(None) == "fail"


@pytest.mark.parametrize("response,expected", [
    (Resp(200, {"success": True}), "ok"),
    (Resp(200, {"success": False, "error-codes": ["invalid-input-response"]}), "fail"),
    (Resp(200, {"success": False, "error-codes": ["timeout-or-duplicate"]}), "fail"),
    (Resp(500, {}), "unavailable"),
    (Resp(200, {"success": False, "error-codes": ["invalid-input-secret"]}), "unavailable"),
])
def test_cloudflare_answers(keys, monkeypatch, response, expected):
    monkeypatch.setattr(turnstile.requests, "post", lambda *a, **k: response)
    assert turnstile.check("tok") == expected


@pytest.mark.parametrize("error", [requests.Timeout(), requests.ConnectionError(), ValueError("bad json")])
def test_cloudflare_down_fails_open(keys, monkeypatch, error):
    def boom(*a, **k):
        raise error
    monkeypatch.setattr(turnstile.requests, "post", boom)
    assert turnstile.check("tok") == "unavailable"


def test_endpoint_refuses_a_failed_check_and_saves_nothing(client, keys, isolated, monkeypatch):
    monkeypatch.setattr(turnstile.requests, "post", lambda *a, **k: Resp(200, {"success": False, "error-codes": ["invalid-input-response"]}))
    r = post(client, **{"cf-turnstile-response": "bad"})
    assert r.status_code == 400 and "human check" in r.get_json()["error"] and saved(isolated) == []
    assert post(client).status_code == 400 and saved(isolated) == []  # no token at all


def test_endpoint_accepts_verified_down_or_disabled(client, isolated, monkeypatch):
    monkeypatch.delenv("TURNSTILE_SITE_KEY", raising=False)
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    assert post(client).status_code == 200  # check off: form behaves as before
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "s"); monkeypatch.setenv("TURNSTILE_SECRET_KEY", "k")
    monkeypatch.setattr(turnstile.requests, "post", lambda *a, **k: Resp(200, {"success": True}))
    assert post(client, **{"cf-turnstile-response": "good", "title": "Second report"}).status_code == 200
    monkeypatch.setattr(turnstile.requests, "post", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError()))
    assert post(client, **{"cf-turnstile-response": "tok", "title": "Third report"}).status_code == 200  # Cloudflare down: still accepted
    assert len(saved(isolated)) == 3


def test_page_shows_widget_only_when_enabled(client, monkeypatch):
    monkeypatch.delenv("TURNSTILE_SITE_KEY", raising=False)
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    assert "cf-turnstile" not in client.get("/bug-report").get_data(as_text=True)
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "site-key"); monkeypatch.setenv("TURNSTILE_SECRET_KEY", "secret-key")
    html = client.get("/bug-report").get_data(as_text=True)
    assert 'data-sitekey="site-key"' in html and "challenges.cloudflare.com/turnstile/v0/api.js" in html and "secret-key" not in html
