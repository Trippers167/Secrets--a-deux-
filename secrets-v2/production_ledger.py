"""Isolated production ledger. Never mounted by the public demo server.
The only positive balance mutation is verified Stripe fulfillment.
Requires the dedicated Postgres release marker; there is no SQLite fallback.
"""
import re, uuid
from pathlib import Path
from urllib.parse import urlparse
from wallet import PostgresAdapter, WalletError, TOPUPS, PRODUCTS, KEY_RE, MAX_BALANCE

TERMS_VERSION = "2027-01-v1"
DAILY_LIMIT_CENTS = 2500  # explicit consumer-protection ceiling per account/day
CHECKOUT_LIFETIME_SECONDS = 3600
START_RETRY_WINDOW_SECONDS = 25 * 60  # Stripe requires expiry at least 30 minutes ahead

def uid(value):
    try: return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError): raise WalletError("invalid_identity",401) from None

def request_id(value):
    if not isinstance(value,str) or not KEY_RE.fullmatch(value):
        raise WalletError("invalid_request_id")
    return value

def checkout_url(value):
    if not isinstance(value,str): raise WalletError("checkout_invalid",503)
    parsed=urlparse(value)
    if parsed.scheme!="https" or parsed.hostname!="checkout.stripe.com" or parsed.username or parsed.password or (parsed.port not in (None,443)):
        raise WalletError("checkout_invalid",503)
    return value

def prices(owned):
    left={p:min(20,70-20*len(owned)) for p in PRODUCTS if p not in owned}
    if len(owned)<len(PRODUCTS):left["all"]=70-20*len(owned)
    return left

