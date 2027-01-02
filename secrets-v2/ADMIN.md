# Console propriétaire

Only the isolated staging deployment can mount /admin in this version. Configure
STAGING_ADMIN_USER_ID to the verified owner's
Neon Auth UUID, as a server-side environment variable. Do not commit the owner's ID.
Keep it absent from public demo deployments. Authentication uses the existing signed
short-lived Neon Auth JWT, checks the exact subject and verified active identity server-side.

Apply owner_admin_schema.sql to the isolated database first; grant SELECT and INSERT
on live_wallet.admin_audit only to the appropriate runtime role (sad_staging_runtime
or sad_live_runtime). No update/delete grant. Existing wallet privileges handle the
atomic, audited freeze. No automatic thaw, coin minting, ledger changes, refund issuance
or personal game data is exposed. Refunds are performed in Stripe; the signed webhook
marks the order for review and freezes affected accounts. Do not unfreeze an account
until its payment and entitlements are reconciled and an authorized process exists.

The admin console displays amounts recorded paid excluding open review cases, not
Stripe settlement/net revenue, and shows test/production clearly. A frozen wallet's
balance remains recorded but cannot be spent. Access should be verified from an owner
session and non-owner session before go-live. The test admin may use its test wallet
identity. Production mounting is intentionally disabled until a dedicated owner MFA
identity is enforced and a reviewed reconciliation procedure exists.

## MFA rehearsal (required)

Set STAGING_ADMIN_MFA_ROOT to a random server-generated secret of at least 32 characters.
Set STAGING_ADMIN_MFA_SETUP_CODE to an independent random setup value of at least 16 characters.
Apply admin_mfa_schema.sql to the staging database; grant SELECT, INSERT and UPDATE only on
enrolled,last_counter,attempt_window,attempts to sad_staging_runtime. No deletion privilege.
The owner signs in with their existing verified Neon identity, manually enters the
setup value from Render, and adds the one-time displayed Base32 seed to a time-based
authenticator. The first TOTP completes enrollment. Then setup is disabled in the
database and the setup variable can be removed safely. No seed or code is stored in
the database or logged. All admin data and actions require a 10-minute, JWT-bound
MFA proof; subsequent successful unlock invalidates the old proof. A TOTP counter
cannot be reused and five attempts per five minutes are allowed, across restarts.
Keep a secured backup of the authenticator. Lost-device recovery must be a separate
verified owner process; never add an ordinary passwordless bypass. Production remains
off until its separate verified owner and credentials, legal requirements and release
checks are complete.
