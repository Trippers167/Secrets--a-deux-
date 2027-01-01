-- Run on the isolated release database before enabling owner administration.
CREATE TABLE IF NOT EXISTS live_wallet.admin_audit (
  id uuid PRIMARY KEY,
  actor_user_id uuid NOT NULL,
  target_user_id uuid NOT NULL REFERENCES live_wallet.accounts(user_id),
  operation text NOT NULL CHECK(operation='freeze'),
  reason text NOT NULL CHECK(reason IN ('suspected_fraud','support_request','security_review')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS admin_audit_created ON live_wallet.admin_audit(created_at DESC);
-- Grant SELECT, INSERT only to the exact environment's runtime role.
-- Do not grant UPDATE or DELETE.