class LiveLedger:
    def __init__(self,database_url,*,local_ci=False,environment="production"):
        if environment not in ("production","staging"):raise ValueError("Invalid isolated release environment")
        self.environment=environment
        self.session_prefix="cs_live_" if environment=="production" else "cs_test_"
        if not database_url:raise ValueError("Dedicated production PostgreSQL required")
        p=urlparse(database_url)
        local=p.hostname in ("localhost","127.0.0.1","postgres") and p.path=="/sad_test"
        if local_ci!=local:raise ValueError("Local CI and production database modes must remain separate")
        self.db=PostgresAdapter(database_url)
        try:
            if local_ci:
                self.db.executescript((Path(__file__).parent/"live_wallet_schema.sql").read_text())
                self.db.execute("INSERT INTO live_wallet.release_marker(environment) VALUES ('local-ci') ON CONFLICT (id) DO NOTHING")
            marker=self.db.execute("SELECT environment FROM live_wallet.release_marker WHERE id=true").fetchone()
            if not marker or marker["environment"]!=("local-ci" if local_ci else environment):
                raise ValueError("Wrong database release marker")
            if not local_ci:
                role=self.db.execute("""SELECT current_user AS actor,
                  has_table_privilege(current_user,'live_wallet.ledger','INSERT') AS append_ledger,
                  has_table_privilege(current_user,'live_wallet.ledger','UPDATE') AS rewrite_ledger,
                  has_table_privilege(current_user,'live_wallet.ledger','DELETE') AS delete_ledger,
                  has_table_privilege(current_user,'public.wallets','SELECT') AS read_demo,
                  has_column_privilege(current_user,'neon_auth."user"','email','SELECT') AS read_email""").fetchone()
                if role["actor"]!=("sad_live_runtime" if environment=="production" else "sad_staging_runtime") or not role["append_ledger"] or any(role[x] for x in ("rewrite_ledger","delete_ledger","read_demo","read_email")):
                    raise ValueError("Production requires the least-privilege runtime role")
        except BaseException:
            self.db.close()
            raise
    def close(self):self.db.close()

    def account(self,owner,lock=False):
        row=self.db.execute("SELECT * FROM live_wallet.accounts WHERE user_id=?"+(" FOR UPDATE" if lock else ""),(uid(owner),)).fetchone()
        if not row:raise WalletError("wallet_unauthorized",401)
        return row

    def verified_user(self,owner):
        # Consult live identity state, rather than an unverified browser claim.
        row=self.db.execute('SELECT id FROM neon_auth."user" WHERE id=? AND "emailVerified"=true AND COALESCE(banned,false)=false',(uid(owner),)).fetchone()
        return bool(row)

    def ensure_account(self,owner):
        owner=uid(owner)
        self.db.execute("INSERT INTO live_wallet.accounts(user_id) VALUES (?) ON CONFLICT DO NOTHING",(owner,))
        return owner

    def accept_terms(self,owner,*,adult,version):
        if adult is not True or version!=TERMS_VERSION:raise WalletError("consent_required",403)
        with self.db.transaction():
            self.account(owner,True)
            self.db.execute("UPDATE live_wallet.accounts SET terms_version=?,adult_confirmed_at=now() WHERE user_id=?",(version,uid(owner)))
        return self.status(owner)

    def assert_spending(self,account):
        if account["frozen"]:raise WalletError("account_review",403)
        if account["terms_version"]!=TERMS_VERSION or not account["adult_confirmed_at"]:
            raise WalletError("consent_required",403)

    def owns(self,owner,product):
        try:
            a=self.account(owner)
            if a["frozen"] or not self.verified_user(owner):return False
            return bool(self.db.execute("SELECT 1 FROM live_wallet.entitlements WHERE user_id=? AND product=?",(uid(owner),product)).fetchone())
        except WalletError:return False

    def owned(self,owner):
        return {r["product"] for r in self.db.execute("SELECT product FROM live_wallet.entitlements WHERE user_id=?",(uid(owner),))}

    def status(self,owner):
        account=self.account(owner); owned=self.owned(owner)
        ledger=[dict(r) for r in self.db.execute("SELECT kind,product,delta,balance_after,created_at FROM live_wallet.ledger WHERE user_id=? ORDER BY created_at DESC LIMIT 50",(uid(owner),))]
        for row in ledger:row["created_at"]=row["created_at"].isoformat()
        pending=self.db.execute("""SELECT bundle,request_id,checkout_url,
          (created_at<=now()-interval '1 hour' OR (session_id IS NULL AND created_at<=now()-interval '25 minutes')) AS recovery_required
          FROM live_wallet.orders WHERE user_id=? AND state='pending'""",(uid(owner),)).fetchone()
        pending=dict(pending) if pending and not account["frozen"] else None
        if pending and pending["recovery_required"]:pending["checkout_url"]=None
        elif pending and pending["checkout_url"]:pending["checkout_url"]=checkout_url(pending["checkout_url"])
        return {"balance":account["balance"],"frozen":account["frozen"],"owned":sorted(owned),"prices":prices(owned),"pending_order":pending,
                "terms_version":TERMS_VERSION,"consented":account["terms_version"]==TERMS_VERSION and bool(account["adult_confirmed_at"]),
                "topups":{k:{"coins":v[0],"cad_cents":v[1]} for k,v in TOPUPS.items()},"history":ledger}

    def prepare(self,owner,bundle,key):
        key=request_id(key)
        if not isinstance(bundle,str) or bundle not in TOPUPS:raise WalletError("unknown_bundle")
        owner=uid(owner);coins,cents=TOPUPS[bundle]
        with self.db.transaction():
            account=self.account(owner,True);self.assert_spending(account)
            row=self.db.execute("SELECT * FROM live_wallet.orders WHERE user_id=? AND request_id=?",(owner,key)).fetchone()
            if row:
                if row["bundle"]!=bundle:raise WalletError("idempotency_conflict",409)
                return dict(row)
            pending=self.db.execute("SELECT id FROM live_wallet.orders WHERE user_id=? AND state='pending'",(owner,)).fetchone()
            if pending:raise WalletError("payment_pending",409)
            if account["balance"]+coins>MAX_BALANCE:raise WalletError("wallet_limit",409)
            spend=self.db.execute("""SELECT COALESCE(SUM(amount_cents),0) AS total FROM live_wallet.orders
              WHERE user_id=? AND state IN ('pending','paid','review') AND created_at>=now()-interval '24 hours'""",(owner,)).fetchone()["total"]
            if spend+cents>DAILY_LIMIT_CENTS:raise WalletError("daily_limit",409)
            oid=str(uuid.uuid4())
            self.db.execute("INSERT INTO live_wallet.orders(id,user_id,request_id,bundle,coins,amount_cents) VALUES(?,?,?,?,?,?)",(oid,owner,key,bundle,coins,cents))
            return dict(self.db.execute("SELECT * FROM live_wallet.orders WHERE id=?",(oid,)).fetchone())

    def record_session(self,order_id,session_id,url):
        if not isinstance(session_id,str) or not session_id.startswith(self.session_prefix):raise WalletError("incorrect_payment_environment",400)
        url=checkout_url(url)
        with self.db.transaction():
            order=self.db.execute("SELECT * FROM live_wallet.orders WHERE id=? FOR UPDATE",(uid(order_id),)).fetchone()
            if not order:raise WalletError("unknown_order",404)
            if order["session_id"] and order["session_id"]!=session_id:raise WalletError("session_conflict",409)
            if order["state"]!="pending":raise WalletError("order_closed",409)
            self.db.execute("UPDATE live_wallet.orders SET session_id=?,checkout_url=? WHERE id=?",(session_id,url,uid(order_id)))
        return {"checkout_url":url}

    def _risk_lock(self,payment_id):
        if not isinstance(payment_id,str) or not re.fullmatch(r"pi_[A-Za-z0-9_]{5,160}",payment_id):
            raise WalletError("invalid_payment_reference",400)
        # Serializes risk and credit even if the risk event arrives first.
        self.db.execute("SELECT pg_advisory_xact_lock(hashtextextended(?, 91327))",(payment_id,))

    def _event(self,event_id,kind):
        if not isinstance(event_id,str) or not re.fullmatch(r"evt_[A-Za-z0-9_]{5,160}",event_id):
            raise WalletError("invalid_event",400)
        return bool(self.db.execute("INSERT INTO live_wallet.events(provider_event_id,event_type) VALUES(?,?) ON CONFLICT DO NOTHING RETURNING provider_event_id",(event_id,kind)).fetchone())

    def _entry(self,owner,key,kind,product,delta):
        account=self.account(owner,True);balance=account["balance"]+delta
        if not 0<=balance<=MAX_BALANCE:raise WalletError("wallet_limit" if balance>MAX_BALANCE else "insufficient_coins",409)
        self.db.execute("UPDATE live_wallet.accounts SET balance=? WHERE user_id=?",(balance,uid(owner)))
        self.db.execute("INSERT INTO live_wallet.ledger(user_id,request_id,kind,product,delta,balance_after) VALUES(?,?,?,?,?,?)",(uid(owner),key,kind,product,delta,balance))

    def _bind_signed_session(self,order,session_id,amount,currency):
        # This helper is used only AFTER signature, mode, metadata and event-type
        # validation, inside a locked transaction. A signed provider event can
        # repair a lost response between Stripe and the database.
        if not isinstance(session_id,str) or not re.fullmatch(re.escape(self.session_prefix)+r"[A-Za-z0-9_]{5,240}",session_id):
            raise WalletError("incorrect_payment_environment",400)
        if type(amount) is not int or amount!=order["amount_cents"] or currency!=order["currency"]:
            raise WalletError("payment_amount_mismatch",409)
        if order["session_id"] and order["session_id"]!=session_id:
            raise WalletError("session_conflict",409)
        if not order["session_id"]:
            if order["state"]!="pending":raise WalletError("order_closed",409)
            self.db.execute("UPDATE live_wallet.orders SET session_id=? WHERE id=?",(session_id,str(order["id"])))

    def fulfill(self,order_id,session_id,payment_id,amount,currency,event_id,kind):
        oid=uid(order_id)
        with self.db.transaction():
            self._risk_lock(payment_id)
            order=self.db.execute("SELECT * FROM live_wallet.orders WHERE id=?",(oid,)).fetchone()
            if not order:raise WalletError("unknown_order",404)
            owner=str(order["user_id"])
            account=self.account(owner,True)
            order=self.db.execute("SELECT * FROM live_wallet.orders WHERE id=? FOR UPDATE",(oid,)).fetchone()
            self._bind_signed_session(order,session_id,amount,currency)
            if order["payment_intent_id"] and order["payment_intent_id"]!=payment_id:raise WalletError("payment_conflict",409)
            if not self._event(event_id,kind):return {"credited":False,"duplicate":True}
            if order["state"]=="paid":return {"credited":False,"duplicate":True}
            risk=self.db.execute("SELECT reason FROM live_wallet.risk_holds WHERE payment_intent_id=?",(payment_id,)).fetchone()
            if risk or account["frozen"] or order["state"]!="pending" or account["balance"]+order["coins"]>MAX_BALANCE:
                self.db.execute("UPDATE live_wallet.orders SET state='review',payment_intent_id=? WHERE id=?",(payment_id,oid))
                self.db.execute("UPDATE live_wallet.accounts SET frozen=true WHERE user_id=?",(owner,))
                return {"credited":False,"review":True}
            self._entry(owner,"payment:"+oid,"purchase",order["bundle"],order["coins"])
            self.db.execute("UPDATE live_wallet.orders SET state='paid',payment_intent_id=?,paid_at=now() WHERE id=?",(payment_id,oid))
            return {"credited":True}

    def close_order(self,order_id,session_id,amount,currency,event_id,kind,state):
        if state not in ("expired","failed"):raise ValueError("invalid terminal state")
        oid=uid(order_id)
        with self.db.transaction():
            order=self.db.execute("SELECT user_id FROM live_wallet.orders WHERE id=?",(oid,)).fetchone()
            if not order:raise WalletError("unknown_order",404)
            self.account(str(order["user_id"]),True)
            order=self.db.execute("SELECT * FROM live_wallet.orders WHERE id=? FOR UPDATE",(oid,)).fetchone()
            self._bind_signed_session(order,session_id,amount,currency)
            if self._event(event_id,kind) and order["state"]=="pending":
                self.db.execute("UPDATE live_wallet.orders SET state=? WHERE id=?",(state,oid))

    def risk(self,payment_id,event_id,kind):
        with self.db.transaction():
            self._risk_lock(payment_id)
            if not self._event(event_id,kind):return {"review":True,"duplicate":True}
            self.db.execute("INSERT INTO live_wallet.risk_holds(payment_intent_id,reason) VALUES(?,?) ON CONFLICT DO NOTHING",(payment_id,kind))
            order=self.db.execute("SELECT user_id FROM live_wallet.orders WHERE payment_intent_id=?",(payment_id,)).fetchone()
            if order:
                owner=str(order["user_id"]);self.account(owner,True)
                self.db.execute("UPDATE live_wallet.accounts SET frozen=true WHERE user_id=?",(owner,))
                self.db.execute("UPDATE live_wallet.orders SET state='review' WHERE payment_intent_id=?",(payment_id,))
            return {"review":True}

    def redeem(self,owner,product,key,expected_price):
        owner=uid(owner);key="redeem:"+request_id(key)
        if not isinstance(product,str) or product not in (*PRODUCTS,"all"):raise WalletError("unknown_product")
        if type(expected_price) is not int:raise WalletError("invalid_price")
        with self.db.transaction():
            account=self.account(owner,True);self.assert_spending(account)
            existing=self.db.execute("SELECT product,delta FROM live_wallet.ledger WHERE user_id=? AND request_id=?",(owner,key)).fetchone()
            if existing:
                if existing["product"]!=product or existing["delta"]!=-expected_price:raise WalletError("idempotency_conflict",409)
            else:
                owned=self.owned(owner);price=prices(owned).get(product)
                if price is None:raise WalletError("already_owned",409)
                if price!=expected_price:raise WalletError("price_changed",409)
                self._entry(owner,key,"redeem",product,-price)
                for p in (PRODUCTS if product=="all" else (product,)):
                    self.db.execute("INSERT INTO live_wallet.entitlements(user_id,product) VALUES(?,?) ON CONFLICT DO NOTHING",(owner,p))
        return self.status(owner)
