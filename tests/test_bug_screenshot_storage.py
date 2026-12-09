"""Bug-report screenshots go to App Storage, not the server's local disk."""
import io
import os

import routes
import screenshot_storage
from tests.test_feedback_email_validation import FakeSession


def _post_report(client, filename="shot.png", data=b"\x89PNG fake image"):
    return client.post(
        "/bug-report",
        data={"title": "Broken page", "description": "It broke",
              "screenshot": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )


def test_screenshot_is_uploaded_to_app_storage(client, monkeypatch, tmp_path):
    db = FakeSession()
    monkeypatch.setattr(routes.db, "session", db)
    uploaded = {}
    monkeypatch.setattr(screenshot_storage, "save_screenshot",
                        lambda data, name: uploaded.setdefault(name, data))
    local_dir = os.path.join(routes.app.root_path, "static", "uploads")
    before = set(os.listdir(local_dir)) if os.path.isdir(local_dir) else set()

    response = _post_report(client)

    assert response.status_code == 200
    report = next(iter(db.rows.values()))
    assert report.screenshot_filename in uploaded
    assert uploaded[report.screenshot_filename] == b"\x89PNG fake image"
    after = set(os.listdir(local_dir)) if os.path.isdir(local_dir) else set()
    assert after == before  # nothing written to local disk


def test_report_is_still_saved_when_storage_fails(client, monkeypatch):
    db = FakeSession()
    monkeypatch.setattr(routes.db, "session", db)

    def boom(data, name):
        raise RuntimeError("storage down")

    monkeypatch.setattr(screenshot_storage, "save_screenshot", boom)
    response = _post_report(client)

    assert response.status_code == 200
    report = next(iter(db.rows.values()))
    assert report.title == "Broken page"
    assert report.screenshot_filename is None


def test_non_image_files_are_not_uploaded(client, monkeypatch):
    db = FakeSession()
    monkeypatch.setattr(routes.db, "session", db)
    calls = []
    monkeypatch.setattr(screenshot_storage, "save_screenshot",
                        lambda data, name: calls.append(name))
    _post_report(client, filename="notes.exe")
    assert calls == []
    assert next(iter(db.rows.values())).screenshot_filename is None


def test_object_name_uses_private_directory(monkeypatch):
    monkeypatch.setenv("PRIVATE_OBJECT_DIR", "/replit-objstore-abc/.private")
    assert (screenshot_storage.screenshot_object_name("a1b2.png")
            == ".private/bug-screenshots/a1b2.png")
