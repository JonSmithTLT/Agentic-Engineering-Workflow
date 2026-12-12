## Independent C0 quick check: Dashboard API 0.1.4 draft

**Head:** `c269ca17f8c527f4de466018d019962b362fc73e` (unpushed at review time). **Contract:**
`docs/design/dashboard-api-v1-provisional.yaml`, version 0.1.4, SHA-256
`7e60ff0e291059564e562105764e9dbacee1c4ab6faa57ea692722bf48372b0f` (matches the packet's stated digest).
**Prior review:** AMEND at `370309be`.

**Disposition: C0 ACCEPT** of the draft at the commit and digest above. Acceptance covers the contract only; it is not
production-pin or implementation approval.

### Findings from the prior review

| Finding | Status | Evidence |
|---|---|---|
| M1 approvals `where` | Addressed | `WaitingItem` now requires `g3_request` for class `g3_approval.not_found` and `aew_approvals`/null for the other approval classes, matching `attention._WHERE`. |
| m1 closed vocabularies | Addressed | `sources` and `source.name` carry `questions`, `observations`, `wis`, `missions` as unsupported; finality of each vocabulary is stated; status and notifier health use `x-known-values`. |
| m2 bounds | Addressed | All 34 bounds in the new schemas and parameters carry `x-bound-source`, naming a reports, layout or projections owner, or marked a dashboard budget with its reason. Owner constants spot-checked: 120, 8000, 200 and 4000. |
| m3 field mapping | Addressed | R5 has a field-by-field `/waiting` table and a Lead-block table, including the opaque record id, `last_answered_at`, epoch-to-UTC conversion and the pending route fact. |
| m4 damaged threads | Addressed | R4 table: a torn tail stays `live`/`sealed`/`ended_unsealed` with `truncated`; chain, seal or missing bytes are `integrity_failure`/422; `unavailable`/503 is defined. |
| m5 message facts | Addressed | Facts are `{kind, at, via?, by?}` objects with no `uniqueItems`; repeated deliveries, own times and the REPLIED_TO id array are kept. |
| m6 renumbering | Addressed | A version-allocation table records configuration reads moving to a proposed 0.1.5 and the owner records to update at adoption. |
| m7 record bodies | Addressed | The `/evidence/{id}` allowlist and `projections.scrub` rule are named, applied to the whole verified text before the byte cut, and a read-only remedy is given for truncated bodies. |
| m8 refusal status | Addressed | A reader-reason to HTTP table maps `no_body` to 404 and `report_pending_apply` to 503, with the other typed reasons. |

Nits were not re-reviewed (optional).

### Mechanism rerun at the head

- The repository's compatibility check against 0.1.3 (22 paths) and 0.1.2 (16 paths) reports no problems, and
  `compile_problems` is empty. Only `Capabilities` and `HarnessStatus` changed among existing schemas; the six new
  paths keep equal GET/HEAD status sets and parameters, bodyless HEAD and 304, and carry version 0.1.4.
- `test_dashboard_contract.py`: 43 passed, 1 failed. The failure is the acceptance-pin test (0.1.4 against accepted
  0.1.3), which is expected until acceptance is recorded.
- `test_dashboard_contract_note.py`: 16 passed.
- Schema spot checks against the readers: the approvals `where` against `attention._WHERE`; the thread fact shape
  against `coordination_ops.facts_of`; the report and thread limits against `reports` and `coordination.layout`;
  `no_body` and `report_pending_apply` against their raise sites.

### Remaining findings

None.

### CI at the exact head

Not observed: the commit is unpushed, so no run exists at this head.

Review: CLEAR at c269ca17f8c527f4de466018d019962b362fc73e
