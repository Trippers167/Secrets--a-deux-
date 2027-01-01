CREATE SCHEMA IF NOT EXISTS live_wallet;
CREATE TABLE IF NOT EXISTS live_wallet.release_marker (
  id boolean PRIMARY KEY DEFAULT true CHECK(id),
  environment text NOT NULL CHECK(environment IN ('production','staging','local-ci'))
);
CREATE TABLE IF NOT EXISTS live_wallet.accounts (
  user_id uuid PRIMARY KEY,
  balance integer NOT NULL DEFAULT 0 CHECK(balance BETWEEN 0 AND 1000),
  frozen boolean NOT NULL DEFAULT false,
  terms_version text,
  adult_confirmed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS live_wallet.orders (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES live_wallet.accounts(user_id),
  request_id text NOT NULL,
  bundle text NOT NULL,
  coins integer NOT NULL,
  amount_cents integer NOT NULL,
  currency text NOT NULL DEFAULT 'cad' CHECK(currency='cad'),
  state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','paid','expired','failed','review')),
  session_id text UNIQUE,
  payment_intent_id text UNIQUE,
  checkout_url text,
  created_at timestamptz NOT NULL DEFAULT now(),
  paid_at timestamptz,
  UNIQUE(user_id,request_id),
  CHECK((bundle='20' AND coins=20 AND amount_cents=199) OR
        (bundle='50' AND coins=50 AND amount_cents=499) OR
        (bundle='70' AND coins=70 AND amount_cents=699))
);
CREATE UNIQUE INDEX IF NOT EXISTS live_wallet_one_pending ON live_wallet.orders(user_id) WHERE state='pending';
CREATE TABLE IF NOT EXISTS live_wallet.ledger (
  user_id uuid NOT NULL REFERENCES live_wallet.accounts(user_id),
  request_id text NOT NULL,
  kind text NOT NULL CHECK(kind IN ('purchase','redeem')),
  product text NOT NULL,
  delta integer NOT NULL CHECK(delta<>0),
  balance_after integer NOT NULL CHECK(balance_after BETWEEN 0 AND 1000),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(user_id,request_id),
  CHECK((kind='purchase' AND delta>0) OR (kind='redeem' AND delta<0))
);
CREATE TABLE IF NOT EXISTS live_wallet.entitlements (
  user_id uuid NOT NULL REFERENCES live_wallet.accounts(user_id),
  product text NOT NULL CHECK(product IN ('couple','mixed','men','women')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(user_id,product)
);
CREATE TABLE IF NOT EXISTS live_wallet.events (
  provider_event_id text PRIMARY KEY,
  event_type text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS live_wallet.risk_holds (
  payment_intent_id text PRIMARY KEY,
  reason text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS live_wallet_orders_created ON live_wallet.orders(user_id,created_at);
