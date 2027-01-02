-- Staging-only. Neither TOTP keys nor OTPs are stored here.
CREATE TABLE IF NOT EXISTS live_wallet.admin_mfa (
 user_id uuid PRIMARY KEY,
 enrolled boolean NOT NULL DEFAULT false,
 last_counter bigint NOT NULL DEFAULT -1 CHECK(last_counter>=-1),
 attempt_window bigint NOT NULL DEFAULT 0,
 attempts smallint NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5)
);
-- Grant SELECT, INSERT and UPDATE only on enrolled,last_counter,attempt_window,attempts.
