**Built, slice 4 (`feat/e160-distinct-invocation`, into `feature/post-uat`): the planner staffing text and the engine's
read of `requires_distinct_invocation_from`.** The guide's staffing section (`aew guide staffing`, read on demand)
opens with `guide.planner_text`: staff a planner, a non-mutating Ticket with the planner archetype's default card,
when the work is a Story or Epic to split into Tickets or the plan would rest on code the Lead has not read (or an
investigator first), say which in the plan, then `aew plan adopt` the proposal and accept it; otherwise the Lead
writes the plan. The core's pointer to the section now names planning a Story or Epic as its trigger (+7 B on and
off, in E160's allocation in `lead-context-pool.yaml`), and `tests/unit/test_guide.py` checks the pointer in the
system text a Lead run receives and the passage in the section. The section is no longer empty when no implementer
card has a shipped skill. **Independence:** `aew.roles.distinct_from` reads `independence.requires_distinct_invocation_from`
from the archetype and the run's pinned card (a card may only add to the list, so the role card schema now allows
the key; an unknown archetype name is refused at load, `unknown_independence_role`). The `plan_assessor` card
declares `[planner]` (version 5). At submission the engine refuses a run that is one of the invocations its role
names on the same unit, the unit's recorded implementer, or the planner invocation the accepted plan was adopted from
(read from the plan record's `author`), with `VALIDATION_FAILED`, reason `not_distinct_invocation`. Each dispatch
makes a new invocation, so the refusal holds by construction today: it is tested on crafted state
(`tests/unit/test_distinct_invocation.py`), and a real adopted plan's assessor is checked to pass with the planner
read from the record (`tests/integration/test_plan_assessment_dispatch.py`). **Unverified live:** no real-model Lead
has read the new text yet. **Still open on this row:** the planner-review credit (with the designer's card question
in the 2026-11-25 note), the gate's switch-on with F8's cutover, and child-plan coverage (F35).
