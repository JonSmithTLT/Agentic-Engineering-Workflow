**The independent roles' read scope, in their sandbox** (2026-11-28, the operator's priority before that day's UAT:
"first priority should be ensuring the independence of the reviewer"): the row's independence filter now holds in
containment as well as in the pack. A reviewer's, a plan assessor's and a verifier's run, contained, reads none of its
work unit's evidence records: `.aew/evidence/<unit>` is masked like the runs directory (`layout.INDEPENDENT_ROLES`,
derived from the review and verify slots; `layout.for_run`'s `work_unit`, from the launch contract), with only the
unit's check logs, AEW's own output, bound back read-only (`evidence.logs_dir`). The run judges by its pack, the
workspace with the change and the checks it runs. The launch self-test's row 7, `independent_reads`, finds the mask in
place before the harness starts, and fails a sandbox that lists a record of the unit. ADR-0009's amendment of
2026-11-28; tests in `tests/integration/test_containment.py` and `tests/integration/test_independent_reads.py`.

**What remains** (2026-11-28): the row's serving table and its sentinel tests, as before. A question for the designer,
not decided here: whether a later reviewer of the same work may see an earlier reviewer's findings once they are
closed. The records that hold them are withheld for now; finding summaries are also part of control state, which a
run's lock-free reads show, and this change does not narrow those reads.
