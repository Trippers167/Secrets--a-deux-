"""Production Stripe adapter and managed identity verification.
This module is deliberately not mounted on the sandbox service.
"""
import os, re, time
from urllib.parse import urlparse
import stripe
import jwt
from wallet import WalletError
from production_ledger import uid, checkout_url, CHECKOUT_LIFETIME_SECONDS, START_RETRY_WINDOW_SECONDS

def as_dict(x):return x if isinstance(x,dict) else x.to_dict()

class LiveIdentity:
    def __init__(self,auth_url,jwks_url,audience=None,*,key_client=None):
        a=urlparse(auth_url);j=urlparse(jwks_url)
        if a.scheme!="https" or not a.hostname or a.username or a.password or (j.scheme,j.netloc)!=(a.scheme,a.netloc) or not j.path.endswith("/.well-known/jwks.json"):
            raise ValueError("Fixed branch Auth and JWKS URLs required")
        self.issuer=a.scheme+"://"+a.netloc
        self.audience=audience
        self.keys=key_client or jwt.PyJWKClient(jwks_url,cache_keys=True,timeout=5)
    def verify(self,token):
        if not isinstance(token,str) or len(token)>8192:raise WalletError("wallet_unauthorized",401)
        try:
            key=self.keys.get_signing_key_from_jwt(token).key
            claims=jwt.decode(token,key,algorithms=["EdDSA"],issuer=self.issuer,audience=self.audience,
                options={"require":["iss","sub","exp","iat"],"verify_aud":bool(self.audience)},leeway=15)
            if claims["exp"]-claims["iat"]>16*60 or time.time()-claims["iat"]>16*60:
                raise ValueError("lifetime")
            return uid(claims["sub"])
        except (jwt.PyJWTError,ValueError,TypeError,WalletError):
            raise WalletError("wallet_unauthorized",401) from None

