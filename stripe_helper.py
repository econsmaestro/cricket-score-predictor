"""Stripe integration helpers for Matchday Pro subscriptions.

Environment variables required (set in Replit Secrets):
    STRIPE_SECRET_KEY       sk_live_... or sk_test_...
    STRIPE_PUBLISHABLE_KEY  pk_live_... or pk_test_...
    STRIPE_WEBHOOK_SECRET   whsec_...
    STRIPE_PRICE_ID         price_... (SGD 3.99/month recurring price from Stripe dashboard)

Setup checklist:
1. Create a Stripe account at stripe.com with Singapore as country.
2. In Stripe Dashboard → Products → Add product "Matchday Pro".
3. Add a recurring price: SGD 3.99 / month.
4. Copy the Price ID (price_xxx) into the STRIPE_PRICE_ID secret.
5. In Stripe Dashboard → Developers → Webhooks → Add endpoint:
       https://your-replit-app.replit.app/stripe/webhook
   Select events: customer.subscription.created, customer.subscription.updated,
   customer.subscription.deleted, invoice.payment_succeeded, invoice.payment_failed
6. Copy the webhook signing secret (whsec_xxx) into STRIPE_WEBHOOK_SECRET.
7. Payouts: Stripe Dashboard → Settings → Payouts → Add SGD bank account.
"""

import os
import stripe

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")

PRICE_ID = os.environ.get("STRIPE_PRICE_ID", "")
PUBLISHABLE_KEY = os.environ.get("STRIPE_PUBLISHABLE_KEY", "")
WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")


def is_configured() -> bool:
    """Return True when all required Stripe env vars are present."""
    return all([stripe.api_key, PRICE_ID, WEBHOOK_SECRET])


def get_or_create_customer(user) -> str:
    """Return the Stripe customer ID for a user, creating one if needed.

    Args:
        user: SQLAlchemy User instance with .email, .display_name, .id fields.

    Returns:
        Stripe customer ID string (cus_xxx).
    """
    if user.stripe_customer_id:
        return user.stripe_customer_id

    customer = stripe.Customer.create(
        email=user.email or "",
        name=user.display_name,
        metadata={"replit_user_id": user.id},
        idempotency_key=f"cust-create-{user.id}",  # two simultaneous first requests get the same customer
    )

    from app import db
    user.stripe_customer_id = customer.id
    db.session.commit()

    return customer.id


# Subscription states that mean "this person already has (or is mid-way through getting) a plan".
LIVE_STATES = ("active", "trialing", "past_due", "incomplete")


class SubscriptionLookupError(Exception):
    """Stripe could not be asked whether the customer already subscribes. Callers must not create a new subscription."""


def _field(obj, key, default=None):
    try:
        return obj[key] if isinstance(obj, dict) else getattr(obj, key, default)
    except (KeyError, TypeError):
        return default


def find_existing_subscription(user):
    """Return the customer's live subscription from Stripe, or None.

    Stripe is the source of truth. The locally stored subscription id is only a shortcut (one fetch instead of a list), and a disagreement is resolved in Stripe's favour. If Stripe cannot be reached this raises SubscriptionLookupError: creating a plan without knowing is how duplicates happen.
    """
    if not user.stripe_customer_id:
        return None
    try:
        if user.stripe_subscription_id:
            try:
                local = stripe.Subscription.retrieve(user.stripe_subscription_id)
                if _field(local, "status") in LIVE_STATES and _field(local, "customer") == user.stripe_customer_id:
                    return local
            except stripe.error.InvalidRequestError:
                pass  # the stored id no longer exists in Stripe; fall through to the full list
        subs = stripe.Subscription.list(customer=user.stripe_customer_id, status="all", limit=100)
        live = [x for x in subs.auto_paging_iter() if _field(x, "status") in LIVE_STATES]
    except stripe.error.StripeError as e:
        raise SubscriptionLookupError(str(e)) from e
    if not live:
        return None
    live.sort(key=lambda x: _field(x, "created", 0))
    return live[0]  # the oldest is the one to keep


def _invoice_payment_intent_statuses(invoice):
    """Statuses of the PaymentIntents behind an invoice, for either shape of Stripe API.

    Older API versions put `payment_intent` directly on the invoice. Newer ones (2025 onward, including your 2026-08-26 webhook version) removed it: the invoice has no such field and its payments are listed through the InvoicePayment API instead (each has payment.type == "payment_intent" and payment.payment_intent).
    """
    pi = _field(invoice, "payment_intent")
    if pi:
        pi = stripe.PaymentIntent.retrieve(pi) if isinstance(pi, str) else pi
        return [_field(pi, "status")]
    payments = stripe.InvoicePayment.list(invoice=_field(invoice, "id"), expand=["data.payment.payment_intent"])
    statuses = []
    for item in _field(payments, "data") or []:
        payment = _field(item, "payment") or {}
        if _field(payment, "type") != "payment_intent":
            continue
        pi = _field(payment, "payment_intent")
        pi = stripe.PaymentIntent.retrieve(pi) if isinstance(pi, str) else pi
        statuses.append(_field(pi, "status"))
    return statuses


