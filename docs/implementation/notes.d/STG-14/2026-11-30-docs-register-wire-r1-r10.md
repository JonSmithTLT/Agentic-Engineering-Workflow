**The operator's answers of 2026-11-30 to the designer's V-01 wire design (R7, R8 and R9a), as they bear on I-6.**

**R8: the first standing policy is issued at setup; subscription routes are not paid** (design workspace record
`2026-11-30-operator-first-standing-policy-at-setup.md`, `8ce12a0`). I6-05 (A-39) holds a paid dispatch on a route no
current standing policy covers, and I6-R02 prices one more PIN for each `ISSUE_STANDING_POLICY` a provider needs. The
operator: "yes both, issue at setup and subscriptions arent paid". What the record decides:
1. The project's first standing policy for a provider account is issued at setup, in V01-01 step 2 (configure), with
   one `ISSUE_STANDING_POLICY` PIN per provider account. It is a setup act: recorded, never counted against the
   vertical's operator budget. The next PIN for that account comes only when the operator changes its limits.
2. A route that runs on a subscription login (a flat-fee plan) is not "paid" for I6-05 and needs no standing policy.
   A per-token API-key route does.
3. #632 PR C2 may enforce I6-05 under this placement; this is the ruling C2 waited for.

The record changes no adopted text: it is a placement, and a reading of "paid" under I6-05.

**R7:** the G3 reinstall for the owner-list amendment is batched with #632 PR A3's G3 wire change, one reinstall per
host, by the operator (E390's note of this day, with the operator's words).

**R9a:** the wire's wave 1 (#632's PRs W0, A1, F1, F2, B1a, C1a, D1 and E181-R1) starts now as an exception to the
feature freeze, dormant and additive, each PR with its pin test (§1, with the operator's words).

**Cited, not implemented.** This note records the operator's rulings; it builds nothing.
