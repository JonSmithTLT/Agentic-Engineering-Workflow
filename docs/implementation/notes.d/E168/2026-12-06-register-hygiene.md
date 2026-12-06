**Follow-on from the quick check of #699 (m3), tracked here.** `ref_review.next_step` prints the edge back to RUNNING for
an ESCALATED Ticket whatever state it was escalated from, but the escalation guard admits that edge only when the Ticket
left RUNNING or a later phase: escalated from ASSIGNED, REPLAN_REQUIRED or INTERRUPTED, the printed command is refused
`GATE_UNSATISFIED` (`beyond_the_phase_left`), a typed refusal that names the alternatives, so nothing unsafe follows.
The fix reads the unit's `escalated_from` and prints the return only where the guard admits it, otherwise the step that
state allows. It is done by this row's next change.
