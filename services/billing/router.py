"""Billing router: Stripe checkout for API key credit packs."""

import logging

import stripe
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from core.config import settings, credits_for_price
from core.api_keys import provision_key, provision_trial_key, provision_instant_trial, get_key_info, init_api_keys_table, TRIAL_CREDITS

logger = logging.getLogger("fleet.billing")

router = APIRouter(prefix="/billing", tags=["billing"])

PLANS = {
    "starter": {"name": "Starter", "credits": 1_000, "price_cents": 500, "per_call": "$0.005"},
    "growth": {"name": "Growth", "credits": 10_000, "price_cents": 4_000, "per_call": "$0.004"},
    "scale": {"name": "Scale", "credits": 100_000, "price_cents": 30_000, "per_call": "$0.003"},
}

BASE_URL = "https://pdg.neprovenance.com"


@router.on_event("startup")
async def _startup():
    init_api_keys_table()


def _multi_credit_note(app) -> str:
    """'/compliance/screen 3, /workflow/vendor-check 6, ...' from the live routes and price table."""
    import re
    from core.config import get_pricing
    from core.x402_middleware import _get_service_and_endpoint, FREE_PATHS
    items = {}
    for path in app.openapi().get("paths", {}):
        if path in FREE_PATHS:
            continue
        se = _get_service_and_endpoint(re.sub(r"\{[^}]+\}", "x", path))
        if se:
            c = credits_for_price(get_pricing(*se))
            if c > 1:
                items[path] = c
    return ", ".join(f"{p} {c}" for p, c in sorted(items.items(), key=lambda x: (x[1], x[0])))


