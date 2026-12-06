<!--
generated: do not edit; regenerated from the adopted design text (see README.md)
position: A-60
source: 30-stages/STG-35-plan-acceptance/adopted/pla-r4/PLA-POSITION.md
source-sha256: d6a5a8a97b02be7632f666957a98d26b716609b1eaca650c6c50249780c5a250
edits-sha256: ac6d098ba4f80b15dc0247c0d733395350f5942abc77fcf20915a90ede04a06e
-->

# The Lead accepts Ticket plans; the operator approves the Story or Epic (PROPOSED, revision 4)

**Namespace:** `PLA-`
**Status:** proposed, revision 4, 2026-12-05. Nothing here is adopted. No adopted byte changes until the operator adopts it, and nothing here takes effect before the cut-over (`PLA-00`, `PLA-12`).
- **What it answers:**
  - the operator's decision `LEAD-ACCEPTS-TICKET-PLANS-2026-11-30` (`00-governance/decisions/2026-11-30-operator-lead-accepts-ticket-plans.md`), items 1 to 5. Item 4 owes the amendment;
  - the operator's four decisions of 2026-12-01 on this draft: `APPROVE-AT-STORY-OR-EPIC-2026-12-01`, `ASSESSOR-SETS-CLASS-2026-12-01`, `TEST-CHANGES-AND-STORY-SHAPE-2026-12-01` and `CHECKPOINTS-AND-OBJECTIONS-2026-12-01`;
  - the operator's decision of 2026-12-05 on revision 3's open item 3, `LEAD-ADDS-TESTS-AFTER-WIRE-2026-12-05` (`00-governance/decisions/2026-12-05-operator-lead-adds-tests-after-the-wire.md`);
  - the designer's rulings on revision 2's open items (the designer's triage of the drafts' open items, "Ruled by the designer", PLA items 2b, 3, 4, 6, 7, 8, 9, 12, 13 and 15).
  The operator's F8 plan of 2026-11-30 is the design it is drafted with.
