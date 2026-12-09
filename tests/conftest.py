import pytest
from app import app
import routes  # noqa: F401


@pytest.fixture(autouse=True)
def _no_real_owner_emails(monkeypatch):
    """Tests must never email the site owner for real."""
    import owner_notifications
    sent = []
    monkeypatch.setattr(owner_notifications, "_dispatch",
                        lambda subject, rows, body: sent.append((subject, rows, body)))
    owner_notifications._recent.clear()
    return sent


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def app_context():
    with app.app_context():
        yield app


@pytest.fixture(autouse=True)
def _bug_form_token_valid_by_default(monkeypatch):
    """Existing form tests post directly; treat their (absent) token as valid and old enough. Tests of the protection itself restore the real check."""
    import form_protection
    monkeypatch.setattr(form_protection, "token_age", lambda token, secret: 10.0)
    form_protection._hits.clear()
    form_protection._owner_sent.clear()