class LiveStripe:
    def __init__(self,secret,webhook_secret,origin,*,client=None):
        if not isinstance(secret,str) or not secret.startswith("rk_live_"):
            raise ValueError("Production requires a restricted LIVE server key")
        if not isinstance(webhook_secret,str) or not webhook_secret.startswith("whsec_"):
            raise ValueError("Production signing secret required")
        p=urlparse(origin)
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.path not in ("","/") or p.query or p.fragment or p.hostname=="secrets-a-deux-v2-test.onrender.com":
            raise ValueError("A distinct HTTPS production origin is required")
        self.origin=origin.rstrip("/");self.webhook_secret=webhook_secret
        self.client=client if client is not None else stripe.StripeClient(secret)
    def start(self,store,owner,bundle,key):
        order=store.prepare(owner,bundle,key)
        if order["state"]!="pending":raise WalletError("order_closed",409)
        age=time.time()-order["created_at"].timestamp()
        if age>=CHECKOUT_LIFETIME_SECONDS:raise WalletError("payment_recovery_required",409)
        if order["checkout_url"]:return {"checkout_url":checkout_url(order["checkout_url"])}
        # A crash may have happened after Stripe created a session. Reuse the
        # original idempotency key only within the safe creation window, NEVER
        # mint a new key or assume that an absent local session means no charge.
        if order["session_id"] or age>=START_RETRY_WINDOW_SECONDS:
            raise WalletError("payment_recovery_required",409)
        oid=str(order["id"])
        s=as_dict(self.client.v1.checkout.sessions.create({
            "mode":"payment","client_reference_id":oid,"integration_identifier":"secretsadeux-live-kjwvnmzt",
            "line_items":[{"price_data":{"currency":order["currency"],"unit_amount":order["amount_cents"],
                      "product_data":{"name":"Secrets à deux — "+str(order["coins"])+" coins"}},"quantity":1}],
            "metadata":{"sad_order":oid,"environment":"production"},
            "payment_intent_data":{"metadata":{"sad_order":oid,"environment":"production"}},
            "success_url":self.origin+"/?payment=returned","cancel_url":self.origin+"/?payment=cancelled",
            "expires_at":int(order["created_at"].timestamp())+CHECKOUT_LIFETIME_SECONDS
        },options={"idempotency_key":"sad-live-"+oid}))
        sid=s.get("id")
        if s.get("livemode") is not True or not isinstance(sid,str) or not sid.startswith("cs_live_"):
            raise WalletError("incorrect_payment_environment",503)
        if s.get("amount_total")!=order["amount_cents"] or s.get("currency")!=order["currency"]:
            raise WalletError("payment_amount_mismatch",503)
        return store.record_session(oid,sid,checkout_url(s.get("url")))
    def webhook(self,store,payload,signature):
        try:
            event=as_dict(stripe.Webhook.construct_event(payload,signature,self.webhook_secret,tolerance=300))
        except (ValueError,stripe.SignatureVerificationError):
            raise WalletError("invalid_signature",400) from None
        if event.get("livemode") is not True:raise WalletError("incorrect_payment_environment",400)
        kind=event.get("type");eid=event.get("id")
        obj=as_dict(as_dict(event["data"])["object"])
        if obj.get("livemode") is not True:raise WalletError("incorrect_payment_environment",400)
        if kind in ("charge.refunded","charge.dispute.created"):
            return store.risk(obj.get("payment_intent"),eid,kind)
        if kind not in ("checkout.session.completed","checkout.session.async_payment_succeeded","checkout.session.async_payment_failed","checkout.session.expired"):
            return {"ignored":True}
        if obj.get("mode")!="payment":raise WalletError("invalid_checkout_mode",400)
        oid=uid(obj.get("client_reference_id"));meta=as_dict(obj.get("metadata") or {})
        sid=obj.get("id")
        if meta.get("sad_order")!=oid or meta.get("environment")!="production" or not isinstance(sid,str) or not sid.startswith("cs_live_"):
            raise WalletError("invalid_checkout_order",400)
        if kind in ("checkout.session.expired","checkout.session.async_payment_failed"):
            if obj.get("payment_status")!="unpaid":raise WalletError("invalid_terminal_payment_status",409)
            store.close_order(oid,sid,obj.get("amount_total"),obj.get("currency"),eid,kind,"expired" if kind.endswith("expired") else "failed")
            return {"closed":True}
        if obj.get("payment_status")!="paid":return {"ignored":True}
        return store.fulfill(oid,sid,obj.get("payment_intent"),obj.get("amount_total"),obj.get("currency"),eid,kind)

def validate_release(environment):
    """Fail closed: release service is not a demo and has a separate database.
    A deployment owner must deliberately complete the operational release gate.
    Keeping new sales paused must not disable already-paid webhook fulfillment.
    """
    if environment.get("APP_ENV")!="production":raise ValueError("Production mode not selected")
    if any(environment.get(k) for k in ("WALLET_DATABASE_URL","WALLET_DB_PATH","STRIPE_TEST_SECRET_KEY","STRIPE_TEST_WEBHOOK_SECRET")) or environment.get("PREMIUM_PREVIEW")=="1" or environment.get("STRIPE_SANDBOX_ENABLED")=="1":
        raise ValueError("Demo configuration forbidden in production")
    for key in ("LIVE_DATABASE_URL","LIVE_AUTH_BASE_URL","LIVE_AUTH_JWKS_URL","LIVE_AUTH_AUDIENCE","STRIPE_LIVE_SECRET_KEY","STRIPE_LIVE_WEBHOOK_SECRET","PUBLIC_ORIGIN","LIVE_TERMS_URL","LIVE_PRIVACY_URL","LIVE_SUPPORT_EMAIL"):
        if not environment.get(key):raise ValueError("Missing release configuration: "+key)
    for name in ("LIVE_TERMS_URL","LIVE_PRIVACY_URL"):
        link=urlparse(environment[name])
        if link.scheme!="https" or not link.hostname or link.username or link.password:
            raise ValueError("Public HTTPS legal document URL required")
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+",environment["LIVE_SUPPORT_EMAIL"]):
        raise ValueError("A support email is required")
    # The operational sign-off is distinct from the pause switch.
    if environment.get("LIVE_RELEASE_APPROVED")!="1":raise ValueError("Operational release approval missing")
    return environment.get("LIVE_NEW_SALES")=="1"
