-- Run only on the isolated staging branch. Role has no login until release.
CREATE ROLE sad_staging_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT USAGE ON SCHEMA live_wallet TO sad_staging_runtime;
GRANT SELECT ON live_wallet.release_marker TO sad_staging_runtime;
GRANT SELECT, INSERT ON live_wallet.accounts TO sad_staging_runtime;
GRANT UPDATE (balance,frozen,terms_version,adult_confirmed_at) ON live_wallet.accounts TO sad_staging_runtime;
GRANT SELECT, INSERT ON live_wallet.orders TO sad_staging_runtime;
GRANT UPDATE (state,session_id,payment_intent_id,checkout_url,paid_at) ON live_wallet.orders TO sad_staging_runtime;
GRANT SELECT, INSERT ON live_wallet.ledger,live_wallet.entitlements,live_wallet.events,live_wallet.risk_holds TO sad_staging_runtime;
GRANT USAGE ON SCHEMA neon_auth TO sad_staging_runtime;
GRANT SELECT (id,"emailVerified",banned) ON neon_auth."user" TO sad_staging_runtime;
