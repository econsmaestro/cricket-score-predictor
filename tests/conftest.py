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