def payment_is_processing(subscription_or_invoice) -> bool:
    """True while a renewal payment is in flight (for example the ~26 hour pre-debit window of India e-mandates).

    "processing" is pending, not failed: nobody should be asked to pay again and Pro must not be removed. If the state can't be determined this returns False, so the normal failed-payment flow applies.
    """
    try:
        if _field(subscription_or_invoice, "object") == "invoice":
            invoice = subscription_or_invoice
        else:
            sub = stripe.Subscription.retrieve(_field(subscription_or_invoice, "id"), expand=["latest_invoice"])
            invoice = _field(sub, "latest_invoice")
        return "processing" in _invoice_payment_intent_statuses(invoice)
    except Exception:
        return False


def create_checkout_session(user, success_url: str, cancel_url: str) -> stripe.checkout.Session:
    """Create a Stripe Checkout session for the Matchday Pro monthly plan.

    The caller is expected to have ruled out an existing subscription (find_existing_subscription). The idempotency key makes double-clicks, retries and refreshes return the same Checkout Session instead of a new one.

    Args:
        user: Authenticated User model instance.
        success_url: URL to redirect after successful payment (include ?session_id={CHECKOUT_SESSION_ID}).
        cancel_url: URL to redirect when user cancels.

    Returns:
        stripe.checkout.Session object — use .url to redirect the user.
    """
    customer_id = get_or_create_customer(user)

    def create(key):
        return stripe.checkout.Session.create(
            customer=customer_id,
            payment_method_types=["card"],
            line_items=[{"price": PRICE_ID, "quantity": 1}],
            mode="subscription",
            success_url=success_url,
            cancel_url=cancel_url,
            metadata={"replit_user_id": user.id},
            subscription_data={
                "metadata": {"replit_user_id": user.id},
                "trial_period_days": 7,   # 7-day free trial to reduce friction
            },
            allow_promotion_codes=True,
            idempotency_key=key,
        )

    key = f"sub-create-{user.id}-{PRICE_ID}"
    session = create(key)
    if _field(session, "status") != "open":
        # The key replays its first answer for 24h. A finished or expired session is useless, so start a fresh one (the caller already confirmed there is no live subscription).
        session = create(f"{key}-after-{_field(session, 'id')}")
    return session


def create_portal_session(customer_id: str, return_url: str) -> stripe.billing_portal.Session:
    """Create a Stripe Customer Portal session so users can manage/cancel.

    Args:
        customer_id: Stripe cus_xxx ID.
        return_url: URL to redirect after the portal session.

    Returns:
        stripe.billing_portal.Session — use .url to redirect.
    """
    return stripe.billing_portal.Session.create(
        customer=customer_id,
        return_url=return_url,
    )


def handle_webhook(payload: bytes, sig_header: str):
    """Verify and parse a Stripe webhook payload.

    Args:
        payload: Raw request body bytes (must not be parsed first).
        sig_header: Value of the Stripe-Signature HTTP header.

    Returns:
        stripe.Event on success.

    Raises:
        stripe.error.SignatureVerificationError on bad signature.
        ValueError on missing webhook secret.
    """
    if not WEBHOOK_SECRET:
        raise ValueError("STRIPE_WEBHOOK_SECRET not configured")

    return stripe.Webhook.construct_event(payload, sig_header, WEBHOOK_SECRET)


def subscription_period_end(subscription):
    """Current period end as a Unix time, whichever Stripe API version produced the object.

    Older API versions put it on the subscription; newer ones (2025 onward) only on each subscription item. Works on Stripe objects and plain dicts."""
    def get(obj, key, default=None):
        try:
            return obj[key] if isinstance(obj, dict) else getattr(obj, key, default)
        except (KeyError, TypeError):
            return default
    end = get(subscription, "current_period_end")
    if end:
        return end
    items = get(get(subscription, "items") or {}, "data") or []
    ends = [get(i, "current_period_end") for i in items if get(i, "current_period_end")]
    return max(ends) if ends else None


def subscription_from_event_object(obj):
    """A minimal subscription-like record built from the webhook's own payload, used if fetching the live subscription from Stripe fails."""
    from types import SimpleNamespace
    return SimpleNamespace(id=obj["id"], status=obj.get("status"), current_period_end=subscription_period_end(obj))


def sync_subscription_to_user(user, subscription):
    """Update User model fields from a Stripe Subscription object (or the minimal record above).

    Call this from the webhook handler whenever a subscription event arrives.

    Args:
        user: SQLAlchemy User instance.
        subscription: stripe.Subscription object.
    """
    from app import db
    from datetime import datetime, timezone

    status = _field(subscription, "status")
    user.stripe_subscription_id = _field(subscription, "id")
    user.subscription_status = status
    user.is_pro = status in ("active", "trialing")

    period_end = subscription_period_end(subscription)
    if period_end:
        user.subscription_period_end = datetime.fromtimestamp(period_end, tz=timezone.utc).replace(tzinfo=None)

    db.session.commit()
