# ADR-0006 — Role archetypes (authority classes) and Role cards (catalog)

- **Status:** Accepted (M1, step 8b). Operator clarification, 2026-09-25. Amended for M2 (2026-09-27) and M3 (2026-09-29).
- **Spec basis:**
  - WC §5: roles are reusable execution templates with authority and context contracts.
  - WC §5.8: specialists supply guidance *within another role* and create no parallel authority.
  - WC §6: authority model.
  - WC §7: review and verification are gates, not synthetic Tickets.
  - WC §15.3: skills are separate from roles.
  - WC §16.6: capability grants may be narrowed.
  - KC §20: project customization may not weaken invariants.
- **Nature:** An implementation clarification inside the frozen architecture. It adds no new authority semantics.

## Decision

**Archetypes** are the authority classes, built into AEW (`aew/role-archetype/v1`). There are eight: `lead`, `investigator`, `researcher`, `planner`, `implementer`, `reviewer`, `verifier` and `frontier_advisor`.

- Authority, meaning which engine operations and evidence kinds a credential may use, is enforced in code and keyed by archetype only.
- The archetype YAML documents that authority and declares its capability ceiling (whether it may mutate source).
- A test keeps the documentation and the code in agreement.
- **Specialist is not an archetype** (WC §5.8). Specialist expertise is what a card adds.

**Role cards** are concrete team roles (`aew/role/v1`), such as C Engineer, Security Reviewer or Vulnerability Triager. A card `extends` exactly one dispatchable archetype and may add or narrow the following:

- `purpose`, `use_when`, `responsibilities`;
- `skills` (how the work is done; resolved by the harness);
- `required_capabilities` / `optional_capabilities`;
- `required_knowledge` (logical knowledge names);
- `outputs` — named refinements of the archetype's evidence kind, never new authority-bearing artifacts;
- `specialty` (reviewer cards), which satisfies `review_<specialty>` gates;
- `restrict` — narrowing only: operations, checks, paths. Each restriction must be a subset of what the archetype allows.

**Enforced escalation rules** (validation happens at catalog load and again at dispatch):

- `extends` must name a dispatchable archetype. `lead` and `frontier_advisor` cannot be extended by cards in M1.
- Cards cannot declare `authority`, `allowed_operations`, `persistent`, transitions or completion. The schema rejects unknown keys.
- `restrict.operations` must be a subset of the archetype's engine operations.
- A card cannot request capabilities above the archetype's ceiling; for example, a non-mutating archetype may not ask for `source_mutation`.
- Invocations are authorized by **archetype only**. The card's id, source and sha256 are pinned on the invocation, so editing a project card never changes an in-flight invocation.

