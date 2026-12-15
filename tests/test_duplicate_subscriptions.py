"""Checkout must never create a second Matchday Pro subscription for the same person.

Stripe is replaced by an in-memory fake that honours idempotency keys, so these tests show what the app asks Stripe to do. They don't prove how live Stripe behaves."""
import itertools
import threading
import time
from types import SimpleNamespace

import pytest
import stripe

import stripe_helper
from app import app, db
from models import User

CUS = "cus_dup"


class FakeStripe:
    def __init__(self):
        self.sessions, self.subs, self.keys = [], {}, {}
        self.ids = itertools.count(1)
        self.fail_list = False
        self.processing = False
        self.delay = 0

    def customer_create(self, **kw):
        return self.keys.setdefault(kw["idempotency_key"], SimpleNamespace(id=CUS))

    def session_create(self, **kw):
        time.sleep(self.delay)
        key = kw["idempotency_key"]
        if key not in self.keys:
            n = next(self.ids)
            s = SimpleNamespace(id=f"cs_{n}", url=f"https://checkout.test/{n}", status="open")
            self.keys[key] = s
            self.sessions.append(s)
        return self.keys[key]

    def complete(self, status="trialing", customer=CUS):
        n = next(self.ids)
        sub = {"id": f"sub_{n}", "status": status, "customer": customer, "created": n, "object": "subscription"}
        self.subs[sub["id"]] = sub
        return sub

    def sub_retrieve(self, sid, **kw):
        if sid not in self.subs:
            raise stripe.error.InvalidRequestError("no such subscription", "id")
        return dict(self.subs[sid], latest_invoice={"object": "invoice", "id": "in_latest", "payment_intent": {"status": "processing" if self.processing else "succeeded"}})

    def sub_list(self, **kw):
        if self.fail_list:
            raise stripe.error.APIConnectionError("down")
        return SimpleNamespace(auto_paging_iter=lambda: iter(list(self.subs.values())))


@pytest.fixture
def fake(monkeypatch):
    f = FakeStripe()
    monkeypatch.setattr(stripe_helper, "PRICE_ID", "price_test")
    monkeypatch.setattr(stripe_helper, "WEBHOOK_SECRET", "whsec_test_secret")
    stripe_helper.stripe.api_key = "sk_test_x"
    monkeypatch.setattr(stripe.Customer, "create", staticmethod(f.customer_create))
    monkeypatch.setattr(stripe.checkout.Session, "create", staticmethod(f.session_create))
    monkeypatch.setattr(stripe.Subscription, "retrieve", staticmethod(f.sub_retrieve))
    monkeypatch.setattr(stripe.Subscription, "list", staticmethod(f.sub_list))
    monkeypatch.setattr(stripe.PaymentIntent, "retrieve", staticmethod(lambda i: SimpleNamespace(status="processing")), raising=False)
    return f


@pytest.fixture
def user():
    def wipe():
        with app.app_context():
            db.session.execute(db.text("DELETE FROM conversion_events WHERE user_id = 'dup-user'"))
            User.query.filter_by(id="dup-user").delete()
            db.session.commit()
    wipe()
    with app.app_context():
        db.session.add(User(id="dup-user", email="dup@example.test", is_pro=False))
        db.session.commit()
    yield "dup-user"
    wipe()


def client_for(user_id):
    c = app.test_client()
    with c.session_transaction() as s:
        s["_user_id"] = user_id
    return c


def stored(user_id):
    with app.app_context():
        u = db.session.get(User, user_id)
        return u.stripe_customer_id, u.stripe_subscription_id, u.subscription_status, u.is_pro


def test_double_click_creates_one_checkout_session(fake, user):
    c = client_for(user)
    r1, r2 = c.post("/subscribe"), c.post("/subscribe")
    assert r1.status_code == r2.status_code == 303
    assert r1.headers["Location"] == r2.headers["Location"]
    assert len(fake.sessions) == 1
    assert stored(user)[0] == CUS


def test_simultaneous_requests_create_one_checkout_session(fake, user):
    fake.delay = 0.3
    results = []
    def go():
        results.append(client_for(user).post("/subscribe").headers["Location"])
    threads = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert len(fake.sessions) == 1 and len(set(results)) == 1


@pytest.mark.parametrize("status", ["active", "trialing", "past_due", "incomplete"])
def test_existing_subscription_blocks_a_new_one(fake, user, status):
    sub = fake.complete(status)
    with app.app_context():
        db.session.get(User, user).stripe_customer_id = CUS
        db.session.commit()
    r = client_for(user).post("/subscribe", follow_redirects=False)
    assert r.status_code == 302 and r.headers["Location"].endswith("/pricing")
    assert fake.sessions == []
    assert stored(user)[1] == sub["id"]  # Stripe's record was saved locally


def test_canceled_subscription_allows_resubscribing(fake, user):
    fake.complete("canceled")
    with app.app_context():
        db.session.get(User, user).stripe_customer_id = CUS
        db.session.commit()
    assert client_for(user).post("/subscribe").status_code == 303
    assert len(fake.sessions) == 1


