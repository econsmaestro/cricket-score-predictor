"""The owner is emailed about new feedback; junk and repeats are skipped."""
import io

import routes
from tests.test_feedback_email_validation import FakeSession


def _post_bug(client, title="Wrong stadium name",
              description="The stadium loaded as the wrong ground", **extra):
    data = {"title": title, "description": description, **extra}
    return client.post("/bug-report", data=data,
                       headers={"X-Requested-With": "XMLHttpRequest"})


def test_new_bug_report_notifies_owner(client, monkeypatch, _no_real_owner_emails):
    monkeypatch.setattr(routes.db, "session", FakeSession())
    assert _post_bug(client).status_code == 200
    assert len(_no_real_owner_emails) == 1
    subject, rows, body = _no_real_owner_emails[0]
    assert "Wrong stadium name" in subject
    assert body == "The stadium loaded as the wrong ground"


def test_gibberish_bug_report_is_not_notified(client, monkeypatch, _no_real_owner_emails):
    monkeypatch.setattr(routes.db, "session", FakeSession())
    _post_bug(client, title="shjqlxvnxk", description="qsshemlgvshhfjmjqtmfvflfqfnsov")
    assert _no_real_owner_emails == []


def test_repeated_identical_reports_notify_once(client, monkeypatch, _no_real_owner_emails):
    monkeypatch.setattr(routes.db, "session", FakeSession())
    for _ in range(3):
        _post_bug(client, title="VP Sales",
                  description="I'm exploring options for an upcoming project.")
    assert len(_no_real_owner_emails) == 1


def test_screenshot_flag_is_included(client, monkeypatch, _no_real_owner_emails):
    import screenshot_storage
    monkeypatch.setattr(routes.db, "session", FakeSession())
    monkeypatch.setattr(screenshot_storage, "save_screenshot", lambda data, name: name)
    client.post("/bug-report",
                data={"title": "Broken page", "description": "It broke badly",
                      "screenshot": (io.BytesIO(b"img"), "s.png")},
                content_type="multipart/form-data",
                headers={"X-Requested-With": "XMLHttpRequest"})
    rows = dict(_no_real_owner_emails[0][1])
    assert rows["Screenshot"].startswith("Attached")


def test_prediction_feedback_notifies_owner(app_context, _no_real_owner_emails):
    import owner_notifications
    owner_notifications.notify_new_prediction_feedback(
        is_positive=False, reasons=["Prediction seems unrealistic"],
        feedback_text="Way too high", venue="Eden Gardens, Kolkata",
        match_format="mens_t20", predicted_score=231, contact_email=None, username="fan")
    subject, rows, body = _no_real_owner_emails[0]
    assert "thumbs down" in subject
    assert body == "Way too high"