@router.get("/plans", response_class=HTMLResponse)
async def plans_page(request: Request):
    """Credit pack pricing page."""
    plan_cards = ""
    for plan_id, p in PLANS.items():
        price_display = f"${p['price_cents'] / 100:.0f}"
        plan_cards += f"""
        <div class="plan{'  popular' if plan_id == 'growth' else ''}">
          {'<div class="pop-badge">Most Popular</div>' if plan_id == 'growth' else ''}
          <h3>{p['name']}</h3>
          <div class="plan-price">{price_display}</div>
          <div class="plan-credits">{p['credits']:,} credits</div>
          <div class="plan-per">{p['per_call']} per credit</div>
          <form method="POST" action="/billing/checkout">
            <input type="hidden" name="plan" value="{plan_id}">
            <input type="email" name="email" placeholder="your@email.com" required class="email-input">
            <button type="submit" class="buy-btn">Buy Now</button>
          </form>
        </div>"""

    return HTMLResponse(content=f"""\
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>API Credits — Provenance Data Grid</title>
<meta name="description" content="Prepaid API credit packs for Provenance Data Grid compliance and entity data endpoints."><link rel="canonical" href="https://pdg.neprovenance.com/billing/plans">
<link rel="icon" href="/static/favicon.ico">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Plus+Jakarta+Sans:wght@600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
  :root {{ --navy: #0b1344; --terracotta: #9b3024; --body: #374050; --warm-gray: #f5f5f0; --white: #fff; --border: #e8e8e4; }}
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family:'Inter',system-ui,sans-serif; background:var(--white); color:var(--body); }}
  .w {{ max-width:900px; margin:0 auto; padding:0 21px; }}
  h1 {{ font-family:'Plus Jakarta Sans',system-ui,sans-serif; color:var(--navy); font-size:2rem; margin:48px 0 8px; }}
  .sub {{ color:#6c718e; margin-bottom:36px; line-height:1.6; }}
  .plans {{ display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:48px; }}
  @media(max-width:700px) {{ .plans {{ grid-template-columns:1fr; }} }}
  .plan {{ background:var(--warm-gray); border:1.5px solid var(--border); border-radius:12px; padding:28px 24px; text-align:center; position:relative; }}
  .plan.popular {{ border-color:var(--navy); background:var(--white); box-shadow:0 4px 20px rgba(11,19,68,0.12); }}
  .pop-badge {{ position:absolute; top:-11px; left:50%; transform:translateX(-50%); background:var(--navy); color:#fff; font-size:11px; font-weight:700; padding:3px 12px; border-radius:20px; text-transform:uppercase; letter-spacing:0.05em; }}
  .plan h3 {{ font-family:'Plus Jakarta Sans'; font-size:18px; font-weight:700; color:var(--navy); margin-bottom:8px; }}
  .plan-price {{ font-family:'Plus Jakarta Sans'; font-size:2.25rem; font-weight:800; color:var(--navy); line-height:1; margin-bottom:4px; }}
  .plan-credits {{ font-size:14px; color:#6c718e; margin-bottom:4px; }}
  .plan-per {{ font-family:'JetBrains Mono'; font-size:12px; color:#9b3024; margin-bottom:20px; }}
  .email-input {{ width:100%; padding:10px 12px; border:1.5px solid var(--border); border-radius:8px; font-size:14px; margin-bottom:10px; font-family:inherit; }}
  .email-input:focus {{ outline:none; border-color:var(--navy); }}
  .buy-btn {{ width:100%; padding:12px; background:linear-gradient(180deg,#a8432c 0%,#8a3220 100%); color:#fff; border:none; border-radius:8px; font-size:14px; font-weight:700; cursor:pointer; font-family:inherit; letter-spacing:0.02em; }}
  .buy-btn:hover {{ opacity:0.9; }}
  .info {{ background:var(--warm-gray); border-radius:12px; padding:28px; margin-bottom:48px; }}
  .info h2 {{ font-family:'Plus Jakarta Sans'; font-size:18px; color:var(--navy); margin-bottom:12px; }}
  .info p {{ line-height:1.65; margin-bottom:8px; font-size:14px; }}
  .info code {{ background:rgba(11,19,68,0.06); padding:2px 6px; border-radius:4px; font-size:13px; }}
  a {{ color:var(--terracotta); }}
  footer {{ padding:24px 0; font-size:13px; color:#9da0b4; border-top:1px solid var(--border); }}
</style>
</head><body>
<div class="w">
  <h1>API Credit Packs</h1>
  <p class="sub">Purchase credits to access all endpoints via API key. No crypto wallet needed.<br>
  Most calls use 1 credit. Some calls use more credits: {_multi_credit_note(request.app)}; every endpoint's cost is on the <a href="/endpoints">endpoints page</a>. Credits never expire.</p>

  <div id="trial-section" style="background:rgba(45,122,79,0.06);border:1.5px solid rgba(45,122,79,0.3);border-radius:12px;padding:28px 24px;margin-bottom:32px;text-align:center">
    <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.12em;color:#2d7a4f;margin-bottom:4px">Free Trial</div>
    <h2 style="font-family:'Plus Jakarta Sans';font-size:1.5rem;color:var(--navy);margin-bottom:4px">{TRIAL_CREDITS} free credits</h2>
    <p style="color:#6c718e;font-size:14px;margin-bottom:16px">No card required. One trial per email. Get your API key instantly.</p>
    <div id="trial-form">
      <div style="display:flex;gap:8px;max-width:420px;margin:0 auto">
        <input id="trial-email" type="email" placeholder="you@example.com" required class="email-input" style="margin-bottom:0;flex:1">
        <button onclick="getTrial()" class="buy-btn" style="width:auto;padding:12px 24px;background:#2d7a4f;white-space:nowrap">Get Free Key</button>
      </div>
    </div>
    <div id="trial-result" style="display:none;margin-top:16px"></div>
  </div>
  <script>
  async function getTrial() {{
    const email = document.getElementById('trial-email').value;
    if (!email) return;
    const btn = document.querySelector('#trial-form button');
    btn.disabled = true; btn.textContent = 'Creating...';
    try {{
      const r = await fetch('/billing/trial', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{email}})
      }});
      const d = await r.json();
      const res = document.getElementById('trial-result');
      if (r.ok) {{
        document.getElementById('trial-form').style.display = 'none';
        res.style.display = 'block';
        res.innerHTML = '<div style="background:#0f1117;border-radius:10px;padding:20px;text-align:left;max-width:520px;margin:0 auto">'
          + '<div style="font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:8px">Your API Key</div>'
          + '<div style="font-family:JetBrains Mono;font-size:14px;color:#22c55e;word-break:break-all;user-select:all">' + d.api_key + '</div></div>'
          + '<p style="color:#92400e;font-size:13px;margin-top:12px">Save this key now — it cannot be shown again.</p>'
          + '<p style="color:#6c718e;font-size:13px;margin-top:8px">Usage: <code style="background:rgba(11,19,68,0.06);padding:2px 6px;border-radius:4px;font-size:12px">curl -H &quot;X-API-Key: ' + d.api_key + '&quot; https://pdg.neprovenance.com/price/crypto/btc</code></p>';
      }} else {{
        res.style.display = 'block';
        res.innerHTML = '<p style="color:#92400e;font-size:13px">' + d.error + '</p>';
        btn.disabled = false; btn.textContent = 'Get Free Key';
      }}
    }} catch(e) {{
      btn.disabled = false; btn.textContent = 'Get Free Key';
    }}
  }}
  </script>

  <div class="plans">{plan_cards}</div>

  <div class="info">
    <h2>How it works</h2>
    <p>1. Choose a plan and enter your email.</p>
    <p>2. Complete payment via Stripe (card, Apple Pay, Google Pay).</p>
    <p>3. Receive your API key instantly on the confirmation page.</p>
    <p>4. Include your key in requests: <code>X-API-Key: pdg_your_key_here</code></p>
    <p>5. Each call deducts its credit cost (shown in the X-Credits-Charged header). Check your balance anytime at <code>/billing/balance</code>.</p>
    <p style="margin-top:16px;color:#6c718e">Already have an x402-compatible wallet? You can also pay per call on-chain — no API key needed.
    <a href="/docs">See API docs</a>.</p>
  </div>
</div>
<footer><div class="w">Provenance Data Grid &middot; New England Provenance LLC</div></footer>
</body></html>""")