def test_stripe_wins_when_local_record_is_wrong(fake, user):
    live = fake.complete("active")
    with app.app_context():
        u = db.session.get(User, user)
        u.stripe_customer_id, u.stripe_subscription_id, u.subscription_status = CUS, "sub_gone", "canceled"
        db.session.commit()
    client_for(user).post("/subscribe")
    assert fake.sessions == []
    assert stored(user)[1:3] == (live["id"], "active")


def test_unreachable_stripe_never_creates_a_subscription(fake, user):
    with app.app_context():
        db.session.get(User, user).stripe_customer_id = CUS
        db.session.commit()
    fake.fail_list = True
    r = client_for(user).post("/subscribe")
    assert r.status_code == 302 and fake.sessions == []


def test_finished_checkout_session_is_not_reused_after_cancelling(fake, user):
    c = client_for(user)
    first = c.post("/subscribe").headers["Location"]
    fake.sessions[0].status = "complete"   # paid, then cancelled later
    again = c.post("/subscribe").headers["Location"]
    assert again != first and len(fake.sessions) == 2


def test_subscribe_page_has_loading_state_and_double_submit_guard():
    html = open("templates/pricing.html").read()
    assert "b.disabled=true" in html and "Starting checkout" in html


# --- webhook: e-mandate "processing" is pending, not failed; duplicate cleanup keeps Pro ---

def hook(event):
    from tests.test_stripe_webhook import send
    return send(app.test_client(), event)


@pytest.fixture
def pro_user(fake, user):
    with app.app_context():
        u = db.session.get(User, user)
        u.stripe_customer_id, u.stripe_subscription_id, u.subscription_status, u.is_pro = CUS, "sub_keep", "active", True
        db.session.commit()
    return user


def test_processing_payment_is_not_treated_as_failed(fake, pro_user):
    fake.processing = True
    r = hook({"id": "evt_1", "type": "invoice.payment_failed", "data": {"object": {"object": "invoice", "id": "in_1", "customer": CUS, "payment_intent": "pi_1"}}})
    assert r.status_code == 200 and stored(pro_user)[2:] == ("active", True)


def test_genuinely_failed_payment_still_removes_pro(fake, pro_user, monkeypatch):
    monkeypatch.setattr(stripe.PaymentIntent, "retrieve", staticmethod(lambda i: SimpleNamespace(status="requires_payment_method")))
    r = hook({"id": "evt_2", "type": "invoice.payment_failed", "data": {"object": {"object": "invoice", "id": "in_2", "customer": CUS, "payment_intent": "pi_2"}}})
    assert r.status_code == 200 and stored(pro_user)[2:] == ("past_due", False)


def test_cancelling_a_duplicate_does_not_remove_pro(fake, pro_user):
    r = hook({"id": "evt_3", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_duplicate", "customer": CUS, "status": "canceled"}}})
    assert r.status_code == 200 and stored(pro_user)[1:] == ("sub_keep", "active", True)


# --- newer API shape: the invoice has no payment_intent field; payments come from the InvoicePayment API (documented shape, not captured from your account) ---

NEW_INVOICE = {"object": "invoice", "id": "in_1", "customer": CUS, "status": "open", "parent": {"type": "subscription_details"}}  # no "payment_intent" key


def invoice_payments(status):
    return SimpleNamespace(data=[{"object": "invoice_payment", "invoice": "in_1", "status": "open",
                                  "payment": {"type": "payment_intent", "payment_intent": {"id": "pi_1", "status": status}}}])


@pytest.mark.parametrize("status,expected", [("processing", True), ("requires_payment_method", False), ("succeeded", False)])
def test_processing_detected_on_new_api_invoice_without_payment_intent(monkeypatch, status, expected):
    monkeypatch.setattr(stripe.InvoicePayment, "list", staticmethod(lambda **kw: invoice_payments(status)))
    assert stripe_helper.payment_is_processing(NEW_INVOICE) is expected


def test_processing_detected_when_only_a_payment_intent_id_is_listed(monkeypatch):
    payments = SimpleNamespace(data=[{"payment": {"type": "payment_intent", "payment_intent": "pi_9"}}])
    monkeypatch.setattr(stripe.InvoicePayment, "list", staticmethod(lambda **kw: payments))
    monkeypatch.setattr(stripe.PaymentIntent, "retrieve", staticmethod(lambda i: SimpleNamespace(status="processing")))
    assert stripe_helper.payment_is_processing(NEW_INVOICE) is True


def test_unreadable_payment_state_is_not_treated_as_processing(monkeypatch):
    def boom(**kw):
        raise stripe.error.APIConnectionError("down")
    monkeypatch.setattr(stripe.InvoicePayment, "list", staticmethod(boom))
    assert stripe_helper.payment_is_processing(NEW_INVOICE) is False


def test_new_api_failed_event_keeps_pro_while_processing(fake, pro_user, monkeypatch):
    monkeypatch.setattr(stripe.InvoicePayment, "list", staticmethod(lambda **kw: invoice_payments("processing")))
    r = hook({"id": "evt_4", "type": "invoice.payment_failed", "data": {"object": NEW_INVOICE}})
    assert r.status_code == 200 and stored(pro_user)[2:] == ("active", True)
