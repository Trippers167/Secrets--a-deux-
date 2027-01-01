"""Authenticated production payment API; not installed on the sandbox host.
Deployment must use a separate origin, DB branch, Stripe account environment,
and the operational sign-off. The live webhook remains active when new sales pause.
"""
import asyncio
from aiohttp import web
from wallet import WalletError
from production_ledger import LiveLedger
from production_payments import LiveIdentity,LiveStripe,validate_release,validate_staging

class ProductionGateway:
    def __init__(self,ledger,identity,checkout,origin,new_sales,*,mode='production'):
        if mode not in ('production','staging'):raise ValueError('Unknown release mode')
        self.mode=mode
        self.ledger=ledger;self.identity=identity;self.checkout=checkout
        self.origin=origin.rstrip("/");self.new_sales=new_sales
        self.postgres=True

    @classmethod
    def from_environment(cls,env):
        if env.get("APP_ENV")=="staging":
            new_sales=validate_staging(env)
            identity=LiveIdentity(env["STAGING_AUTH_BASE_URL"],env["STAGING_AUTH_JWKS_URL"],env["STAGING_AUTH_AUDIENCE"])
            checkout=(LiveStripe(env["STRIPE_STAGING_SECRET_KEY"],env["STRIPE_STAGING_WEBHOOK_SECRET"],env["PUBLIC_ORIGIN"],environment="staging") if env.get("STRIPE_STAGING_SECRET_KEY") else None)
            ledger=LiveLedger(env["STAGING_DATABASE_URL"],environment="staging")
            return cls(ledger,identity,checkout,env["PUBLIC_ORIGIN"],new_sales,mode="staging")
        new_sales=validate_release(env)
        identity=LiveIdentity(env["LIVE_AUTH_BASE_URL"],env["LIVE_AUTH_JWKS_URL"],env.get("LIVE_AUTH_AUDIENCE"))
        checkout=LiveStripe(env["STRIPE_LIVE_SECRET_KEY"],env["STRIPE_LIVE_WEBHOOK_SECRET"],env["PUBLIC_ORIGIN"])
        ledger=LiveLedger(env["LIVE_DATABASE_URL"])
        return cls(ledger,identity,checkout,env["PUBLIC_ORIGIN"],new_sales)

    def authorize(self,token):
        try:
            owner=self.identity.verify(token)
            if not self.ledger.verified_user(owner):return None
            return self.ledger.ensure_account(owner)
        except WalletError:return None

    def owns(self,owner,product):return self.ledger.owns(owner,product)
    def close(self):self.ledger.close()

    def state(self,owner):
        data=self.ledger.status(owner)
        return {**data,"mode":self.mode,"new_sales":self.new_sales and self.checkout is not None and not data["frozen"] and data["consented"]}

    async def api(self,request):
        try:
            # No unauthenticated creation/recovery or public minting routes.
            auth=request.headers.get("Authorization","")
            owner=await asyncio.to_thread(self.authorize,auth[7:] if auth.startswith("Bearer ") else None)
            if not owner:return reply({"error":"wallet_unauthorized"},401)
            action=request.match_info["action"]
            if request.method=="GET" and action=="status":
                return reply(await asyncio.to_thread(self.state,owner))
            if request.method!="POST":return reply({"error":"unknown_action"},404)
            if request.headers.get("Origin")!=self.origin:return reply({"error":"origin_denied"},403)
            if request.content_type!="application/json":return reply({"error":"invalid_body"},400)
            try:body=await request.json()
            except (ValueError,UnicodeError):return reply({"error":"invalid_body"},400)
            if not isinstance(body,dict):return reply({"error":"invalid_body"},400)
            if action=="consent":
                await asyncio.to_thread(self.ledger.accept_terms,owner,adult=body.get("adult_confirmed"),version=body.get("terms_version"))
                return reply(await asyncio.to_thread(self.state,owner))
            if action=="checkout":
                if not self.new_sales or self.checkout is None:return reply({"error":"sales_paused"},403)
                return reply(await asyncio.to_thread(self.checkout.start,self.ledger,owner,body.get("bundle"),body.get("request_id")))
            if action=="redeem":
                await asyncio.to_thread(self.ledger.redeem,owner,body.get("product"),body.get("request_id"),body.get("expected_price"))
                return reply(await asyncio.to_thread(self.state,owner))
            return reply({"error":"unknown_action"},404)
        except WalletError as e:return reply({"error":e.code},e.status)
        except web.HTTPRequestEntityTooLarge:return reply({"error":"payload_too_large"},413)
        except Exception:return reply({"error":"wallet_unavailable"},503)

    async def webhook(self,request):
        try:
            payload=await request.clone(client_max_size=262144).read()
            return reply(await asyncio.to_thread(self.checkout.webhook,self.ledger,payload,request.headers.get("Stripe-Signature","")))
        except WalletError as e:return reply({"error":e.code},e.status)
        except web.HTTPRequestEntityTooLarge:return reply({"error":"payload_too_large"},413)
        except (ValueError,KeyError,TypeError):return reply({"error":"invalid_webhook"},400)
        except Exception:return reply({"error":"webhook_unavailable"},503)

    def mount(self,app):
        def check_routes():
            if any(r.resource.canonical.startswith("/api/wallet") or r.resource.canonical.startswith("/api/stripe/test") for r in app.router.routes()):
                raise ValueError("Cannot mount live API alongside demo API")
        check_routes()
        async def on_startup(_app):
            check_routes()
        app.on_startup.append(on_startup)
        app.router.add_get("/api/live-wallet/{action}",self.api)
        app.router.add_post("/api/live-wallet/{action}",self.api)
        if self.checkout is not None:
            app.router.add_post("/api/stripe/live-webhook" if self.mode=="production" else "/api/stripe/staging-webhook",self.webhook)

def reply(data,status=200):
    return web.json_response(data,status=status,headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})