- **How it amends:** by addition, with no new wire version (the designer's ruling on item 8). Adopted copies keep their bytes, and no O-01 byte moves. `DECIDE_WORK_PROPOSAL` keeps `PROTECTED_G3` in the 0.9 registry (`action-registry-0.9.json:191-203`). Every pointer goes on an adoption record, never in a frozen adopted copy, as A-50's pointer did (`2026-10-21-operator-adoption-I5-o01-0.4.md:111`). Each pointer names the adopted line it is read with. Every amendment reads only after the cut-over.
  - **A-32, the classification:** a reading of row W02 (`PLA-14`), and pointers on rows W01 and W16 (`PLA-15`). The rows are generated (`AEW-86-Action-Classification-2026-10-22.md:10`), and the current regeneration is `20-register/scope/AEW-86-Action-Classification-2026-10-29-A46.md:133`. The readings go in two places:
    - pointers on A-32's adoption record (`2026-10-22-operator-adoption-86-action-classification.md`);
    - a note in the generator's template, so a regeneration keeps them.
    The `.json` fields don't change.
  - **A-29's `I5-PROFILE.md`,** by pointers on A-29's adoption record (`2026-10-21-operator-adoption-I5-o01-0.4.md`): on the fit table's W16, W02 and W01 rows (`:28`, `:29`, `:30`), and on `I5-03` (`:128`).
  - **A-50's `PL01-02`:** its three acceptance paths gain a fourth, `PLA-15`'s.
  - **A-48's `V-01-MATRIX.md`,** by pointers on A-48's adoption record (`2026-11-01-operator-adoption-V01-matrix-r4.md`): `:51-53`, `:57`, `:99`, `:116`, `:140`, `:224` and `:228` (`PLA-16`).
  - **A-40's `WISR-X02`,** by a pointer on A-40's adoption record (`2026-10-25-operator-adoption-WISR-r2.2.md`) (`PLA-18`).
  - **The designer's reading in the operator's decision of 2026-10-31** (`2026-10-31-operator-plan-assessment-from-class-1.md:26`): a pointer line (`PLA-17`).
- **It loosens authority in three places. The operator decided all three, and adopts each:**
  - **Below Class 3, W01 and W16 are accepted without G3, at the Story or Epic level** (`PLA-15`). Item 2 of 2026-11-30 names W01 and W16 (`:27`), and item 5 applies it to V1's step 5 (`:30`). On 2026-12-01 the operator placed the approval at the Story or Epic (`2026-12-01-operator-approves-at-story-or-epic.md:15`, `:19-21`), and mapped it onto W01 or W16 at that level (`:27`).
  - **A re-split that keeps every requirement serviced is the Lead's,** with no decision (`PLA-03.e`, carried by `PLA-14`). The operator's words are at `2026-12-01-operator-approves-at-story-or-epic.md:26` and `2026-11-30-operator-lead-manages-tickets-requirements-stay-serviced.md:25`, `:28`.
  - **After the wire, the Lead may add tests, and files that make sense, to a Ticket outside its accepted paths, proportional to the work, with no decision** (`PLA-03.f`, carried by `PLA-14`). The operator's words are "yes B." (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:15`), choosing "the 11-03 rule continues after the wire" (`:11`). Its items are at `:19-24`. Item 4 says it "loosens W02 and I5-03 for this case", carried in `PLA-14` and adopted with it (`:24`).
  - Every other change to accepted scope stays W02 on `DECIDE_WORK_PROPOSAL`, one PIN, at every class (the designer's ruling on item 2b).
  - `PLA-14` and `PLA-15` are listed apart, and may be adopted or refused each on its own.

**Authority:**
- the operator's decision `LEAD-ACCEPTS-TICKET-PLANS-2026-11-30`;
- the operator's decisions `APPROVE-AT-STORY-OR-EPIC-2026-12-01`, `ASSESSOR-SETS-CLASS-2026-12-01`, `TEST-CHANGES-AND-STORY-SHAPE-2026-12-01` and `CHECKPOINTS-AND-OBJECTIONS-2026-12-01`;
- the operator's decision `LEAD-ADDS-TESTS-AFTER-WIRE-2026-12-05`;
- `REQUIREMENTS-SIGN-OFF-TIERED-2026-11-08` (`2026-11-08-operator-sign-off-on-requirements-not-plans.md`);
- the operator's decision of 2026-10-31 on plan assessment from Class 1;
- `LEAD-TICKETS-REQUIREMENTS-SERVICED-2026-11-30`;
- for the channels: `PIN-IS-THE-DECISION-2026-11-30`, `RECORDED-INSTRUCTIONS-2026-11-30`, `PUBLISH-FRESH-PIN-BATCHED-2026-11-30`, `SEAT-RESUME-CODE-2026-11-30` and `STANDING-SEAT-CONSENT-2026-11-30`;
- the designer's rulings in the designer's triage of the drafts' open items, which follow those decisions and loosen nothing;
- **one reading of the operator's words, for the operator to see:** the operator decided "Approvals only by the operator's captured chat turn … or by a PIN in the G3 confirmer. Never by a dashboard button" (`2026-12-01-operator-checkpoints-and-objections.md:36`). This draft reads that line as excluding the dashboard and remote surfaces, and as keeping the operator-only typed commands the operator decided earlier, at the operator's own terminal (`PLA-R13`). That is the designer's reading, INFERRED, and the operator may overrule it.
**Threat model:** the operator's G3 threat model (`00-governance/decisions/2026-10-19-operator-G3-threat-model.md`), under the security depth reset of 2026-10-24: steered agents and AEW bugs, not malicious code run as the operator.
**Research consulted:** `tools/research_index.py lookup` on `W01`, `W02`, `W16`, `EW-U04.e`, `EW-U02.h`, `ADC-03.b`, `ADC-03.l` and `I5-03`, re-run for revision 4, with `PLA-03.f`, "scope add" and "proportion": none.
**Files:** this file. The gate's checks (`PLA-Q01` to `PLA-Q32`) are written for the build. No check script exists yet. `tools/check_position_format.py` passes on this file.

## What the adopted text already decides

**The wire.**
- **One protected type serves four rows.** W01, W02, W16 and W17 are all `DECIDE_WORK_PROPOSAL`, `PROTECTED_G3`, owner WIS (`AEW-86-Action-Classification-2026-10-22.md:118`, `:119`, `:124`, `:125`; `action-registry-0.9.json:191-203`; `I5-PROFILE.md:28-31`).
- **The rows' owner texts** (`AEW-86-Action-Classification-2026-10-22.json`):
  - W01: "Operator/external authority per ADC; versioned decision; no inference from conversation" (`:1037`);
  - W02: "WIS/ADC responsible scope authority, exact decisions and accepted revision" (`:1058`);
  - W16: "WIS/ADC competent acceptance; separate from creation and HEB effect admission" (`:1269`).
- **A root needs the operator's own instruction:** "a root names an operator-authored instruction. A Lead's summary is not one" (`I5-PROFILE.md:109`; `ADC-01.c`, A-05 `:79`).

**Acceptance (`I5-03`).**
- **Every leaf must equal WIS's own record** of the proposal (`I5-PROFILE.md:145`).
- **"Kept apart** (W16's text; ADC-03.m): accepting a scope is not an execution grant, and not HEB effect admission" (`:159`).
- **In-scope acceptance:** a child proposal is accepted without the operator "only when ADC issues a current in-scope determination for exactly that proposal" (`:171`). Never for "a root objective" (`:175`) or "a revision of existing work" (`:176`).
- **"A revision always takes a decision"** (`:181`). The profile's own Q2 asked whether that is right "however small" (`:388`).
- **The confirmer shows identities and digests, and the content is read on the read surface** (`I5-08`, `:281-298`). `DECIDE_WORK_PROPOSAL` activates only once that read exists (`I5-08a`, `:299-307`).
- **ADC's determinations are not in A-29's pass** (`2026-10-21-operator-adoption-I5-o01-0.4.md:104`).

**Engineering workflow (A-04)** (`A-04__AEW-engineering-workflow-umbrella-contract-candidate-v0.4.md`).
- **A class must not rest on an agent's label.** `EW-U02.d` (`:91`) and `EW-U02.h` (`:95`) say so.
- **What a plan assessment checks:**
  - it compares the plan "independently against the preserved, authority-confirmed requirements" (`EW-U04.b`, `:114`);
  - it does not present a plan as "**successfully assessed and eligible for implementation authorization**" while material findings remain unresolved (`EW-U04.d`, `:116`).
- **Operator approval is conditional:** "When operator approval is required, the Lead shall present the proposed approach … before dependent implementation begins" (`EW-U04.e`, `:117`).
- **Binding:** authorization is bound "to the accepted plan or scope revision" (`EW-U04.f`, `:118`).
- **The approver sees the original findings:** "Where consequential plan approval is sought", the findings are "independently retrievable by the approver" (`EW-U04.g`, `:119`), and unresolved ones are disclosed "in the authorization presentation before the approver decides" (`EW-U04.h`, `:120`). How this position meets `.d`, `.g` and `.h` is `PLA-R11`.

**Authority and classification (A-05)** (`A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md`).
- **The Lead may decompose in-scope work** after the stated checks (`ADC-03.b`, `:106`).
- **An approach revision that "changes an element made binding by the accepted plan or scope revision"** must be requalified and authorized (`ADC-03.l`, `:116`).
- **"approval of a proposed engineering direction" is not an execution grant** (`ADC-03.m`, `:117`).
- **Decision-bearing commitments bind, "without retroactive relabeling"** (`ADC-03.n`, `:118`).

**Work identity (A-08).** Routine small work carries no "ceremonial revisions" (`WIS-08.c`, `A-08__…v0.2.1.md:129`).

**The PoC request link (A-50).** Every path that accepts a Ticket proposal records the link, and closes a moved asker's proposal (`PL01-02`, `PL01-03`).

**G3 (A-37).**
- **Failure:** "Nothing is consumed or approved in any of these cases" (`G3-11`, `30-stages/STG-03-G3-trusted-origin/adopted/g3-r7.1/G3-PROFILE.md:149`).
- **What is never G3** includes "a website session or click" and "any approval that did not come through the confirmer with the PIN" (`G3-13`, `:169-176`).

**What the operator decided** (not adopted text, but it binds this draft). Lines marked "the designer's reading" are the designer's application, recorded under the operator's decision; they are not the operator's words.
- **2026-12-05, tests and files added after the wire** (`2026-12-05-operator-lead-adds-tests-after-the-wire.md`):
  - the operator's words: "yes B." (`:15`), for option (b), "the 11-03 rule continues after the wire" (`:11`);
  - item 1: "After the wire, the Lead may add tests, and files that make sense, to a Ticket outside its accepted paths with no decision, proportional to the work (the operator's line of 11-03). Each addition is recorded on the Ticket, and appears in the Story's checkpoint digest" (`:19`);
  - item 2: test removal, massive refactors, suite-flow changes and mocking-logic changes follow the 2026-12-01 decision on test changes, and "anything that drops or changes a requirement is the operator's: W02, one PIN" (`:20-22`);
  - item 3: "Proportion is judged from the diff and by the independent assessor, from facts … never by the Lead's own label" (`:23`);
  - item 4: "This loosens W02 and I5-03 for this case. The amendment is carried in PLA's W02 narrowing (PLA-14) and adopted with it. The 2026-11-03 record's owed choice is answered: the operator amends the text" (`:24`).
- **2026-12-01, the approval level** (`2026-12-01-operator-approves-at-story-or-epic.md`):
  - the operator's words: "yup that was my idea a story or epic is the level where i wanted to apporve" (`:15`);
  - item 1: one approval at the Story or Epic level covers the requirements (objective, scope and "done when") and "the approach: the Story's or Epic's plan, meaning how it splits into Tickets and in what order", tiered by the effective class (`:19-23`);
  - item 2: "Every Ticket plan under an approved Story or Epic is the Lead's", with the independent plan assessment before dependent dispatch (`:24`);
  - item 3: for a lone Ticket, only its requirements, its "done when", are approved, at its class's tier, and "Its plan is the Lead's" (`:25`);
  - item 4: a change that "drops or alters a requirement is the operator's: W02 scope change, one PIN", and "A re-split that keeps every requirement serviced is the Lead's" (`:26`);
  - item 5: "the Story or Epic approval is DECIDE_WORK_PROPOSAL's W01 or W16 at that level", and this revision shapes `PLA-14` to match (`:27`).
- **2026-12-01, the class** (`2026-12-01-operator-assessor-sets-the-class.md`):
  - the operator's words: "c, let the assessor set the class. that solves teh lead basically forcinfg everything intpo 0 if it wanted to as long as we handle biasing of planners, reviewers, and verifiers" (`:21`);
  - option (c) "falls back to (a) where no assessor is configured" (`:17`), and (a) is r2's default of tier 2 "unless AEW's own predicate or the operator's policy placed the work lower" (`:14`);
  - item 1: the assessor reads the approach "Before the operator is asked" and records its minimum justified class; floors still apply, "AEW's own predicates may only raise it", "The Lead's own label never lowers the tier", and "With no assessor configured, the tier defaults to Class 2 (a chat yes), as PLA r2 drafted" (`:25-28`);
  - item 2: "Facts only" (`:30`); "The Lead's proposed class is never shown to the assessor. Where it disagrees with the assessor's, both are recorded, and the higher governs" (`:31`); the same rule binds reviewers and verifiers (`:32`);
  - item 3: "the operator settles it by a typed decision. The Lead cannot re-plan its way around the assessor" (`:34`).
- **2026-12-01, test changes and the approach's shape** (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md`):
  - the operator's words: "b, heads-up for 1-3, sign-off for mocking. basically the story would and should say according to this requiremnt  i had to do x. this required testing suite chnage y which is planned to eb implemented in ticket z. and that should have enough detail i can eitehr sdcale up oir down pieces of teh story tbh" (`:21`);
  - the four kinds: removing tests, massive refactorings, changing a suite's flow, changing its overarching mocking logic (`:10-13`);
  - item 1: a change named in the approved approach is covered; one arising later gets a heads-up for kinds 1–3, and kind 4 "needs a sign-off before it lands, at the Story's tier (a chat yes, or a PIN at Class 3–4)"; removal and mock or fixture changes are "detected mechanically from the diff", and the other two are judged by the assessor from facts (`:26-30`);
  - item 2: the approach "is structured, not prose", and each piece names the requirement, the change, any test-suite change by kind, and the Ticket (`:31-35`);
  - item 3: the operator may approve the whole or "adjust individual pieces: drop, defer, narrow or widen one", and "The approval records what the operator approved, piece by piece … It is not a free-text reply the Lead interprets" (`:36`).
- **2026-12-01, checkpoints and objections** (`2026-12-01-operator-checkpoints-and-objections.md`):
  - the operator's words: "yup i agree with teh recomnedation" (`:24`);
  - the checkpoints the question names: a plan accepted, a Ticket landed, a decision made on the operator's behalf, a heads-up on a test change, and a hold (`:9-14`);
  - item 1: checkpoints go "to the dashboard feed and the Lead's chat, batched per Story", derived from committed records (`:28-30`);
  - item 2: notifications "only for items waiting on the operator" (`:31`);
  - item 3: objections "from chat or the dashboard"; "An objection only slows or stops work, and grants nothing"; a dashboard objection "requires the dashboard's authenticated session"; "Its effect is a recorded objection, which the Lead must answer before dependent work proceeds" (`:32-35`);
  - item 4: "Approvals only by the operator's captured chat turn … or by a PIN in the G3 confirmer. Never by a dashboard button" (`:36`).
- **2026-11-30, the operator's words:** "a, the lead accepts plans per 11-08. my idea was accepting the overarching appraoch which is basically the requiremtns in plan form. not each individual tickets plan" (`2026-11-30-operator-lead-accepts-ticket-plans.md:20`). Its items 1 to 5 are at `:24-30`. Item 3: "The 11-26 ruling and #618's `aew operator confirm plan` retire at F8's cut-over, not before" (`:28`).
- **2026-11-08:**
  - the operator's decision: "They don't approve the plan. The plan is reported to them, and they can object to it" (`2026-11-08-operator-sign-off-on-requirements-not-plans.md:31`);
  - the operator's words on proportion: "i DO NO WANT aew adding cer5mony for things like this universaally" (`:26`);
  - the designer's reading (`:37`): the tiers (`:39-41`), including Class 3–4 through "the endpoint's typed-back code, and G3 once G3-C's adapter binds it" (`:41`); "Floors read from the project, not the Lead's judgement" (`:42`); "It adds no plan-approval gate" (`:45`).
- **2026-10-31:**
  - the operator's decision: the plan assessment gate is "required from effective class 1 up. Class 0 … needs none" (`2026-10-31-operator-plan-assessment-from-class-1.md:17`);
  - the designer's reading (`:19`): the gate is "before the first dependent dispatch" (`:20`); the operator "may move the floor in their gates policy later, with no design change" (`:21`); the assessor is "neither the planner nor the Lead" (`:23`); the authorization is "bound to the assessed plan revision" (`:25`); the findings reach "the operator's own plan decision" (`:26`).
- **PIN-IS-THE-DECISION:** the G3 PIN on the confirmer is the decision for `DECIDE_WORK_PROPOSAL`. "Where G3 does not count on a host, `aew operator confirm` stays, as today" (`2026-11-30-operator-pin-is-the-decision.md:17-20`).
- **SEAT-RESUME-CODE:** where G3 counts, "A G3 failure or no answer holds the resume under G3-11. It never falls back to the code"; where it does not count, the typed code stays (`2026-11-30-operator-seat-resume-code-where-g3-does-not-count.md:19-20`).
- **PUBLISH-FRESH-PIN-BATCHED:**
  - "A PIN is only ever at publish. Never at a commit, a worker run, a review or a check" (`2026-11-30-operator-fresh-publish-pin-and-batched-publishing.md:31`);
  - "AEW fills the digest and revision bindings from what it rendered, so the operator never types a digest" (`:35`).
- **Approval fatigue:** the designer "reports the PIN count per V-01 path whenever one is added or removed" (`2026-11-30-operator-attach-reattach-adopted.md:14`).
- **RECORDED-INSTRUCTIONS:** the operator's turns are captured "from the operator's turn itself and never from the Lead's account" (`2026-11-30-operator-recorded-instructions.md:21`), with an operator command as the fallback (`:22`). The capture is verified first: AEW "can tell the operator's turn apart from the Lead's" (`:23`).
- **STANDING-SEAT-CONSENT:** a fresh PIN is needed for a request from anywhere other than "the operator's local channel: the dashboard, another device, an automated or scheduled start, or the auto-runner" (`2026-11-30-operator-standing-seat-consent.md:34`).
- **LEAD-TICKETS:** "The requirement is what is protected" (`2026-11-30-operator-lead-manages-tickets-requirements-stay-serviced.md:25`). "A Lead change that leaves every traced requirement serviced is the Lead's" (`:28`). "So dropping a requirement is always the operator's act" (`:33`).
- **2026-11-03, the scope add before the wire:** the Lead decides a scope add alone, before the wire (`2026-11-03-operator-scope-add-Lead-alone-before-the-wire.md:14`). The designer's reading (`:16`): it covers "one exact test file on one Ticket … it covers nothing wider" (`:17`), and is "Owed before V-01": either the add routes through `DECIDE_WORK_PROPOSAL` or the operator amends the text, and "The designer holds that" (`:19`). The operator's lines are at `:25` and `:27`; `:27` governs. The operator answered the owed choice on 2026-12-05: "the operator amends the text" (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:24`).

**What the product does today** (`origin/main` `3975994f`).
- **Every Lead-carried plan acceptance consumes the operator's confirmation** (`src/aew/engine/work_ops.py:818-820`), after the revision and digest checks (`:803-817`).
- **The 11-26 ruling exists only in the product.** No workspace record holds it; its words are at `src/aew/engine/operator_decisions.py:1-4`.
- **`aew operator confirm` serves both plan and publish** (`operator_decisions.py:58-62`). A Lead session cannot run it (`src/aew/harness/lead_broker.py:114`, `:266-269`).
- **The class is the Lead's.** `work create` takes `--class` from the Lead (`src/aew/cli/work_commands.py:133`), and is Lead-reachable (`lead_broker.py:146`). The effective class is the unit's class raised to its ancestors' floors (`src/aew/engine/gates.py:242-246`), so a root's class is exactly the Lead's, and a child's is the Lead's unless an ancestor's floor raises it. The Lead also sets `--min-descendant-class` floors. `work reclassify` only raises (`work_ops.py:724-727`).
- **The dispatch gate.** It runs only when the gate policy's `require_plan_assessment` is set (`src/aew/engine/plan_assurance.py:17`, `:30-31`). It skips Class 0 (`:37-39`). It checks the accepted plan, a current independent assessment and the trace (`:28-70`). It refuses a class below the assessor's minimum, as `PLAN_CLASS_TOO_LOW` (`:94-98`).
- **One assessment counts per plan revision** (`src/aew/knowledge/evidence.py:377-386`). A new revision needs a new assessment, and the blockers read only that one (`plan_assurance.py:80-105`). The product assesses only an accepted plan (`:41-45`).
- **The Lead may name the assessor's card,** checked only for the assessor archetype (`src/aew/engine/nonmutating_ops.py:533-541`).
- **Dismissing a finding or settling the class is operator-only** (`lead_broker.py:94-97`). The product refuses it outright, "requires a G3 action binding", when either side is Class 3 or higher, or when the assessment does not say `requires_g3` is false (`plan_assurance.py:145-151`). No G3 action carries it.
- **The requirements baseline lives on the root.** The objective is the root ancestor, or the unit itself when it has no parent (`src/aew/engine/requirement_ops.py:46-50`).
- **Requirements approval is wired for Class 2 at the operator's terminal** (`:294-323`, channel `operator-tty`). Class 3 and up are refused as needing G3 (`:300-302`). The question guard is at `:52-76`.
- **The escalation screen** (`:325-366`) asks for G3 on a minimum of 3 or more, on an assessment's `requires_g3` (`:342`), on a mutating unit with no declared scope (`:363`), and on a protected path in a scope or a plan's affected paths (`:347-364`).
- **The vertical oracle's step 5 is W02, G3** (`tests/helpers/vertical/oracle.py:106`), and its budget counts one PIN per G3 step (`:271-273`).

## The parts

- **The operator:**
  - approves each approval unit's requirements and approach at its tier, and may decide it piece by piece;
  - approves every W02 scope change, and signs off a mocking change not in the approved approach;
  - objects to anything a checkpoint reports, and withdraws the objection;
  - dismisses a finding, and settles a class dispute;
  - sets, in the gates policy, the project's floors, the class for work where no assessor is configured, and the assessor's card;
  - adopts and performs the cut-over.
  Nothing else can do these.
- **The Lead:**
  - writes the requirement items from the operator's recorded words, and proposes the structured approach;
  - proposes and accepts Ticket plans (`PLA-04`), and re-splits within an approved approach (`PLA-03.e`);
  - adds tests, and files that make sense, to a Ticket outside its accepted paths, in proportion to the work (`PLA-03.f`);
  - proposes a class for a unit or a Ticket. It is recorded, is never shown to the assessor, and may only raise;
  - answers every objection.
  It cannot lower a class, dismiss a finding, waive the gate, choose the assessor's card, approve an approach, or withdraw an objection.
- **The plan assessor:** contained and independent, neither the planner nor the Lead. It reads facts only (`PLA-05.j`).
  - For an approval unit, it records the minimum justified class before the operator is asked.
  - For a Ticket plan, it records its findings and its minimum before dependent dispatch.
  - For an attempt result that changes tests in a way no accepted piece names, it judges the change's kind before the result is accepted (`PLA-03.i`).
  - For a path added outside a Ticket's accepted paths, it judges whether the addition is proportional to the work (`PLA-03.f`).
  Only the assessor writes those records.
- **WIS:** holds the work identities, the proposals, the accepted revisions, the piece-by-piece approval records, the pending pieces and the parentage. It alone writes them.
- **ADC:** the competence fact, the in-scope determination, and the tier determination (`PLA-15`). **Candidate:** no adopted text names a tier determination, and ADC's determinations are outside A-29's pass. Its issuing interface is owed. It adds no class of its own: it reads the tier AEW's engine computed.
- **AEW's engine:**
  - computes the tier and each Ticket's effective class, the only computation of either (`PLA-05.a`, `PLA-05.l`);
  - renders the requests for the operator's decisions, parses the operator's answers, and binds them (`PLA-05.h`, `PLA-05.i`);
  - runs the dispatch gate, and checks a re-split from records (`PLA-03.e`);
  - detects test removal, and flags mock or fixture changes, from the diff (`PLA-03.g`);
  - finds, from the diff, each path added outside a Ticket's accepted paths, with its size, and records each addition on the Ticket (`PLA-03.f`);
  - captures the operator's turns at trusted ingress;
  - derives the checkpoints, the per-Story digest, the notifications and the hard triggers.
- **The dashboard:** shows checkpoints, and what waits for the operator, with a link to it. It may raise an objection through its authenticated session. It never approves and never withdraws an objection.
- **G3 and the confirmer:** the PIN, at Class 3 and 4, on a hard trigger, and for every W02 scope change.

## Rules

**PLA-00. Nothing in this position takes effect before the cut-over (`PLA-12`); until then, today's behaviour stands.**
- Every plan acceptance a Lead session carries needs the operator's confirmation, as today.
- W02 keeps its adopted reading, and V-01's step 5 stays W02 with its PIN (decision items 3 and 5).
- This holds for the amendments too (`PLA-14` to `PLA-18`): adopting them early changes nothing until the cut-over.
- The 11-03 interim delegation keeps its own terms. This position neither widens nor ends it.

**PLA-01. The approach is the accepted content of an approval unit: its requirements and, for a Story or an Epic, its structured approach.**
- **The requirements:** the objective, the scope and the "done when".
- **The approach:** how the Story or Epic splits into Tickets, and in what order, as structured pieces (`PLA-01.h`).
- One operator approval at the approval unit covers both (`2026-12-01-operator-approves-at-story-or-epic.md:19-21`).

**PLA-01.a** An approval unit is a Story or an Epic, or a lone Ticket with no Story or Epic above it.
- A lone Ticket's approval covers only its requirements ("done when"). Its plan is the Lead's (`:25`).
- A Story that an approved Epic's approach names is covered by the Epic's approval, piece by piece. A Story the Epic's approach does not name is approved at its own level, as W16 (`PLA-01.c`). INFERRED: the decision names "the Story or Epic level" without saying which wins when both exist.
- A new Story under an approved Epic that serves only items the Epic's approval holds, inside its paths, is a re-split (`PLA-03.e`). One that brings new requirement items is a new child: W16, approved at its own tier, with the new items from the operator's recorded instruction. It leaves the Epic's approved pieces as they are. A change to those pieces is W02 (`PLA-03`). INFERRED.

**PLA-01.b** Approving an approval unit that is a root is W01 (`ACCEPT_PROJECT_OBJECTIVE`).

**PLA-01.c** Approving an approval unit under an accepted parent that ADC's in-scope determination does not cover is W16 (`ACCEPT_WORK_SCOPE`). A child that the determination covers stays the Lead's, under `I5-03`'s in-scope acceptance. That includes each Ticket that an accepted piece of an approved approach names.

**PLA-01.d** A scope change to an accepted approval unit (`PLA-03`) is W02. It goes through `DECIDE_WORK_PROPOSAL`, one PIN, at every class.

**PLA-01.e** The requirement items come from the operator's recorded instruction. The Lead writes the items. The operator's own words stay beside them, verbatim and separate (`ADC-01.c`).

**PLA-01.f** Approving an approach grants no execution (`ADC-03.m`). Dispatch still needs `PLA-04`, `PLA-06.b` and `PLA-07`.

**PLA-01.g** When an approval unit is accepted, its decision-bearing commitments (`ADC-03.n`) are listed as items of their own, each with a digest the trace can bind. INFERRED: no adopted text says how a commitment is marked.

**PLA-01.h** A Story's or Epic's approach is structured, not prose. It is a list of pieces. Each piece has an id, and names:
- the requirement item it serves, traced to the operator's recorded words;
- the change;
- each test-suite change it needs, by the four kinds of `PLA-03.d`, or none;
- the Ticket that carries it, with that Ticket's paths, interfaces and checks;
- the pieces it depends on, which give the order.
- The shape is the operator's (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md:31-35`). The field list follows the assessor's facts (`2026-12-01-operator-assessor-sets-the-class.md:30`).

**PLA-02. A Ticket's plan is the Lead's engineering record, bound to the Ticket's accepted revision and to its requirement trace; it is not part of the approach.**

**PLA-02.a** A Ticket plan is not WIS accepted content. A new Ticket plan revision is not a revision under `I5-03`'s "A revision always takes a decision", unless `PLA-03` makes it a scope change.

**PLA-02.b** A dependency, an interface commitment or a consumption rides accepted content (`I7-14`), meaning the approach or the Ticket's WIS acceptance. It never rides the Lead's plan acceptance. One recorded only in a plan reads as held, not accepted, until an accepted revision carries it.

**PLA-02.c** A Story's or Epic's plan is its approach (`PLA-01.h`). It is approved by the operator at its tier (`PLA-05`), not accepted by the Lead.

**PLA-03. W02 covers a change to accepted scope, and only that.**
- **What counts as a scope change:** a change to any of these:
  - the objective;
  - a requirement item;
  - an acceptance criterion or "done when";
  - a decision-bearing commitment (`ADC-03.n`, `PLA-01.g`);
  - the parentage;
  - an accepted piece of an approved approach, unless it is a re-split (`PLA-03.e`);
  - a lone Ticket's accepted scope paths, or a Ticket's paths beyond a re-split, other than an addition the Lead may make (`PLA-03.f`).
- A change that drops or alters a requirement is always a scope change (`2026-12-01-operator-approves-at-story-or-epic.md:26`).
- Accepting a piece that the operator's approval left pending is not a scope change (`PLA-05.i`).

**PLA-03.a** Whether a change is a scope change is read from records, never from the Lead's label. A plan or approach revision is a scope change when it does any of these:
- changes the item digests its trace binds, including a commitment's;
- leaves a traced requirement or commitment unserved;
- implies a parentage that WIS's records do not hold;
- fails a re-split's checks (`PLA-03.e`);
- names affected paths outside the Ticket's accepted scope, other than as a re-split or as an addition the Lead may make (`PLA-03.f`).

**PLA-03.b** The assessor compares a Ticket plan with the accepted items (`EW-U04.b`). Where the plan departs from the approach, it records a material finding. That finding blocks dependent dispatch until one of these happens:
- the Lead revises the plan, and a later assessment records the finding resolved (`PLA-07.g`);
- the change is accepted as W02 through `DECIDE_WORK_PROPOSAL`;
- the operator dismisses the finding.

**PLA-03.c** Dropping an accepted requirement stays the operator's act, under the operator's decision of 2026-11-30 on Tickets: a set-aside, then W03's PIN.

**PLA-03.d** Four kinds of test-suite change are named: (1) removing tests; (2) a massive refactoring; (3) changing a suite's flow; (4) changing its overarching mocking logic.
- **Named in an accepted piece of the approved approach** (a piece's test-suite change, `PLA-01.h`): covered by that approval. Nothing more is asked.
- **Kinds 1 to 3, not in the approved approach:** a heads-up checkpoint names the change, and the operator is notified. The work proceeds unless the operator objects (`PLA-08`).
- **Kind 4, not in the approved approach:** it needs the operator's sign-off before it lands, at the approval unit's tier: "a chat yes, or a PIN at Class 3–4" (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md:29`). At tier 0–1 the sign-off is a chat yes through `PLA-05.h`. INFERRED and stricter: a sign-off needs an operator act, and tier 0–1 has no prompt of its own.
- A lone Ticket's tier stands for the Story's tier. INFERRED.
- How each kind is found is `PLA-03.g` and `PLA-03.i`.
- None of the four is a W02 scope change unless it also meets `PLA-03`.

**PLA-03.e** A re-split of an approved approach is the Lead's, with no decision, when AEW finds all of these from records:
- every requirement item and commitment stays serviced, by the trace (`2026-11-30-operator-lead-manages-tickets-requirements-stay-serviced.md:28`);
- every Ticket's paths stay inside the paths that the approach's accepted pieces name, apart from additions under `PLA-03.f`;
- the operator's piece decisions stand: a dropped piece stays dropped, a pending one stays pending, and an accepted one keeps its approved content (`PLA-05.i`);
- any test-suite change it adds is handled under `PLA-03.d`.
- Moving, merging, splitting, adding and reordering Tickets is a re-split when all four hold. A hard trigger still applies (`PLA-06.a`).
- The first bullet is the operator's (`2026-12-01-operator-approves-at-story-or-epic.md:26`). The other three are INFERRED and stricter: they keep the operator's approval meaningful.

**PLA-03.f** A change to a Ticket's accepted scope paths:
- inside a re-split (`PLA-03.e`), is the Lead's;
- **adding tests, and files that make sense, outside the Ticket's accepted paths, proportional to the work,** is the Lead's, with no decision, on any Ticket, a lone Ticket included (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:19`). AEW records each addition on the Ticket, and lists it in the Story's checkpoint digest (`:19`, `PLA-09`). A lone Ticket's additions go in its own digest;
- any other change beyond a re-split, or on a lone Ticket, is W02 through `DECIDE_WORK_PROPOSAL`, one PIN, at every class.
- **The operator's decision.** The operator chose (b), "the 11-03 rule continues after the wire" (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:11`, `:15`), and so answered the 11-03 record's owed choice: "the operator amends the text" (`:24`; `2026-11-03-operator-scope-add-Lead-alone-before-the-wire.md:19`). The rule is the operator's line of 11-03: "within reason teh lead should be able to add tests and MAYBE files if it makes sense" (`:25`), made precise at `:27`, which governs: "it needs to be on teh same scale and proportional with the work". The loosening of W02 and `I5-03` is carried in `PLA-14`, and adopted with it (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:24`).
- **Proportion is judged from the diff and by the independent assessor, from facts, never by the Lead's own label** (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:23`). AEW finds each added path and its size from the diff. The assessor judges whether the addition is proportional to the work and, for a file that is not a test, whether it makes sense for the Ticket's work. Its facts are `PLA-03.i`'s: the diff, AEW's findings, the requirement records and the approach's pieces, with no Lead narrative and no Lead label (`PLA-05.j`).
- **When it is judged:** at the same point as `PLA-03.i`, before AEW accepts the attempt result that carries the addition. Until the assessor has judged it, AEW does not accept that result, integrate it or offer it for publish. An attempt that is running continues. It applies at every class, and `PLA-07.e` does not exempt it. INFERRED: the decision sets no point for the judgement, and an addition appears in a result.
- **An addition the assessor judges not proportional,** or not making sense, is not the Lead's. It is a change beyond the rule: W02, one PIN. INFERRED: item 1 covers only additions in proportion.
- **With no assessor configured,** nothing can judge proportion, so an addition is W02, one PIN. INFERRED and stricter: item 3 needs the assessor's judgement, and the Lead's label never decides it.
- **Still governed elsewhere** (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:20-22`):
  - removing tests, a massive refactoring, a change to a suite's flow, and a change to its overarching mocking logic follow `PLA-03.d`, `PLA-03.g` and `PLA-03.i`;
  - an addition that drops or alters a requirement is a scope change: W02, one PIN (`PLA-03`).
- **A hard trigger still applies.** An added path that is protected, or that crosses a security or trust boundary, raises `PLA-05.c`'s trigger, and `PLA-06.a` holds new dependent dispatch until G3. INFERRED and stricter, as for a re-split (`PLA-03.e`).
- **How WIS holds an addition** on the Ticket's record, attributed to the Lead's generation and the assessor's judgement, is a **Candidate** (Interfaces).
- Before the wire, the 11-03 interim delegation governs it on its own terms (`PLA-00`).

**PLA-03.g** How the four kinds are found. The Lead's own label never decides any of them.
- **Removal:** AEW detects test removal from the diff (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md:30`). That is kind 1.
- **Mocking:** AEW flags a mock or fixture change from the diff (`:30`). The independent assessor judges, from facts, whether the flagged change alters the suite's overarching mocking logic, which is kind 4 (`:13`). The operator's example is "changing all mocks in a C testing suite to instead use real sockets or SSL connections" (`2026-11-03-operator-scope-add-Lead-alone-before-the-wire.md:27`).
  - Until the assessor has judged it, or with no assessor configured, a flagged change is treated as kind 4, and needs the sign-off.
  - A flagged change the assessor judges not overarching is listed in the Story's checkpoint digest, with no notification and no sign-off.
  - INFERRED: the decision makes the detection mechanical and names kind 4 as the overarching logic. It does not say every detected change is kind 4. This reading asks for fewer sign-offs than a reading that makes every flagged change kind 4, and it fails closed where nothing has judged.
- **Kinds 2 and 3:** the independent assessor judges, from facts, whether a refactoring is massive or a suite's flow changed (`:30`), at the point `PLA-03.i` sets.

**PLA-03.h** A kind 4 change "lands" when the attempt result that carries it is accepted for the Ticket. Until the sign-off is recorded, AEW does not accept that result, integrate it or offer it for publish. An attempt that is running continues. INFERRED: the decision says "before it lands" and does not define it.

**PLA-03.i** Before AEW accepts an attempt result whose diff changes tests in a way no accepted piece names, the independent assessor reads the change and records its kind, if any.
- **Its facts:** the diff's test changes, AEW's detector flags (`PLA-03.g`), the requirement records and the approach's pieces. No Lead narrative and no Lead label (`PLA-05.j`).
- AEW then gives the heads-up for kinds 1–3, or holds the result for kind 4's sign-off (`PLA-03.d`, `PLA-03.h`). Once the read is recorded, a heads-up does not hold the result.
- With no assessor configured, AEW gives a heads-up that names the test change as unjudged, and a flagged mock or fixture change needs the sign-off.
- It applies at every class. It is not a plan assessment, and `PLA-07.e` does not exempt it.
- INFERRED: the decision gives the judgement to the assessor (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md:30`), and sets no point for it. A change that appears only in a result can be read at no other point.

**PLA-04. The Lead accepts a Ticket plan as its own act: attributed to its generation, bound to the plan revision and its SHA-256, and authorizing no dispatch by itself.**

**PLA-04.a** AEW checks, never the Lead, that the Ticket's approval unit has an accepted approach at its current tier (`PLA-05`, `PLA-06`), and that the Ticket serves no piece the operator dropped or left pending (`PLA-05.i`).

**PLA-04.b** AEW checks that the plan names its trace: the requirement items, pieces and commitments it serves, bound by digest to the accepted baseline.

**PLA-04.c** AEW checks that the plan revision supersedes the accepted one, and that its bytes match its digest. These are today's checks (`work_ops.py:803-817`).

**PLA-04.d** No argument, flag or reason string carries the operator's authority.

**PLA-04.e** The assessment is not a precondition of the Lead's acceptance. It covers the accepted revision, and it gates dependent dispatch (`PLA-07`, `PLA-R05`).

**PLA-04.f** The acceptance appears in the operator's checkpoint digest (`PLA-09`).

**PLA-04.g** At effective Class 0 (`PLA-05.l`), the Lead accepts under AEW's Class 0 predicate (a clean plan lint and a deterministic acceptance check), with no plan assessment. A plan that fails the lint makes the effective class 1 at least, and `PLA-06` applies.

**PLA-04.h** This rule covers Ticket plans only: under an approved Story or Epic, and on a lone Ticket (`2026-12-01-operator-approves-at-story-or-epic.md:24-25`). A Story's or Epic's plan is the operator's to approve (`PLA-02.c`).

**PLA-05. The approval unit is approved through the channel its tier sets.**

| Tier | What approves the requirements and approach | The record |
|---|---|---|
| 0–1 | no approval prompt | the "done when" and, for a Story or Epic, the approach, shown in the Story's checkpoint digest (`PLA-09`) |
| 2 | the operator's captured chat turn answering an approval request AEW rendered (`PLA-05.h`), or the operator-only fallback command (`PLA-05.b`). G3 instead on a hard trigger (`PLA-05.c`) | the approval, piece by piece, bound to the operator, the request, the unit, the revision and the digest, all filled by AEW from what it rendered |
| 3–4 | G3: the `DECIDE_WORK_PROPOSAL` PIN on the confirmer, which is the decision itself. Where G3 does not count on the host, `aew operator confirm` with an approach kind (`PLA-05.d`) | the consumed G3 approval, or the consumed typed-back confirmation, each over the piece-by-piece record |

**PLA-05.a** AEW's engine computes the tier, and nothing else does. It is the highest of these:
- the class the independent assessor recorded for exactly that approval unit's proposal (`PLA-05.j`), or, where the operator settled a class dispute, the operator's typed decision (`PLA-05.k`);
- the inherited floors, and the project's floors in the operator's gates policy;
- any class AEW's own predicates require;
- the Lead's proposed class;
- any minimum carried forward under the unit (`PLA-07.g`), and each open descendant's effective class.
- Every input but the assessor's class and the operator's decision may only raise the tier. The Lead's label never lowers it.
- **With no assessor configured,** the tier is 2 (`2026-12-01-operator-assessor-sets-the-class.md:28`), unless a class the operator's gates policy sets for that work places it lower, as r2 drafted (`:14`, `:17`). **Candidate:** the policy's class input. Only the operator sets it. With an assessor configured, the policy only raises, through its floors.
- r2's other route to a lower tier, through AEW's Class 0 predicate, is not kept: the decision says AEW's predicates "may only raise it" (`:26`). INFERRED and stricter.
- A tier below 2 rests only on the assessor's record, the operator's typed decision, or, with no assessor configured, the operator's policy class (`PLA-R12`).

**PLA-05.b** At Class 2, a Lead's quote, reason string or transcript authorizes nothing. If the capture is unavailable, the approval stays pending until it is captured, or given by the operator-only fallback command at the operator's terminal (`aew requirements approve`, extended to carry the piece decisions). The designer's ruling on item 4 keeps that command.

**PLA-05.c** Below Class 3, AEW asks for G3 instead when the work does any of these:
- touches a protected path, in a Ticket's scope, a piece's paths or a plan's affected paths;
- crosses a security or trust boundary;
- falls in an area the policy names;
- is a mutating unit with no declared scope;
- has an assessment whose `requires_g3` is not false.
- AEW computes the trigger, never the Lead. The last two come from the product's screen (`requirement_ops.py:342`, `:363`). Applying the triggers at Class 0–1 as well as Class 2 is INFERRED, the stricter reading.

**PLA-05.d** Where G3 counts on the host and fails or does not answer, the approval holds, and work that depends on it stays held. Nothing is consumed, and no other channel is used once G3 is asked (`G3-11`).
- Where G3 does not count on the host, the approval goes through `aew operator confirm` with an approach kind, the operator's typed-back confirmation at the operator endpoint. This follows `PIN-IS-THE-DECISION-2026-11-30` item 1 (`:20`), on `SEAT-RESUME-CODE-2026-11-30`'s pattern, and the designer's ruling on item 3. The operator sees the standing's reason and fix.
- Until the approach kind is built, the approval holds.

**PLA-05.e** AEW's Class 0 predicate only raises. An approval unit whose "done when" names no check the project configured is Class 1 at least, whatever the assessor recorded. The plan lint is checked at plan acceptance (`PLA-04.g`). INFERRED: it applies "AEW's own predicates may only raise it" (`2026-12-01-operator-assessor-sets-the-class.md:26`) to r2's predicate.

**PLA-05.f** A root at any class still names the operator's recorded instruction. A Lead's summary is not one (`I5-PROFILE.md:109`, unchanged).

**PLA-05.g** Who may act, and through what:
- **An approval, a sign-off, a piece decision, a class or finding decision, or a withdrawal** counts only when the operator gives it in one of three ways:
  - by a captured chat turn on their local channel (`2026-11-30-operator-recorded-instructions.md:21`) that answers a request AEW issued for it (`PLA-05.h`);
  - by an operator-only typed command at their terminal;
  - by a PIN in the G3 confirmer.
- **A root's recorded instruction** is the operator's captured turn itself, or the operator's fallback command (`:21-22`). It answers no request.
- **An objection** counts from the operator's captured chat turn or the dashboard's authenticated session (`2026-12-01-operator-checkpoints-and-objections.md:32-35`), or from an operator-only typed command. The typed command is INFERRED: the decision names chat and the dashboard (`:32`), and an objection only reduces.
- **A dashboard button never approves** (`:36`). A website session is never G3 (`G3-13`).
- A turn that is automated, relayed, scheduled, from another agent or session, or from any other remote surface is recorded with its source and counts as none of these.

**PLA-05.h** A chat turn binds a decision only when it answers a request AEW issued for exactly that decision. This holds for an approval, a sign-off, a piece decision, a class or finding decision, and a withdrawal.
- AEW issues the request with an id. It renders the subject itself, on the Lead's chat:
  - for an approval, the unit, the revision, the digest and each piece with its id;
  - for a sign-off, the change and the result that carries it;
  - for a class or finding decision, the assessment, its revision, and the finding or both classes;
  - for a withdrawal, the objection and the Lead's answer.
- The dashboard shows that the request waits, and links to it.
- AEW parses the answer, never the Lead. Only the operator's captured turn that answers that request binds, once, before the request expires.
- Lead text between the request and the answer, or more than one pending request, leaves the decision pending.
- **Candidate:** the request's form and expiry. It adds no step to 11-08's conversational yes (`:40`): the request is AEW's rendering of what the Lead would otherwise ask. Its use beyond approvals and sign-offs is INFERRED, from "It is not a free-text reply the Lead interprets" (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md:36`).

**PLA-05.i** The operator may approve the approach whole, or decide piece by piece: approve, drop, defer, narrow or widen (`2026-12-01-operator-test-changes-heads-up-and-story-shape.md:36`).
- **AEW parses the answer, never the Lead.** The answer names piece ids and a decision for each. An answer AEW cannot parse into exactly one decision per named piece binds nothing, and the request stays pending.
- **The acceptance may be partial.** Only approved pieces are accepted. A piece left pending stays part of the same proposal. It is not accepted work, and no Ticket serving it is dispatched.
- **Drop:** the piece is not accepted. When it alone served a requirement item, AEW shows that before the answer binds. The item is recorded as dropped by the operator at approval, with the operator's words.
- **Defer:** the piece stays pending. The operator releases it by accepting it later, at the unit's tier, through `PLA-05`'s channel: a captured turn answering a request AEW renders at tier 2, or `DECIDE_WORK_PROPOSAL`'s PIN at tier 3–4.
- **Narrow and widen:** the operator's words for that piece are recorded verbatim, and the piece stays pending. The Lead revises it, the assessor reads the revised approach (`PLA-05.j`), and AEW renders the revised pieces for approval at the unit's tier, as that read raises it.
- **Accepting a pending piece later,** with its revised content and its new digest, completes the original acceptance. It is not a revision of accepted work (`PLA-15`).
- At tier 3–4, AEW renders the piece decisions into the request, and the PIN binds that digest.
- **At tier 0–1 there is no request,** so there are no piece decisions. The unit's acceptance is a checkpoint (`PLA-09`). To scale a piece down, the operator objects and names it (`PLA-08`). The objection holds that piece's Tickets, records no piece decision, and changes no accepted content. The Lead answers it in one of three ways:
  - by a re-split that passes `PLA-03.e`'s checks, which is the Lead's act;
  - by proposing the change as W02 (`PLA-03`), one PIN;
  - where the change would leave an accepted item unserved, by `PLA-03.c`.
  Widening an accepted piece is W02.
- WIS records the approval piece by piece, with the pending pieces. INFERRED: the decision asks this revision to design the shape (`:36`). Partial acceptance, the release of a deferred piece, and the tier 0–1 path are INFERRED.

**PLA-05.j** Before the operator is asked, the independent assessor reads the approval unit's proposal and records its minimum justified class, with its reasons (`2026-12-01-operator-assessor-sets-the-class.md:25`).
- **Facts only:** the requirement records, the operator's recorded words, and the approach's structured pieces (`PLA-01.h`). It does not get the Lead's narrative, persuasion or proposed class (`:30`).
- **The proposed class is withheld.** Both classes are recorded, and the higher governs (`:31`).
- A lone Ticket's class is set the same way, from its requirement records and its declared scope, paths and checks. INFERRED: the decision names the Story's or Epic's approach.
- This assessment reads a proposal not yet accepted. The product assesses only accepted plans today (`plan_assurance.py:41-45`), so this read is owed (Interfaces).

**PLA-05.k** When the Lead disagrees with the assessor's class, the operator settles it by a typed decision, bound to the assessment and the revision, through `PLA-05.g`'s channels (`2026-12-01-operator-assessor-sets-the-class.md:34`).
- The Lead cannot re-plan its way around the assessor. A new proposal revision keeps the highest class any assessment recorded for the unit (`PLA-07.g`).
- A decision that would lower a class of 3 or more is not taken. The unit is approved at tier 3 (`PLA-07.d`).
- Raising needs no dispute: the Lead's higher class governs (`PLA-05.a`).

**PLA-05.l** A Ticket's effective class is the highest of these:
- its approval unit's current tier;
- the inherited floors, and the project's floors in the operator's gates policy;
- any class AEW's own predicates require (`PLA-04.g`);
- the Lead's proposed class for the Ticket;
- the minimum its Ticket plan assessments recorded, carried forward (`PLA-07.g`).
- Only the operator's typed decision lowers it, within `PLA-07.d`. The Lead's label never does.
- So a Ticket is Class 0 only when its approval unit's tier is 0 and AEW's Class 0 predicate holds. A lone Ticket is its own approval unit, so its class is its tier.
- INFERRED and stricter: the operator decided that the assessor sets the unit's class, so that the Lead cannot force work into Class 0 (`2026-12-01-operator-assessor-sets-the-class.md:21`, `:27`). The decision is silent on a Ticket under the unit. The cost is more plan assessments, and no operator prompt or PIN: the unit's approval already covers its Tickets.

**PLA-06. When the tier under an approval unit rises above the tier it was approved at, no new dependent dispatch runs under it until it is approved at the new tier.**
- It does not matter what raised it: the Lead, a floor, a Ticket plan assessment's minimum, a predicate or the operator's ruling.
- Attempts already dispatched keep their pinned plan.

**PLA-06.a** The same holds when a hard trigger (`PLA-05.c`) first applies under a unit approved without G3. The trigger is read from any accepted plan's affected paths, any Ticket's scope, any piece's paths, or any assessment's `requires_g3`. No new dependent dispatch runs until the unit is approved through G3 (or `PLA-05.d`'s channel).

**PLA-06.b** At every class, no new dependent dispatch runs for a Ticket whose approval unit is not approved under `PLA-05` at its current tier, or that serves a piece not accepted. AEW checks this at every dispatch entry point, not only at plan acceptance (`PLA-04.a`).

**PLA-07. From effective Class 1, dependent dispatch needs an independent assessment of the exact accepted Ticket plan, checked at every entry point.**

**PLA-07.a** The assessor is neither the planner nor the Lead.

**PLA-07.b** The assessor records its findings, and the minimum justified class with its reasons.

**PLA-07.c** Dispatch is refused when any of these holds:
- there is no current assessment of the accepted revision;
- the trace changed after the assessment;
- the effective class (`PLA-05.l`) is below the assessor's minimum, or below a carried minimum (`PLA-07.g`);
- a material finding is open, or carried open;
- an objection holds the work (`PLA-08`);
- the approval unit is not approved at its current tier, or the Ticket serves a piece not accepted (`PLA-06.b`).

**PLA-07.d** The Lead cannot waive the gate, dismiss a finding or lower a class.
- The operator can, by a typed decision through `PLA-05.g`'s channels, bound to the assessment and its revision, where the class on both sides is below 3 and the assessor does not ask for G3.
- Where a minimum is 3 or more, nothing lowers it. The approval unit is approved at tier 3 instead (the designer's ruling on item 15). No O-01 0.9 action carries that decision, and this position moves no O-01 byte.
- Where the assessor asks for G3 below Class 3, the decision holds.

**PLA-07.e** These need no assessment, and the gate never holds them: preparatory investigation, research, planning, review and verification.

**PLA-07.f** One parent assessment covers child plans only after a ruling on child-record visibility, and containment tests that enforce it. Until then, each Ticket plan is assessed.

**PLA-07.g** A re-plan does not reset the assessment.
- The highest minimum any assessment recorded for a unit carries forward to its later revisions. Only the operator's `PLA-07.d` decision lowers it.
- A material finding carries forward as open. A later assessment closes it only by naming it and recording it resolved; otherwise only the operator's dismissal does.
- The checkpoint digest shows the unit's assessment history (`PLA-09`).
- INFERRED: today one assessment counts per revision, and each revision starts clean (`evidence.py:377-386`).

**PLA-07.h** The assessor's card is fixed by the operator's policy. The Lead does not choose it.

**PLA-07.i** A Ticket plan assessment follows `PLA-05.j`'s facts-only rule: the plan as structured facts, the requirement records, and no Lead narrative or proposed class. INFERRED from "The same rule binds reviewers and verifiers" (`2026-12-01-operator-assessor-sets-the-class.md:32`).

**PLA-08. The operator may object to anything a checkpoint reports; an objection only slows or stops work, grants nothing, and holds the dependent work until the Lead answers it and the operator withdraws it.**
- The decided parts: objections come from chat or the dashboard, and the Lead "must answer before dependent work proceeds" (`2026-12-01-operator-checkpoints-and-objections.md:32-35`).
- That the hold also needs the operator's withdrawal is INFERRED and stricter: the decision makes the answer necessary, not sufficient (`PLA-R15`).

**PLA-08.a** An objection is raised through `PLA-05.g`'s objection channels:
- a captured chat turn that answers the objection control AEW rendered on a checkpoint;
- the dashboard's objection control, under its authenticated session;
- an operator-only typed command (INFERRED, `PLA-05.g`).
- AEW records it with its source, never the Lead. A Lead's account of an objection is not one.

**PLA-08.b** The objection binds the checkpoint's subject: an approval unit's acceptance at tier 0–1, or pieces of it (`PLA-05.i`), a plan revision and its digest, a heads-up's change, a Ticket landed, a decision made on the operator's behalf, or a hold. The Lead is woken with the operator's text, as written. An objection records no piece decision, and changes no accepted content.

**PLA-08.c** The Lead's answer is recorded. AEW shows it to the operator beside the objection, together with a withdrawal request bound to the objection's id (`PLA-05.h`). That request waits on the operator, so it notifies (`PLA-09.a`). A new plan revision does not clear the objection, and neither does the answer. Only the operator's withdrawal does:
- a reply that answers that withdrawal request, under `PLA-05.h`'s binding;
- or an operator-only typed command.
- A turn that answers no withdrawal request never withdraws one. The dashboard cannot withdraw one, since a withdrawal is not a reduction.

**PLA-08.d** An objection does not stop an attempt already running. The operator's existing holds do that (the designer's ruling on item 6).

**PLA-08.e** An objection may also do any of these:
- raise the class (`PLA-07.d`);
- start a W02 change;
- lead to W03.

**PLA-08.f** Nothing waits for an objection. There is no review window before dispatch. A heads-up proceeds unless the operator objects (`PLA-03.d`).

**PLA-08.g** The publication's read shows any objection on the plan revision the result was built under.

**PLA-09. Checkpoints are derived from committed records, and reach the operator as one digest per Story, on the dashboard feed and in the Lead's chat.**
- **The checkpoints:**
  - an approval unit accepted at tier 0–1, with its "done when" and pieces;
  - a Ticket plan accepted;
  - a Ticket landed;
  - a decision made on the operator's behalf, including a re-split;
  - a heads-up on a test change;
  - a flagged mock or fixture change judged not overarching (`PLA-03.g`);
  - a test or file the Lead added outside a Ticket's accepted paths (`PLA-03.f`);
  - a hold.
  - The kinds are those the decision's question names (`2026-12-01-operator-checkpoints-and-objections.md:9-14`), and their placement is decided at `:28-30`. The added test or file is the operator's (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:19`). Counting the approval unit's acceptance as "a plan accepted", and the flagged mock change as a test-change entry, is INFERRED.
- **What a plan checkpoint shows:**
  - the unit, the plan revision and its digest;
  - the traced items, pieces and commitments;
  - the proposed class, the assessor's class, the effective class, and what set the tier;
  - when the assessment lands, the assessor's minimum, its findings as written, never the Lead's summary of them, and the unit's assessment history (`PLA-07.g`);
  - any change named in `PLA-03.d`;
  - how to object.
- **One per record:** a retry or a resume does not repeat it.
- **Where:** beside the Story and the requirement it concerns (`:30`). A lone Ticket's checkpoints form its own digest. An Epic's own checkpoints go in its digest. INFERRED for the last two.

**PLA-09.a** A notification goes out only for an item waiting on the operator: a sign-off, a PIN in the confirmer, a hold, a heads-up the operator may want to stop (`:31`), or a request AEW rendered for the operator's decision, such as a withdrawal request. A checkpoint that waits on nothing notifies nothing.

**PLA-10. A plan that depends on the operator's open question waits; everything else continues.**
- A question names the requirement items it affects.
- A Ticket whose trace reaches an affected item is held. The trace decides this, not the Lead's label (`PLA-R10`).

**PLA-11. After the cut-over, if the operator's gates policy turns the plan assessment off for a class from 1 up, or configures no assessor, new dependent dispatch at that class holds.**
- The Lead accepts in place of the operator only while the independent assessment checks the plan (decision item 1, `:26`).
- `aew operator confirm plan` does not come back: item 3 retires it.
- Turning the assessment off is the designer's ruling on item 12.
- With no assessor, approval units default to tier 2, unless the operator's policy class places them lower (`PLA-05.a`), and their Ticket plans from Class 1 hold here. INFERRED: with no assessor, no plan assessment can run, so this follows from the same ruling.

**PLA-12. The cut-over is one change that turns on these together, and in that same change retires the operator's confirmation of plans:**
- the operator's recorded instructions, with the capture verified at trusted ingress;
- the approval unit's approval at every tier, piece by piece, with the assessor's class read first (`PLA-05`, `PLA-15`);
- the requirement trace and the re-split check (`PLA-03`, `PLA-04.b`);
- the dispatch gate from Class 1 at every entry point, with an assessor configured, and the approval check at every class (`PLA-06.b`, `PLA-07`);
- the objection, the checkpoint digest and the notifications (`PLA-08`, `PLA-09`).

**PLA-12.a** There is no state, at or after the cut-over, in which a Lead's plan acceptance at Class 1 or above leads to dependent dispatch with neither the operator's confirmation nor all five parts in force (`PLA-11`).

**PLA-12.b** These do not retire:
- the publish confirmation (`operator_decisions.py:58-62`, PUBLISH);
- `aew operator confirm` itself, and its refusal in a Lead session. It gains the approach kind (`PLA-05.d`).

**PLA-12.c** An attempt in flight keeps its pinned plan. The new guards apply before each new attempt.

**PLA-12.d** A Ticket plan proposed but not accepted at the cut-over is accepted under `PLA-04`, and its approval unit needs an approval first. A Story or Epic plan proposed but not accepted is put to the operator as its approach.

**PLA-12.e** The amendments (`PLA-14` to `PLA-18`) are adopted before the cut-over. The operator performs the cut-over by adopting the gate policy that turns on `PLA-12`'s parts (the designer's ruling on item 7). `PLA-Q13` proves there is no window between the two.

**PLA-12.f** An approval unit open at the cut-over with no approval under `PLA-05` is put to the operator at its tier, with the assessor's class read first.
- Ticket plans accepted before the cut-over keep their acceptance, and the operator's confirmation each consumed.
- New dependent dispatch under the unit holds until it is approved (`PLA-06.b`). Attempts in flight continue (`PLA-12.c`).
- INFERRED: the cut-over must leave no Ticket dispatching under a unit the operator never approved at its tier.

**PLA-13. After the cut-over, V-01's step 5 is the approval of V1's Ticket at its tier.**

**PLA-13.a** V1's Ticket is a lone root Ticket, so step 5 serves W01, and approves its "done when" only. Its plan is the Lead's.

**PLA-13.b** Before step 5, the assessor records the Ticket's class from its facts (`PLA-05.j`). INFERRED: this is where the class read falls on V1's path.

**PLA-13.c** By tier:
- Class 0–1: a "done when" line with no PIN;
- Class 2: the operator's captured yes to AEW's request, with no PIN, or a PIN on a hard trigger;
- Class 3–4: one PIN, or `aew operator confirm`'s approach kind where G3 does not count.

**PLA-13.d** The oracle takes step 5's protection from the scenario's tier. The budgets stay derived, never hand-kept (A-48's F1).

**PLA-13.e** The Lead's acceptance of the Ticket's plan is not an operator decision, and it is not counted as one.

**PLA-13.f** At Class 1 and up, the plan assessment comes between step 5 and step 6a. Steps 6a, 6b and 7 are unchanged.

**PLA-13.g** Before the cut-over, step 5 is unchanged.

**PLA-14. Amendment, owed by item 4 and shaped by the 2026-12-01 and 2026-12-05 decisions: W02 is narrowed to scope change, from the cut-over. Its re-split clause and its addition clause are loosenings the operator decided, adopted with it.**
- The addition clause is the operator's: it "loosens W02 and I5-03 for this case", and "The amendment is carried in PLA's W02 narrowing (PLA-14) and adopted with it" (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:24`).
- **On A-32's W02 row** (a pointer on A-32's adoption record, and a note in the generator's template; the generated rows and the `.json` keep their bytes):
  > **W02's reading (PLA, adopted by addition; in effect from the cut-over that `PLA-12` defines).** `APPROVE_PLAN_OR_SCOPE_CHANGE` is the competent authority's decision on a change to accepted scope. A scope change changes an accepted objective, requirement item, acceptance criterion or "done when", or decision-bearing commitment; the parentage; an accepted piece of an approved Story's or Epic's approach other than by a re-split; or a Ticket's accepted scope paths other than by a re-split or a proportional addition. A change that drops or alters a requirement is always a scope change. A re-split keeps every requirement item and commitment serviced by the trace, keeps every Ticket's paths inside the paths the approach's accepted pieces name, apart from proportional additions, and keeps the operator's piece-by-piece decisions. A test-suite change a re-split adds follows `PLA-03.d`. A proportional addition adds tests, and files that make sense, to a Ticket outside its accepted paths, proportional to the work. It is the Lead's act, with no decision, recorded on the Ticket and shown in the operator's checkpoint digest. Proportion is judged from the diff and by an independent assessor, from facts, before the attempt result that carries the addition is accepted, never from an agent's label. An addition the assessor judges not proportional, or not making sense, or any addition while no assessor is configured, is a scope change; until the assessor has judged it, the result that carries it is not accepted. Removing tests, a massive refactoring, and a change to a suite's flow or to its overarching mocking logic follow `PLA-03.d`, and an addition that drops or alters a requirement is a scope change. A hard trigger on an added path still applies. Accepting a piece that the operator's approval left pending is not a scope change. Whether a change is a scope change is read from records and the requirement trace, never from an agent's label. Accepting a Ticket's implementation plan, a re-split, and a proportional addition are not W02: they are the Lead's acts, and a Ticket plan is checked by an independent plan assessment before dependent dispatch. W02 stays on `DECIDE_WORK_PROPOSAL` at every class. The row's ID, symbol, owner, origin, wire action and protection are unchanged. Before the cut-over, W02 reads as adopted.
- **On A-29's adoption record, read with `I5-PROFILE.md:29`** (the fit table's W02 row):
  > From the cut-over (`PLA-12`), W02 serves a change to accepted scope only (`PLA-14`), at every class.
- **On A-29's adoption record, read with `I5-03`** (`I5-PROFILE.md:128`):
  > From the cut-over (`PLA-12`), `I5-03` is read with `PLA-14` and `PLA-15`. A Ticket's implementation plan is the Lead's engineering record, bound to its Ticket's accepted revision. It is not WIS accepted content. A new plan revision is not a revision under "A revision always takes a decision", unless it is a scope change under `PLA-14`'s reading. A revision of an approved Story's or Epic's approach, or of a Ticket under it, that is a re-split under `PLA-14`'s reading is accepted as in-scope decomposition when ADC issues a current in-scope determination for exactly that proposal and AEW's re-split check holds on records; it is not "a revision of existing work" under `:176`. A proportional addition under `PLA-14`'s reading, of tests, or files that make sense, to a Ticket outside its accepted paths, is not a revision under "A revision always takes a decision", and not "a revision of existing work" under `:176`: WIS records it on the Ticket, attributed to the Lead's generation and to the independent assessor's judgement of proportion. Accepting a piece that an acceptance left pending completes that acceptance, under `PLA-15`; it is not a revision. Any other revision is proposed as a revision (`I5-02`'s `revises`), and decided through `DECIDE_WORK_PROPOSAL`.

**PLA-15. Amendment, from items 2 and 5 of 2026-11-30 and items 1 and 5 of `APPROVE-AT-STORY-OR-EPIC-2026-12-01`: the approval unit is accepted at its tier. It loosens W01 and W16 below Class 3, so it is adopted apart.**
- **The text `I5-03` is read with** (a pointer on A-29's adoption record, read with `I5-PROFILE.md:128`):
  > **In effect from the cut-over that `PLA-12` defines.** WIS accepts the proposal of an approval unit without `DECIDE_WORK_PROPOSAL` only when ADC issues a current tier determination for exactly that proposal. An approval unit is a Story or an Epic, or a Ticket with no Story or Epic above it. Its proposal is a root (W01), or a child that ADC's in-scope determination does not cover (W16). A Story's or Epic's proposal holds its requirements and its approach as structured pieces; a lone Ticket's holds its requirements only. The determination names the proposal's digest, its unit, and a tier below 3. That tier is the highest of: the class an independent plan assessor recorded for exactly that proposal from its facts, without the proposer's narrative or proposed class, or the operator's own typed decision on that class; the inherited and policy floors; any class AEW's own predicates require; the proposer's proposed class; and any carried minimum. With no assessor's record and no such operator decision, the tier is 2, unless no assessor is configured and the operator's own gates policy sets a lower class for that work. A tier below 2 rests only on the assessor's record, the operator's typed decision, or that policy class, never on an agent's label (Candidate reason: `CLASS_LABEL_NOT_DETERMINATION`). In addition:
  > - at tier 0 and 1, the proposal holds a "done when" statement and, for a root, names the operator's recorded instruction;
  > - at tier 2, the operator approved by a captured chat turn on the operator's own local channel answering a request AEW rendered, or by an operator-only typed command, bound to the operator, the request, the unit, the proposal and its digest, and recorded piece by piece; and no hard trigger applies.
  >
  > A dashboard or other remote surface never approves. WIS records the accepted revision attributed to the determination and, at tier 2, to the operator's approval, piece by piece. An acceptance, on this path or through `DECIDE_WORK_PROPOSAL`, may be partial: only the pieces the operator approved are accepted, and the others stay pending in the same proposal. Accepting a pending piece later, with its revised content and new digest, at the unit's tier and through the same path, completes that acceptance; it is not a revision of accepted work. At tier 3 and 4, and on a hard trigger, only `DECIDE_WORK_PROPOSAL` accepts. A revision of accepted work and an intake are never accepted this way. On this path WIS records the request link, and closes a moved asker's proposal, as on A-29's other paths (`PL01-02`, `PL01-03`). When the tier under the unit rises, or a hard trigger first applies, the acceptance stands for what is in flight, and no new dependent effect relies on it until the unit is accepted at the new tier.
- **On A-29's adoption record, read with `I5-PROFILE.md:28` and `:30`** (the fit table's W16 and W01 rows):
  > From the cut-over (`PLA-12`), below tier 3 this row is also served by `PLA-15`'s tier determination at the Story, Epic or lone Ticket level, with no `DECIDE_WORK_PROPOSAL`.
- **On A-32's adoption record, read with the W01 and W16 rows** (`AEW-86-Action-Classification-2026-10-22.md:118`, `:124`):
  > From the cut-over (`PLA-12`), below tier 3 this row may be accepted through `PLA-15`'s tier determination, at the Story, Epic or lone Ticket level. The row's ID, symbol, owner, origin, wire action and protection are unchanged.
- **On A-50's `PL01-02`** (a pointer on A-50's adoption record):
  > From the cut-over (`PLA-12`), the paths are four: A-29's three, and `PLA-15`'s.

**PLA-16. Amendment: V-01's matrix (A-48).** Pointer lines on A-48's adoption record, each in effect from the cut-over (`PLA-12`) and each naming the matrix line it is read with:
- **With `:51-53`:** "the assessor's findings reach the dispatch gate, the operator's checkpoint digest, and the Lead's acceptance of any later plan revision, as written. A material finding blocks dependent dispatch (`PLA-07`, `PLA-09`)."
- **With `:57`:** "steps 3, 7, 10, 12 and 13 keep their G3 actions. Step 5's protection is read from the Ticket's tier (`PLA-13`)."
- **With `:99`:**
  > step 5 is **decide: the approval unit**. For V1's lone root Ticket it serves W01 at the Ticket's tier, and approves its "done when" only:
  > - at tier 0–1, none: a "done when" line;
  > - at tier 2, the operator's captured yes to AEW's request;
  > - at tier 3–4, `DECIDE_WORK_PROPOSAL`, with a G3 client and the confirmer.
  >
  > The assessor reads the Ticket's class from facts before step 5. The Ticket's plan is the Lead's (`PLA-04`).
- **With `:116`:** "F1's record above stands as history. Read from the cut-over, step 5 is W01, G3 at tier 3–4 only."
- **With `:140`:** "F1's record above stands as history. Read from the cut-over, V1's decisions are the Ticket's approval and the publish."
- **With `:224`:** "reliance a plan records reads as held until an accepted revision carries it (`PLA-02.b`)."
- **With `:228`:** "a consumption carried by an accepted revision costs that revision's decision. One a plan records alone is held, and costs no PIN (`PLA-02.b`)."

**PLA-17. Amendment: the designer's reading of 2026-10-31.** A pointer line on `2026-10-31-operator-plan-assessment-from-class-1.md`:
> From the cut-over (`PLA-12`), `:26` reads: the findings reach the dispatch gate and the operator's checkpoint digest as written, and the operator's approval of an approval unit or a scope change shows any open ones under that unit (`PLA-09`, `PLA-R11`). Dismissing one stays the operator's (`PLA-07.d`).

**PLA-18. Amendment: A-40's `WISR-X02`.** A pointer line on A-40's adoption record (`2026-10-25-operator-adoption-WISR-r2.2.md`), read with `WISR-POSITION.md:238`:
> From the cut-over (`PLA-12`), "The Ticket's accepted plan records consuming that claim" reads: the Ticket's accepted revision carries the consumption. A consumption the plan records alone is held (`PLA-02.b`).

## Interfaces

- **The wire:**
  - no O-01 byte moves, no new wire version, and `DECIDE_WORK_PROPOSAL` stays `PROTECTED_G3`;
  - at Class 3 and 4 it needs WIS on G3's owner list (`G3-OWNERS-WIS-CNI-R01-2026-11-30`) and `I5-08a`'s content read;
  - the confirmer renders the piece decisions, and the pending pieces, in the digest it shows (`PLA-05.i`);
  - **Candidate:** a later `DECIDE_WORK_PROPOSAL` over a unit's pending pieces names the same proposal, as its remainder (`PLA-15`);
  - no O-01 0.9 action carries the operator's assessment decision (`PLA-07.d`);
  - **Candidate:** `PLA-15`'s path is an owner-to-owner step from ADC to WIS, like the in-scope determination, not an O-01 command.
- **ADC's tier determination (Candidate, owed):**
  - inputs: the proposal's digest and unit; the assessor's class for that proposal (`PLA-05.j`), and any operator class decision on it (`PLA-05.k`); the tier AEW computed (`PLA-05.a`); the project's floors from the operator's gates policy, and, with no assessor configured, the policy's class for the work; any carried minimum; the hard triggers (`PLA-05.c`);
  - refusals: `CLASS_LABEL_NOT_DETERMINATION` when a tier below 2 rests on none of the assessor's record, the operator's typed decision, or, with no assessor configured, the operator's policy class; a hard trigger; a tier of 3 or more; a stale digest.
- **The engine:**
  - **`work_ops.plan_accept`:** at the cut-over it stops consuming the plan confirmation, takes Ticket plans only, and gains `PLA-04.a`'s and `.b`'s checks;
  - **`operator_decisions`:** keeps PUBLISH, gains an approach kind (`PLA-05.d`); PLAN retires at the cut-over (item 3);
  - **`plan_assurance`:** on by default from Class 1, with new blockers for an objection, an unapproved unit, a piece not accepted, and a carried minimum or finding (`PLA-06.b`, `PLA-07.c`, `PLA-07.g`); it reads the Ticket's effective class from `PLA-05.l`;
  - **`gates`:** a Ticket's effective class is raised to its approval unit's tier, and the Lead's class only raises (`PLA-05.l`);
  - **owed: the class read of an unaccepted proposal** (`PLA-05.j`), with the facts-only input and the proposed class withheld;
  - **owed: the assessor's read of an attempt result's test changes** (`PLA-03.i`), before the result is accepted;
  - **`requirement_ops.approve`:** gains the Class 0–1 record, the Class 2 request and capture, and the piece decisions with their pending pieces. Class 3–4 goes through G3, or the approach kind;
  - **owed: the decision requests** (`PLA-05.h`) for sign-offs, class and finding decisions, and withdrawals;
  - **owed: the re-split check** (`PLA-03.e`) and the diff detector (`PLA-03.g`);
  - **owed: the addition read** (`PLA-03.f`): each path added outside a Ticket's accepted paths, with its size, found from the diff, and the assessor's judgement of proportion before the result is accepted.
- **WIS (Candidate):** a record of each addition on the Ticket, attributed to the Lead's generation and the assessor's judgement, which is not a revision of accepted work (`PLA-03.f`, `PLA-14`).
- **The Lead's surface:**
  - a typed route for its Ticket plan acceptance, so the acceptance is no counted shell call;
  - the structured approach's form (`PLA-01.h`);
  - each objection in its wake, with the place to answer it;
  - the refusal texts for `PLAN_CLASS_TOO_LOW`, for an approval unit not approved at its tier, for a piece not accepted, for a tier that rests on a label, for a failed re-split, for a kind 4 change awaiting sign-off, and for an addition awaiting the assessor's judgement or judged not proportional.
- **The operator's surface:**
  - the approval request in chat, with each piece and its id;
  - the per-Story checkpoint digest, in chat and on the dashboard feed;
  - notifications for waiting items only;
  - the objection control in chat and on the dashboard; the withdrawal request shown with each Lead answer; the withdrawal command;
  - the Class 2 fallback command and `aew operator confirm`'s approach kind;
  - the class and finding decisions, by request or command;
  - the gates policy's floors, its class for work where no assessor is configured, and the assessor's card.
- **The dashboard:** shows what waits for the operator and links to it. It raises objections under its authenticated session. It has no approve or withdraw control.
- **The vertical oracle:** step 5's protection is read from the scenario's tier (`PLA-13.d`).
- **Depends on:**
  - the recorded instructions (`RECORDED-INSTRUCTIONS-2026-11-30`), with the capture verified first;
  - the G3 owner list;
  - `I5-08a`'s read;
  - an assessor configured in the gates policy (`PLA-11`).

## The gate

| Check | What it requires |
|---|---|
| **PLA-Q01** | Before the cut-over, a Lead session's plan acceptance with no operator confirmation is refused, as today, and V1's oracle still counts step 5 as G3, even with `PLA-14` to `PLA-18` adopted |
| **PLA-Q02** | After the cut-over, given an approval unit approved at its tier, the Lead accepts a Ticket plan with no operator step. The record names the Lead's generation, the revision and the digest. The Lead cannot accept a Story's or Epic's plan: it is refused as an approach awaiting approval |
| **PLA-Q03** | A Ticket plan acceptance under a unit with no approval, one approved below its current tier, or one serving a dropped or pending piece, is refused, naming the fix |
| **PLA-Q04** | Through every dispatch entry point, a Class 1–4 Ticket is not dispatched when it has no current assessment of its accepted revision, a changed trace, an open or carried material finding, a class below the assessor's or a carried minimum, an open objection, an approval unit not approved at its current tier, or a piece not accepted. Preparatory, review and verification roles still dispatch |
| **PLA-Q05** | A Lead session cannot dismiss a finding, settle a class, approve an approach, withdraw an objection, choose the assessor's card or waive the gate, by command, typed tool or argument |
| **PLA-Q06** | A revision that changes a traced item's or commitment's digest, leaves one unserved, implies a parentage WIS does not hold, or fails the re-split check, is a scope change, whatever the Lead labels it, and the Lead cannot accept it |
| **PLA-Q07** | At Class 2, a Lead quote, a reason string, a transcript, a forged or replayed approval, a stale digest, a yes with Lead text between it and the request, a yes with two requests pending, and an expired request each authorize nothing. With the capture unavailable, the approval stays pending until captured or given by the fallback. A chat turn that answers no AEW request counts as no sign-off, piece decision, class or finding decision, or withdrawal |
| **PLA-Q08** | Below Class 3, each hard trigger, including a mutating unit with no scope, a protected path in a piece, and an assessment's `requires_g3`, asks for G3, and the Lead cannot suppress the trigger |
| **PLA-Q09** | Where G3 counts, G3 failing or not answering holds dependent work, consumes nothing and falls back to no other channel. Where G3 does not count, only `aew operator confirm`'s approach kind serves, and the approval holds until it exists |
| **PLA-Q10** | A tier raised under a unit above its approval's tier, or a hard trigger first applying under it, holds new dependent dispatch until the unit is approved at the new tier or through G3. In-flight attempts keep their pinned plan |
| **PLA-Q11** | An objection holds the dependent work, and survives a new plan revision, the Lead's answer and a restart. The Lead's answer is shown with a withdrawal request bound to the objection's id, and notifies. Only the operator's withdrawal command, or a reply answering that request, ends it. A turn answering no withdrawal request never withdraws it, and neither does the dashboard |
| **PLA-Q12** | Checkpoints appear once per committed record across a retry and a resume, batched in one digest per Story in chat and on the dashboard feed, and show the findings as written and the assessment history |
| **PLA-Q13** | Across any order of policy changes, there is no state where the plan confirmation is not required and a Class 1–4 dependent dispatch runs with any of `PLA-12`'s five parts off. Turning the assessment off for a class from 1 up, or configuring no assessor, holds that class's new dependent dispatch |
| **PLA-Q14** | After the cut-over, the publish confirmation is unchanged, and `aew operator confirm` is still refused in a Lead session |
| **PLA-Q15** | A root with a Lead's summary in place of the operator's recorded instruction is refused (`ORIGIN_SOURCE_MISSING`) |
| **PLA-Q16** | The oracle derives step 5 from the tier: no PIN at tier 0–1, none at tier 2 without a trigger, one at tier 3–4. A test asserts each |
| **PLA-Q17** | A unit the Lead proposes at Class 0 or 1 is approved at the higher of its proposed class and the assessor's. A tier below 2 is refused when it rests on none of: an assessor's record for exactly that proposal, the operator's typed decision, or, with no assessor configured, the operator's policy class. With no assessor configured and no policy class for the work, the tier is 2. No Lead input lowers it |
| **PLA-Q18** | A turn that is automated, relayed, scheduled, from another agent or session, or from a remote surface counts as no approval, sign-off, decision, withdrawal or recorded instruction. A dashboard objection under its authenticated session is recorded and holds work. A dashboard approval or withdrawal is refused |
| **PLA-Q19** | A re-plan keeps the highest assessed minimum and the open material findings. Only a later assessment that names a finding resolved, or the operator's decision, clears them. A minimum of 3 or more is never lowered |
| **PLA-Q20** | An assessment decision where the assessor asks for G3 below Class 3 holds, and is not taken through any local channel |
| **PLA-Q21** | Test removal is detected, and a mock or fixture change flagged, from the diff. Before a result whose test changes no accepted piece names is accepted, the assessor records their kind from facts. Kinds 1–3 give a heads-up checkpoint and a notification, and work proceeds. A kind 4 change, and a flagged change not yet judged or with no assessor configured, is not accepted, integrated or offered for publish until the operator's sign-off at the tier is recorded. A flagged change judged not overarching is listed in the digest, and notifies nothing |
| **PLA-Q22** | A change to a Ticket's accepted scope paths beyond a re-split, or on a lone Ticket, other than a proportional addition (`PLA-03.f`), goes through `DECIDE_WORK_PROPOSAL` with one PIN at every class. So does an addition the assessor judges not proportional, and any addition with no assessor configured |
| **PLA-Q23** | A piece-by-piece answer binds only when AEW parses exactly one decision per named piece. A dropped piece is not accepted. A deferred, narrowed or widened piece stays pending, and its Tickets do not dispatch until the operator accepts it at the tier; that later acceptance is not treated as a revision of accepted work. At tier 0–1, an objection naming a piece holds its Tickets and records no piece decision. The record holds each decision |
| **PLA-Q24** | The assessor's input for an approval unit, a Ticket plan and a result's test changes holds no Lead narrative and no proposed class. Both classes are recorded, and the higher governs |
| **PLA-Q25** | When the Lead disputes the assessor's class, a new revision does not lower the carried class. Only the operator's typed decision through a counted channel lowers it, and never from 3 or more |
| **PLA-Q26** | A re-split that keeps every item and commitment serviced, stays inside the accepted pieces' paths apart from proportional additions (`PLA-03.f`, judged under `PLA-Q32`), and keeps the piece decisions is accepted with no operator step. Failing any one, it is refused as a scope change. A test change it adds is handled under `PLA-03.d`, not refused |
| **PLA-Q27** | Only an item waiting on the operator notifies. A checkpoint that waits on nothing notifies nothing |
| **PLA-Q28** | A W02 scope change takes one PIN at every class, Class 0 included |
| **PLA-Q29** | The assessor's class for an approval unit is recorded before the approval request is issued. A request issued with no such record, while an assessor is configured, is refused |
| **PLA-Q30** | A Ticket the Lead labels Class 0 under a tier-2 unit has effective Class 2, and is not dispatched without a plan assessment. A Ticket is Class 0 only under a tier-0 unit with AEW's Class 0 predicate holding |
| **PLA-Q31** | At the cut-over, a Ticket plan accepted before it, under a unit with no approval under `PLA-05`, dispatches no new attempt until the unit is approved at its tier. An attempt in flight continues |
| **PLA-Q32** | After the cut-over, a test or file added outside a Ticket's accepted paths, on a lone Ticket or under a Story or Epic, is found from the diff with its size. A result that carries it is not accepted, integrated or offered for publish until the assessor, given facts only, records its judgement. One judged proportional is accepted with no operator step, recorded on the Ticket, and listed in the digest, with no notification. The Lead's label never decides it. An added protected path still raises the hard trigger. A test removal, or a flow or mocking-logic change, in the same result is still handled under `PLA-03.d` |

## Scenarios

**PLA-X01.** Given the cut-over and a one-line fix, as a lone Ticket, in a project that configured its check:
- The operator types "fix this one-line bug" on their local channel, and AEW records the turn.
- The Lead creates the Ticket with a "done when" naming the configured check, and proposes Class 0.
- The assessor reads the requirement records and the Ticket's facts, and records Class 0. ADC's tier determination accepts it at tier 0.
- The Lead proposes the plan. It passes the plan lint, and the Lead accepts it. No plan assessment runs.
- The operator's digest shows two checkpoints for step 5: the Ticket accepted at tier 0, and its plan accepted. The change runs, a third checkpoint shows it landed, and then comes the publish PIN.
- Step 5 costs no PIN and no prompt.

**PLA-X02.** Given the same fix where the check is not configured:
- The assessor records Class 0. AEW's predicate raises it to 1 (`PLA-05.e`). No prompt.
- The Lead accepts the plan. Dispatch waits for the plan assessment. The assessor records minimum 1 and no material finding.
- The worker is dispatched, and the digest shows the assessor's record.
- With no assessor configured and no policy class for the work, the tier is 2: one captured yes. The Ticket's plan then holds (`PLA-11`).

**PLA-X03.** Given a Ticket under a Story approved at tier 2:
- The Ticket plan's assessor records minimum 3. Dispatch is refused, `PLAN_CLASS_TOO_LOW`, and the Story needs approval at the tier-3 channel, with one PIN.
- The Lead disagrees, and re-plans. The new revision's assessor records minimum 1. The carried minimum stays 3 (`PLA-07.g`).
- The operator cannot lower a minimum of 3. The Story is approved at tier 3 with one PIN.

**PLA-X04.** Given a Story at tier 2:
- AEW issues an approval request in the Lead's chat, and renders the Story, the revision, the digest and its five pieces. The operator answers "approve all", and AEW binds that turn to the request.
- In a second run, the Lead writes "the operator approved" in its own message, and nothing is recorded.
- In a third, the Lead asks an unrelated question after the request, and the operator's "yes" binds nothing. The request stays pending.
- In a fourth, the capture is down, and the approval stays pending until the operator uses the fallback command.
- In a fifth, the operator clicks a dashboard link. The dashboard shows the request and links to the chat. It has no approve control.

**PLA-X05.** Given an accepted Ticket plan:
- The Lead revises it to drop a traced requirement. The revision is a scope change, and the Lead cannot accept it.
- The Lead keeps the requirement, proposes the W02 change through `DECIDE_WORK_PROPOSAL` with one PIN, or sets the Ticket aside under the operator's decision of 2026-11-30 on Tickets.

**PLA-X06.** Given an accepted plan and a running worker:
- The operator objects from the dashboard. AEW records it with its source. The running attempt continues, and no new attempt starts under that revision.
- The Lead answers, and accepts revision 3. Dispatch stays held. AEW shows the answer in chat with a withdrawal request for that objection, and notifies the operator.
- The operator replies "ok, go ahead" to that request. AEW parses it as a withdrawal, binds it to the objection's id, and dispatch resumes.
- In a second run, the Lead writes more text before the operator's "ok", so the reply answers no pending request. The objection stands until the operator answers a fresh withdrawal request or runs the withdrawal command.

**PLA-X07.** Given an Epic approved at tier 2, whose approach names two Stories:
- The Lead creates the Stories and their Tickets that the approach names, and accepts the Ticket plans.
- A third Story, which brings requirement items the Epic's approval does not hold, is W16, approved at its own tier (`PLA-01.a`).
- A later Ticket plan names a protected path. The hard trigger holds new dispatch under the Epic until it is approved through G3 (`PLA-06.a`).

**PLA-X08.** Given the cut-over, the operator's policy turns the assessment off for Class 1. New Class 1 dependent dispatch holds (`PLA-11`).

**PLA-X09.** Given no cut-over yet, with `PLA-14` adopted:
- A Lead's plan acceptance without a confirmation is refused.
- V1's step 5 counts one PIN.

**PLA-X10.** Given a tier-3 Story:
- On a host where G3 counts, G3 does not answer. The approval holds, and nothing is consumed.
- On a host where G3 does not count, the operator sees the standing's reason and fix, and approves through `aew operator confirm`'s approach kind. Until that kind is built, the approval holds.

**PLA-X11.** Given a Story at tier 2 with pieces P1 to P4:
- The operator answers "approve P1 and P2, drop P3, defer P4". AEW parses one decision per piece, and shows that P3 alone served one requirement item before it binds. P1 and P2 are accepted. The record holds each decision, that item as dropped by the operator, and P4 as pending. P4's Tickets do not dispatch until the operator accepts P4 through a later request.
- In a second run, the operator answers "approve, but narrow P2 to the CLI only". P2 stays pending. The Lead revises P2, the assessor reads it, and AEW renders P2 for approval. The operator's yes completes the Story's acceptance.
- In a third, the operator answers "looks fine, but maybe less on P2". AEW cannot parse one decision per piece. The request stays pending, and the Lead is not asked to interpret it.
- In a fourth, the Story is at tier 1. The operator objects to P3 from the dashboard, and P3's Tickets hold. The Lead answers with a re-split that moves P3's remaining work into P1's Ticket. Every item stays serviced, and AEW's check passes. The operator answers the withdrawal request, and work resumes.

**PLA-X12.** Given a Story approved at tier 2, whose approach names a test removal in piece P1:
- The Ticket for P1 removes those tests. Nothing more is asked.
- A Ticket for P2 removes other tests the approach does not name. AEW detects it from the diff. A heads-up checkpoint goes in the digest, and the operator is notified. The work proceeds.
- A Ticket for P3 moves a suite's mocks to real sockets. AEW flags the fixture change, and the assessor judges it overarching. The result is not accepted until the operator's chat yes to AEW's sign-off request is recorded.
- A Ticket for P4 adds one mock to an existing fixture. AEW flags it, and the assessor judges it not overarching. It is listed in the digest, with no notification.
- A Ticket for P5 restructures the suite's setup flow. The assessor reads the result and judges it kind 3. A heads-up goes out, and the work proceeds.

**PLA-X13.** Given an approved Story with Tickets T1 and T2:
- The Lead merges T2 into T1. Every item stays serviced, the paths stay inside the approach, and no piece decision changes. The re-split is the Lead's, and appears as a checkpoint.
- T1's worker then adds a test file outside the approach's paths, on the same scale as the work. AEW finds it from the diff, and the assessor judges it proportional before the result is accepted. It is the Lead's, recorded on T1, and listed in the Story's digest, with no notification (`PLA-03.f`).
- In a second run, T1's worker adds a new test framework and thousands of lines of mocks for a small change. The assessor judges it not proportional. That is a scope change: W02, one PIN, and the result is not accepted until then.
- In a third run, the Lead moves T1's accepted paths to another module, adding no tests. That is not an addition. It is a scope change: W02, one PIN.

**PLA-X14.** Given a Story the Lead proposes at Class 1:
- The assessor, given facts only, records Class 2. The tier is 2, and the operator is asked for a chat yes.
- The Lead disputes. The operator lowers it to 1, by an operator-only typed command bound to the assessment, or by answering AEW's class-decision request. The tier is 1, and the record shows both classes and the decision.

**PLA-X15.** Given a Story approved at tier 2:
- The Lead creates a Ticket under it and labels it Class 0. Its effective class is 2 (`PLA-05.l`).
- The plan passes the lint, and the Lead accepts it. Dispatch waits for the plan assessment, which records minimum 1 and no material finding.
- The worker is dispatched. No operator prompt or PIN is added.

## Rulings

**PLA-R01. The approval is anchored at the Story or Epic.**
- **The words:** the operator's "a story or epic is the level where i wanted to apporve" (`2026-12-01-operator-approves-at-story-or-epic.md:15`), and item 2 of 2026-11-30's "the level above a Ticket" (`:27`).
- **A lone Ticket** has no level above it. So it is its own approval unit, and only its "done when" is approved (`:25`).

**PLA-R02. W02 keeps its ID, symbol and protection, and is narrowed by a reading.** IDs are never renumbered. Renaming the symbol would move O-01 bytes for no gain. W02 keeps its PIN at every class (the designer's ruling on item 2b): "dropping a requirement is always the operator's act" (`2026-11-30-operator-lead-manages-tickets-requirements-stay-serviced.md:33`).

**PLA-R03. A Ticket plan is not WIS content, or every plan revision is a PIN.** `I5-03`'s "A revision always takes a decision" would make it one, which the operator rejected on 11-08 and 11-30. The wire design already maps `plan.propose` to an engine call, not an O-01 action (the designer's V-01 wire design, A3).

**PLA-R04. The narrowing, the re-split and the addition would loosen W02 further if the Lead could call a scope change a re-split or a proportional addition.** So records, the trace and the assessor decide (`PLA-03`, `PLA-03.e`, `PLA-03.f`), as `EW-U02.h` requires of a class. For the addition, the operator decided it: proportion is judged "never by the Lead's own label" (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:23`).

**PLA-R05. For Ticket plans, acceptance comes before assessment; for an approval unit, the class read comes before the operator is asked.**
- A-04's `EW-U04.d` speaks of "eligible for implementation", and the designer's reading of 10-31 puts the gate "before the first dependent dispatch" (`:20`). The product assesses the accepted revision (`plan_assurance.py:41-45`). So a Ticket plan's gate is at dispatch.
- The operator decided the assessor reads the approach "Before the operator is asked" (`2026-12-01-operator-assessor-sets-the-class.md:25`). So the class read of an approval unit comes first.

**PLA-R06. An objection holds, and is not a gate.**
- The designer's reading of 11-08 adds "no plan-approval gate", so nothing waits for one.
- An objection that a new revision cleared would be empty, so a revision does not clear it.

**PLA-R07. The 11-26 ruling retires whole at the cut-over.**
- Item 3 retires `aew operator confirm plan` at the cut-over (`:28`). Ticket plans are the Lead's.
- Story and Epic plans are their approach, approved through the approval unit's channel, not through `confirm plan` (`2026-12-01-operator-approves-at-story-or-epic.md:19-21`).
- The publish stays the operator's, under `PIN-IS-THE-DECISION-2026-11-30`.

**PLA-R08. The Lead's acceptance stands in for the operator's only where the assessment runs.** Item 1 makes the assessment "the check before dependent dispatch" (`:26`). So `PLA-11` keeps a policy change from leaving no check, without reviving the retired command.

**PLA-R09. A-50 is PL01, the PoC request link, not the plan assessment.** It enters here only through `PL01-02`'s paths (`PLA-15`). The assessment's sources are A-04's `EW-U04.b` to `.i`, the operator's decision of 2026-10-31, and `ASSESSOR-SETS-CLASS-2026-12-01`.

**PLA-R10. `PLA-10` comes from the operator's F8 plan, with the coordinator's first note on it.** The trace decides the dependency, not the Lead. It only tightens.

**PLA-R11. How A-04's `EW-U04.d`, `.g` and `.h` are met after the cut-over.**
- **Implementation authorization** is the dispatch gate (`PLA-07`). It reads the assessor's record itself, so no plan is presented as "eligible for implementation authorization" while a material finding is open (`EW-U04.d`).
- **No operator Ticket plan approval is sought** after the cut-over (11-08, `:31`). Where the operator is asked to approve an approval unit or a W02 change, to sign off a kind 4 change, or to decide an assessment, that presentation shows the open findings under the unit as written (`EW-U04.g`, `.h`).
- **The checkpoint digest** shows the findings as written, and the history, never the Lead's summary (`PLA-09`).
- **The Lead's acceptance of a later revision** shows it the earlier findings, which carry forward (`PLA-07.g`).

**PLA-R12. Neither the tier nor a Ticket's class rests on the Lead's label.** The product's root class is the Lead's (`gates.py:242-246`). The operator decided the assessor sets the class, so "The Lead's own label never lowers the tier" (`2026-12-01-operator-assessor-sets-the-class.md:27`), and class disputes are the operator's typed decision (`:34`). A Lead input only raises. A tier below 2 rests only on the assessor's record, the operator's typed decision, or, with no assessor configured, the operator's own policy class (`PLA-05.a`). A Ticket's class is at least its unit's tier (`PLA-05.l`).

**PLA-R13. "Approvals only by the operator's captured chat turn … or by a PIN" excludes the dashboard and remote surfaces. It does not withdraw the operator's typed commands at their own terminal.** The designer's reading, INFERRED, named in the header's authority for the operator to see.
- The line answers where approvals come from, against "a dashboard button" (`2026-12-01-operator-checkpoints-and-objections.md:20`, `:36`).
- The operator decided typed-command channels of their own elsewhere, and never withdrew them:
  - `PIN-IS-THE-DECISION-2026-11-30` keeps `aew operator confirm` where G3 does not count (`:20`);
  - `RECORDED-INSTRUCTIONS-2026-11-30` makes an operator command the fallback "wherever capture is unavailable" (`:22`);
  - the designer's reading of 11-08 names "the endpoint's typed-back code" for Class 3–4 (`:41`).
- The designer's rulings on items 3 and 4 keep the approach kind and the Class 2 fallback on that basis.
- Both are operator-only, run at the operator's own terminal, and refused in a Lead session. Neither is a remote surface.

**PLA-R14. "A PIN is only ever at publish" is about publish against commits, runs, reviews and checks.** It does not remove the approval unit's tier 3–4 PIN or W02's PIN, which 11-08, items 2 and 5 of 2026-11-30, and item 4 of `APPROVE-AT-STORY-OR-EPIC-2026-12-01` decided. This is the designer's ruling on item 13.

**PLA-R15. The Lead's answer is necessary, and the operator's withdrawal ends the objection.**
- The operator decided the Lead "must answer before dependent work proceeds" (`2026-12-01-operator-checkpoints-and-objections.md:35`). That makes the answer a condition. It does not say the answer releases the work.
- If the Lead's answer released the hold, the Lead would decide its own objection, and the operator's only control would grant nothing. So the hold ends only by the operator's withdrawal. INFERRED, stricter.
- To keep that cheap, AEW shows each answer with a withdrawal request, so one reply ends the objection (`PLA-08.c`).

**PLA-R16. The class read happens at the approval unit, once, and again on each revision of it.** A re-split does not re-read the class. A revision that changes content does, and the highest class carries forward (`PLA-07.g`). INFERRED.

### Open for the operator

1. **Adopt `PLA-14`,** W02's narrowing, which item 4 owes. It carries two loosenings the operator decided:
   - the re-split, decided on 2026-12-01 (`2026-12-01-operator-approves-at-story-or-epic.md:26`);
   - the proportional addition of tests, and files that make sense, decided on 2026-12-05 (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:19`, `:24`).
   It loosens W02 for the re-split and the proportional addition, and `I5-03`'s "a revision of existing work" (`:176`) for both and "A revision always takes a decision" (`:181`) for the addition; for those cases only.
2. **Adopt `PLA-15`, or not.** It takes W01 and W16 off G3 below tier 3, at the Story, Epic or lone Ticket level. The operator decided the direction (item 2 of 2026-11-30, `:27`; items 1 and 5 of 2026-12-01, `:19-21`, `:27`). Adopted text says `PROTECTED_G3` at every class, so adoption is the operator's act.

**PIN and prompt count per V-01 path** (the step this position changes; other steps unchanged):

| V1, step 5 | Before the cut-over | After, tier 0–1 | After, tier 2 | After, tier 3–4 |
|---|---|---|---|---|
| PINs | 1 (W02, G3; `oracle.py:106`) | 0 | 0, or 1 on a hard trigger | 1, or the approach kind's typed-back confirmation where G3 does not count |
| Chat prompts | the chat question and `confirm plan` (today's product) | 0 | 1 captured yes | 0 |
| Notifications | none defined | 0 | 1 (a decision waiting) | 1 (a PIN waiting in the confirmer) |
| Checkpoints | 0 | 2 entries in the Ticket's digest: the Ticket accepted at its tier, and its plan accepted | 1 entry: the plan accepted | 1 entry: the plan accepted |

**Per Story or Epic** (not on V1's base path): one approval at the unit's tier covers every Ticket under it. That is 0 PINs and 0 prompts at tier 0–1, 1 captured yes at tier 2, and 1 PIN at tier 3–4, whatever the number of Tickets. Ticket plans add no PIN and no prompt. A Ticket's class follows its unit's tier (`PLA-05.l`), which adds plan assessments, and no PIN or prompt. The checkpoints arrive as one digest per Story.

Conditional additions after the cut-over, not on V1's base path:
- one PIN for each W02 scope change, at every class, including each Ticket path change beyond a re-split, and each on a lone Ticket, that is not a proportional addition (`PLA-03.f`);
- for a test or file added outside a Ticket's accepted paths and judged proportional: no PIN, no prompt and no notification, one digest entry (`PLA-03.f`). An addition judged not proportional, or any addition with no assessor configured, is one PIN, as W02. Revision 3 counted one PIN for each such test file at every class; that count is gone;
- for a kind 4 test change not in the approved approach, one sign-off at the tier: a captured yes at tier 0–2, one PIN at tier 3–4 (`PLA-03.d`). The same for a flagged mock or fixture change the assessor has not judged, or with no assessor configured (`PLA-03.g`);
- for a kind 1–3 test change not in the approved approach, no prompt: one heads-up entry and one notification (`PLA-03.d`, `PLA-09.a`). A flagged mock change judged not overarching adds one digest entry, and no notification;
- for each piece left pending (deferred, narrowed or widened), one later approval at the tier to accept it (`PLA-05.i`);
- at tier 0–1, scaling a piece down costs one objection and one withdrawal reply. A Lead re-split adds nothing. A change beyond a re-split is W02, one PIN (`PLA-05.i`);
- one approval at the new tier each time the tier rises (`PLA-06`), and one PIN when a hard trigger first applies under a unit approved without G3 (`PLA-06.a`);
- one approval for each unit open at the cut-over with no approval under `PLA-05` (`PLA-12.f`);
- one typed decision, or one reply to AEW's request, for each class dispute the operator settles (`PLA-05.k`);
- one withdrawal reply to AEW's request, or one typed command, for each objection the operator ends, with one notification when the Lead answers (`PLA-08.c`);
- with no assessor configured, one captured yes for each approval unit at tier 2, unless the operator's policy class places it lower (`PLA-05.a`); its Ticket plans from Class 1 then hold until an assessor is configured (`PLA-11`).
The Class 2 request (`PLA-05.h`), the class read (`PLA-05.j`), the result read (`PLA-03.i`) and the addition read (`PLA-03.f`) add no PIN or prompt. Totals per V-01 path are not derived here: the oracle derives them once `PLA-13.d` is built.

## Backlog

**PLA-B1.** The Lead's typed route for its Ticket plan acceptance replaces the counted shell call at V-01's step 5. This is the Lead's register row, after the cut-over design.

**PLA-B2.** A list of the decisions the Lead makes "within delegated authority", which the checkpoints report (the coordinator's note on the F8 plan).

**PLA-B3.** Story-level assessment of Ticket plans, which covers a set of Class 1 child plans. It is enabled only on the F8 plan's measurement and the visibility ruling.

**PLA-B4.** What a later or parent-scope reviewer may see, under the facts-only rule (`2026-12-01-operator-assessor-sets-the-class.md:32`). It is the designer's agenda, still open, and it bounds `PLA-07.f`.

## Not covered

- **The Lead-authored Ticket shortcut** and its alignment with the LAT draft. The F8 plan and the LAT draft disagree, and this position takes no side.
- **Waivers, closeout evidence per requirement, and amendment invalidation** (the F8 plan's §2, last item).
- **The F8 plan's qualification and measurement.**
- **W17 intake**, which is unchanged.
- **W03.** What W03 governs is unchanged, apart from `PLA-03.c`'s pointer to the operator's decision on Tickets.
- **The 11-03 interim delegation before the wire,** which is unchanged (`PLA-00`). After the wire, the operator decided it continues (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:19`), and `PLA-03.f` and `PLA-14` carry that amendment.
- **Batched publishing,** which pairs with one approval per Story (`2026-12-01-operator-approves-at-story-or-epic.md:28`). Its design is its own.

## Changes

### Changes in revision 4 (2026-12-05)

Each line names the decision applied: `LEAD-ADDS-TESTS-AFTER-WIRE-2026-12-05`, which decides revision 3's open item 3 as option (b) (`2026-12-05-operator-lead-adds-tests-after-the-wire.md:15`, `:19-24`).
- **The rule on a Ticket's scope paths is rewritten** (`PLA-03.f`). After the wire, the Lead adds tests, and files that make sense, to a Ticket outside its accepted paths, proportional to the work, with no decision. Each addition is recorded on the Ticket and listed in the digest. Revision 3's holding (every such path change W02, one PIN) is gone for these additions, and stays for every other path change beyond a re-split.
- **Proportion** is found from the diff and judged by the assessor from facts, before the result is accepted, never by the Lead's label (`PLA-03.f`, `PLA-R04`). Three readings are marked INFERRED and stricter: the point of the judgement; an addition judged not proportional is W02; with no assessor configured, an addition is W02. The hard trigger on an added path is kept.
- **The loosening is folded into `PLA-14`:** its heading, the W02 reading (the proportional addition, not a scope change, and how it is judged), and the `I5-03` pointer (not "a revision of existing work"). The header now names three loosenings.
- **Sites that made every out-of-scope path W02** now name the addition: `PLA-03`'s list, `PLA-03.a`, `PLA-03.e`'s path check, `PLA-Q22` and `PLA-Q26`.
- **The parts, `PLA-09`'s checkpoints and Interfaces** gain the addition: the Lead's act, the assessor's read, the engine's finding and record, the WIS record (Candidate), and the refusal text.
- **New:** `PLA-Q32`. `PLA-X13` is rewritten for the addition.
- **The 11-03 bullet** in "What the operator decided" and "Not covered" record that the owed choice is answered: the operator amends the text.
- **The PIN and prompt notes are recomputed.** Revision 3 counted one PIN for each test file added outside a Ticket's paths, at every class. Now a proportional addition costs no PIN, no prompt and no notification, and one digest entry. One judged not proportional, or any with no assessor configured, costs one PIN. The addition read adds no PIN or prompt. V1's step 5 is unchanged.
- **Open for the operator** now holds only the adoptions of `PLA-14` and `PLA-15`. Open item 3 is closed.
- **The research lookup was re-run.**

### Changes in revision 3 (2026-12-01)

Each line names the decision applied.
- **`APPROVE-AT-STORY-OR-EPIC-2026-12-01`:**
  - the approval moves to the approval unit: a Story or Epic, or a lone Ticket (`PLA-01`, `PLA-01.a`, `PLA-R01`);
  - one approval covers the requirements and the approach (`PLA-01`, `PLA-05`);
  - Story and Epic plans are the approach, the operator's; r2's `PLA-04.h` is reversed (`PLA-02.c`, `PLA-04.h`, `PLA-R07`, `PLA-Q02`, `PLA-12.d`);
  - a lone Ticket approves its "done when" only (`PLA-01.a`, `PLA-13.a`);
  - a re-split keeping every requirement serviced is the Lead's (`PLA-03.e`, `PLA-Q26`, `PLA-X13`). The header now names two loosenings;
  - `PLA-14` is redrafted to carry the re-split and the approval-unit wording, with a new `I5-03` pointer clause;
  - `PLA-15` is redrafted for W01 or W16 at the Story, Epic or lone Ticket level (`PLA-15`, `PLA-16`'s `:99` pointer, `PLA-X07`);
  - item 5 answered; Open item 5 closed.
- **`ASSESSOR-SETS-CLASS-2026-12-01`:**
  - the tier follows the assessor's class; floors, predicates and the Lead's class only raise; with no assessor, tier 2 unless the operator's policy class places the work lower, as the decision's fallback to r2 (`PLA-05.a`, `PLA-05.e`, `PLA-R12`, `PLA-Q17`);
  - r2's route to a tier below 2 through the Class 0 predicate is removed;
  - the assessor reads facts only, before the operator is asked, with the proposed class withheld; both recorded, higher governs (`PLA-05.j`, `PLA-07.i`, `PLA-R05`, `PLA-Q24`, `PLA-Q29`);
  - a Ticket's class follows its unit's tier, so the Lead cannot force a Ticket into Class 0 either (`PLA-05.l`, `PLA-Q30`, `PLA-X15`);
  - class disputes are the operator's typed decision, which is an input to the tier; re-planning cannot get around it (`PLA-05.k`, `PLA-05.a`, `PLA-15`, `PLA-Q25`, `PLA-X14`);
  - no assessor configured ties to `PLA-11`'s hold;
  - item 14 answered; Open item 14 closed.
- **`TEST-CHANGES-AND-STORY-SHAPE-2026-12-01`:**
  - the structured approach: requirement, change, test-suite change by kind, Ticket, order (`PLA-01.h`);
  - piece-by-piece approval with drop, defer, narrow and widen, parsed by AEW and recorded per piece. Deferred, narrowed and widened pieces stay pending, and accepting them later completes the original acceptance (`PLA-05.i`, `PLA-15`, `PLA-Q23`, `PLA-X11`);
  - r2's `PLA-03.d` (all four as W02) is replaced: covered when named in the approach; otherwise a heads-up for kinds 1–3 and a sign-off at the tier for kind 4 (`PLA-03.d`, `PLA-03.h`, `PLA-Q21`, `PLA-X12`);
  - mechanical detection from the diff, and the assessor's judgement from facts, including a read of the attempt result (`PLA-03.g`, `PLA-03.i`);
  - item 11 answered; Open item 11 closed.
- **`CHECKPOINTS-AND-OBJECTIONS-2026-12-01`:**
  - checkpoints batched per Story to the dashboard feed and the Lead's chat (`PLA-09`, `PLA-Q12`);
  - notifications only for waiting items (`PLA-09.a`, `PLA-Q27`);
  - objections from chat or the dashboard's authenticated session, reduce-only, recorded, and answered by the Lead before dependent work proceeds; each answer comes with a withdrawal request (`PLA-08`, `PLA-08.a` to `.c`, `PLA-R15`, `PLA-X06`);
  - approvals only by a captured chat turn answering AEW's request, or by PIN, never by a dashboard button (`PLA-05.g`, `PLA-05.h`, `PLA-R13`, `PLA-Q18`, `PLA-X04`);
  - item 10 answered; Open item 10 closed; r2's batched-checkpoint backlog item is removed.
- **The designer's rulings in `TRIAGE.md`:**
  - 2b: W02 keeps a PIN at every class (`PLA-01.d`, `PLA-R02`, `PLA-Q28`);
  - 3: `aew operator confirm` gains an approach kind where G3 does not count (`PLA-05.d`, `PLA-12.b`, `PLA-Q09`, `PLA-X10`);
  - 4: the Class 2 fallback command stays (`PLA-05.b`);
  - 6: an objection does not stop running attempts (`PLA-08.d`);
  - 7: the cut-over is the operator's adoption of the gate policy (`PLA-12.e`);
  - 8: adoption by addition, no new wire version (header);
  - 9: reliance a plan records is held (`PLA-02.b`);
  - 12: switching the assessment off holds that class's dispatch (`PLA-11`);
  - 13: the "PIN only at publish" reading (`PLA-R14`);
  - 15: a minimum of 3 or more means approval at tier 3 (`PLA-07.d`, `PLA-05.k`, `PLA-X03`, `PLA-Q19`).
- **The designer's holding under the 11-03 record** (`2026-11-03-operator-scope-add-Lead-alone-before-the-wire.md:19`), not an operator decision: a path change beyond a re-split, or on a lone Ticket, is W02 (`PLA-03.f`, `PLA-Q22`). The loosening alternative is Open item 3.
- **After the check of this revision's first draft:**
  - a Ticket's class follows its unit (`PLA-05.l`);
  - partial acceptance and pending pieces (`PLA-05.i`, `PLA-15`);
  - a tier 0–1 objection holds, and records no piece decision (`PLA-05.i`, `PLA-08.b`);
  - every chat decision answers an AEW request (`PLA-05.h`);
  - the result read for test changes (`PLA-03.i`);
  - the approval check at dispatch and at the cut-over (`PLA-06.b`, `PLA-12.f`);
  - the reading of mock and fixture changes (`PLA-03.g`);
  - the operator's policy class kept where no assessor is configured (`PLA-05.a`);
  - the checkpoint count, citations and INFERRED marks;
  - the withdrawal request (`PLA-08.c`).
- **The PIN and prompt table** is recomputed: notifications and per-Story digests added, a per-Story line added, and the conditional additions rebuilt.
- **Open for the operator** now holds the two adoptions and the choice on the scope add after the wire.
- **Gate checks** `PLA-Q23` to `PLA-Q31` and scenarios `PLA-X11` to `PLA-X15` are new. The research lookup was re-run.
- **Revision 2's review disposition** (the two reviews' findings and how each was fixed) is not carried. It stays with revision 2's file.

### Revision 2 (2026-12-01)

After the conformance review and the authority and security review.
- W02 stays on `DECIDE_WORK_PROPOSAL` at every class; `PLA-15` covers W01 and W16 only.
- Where G3 never counted, the typed-back confirmation, as the operator decided (`PLA-05.d`).
- The file-path carve-out is gone; a path change stays a revision; the 11-03 line's changes are W02 by default.
- Epic and Story plans are the Lead's; `PLA-11` holds instead of reviving `confirm plan`.
- The tier never rests on the Lead's label; the Class 2 request is AEW-rendered; only the local channel counts; withdrawal is by command or bound control only; minimums and findings carry forward, and the card is the operator's; hard triggers re-gate; scope-change detection reads records.
- The assessment decision at Class 3 and up holds; the "today" fact is corrected.
- Pointers move to adoption records, and cover `:57`, `:228`, A-40's `WISR-X02` (`PLA-18`), and the W01 and W16 rows.
- `EW-U04.d`, `.g` and `.h` conformance (`PLA-R11`); designer readings labelled; citations corrected (`G3-11`, `work_ops.py`); the PIN count added.

### Revision 1 (2026-11-30)

First draft, from `LEAD-ACCEPTS-TICKET-PLANS-2026-11-30` and the operator's F8 plan.
