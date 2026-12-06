Consult PR 1 (on `feature/post-uat`): the consult mode, its gate path, the `consult` and `consult_show` tools, the read that ingests and completes, and the wake (A-58 `CL-R03`).

**Built.**
- `consult` (`consult.start`, in `aew.engine.consult_ops`): one Lead transaction creates a class 0 non-mutating Ticket with `mode: consult`, writes its plan from the question and paths, accepts it, dispatches the card (investigator, researcher or planner) under `work.dispatch`'s guards and, through the typed tool, records run 1 for its supervisor. A blank or over-long question, too many paths, or a card of another archetype is refused before anything is created.
- The plan's acceptance: the operator decided on 2026-12-06 that a consult's AEW-written plan is accepted on the consult gate path without the operator's plan confirmation (`aew operator confirm plan`), since the plan is AEW's, not the Lead's. Its decision record says so.
- The gate path: the gates policy's `consult_path` (default `[execute_record]`), used for a consult at every class; `policy/consistency.py` requires it to keep `execute_record` and to name only gates a non-mutating unit can satisfy.
- `consult_show` (`consult.show`): returns the record's body framed as data (cut at 12000 characters, with `truncated`), takes the submitted record in, and completes the consult where the guard allows, in one commit. A refused ingest or completion still returns the body, with the refusal. With no record it says so and commits nothing; a finished consult is read from the archive.
- Isolation: a dependency edge naming a consult is refused (`consult_not_an_input`), and `consumed_inputs` skips consults.
- The wake: no new reason. A consult's launch contract carries `consult: true`; its digest keeps no `last_message` and its poll raises no `test_failed`. `run_ended`'s action for a consult names `consult_show`.
- The surface: `consult` is judgment-bearing (`consult_question`: the question is the Lead's), so it never auto-runs; `consult_show` is a non-progression stage, so the auto-run set stays `ticket_start` and `ticket_request_review`. Their measured context cost is E158's allocation in `lead-context-pool.yaml`: 1199 B with messaging on, within the 1200 B estimate.

**What remains** (consult PR 2 unless named):
- the steps and deadline bounds (profile, else the consult policy's `max_steps` and `deadline_s`, measured defaults), and the Lead asking for less, never more;
- the model allow-list (E164, E165);
- keeping a consult's record out of packs and derived knowledge beyond the `consumes` refusal, with the isolation tests;
- `resume`'s list of unread consults, and a cap refusal that names the unread consults holding the slots;
- the Lead's text (the guide's non-mutating section, the wait rule);
- an operator-requested review on a consult, bound to the record after the read (E159);
- a live run: nothing here has run against a real model. Unverified until a real Lead session consults and reads an answer.
