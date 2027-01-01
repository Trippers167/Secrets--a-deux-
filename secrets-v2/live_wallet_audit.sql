-- Owner-only read-only reconciliation. No credentials or email addresses are returned.
SELECT
  (SELECT COUNT(*) FROM live_wallet.accounts) AS accounts,
  (SELECT COUNT(*) FROM live_wallet.orders WHERE state='pending' AND created_at<now()-interval '1 hour') AS stale_pending,
  (SELECT COUNT(*) FROM live_wallet.orders WHERE state='review') AS orders_for_manual_review,
  (SELECT COUNT(*) FROM live_wallet.risk_holds) AS risk_holds,
  (SELECT COUNT(*) FROM live_wallet.accounts WHERE frozen) AS frozen_accounts,
  (SELECT COUNT(*) FROM live_wallet.accounts a WHERE a.balance<>(SELECT COALESCE(SUM(l.delta),0) FROM live_wallet.ledger l WHERE l.user_id=a.user_id)) AS balance_mismatches,
  (SELECT COUNT(*) FROM live_wallet.orders o WHERE state='paid' AND NOT EXISTS(
    SELECT 1 FROM live_wallet.ledger l WHERE l.user_id=o.user_id AND l.request_id='payment:'||o.id::text AND l.delta=o.coins
  )) AS paid_without_credit;
