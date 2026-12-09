from types import SimpleNamespace

import dns.resolver
import pytest

import email_responder
import feedback_email
import routes
from models import BugReport, PredictionFeedback


class FakeSession:
    def __init__(self):
        self.rows = {}
        self.next_id = 1

    def add(self, row):
        if row.id is None:
            row.id = self.next_id
            self.next_id += 1
        self.rows[(type(row), row.id)] = row

    def commit(self):
        pass

    def get(self, model, row_id):
        return self.rows.get((model, row_id))

    def remove(self):
        pass


def resolver_with(monkeypatch, outcomes):
    class Resolver:
        def __init__(self):
            self.timeout = None
            self.lifetime = None

        def resolve(self, domain, record_type):
            result = outcomes[record_type]
            if isinstance(result, Exception):
                raise result
            return result

    monkeypatch.setattr(feedback_email.dns.resolver, "Resolver", Resolver)


@pytest.mark.parametrize("address", ["user@example", "user @gmail.com", "missing-at.example"])
def test_format_errors_do_not_lookup_dns(monkeypatch, address):
    def unexpected_resolver():
        raise AssertionError("DNS must not run for malformed addresses")

    monkeypatch.setattr(feedback_email.dns.resolver, "Resolver", unexpected_resolver)
    assert feedback_email.validate_contact_email(address) == (False, feedback_email.FORMAT_ERROR)


def test_trims_address_and_accepts_mx(monkeypatch):
    resolver_with(monkeypatch, {"MX": [SimpleNamespace(exchange="mx.example.net.")]})
    assert feedback_email.validate_contact_email(" user@example.net ") == (True, None)


def test_falls_back_to_a_record_when_mx_is_absent(monkeypatch):
    resolver_with(monkeypatch, {
        "MX": dns.resolver.NoAnswer(),
        "A": [SimpleNamespace(address="192.0.2.15")],
    })
    assert feedback_email.validate_contact_email("user@example.net") == (True, None)


def test_domain_without_mx_or_a_is_rejected(monkeypatch):
    resolver_with(monkeypatch, {"MX": dns.resolver.NoAnswer(), "A": dns.resolver.NoAnswer()})
    assert feedback_email.validate_contact_email("user@w2o6d.com") == (
        False, feedback_email.DOMAIN_ERROR
    )


def test_nxdomain_is_rejected(monkeypatch):
    resolver_with(monkeypatch, {"MX": dns.resolver.NXDOMAIN()})
    assert feedback_email.validate_contact_email("user@w2o6d.com") == (
        False, feedback_email.DOMAIN_ERROR
    )


def test_dns_lookup_error_fails_open(monkeypatch):
    resolver_with(monkeypatch, {"MX": dns.exception.Timeout()})
    assert feedback_email.validate_contact_email("user@example.net") == (True, None)


def test_null_mx_is_rejected(monkeypatch):
    resolver_with(monkeypatch, {"MX": [SimpleNamespace(exchange=".")]})
    assert feedback_email.validate_contact_email("user@example.net") == (
        False, feedback_email.DOMAIN_ERROR
    )


def test_validate_endpoint_trims_and_returns_specific_inline_error(client, monkeypatch):
    seen = []

    def validate(value):
        seen.append(value)
        return False, feedback_email.DOMAIN_ERROR

    monkeypatch.setattr(feedback_email, "validate_contact_email", validate)
    response = client.post("/feedback/validate-email", json={"email": " user@w2o6d.com "})
    assert response.status_code == 200
    assert response.get_json() == {"valid": False, "error": feedback_email.DOMAIN_ERROR}
    assert seen == ["user@w2o6d.com"]


def test_bug_report_is_saved_without_confirmation_then_corrected_without_duplicate(
    client, monkeypatch
):
    storage = FakeSession()
    monkeypatch.setattr(routes.db, "session", storage)
    valid_state = {"valid": False}

    def validate(_email):
        return (valid_state["valid"],
                None if valid_state["valid"] else feedback_email.DOMAIN_ERROR)

    monkeypatch.setattr(feedback_email, "validate_contact_email", validate)
    sent = []
    monkeypatch.setattr(email_responder, "send_bug_report_reply",
                        lambda **kwargs: sent.append(kwargs))
    fields = {"title": "Test bug", "description": "Details", "contact_email": " user@w2o6d.com "}
    response = client.post("/bug-report", data=fields,
                           headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == 400
    assert response.get_json()["email_error"] == feedback_email.DOMAIN_ERROR
    assert response.get_json()["report_saved"] is True
    assert len(storage.rows) == 1
    report = next(iter(storage.rows.values()))
    assert isinstance(report, BugReport)
    assert report.contact_email == "user@w2o6d.com"
    assert sent == []

    valid_state["valid"] = True
    fields.update(contact_email=" user@gmail.com ",
                  email_retry_id=str(response.get_json()["retry_id"]))
    response = client.post("/bug-report", data=fields,
                           headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == 200
    assert response.get_json()["success"] is True
    assert len(storage.rows) == 1
    assert report.contact_email == "user@gmail.com"
    assert len(sent) == 1


def test_prediction_feedback_is_saved_then_retried_without_duplicate(client, monkeypatch):
    storage = FakeSession()
    monkeypatch.setattr(routes.db, "session", storage)
    monkeypatch.setattr(
        routes, "current_user",
        SimpleNamespace(is_authenticated=True, id="feedback-test-user", display_name="Tester"),
    )
    valid_state = {"valid": False}

    def validate(_email):
        return (valid_state["valid"],
                None if valid_state["valid"] else feedback_email.FORMAT_ERROR)

    monkeypatch.setattr(feedback_email, "validate_contact_email", validate)
    sent = []
    monkeypatch.setattr(email_responder, "send_feedback_reply",
                        lambda **kwargs: sent.append(kwargs) or True)
    fields = {"is_positive": "false", "contact_email": " user @gmail.com "}
    response = client.post("/feedback/submit", data=fields,
                           headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == 400
    assert response.get_json()["email_error"] == feedback_email.FORMAT_ERROR
    assert response.get_json()["report_saved"] is True
    assert len(storage.rows) == 1
    feedback = next(iter(storage.rows.values()))
    assert isinstance(feedback, PredictionFeedback)
    assert feedback.contact_email == "user @gmail.com"
    assert sent == []

    valid_state["valid"] = True
    fields.update(contact_email=" user@gmail.com ",
                  email_retry_id=str(response.get_json()["retry_id"]))
    response = client.post("/feedback/submit", data=fields,
                           headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == 200
    assert response.get_json()["success"] is True
    assert len(storage.rows) == 1
    assert feedback.contact_email == "user@gmail.com"
    assert len(sent) == 1


def test_feedback_forms_show_live_email_error_regions(client):
    response = client.get("/bug-report")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "feedback/validate-email" in html
    assert "emailError" in html
