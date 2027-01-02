-- What the gate_verdict migration was decided on. Read-only.
--
-- The number that matters is not the row count but the split: a row whose holdout_r2 and
-- holdout_rmse are both NULL was never evaluated by anything, so its verdict is whatever the
-- default said; a row with either populated was evaluated by something and its verdict is real.
-- Only the first bucket needs a per-row decision. It was empty on 2026-12-12.
SELECT
  CASE WHEN holdout_r2 IS NULL AND holdout_rmse IS NULL THEN 'no_gate_evidence'
       ELSE 'has_gate_evidence' END AS bucket,
  gate_verdict,
  count(*)
FROM blind_validations
GROUP BY 1, 2
ORDER BY 1, 2;
