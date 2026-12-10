"""Stripe webhook: verified events sync Pro status, a failed live lookup falls back to the event payload, and real failures return a diagnosable 500."""
import hashlib
import hmac
import json
import time

import pytest
import stripe

import stripe_helper
from app import app, db
from models import User

SECRET = "whsec_test_secret"


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setattr(stripe_helper, "WEBHOOK_SECRET", SECRET)


@pytest.fixture
def user():
    with app.app_context():
        User.query.filter_by(id="wh-user").delete()
        u = User(id="wh-user", email="wh-user@example.test", stripe_customer_id="cus_wh", is_pro=False)
        db.session.add(u)
        db.session.commit()
    yield "wh-user"
    with app.app_context():
        User.query.filter_by(id="wh-user").delete()
        db.session.commit()


def send(client, event):
    payload = json.dumps(event).encode()
    ts = int(time.time())
    sig = hmac.new(SECRET.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return client.post("/stripe/webhook", data=payload, headers={"Stripe-Signature": f"t={ts},v1={sig}", "Content-Type": "application/json"})


def sub_event(kind="customer.subscription.updated", status="active", period_end=2_000_000_000, nested=False):
    obj = {"id": "sub_1", "object": "subscription", "customer": "cus_wh", "status": status}
    if nested:  # newer API versions: period end only on the items
        obj["items"] = {"data": [{"current_period_end": period_end}]}
    else:
        obj["current_period_end"] = period_end
    return {"id": "evt_1", "object": "event", "type": kind, "data": {"object": obj}}


def stored(uid="wh-user"):
    with app.app_context():
        u = db.session.get(User, uid)
        return u.is_pro, u.subscription_status, u.stripe_subscription_id, u.subscription_period_end


def test_bad_signature_is_rejected(client):
    assert client.post("/stripe/webhook", data=b"{}", headers={"Stripe-Signature": "t=1,v1=nope"}).status_code == 400


def test_unhandled_event_types_are_acknowledged(client):
    assert send(client, {"id": "evt_2", "object": "event", "type": "charge.succeeded", "data": {"object": {"id": "ch_1"}}}).status_code == 200


def test_unknown_customer_is_acknowledged(client, monkeypatch):
    ev = sub_event(); ev["data"]["object"]["customer"] = "cus_nobody"
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(lambda sid: pytest.fail("no lookup without a user")))
    assert send(client, ev).status_code == 200


@pytest.mark.parametrize("nested", [False, True])
def test_live_lookup_failure_falls_back_to_the_payload(client, user, monkeypatch, nested):
    def boom(sid):
        raise stripe.error.PermissionError("restricted key cannot read subscriptions")
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(boom))
    r = send(client, sub_event(nested=nested))
    assert r.status_code == 200
    pro, status, sub_id, end = stored()
    assert pro and status == "active" and sub_id == "sub_1" and end is not None and end.year == 2033


def test_live_lookup_success_is_used(client, user, monkeypatch):
    live = stripe.Subscription.construct_from({"id": "sub_1", "status": "trialing", "current_period_end": 1_900_000_000}, "key")
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(lambda sid: live))
    assert send(client, sub_event(status="canceled")).status_code == 200  # event says canceled, live state says trialing: live wins
    assert stored()[:2] == (True, "trialing")


def test_cancellation_removes_pro(client, user, monkeypatch):
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(lambda sid: (_ for _ in ()).throw(stripe.error.APIConnectionError("down"))))
    send(client, sub_event(status="active"))
    assert send(client, sub_event(kind="customer.subscription.deleted", status="canceled")).status_code == 200
    assert stored()[:2] == (False, "canceled")


def test_payment_failed_and_succeeded(client, user):
    inv = {"id": "evt_3", "object": "event", "type": "invoice.payment_failed", "data": {"object": {"customer": "cus_wh"}}}
    assert send(client, inv).status_code == 200 and stored()[:2] == (False, "past_due")
    inv["type"] = "invoice.payment_succeeded"
    assert send(client, inv).status_code == 200 and stored()[0] is True


def test_processing_failure_returns_a_diagnosable_500(client, user, monkeypatch):
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(lambda sid: stripe.Subscription.construct_from({"id": "sub_1", "status": "active"}, "key")))
    def broken(u, s):
        raise RuntimeError("database exploded")
    import stripe_helper as sh
    monkeypatch.setattr(sh, "sync_subscription_to_user", broken)
    r = send(client, sub_event())
    body = r.get_json()
    assert r.status_code == 500 and body["exception"] == "RuntimeError" and "exploded" in body["detail"] and body["event_type"] == "customer.subscription.updated"
