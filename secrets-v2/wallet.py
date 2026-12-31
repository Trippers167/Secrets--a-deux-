"""Server-authoritative DEMO wallet. Never accepts real money.
SQLite transactions provide atomic debits and idempotency on a single durable DB.
Production requires durable storage, account authentication/recovery and a verified payment provider.
"""
import hashlib
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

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
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()

class WalletStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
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
        """)
    def close(self):
        with self.lock: self.db.close()

    @contextmanager
    def transaction(self):
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def create(self):
        token, owner = secrets.token_urlsafe(32), secrets.token_hex(16)
        with self.transaction():
            if self.db.execute("SELECT COUNT(*) FROM wallets").fetchone()[0] >= MAX_WALLETS:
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

    def owned(self, owner):
        if not owner: return set()
        with self.lock:
            return {row[0] for row in self.db.execute(
                "SELECT product FROM entitlements WHERE wallet_id=?", (owner,))}
    def owns(self, owner, product):
        return product in self.owned(owner)

    def status(self, owner):
        with self.lock:
            row = self.db.execute("SELECT balance FROM wallets WHERE id=?", (owner,)).fetchone()
            if not row: raise WalletError("wallet_unauthorized",401)
            owned = self.owned(owner)
            prices = {p: min(SINGLE_PRICE,BUNDLE_PRICE-SINGLE_PRICE*len(owned)) for p in PRODUCTS if p not in owned}
            if len(owned) < len(PRODUCTS):
                prices["all"] = BUNDLE_PRICE - SINGLE_PRICE*len(owned)
            history = [dict(r) for r in self.db.execute(
                """SELECT action,product,delta,balance_after,created_at FROM ledger
                   WHERE wallet_id=? ORDER BY rowid DESC LIMIT 50""", (owner,))]
            return {"demo": True, "balance": row["balance"], "owned":sorted(owned),
                    "prices":prices, "topups":{key:{"coins":v[0],"cad_cents":v[1]} for key,v in TOPUPS.items()},
                    "history":history}

    def _existing(self, owner, key, action):
        if not isinstance(key,str) or not KEY_RE.fullmatch(key):
            raise WalletError("invalid_request_id")
        row = self.db.execute("SELECT action FROM ledger WHERE wallet_id=? AND request_id=?",
                              (owner,key)).fetchone()
        if row:
            if row["action"] != action: raise WalletError("idempotency_conflict",409)
            return True
        count = self.db.execute("SELECT COUNT(*) FROM ledger WHERE wallet_id=?",(owner,)).fetchone()[0]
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

    def credit_test(self, owner, bundle, key):
        if not isinstance(bundle,str) or bundle not in TOPUPS: raise WalletError("unknown_bundle")
        action="test_credit:"+bundle
        with self.transaction():
            if not self._existing(owner,key,action):
                self._apply(owner,key,action,bundle,TOPUPS[bundle][0])
        return self.status(owner)

    def redeem(self, owner, product, key, expected_price):
        if not isinstance(product,str) or product not in (*PRODUCTS,"all"):
            raise WalletError("unknown_product")
        if type(expected_price) is not int or not 1<=expected_price<=BUNDLE_PRICE:
            raise WalletError("invalid_price")
        action=f"redeem:{product}:{expected_price}"
        with self.transaction():
            if not self._existing(owner,key,action):
                owned=self.owned(owner)
                if product in owned or (product=="all" and len(owned)==len(PRODUCTS)):
                    raise WalletError("already_owned",409)
                price=BUNDLE_PRICE-SINGLE_PRICE*len(owned) if product=="all" else min(SINGLE_PRICE,BUNDLE_PRICE-SINGLE_PRICE*len(owned))
                if price != expected_price: raise WalletError("price_changed",409)
                self._apply(owner,key,action,product,-price)
                products=PRODUCTS if product=="all" else (product,)
                for p in products:
                    self.db.execute("INSERT OR IGNORE INTO entitlements(wallet_id,product,acquired_at) VALUES(?,?,?)",
                                    (owner,p,now()))
        return self.status(owner)
