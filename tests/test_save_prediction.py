"""Pro users can save a prediction from the results page; double-clicks never save twice; non-Pro users get an upgrade link."""
import pytest

from app import app, db
from models import SavedPrediction, User

UID = "save-pred-user"


def wipe():
    with app.app_context():
        db.session.execute(db.text("DELETE FROM saved_predictions WHERE user_id = :u"), {"u": UID})
        db.session.execute(db.text("DELETE FROM conversion_events WHERE user_id = :u"), {"u": UID})
        User.query.filter_by(id=UID).delete()
        db.session.commit()


@pytest.fixture
def pro_client():
    wipe()
    with app.app_context():
        db.session.add(User(id=UID, email="save-pred@example.test", is_pro=True))
        db.session.commit()
    c = app.test_client()
    with c.session_transaction() as s:
        s["_user_id"] = UID
    yield c
    wipe()


def payload(**kw):
    return {"venue": "Wankhede Stadium", "match_format": "t20", "predicted_score": 187, "snapshot": {"predicted_wickets": "6"}, **kw}


def count():
    with app.app_context():
        return SavedPrediction.query.filter_by(user_id=UID).count()


def test_save_creates_a_record(pro_client):
    r = pro_client.post("/pro/predictions/save", json=payload())
    assert r.status_code == 200 and r.get_json()["ok"] and count() == 1


def test_double_click_saves_once(pro_client):
    a = pro_client.post("/pro/predictions/save", json=payload()).get_json()
    b = pro_client.post("/pro/predictions/save", json=payload()).get_json()
    assert a["id"] == b["id"] and b.get("duplicate") and count() == 1


def test_different_predictions_are_saved_separately(pro_client):
    pro_client.post("/pro/predictions/save", json=payload())
    pro_client.post("/pro/predictions/save", json=payload(predicted_score=150))
    assert count() == 2


def test_saved_prediction_appears_in_history(pro_client):
    pro_client.post("/pro/predictions/save", json=payload())
    assert b"Wankhede Stadium" in pro_client.get("/pro/predictions").data


def test_signed_out_user_cannot_save():
    r = app.test_client().post("/pro/predictions/save", json=payload())
    assert r.status_code == 302


def test_results_template_has_save_button_and_guards():
    html = open("templates/results.html").read()
    assert 'id="savePredictionBtn"' in html and "/pro/predictions/save" in html
    assert "btn.disabled = true" in html and "has_pro" in html and "url_for('pricing')" in html