@router.post("/trial/instant")
async def create_instant_trial(request: Request):
    """Get an API key instantly. No email, no signup, no body needed. One per IP per 24h."""
    # Prefer Cloudflare/proxy headers for real client IP
    client_ip = (
        request.headers.get("cf-connecting-ip")
        or (request.headers.get("x-forwarded-for", "").split(",")[0].strip())
        or (request.client.host if request.client else "unknown")
    )

    key, err = provision_instant_trial(client_ip)
    if err:
        status = 429 if "already" in err or "Too many" in err else 500
        return JSONResponse(status_code=status, content={
            "error": err,
            "alternatives": {
                "email_trial": "POST /billing/trial with {\"email\": \"you@example.com\"} for another 100-credit key",
                "buy_credits": "https://pdg.neprovenance.com/billing/plans",
            },
        })

    return {
        "api_key": key,
        "credits": TRIAL_CREDITS,
        "usage": {
            "header": "X-API-Key",
            "example": f'curl -H "X-API-Key: {key}" https://pdg.neprovenance.com/sanctions/screen?name=Acme+Corp&subject=organization',
        },
        "message": f"Your API key is ready. Add 'X-API-Key: {key}' as a header to all requests. You have {TRIAL_CREDITS} credits that work on any endpoint. When credits run out, buy more at /billing/plans.",
        "balance_check": "GET /billing/balance with your X-API-Key header",
        "buy_more": "https://pdg.neprovenance.com/billing/plans",
    }


@router.post("/trial")
async def create_trial_key(request: Request):
    """Provision a free trial API key (100 credits, one per email)."""
    content_type = request.headers.get("content-type", "")

    if "json" in content_type:
        body = await request.json()
        email = body.get("email", "")
    else:
        form = await request.form()
        email = form.get("email", "")

    key, err = provision_trial_key(email)
    if err:
        if "Too many" in err:
            status = 429
        elif "already" in err or "email" in err:
            status = 400
        else:
            status = 500
        return JSONResponse(status_code=status, content={"error": err})

    return {
        "api_key": key,
        "credits": TRIAL_CREDITS,
        "note": f"Include X-API-Key header in requests. {TRIAL_CREDITS} credits, usable on any endpoint. Buy more at /billing/plans",
        "usage": f'curl -H "X-API-Key: {key}" https://pdg.neprovenance.com/price/crypto/btc',
        "balance": "GET /billing/balance with your X-API-Key header",
    }


