"""The old replit.app address redirects page views to the custom domain, but never the Stripe webhook or any POST (senders do not follow a redirect)."""
OLD = "https://cricket-score-predictor-1.replit.app"


def test_page_views_on_the_old_domain_still_redirect(client):
    r = client.get("/pricing", base_url=OLD)
    assert r.status_code == 301 and r.headers["Location"].startswith("https://cricket-score-predictor.com/pricing")
    assert client.head("/", base_url=OLD).status_code == 301


def test_stripe_webhook_is_not_redirected(client):
    r = client.post("/stripe/webhook", base_url=OLD, data=b"{}", headers={"Stripe-Signature": "t=1,v1=bad"})
    assert r.status_code != 301 and "Location" not in r.headers  # reaches the handler (which rejects the bad signature with 400)
    assert r.status_code == 400


def test_other_posts_on_the_old_domain_are_not_redirected(client):
    r = client.post("/bug-report", base_url=OLD, data={"title": "x", "description": "y"}, headers={"X-Requested-With": "XMLHttpRequest"})
    assert r.status_code != 301


def test_custom_domain_is_untouched(client):
    assert client.get("/pricing", base_url="https://cricket-score-predictor.com").status_code == 200
