**The follow-on from the quick check of #699 (m3) is fixed.** For a ref review escalated from a phase before RUNNING
(ASSIGNED, or a state outside the phase order such as REPLAN_REQUIRED or INTERRUPTED), `ref_review.next_step` no longer
prints the edge back to RUNNING, which the escalation guard refuses (`beyond_the_phase_left`): it prints the return to
REPLAN_REQUIRED, then a plan revision, whose dispatch pins the ref's current commit. Read from the unit's
`escalated_from` and `transitions.PHASE_ORDER`, the bound the guard itself applies. Test:
`test_a_ticket_escalated_before_running_is_never_told_to_return_to_running`, which follows the printed step and sees
the edge back to RUNNING refused. What remains on this row: the dashboard's field (after the web developer's contract
version) and the finish line's live run.
