"""Server-authoritative DEMO wallet. Never accepts real money.
SQLite or Postgres provide atomic debits and idempotency. All balances remain DEMO only.
Production requires durable storage, account authentication/recovery and a verified payment provider.
"""
import hashlib
import re
import secrets
import sqlite3
import ssl
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlparse

PRODUCTS = ("couple", "mixed", "men", "women")
TOPUPS = {"20": (20, 199), "50": (50, 499), "70": (70, 699)}
SINGLE_PRICE = 20
BUNDLE_PRICE = 70
MAX_BALANCE = 1000
MAX_WALLETS = 20000
MAX_ENTRIES = 500
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")
KEY_RE = re.compile(r"^[A-Za-z0-9_-]{16,80}$")

class WalletError(Exception):
    def __init__(self, code, status=400):
        self.code, self.status = code, status
        super().__init__(code)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()

class _Rows:
    def __init__(self,rows): self.rows=rows
    def fetchone(self): return self.rows[0] if self.rows else None
    def __iter__(self): return iter(self.rows)

class PostgresAdapter:
    """Synchronous pooled database. All wallet API calls run off the event loop.
    Uses TLS, binds values, and retains the same connection within transactions.
    """
    def __init__(self,url):
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        parsed=urlparse(url)
        if parsed.scheme not in ("postgres","postgresql") or not parsed.hostname:
            raise ValueError("DATABASE_URL PostgreSQL invalide")
        # A verified TLS connection protects credentials and wallet traffic.
        # Local CI uses an isolated service with sslmode=disable explicitly.
        local=parsed.hostname in ("localhost","127.0.0.1","postgres")
        from psycopg.conninfo import make_conninfo
        tls={"sslmode":"disable"} if local else {"sslmode":"verify-full","sslrootcert":os.getenv("WALLET_DB_CA_FILE") or ssl.get_default_verify_paths().cafile}
        if not local and not tls["sslrootcert"]:raise ValueError("Trusted CA bundle required")
        conninfo=make_conninfo(url,connect_timeout=8,**tls)
        self.pool=ConnectionPool(conninfo=conninfo,kwargs={"autocommit":True,"row_factory":dict_row},
                                 min_size=0,max_size=4,timeout=10,open=True)
        self.local=threading.local()
    def execute(self,sql,values=()):
        # SQL statements are static application strings; all values remain bound.
        sql=sql.replace("?","%s")
        con=getattr(self.local,"connection",None)
        if con is not None:
            return con.execute(sql,values)
        with self.pool.connection() as c:
            cur=c.execute(sql,values)
            return _Rows(cur.fetchall() if cur.description else [])
    def executescript(self,sql):
        with self.transaction():
            self.execute("SELECT pg_advisory_xact_lock(214730030)")
            for command in sql.split(";"):
                if command.strip():self.execute(command)
    @contextmanager
    def transaction(self):
        with self.pool.connection() as conn:
            self.local.connection=conn
            try:
                with conn.transaction():yield
            finally:self.local.connection=None
    def close(self):self.pool.close()

