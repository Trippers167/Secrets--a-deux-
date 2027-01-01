"""Stripe SANDBOX adapter only. No live-key path or card data handling.
The application validates the business and deploys durable authenticated accounts
before implementing a separate real-money ledger and enabling live purchases.
"""
from urllib.parse import urlparse
from wallet import WalletError
import re
import stripe

def as_dict(resource):
    # Stripe SDK v17 resources expose to_dict(), not dict.get().
    return resource if isinstance(resource,dict) else resource.to_dict()

class StripeSandbox:
    def __init__(self,secret,webhook_secret,origin,client=None):
        if not isinstance(secret,str) or not secret.startswith(("sk_test_","rk_test_")):
            raise ValueError("Stripe sandbox requires a TEST key")
        if not isinstance(webhook_secret,str) or not webhook_secret.startswith("whsec_"):
            raise ValueError("Stripe webhook secret required")
        if not origin.startswith("https://"):raise ValueError("HTTPS checkout origin required")
        self.secret=secret;self.webhook_secret=webhook_secret;self.origin=origin.rstrip("/")
        self.client=client if client is not None else stripe.StripeClient(secret)

    def start(self,store,owner,bundle,key,wallet_token):
        order=store.prepare_stripe_test(owner,bundle,key,wallet_token)
        if order["credited"]:return {"credited":True}
        if order["checkout_url"]:return {"checkout_url":order["checkout_url"],"credited":False}
        oid=order["order_id"]
        session=self.client.v1.checkout.sessions.create({
            "mode":"payment","client_reference_id":oid,
            "integration_identifier":"secretsadeux-sandbox-bwqkxmrt",
            "line_items":[{"price_data":{"currency":"cad","unit_amount":order["amount_cents"],
                "product_data":{"name":"Secrets à deux — "+str(order["coins"])+" coins (test)"}},
                "quantity":1}],
            "metadata":{"sad_order":oid,"environment":"sandbox"},
            "payment_intent_data":{"metadata":{"sad_order":oid,"environment":"sandbox"}},
            "success_url":self.origin+"/?stripe_test=returned","cancel_url":self.origin+"/?stripe_test=cancelled"
        },options={"idempotency_key":"sad-sandbox-"+oid})
        session=as_dict(session)
        url=session["url"];sid=session["id"]
        parsed=urlparse(url)
        if session.get("livemode") is not False or parsed.scheme!="https" or parsed.hostname!="checkout.stripe.com" or not sid.startswith("cs_test_"):
            raise WalletError("checkout_invalid",503)
        return store.record_stripe_test_session(oid,sid,url)

    def webhook(self,store,payload,signature):
        # The SDK verifies the raw body and HMAC timestamp; no client callback grants coins.
        try:event=stripe.Webhook.construct_event(payload,signature,self.webhook_secret,tolerance=300)
        except Exception as exc:
            if isinstance(exc,ValueError) or exc.__class__.__name__=="SignatureVerificationError":
                raise WalletError("invalid_signature",400) from None
            raise
        event=as_dict(event)
        if event.get("livemode") is not False:raise WalletError("incorrect_payment_environment",400)
        if event.get("type") not in ("checkout.session.completed","checkout.session.async_payment_succeeded"):
            return {"ignored":True}
        session=as_dict(as_dict(event["data"])["object"])
        if session.get("livemode") is not False:raise WalletError("incorrect_payment_environment",400)
        if session.get("payment_status")!="paid":return {"ignored":True}
        if session.get("mode")!="payment":raise WalletError("invalid_checkout_mode",400)
        oid=session.get("client_reference_id")
        meta=as_dict(session.get("metadata") or {})
        sid=session.get("id");pi=session.get("payment_intent")
        if not isinstance(oid,str) or not re.fullmatch(r"[0-9a-f]{32}",oid) or meta.get("sad_order")!=oid or meta.get("environment")!="sandbox":
            raise WalletError("invalid_checkout_order",400)
        if not isinstance(sid,str) or not sid.startswith("cs_test_") or not isinstance(pi,str) or not pi.startswith("pi_"):
            raise WalletError("invalid_payment_reference",400)
        credited=store.fulfill_stripe_test(oid,sid,pi,session.get("amount_total"),session.get("currency"))
        return {"credited":credited}