**Catalogs:**
- AEW's built-in deck (`aew/roles/cards/`) is generic: `python_engineer`, `c_engineer`, `code_reviewer`, `security_reviewer`, `verifier`.
- Each project may add a catalog (`.aew/roles/*.yaml`, referenced from the manifest). IDs must be unique across both catalogs; a collision is a validation error and never silently shadows a built-in card. Domain cards (for example a security-research project's Vulnerability Triager or VR Analyst) live in the project catalog.

**Ticket role plan (Lead-owned control state; operator implementation notes 2026-09-25):**

```yaml
role_plan:
  execute: [{card: c_engineer, selected_by: lead}]
  review:  [{card: c_reviewer, selected_by: lead},
            {card: security_reviewer, selected_by: policy}]   # guardrail trigger
  verify:  [{card: verifier, selected_by: workflow}]         # default for a required gate
  forbidden: [{card: python_engineer, selected_by: operator, reason: "..."}]
```

- **Multiple cards per gate.** Every planned review/verify card is its own gate (`review_card:<id>`, `verify_card:<id>`), satisfied only by a passing result from an invocation that used that card, on the current snapshot. Ingest keeps the Ticket in REVIEW_PENDING/VERIFY_PENDING until every planned card has passed. Review and verification stay gates on the Ticket (WC §7); a standalone review Ticket is used only when the review is itself substantial work.
- **Selection precedence:**
  1. non-waivable policy and guardrail requirements (computed, cannot be removed; a forbidden card that policy requires is a conflict error);
  2. operator constraints (pins, forbids), which the Lead may replace only with a reason and a decision record;
  3. Lead selection;
  4. workflow defaults fill any required gate with no card (the archetype's `default_card`).

  The engine stores the plan and computes the *effective* plan; `aew work roles <T>` shows both.
- **`use_when` is advisory.** It is metadata for Lead/Planner reasoning, shown in catalog listings and the Lead's pack. It never dispatches anything; mandatory cards come only from policy.
- **Operator attribution limit.** `selected_by: operator` recorded through the Lead is attribution, the same as `authority accept --decided-by operator`: the engine cannot prove a human made it (ADR-0005 threat model). A follow-up can require the terminal operator channel for operator pins.

**Capability tiers (note 3).**
- *Authority-sensitive* capabilities must lie within the archetype's envelope: `source_mutation`, `control_state_mutation`, `integration_control`, `publication`, `verification_failure_classification`, `plan_acceptance`, `work_state_transition`. Only `implementer` has `source_mutation`; no dispatchable archetype has the others.
- *Ordinary* read/analysis capabilities (`binary_analysis`, `call_graph_query`, `relationship_discovery`, …) come from the card. Availability against the workbench profile is resolved in M6; until then they are recorded and listed in the pack as *requested, resolution pending*.

**Identity pinning (note 4).** Each invocation records `card: {id, version, source, sha256, content}`, and evidence records `producer.role_card`. Packs regenerate from the pinned content, so editing a card later never changes a historical invocation or its pack.

**Composition:** Invocation = Role card + Ticket assignment + Skills + resolved project knowledge + capability grants + context pack + invocation credential.

## M1 scope versus later

- **M1:**
  - the schema split;
  - built-in archetypes and cards;
  - the project catalog;
  - validation and escalation rejection;
  - `aew role list/show/validate`;
  - `aew invoke create --card`;
  - the Ticket role plan (`aew work roles`);
  - cards in packs;
  - specialty reviews via reviewer cards.
- **Later:**
  - M2: dispatching investigator/researcher/planner cards (the non-mutating Ticket path, with discovery and research evidence).
  - Per-card output-contract payload schemas. The evidence `contract` and `payload` fields are reserved now.
  - M3: skill loading by harness adapters.
  - M6: capability resolution against providers.

## Amendment 2026-09-26 — independent review (M4, M7, N1)

- **Gates count only ingested reports (M4).**
  - Review gates (`review_*`, `review_card:*`) and verification gates (`verification_*`, `verify_card:*`) are satisfied only by reports the Lead has **ingested**: their id and sha256 are pinned in the Ticket's accepted evidence refs. That set includes the report being ingested in the same transaction.
  - A sealed submission that was never ingested, or whose bytes changed, satisfies nothing. One ingest therefore cannot retire another required report that still awaits its own ingestion checks and bookkeeping. The Ticket stays in REVIEW_PENDING or VERIFY_PENDING until every planned card has been *ingested* and has passed.
  - `local_checks` and `self_review` keep counting the implementer's submissions. Their acceptance is the Lead's RUNNING → REVIEW/VERIFY transition, which pins the evidence it relied on.
- **Operator pins are recorded and enforced (M7).**
  - Staffing a card that is already in the plan now updates it. `--by operator` sets `selected_by: operator` and the requested pin, and records a decision. A Lead re-selecting an operator-pinned card leaves the operator's constraint intact.
  - Dispatch honours pins, whether the card is chosen explicitly (`invoke create --card`) or implicitly. In the `execute` slot, which holds one card, only an operator-pinned card may be dispatched. Any other card is refused, and an override goes through `aew work staff --reason` as a recorded decision, as the selection-precedence rule requires.
  - Pinned review/verify cards are enforced as required gates (`plan_gates`), so dispatching an additional card in those slots never bypasses them.
  - Operator attribution recorded through the Lead remains attribution, not proof (see above).
- **`restrict.paths` is deferred (N1).**
  - The M1 card schema accepts `restrict.operations` and `restrict.checks` only. A card declaring `restrict.paths` is rejected (fail closed), and the "paths" in the Role-cards bullet above is not yet available.
  - In M1, path limits come from the Ticket's declared scope paths and the guardrail policy (protected/generated paths, `outside_ticket_scope`).
  - Card-level path restriction is **Designed**. It needs enforcement at check/guardrail time and is recorded in `implementation-status.md`.

## Amendment 2026-09-27 — M2: dispatchable read-only archetypes (ADR-0008)

- **Investigator, Researcher and Planner are dispatchable.** `DISPATCHABLE_IN_M1` is replaced by per-slot rules:
  - The execute slot of a non-mutating Ticket accepts only cards extending `investigator`, `researcher` or `planner` (`NON_MUTATING_EXECUTORS`).
  - The execute slot of a mutating Ticket stays implementer-only.
  - Parents have no execute slot. Their review and verify slots take reviewer and verifier cards.
- **Three generic built-in cards.** `investigator`, `researcher` and `planner` become the archetypes' `default_card`s.
- **Default executor.** The workflow-default executor of an unstaffed non-mutating Ticket is the `investigator` card.
  - Dispatch records it as `selected_by: workflow-default` and pins `expected_kind: discovery_record`, so the choice is explicit and visible.
  - Research and planning Tickets must be staffed: `work create --card`, `work staff --execute`, or `work dispatch --card`.
- **Operations.** Engine operations and the archetype YAML are extended together, and the equality test still holds:
  - investigator: `check.run`, `submit.discovery_record`, `context.read`;
  - researcher: `submit.research_record`, `context.read`;
  - planner: `submit.plan_proposal`, `context.read`.

  None of them can submit another archetype's kind, drive control state, accept a plan or mutate source (`OBSERVATION_MUTATED`).
- **Unchanged.** Selection precedence, `use_when` (advisory), operator pins (enforced in the execute slot, including for non-mutating Tickets), forbids and escalation checks. No archetype is added.
- **Specialist remains a card modifier.** Substantial audit work, such as a security audit or a performance characterization, is a non-mutating Ticket executed by an investigator-based card. Routine review and verification remain gates (WC §7).

## Amendment 2026-09-29 — M3: skills and capabilities projected into a harness (ADR-0009)

The M1 note "M3: skill loading by harness adapters" is resolved as follows. No archetype, card field or authority rule changes.

- **A card's skills and capabilities reach the harness as projection, never as authority.** The adapter turns the pinned card into the harness's own configuration: a system text and a permission rule set. Authority is still enforced by the engine and keyed by archetype only. Harness permissions are defense in depth.
- **Skills (WC §15.3, §16.10).** A harness may expose only the skills it actually provides for the card; everything else is denied.
  - **M3 provides none.** The OpenCode projection denies `skill` except for skills the harness provides, and disables OpenCode's compatibility plugin, so the operator's own `~/.claude` or `~/.agents` skills never load.
  - A card's requested skills are therefore recorded per run as `requested`, `exposed` and `unavailable`, and the system text names the unavailable ones and tells the model to proceed without them and say so.
  - Making skills reachable is future work: the operator's skills in `docs/skills/`, resolved through the capability registry (M6), and disclosed progressively (`future-work.md` D3, F12, F13).
- **Capabilities.** Only one ordinary capability changes the projection in M3: `documentation_lookup` opens web fetch and search; otherwise both are denied. `source_mutation` remains the implementer's alone, and maps to OpenCode's `edit`. Other capabilities stay "requested, resolution pending" until M6.
- **Nested delegation stays closed.** OpenCode's `subagent` is denied for every role, and any session other than the run's own is recorded as `foreign_sessions`. Allowing bounded harness-native orchestration under a capability grant is designed (`docs/design/proposals/capability-discovery-and-progressive-disclosure-design-v0.1.md` §8; `future-work.md` F7, F13), not implemented.

## Amendment 2026-09-30 — plan assurance binds the role plan (operator UAT)

In the operator's acceptance session, an accepted plan promised independent review and verification, but a plan was free text and the non-mutating Ticket's policy path required neither. AEW would have accepted the record on its executor's own result; the Lead noticed and staffed the review by hand. Operator decision (P0 before the M3 freeze): **required and explicit**.

- **Every plan revision declares its assurance.** `aew plan propose` and `aew plan adopt` take `--review <card|default>` and `--verify <card|default>` (repeatable; `default` is the archetype's `default_card`), or `--assurance none`. Without one of them the command is refused, naming the options. The declaration is stored in the plan record (`assurance`, additive to `aew/plan/v1`) and in the unit's plan entry. Cards are validated at proposal against the slot (`Roles.slot_ok`) and the unit's forbidden list.
- **Acceptance binds it.** `aew plan accept` puts each declared card into the role plan with `selected_by: plan`, `pinned`, `plan_revision: N` (or marks an existing entry for the same card with `plan_revision`). Each becomes a required gate through the existing `plan_gates` (`review_card:<card>`, `verify_card:<card>`), sourced "accepted plan vN".
- **Only a new plan revision changes it.** `aew work staff --remove` or `--forbid` of a plan-bound entry is refused. Accepting a later revision releases the earlier revision's entries (a Lead's or operator's own entry for the same card stays, without the plan binding) and binds the new declaration.
- **A revision replaces only the plan it was proposed against** (added 2026-10-01, AEW-Lead review of the M3 tag). `aew plan accept` refuses a revision whose recorded `supersedes` is not the plan accepted now, asking for a new revision. Before this, an older proposal accepted after a newer plan rebound its own (possibly empty) assurance, dropping the newer plan's gates, and a revision proposed before an acceptance escaped the reason a supersession needs.
- **No new semantics beyond that.** The gates, their evaluation and the precedence of operator pins are unchanged; plans accepted before this amendment carry no declaration and bind nothing. Archetype authority is unchanged.
- Regressions: `tests/regression/test_uat_2026_09_30.py`. The wider plan-assurance design (`future-work.md` F14) remains post-M3.


## Amendment 2026-10-06 — a decision recorded as the operator's needs the operator (operator decision)

The operator's rule: **"if my name is attached to it, I should have actually approved."** This closes the operator attribution limit (Decision, above), for this ADR's `selected_by: operator` and for ADR-0005's `authority accept --decided-by operator`.

- **The terminal confirms it.** `aew work staff --by operator`, `aew authority accept --decided-by operator` and (since
  the policy pin, PR #118) `aew manifest adopt` ask the operator to type back a one-time code at their own controlling terminal (`operator.authorize`, the channel `lead takeover` and `integrate breaker reset` already use), before anything runs. With no terminal they are refused (`OPERATOR_AUTHORIZATION_REQUIRED`) and nothing is recorded. The engine also refuses an operator-attributed record that does not carry the prompt's `authorized_by: operator-tty` (`operator.require_operator_attribution`), and the decision record keeps it. That check only catches a caller that did not ask; the guarantee is the CLI's prompt and the broker's refusal, since an in-process Python caller could supply the record itself.
- **A Lead session cannot ask.** The Lead broker refuses `--by operator` on `work staff`, before anything runs (`lead_broker.OPERATOR_ATTRIBUTED`). The Lead's own staffing is unchanged. `authority accept` and `reject` are operator-only in a Lead session altogether (PR #103).
- **Prompts stay rare.** Only a record attributed to the operator prompts. The Lead's own decisions never do. A mechanism that needs no terminal, for an operator who is away, is F15.5's operator capability (register F15.5).
- Tests: `tests/integration/test_authority.py` (refused without the terminal, at the CLI and the engine; nothing recorded; `test_adopting_needs_the_operator_at_their_terminal_whatever_the_credential`, `test_a_missing_required_policy_file_is_never_adopted`) and `tests/unit/test_lead_reachability.py` (the broker's refusal); the pin itself: `test_a_policy_edit_after_a_transaction_began_is_never_used_by_it`, `test_an_unadopted_execution_policy_edit_trusts_no_git_driver`, `tests/integration/test_context_packs.py::test_a_pack_quotes_only_the_adopted_guardrails`.

## Amendment 2026-11-05 — skills reach workers, by the card's fit (register E127)

The designer's rulings of 2026-11-03 (§3) and 2026-11-04 ("skills by fit"), after the operator's "deliver the four" and "go with fit". This replaces the M3 amendment's "M3 provides none". Skills stay technique, never authority (this ADR's archetype rule): no gate, evidence or state reads them, and a card's lists grant nothing.

- **AEW's own install, not a project catalog.** Four skills ship as package data (`src/aew/skills/shipped/`), with a manifest of hashes over their allow-listed files (`aew.skills`). A project cannot add, replace or override one (`HEB-01.i`, `CAPR-05`). A card names a skill only by id, which resolves by manifest lookup, never by joining it to a path, so a project card can name shipped skills and add no text. The package copy changes only by a pull request that re-hashes the manifest. The manifest is an interim lookup: `CAPR-B6` stays open, and the register absorbs it when that settles.
- **Every shipped skill is labelled `unevaluated`.** The operator released them for the personal alpha only. This departs, for the alpha, from the install UX's "only when accepted/qualified", HNI-11 and F18's per-pin qualified surface. Qualification is owed before anything beyond the alpha.
- **The allow-list:** `SKILL.md`, `references/` and `examples/`. `evals/` never ships. Nothing else sits at the root the harness scans, since OpenCode would make a stray `*.md` there, or a nested `SKILL.md`, a skill of its own.
- **A second list on the card, `optional_skills`** (`role.schema.json`). `skills:` stays "load these"; `optional_skills` is what a run may load when its task matches. A name in both counts as `skills:`. It is fit, not a boundary: nothing is listed unless a card names it. Where a skill turns out to be a provider, that reverses `CAPR-06`'s default, which is the operator's "go with fit".
- **`launch.skills`, per run:** `requested` (the card's `skills:`, as before); `offered`, new (`optional_skills` beyond `skills:`); `exposed`, **widened**, which changes the M3 amendment's meaning: `(requested ∪ offered) ∩ provided`, where provided means shipped and matching the manifest; `unavailable`, unchanged in meaning (what `skills:` asked for and did not get); `reasons`, new (`{name: why}` for anything in either list that is not exposed: `not_shipped`, `hash_mismatch`, `outside_allow_list`, `copy_failed`); `delivered`, new (`name`, `version`, `sha256`, `label`, and the `SKILL.md` size in `bytes`, for what the run could reach); `copy` (`read_only_bind` or `rules_only`). The plan is decided once, in the launch contract, so the copy, the rules, the record and `aew harness config` agree. A missing or mismatched skill never fails a run.
- **The copy.** The supervisor copies only exposed skills, only the manifest's files, re-hashed, into the run's own `harness/skills` before its sandbox exists. On Linux the layout binds that folder read-only and adds it to the self-test's protected paths. Windows has no bind, and the record says `rules_only`.
- **The projection (OpenCode).** One `skills` entry, the copy's absolute path as a string (an object entry loads nothing, silently). `skill allow <id>` for each exposed skill, with everything else denied, OpenCode's built-ins included. On every platform the copy gets two rules together: `external_directory allow <copy>/*` so `read` reaches `references/`, and `edit deny <copy>/*`, since the read grant alone let a model write to an unbound copy.
- **What the agent is told.** The pack carries the card's pinned lists. Its "Skills to load" line is unchanged, and a card with `optional_skills` beyond `skills:` gets the conditional line "Optional skills (load one only if the `skill` tool lists it and your task matches)". The pack renders nothing from the manifest, so a re-hash between dispatch and relaunch never refuses a relaunch. The system text says what this run really has, in separately conditioned clauses: load the card's shipped `skills:` unless a description excludes the task, the other skills the tool lists, and the `skills:` it does not provide. The pack's `sources` pin each shipped `skills:` name by version and hash, never the optional ones.
- **`loaded`: a narrow exception to "never its inputs or outputs"** (ADR-0009's run result; M3-D3). Beside `tools_called`, a run's result has `loaded: {id: count}`, counting completed `skill` calls of an exposed id, and `skill_other: n` for every other `skill` call, whose id is never stored, since a model writes it. Their sum is `tools_called["skill"]`. It is telemetry: nothing reads it as a gate, evidence or state. It says loaded, not used. Any failure reading it leaves both absent and never reaches the run. No snapshot, or a truncated one, reads as unknown, never empty. `events.jsonl` keeps its own rule.
- **The Lead** is told to staff the implementer by the change's language, derived from the built-in cards and the install (`guide.staffing_text`). The Lead's own route takes no skills: it has no card.
- Tests: `tests/unit/test_skill_delivery.py`, `tests/unit/test_opencode_units.py`, `tests/unit/test_containment_layout.py`; the live regression test on Linux is `tests/live/test_skills_live.py`.

## Amendment 2026-11-11 — the specialist reviewers' skills ship (register E142)

The operator's 2026-11-04 decision to serve the two skills the role cards already requested, and the pointer rule inside a skill (operator, 2026-11-10, decision record `2026-11-10-operator-lead-context-budget.md`: the pack says what the worker is doing, the skill says how).

- **Six skills ship, not four:** `security-review` and `c-review` join the 11-05 amendment's four, under the same manifest, allow-list and `unevaluated` label. `security_reviewer` and `c_reviewer` need no card change: their `skills:` named these all along, and their runs go from "does not provide" to delivered. Every built-in card's `skills:` now ships, and a test keeps it so.
- **The pointer rule inside a skill.** `SKILL.md` is the always-read core of how to do the task; detail read only when the task needs it moves, verbatim, to `references/` and `examples/`, each with a "when X, read Y" line where it was. Both skills ship their candidate text split this way: `security-review`'s cryptography, secret-lifetime and untrusted-input steps (which its own procedure applies "only where the changed path implicates those properties"), and `c-review`'s C++ lifetime step and its defined-behavior, concurrency and ABI step. Their examples move to `examples/good/` and `examples/bad/`. The split is unmeasured: no model has run either skill.
- Tests: `tests/unit/test_skill_delivery.py` (the six, every requested skill shipped, the two reviewers' delivery, and every link in a shipped skill reaching a shipped file that `SKILL.md` links).

## Amendment 2026-11-24 — the first batch of the other candidate skills (register E136)

The operator's 2026-11-04 "Yes, serve them", unfrozen 2026-11-11 ("yes serve the skills"): the other candidate skills ship unevaluated, as `optional_skills` on the cards they fit, in explicit re-hash pull requests batched as each clears the per-skill public-text check. Fit is the Lead's reading, judged in each pull request's review.

- **Eight skills ship:** `codebase-investigation` and `debugging-root-cause-analysis` join E142's six, under the same manifest, allow-list and `unevaluated` label. They are the two of E136's list whose text is already public in this repository (`docs/skills/candidates/`). Each ships its candidate `SKILL.md` and `examples/` verbatim, without `evals/` and without the `SKILL.md`'s Evaluation section, which links only `evals/` (evaluator material is never a runtime resource: `docs/skills/specification.md`). Neither needed the pointer rule's split: each is one always-read procedure with its examples already behind a link.
- **Offered, never requested.** `codebase-investigation` goes on `investigator` and `planner`; `debugging-root-cause-analysis` on `investigator`, `engineer`, `python_engineer` and `c_engineer`. A card's `skills:` loads in every run of it, so a foundational skill there waits for its cost to be measured (E136); none of the five cards' `skills:` changes, and the pack's `sources` pin nothing new. Each card's version moves (`engineer` to 3, the others to 2), so a pinned invocation keeps the card it ran with.
- **The Lead's staffing line** is derived from the default implementer card's optional skills (`guide.staffing_text`), so it now names `debugging-root-cause-analysis` too; `docs/guides/lead-guide.md` is re-rendered.
- Tests: `tests/unit/test_skill_delivery.py` (the eight; each card of the batch is offered and delivered its skills and requests none of them; no other card is offered them; the link test reads no link inside code).

## Amendment 2026-11-25 — the Lead's own skills (register E161)

The operator's decision of 2026-11-06, more leeway for the Lead (items 6 to 8), and the designer's decision of the same day on the Lead's skills and MCP servers, (a); the operator reconfirmed on 2026-11-25 that the Lead should have the delivery mechanism the roles it staffs have. This replaces the 11-05 amendment's "The Lead's own route takes no skills: it has no card."

- **A `lead` list in AEW's skill manifest, not on an archetype.** The Lead has no card, so the manifest holds its list (`aew.skills.lead`), and the same `aew.skills.plan` that decides what a run is exposed decides what the Lead is, with every id optional: `offered` is the list, `exposed` what of it ships and matches the manifest, `reasons` why any other is not. Nothing else is new: the shipped folder, the manifest entries with label, hash and source, `aew.skills.check` and `aew.skills.deliver` are E127's.
- **Three skills ship for it, now eleven in all:** `engineering-planning`, `requirements-clarification` and `delegation-handoffs`, each optional, `unevaluated`, released for the personal alpha only. Each ships its public candidate's `SKILL.md` and `references/` byte for byte, without `evals/` (no `SKILL.md` links one). Each ships once: a role card that later offers one of them (E136's next batch) reads the same shipped copy.
- **The copy** is each start's own: `aew.skills.deliver` into `skills` in a folder the host makes for that start, beside the Lead's state and never in it (`.aew/local/harness/lead-skills/<start>/skills`), once the seat is held, for both routes. An earlier start's copy is removed then. The contained Lead's layout binds the copy read-only and protects it, as a run's, after checking it again. `aew.skills.deliver` never follows a link: a folder that is one, or whose parent is one, is left as it is and its skills report `copy_failed`, and only what `lstat` shows to be a directory is removed. `--print-config` names the folder as `<start>`.
- **The contained Lead** is offered only that copy: one `skills` entry (its absolute path), `skill allow <id>` for each exposed id after a `skill deny`, the compatibility plugin off, and the copy readable and never editable (`external_directory allow` and `edit deny` on it, together, as a run's).
- **The Lead that is not contained** (Windows, or a weaker run the policy allows) gets the same entry and allows beside the operator's own skill sources, which stay: every other skill id stays at the Lead's `ask`, and the compatibility plugin stays on.
- **What it is told.** One line of the Lead's system text names the exposed ids, from the plan as delivered (`projection.lead_skills_text`); not contained, it adds that the operator's own skills are listed beside them and ask first.
- **What is recorded.** The Lead session's `label.json` holds `skills`: the plan as delivered, with each skill's version, hash, label and `SKILL.md` size, and `copy` (`read_only_bind` or `rules_only`). Which of them the Lead loaded is not in that record: a run's `loaded` is read from its private server at teardown, and the Lead's server ends with its TUI. The live test counts the Lead's loads with the same function (`adapter.skill_loads`), and measures the listing's and a loaded body's cost (register E161, its note).
- **No MCP servers beyond AEW's own for the Lead in the alpha** (the operator, item 7): the Lead's configuration declares only `aew-lead`; an uncontained Lead keeps the operator's own servers, and the contained Lead leaves them out, as before.
- Tests: `tests/unit/test_lead_skills.py` (the list and its plan; exactly the list offered in both modes; every other id denied and the plugin off when contained; the operator's own at `ask` when not; the text derived from the plan; the copy in each start's own folder, a link never followed, a changed copy never bound, a failed copy and the record; no role card offered a skill it does not name; no MCP server but AEW's own), `tests/unit/test_skill_delivery.py` (the eleven), `tests/unit/test_containment_layout.py` (each start's copy is in a folder of its own, bound read-only and reached by no writable bind), `tests/integration/test_lead_contained_session.py` (the contained Lead's copy bound read-only, in its record), `tests/integration/test_opencode_lead.py` (`--print-config` copies nothing; the uncontained route on Windows). The live check, on Windows, of the absolute `skills` path and a colliding id is `tests/live/test_lead_skills_live.py`; its model test runs on a keyed, paid model the operator approves for that run.

## Amendment 2026-11-25 — the second batch: planning and testing (register E136)

The operator's mapping of 2026-11-25 for E136's planning and testing group, under the 11-24 amendment's terms: unevaluated, alpha only, `optional_skills` and never `skills:`, each skill after its public-text check.

- **Two more skills ship:** `test-design` and `mechanical-enumeration`, under the same manifest, allow-list and `unevaluated` label. Each ships its public candidate's `SKILL.md` and `references/` byte for byte, without `evals/` (no `SKILL.md` links one). `engineering-planning` and `requirements-clarification` already ship for the Lead (the E161 amendment above): the cards offer the same shipped copy, and nothing of theirs is re-hashed. What ships is what the manifest lists (`aew.skills.shipped`); no count is restated here.
- **Offered, never requested.** `engineering-planning` on `planner`; `requirements-clarification` on `planner` and `investigator`; `test-design` on `engineer`, `python_engineer`, `c_engineer` and `verifier`; `mechanical-enumeration` on `investigator`, `code_reviewer` and `verifier`. No card's `skills:` changes, so the pack's `sources` pin nothing new. Each of the seven cards' versions moves by one (`engineer` and `code_reviewer` to 4, the five others to 3), so a pinned invocation keeps the card it ran with. `verifier` and `code_reviewer` get an `optional_skills` list for the first time.
- **The Lead's staffing line** is derived (`guide.staffing_text`): every implementer card now offers `test-design`, so the sentence naming what every implementer card offers names it too, and `docs/guides/lead-guide.md` is re-rendered.
- Tests: `tests/unit/test_skill_delivery.py` (what ships; each card of the batch offered and delivered its skills and requesting none; every built-in card offered exactly its mapped skills and nothing else); `tests/unit/test_containment_layout.py` (a skills folder that is a link is never bound) and `tests/integration/test_lead_contained_session.py` (a Lead copy changed after delivery is never bound and its record says `copy_failed`), the two tests #565's quick check left owed (E161).

## Amendment 2026-11-26 — the third batch: writing, and the reviewer's languages (register E136, E167)

What the adopted skills design already places, under the 11-24 amendment's terms (unevaluated, alpha only, each skill after its public-text check). The sources are the designer's decision of 2026-11-06 on the Lead's skills and MCP servers, and documents and branch reviews as work (v2): its (c), which the operator placed in the alpha (item 8 of the decision of 2026-11-06 on the Lead's leeway) and the design routes through the skills batches, and the Lead's two items it accepts.

- **One more skill ships:** `technical-writing`, under the same manifest, allow-list and `unevaluated` label. It ships its public candidate's `SKILL.md` and `references/` byte for byte, without `evals/` (its `SKILL.md` links none). What ships is what the manifest lists (`aew.skills.shipped`).
- **A `technical_writer` card, on the implementer archetype, with `technical-writing` in `skills:`** (E167). A delegated document is a mutating Ticket, and this is the card for it: its purpose is to write or revise the repository's documentation. It is the one card in the E136 batches whose skill is requested and not only offered, because the design names `skills:` for it: every run of the card is told to load it, and its pack's `sources` pin it. Its capabilities are the archetype's own and it narrows nothing. Nothing mechanical keeps it off generated reference by default: the archetype's prohibition and the card's own line tell the writer to leave it alone, and the guardrails check refuses the edit only for paths the project lists in `generated_paths`, which is empty until a project fills it. The 11-24 amendment had a foundational skill in `skills:` wait for its cost to be measured. The card is new, so no existing run's cost changes; its cost is measured in bytes (15,995 copied, 7,138 told to load) and not in tokens; no budget exists for worker packs yet (E368); and the operator's ruling of 2026-11-26 settles the wait: "it was planned for all role cards to have 1 foundational skill. The size it adds is probbaly negligible". A project's document checks stay its own configuration.
- **`code_reviewer` offers three more,** as `optional_skills`: `technical-writing`, with no separate document-review card (the design's (c)), and `python-development` and `c-development` (the Lead's two items). Its version moves to 5. The `c_reviewer` card stays as it is.
- **The Lead's staffing section** is derived (`guide.staffing_text`), so it names `technical_writer` with its `use_when`. Its opening now says to staff "by the change's language or surface", since the writer card is picked by surface, not language. Its last sentence named what every implementer card offers. The writer card offers no optional skill, so the sentence now names the cards it is true of, and says "every" only when it is true of every one. `docs/guides/lead-guide.md` is re-rendered.
- **Not built, because no decision places them:** `empirical-evaluation`, `ci-evidence-triage` and `frontend-design` on any card, and a foundational skill in any role's `skills:`. The two security candidates have a fit the designer gave (`security_reviewer`: `designer-decisions-2026-11-04-skills-by-fit.md`, section 4, a record outside this repository), which is judged in the pull request that builds it, and they wait on the operator's update of their drafts. E136's note of 2026-11-26 holds each.
- Tests: `tests/unit/test_skill_delivery.py` (what ships; the batch's card offered and delivered its skills and requesting none of them; the writer card on the implementer archetype, told to load its skill, widening nothing; every built-in card offered exactly its mapped skills and nothing else; the staffing sentence naming only the cards it is true of).

## Amendment 2026-11-26 — the fourth batch: evidence skills, and what a skill is for (register E136)

The operator's answers of 2026-11-26 to the questions E136's third batch left, under the 11-24 amendment's terms (unevaluated, alpha only, each skill after its public-text check).

- **The principle: three layers.** The operator, 2026-11-26: "We have context packs which is what the job is, knowledge system which is what have previous agents learned, and skills are how you should proceed going forward with all the knowledge". A context pack says what the job is, the knowledge system says what earlier agents learned, and a skill says how to proceed. A skill stays technique and never authority, as this ADR already holds.
- **One foundational skill for every role card.** The operator, 2026-11-26: "4 yes it was planned for all role cards to have 1 foundational skill. The size it adds is probbaly negligible but jt adds the final layer of how a specialized role should behave." Every built-in card but `researcher`, which waits for its skill to be written, holds exactly one skill in `skills:`, and no measuring run is needed first. This replaces the 11-24 amendment's "a foundational skill there waits for its cost to be measured".
- **The mapping, approved by the operator** (2026-11-26: "Yup the table is good we just need to track the missing skills so I can have them created."). Seven cards already requested exactly one skill and do not change. Four gain one: `investigator` requests `codebase-investigation`, `planner` `engineering-planning`, `engineer` `test-design` and `plan_assessor` `adversarial-review`. The first three were on those cards' `optional_skills` and move to `skills:`; a card never lists its foundational skill as optional too. Each of the four cards' versions moves by one (`engineer` and `investigator` to 5, `planner` to 4, `plan_assessor` to 3), and its pack's "Skills to load" line and `sources` now name and pin the skill.
- **Two of the four are interim, and one card waits,** each on a skill the operator will have created ("so I can have them created"). On the two interim ones the Lead asked "Should I track a general implementation skill and a standalone plan-review skill, so those two cards aren't left on borrowed ones? I recommend yes to both, as two register rows.", and the operator answered "8. Yes to both". `researcher` holds no skill until a source-research skill exists (E396). `engineer` holds `test-design` until a general implementation skill exists (E397). `plan_assessor` holds `adversarial-review`, whose plan-review part is behind a link in the code-review procedure, until a standalone plan-review skill exists (E398). The interim has a known gap: `adversarial-review`'s core steps 5 and 6 need execution an assessor lacks, and no run has checked an assessor with it.
- **The Lead's staffing section and the default card.** `engineer` is the implementer archetype's default and now requests a skill, so `guide.staffing_text` would have listed it as a pick by its `use_when` ("no ... card fits better") and again as the default. The default is now never a pick: its own clause says what its run loads and what it may load, and `guide.staffed_cards` leaves it out, so a typed `resume` keeps its `use_when`. The shared sentence names only `debugging-root-cause-analysis`, the one skill every offering implementer card still offers. `docs/guides/lead-guide.md` is re-rendered.
- **Two more skills ship:** `empirical-evaluation` and `ci-evidence-triage`, under the same manifest, allow-list and `unevaluated` label. Each ships its public candidate's `SKILL.md` and `references/` byte for byte, without `evals/` (neither `SKILL.md` links one).
- **Offered, never requested** (the operator, 2026-11-26: "Your rec is fine on 2"). `empirical-evaluation` on `researcher` and `investigator`; `ci-evidence-triage` on `verifier` and `code_reviewer`. Each of the four cards' versions moves by one (`code_reviewer` to 6, `verifier` and `investigator` to 4, `researcher` to 2). `researcher` gets an `optional_skills` list for the first time.
- **The Lead's list gains `ci-evidence-triage`** (the manifest's `lead`, the E161 amendment), by the same answer: attributing a red run is the Lead's act at each merge. The Lead's text names it, derived from the list (`projection.lead_skills_text`).
- **`frontend-design` stays unserved.** The operator, 2026-11-26: "for 3 we should just track making a front-end focused specialized role card. It'll also align with the mcp servers and utilities we were planning on jnckuding anyway." That card is register E395, unscheduled, its shape the designer's.
- Tests: `tests/unit/test_skill_delivery.py` (what ships; each card of a batch reaching its skills; every built-in card requesting exactly one foundational skill, or waiting for it on a named row that is open in the register; every built-in card offered exactly its mapped skills and nothing else; the default card's clause saying only what it has) and `tests/unit/test_lead_skills.py` (the Lead's list, its plan, rules, copy and text, with the fourth id).

## Amendment 2026-11-27 — public skill candidates and Frontend Engineer proposal (E136, E395–E398)

On 2026-11-27, the operator asked that “the updates and new skills should be researched as well”
and to “Keep foundational skills small.” This batch publishes the researched
entrypoints, linked details and evaluator material for public-text review.
It records the intended delivery and version changes before the separate
rehash pull request.

- **Foundational candidates.** E396 proposes `source-research` 0.1.0 as
  the sole foundation on `researcher` v2 → v3, retaining optional
  `empirical-evaluation`. E397 proposes `general-implementation` 0.1.0
  as the sole foundation on `engineer` v5 → v6, returning `test-design`
  to its optional list. E398 proposes `plan-review` 0.1.0 as the sole
  foundation on `plan_assessor` v3 → v4, replacing the interim
  `adversarial-review`. Plan assessment uses read evidence and requires no
  execution. The always-read entrypoints are 8,879, 8,827, and 8,830 UTF-8
  bytes respectively.
- **Security candidates.** E136 proposes `agent-security-review` 0.2.1
  and `security-control-validation` 0.2.1 as optional on
  `security_reviewer` v1 → v2. Its sole foundation remains
  `security-review`. On 2026-11-27, the operator said the skills “should
  describe method only.” The public text cites the adopted October 19 and October 24
  scope and reachability decisions and describes defensive evidence methods.
- **Frontend proposal.** On 2026-11-27, the operator said “Make browser
  checks optional capabilities.” E395 proposes `frontend_engineer` v1 on `implementer`
  with `frontend-design` 0.3.1 as its sole foundation. The E395 design note
  holds the proposed card and the browser capability conditions. The designer
  owns its sign-off. A later installation would measure and record the Lead
  staffing change against the context pool cap and operator reserve.
- **Delivery state.** This batch edits candidate and design records. Card
  versions, shipped entries, and the Lead's context stay at their installed
  revisions. Worker outcomes for the candidates are unevaluated.

## Amendment 2026-11-27 — public candidate review follow-up (E136 and E395)

The operator's follow-up on #642 said “if a contained agent can't reach
something on its own, it is not filed.” `security-control-validation`
0.2.2 states that October 24 rule in its AEW reference before delivery.
The `agent-security-review` 0.2.1 evaluator record and the 0.2.2 evaluator
record each describe the four current cases. The register note records
that #642 cleared the draft-update hold.

On 2026-11-27 the operator also clarified the E395 proposal's current
environment. Contained workers will report browser checks as “not run”
until a browser capability, supported execution environment, and preview
access are provided. The designer still owns E395 sign-off and the
installation-time license and provenance decision. The proposed card is v1.
The four proposed delivery version bumps remain recorded above.

## Amendment 2026-11-27 — deliver dedicated foundations and optional security skills (E136, E396–E398)

On 2026-11-27, the operator confirmed “Implement the proposed plan” after asking for
researched updates, small foundations and public security text that “should
describe method only.” The public-text review in #642 cleared the exact
candidate bundles in `e1cf8e690fe6d326b0aea1f68b6049db65e5ae07`.
The public-text review in #646 cleared `security-control-validation` 0.2.2
at `934a8cb4971dbe475e7005ef76ef267ac617940f`. This batch explicitly rehashes and copies the five approved runtime bundles,
with evaluator files outside the install. Each is labelled unevaluated for
the personal alpha.

| Card | Version change | Foundational skill | Optional change |
| --- | --- | --- | --- |
| `researcher` | 2 → 3 | `source-research` 0.1.0 | Retains `empirical-evaluation` |
| `engineer` | 5 → 6 | `general-implementation` 0.1.0 | Returns `test-design` to optional |
| `plan_assessor` | 3 → 4 | `plan-review` 0.1.0 | Uses the existing read-only assessment contract |
| `security_reviewer` | 1 → 2 | `security-review`, retained | Adds `agent-security-review` 0.2.1 and `security-control-validation` 0.2.2 |

Each new dispatch pins its card and foundational skill. Optional skills are
offered when shipped and are loaded for a relevant assignment. An invocation
already in flight keeps the card and pack it pinned at dispatch.

The foundational entrypoints are 8,879 B, 8,827 B and 8,830 B respectively.
Their bundles are 9,964 B, 10,097 B and 9,815 B. The two optional additions
copy 6,972 B and 8,115 B. These are UTF-8 and copied file bytes.

The named Lead staffing section grows from 776 B to 804 B, including
its heading. Its body grows from 746 B to 774 B. The contained pool gate's
fixture measures 26,755 B with messaging on and 26,455 B with it off,
a zero-byte change in both modes. The contained projection with the
current Lead skill copy adds the existing 206 B listing in each mode.
With the new staffing section loaded, those totals are 27,765 B and
27,465 B, leaving 2,797 B and 3,097 B respectively under the 40,000 B cap
after holding the 9,438 B operator reserve.

Use the green delivery build at Monday's UAT preflight. If it has not
qualified by then, use the previously approved baseline and record which
skills are deferred. The offline checks exercise packaging, card dispatch
and skill exposure. A run record must show actual model loading before
any test or UAT observation is credited with it. E395 remains a proposal
awaiting designer sign-off.

## Amendment 2026-11-27 — the branch reviewer card (register E168; SYS-45)

The designer's decision of 2026-11-06 (v2), section (d): a review of a named local ref is executed by a
`branch_reviewer` card on the investigator archetype, whose pack is the requirement and the diff from the merge-base
to the pinned commit (ADR-0008, amendment of the same date). Its skill is the Lead's fit choice, checked against each
skill's description.

| Card | Version | Extends | Outputs | Foundational skill | Optional skills |
| --- | --- | --- | --- | --- | --- |
| `branch_reviewer` | 1 | `investigator` | `ref_review` | `adversarial-review` 0.6.0 | `codebase-investigation`, `mechanical-enumeration`, `python-development`, `c-development` |

**The fit check.** The design flagged that `adversarial-review` is the gate-review method (11-03 renamed
`code-review` to it), so whether it fits a review that is itself the product needed checking against its own text.
Its description is "Review code, plans, or fixes for reachable invariant violations ... Use for an assigned behavioral
review with concrete artifacts and contracts". Its preconditions are "Pin the actual source/plan revision", "Establish
the comparison base explicitly" and "Never reset or mutate the review target", which are this card's pin, merge-base and
read-only observation; and "Map evidence into the host's required finding format; do not introduce a competing
template" is the `ref_review` section's finding shape. It is a method for finding defects and says nothing about
gating, so it fits a review that is the deliverable; what a deliverable adds (a requirement trace, what was and was
not checked) is in the card's own responsibilities and the record's section. The alternative, `codebase-investigation`,
is a discovery method ("how the existing system works"), so it is offered, not requested. If the Lead chooses
otherwise, only the card and this table change.

**Sizes** (UTF-8 bytes, as E136 measured): the card is 1,227 B; `adversarial-review`'s `SKILL.md` is 9,451 B and its
copied bundle 25,219 B, already shipped for `code_reviewer`, so the install grows by the card alone. No budget exists
for a worker's copy (register E368).

`ROLE_OPERATIONS["investigator"]` and `archetypes/investigator.yaml` gain `submit.ref_review` and the `ref_review`
evidence kind; what a run is offered is narrowed by its attempt's pinned kind (`evidence.kinds_for`). The archetype's
prohibition, "mutating source, including the observation workspace", is unchanged and binds the card.

## Amendment 2026-11-28 — one instruction for the optional skills, and the card section says only the worker's (register E368)

The worker-pack audit of 2026-11-25 (its item 5) found the pack's "Optional skills (load one only if the `skill` tool
lists it and your task matches)" beside the system text's "load each one whose description matches your task". Both
were conditioned per skill, as the 2026-11-05 amendment says, but "load one only if" also reads as "at most one".
Nothing of the rulings changes (skills by fit, `skills:` and `optional_skills`, what is exposed): only the words.

- **One owner for the instruction,** `context.SKILL_FIT`: "load each one whose description matches your task". The
  pack's line is "Optional skills (where the `skill` tool lists them, load each one whose description matches your
  task)", and the system text's line takes the same words. This replaces the 2026-11-05 amendment's quoted wording of
  the conditional line; the "Skills to load" line and the system text's clauses are unchanged.
- **The role card section says only what the worker uses and the contract does not.** The card's `use_when`
  ("Selection guidance ... used by the Lead") is the Lead's, read in `aew role show`, and is no longer sent to the
  worker. A "Required knowledge" or "Authority-sensitive capabilities" line with nothing in it, and an "Expected
  outputs" line equal to the write-back's kind, are left out. A carded pack's card section names every capability the
  run holds, its archetype's as well as the card's (`roles.granted_capabilities`, the one owner a run's contract takes
  too), with what serves each, so the contract's "Capabilities" line is printed only for a pack with no card.
- Tests: `tests/unit/test_pack_truth.py` (`test_a_runs_three_texts_agree_with_every_switch_on`,
  `test_a_role_card_restates_no_value_its_contract_says`, `test_a_pack_names_every_capability_its_run_holds`) and
  `tests/unit/test_skill_delivery.py`.