class WalletStore:
    def __init__(self, path=None, database_url=None):
        self.postgres=bool(database_url)
        self.lock=threading.RLock()
        if database_url:
            self.db=PostgresAdapter(database_url)
        else:
            self.db=sqlite3.connect(path or ":memory:", timeout=5, isolation_level=None, check_same_thread=False)
            self.db.row_factory=sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA busy_timeout=5000")
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS wallets(
            id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
            balance INTEGER NOT NULL DEFAULT 0 CHECK(balance BETWEEN 0 AND 1000),
            created_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS ledger(
            wallet_id TEXT NOT NULL REFERENCES wallets(id),
            request_id TEXT NOT NULL, action TEXT NOT NULL,
            product TEXT NOT NULL, delta INTEGER NOT NULL CHECK(delta != 0),
            balance_after INTEGER NOT NULL CHECK(balance_after BETWEEN 0 AND 1000),
            created_at TEXT NOT NULL, PRIMARY KEY(wallet_id, request_id)
          );
          CREATE TABLE IF NOT EXISTS entitlements(
            wallet_id TEXT NOT NULL REFERENCES wallets(id), product TEXT NOT NULL,
            acquired_at TEXT NOT NULL, PRIMARY KEY(wallet_id, product)
          );
          CREATE INDEX IF NOT EXISTS ledger_wallet_time ON ledger(wallet_id, created_at);
          CREATE TABLE IF NOT EXISTS stripe_test_orders(order_id TEXT PRIMARY KEY,wallet_id TEXT NOT NULL REFERENCES wallets(id),request_id TEXT NOT NULL,bundle TEXT NOT NULL,coins INTEGER NOT NULL,amount_cents INTEGER NOT NULL,currency TEXT NOT NULL,session_id TEXT UNIQUE,payment_id TEXT UNIQUE,checkout_url TEXT,credited INTEGER NOT NULL DEFAULT 0 CHECK(credited IN (0,1)),created_at TEXT NOT NULL,UNIQUE(wallet_id,request_id));
          CREATE TABLE IF NOT EXISTS recovery_codes(wallet_id TEXT PRIMARY KEY REFERENCES wallets(id),code_hash TEXT UNIQUE NOT NULL,created_at TEXT NOT NULL);
        """)
    def close(self):
        with self.lock: self.db.close()

    @contextmanager
    def transaction(self,owner=None,creating=False):
        with self.lock:
            if self.postgres:
                with self.db.transaction():
                    if creating:
                        self.db.execute("SELECT pg_advisory_xact_lock(214730031)")
                    if owner:
                        if not self.db.execute("SELECT id FROM wallets WHERE id=? FOR UPDATE",(owner,)).fetchone():
                            raise WalletError("wallet_unauthorized",401)
                    yield
            else:
                self.db.execute("BEGIN IMMEDIATE")
                try:
                    yield
                    self.db.execute("COMMIT")
                except BaseException:
                    self.db.execute("ROLLBACK")
                    raise

    def create(self):
        token, owner = secrets.token_urlsafe(32), secrets.token_hex(16)
        with self.transaction(creating=True):
            if self.db.execute("SELECT COUNT(*) AS count FROM wallets").fetchone()["count"] >= MAX_WALLETS:
                raise WalletError("wallet_capacity", 503)
            self.db.execute("INSERT INTO wallets(id,token_hash,created_at) VALUES(?,?,?)",
                            (owner, digest(token), now()))
        return token, owner

    def authorize(self, token):
        if not isinstance(token, str) or not TOKEN_RE.fullmatch(token):
            return None
        with self.lock:
            row = self.db.execute("SELECT id FROM wallets WHERE token_hash=?", (digest(token),)).fetchone()
            return row["id"] if row else None

    def issue_recovery(self, owner, wallet_token):
        # A recovery code is a high-entropy backup credential, never an email
        # or an easily guessed PIN. Authorization is repeated inside the lock.
        if self.authorize(wallet_token)!=owner:raise WalletError("wallet_unauthorized",401)
        code=secrets.token_urlsafe(32)
        with self.transaction(owner=owner):
            if self.authorize(wallet_token)!=owner:raise WalletError("wallet_unauthorized",401)
            self.db.execute("""INSERT INTO recovery_codes(wallet_id,code_hash,created_at) VALUES(?,?,?)
                ON CONFLICT(wallet_id) DO UPDATE SET code_hash=excluded.code_hash,created_at=excluded.created_at""",
                (owner,digest(code),now()))
        return code

    def recover(self,code):
        if not isinstance(code,str) or not TOKEN_RE.fullmatch(code):
            raise WalletError("recovery_invalid",401)
        new_token=secrets.token_urlsafe(32)
        # Locate owner, then serialize with any concurrent token/code rotation.
        with self.lock:
            row=self.db.execute("SELECT wallet_id FROM recovery_codes WHERE code_hash=?",(digest(code),)).fetchone()
        if not row:raise WalletError("recovery_invalid",401)
        owner=row["wallet_id"]
        with self.transaction(owner=owner):
            row=self.db.execute("SELECT wallet_id FROM recovery_codes WHERE code_hash=?",(digest(code),)).fetchone()
            if not row or row["wallet_id"]!=owner:raise WalletError("recovery_invalid",401)
            self.db.execute("UPDATE wallets SET token_hash=? WHERE id=?",(digest(new_token),owner))
        return new_token,owner

    def owned(self, owner):
        if not owner: return set()
        with self.lock:
            return {row["product"] for row in self.db.execute(
                "SELECT product FROM entitlements WHERE wallet_id=?", (owner,))}
    def owns(self, owner, product):
        return product in self.owned(owner)

    def status(self, owner, session_token=None):
        with self.transaction(owner=owner):
            if session_token is not None and self.authorize(session_token)!=owner:raise WalletError("wallet_unauthorized",401)
            row = self.db.execute("SELECT balance FROM wallets WHERE id=?", (owner,)).fetchone()
            if not row: raise WalletError("wallet_unauthorized",401)
            owned = self.owned(owner)
            prices = {p: min(SINGLE_PRICE,BUNDLE_PRICE-SINGLE_PRICE*len(owned)) for p in PRODUCTS if p not in owned}
            if len(owned) < len(PRODUCTS):
                prices["all"] = BUNDLE_PRICE - SINGLE_PRICE*len(owned)
            history = [dict(r) for r in self.db.execute(
                """SELECT action,product,delta,balance_after,created_at FROM ledger
                   WHERE wallet_id=? ORDER BY created_at DESC,request_id DESC LIMIT 50""", (owner,))]
            return {"demo": True, "balance": row["balance"], "owned":sorted(owned),
                    "prices":prices, "topups":{key:{"coins":v[0],"cad_cents":v[1]} for key,v in TOPUPS.items()},
                    "history":history,"has_recovery":bool(self.db.execute("SELECT wallet_id FROM recovery_codes WHERE wallet_id=?",(owner,)).fetchone())}

    def prepare_stripe_test(self,owner,bundle,key,session_token):
        if not isinstance(bundle,str) or bundle not in TOPUPS:raise WalletError("unknown_bundle")
        if not isinstance(key,str) or not KEY_RE.fullmatch(key):raise WalletError("invalid_request_id")
        if not self.postgres:raise WalletError("durable_storage_required",503)
        with self.transaction(owner=owner):
            if self.authorize(session_token)!=owner:raise WalletError("wallet_unauthorized",401)
            row=self.db.execute("SELECT * FROM stripe_test_orders WHERE wallet_id=? AND request_id=?",(owner,key)).fetchone()
            if row:
                if row["bundle"]!=bundle:raise WalletError("idempotency_conflict",409)
                return dict(row)
            pending=self.db.execute("SELECT COUNT(*) AS count FROM stripe_test_orders WHERE wallet_id=? AND credited=0",(owner,)).fetchone()["count"]
            if pending>=10:raise WalletError("wallet_limit",409)
            oid=secrets.token_hex(16);coins,cents=TOPUPS[bundle]
            self.db.execute("""INSERT INTO stripe_test_orders(order_id,wallet_id,request_id,bundle,coins,amount_cents,currency,created_at)
                              VALUES(?,?,?,?,?,?,?,?)""",(oid,owner,key,bundle,coins,cents,"cad",now()))
            return dict(self.db.execute("SELECT * FROM stripe_test_orders WHERE order_id=?",(oid,)).fetchone())

    def record_stripe_test_session(self,order_id,sid,url):
        row=self.db.execute("SELECT wallet_id FROM stripe_test_orders WHERE order_id=?",(order_id,)).fetchone()
        if not row:raise WalletError("unknown_order",404)
        with self.transaction(owner=row["wallet_id"]):
            existing=self.db.execute("SELECT session_id,checkout_url,credited FROM stripe_test_orders WHERE order_id=?",(order_id,)).fetchone()
            if existing["session_id"] and existing["session_id"]!=sid:raise WalletError("session_conflict",409)
            self.db.execute("UPDATE stripe_test_orders SET session_id=?,checkout_url=? WHERE order_id=?",(sid,url,order_id))
            return {"checkout_url":url,"credited":bool(existing["credited"])}

    def fulfill_stripe_test(self,order_id,sid,payment_id,amount_cents,currency):
        if not self.postgres:raise WalletError("durable_storage_required",503)
        row=self.db.execute("SELECT wallet_id FROM stripe_test_orders WHERE order_id=?",(order_id,)).fetchone()
        if not row:raise WalletError("unknown_order",404)
        owner=row["wallet_id"]
        with self.transaction(owner=owner):
            order=self.db.execute("SELECT * FROM stripe_test_orders WHERE order_id=?",(order_id,)).fetchone()
            if type(amount_cents) is not int or order["amount_cents"]!=amount_cents or currency!=order["currency"]:
                raise WalletError("payment_amount_mismatch",409)
            if order["session_id"] and order["session_id"]!=sid:raise WalletError("session_conflict",409)
            if order["credited"]:
                if order["payment_id"]!=payment_id:raise WalletError("payment_conflict",409)
                return False
            # Unique provider payment + one atomic credit. A return URL cannot reach this path.
            self.db.execute("UPDATE stripe_test_orders SET session_id=?,payment_id=?,credited=1 WHERE order_id=?",
                            (sid,payment_id,order_id))
            self._apply(owner,"stripe-test-"+order_id,"stripe_test_credit:"+order["bundle"],order["bundle"],order["coins"])
            return True

    def _existing(self, owner, key, action):
        if not isinstance(key,str) or not KEY_RE.fullmatch(key):
            raise WalletError("invalid_request_id")
        row = self.db.execute("SELECT action FROM ledger WHERE wallet_id=? AND request_id=?",
                              (owner,key)).fetchone()
        if row:
            if row["action"] != action: raise WalletError("idempotency_conflict",409)
            return True
        count = self.db.execute("SELECT COUNT(*) AS count FROM ledger WHERE wallet_id=?",(owner,)).fetchone()["count"]
        if count >= MAX_ENTRIES: raise WalletError("wallet_limit",409)
        return False

    def _apply(self, owner, key, action, product, delta):
        row=self.db.execute("SELECT balance FROM wallets WHERE id=?",(owner,)).fetchone()
        if not row: raise WalletError("wallet_unauthorized",401)
        balance=row["balance"]+delta
        if balance<0: raise WalletError("insufficient_coins",409)
        if balance>MAX_BALANCE: raise WalletError("wallet_limit",409)
        self.db.execute("UPDATE wallets SET balance=? WHERE id=?",(balance,owner))
        self.db.execute("""INSERT INTO ledger(wallet_id,request_id,action,product,delta,balance_after,created_at)
                           VALUES(?,?,?,?,?,?,?)""",(owner,key,action,product,delta,balance,now()))

    def credit_test(self, owner, bundle, key, session_token=None):
        if not isinstance(bundle,str) or bundle not in TOPUPS: raise WalletError("unknown_bundle")
        action="test_credit:"+bundle
        with self.transaction(owner=owner):
            if session_token is not None and self.authorize(session_token)!=owner:raise WalletError("wallet_unauthorized",401)
            if not self._existing(owner,key,action):
                self._apply(owner,key,action,bundle,TOPUPS[bundle][0])
        return self.status(owner)

    def redeem(self, owner, product, key, expected_price, session_token=None):
        if not isinstance(product,str) or product not in (*PRODUCTS,"all"):
            raise WalletError("unknown_product")
        if type(expected_price) is not int or not 1<=expected_price<=BUNDLE_PRICE:
            raise WalletError("invalid_price")
        action=f"redeem:{product}:{expected_price}"
        with self.transaction(owner=owner):
            if session_token is not None and self.authorize(session_token)!=owner:raise WalletError("wallet_unauthorized",401)
            if not self._existing(owner,key,action):
                owned=self.owned(owner)
                if product in owned or (product=="all" and len(owned)==len(PRODUCTS)):
                    raise WalletError("already_owned",409)
                price=BUNDLE_PRICE-SINGLE_PRICE*len(owned) if product=="all" else min(SINGLE_PRICE,BUNDLE_PRICE-SINGLE_PRICE*len(owned))
                if price != expected_price: raise WalletError("price_changed",409)
                self._apply(owner,key,action,product,-price)
                products=PRODUCTS if product=="all" else (product,)
                for p in products:
                    self.db.execute("INSERT INTO entitlements(wallet_id,product,acquired_at) VALUES(?,?,?) ON CONFLICT(wallet_id,product) DO NOTHING",
                                    (owner,p,now()))
        return self.status(owner)