@router.post("/checkout")
async def create_checkout(request: Request):
    """Create a Stripe checkout session."""
    if not settings.stripe_secret_key:
        return JSONResponse(status_code=503, content={"error": "Billing not configured yet"})

    form = await request.form()
    plan_id = form.get("plan", "starter")
    email = form.get("email", "")

    if plan_id not in PLANS:
        return JSONResponse(status_code=400, content={"error": f"Unknown plan: {plan_id}"})
    if not email or "@" not in email:
        return JSONResponse(status_code=400, content={"error": "Valid email required"})

    plan = PLANS[plan_id]
    stripe.api_key = settings.stripe_secret_key

    try:
        session = stripe.checkout.Session.create(
            line_items=[{
                "price_data": {
                    "currency": "usd",
                    "product_data": {
                        "name": f"PDG API Credits — {plan['name']}",
                        "description": f"{plan['credits']:,} PDG API credits (most calls use 1)",
                    },
                    "unit_amount": plan["price_cents"],
                },
                "quantity": 1,
            }],
            mode="payment",
            success_url=f"{BASE_URL}/billing/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{BASE_URL}/billing/plans",
            customer_email=email,
            metadata={"plan": plan_id, "credits": str(plan["credits"]), "email": email},
        )
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url=session.url, status_code=303)
    except Exception as e:
        logger.error(f"Stripe checkout error: {e}")
        return JSONResponse(status_code=500, content={"error": "Failed to create checkout session"})


