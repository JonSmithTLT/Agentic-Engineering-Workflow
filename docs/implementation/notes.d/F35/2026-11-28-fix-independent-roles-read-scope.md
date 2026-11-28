**The independent roles' read scope, in their sandbox** (2026-11-28, the operator's priority before that day's UAT:
"first priority should be ensuring the independence of the reviewer"): the row's independence filter now holds in
containment as well as in the pack, for the run's own work unit. A reviewer's, a plan assessor's and a verifier's run,
contained, reads none of its unit's evidence records and none of its unit's coordination threads:
`.aew/evidence/<unit>` and `.aew/work/<unit>/coordination` are masked like the runs directory
(`layout.INDEPENDENT_ROLES`, derived from the review and verify slots; `layout.for_run`'s `work_unit`, from the launch
contract). Only the unit's check logs, AEW's own output, are bound back read-only (`evidence.logs_dir`); a run reads
and answers its own thread through its bridge. The run judges by its pack, the workspace with the change and the checks
it runs. The launch self-test's row 7, `independent_reads`, finds both masks in place before the harness starts, and
fails a sandbox that lists a record or thread of the unit. ADR-0009's amendment of 2026-11-28; tests in
`tests/integration/test_containment.py` and `tests/integration/test_independent_reads.py`.

**What remains** (2026-11-28): the row's serving table and its sentinel tests. Questions for the designer, not decided
here:
- whether a later reviewer of the same work may see an earlier reviewer's findings once they are closed. The records
  that hold them are withheld. Finding summaries are part of control state, and the Lead's disposition records of the
  unit's findings (`.aew/work/<unit>/dispositions/`) hold its rationale on each; a run's lock-free reads show both;
- which of a child's records a parent-scope reviewer or verifier may read. Today it reads every one, live and in
  archived bundles, the child's implementation reports and reviews included, since its pack names each child's
  accepted record by id for it to read.

A follow-on for STG-12, the generated reference: its writers family joins the constant `work_unit` of `aew doctor`'s
model-list contract (`model_list._contract`) into the supervisor's `contract.work_unit`, so `docs/reference/` lists an
`evidence/doctor` directory that `layout._withheld_evidence` never makes (that read passes no unit). The writers family
should keep a dataclass field's value to the construction that reaches the call.
