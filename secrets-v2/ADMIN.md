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