@router.post("/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events."""
    if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        return JSONResponse(status_code=503, content={"error": "Billing not configured"})

    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    stripe.api_key = settings.stripe_secret_key

    try:
        event = stripe.Webhook.construct_event(payload, sig, settings.stripe_webhook_secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        return JSONResponse(status_code=400, content={"error": "Invalid signature"})

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        sd = session.to_dict() if hasattr(session, "to_dict") else dict(session)
        meta = sd.get("metadata", {}) or {}
        email = meta.get("email", "") or sd.get("customer_email", "") or ""
        credits = int(meta.get("credits", 0))
        customer_id = sd.get("customer", "") or ""
        session_id = sd.get("id", "") or ""

        if credits > 0:
            key = provision_key(
                email=email,
                credits=credits,
                stripe_customer_id=customer_id,
                stripe_session_id=session_id,
            )
            logger.info(f"Provisioned {credits} credits for {email} (key {key[:12]}...)")

    return JSONResponse(content={"received": True})


@router.get("/success", response_class=HTMLResponse)
async def success_page(session_id: str = ""):
    """Show API key after successful purchase."""
    if not session_id or not settings.stripe_secret_key:
        return HTMLResponse(content="<h1>Missing session</h1><p><a href='/billing/plans'>Back to plans</a></p>")

    stripe.api_key = settings.stripe_secret_key

    try:
        session = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        return HTMLResponse(content="<h1>Session not found</h1><p><a href='/billing/plans'>Back to plans</a></p>")

    if session.payment_status != "paid":
        return HTMLResponse(content="<h1>Payment not completed</h1><p><a href='/billing/plans'>Try again</a></p>")

    sd = session.to_dict() if hasattr(session, "to_dict") else dict(session)
    meta = sd.get("metadata", {}) or {}
    email = meta.get("email", "") or sd.get("customer_email", "") or ""
    credits = int(meta.get("credits", 0))

    # Provision key if not already done, or retrieve existing
    from core.api_keys import _db_conn
    key_display = None
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute("SELECT key_plaintext FROM fleet.api_keys WHERE stripe_session_id = %s LIMIT 1", (session_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()

        if row and row[0]:
            key_display = row[0]
        else:
            key_display = provision_key(
                email=email,
                credits=credits,
                stripe_customer_id=sd.get("customer", "") or "",
                stripe_session_id=session_id,
            )
    except Exception as e:
        logger.error(f"Success page provision error: {e}")
        key_display = "(Error provisioning key — contact support@neprovenance.com)"

    is_real_key = key_display and key_display.startswith("pdg_")

    return HTMLResponse(content=f"""\
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Your API Key — Provenance Data Grid</title>
<link rel="icon" href="/static/favicon.ico">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Plus+Jakarta+Sans:wght@600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
  :root {{ --navy:#0b1344; --terracotta:#9b3024; --body:#374050; --warm-gray:#f5f5f0; --white:#fff; --success:#2d7a4f; --border:#e8e8e4; }}
  * {{ margin:0;padding:0;box-sizing:border-box; }}
  body {{ font-family:'Inter',system-ui,sans-serif;background:var(--white);color:var(--body); }}
  .w {{ max-width:640px;margin:0 auto;padding:48px 21px; }}
  .check {{ width:48px;height:48px;background:rgba(45,122,79,0.1);border-radius:50%;display:flex;align-items:center;justify-content:center;margin-bottom:16px; }}
  .check svg {{ width:24px;height:24px;color:var(--success); }}
  h1 {{ font-family:'Plus Jakarta Sans';color:var(--navy);font-size:1.75rem;margin-bottom:8px; }}
  .sub {{ color:#6c718e;margin-bottom:28px; }}
  .key-box {{ background:#0f1117;border-radius:10px;padding:20px;margin-bottom:24px; }}
  .key-label {{ font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:8px; }}
  .key-value {{ font-family:'JetBrains Mono';font-size:14px;color:#22c55e;word-break:break-all;user-select:all; }}
  .warn {{ background:rgba(180,83,9,0.08);border:1px solid rgba(180,83,9,0.2);border-radius:8px;padding:14px;font-size:13px;color:#92400e;margin-bottom:24px; }}
  .usage {{ background:var(--warm-gray);border-radius:10px;padding:20px;margin-bottom:24px; }}
  .usage h3 {{ font-family:'Plus Jakarta Sans';font-size:15px;color:var(--navy);margin-bottom:12px; }}
  .usage code {{ background:rgba(11,19,68,0.06);padding:2px 6px;border-radius:4px;font-size:13px; }}
  .usage pre {{ background:#0f1117;border-radius:8px;padding:14px;margin-top:12px;overflow-x:auto; }}
  .usage pre code {{ background:none;color:#e0e0e0;font-size:12px; }}
  a {{ color:var(--terracotta); }}
</style>
</head><body>
<div class="w">
  <div class="check"><svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg></div>
  <h1>Payment confirmed</h1>
  <p class="sub">{credits:,} API credits added to your account.</p>

  {'<div class="key-box"><div class="key-label">Your API Key</div><div class="key-value">' + key_display + '</div></div><div class="warn">Save this key now. It cannot be shown again.</div>' if is_real_key else '<div class="warn">' + key_display + '</div>'}

  <div class="usage">
    <h3>Quick start</h3>
    <p style="font-size:14px;margin-bottom:8px">Add <code>X-API-Key</code> header to any request:</p>
    <pre><code>curl -H "X-API-Key: {'pdg_your_key_here' if not is_real_key else key_display}" \\
  https://pdg.neprovenance.com/price/crypto/btc</code></pre>
    <p style="font-size:13px;margin-top:12px;color:#6c718e">Check your balance: <code>curl -H "X-API-Key: ..." https://pdg.neprovenance.com/billing/balance</code></p>
  </div>

  <p><a href="/docs">API Documentation</a> &middot; <a href="/billing/plans">Buy more credits</a></p>
</div>
</body></html>""")


@router.get("/balance")
async def check_balance(request: Request):
    """Check remaining credits for an API key."""
    api_key = request.headers.get("x-api-key") or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if not api_key or not api_key.startswith("pdg_"):
        return JSONResponse(status_code=401, content={"error": "Provide your API key via X-API-Key header"})

    info = get_key_info(api_key)
    if not info:
        return JSONResponse(status_code=404, content={"error": "API key not found"})

    return {
        "key_prefix": info["key_prefix"],
        "credits_remaining": info["credits_remaining"],
        "total_credits_purchased": info["total_credits_purchased"],
        "created_at": info["created_at"],
        "last_used_at": info["last_used_at"],
        "buy_more": f"{BASE_URL}/billing/plans",
    }
