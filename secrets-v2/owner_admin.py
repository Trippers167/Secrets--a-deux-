"""Owner-only management, disabled unless explicitly configured for this release.

This module never credits coins, issues refunds, unfreezes a wallet, rewrites a
ledger, or reads account emails or game answers. Provider refunds are performed
in Stripe; its signed events drive the risk workflow.
"""
import asyncio
import html
import time
import uuid
from pathlib import Path

from aiohttp import web
from production_api import reply
from admin_mfa import AdminMFA
from production_ledger import uid
from wallet import WalletError

BASE = Path(__file__).parent
PAGE_SIZE = 40
REASONS = {"suspected_fraud", "support_request", "security_review"}

def serial(rows):
    return [{k: v.isoformat() if hasattr(v, "isoformat") else str(v) if isinstance(v, uuid.UUID) else v
             for k, v in dict(row).items()} for row in rows]

class OwnerAdmin:
    def __init__(self, gateway, owner_id, auth_url, mfa_root="", setup_code=""):
        self.gateway = gateway
        self.owner_id = uid(owner_id)
        self.auth_url = auth_url
        self.db = gateway.ledger.db
        self.hits = {}
        self.mfa = AdminMFA(self.db,self.owner_id,gateway.mode,mfa_root,setup_code)

    def verify(self, token):
        try:
            actor = self.gateway.identity.verify(token)
            return actor == self.owner_id and self.gateway.ledger.verified_user(self.owner_id)
        except WalletError:
            return False

    def rate(self, key, limit):
        minute = int(time.monotonic() // 60)
        if self.hits.get("minute") != minute:
            self.hits = {"minute": minute}
        self.hits[key] = self.hits.get(key, 0) + 1
        if self.hits[key] > limit:
            raise WalletError("rate_limit", 429)

    def overview(self, page):
        offset = page * PAGE_SIZE
        with self.db.transaction():
            self.db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            counts = dict(self.db.execute("""SELECT count(*)::int AS players,
                count(*) FILTER (WHERE frozen)::int AS frozen,
                coalesce(sum(balance),0)::bigint AS coins_held
                FROM live_wallet.accounts""").fetchone())
            sales = dict(self.db.execute("""SELECT
                count(*) FILTER (WHERE state='paid')::int AS paid,
                coalesce(sum(amount_cents) FILTER (WHERE state='paid'),0)::bigint AS paid_cents,
                count(*) FILTER (WHERE state='pending')::int AS pending,
                count(*) FILTER (WHERE state='review')::int AS review,
                coalesce(sum(amount_cents) FILTER (WHERE state='review'),0)::bigint AS review_cents
                FROM live_wallet.orders""").fetchone())
            pack_counts = serial(self.db.execute("""SELECT product,count(*)::int AS unlocked
                FROM live_wallet.entitlements GROUP BY product ORDER BY product"""))
            players = serial(self.db.execute("""SELECT user_id,balance,frozen,created_at,
                (adult_confirmed_at IS NOT NULL) AS consented
                FROM live_wallet.accounts ORDER BY created_at DESC,user_id LIMIT ? OFFSET ?""",
                (PAGE_SIZE+1,offset)))
            orders = serial(self.db.execute("""SELECT o.id,o.user_id,o.bundle,o.coins,o.amount_cents,
                o.state,o.currency,o.payment_intent_id,o.created_at,o.paid_at,r.reason AS risk_reason
                FROM live_wallet.orders o LEFT JOIN live_wallet.risk_holds r USING(payment_intent_id)
                ORDER BY o.created_at DESC,o.id LIMIT ? OFFSET ?""", (PAGE_SIZE+1,offset)))
            ledger = serial(self.db.execute("""SELECT user_id,kind,product,delta,balance_after,created_at
                FROM live_wallet.ledger ORDER BY created_at DESC,user_id,request_id LIMIT ? OFFSET ?""",
                (PAGE_SIZE+1,offset)))
            audits = serial(self.db.execute("""SELECT target_user_id,operation,reason,created_at
                FROM live_wallet.admin_audit ORDER BY created_at DESC,id LIMIT ? OFFSET ?""",
                (PAGE_SIZE+1,offset)))
        return {"mode":self.gateway.mode,"sales_enabled":bool(self.gateway.new_sales and self.gateway.checkout),
                "counts":{**counts,**sales},"pack_counts":pack_counts,"page":page,
                "has_more":any(len(x)>PAGE_SIZE for x in (players,orders,ledger,audits)),
                "players":players[:PAGE_SIZE],"orders":orders[:PAGE_SIZE],
                "ledger":ledger[:PAGE_SIZE],"audits":audits[:PAGE_SIZE]}

    def freeze(self, target, reason):
        target = uid(target)
        if target == self.owner_id:
            raise WalletError("cannot_freeze_owner", 409)
        if not isinstance(reason,str) or reason not in REASONS:
            raise WalletError("invalid_reason",400)
        with self.db.transaction():
            account = self.gateway.ledger.account(target,True)
            if account["frozen"]:
                return {"frozen":True,"changed":False}
            self.db.execute("UPDATE live_wallet.accounts SET frozen=true WHERE user_id=?",(target,))
            self.db.execute("""INSERT INTO live_wallet.admin_audit(id,actor_user_id,target_user_id,operation,reason)
                VALUES (?,?,?,?,?)""",(str(uuid.uuid4()),self.owner_id,target,"freeze",reason))
        return {"frozen":True,"changed":True}

    async def api(self, request):
        try:
            auth = request.headers.get("Authorization","")
            if not auth.startswith("Bearer ") or not await asyncio.to_thread(self.verify,auth[7:]):
                return reply({"error":"admin_denied"},403)
            self.rate("requests",120)
            token=auth[7:]
            if request.method=="GET" and request.path=="/api/admin/mfa/status":
                return reply(await asyncio.to_thread(self.mfa.status))
            if request.method=="POST" and request.path in ("/api/admin/mfa/setup","/api/admin/mfa/verify"):
                if request.headers.get("Origin")!=self.gateway.origin:return reply({"error":"origin_denied"},403)
                if request.content_type!="application/json":return reply({"error":"invalid_body"},400)
                try: body=await request.json()
                except (ValueError,UnicodeError):return reply({"error":"invalid_body"},400)
                if not isinstance(body,dict):return reply({"error":"invalid_body"},400)
                if request.path.endswith("/setup"):
                    return reply(await asyncio.to_thread(self.mfa.enroll_secret,body.get("bootstrap")))
                return reply(await asyncio.to_thread(self.mfa.verify,token,body.get("code"),body.get("bootstrap")))
            if not await asyncio.to_thread(self.mfa.permits,token,request.headers.get("X-Admin-MFA","")):
                return reply({"error":"mfa_required"},403)
            if request.method=="GET" and request.path=="/api/admin/overview":
                raw=request.query.get("page","0")
                if not raw.isascii() or not raw.isdecimal() or len(raw)>4 or int(raw)>1000:
                    return reply({"error":"invalid_page"},400)
                return reply(await asyncio.to_thread(self.overview,int(raw)))
            if request.method=="POST" and request.path=="/api/admin/freeze":
                if request.headers.get("Origin")!=self.gateway.origin:
                    return reply({"error":"origin_denied"},403)
                if request.content_type!="application/json":
                    return reply({"error":"invalid_body"},400)
                self.rate("freeze",10)
                try: body=await request.json()
                except (ValueError,UnicodeError):return reply({"error":"invalid_body"},400)
                if not isinstance(body,dict) or set(body)!={"target","reason","confirm"} or body.get("confirm") is not True:
                    return reply({"error":"confirm_required"},400)
                return reply(await asyncio.to_thread(self.freeze,body["target"],body["reason"]))
            return reply({"error":"unknown_action"},404)
        except WalletError as exc:return reply({"error":exc.code},exc.status)
        except web.HTTPRequestEntityTooLarge:return reply({"error":"payload_too_large"},413)
        except Exception:return reply({"error":"admin_unavailable"},503)

    async def page(self,request):
        # Only the public login shell is returned; no owner identifier or data.
        page=(BASE/"admin.html").read_text()
        page=page.replace("__AUTH_URL__",html.escape(self.auth_url,quote=True))
        return web.Response(text=page,content_type="text/html")

    async def asset(self,request):
        path=request.match_info["asset"]
        if path not in ("admin.js","admin.css"):raise web.HTTPNotFound()
        return web.FileResponse(BASE/"static"/path)

    def mount(self,app):
        app.router.add_get("/admin",self.page)
        app.router.add_get("/admin-assets/{asset}",self.asset)
        app.router.add_get("/api/admin/mfa/status",self.api)
        app.router.add_post("/api/admin/mfa/setup",self.api)
        app.router.add_post("/api/admin/mfa/verify",self.api)
        app.router.add_get("/api/admin/overview",self.api)
        app.router.add_post("/api/admin/freeze",self.api)
