# AEW future work register

**What this is:** the one place that lists AEW's deferred work, so that nothing designed or decided is forgotten. Each entry points to its source and names the gate it must pass before, or the milestone it belongs to.

**Authority:** none. This is an index, like `docs/design/invariant-index.md` (`AEW-INV-TRACE-001`). The governing texts are the design documents, contracts and ADRs it points to. When one of them changes, update this register in the same change. Never reinterpret a design from its entry here.

**Keeping it current:** add an entry whenever work is deferred, whether a design is accepted, a review defers a finding, or a dogfood finding is left open. Give it a target (below). When its work is accepted, or another entry absorbs it, move it to §9 *Closed* with the date and the commit, PR or document that closed it. Never drop an entry silently. When an entry waits for a decision or a design, give it an item in [`decisions-due.yaml`](decisions-due.yaml) (what is owed, by whom, by which gate or milestone, and what it blocks); the rendered [`decisions-due.md`](decisions-due.md) is the list of what is due. **Edit the data, not this page:** this file is rendered from `future-work.yaml` by `tools/register.py render`; `tests/unit/test_register.py` fails when the two differ (E30). Append a closed row anywhere in §9: `render` sorts §9 into id order, so two changes that close different entries land in different places and merge without conflict. **Add a note, never edit a Notes cell:** what a change has to say about an existing row (a slice built, a decision, a review's outcome, a pointer to new evidence) goes in a file of its own, `notes.d/<row id>/<YYYY-MM-DD>-<branch slug>.md`, which `python tools/register.py note <id>` creates for you to write; branches whose slugs differ never write the same file, so notes never conflict; every row with an id ends with a pointer to its directory, and `python tools/register.py show <id>` prints the row with its notes oldest first ([`notes.d/README.md`](notes.d/README.md)). Edit a row's cells only when what they state changes (its work, its source, its target, its closing), and never append to them. The notes already in the cells stay there. **The Now list (§1) is the build order, and the Lead keeps it current.** A new row names its milestone (Contained, V-01 or Internal alpha) or After the trace in its target. A hold group leaves the hold only when STG-12's S12-4 trace is final and S12-5's flags are decided: the designer matches each member to the requirements it would serve; a member that serves one becomes a row again, sourced to those requirement ids and placed by the operator into a milestone, and a member that serves none is dropped, with the operator's OK, one batch per group; until then nothing in a group is built, unless the operator asks for it (the development hold's exemption).

**At each milestone start** (operator, 2026-10-01): the milestone's ambiguity report goes through this register. It covers every entry whose *When* names that milestone or a gate before it, and any other open entry that fits the milestone's scope. It marks each one as **in scope**, **deferred** (with the reason) or **closed** (naming what closed it). Items with no fixed milestone may be pulled in where they fit. The operator and designer approve that scope at plan review, with the rest of the plan.

**Targets.** Every open entry's *When* (or *Target and notes*) starts with one target, in bold:

| Target | Meaning |
|---|---|
| **Gate: …** | Must be done before the named point (§1) |
| **Now** | In the build queue, whose order §1 gives and the Lead keeps |
| **Contained**, **V-01**, **Internal alpha** | Belongs to that milestone (§1) |
| **After the trace** | Held until STG-12's requirements trace is final: a hold group (`HOLD-NN`, one per adopted position) or a row waiting on the trace |
| **Designer** | Waits for a decision (§4); nothing is built before it |
| **Evaluation** | Measurement with no product code, run alongside milestones |
| **On measured need** | Only if evidence shows the cost or pain |
| **Unscheduled** | No milestone yet; the next triage it fits may pull it in |
| **Stage** | A build stage of the architecture map (`STG-NN`), built from the designer's hand-offs in the map's order; each slice adds a note on the stage's row |

The targets were reset by the register rebaseline (operator, 2026-10-24).

*History: each row carries its own dates; the file's history is `git log -- docs/implementation/future-work.yaml`. The change log kept in this line until 2026-10-05 is archived as `docs/archive/register-changelog-to-2026-10-05.md`. Nothing in this preamble changes per entry. After every sync with main, run `python tools/register.py render`, conflict or not: a clean merge can still leave §9 unsorted and the markdown stale, which `check` (and CI) refuse. When a merge conflicts, resolve `future-work.yaml` only, then render: the markdown is derived and is never merged by hand.*

## 1. Now, the milestones and the gates (in order)

**Now, in order.** The build queue, each item on the row that carries it. **The Lead keeps it current:** this register owns the build order, and the architecture map's build order points here for it. The design queue stays in the map. `python tools/register.py check` holds the list to the rows: every row it names is open and targeted **Now** or **Stage**, and every row targeted **Now** is in it. A stage is named once it is queued. A change that closes or retargets a row named here edits this list in the same change: an item whose rows have closed keeps its number, as `| <n> | closed: <row> | what it was, closed by #NNN |`, because other rows cite the numbers, and `check` holds its rows to §9.

| # | Row | Item |
|---|---|---|
| 1 | closed: E115 | The scoreboard: the vertical report leads with scenarios passing, steps landed and how long each has been flat, closed by #324 |
| 2 | closed: E116 | The vertical driver's fix for the placeholder #319 printed, closed by #325 |
| 3 | E117 | The first real-model receipt on a seeded kit, likely red, and the personal alpha's gate |
| 4 | closed: E112 | Every launch whose containment fails is refused, and the register of weaker contexts, closed by #321 |
| 5 | E118 | The contained Lead's two fixes |
| 6 | E35 | The probe of what a project can load into the harness. Only this part of E35 is before first use |
| 7 | STG-15 | CAP-1 PR 2: the read-only ripgrep bind, Q08's rows, the fetch at first launch and the contained health check, merged as #330 (`eb38cd5f`; PR 1 merged as #272, `af951c92`) |
| 8 | closed: E119 | `aew init` takes the check, model and provider names, with the oracle's row and driver in one PR, closed by #329 |
| 9 | closed: E120 | Validation coverage, worker failure lines and undelivered skills, closed by #397, #408, #416 and #570 |
| 10 | closed: E121 | A readable result: a headline per result in chat, closed by #328 |
| 11 | closed: E122 | The next step while the Lead waits, closed by #352 and #358 |
| 12 | closed: STG-03 | G3-C, E82 and the G3 install, closed by #363, #365, #374, #386 and #389 and the operator's root session on a Linux host, 2026-11-10 |
| 13 | closed: E123 | **Before the work step:** the relay presenting a client certificate, closed by #411, #414 and #419. The bundle is E99's (adopted as A-55) |
| 14 | STG-15, E35 | H-1, H-2 and H-3, beside first use, which they don't hold. CAP-1's PR 3 is closed by #349 |
| 15 | STG-14 | I-6, the resource, model and host policy (A-39), the first of the wire increments V-01 needs. Its protected rows stay held until G3 is established, and G3 was established on a Linux host by the operator's root session, 2026-11-10 |
| 16 | closed: E125 | The local readiness surface, with the driver asserting the diagnosis. With E119, it's what V3's four non-stale cases need to pass, closed by #360 |
| 17 | closed: E126 | A pre-F4 correction that F4 absorbs: the Lead adds one exact test path to a Ticket's scope, closed by #540 and #545 |
| 18 | closed: E127 | Delivering the first four skills, labelled unevaluated, and `optional_skills` on the card, closed by #342 |
| 19 | closed: E130 | What the Lead is told points at its typed tools and cannot go stale, closed by #331 |
| 20 | closed: E139 | Worker packs made true, each finding with a guard, closed by #333 (its review's follow-ons are E198) |
| 21 | E140 | Enforcing the discovery layer's O-CMD and O-SECRET, in three PRs: the tooling merged as #332, the rules as #335, and the flip as #502 (O-SECRET) and #555 (O-CMD); what is left is the first runs on the flipped base |
| 22 | closed: E143 | The relay route's model-family check and its follow-on (one allowlist function, row 1's list and the check on the status line), closed by #338 and #339 |
| 23 | closed: E142 | Serving `security-review` and `c-review`, after E127, closed by #457 |
| 24 | E136 | Serving the other eleven skills, batched, after E142 (unfrozen by the operator, 2026-11-11) |
| 25 | closed: E137 | A publish that stops stale after its first commit, and the stranded stages like it, closed by #437 |
| 26 | closed: E156 | Refuse a launch with no provider key, close the Lead's OpenCode provider, and Lead permission tightening, closed by #340 |
| 27 | closed: E157 | `report_write`, its separate store and explicit CLI read. The dashboard goes to the frontend build |
| 28 | E158 | The consult: the Lead spawns a read-only card on a question in one call, in two PRs |
| 29 | E164, E165 | The models the Lead may pin: the operator's allow command, and `--model` held to profiles plus the allow-list, always bounded (E164 held: it waits for I-6's settings door, 2026-11-30) |
| 30 | E159, E166 | The Lead change, with the light review, requested gates and `review_triggers` levels, and first configuration proposing those levels and keyed profiles |
| 31 | E160 | The plan assessment gate and the `plan_assessor` card, with planner staffing in the Lead's text |
| 32 | E161 | The Lead's skills, after E127 |
| 33 | E162, E163 | Lead text fixes, and a typed `plan accept` |
| 34 | closed: E167 | The `technical_writer` card, and `technical-writing` on `code_reviewer`, with E136's batches, closed by #611 |
| 35 | E170 | A command that prints a record's text as written |
| 36 | E168 | A review of any branch or ref, with `branch_reviewer` |
| 37 | E169, E155 | O-SECRET's one canonical prohibition, with E155's hand path kept |
| 38 | closed: E171 | The tool-consent prompt, CAP-1's follow-on, with `aew capability fetch`, closed by #343 |
| 39 | closed: E182 | The systems generator: `systems.yaml` and its check (PR 1), then the rendered board (PR 2), then state read from the code with the N = 12 check (PR 3), closed by #346, #415, #421 and #430 |
| 40 | E175 | Lead-worker messaging, placed by the operator (2026-11-10): MS3 (E131, closed by #422), MS4+MS6, MS5, then MS5b with default-on |
| 41 | E363 | The test suite's duplication down to what is required or beneficial, with the module heap guard (the operator, 2026-11-24) |
| 42 | closed: E329 | The revision check's switch-on: `expect_rev` goes away entirely (the operator, 2026-11-25), closed by #596 and the vertical re-measure at `8c85f377` |
| 43 | closed: E366 | The plan assessor's pack fitted to its scope, with a pack-truth test (the operator, 2026-11-25), closed by #594 |
| 44 | E367 | The Lead's system text and tool list rewritten, with a truth test, after the guide's core plus pointers |
| 45 | E368 | Worker packs as a core plus pointers, after E367 |
| 46 | E369 | The always-sent context audit, a standing item the operator schedules |

**After items 1 to 11 and 16 to 18, first use:** the operator's SPT work, image work included. CI is SPT's first ticket: AEW's workers write it and the operator pushes. SPT stays as it is until then. Later fixes come from that use.

**In the alpha, not a condition of first use** (the operator, 2026-11-06, a new category): they follow the first-use list and never hold it. In this order: `report_write` (item 27), the consult (item 28, with the model pins of item 29 beside its second PR), the Lead change (item 30), the plan assessment gate (item 31), then the Lead's skills after E127 (item 32). Items 33 to 35 are the Lead's placements in the same category, after those, and item 36 is the designer's, last, after first use. The six designs of 2026-11-06 among them (`report_write`, the consult, the Lead change, the plan assessment gate, the Lead's skills, and branch review with document work, last, after first use) are new systems, so each starts only under the limit on half-built work.

**The limit on half-built work** (the operator, 2026-11-06): N = 12. A system counts when it is partly built, built but off, built but not wired, or staged, and its recommendation is finish or switch on (the designer's ruling of 2026-11-10). Systems marked keep, cut or freeze don't count, since no work is owed on them. `tools/systems.py` computes the count and `systems.py check` enforces it. No new system starts while the count is above N, or would be with it added, unless an allowance in the operator's own dated words covers it.

**The feature freeze** (the operator, 2026-11-27): "Well yeah I can mostly agree with that we can freeze new features after we get everything in thr queue clear. Then we can work on a plan for cleanup, optimization, efficiency, etc. Makes sense?" *The coordinator's reading of the operator's words, not a quote:* the queue is the set of pull requests in flight when they said it: #658 (E87), #660 (E101), #661 (E168's first PR) and #662 (E185), all merged by `129bbaf4` on 2026-11-28, when the freeze began. #562 and #632 are drafts the operator holds, outside that set. From the freeze, Now items that add features (E168's second PR, E185's follow-ons and the like) wait; fixes, cleanup, efficiency, the runbook and a rehearsal for the personal alpha's gate run (E117), and E188's O-IDS work, which the operator asked to finish ("finish ids", 2026-11-28), continue. The freeze lasts until the operator lifts it; the plan for cleanup, optimization and efficiency comes next.

**The wire's wave 1, an exception to the feature freeze** (the operator, 2026-11-30, design workspace record `2026-11-30-operator-start-wire-wave-1.md`, `b1a43a4`): "start wave 1 now, how are we at 10 i thought after this week we were at like 6?, E181 confirmed". *The designer's reading, recorded with the decision, not a quote:* #632's wave 1 (its PRs W0, A1, F1, F2, B1a, C1a, D1 and E181-R1) starts now under #632's constraint: dormant and additive, each PR with its pin test, and nothing the operator or the Lead uses changes before the UAT. E181's lift (the D-01 production reads, built now in their own lane) is confirmed. On the limit on half-built work, the designer counted 9 of 12 at `3975994f`; wave 1 opens SYS-29, SYS-46 and a system for E181, which takes the count to 12, within the limit, so no allowance is needed while nothing else opens. The rest of the freeze stands.

**The systems generator** (item 39; the operator, 2026-11-06, "Now, PR 1 first"): its PR 1 takes the next free slot after the first-use one-offs in flight, and PRs 2 and 3 follow it. It doesn't delay first use.

**Contention for a slot:** what blocks other items, starts a series or unlocks a capability that can be tested goes first, and a chain of pull requests keeps moving beside the one-offs (the operator, 2026-11-04). The Lead's placements under that rule: E125 follows E119, on the way to V3's first green; E127 follows CAP-1 PR 2, since both change the same binds. Items 19 to 25 are the Lead's placements of 2026-11-05, and items 26, 37 and 38 of 2026-11-06; none of them is a condition of first use unless the operator says so. The other one-offs keep the operator's order of 2026-11-03: E121 and E122 (both closed), then E120, with E119 alongside, then E126, E118 and E35's probe. E117 runs when the operator judges there's something new to measure, as the last step before first use. **The numbers name the items, and don't set the order.** **New design stops until the first receipt,** except what first use surfaces, SPB's adoption question, the research the operator asked for and what the operator asks for directly (the Lead's leeway, 2026-11-06), so a new ruling becomes a row only if it serves this list. **Everything moved stays in V-01,** except the plan assessment gate (V-01's item 10), which the operator placed in the alpha on 2026-11-06 (E160), and V-01 stays the gate before any release. **After I-6,** V-01's next build items are the provider relay's meter (E97), then R-01's qualification of the paid class (E98), which judges that meter (the Lead's order, as A-42's adoption leaves it). They join this list when they are queued.

**The milestones and gates, in order.** They replace the gates this section held before the rebaseline, and the M4, M5 and M6 targets (register rebaseline, operator, 2026-10-24).

<!-- columns: Milestone or gate | Done when | Source -->

### **Personal alpha: a recorded milestone before V-01, with no release claim**

**Done when:** **First use:** items 1 to 11 and 16 to 18 of the Now list are done, and the operator runs their own SPT work on it. **The gate,** beside the oracle and reading the same ledgers: limits and recovery (the hard limits read held, and V2-forced reaches a result); setup and preflight (V3's four non-stale cases pass strict, with the driver asserting the diagnosis); the fresh path (V1 reaches a result with exactly the plan and publish decisions, excusing only G3 steps not yet landed, each printed by name); the receipt (a real-model run the operator starts, on a sample repository with a seeded neighbour test and a lint outside the configured check, recording no-wake, validation width, scope, dead-end gates, the operator's own yes or no on readability, and containment labels, with bars set after the first receipt); the install (the same kit from the installed package on the Rocky 8 VM; on Windows, an install check only). **Stated limits:** no G3 as proof, so the Lead's token stays and "authenticate once" is not met; no assessed profile, so workers run on the launch self-test and masks as measured; publish moves local main with no operator step, and the push is the approval; a setting changed after setup goes back to adopt and the token; the 2.0.18 pin; no format-change safety, so no marker raises, changes are additive, and the operator snapshots `.aew/` before an upgrade; real work on Linux only. **It changes no gate:** the `vertical` job stays red, the V-01 line leads its report, and nothing here implies V-01's completeness

**Source:** the operator's decision of 2026-11-02, a personal alpha before V-01 (design workspace `0c4ad71`), under A-02's `OI-FR-06`; the designer's position of the same day; the vertical sweep (0 of 17 scenarios has ever passed on Linux, in 104 completed runs)

### **Contained and reconciled**

**Done when:** **Every agent runs contained:** CS-3b and CS-4 merged, with their live lanes on Rocky 8 (STG-05), and the G3 service installed (STG-03, A-37). **The rest:** the owner-only store merged, AEW's base tools shipped (STG-15, CAP-1 and the bundle), and harness currency in place (E35, H-1 to H-3). **Reconciled:** the as-built reference is complete and the requirements trace is final, with its flags decided (STG-12: S12-2, S12-4, S12-5). Not a bar before the personal alpha; the Now list says what comes before first use and orders the rest

**Source:** A-33, A-37, A-35; the operator's decisions of 2026-10-24 (AEW brings its tools; OpenCode version currency); the register rebaseline (design workspace, `b598fdc`)

### **V-01, the first vertical slice: before feature work resumes, and before any release**

**Done when:** **The operator's outcome:** authenticate once, say "fix this", and get the published result. It is measured by V-01's rebuilt oracle (STG-13) passing on Linux; Windows is outside it, as today. **The wire track** builds the increments the slice needs: I-6, then I-7; RX-01, K-01 and P-01 selected before I-7 (made on 2026-10-25, among its five choices: knowledge in V-01 is history and source lookup only, K-01's H profile; a research claim reads `NOT_ESTABLISHED` until its owner qualifies it; V-01 shows the maps to agents only, with no site map view); O-02; U-01. **Research, PoCs and one mission:** research's minimum slice (an inquiry as WIS work with no Ticket, an outcome by answer, and links between a Ticket and an inquiry in both directions, in CNI's link vocabulary); PoCs as linked Tickets (contained scratch, while a PoC in the real project is an engineering Ticket linked to the inquiry); one bounded unattended mission (hours, an I-6 spend cap metered at CS-3b's provider relay, a preflight, held questions and a report). The mission counts only where the relay meters every paid route a mission's run can reach and R-01 qualifies the class, so its cap is hard there (A-42, option (a)): the relay's meter (E97) and the qualification (E98) are V-01's build items

**Source:** the operator's verdict of 2026-10-11; the vertical-UAT ruling of 2026-10-23; the operator's decisions of 2026-10-24 (V-01's first row; the oracle rebuild's exemption; the first selections for RX-01, P-01 and K-01, with research, linked PoCs and one bounded mission in V-01, design workspace `f9f0c1a`); the register rebaseline (design workspace, `b598fdc`); A-40, WIS's research statements (adopted by the operator on 2026-10-25, design workspace `44156d0`), from which research's minimum slice is briefed; the operator's selection before I-7 of 2026-10-25 (design workspace `a8a5efc`); A-41, CNI's link vocabulary, and A-42, the bounded unattended mission with option (a) (both adopted by the operator on 2026-10-25, design workspace `b2ade18`), from which I-7 and the mission are briefed

### **Internal alpha**

**Done when:** **The trace's removals and FIX rows are done** (S12-6). **The hold groups** the operator keeps for alpha are re-sourced and built. **AEW is packaged for the operator's own trial:** an install the operator can run on their own machine and on a managed Linux host. The trial itself follows the milestone and is the operator's: first SPT's backlog, then, if that goes well, the issues it turns up, then use on that host, with the feedback brought back

**Source:** A-35; the register rebaseline (design workspace, `b598fdc`); the operator's decision of 2026-10-25 on the triage's ST-46 (design workspace `0d6292f`)

### **Before a provider that requires a client certificate is used**

**Done when:** The relay (F28) holds and presents the provider's mutual-TLS client certificate and key (E123): the pinned harness (OpenCode 2.0.18) speaks chat completions but cannot present a client certificate (harness probe, 2026-10-11), and the credential never enters a sandbox or a harness's configuration. Applies only to such providers; for others Q5's hardening milestone and its order are unchanged (designer, 2026-10-11; Q5 closed in the register rebaseline). The forced request fields have been qualified against the provider (operator, live; AIR-85). F18.8's other parts are its own Unscheduled row (restored from HOLD-20 by the hold match, 2026-11-06), and are not prerequisites for this

**Source:** [decision record](../design/decisions-2026-10-11-architecture-integration.md) §6.4, §6.5, §6.8 (ledger AIR-81, AIR-82, AIR-85); the designer's ruling of 2026-11-02, the relay presents the certificate

### **Met**

**Done when:** F2's containment regression gate and E13's process ownership (M4-B, 2026-10-03)

**Source:** `docs/design/proposals/execution-workspace-and-isolation-design-v0.1.md` §6.6 and §12; `m3-companion-review-triage.md` P1 and B2; E13

## 2. Designed, not implemented

<!-- columns: # | Work | Source (governing) | Belongs to or gated by | Notes -->

### F3

**Work:** Workspace strategy abstraction (fail-closed selection, a `SHARED_MUTABLE_SERIAL` lock bound to its invocation) and repository-scale benchmarks. Role-sensitive isolation is built, as per-role sandbox layouts (M4-B, #36)

**Source (governing):** Serves `HEB-09.d`, `AEW-FR-37.b`, `HEB-09.e`, `AEW-INV-ISO-004`; contributes to `AEW-INV-RESOURCE-001` (owned by other rows); position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: isolation design §4 to §14; lessons note, Incident B

**Belongs to or gated by:** **On measured need.** Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Isolation is a property, not a worktree. M4-B built the Linux sandbox per role (F2); still here for M4-C: the workspace strategy abstraction, concurrency and the benchmarks. Benchmarks gate the choice of a project default. Mutable-serial locks are bound to an invocation (`AEW-INV-ISO-004`). Sparse or overlay workspaces wait until a repository needs them (ARV-01, operator 2026-10-05).

*Later notes: `notes.d/F3/`, oldest first (`python tools/register.py show F3`).*

### F4

**Work:** Ticket supersession lineage, and a first-class goal-revision path

**Source (governing):** Serves `AEW-FR-07.b`, `AEW-FR-11.b`, `AEW-FR-14.b`, `AEW-FR-17.a`, `AEW-INV-ASSURE-004`, `AEW-INV-ASSURE-009`, `AEW-INV-COORD-003`, `AEW-INV-EVID-001`, `AEW-INV-HIER-001`, `AEW-INV-HIER-002`, `AEW-INV-HIER-004`, `AEW-INV-HIER-005`, `WIS-02.b`, `WIS-02.c`, `WIS-03.b`, `WIS-04.b`, `WIS-06.d`, `WIS-08.a`, `WIS-08.d`; position A-08; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: hierarchy design §8 to §10, §20 (Scenarios A and E); [Ticket-revision contract amendment](../design/workflow-contract-amendment-ticket-revisions-2026-10-06.md) (E19-B v0.4, adopted by the operator 2026-10-06; ledger TRA)

**Belongs to or gated by:** **Unscheduled.** Frozen until the wire track's I-5 revision and replacement commands land and plan v8 is re-derived against A-29 (S1 stays dormant). Restored from HOLD-08 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Needed Workflow Contract and Knowledge Contract amendments, adopted 2026-10-06 (below). Observed in the M3 dogfood (T1: a recreated Ticket with no lineage). **Adopted in design, 2026-09-30: Ticket revisions** (`docs/design/ticket-revision-amendment-2026-09-30.md`; review, and the designer's decisions D1 to D7, in `ticket-revision-amendment-review-2026-09-30.md`). A material change becomes a new immutable revision of the same Ticket, not a replacement. Evidence binds to digests of the fields it depends on, and admissibility across a revision is computed. The workspace may carry forward as input only, and adverse findings carry forward until resolved. A replacement stays for a change of kind, a move to another parent, or a goal that no longer overlaps. Evidence: twice a scope mistake cost a Ticket and its correct implementation (M3-D9; `m3-dogfood-report.md` §6.6). **The contract amendment is adopted (operator, 2026-10-06, [E19-B v0.4](../design/workflow-contract-amendment-ticket-revisions-2026-10-06.md)):** it extends WC §7, §8 and invariant 7 and KC §12, and F4 is implementation-ready. Building it is of the size of M4-D and needs its own plan: the field-group registry and digests; revision records and the `aew migrate` step to r1; the evidence binding and computed admissibility (evidence today binds the snapshot and plan revision only, and the snapshot excludes `.aew/`, so nothing binds Ticket inputs yet); the quiesce, commit and abort lifecycle with `revision_pending`; independent confirmation and the operator's checkpoint; the amendment's own impact hold and parent coverage. StageIntent binding (the amendment's §7.4) waits for F15.2. **Lead developer's build note (the amendment's §2.3):** the engine cannot prove a free-text title carries no acceptance meaning, so the schema declares the title presentation-only and the engine never reads acceptance from it; if acceptance content is placed in a title anyway, the amendment's fail-closed rule applies: the title is treated as acceptance-bearing from that revision on, for as long as the content remains in it (so a change to it, its later removal included, is material and bound like acceptance), and the misuse is `UNBOUND_FIELD_ESCAPE`. The engine cannot detect such content mechanically, so it is review or independent confirmation that finds it. **Designer ruling on parent changes (2026-10-09, [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md) §15; ledger AEA-41 to AEA-43):** an ordinary revision may not move a committed Ticket from one parent to another, even before work starts; arbitrary re-parenting needs a replacement Ticket with explicit lineage; an uncommitted or draft Ticket may correct its parent before its identity becomes governing. KC §9.4 promotion is a distinct hierarchy-expansion operation: allowed after work starts, it preserves the original Ticket identity, evidence and history, the effective risk or class floor and the inherited non-waivable gates and guardrails. Until the implementation text is updated, ambiguous re-parenting fails closed. The F4 plan builds it; the editorial line is E19's re-freeze. **Plan:** [the F4 plan v8](f4-ticket-revisions-plan.md) (review CLEAR), slices S1 to S12, recorded in [ADR-0016](adr/0016-ticket-revisions.md). **Built so far (S1, 2026-10-09):** the field-group registry (`schemas/ticket-field-registry.v1.json`), canonicalization and live digests (`engine/ticket_fields.py`; ADR-0016 §1), not yet called by the engine, so nothing changes. Every slice that adds a work-unit key classifies it in the registry (test_every_ticket_field_is_classified, invariant 50). No interim refusal stands yet. Next: S2a (enablement, the format raise, the interim hierarchy refusals). **F9-A couplings ([ADR-0017](adr/0017-coordination-messages.md), MS2 built 2026-10-10):** S2a's format raise sits in `Session.commit` beside F9's seal check (disjoint data; S2a's one full Rocky 8 VM run rule applied to MS2 too), each slice adds its own top-level control-state key with its own downgrade test, and whichever of S2a and the slice creating the shared diff helper is second adds F9's named exclusion (the unit's `coordination`, `coordination_unseen`, the seal records). A step that ends invocations in a Lead transaction (S4b's generation change, a cancellation aborting an attempt) is a finalizer placed before the seal finalizer; on takeover and handoff acceptance, which run no finalizer, S4b's step runs before `seal_ending`. **M4-E plan v3 amendment 1 (2026-10-10; [the amendment](m4-e-plan-v3-amendment-1.md) §4):** the F4 plan's E7 and E8 references map to the split slices (the F4 plan is not edited, per its header): the S11 notifier event (the F4 plan's lines 147, 1814, 1973 and 1993) is M4-E E7a's; the SAE-07 exclusion and R6's assertion (1342, 1995) are M4-E E7b's; the confirmation records (1993) M4-E E7c's; the confirmer's relaunch (1996) M4-E E8b's; and the broker's operator lists (1997) M4-E E6b's, E7c's and E8b's

*Later notes: `notes.d/F4/`, oldest first (`python tools/register.py show F4`).*

### F5

**Work:** Hierarchy revision semantics: EDITORIAL, CLARIFICATION and MATERIAL; Story and Epic revision; approved-baseline drift; admissibility as a Knowledge Contract concept

**Source (governing):** Serves `AEW-INV-HIER-006`, `WIS-03.c`, `WIS-02.a`, `WIS-02.f`; contributes to `AEW-INV-EVID-001`, `AEW-INV-HIER-001` (owned by other rows); and `EW-U01.g`, proposed as its sources by HOLD-04's match and accepted; position A-08; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: hierarchy design §4 to §7, §12 to §18

**Belongs to or gated by:** **Unscheduled.** After F4, with a design pass owed. Restored from HOLD-08 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** "Parents preserve purpose. Tickets preserve proof." Open questions in §21. **Cross-feature integration v0.5 (frozen 2026-10-10, [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §6.1; ledger CFI-29):** once F5 governs change classes, `EDITORIAL` may preserve a section binding only where the consumed digest is unchanged and F5 policy permits (F41.4)

*Later notes: `notes.d/F5/`, oldest first (`python tools/register.py show F5`).*

### F6

**Work:** Fail-closed classification applied to existing classifiers: the downgrade rule for `verify classify`, and risk-class choice

**Source (governing):** Serves `ADC-05.d`, `ADC-02.e`, `AEW-FR-39.d`, `AEW-FR-39.e`, `AEW-FR-39.f`, `AEW-FR-39.g`, `AEW-INV-CLASS-001`, `AEW-INV-VERIFY-001`; and `EW-U02.g`, `EW-U02.h`, proposed as its sources by HOLD-04's match and accepted; position A-05; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: invariant index `AEW-INV-CLASS-001` and `AEW-INV-VERIFY-001`; hierarchy design §11.1 (Scenario H)

**Belongs to or gated by:** **Internal alpha.** After the designer's Workflow Contract amendment named in its held row. Restored from HOLD-05 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Changes M1 semantics. The M3 dogfood records how model Leads classify.

*Later notes: `notes.d/F6/`, oldest first (`python tools/register.py show F6`).*

### F7

**Work:** Delegation and resource governance: bounded nested-delegation grants, duplicate-work detection, fanout, retry and interruption budgets, exact-match permission aggregation, cancellation propagation across fanout

**Source (governing):** Serves `AEW-INV-DELEG-003`, `AEW-INV-RESOURCE-001`, `AEW-INV-PERM-001`, `AEW-FR-10.a`, `R01-23`; position A-05; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: lead/operator design §16 and §17; lessons note, Incident A

**Belongs to or gated by:** **Internal alpha.** Restored from HOLD-05 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Workers already have no dispatch capability (M3). Includes the standing deep-review orchestration regression and its skill-instructed variant.

*Later notes: `notes.d/F7/`, oldest first (`python tools/register.py show F7`).*

### F8

**Work:** Lead and operator interaction: reconnaissance, elicitation, project maps and freshness, durable stakeholder decisions, checkpoints

**Source (governing):** Serves `AEW-INV-LEAD-001`, `AEW-FR-03.a`, `AEW-FR-28.a`, `AEW-FR-28.b`, `AEW-FR-28.c`, `EW-U02.a`, `EW-U03.a`; contributes to `AEW-FR-03.b`, `AEW-FR-03.c`, `AEW-FR-03.d`, `EW-U01.d`, `EW-U01.e`, `EW-U03.b` (owned by other rows); and `EW-U01.h`, `EW-U01.i`, proposed as its sources by HOLD-04's match and accepted; position A-02; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: `docs/design/proposals/lead-operator-interaction-design-v0.1.md` §3 to §15, §18

**Belongs to or gated by:** **Internal alpha.** Its design waits until the first receipt. Restored from HOLD-02 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Open questions in §23. ARV-04 (operator, 2026-10-05): the operator inbox this design describes is, with F15's typed surface, the mechanism named to keep the operator and designer's serial path short.

*Later notes: `notes.d/F8/`, oldest first (`python tools/register.py show F8`).*

### F9

**Work:** Live coordination and assumption propagation

**Source (governing):** Serves `CNI-01.b`, `CNI-04.e`, `CNI-04.f`, `AEW-INV-COORD-005`, `EW-U09.h`; position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: `docs/design/proposals/AEW_Live_Coordination_and_Assumption_Propagation_Design_v0.1.md`, as amended by the adopted [F9-A1 v0.1](../design/f9-a1-lead-worker-messaging-and-adaptive-supervision-amendment-v0.1.md) (ledger LWM)

**Belongs to or gated by:** **Internal alpha.** Switched on after the consult (E158). Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** M3 kept the extension points (runs, `send`, continuations). **F9-A1 adopted and governing (operator and designer, 2026-10-09; [amendment v0.1](../design/f9-a1-lead-worker-messaging-and-adaptive-supervision-amendment-v0.1.md), ledger LWM; [decision record](../design/decisions-2026-10-09-f9-a1-adoption.md), ledger LWA):** first-class durable Lead-worker messaging (identity, reply chains, idempotency, harness delivery as transport only, Ticket, revision and invocation bindings) and adaptive Lead supervision (an advisory supervision-candidate projection, spot checks that never satisfy a gate, design target C), staged F9-A to F9-D; it asks for a qualified supervision path before heterogeneous lower-tier worker fanout becomes a normal production mode (§22). F9 v0.1's invariants are unchanged (§26). **Staging (the decision, Q1):** F9-A first, built behind a switch with disabled-state identity tests; F9-B may proceed after F9-A technical qualification; F9-C is evidence-gated; F9-D remains empirical tuning. **M4-H (Q2):** F9 messaging stays off in frozen M4-H and the treatment is not amended; messaging is evaluated separately in F19 using the F9 A/B/C/D supervision arms. **Implementation choices (the ask's §4, accepted; LWA-12 to LWA-19):** live delivery through OpenCode 2.0.18's `POST /api/session/{sessionID}/prompt` on the worker's own session, at the next turn boundary and never a forced interrupt; the transport is provisional on the planned OpenCode live-delivery probe. Ending a worker stays on `invoke cancel` and relaunch. The worker replies through a new `aew-run` bridge operation (no new worker credential surface); the Lead sends with the typed `message.send`, non-dispatching, authority-free and bound to the current Lead generation. Messages are append-only, bounded coordination records beside control state, with references rather than payloads. The Lead learns of replies through the attention and resume projections; no polling means no model-driven polling, and event and wait mechanics stay implementation-local. (LWA-17 and the F9-A1 decision §6 also name "the broker's notifier once M4-E's E7 lands": no M4-E slice builds a notifier to the Lead. M4-E's notifier, built in M4-E E7a, is the operator endpoint's and delivers to the operator ([plan v3 amendment 1](m4-e-plan-v3-amendment-1.md) §6); the designer's D5 below settles the clause (MIC-09).) Worker replies are untrusted model-authored data. Dashboard read projections come after F9-A through a contract bump; the UI is the web developer's. **Deterministic work conservation ([requirement v0.1](../design/deterministic-work-conservation-requirement-v0.1.md), adopted 2026-10-09; ledger WCR, row F34):** F9 is the primary owner of avoiding duplicate discovery and reusing worker findings (WCR-12, WCR-30); a cross-reference, not new scope. **Agent-effectiveness adoption (2026-10-09, [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md), ledger AEA; [implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md)):** F9-A1 was ingested (PR #145), which meets the record's §11 ingestion item (AEA-35), and is now adopted. With the adoption, the recitation (F36) becomes a durable F9-A instruction, the worker-published `working_note` is F9-B's, F9-C's supervision candidates ride the `changes` query (F15.9), and `e2-delta-first` runs inside F9-D's harness; no peer-worker inspection outside existing coordination and supervision policy. **F9-A plan v4 (CLEAR, 2026-10-09) and [ADR-0017](adr/0017-coordination-messages.md):** eight slices, MS0 to MS7; MS0 and MS1 start at once, MS3 waits for M4-E's E4 and MS2. **MS1 built (2026-10-10):** the coordination store (records, identity, idempotency, replies, bounded refs, the adopted-bytes switch `coordination.messaging`, the project marker), with no surface; off, nothing is written. **MS2 built (2026-10-10):** every commit that ends a messaged invocation seals its thread (a finalizer before archival, explicit calls on acquire, handoff acceptance and takeover, a fail-closed check in `Session.commit` that seals a missed ending by fallback and records `coordination.seal_fallback`); archival pins the seal and the seal its thread; worker replies no Lead saw are held in the capped `coordination_unseen`; the adoption that enables messaging registers the project (`coordination_store`), which an older engine refuses and recording now needs; evidence records the Lead messages its invocation had (`coordination_inputs`); `work show`, `history show` and the operator's `aew message thread|list|unseen` read threads, only while messaging is on or a thread exists; oracle rules 52 to 58. The shared diff helper's exclusion waits for the slice that creates the helper (E5a, M4-E E7b or F4 S2a). **MS0 done (2026-10-10):** the live-delivery probe of OpenCode 2.0.18 on both hosts decided the transport, `steer` (queue waits for the end of the turn); ADR-0017 D8 states it with its evidence (`adr/evidence/f9a-delivery-probe-2026-10-10/`), and the probe is `tests/live/f9a_delivery_probe/`. Its findings outside F9-A are E54 (the step limit restarts at each delivered input) and E55 (`harness send` to `steer`). **Amendment 2 of the F9-A plan (CLEAR at v10, 2026-10-10):** two delivery timings and report finality, `PENDING_LEAD_MESSAGE` (MS5b, HS1). **HS1 built (2026-10-10; E55):** `aew harness send --when next-step|turn-end`, the default `next-step` (`steer`); with messaging off `turn-end` is refused, and with messaging on every `harness send` is refused until MS5b records it in the store, so messaging may be on in an evaluation arm (F19's arm B, F9-D) only after U1 S11 and F9-A's MS5b have merged. **F9-B note (G3, amendment 2, decided):** F9-A has no withdrawal of a sent message (a relaunch, a redispatch or `invoke cancel` are the ways out); a Lead `message withdraw` is F9-B's. **Designer decisions of 2026-10-10 ([decision record](../design/decisions-2026-10-10-m6a-conflicts-and-codex.md), ledger MCD):** D3, under the M6a authorization model the messaging-enabled operator switch (`coordination.messaging: enabled`) is an approved authorization overlay or profile carrying `G_AEW_COORDINATE`, which settles v0.8's P cell for worker replies (MCD-06; F38); D5, on a Codex adapter, steer's cancel-and-restart of an in-flight model call satisfies `--when next-step`, and held-session staging without message identity is refused (MCD-11, MCD-12; F24). **Designer decisions of 2026-10-10, evening ([decision record](../design/decisions-2026-10-10-m4h-instrument-and-claude-code.md), ledger MIC):** D5, F9 owns the Lead's wake for worker replies, as a coordination lane in the existing `aew harness wait --any`, with no second notifier: M4-E E7's notifier stays the operator's (MIC-09, MIC-10). It resolves the wording of LWA-17 and the F9-A1 adoption ("the broker's notifier", now `superseded-by:` MIC-09); until the lane lands in a later F9 slice, the Lead learns of replies through the attention and resume projections. **Cross-feature integration v0.5 (frozen 2026-10-10, [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §8.1, §11; ledger CFI-41, CFI-48 to CFI-51):** interface and publish-overlap wakes are outbox events delivered through the D5/F9 coordination lane in `wait --any` whether or not messaging is on, so M4-H may keep messaging off without losing them; the wake is a nudge and never authority, keyed `(dependent, subject)` and coalesced to the latest committed fact; interface holds resolve through F9's `RECONTEXTUALIZE` or `TICKET_REPLAN` (F41.6); acceptance checks 14 and 15 (CFI-84, CFI-85). **Cross-feature integration v0.5 ([cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §18; ledger CFI-105):** field-log #16, the CI external check, is an external-check / `wait --any` integration candidate (F41.14)

*Later notes: `notes.d/F9/`, oldest first (`python tools/register.py show F9`).*

### F9.1

**Work:** Typed worker consultation and feedback messages. First the kind-agnostic prerequisite slice **F9-X0**: a versioned, tolerant read contract (an older engine reads a thread holding an unknown kind, keeps its ordering, hashes and ids, renders a generic unknown-kind line and refuses any action needing the kind's semantics; writing stays strict against the local kind table), and an optional structured `data` object whose schema the registered kind selects, included in the derived content and idempotency identity. Then the kinds `advice_request` (`question`, `proposed_answer`, `uncertainty_reason`, optional coarse `confidence` low|medium, `refs[]`) answered by `advice` (AGREE|DISAGREE|UNCERTAIN|ESCALATE), `scope_request` answered by `scope_answer` (IN_SCOPE|FOLLOW_UP|REPLAN), and `confusion_report` (feedback into F42's intake). Messages grant no authority; two advice requests per attempt by default, repetition by explicit references only, a repeated unresolved consultation becoming Lead attention; v1 is answered by the Lead; reviewer and verifier context sees that a consultation occurred, the question, refs and the advice, but not the worker's `proposed_answer` or `uncertainty_reason` by default

**Source (governing):** Serves `AEW-FR-26.a`, `AEW-FR-26.d`, `AOI-06.b`, `AEW-FR-08.d`; position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.8 gap 12, §3.10 to §3.12 (ledger AIR-38, AIR-43 to AIR-53); the observability inventory of 2026-10-11, gap 12

**Belongs to or gated by:** **Unscheduled.** Switched on after the consult (E158), with F9. Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** The extensibility acceptance criterion (AIR-45): after F9-X0 a new kind needs only a kind-table entry, a data schema, sender and recipient legality, a routing and presentation rule, an optional budget, tests and role-card awareness, never broker, store, ordering or sealing changes. Per-kind routing needs an ADR-0017 D3 amendment (F9-A1 §9 already allows routing by kind). `question` stays; `design_decision_required` and `REPLAN_REQUIRED` are not messages. The `frontier_advisor` role is not repurposed for routine checks

*Later notes: `notes.d/F9.1/`, oldest first (`python tools/register.py show F9.1`).*

### F9.2

**Work:** Admitted Lead instructions in review and verification context (audit AX-02): a bounded, engine-owned, immutable content record for each admitted Lead-to-worker send, one canonical content object referenced by both paths (`harness send` with messaging off, the F9 thread with messaging on), never two histories; a small durable body limit aligned with F9's message discipline (about 4,000 characters), larger material by referenced artifact; reviewer and verifier packs carry each admitted instruction that materially applies to the reviewed attempt, with its message id, kind, admission time, Ticket, revision and attempt binding, canonical sanitized content and provenance, and show explicitly when content is redacted

**Source (governing):** Serves `CNI-04.d`; position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.4 (ledger AIR-21 to AIR-23); the architecture audit of 2026-10-11, AX-02 (P1)

**Belongs to or gated by:** **Internal alpha.** Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Today, with messaging off, a send keeps only its digest after delivery, which the designer rules is not equivalent to the text. Reviewer independence hides the implementer's private reasoning, not admitted Lead steering (AIR-21); the advice-exchange rule is F9.1's (AIR-53)

*Later notes: `notes.d/F9.2/`, oldest first (`python tools/register.py show F9.2`).*

### F14

**Work:** Plan assurance and premise validation before mutating dispatch: raw stakeholder intent kept apart from derived interpretation, with statements typed (requirement, observation, diagnosis, inference, decision); acceptance reconstructed independently by a fresh role *before* it sees the proposed plan; decision-sensitive premises tested by discriminating probes; typed pre-implementation baselines (`EXPECTED_FAILURE`, `UNEXPECTED_PASS`, `INVALID_MEASUREMENT`, …); negative controls; subject kept apart from acceptance inputs, oracle, evaluator and environment, with protected acceptance conditions enforced through final verification; a Plan Challenge with bounded outcomes and disagreement budgets; assurance bound to the whole dependency set by canonical hash; `ASSURED` as one derived gate predicate at plan acceptance and at every dispatch path; deterministic plan lint; hierarchical inheritance of parent obligations; proportional tiers A–E with hard triggers; strong models at interpretation points

**Source (governing):** Serves `EW-U01.c`, `EW-U01.d`, `EW-U01.e`, `EW-U01.f`, `EW-U02.f`, `EW-U03.b`, `EW-U03.c`, `EW-U03.e`, `EW-U05.h`, `EW-U07.c`, `EW-U09.f`, `AEW-FR-03.c`, `AEW-FR-03.d`, `AEW-FR-04.a`, `AEW-FR-04.c`, `AEW-FR-04.d`, `AEW-FR-07.e`, `AEW-FR-16.c`, `AEW-FR-23.a`, `AEW-INV-ASSURE-001`, `AEW-INV-ASSURE-002`, `AEW-INV-ASSURE-003`, `AEW-INV-ASSURE-008`; contributes to `AEW-INV-ASSURE-004`, `AEW-INV-ASSURE-009` (owned by other rows); position A-04; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: `docs/design/plan-assurance-and-premise-validation-design-v0.4.md` (supersedes v0.3)

**Belongs to or gated by:** **Unscheduled.** After its Workflow Contract amendment. Restored from HOLD-04 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Motivated by the M3 dogfood's T4 failure (O3). Already in the code to build on: `guardrails.yaml` `protected_paths`; review and verification of planner proposals by policy alone (`non_mutating_paths`); fail-closed ancestor plan bindings (ADR-0007); source-bound freshness of plan proposals (ADR-0008); `min_descendant_class` floors. What is new: the acceptance-first role, baselines, the challenge, the assurance predicate and evaluator protection. Relates to F5 (hierarchy revision: accepted baselines, admissibility), F6 (fail-closed classification), F8 (reconnaissance and stakeholder decisions). Architecture review 2026-10-04 (accepted 2026-10-05, Q13): I5, pin repository-local acceptance inputs by digest at plan acceptance and re-verify, as the deterministic half now. **Cross-feature integration v0.5 (frozen 2026-10-10, [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md); ledger CFI):** F14 co-owns the mandatory reviewed Story/Epic plan, Class 0 included, through a WC/F14 amendment that must exist before activation (F41.1, built by F41.2), whose parent-plan guard is an input to the single `DispatchDecision`; it owns the underspecification signals (F41.12) and `design_decision_required` as an attention reason (CFI-24)

*Later notes: `notes.d/F14/`, oldest first (`python tools/register.py show F14`).*

### F14.1

**Work:** Parent-plan `interactions[]` and the composition rule: a parent plan lists structured interactions between sibling work units wherever a material interaction exists (`between`, dependency and interface refs, shared surfaces, allocated identifiers, `parallelism` PARALLEL_ALLOWED|SERIAL_REQUIRED|CONDITIONAL, conditions, rationale refs), the reviewed parallelism verdict of Q4; `SERIAL_REQUIRED` compiles to the existing blocking dependency; `PARALLEL_ALLOWED` is permission only; `CONDITIONAL` governs only through closed, engine-evaluable predicates (an interface digest still current, an overlap set still empty, a named dependency state), free text explaining only; no model-generated coupling score: the engine supplies deterministic dependency, interface and overlap evidence and plan review judges; parent-plan lint at acceptance. A Story or Epic is not plan-complete until every material cross-feature interaction it introduces or changes is connected to an existing owner or explicitly dispositioned, enforced by parent-plan assurance, not on Tickets

**Source (governing):** Serves `EW-U05.c`, `EW-U05.d`; position A-04; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §1 Q4, §3.7, §3.18 (ledger AIR-05, AIR-29 to AIR-32, AIR-74); the architecture audit of 2026-10-11, §8(a)

**Belongs to or gated by:** **Unscheduled.** After E160. Restored from HOLD-04 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Plan acceptance runs no lint today. The first of the four composition-enforcement layers (AIR-74): plan, structural registry (F44), independent audit (E65), operational feedback (F42)

*Later notes: `notes.d/F14.1/`, oldest first (`python tools/register.py show F14.1`).*

### F15.3

**Work:** The `aew-run` role server (the run bridge's `whoami`, `check.run` and typed `submit` as tools inside the sandbox, the supervisor keeping the credential) and `aew-knowledge` as a separate capability namespace over the shared transport library

**Source (governing):** Serves `K01-05`; position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [typed Lead surface v0.2](../design/typed-lead-surface-design-v0.2.md) §6, §11 (ledger TLS-23, TLS-28)

**Belongs to or gated by:** **Internal alpha.** After first use. Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Designed only, not prototyped; ends the YAML-frontmatter failure class for role reports. **Designer ruling (2026-10-09, [decision record](../design/decisions-2026-10-09-knowledge-tool-delivery-and-reviewer-independence.md), KDR-01, KDR-02):** worker tool delivery is this role server: typed tools in the sandbox, requests through the supervisor bridge, credentials supervisor-side; knowledge, map and helper operations (the `aew-knowledge` namespace among them) should extend it rather than create another worker credential surface. **Split (operator, 2026-10-09, [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md) §10.1; AEA-29):** the read half (the `aew-run` server, `whoami`, `check.run` and the typed read operations) is pulled ahead of M6a as F15.8; this row keeps typed `submit` and the `aew-knowledge` namespace rules (M6a), and F13 still decides what each role sees

*Later notes: `notes.d/F15.3/`, oldest first (`python tools/register.py show F15.3`).*

### F15.6

**Work:** Bounded recovery, the approved limited slice's R5-3: one relaunch of a `launch_failed` run (`recovery.relaunch_launch_failed: 1`, default 0), fail-closed: a termination proof from every custody mechanism, the old credential revoked and confirmed before a fresh one is bound to the new run id, a positive no-side-effect proof over every effect channel, an implementation-owned allow-list of transient reasons (unknown fails closed), a circuit breaker (recommended 3 in 5 minutes per endpoint, or project-wide; operator reset), and a relaunch record binding all of it. Its R5-1, the single `STALE_REVISION` retry, is built (M4-E E3b, #142)

**Source (governing):** Serves `HEB-08.c`, `AEW-FR-32.c`, `HEB-08.d`, `MSN-Q12`; contributes to `AEW-FR-23.d` (owned by other rows); position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [bounded recovery policy design v0.1](../design/bounded-recovery-policy-design-v0.1.md) (approved, limited slice, 2026-10-05; ledger BRP-01 to BRP-07, BRP-09, BRP-10), as amended by [A2, launch-failure recovery safety](../design/launch-failure-recovery-safety-amendment-v0.1.md) (approved 2026-10-05; ledger LFR-01 to LFR-08); [pre-F15.2 amendment set v0.1](../design/pre-f15-2-amendment-set-v0.1.md) (ledger PFS-01 to PFS-04); [A3, policy binding and digests](../design/policy-binding-digest-amendment-v0.1.md) §5 (PBD-06)

**Belongs to or gated by:** **V-01.** Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** R5-1 is built in the stage executor (M4-E E3b, 2026-10-09; `surface/stage.py`), all five conditions; a guard that is not yet a queryable decision is UNKNOWN and never retried, so only dispatch steps retry until E4. R5-3 is not built. M4-E E8a put the closed launch-failure codes (plan v3 n8, written lowercase, `spawn_race` to `unknown`, in `harness/contract.py`) on the run record's existing `reason_code`, only on `launch_failed` records, and on the supervisor's acknowledgement and `HarnessLaunchFailed`'s details, beside the unchanged free-text `reason`; a failure is mapped by its error code at its site, only where tests reproduce it (so far `credential_denied`, `incompatible_config`), everything else is `unknown`. Run statuses are unchanged, so this is no new failure taxonomy in BRP's sense. Relaunch eligibility (M4-E E8b) will read only the acknowledged code, or the launcher's own, never the run directory's. Every failed run stays visible and recovery never launders adverse evidence (BRP-06); the failures the slice never recovers are listed in BRP-07. Rows 4, 6 and 8 are F15.7. **M4-H prerequisite ([Q7 v0.3.1](../design/q7-m4h-value-gate-experiment-v0.3.1.md); operator, 2026-10-07):** with F15.5, the unattended `PUBLISH_IF_CLEAN` authority the AEW arm needs before M4-H executes

*Later notes: `notes.d/F15.6/`, oldest first (`python tools/register.py show F15.6`).*

### F15.7

**Work:** The deferred recovery rows: row 4 `REDISPATCH_IF_LOST` (a pre-authorized re-dispatch of a lost clean run, a sibling of `PUBLISH_IF_CLEAN`), row 6 a policy-resolved Investigator after a blocked report, row 8 `max_fix_attempts` (the fix-loop cap)

**Source (governing):** contributes to `HEB-08.c`, `AEW-INV-RESOURCE-001` (owned by other rows); position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [bounded recovery policy design v0.1](../design/bounded-recovery-policy-design-v0.1.md) §8, §10 (ledger BRP-08, BRP-10)

**Belongs to or gated by:** **On measured need.** Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Non-governing until adopted: production policy refuses their keys in the `recovery:` namespace as active authority

*Later notes: `notes.d/F15.7/`, oldest first (`python tools/register.py show F15.7`).*

### F15.8

**Work:** The `aew-run` read half, ahead of M6a: the role-side server inside the sandbox over the existing run bridge (credentials stay supervisor-side), `whoami` and `check.run` as tools, and typed read operations as `bridge.OPERATIONS` rows: map search with exact resolution first and a workspace-rooted lexical fallback, `map.symbol`, `map.callers` and `map.callees` (`NOT_SUPPORTED` until a semantic extension covers the language), `map.tests_for`, `map.constraints`, `map.changed`, `evidence.show` and `check.suggest`, under one result envelope (terminal state, coverage, freshness, evidence locators, omitted counts); the execution profile's `tools.presentation` (raw-first, neutral or typed-first); raw tools unchanged

**Source (governing):** Serves `HEB-09.b`, `HEB-04.a`, `P01-25`, `P01-12`, `P01-18`; position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md) §3 Revision A, §5, §10.1, §11 (ledger AEA-10, AEA-19 to AEA-21, AEA-29); [typed Lead surface v0.2](../design/typed-lead-surface-design-v0.2.md) §6; [project maps v0.5](../design/project-maps-design-v0.5.md) §7; [agent-effectiveness synthesis](../research/agent-effectiveness-and-model-leverage-synthesis-2026-10-09.md) §3 (ledger AES-03, AES-04)

**Belongs to or gated by:** **Internal alpha.** Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Split from F15.3, which keeps typed `submit` and the `aew-knowledge` namespace rules. F15.8 owns the transport (the server and the bridge rows); the typed `map.*` query semantics stay F22.2's (T5-B): the `map.*` rows answer from the structural record only, under project maps v0.5 §7.2's answer contract, through one map query module that T5-B owns and later extends, never a second implementation. Behind an execution-policy switch, off by default: switched off, the run's harness projection is byte-identical, so M4-H's treatment is unchanged; putting it into M4-H would need an explicit amendment and re-freeze of the preregistration (Revision B), which nobody has proposed. Operation names are implementation-local except where frozen: the adoption's `map.find` takes T5 §7's frozen name `map.search`, and a search hit stays a candidate (T5 §7.4). A worker never has to construct a repository root to search its own workspace (Revision A, WCR-08), and a path outside the authorized workspace is refused. Rejected (synthesis §10, AES-20, subject to Revision A, AEA-10): a broad public free-text semantic facade, a free-text `repo.related`, a `repo.search` operation and a worker-side `work.inspect`. Not rejected: ordinary bounded lexical search beneath the intent layer stays required, as the workspace-rooted fallback (`rg` or an equivalent qualified provider) under `map.find` (here `map.search`) when the maps and indexes cannot resolve a request, and authorized raw `rg` and the other raw tools stay available. Evaluation: `r9-intent-surface` after M4-H; presentation defaults are earned by measurement. `knowledge.search` and `knowledge.get` join after M6b Arm B (F21). F13 later decides which roles see which operation; they become registry entries then, never a second registry. Delta item D7 ([implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md))

*Later notes: `notes.d/F15.8/`, oldest first (`python tools/register.py show F15.8`).*

### F15.9

**Work:** Delta-first Lead attention (E2): one typed read query on the Lead surface, changes since a cursor (`changes {since_revision, since_observed?}`), over the outbox's committed transitions and the projection's derived deltas, with the decisions required, blockers and supervision candidates always present, one line per item with an expansion reference, and a size cap; `status` and `resume` stay the full view; no second event or state store

**Source (governing):** Serves `CNI-01.e`, `AOI-10.e`; position A-10; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md) §8, §11, §12 (ledger AEA-08, AEA-26, AEA-34); [typed Lead surface v0.2](../design/typed-lead-surface-design-v0.2.md) §3.1; ADR-0012; [agent-effectiveness synthesis](../research/agent-effectiveness-and-model-leverage-synthesis-2026-10-09.md) §5 (ledger AES-08, AES-13)

**Belongs to or gated by:** **Unscheduled.** Off by default behind its switch. Restored from HOLD-10 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** The cursor is the revision the Lead already holds; the second cursor is U1/H1's telemetry watermark (`observed_through`). A crash-surviving attention cursor waits until takeover semantics need it (AES-19). No second event log or state store for attention, and no stored past projections (AES-20). One outbox reader and one cursor with F20.7's `/events` and `harness wait`. The catalog addition is the adoption record's §8 direction (designer and operator, 2026-10-09). Measured as `e2-delta-first` (full, delta available, delta-first) inside F9-D's harness; default-on only after measurement, which must show it saves frontier Lead turns and tokens without hiding material developments. F9-C's supervision candidates ride it when they exist; impact anomalies and scheduler recommendations wait for the anomaly record (M4-E) and F11. Delta item D9, done-when including that byte-identity test ([implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md))

*Later notes: `notes.d/F15.9/`, oldest first (`python tools/register.py show F15.9`).*

### F17

**Work:** Consequence tracing and evidence depth ("shallow finding termination"): a role finds a consequential fact, capability or boundary condition but closes before establishing what it leads to. Candidate design: a finding tagged with a consequential surface carries an `established` level (observation, traced, demonstrated), a cited trace and a disposition (bounded, known limit inside its documented scope, follow-up, accepted open); an untraced one may become an obligation needing a recorded disposition at closeout. Reviewers go one hop past the author and fill an ask-level coverage matrix; verifiers sample outside the traced set; a parent joins what its children left open; follow-ups are depth 1 and budgeted.

**Source (governing):** Serves `AEV-03.a`, `AEV-10.d`; position A-07; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: Designer and operator, 2026-10-01. Evidence: the M3 review comparison (R1: T-0001 closed the primitive as a known limit by its containment label; T-0003 checked only the readers of `run.json`, and its verifier stopped three lines above the request queue) and the SPT UAT (two item-9 misses found only by tracing through the build; the unchallenged headless premise). Proposal: [`shallow-finding-termination-proposal.md`](../design/proposals/shallow-finding-termination-proposal.md) (v0.2, after the designer's and a second reviewer's review).

**Belongs to or gated by:** **Unscheduled.** Until F19 is unfrozen. Restored from HOLD-07 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** **Absorbs U2; links F14 and U3** (designer: a distinct item, because F14 is plan and premise assurance and this is evidence depth and closeout). Designer decisions 2026-10-01: reviewer *k* = 1, 2, 3 for Classes 1 to 3 is a tunable evaluation parameter, not a contract constant; operator-stated premises enter as observations only when they materially constrain the plan or investigation. Second reviewer, 2026-10-01: the operator owns or approves the surface list; `accepted_open` on authority, credential and trust-boundary surfaces at Class 2+ needs concurrence, with a tripwire on its share; split requests need a parent Story, backed by a project-level join over accepted-open observations; tag recall and tag rate are measured; policy path tagging moves to phase 2; the coverage matrix can ship independently. F15 uses a generic `requires_disposition` policy property (designer, 2026-10-01); if adopted, F17's policy marks its consequential observations with it.

*Later notes: `notes.d/F17/`, oldest first (`python tools/register.py show F17`).*

### F18.2

**Work:** `aew doctor` with ERROR/WARN/INFO rows, a remedy per row, `--todo`, `--json` with stable finding ids, the harness dry start and schema probe under isolated configuration by default, `--online` for gateway checks, the conflict-detection row for ambient harness files, and never auto-fixing

**Source (governing):** Serves `AEW-FR-34.b`; position A-17; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [install and bootstrap UX v0.3](../design/install-bootstrap-ux-design-v0.3.md) §6, §6.1, §7 (ledger IBU-14 to IBU-16)

**Belongs to or gated by:** **Internal alpha.** After E125. Restored from HOLD-17 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Launch refusals point at the finding id. **Unblocked (2026-10-05):** the design is adopted, so nothing designer-level stands between this row and its build. **The designer's amendment of 2026-10-06 ([decision record](../design/decisions-2026-10-06-f18-2-f18-8-hosting-reconciliation.md) §1, ledger HRC-01 to HRC-05):** v0.3's no-daemon rule and its operator terminal as the Lead session are superseded (attachment-scoped or socket-activated supervisor-side services are allowed; the terminal is the operator's control surface, not the Lead session); the permissions row stops treating a `.aew/` owned by another user as an error and instead validates an ownership and permission matrix (protected state's ownership or ACL, the Lead-host identity unable to write it, the operator's lifecycle operations, ordinary source access, derived projections unable to pass for canonical state), and doctor runs the F18-B0 negative checks (F18.6) or a bounded equivalent against the actual Lead-host identity; the same matrix judges the Filesystem row's `.aew/` not writable per principal, never by widening the Lead host's write access (lead developer's reading, record §3). **Cross-feature integration v0.5 ([cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §18; ledger CFI-104):** field-log #15, the disk budget, is dispositioned to the doctor / workspace-retirement owner (F41.14)

*Later notes: `notes.d/F18.2/`, oldest first (`python tools/register.py show F18.2`).*

### F18.6

**Work:** F18-B0, deployment security-principal proof and ergonomics: a dedicated Lead and worker principal or an SELinux-equivalent boundary; an operator-only supervisor socket authorized by peer credentials; supervisor-owned protected state; the group, ACL, git and TUI ergonomic path; refusing a same-principal deployment

**Source (governing):** Serves `S01-08`; contributes to `HEB-03.m` (owned by other rows); position A-17; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [F18 harness hosting and attachment authority v0.6](../design/f18-harness-hosting-attachment-authority-design-v0.6.md) §2.1 to §2.3, §6.1, §20.1, §21 (ledger HAA)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-17 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Exit: **the first hard gate:** on real Rocky 8, the actual Lead-host identity cannot mutate the protected set or invoke lifecycle controls, while the ordinary source workflow stays usable. **M4-E E2 (2026-10-09)** built the operator-only socket with its peer-credential check as F15.5's operator endpoint, labelled `guarantee: dev` because the principals collapse; A1 production authority (PFS-04 release gate 1, SAE-01 to SAE-03) requires this row. **F23 (operator, 2026-10-07, [decision record](../design/decisions-2026-10-07-f23-internal-alpha-threat-model.md)):** the whole model harness need not run as a separate human-created OS account; v0.6 §2.1 to §2.3 stand unamended, so this row meets the boundary with a dedicated harness OS identity (§2.1) or an SELinux-confined domain, never a collapsed principal, the two-account profile staying an optional stronger deployment (lead developer's reading, record §2)

*Later notes: `notes.d/F18.6/`, oldest first (`python tools/register.py show F18.6`).*

### F18.8

**Work:** F18-C, the load-bearing gateway and broker binding: the gateway principal and provider-credential custody; forced egress; the normalized structural-surface parser; pre-egress enforcement; server-side binding of a response's `tool_call_id` and argument hash, single-use with expiry; SUSPENDED behaviour; the fail-closed gateway outage policy

**Source (governing):** Serves `IF12-04`, `IF12-10`, `IF12-11`, `IF12-16`, `IF12-19`, `HEB-01.e`; contributes to `S01-16` (owned by other rows); position A-20; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [F18 harness hosting and attachment authority v0.6](../design/f18-harness-hosting-attachment-authority-design-v0.6.md) §4, §20.3 (ledger HAA)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-20 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Exit: a direct provider attempt fails; a model switch or tool injection is denied; altered, replayed or unbound tool calls fail; an outage fails closed. **One AEW Provider Gateway (designer, 2026-10-06, [decision record](../design/decisions-2026-10-06-f18-2-f18-8-hosting-reconciliation.md) §2, ledger HRC-06 to HRC-10):** this row composes F28's fixed-upstream credentialing relay with the attestation and broker binding into one logical provider path, the only custodian of the provider credential; F28 keeps the network-containment and credential-routing requirements and the separate credentialless generic egress; an internal split may not open a gap between the request attested and the request credentialed and forwarded

*Later notes: `notes.d/F18.8/`, oldest first (`python tools/register.py show F18.8`).*

### F18.14

**Work:** F18-I, production-hosting ergonomics observation: measuring principal, ACL, git and TUI friction and operator workarounds before production rollout; M4-H may contribute optional early observations

**Source (governing):** contributes to `HEB-09.d` (owned by other rows); position A-17; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [F18 harness hosting and attachment authority v0.6](../design/f18-harness-hosting-attachment-authority-design-v0.6.md) §6.1, §20.7, §24.2 (ledger HAA)

**Belongs to or gated by:** **Evaluation.** After F18.6. Restored from HOLD-17 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Exit: issues feed deployment UX improvements without weakening authority

*Later notes: `notes.d/F18.14/`, oldest first (`python tools/register.py show F18.14`).*

### F19

**Work:** One evaluation program: Q7 (the next dogfood), F14 phases 1–4, the F17 corpus and Class 0 sampling share one fixture format, runner, run-record schema, hidden-evaluator mechanism, model and profile configuration, and metrics collector; each experiment is preregistered separately, and one run stays one run however many metrics it informs

**Source (governing):** Designer, 2026-10-01 ([`plan-assurance-and-classification-decisions-2026-10-01.md`](../design/plan-assurance-and-classification-decisions-2026-10-01.md) §3.6)

**Belongs to or gated by:** **Evaluation.** Hidden material lives in the private repository (`aew-private/eval/`); execution profiles and budget are pinned at preregistration (§3.4). Q7's scratch rule (F2) applies to every F19 run

**Notes:** Builds on the M3 dogfood harness (`eval/m3/dogfood/`). Q11 adds the provider research's evaluation plan to it. Architecture review 2026-10-04 (accepted 2026-10-05, Q13): F19 becomes a code component (D-AR1); deterministic state/context reconstruction for fixtures; model-diverse review as a probe; the knowledge corpus K01 to K28 (ledger KRB-14). The component design is [evaluation component v0.2](../design/evaluation-component-design-v0.2.md) (adopted by the operator and the designer 2026-10-05; ledger EVC; the review's [T2 plan](../archive/reviews/architecture-review-2026-10-04/t2-evaluation-component-plan.md) it grew from is archived): `eval/aew_eval/` public, hidden material private, every paid attempt registered before launch, immutable runs with separate analyses. Its first slice (schemas, preregistration and the attempt ledger, proved against the M3 corpus) comes before M4-H's preregistration. ARV-05 (operator, 2026-10-05): the probes the architecture review could not run (gateway features such as tool search, structured output and caching; recall performance on the target hardware) are evaluation items here. **Slice 1 built (2026-10-05):** `eval/aew_eval/` with the four schemas (`aew/eval-case/v1`, `aew/eval-prereg/v1`, `aew/eval-attempt/v1`, `aew/eval-run/v1`), `prereg.py` (freeze: consistency, the seeded schedule, the canonical hash; refusal of a run whose material inputs changed), the append-only attempt ledger (registered and synced before any provider action, a result finalized once, a killed runner visible as `runner_lost`, retries only under the frozen policy; each transaction under a per-experiment lock, every byte written, a torn tail repaired, every pinned field of a result checked) and the deterministic mapping of all 68 M3 records (`compat.py`), proved in `tests/unit/test_eval_instrument.py`. **Slice 2 built (2026-10-06):** `fixture.py` (a case manifest's fixture trees read once into a snapshot that is both hashed and built from, with LF line ends; paths that would build differently on Windows and Linux, `.git` components, links and junctions, and trees outside or nested in each other refused; git run with a scrubbed environment and no configuration, hooks or signing), `arms.py` (the `scripted` arm: exact edits, no model, its configuration checked against the case before registering) and `runner.py` (one preregistered cell: a changed input, an arm kind not built yet, a bad configuration or a scratch root inside a git work tree is refused before anything is registered; the attempt is registered before the arm runs; an arm failure is a counted `invalid_measurement`; after the arm the work tree is read as plain files, never through git, for the changed paths and an export outside it for the optional scorer; the result is finalized once, with whether the AEW checkout was touched), proved in `tests/unit/test_eval_runner.py`. **Slice 3 built (2026-10-06), the hidden-evaluator channel (design §5, §8 step 3):** `hidden.py` takes the private root from `AEW_EVAL_HIDDEN_ROOT` and removes it from the environment before any arm runs; an oracle (`cases/<id>/oracle/checks.py`) is hashed like a fixture and refused before registration when it is missing, no longer matches its preregistered commitment, or belongs to a held-out case that `exposure.yaml` records as exposed; it is read once, and those bytes score: after the arm has returned, sent to an isolated scoring process (`score_child.py`, `python -I -B`) on its standard input, never to the disk, in an AEW process tree. The model's code never runs in that process: the checks reach the model's program only through `run`, which gives each program its own process tree (a job object on Windows; on Linux a bubblewrap sandbox in its own pid namespace with the hidden root's whole private repository (for a worktree or submodule also its object store and every checkout), the ledger and the user's secrets masked; another copy of the corpus elsewhere on the host is not masked, so it lives in one place on a scoring host) and an allow-listed environment. The runner accepts only a clean exit with exactly one well-formed result, computes `passed` itself, and records no result or a timeout as a failed score, never a retryable `invalid_measurement`. Linux without bubblewrap refuses oracle-scored cells; Windows refuses held-out cases, and every other score there records `contained: false` (a same-user program could search the disk, so it is not tamper-evident). Proved in `tests/unit/test_eval_hidden.py`. **Held-out corpus isolation (designer, 2026-10-06, [decision record](../design/decisions-2026-10-06-f19-held-out-corpus-isolation.md)):** an M4-H experiment-protocol requirement, not an AEW architecture surface. Held-out material not yet assigned to a trial is never readable by a model-controlled process in either arm; for M4-H the private corpus stays off the arm hosts entirely, and the evaluator side releases only the selected task's material at the trial's start. Masking, F23 and F28 are not prerequisites. The runner as built scores and runs the arm on one host, so the next slice, with the `aew` and `raw` arms, splits it: the evaluator side keeps the corpus, ledger and oracle and releases one task; a corpus-free arm host runs the arm (designer's arm-host rule, record §3: no copy, no parent directory, no mounted, shared or synced path and no obvious host-integration path to unreleased material; a WSL instance on a Windows host holding the corpus is ineligible by default; a preflight that cannot establish isolation releases nothing) and returns the final tree for scoring, with the facts only it can observe (whether the AEW checkout was touched, its environment), so the run record describes the arm host, not the evaluator. Next: the `aew` and `raw` arms by generalizing `dogfood.py` (the M3 driver still runs them). **Q7 adopted ([v0.3.1](../design/q7-m4h-value-gate-experiment-v0.3.1.md), operator, 2026-10-07; ledger VGX):** M4-H's experiment design is frozen. **Prerequisite before M4-H executes:** the evaluator/arm-host split and the held-out task-release runner (decision record of 2026-10-06 on held-out corpus isolation), the cold-start attestation (§5) and the preregistration values of §14. **Agent-effectiveness adoption (2026-10-09, [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md), ledger AEA; [agent-effectiveness synthesis](../research/agent-effectiveness-and-model-leverage-synthesis-2026-10-09.md), ledger AES):** raised: an evaluator-side reader of a completed run's retained harness session database, approved by the operator with bounds (Revision C): the hidden evaluator opens it read-only after the run, extracts only preregistered measurement fields, computes named, versioned metric functions and records the result; the raw database is kept only for the operator-configured retention window, which has no default and is enforced: past the expiry the reader refuses to open it and the evaluator's retention step purges it and records the purge, both tested; AEW's runtime never consumes it, it is never a Knowledge or supervision source, and arbitrary conversational content is not ingested. Research profiles are capability classes (frontier, mid, lower-bound), each run recording provider, model, harness, effective profile and qualification state at preregistration; results per class, raw against assisted, never a cross-class leaderboard, with cost per correctly accepted outcome across classes. The lower-bound qualification lane may run before M4-H on an independent non-held-out fixture (preferably a sanitized public or synthetic repository of several hundred files); its runs are marked `purpose: qualification`, are qualification and instrumentation evidence only, never M4-H or treatment-effect claims, and Q7's sealed tasks stay unexposed. After the gate: `r8-pack-arms`, `r9-intent-surface`, `r2b-coherence`, `e1-completeness-nudge` and `e2-delta-first`; their aggressive modes become defaults only after measurement. Nothing here changes M4-H's frozen treatment (Revision B). Delta items D2, D3 and D14. **F9-A1 adoption (operator and designer, 2026-10-09; [decision record](../design/decisions-2026-10-09-f9-a1-adoption.md), ledger LWA):** F9 messaging stays off in M4-H's frozen treatment, which is not amended; messaging is evaluated separately here using the F9 A/B/C/D supervision arms (F9-A1 §16 and §20: A no proactive supervision, B messaging available only, C AEW-recommended adaptive supervision, D mandatory periodic supervision), with F9-A built behind a switch with disabled-state identity tests. **F21's Arm B prototype and M4-H (2026-10-09):** the sealed M4-H configuration has `recall.raw_history_search: "off"`, so `aew history search` is absent from both arms whether or not the prototype has merged; the M4-H cold-start attestation must show `recall.raw_history_search: "off"` and no `local/recall/` directory, and a treatment freeze names its commit, never `main`'s head implicitly. When F21's A/B evaluation runs (after the knowledge adoption record's §8 readiness package), each run starts from the history snapshot its preregistration names, and the HOC arm-host preflight applies to that snapshot (the search index is project-scoped: a search reaches only the project it runs in). **D3's lane prepared (2026-10-10, PR #153), the run is the operator's:** the `raw` arm (`raw.py`: OpenCode's own agent through the M3 headless session, the case's new `task` its only message; the harness binary, the model and effort, and the profile pinned in its frozen configuration; on Linux contained by bubblewrap, its layout self-tested and its hidden paths probed before OpenCode starts; its session database kept under the preregistered retention window and structured field allowlist; a run on another model or harness, a provider value in retained state (deleted at once), a provider error instead of a model step or ending the turn, or a failure after the session started is counted and not valid, its cost charged at the cap when unknown); the runner refuses a held-out case for any model arm until the evaluator/arm-host split exists, and defers scoring so that the arm host holds no oracle while a model runs (`score_run` scores the hashed export afterwards, once); `retention.py` enforces the window (a database past it is refused and purged, the purge recorded); the preregistration's `purpose`; the `aew/eval-profile/v1` record (`profiles.py`). `eval/experiments/lower-bound-qualification/` holds the preregistration, the profiles, three seeded cases on Python-Markdown 3.11.0 (BSD-3-Clause, 480 files) with their oracles validated against the real fixture, the rubric and the driver; the runs happen on the Rocky 8 VM. Three experiments share the cases, oracles, rubric and budget rules, each with its own preregistration, frozen record and lane directory: `lbq-v1-deepseek-v4-flash` (its profile became unavailable on OpenCode Zen on 2026-10-10), `lbq-v1-deepseek-v4-1-flash` (the replacement primary the operator chose) and `lbq-v1-gpt-5-nano` (the next-cheaper profile, run after it for coverage and a second model family). `lbq-v1-deepseek-v4-1-flash` ran on 2026-10-10: its floor passed, but every ceiling attempt was refused before any model ran by a containment defect in the raw arm (a lane under the home directory masked the runs beside each run inside the runs directory's own tmpfs; fixed, and a run refused before launch is now charged nothing and stops the ceiling at once). Under the amendment policy the operator chose a new experiment, `lbq-v2-deepseek-v4-1-flash` (the same preregistration, a new id), and kept v1's lane as the record. **Run 2026-10-10 (at ed98424; frozen records and results committed in the lane):** `lbq-v1-gpt-5-nano` passed the floor and showed behaviour 5 (requirement loss on longer tasks), so `opencode/gpt-5-nano#high` is qualified as the lower bound ($0.066 in all); `lbq-v2-deepseek-v4-1-flash` passed the floor and solved all 6 ceiling runs with no tree-observable behaviour ($0.22), so its ceiling waits for the session-observable half. The session-observable metrics wait for D2's reader; the aew arm and the evaluator/arm-host split are still next. **F9-A messaging arms (F9-A plan amendment 2, §11):** messaging may be on in an evaluation arm (arm B, F9-D) only after U1 S11 and F9-A's MS5b have merged: before MS5b, every `aew harness send` is refused while messaging is on (HS1, register E55), so such an arm would silently lose the Lead's nudge. **Designer decisions of 2026-10-10, evening ([decision record](../design/decisions-2026-10-10-m4h-instrument-and-claude-code.md), ledger MIC):** D1, F25's G1 is approved, so M4-H's counted cost is F25's settled figure under its boundary, which F19 hashes into the run record (MIC-01). D2 (F19's G1), each counted AEW-arm run gets its own operator ceremony (the mode raise and the publication grant) through the constrained evaluator relay, an acceptable human-intent channel under M4-E's `guarantee: dev`, for v1; a campaign-scoped grant (new authority) is revisited only if the ceremony proves impractical in calibration (MIC-02). The relay's conditions are binding: it shows the bound action verbatim, strips terminal control sequences, and cannot answer a challenge itself, which a static test proves (MIC-03). D3 (F19's G2), the request and attention disposition table is exhaustive and sealed before calibration: every AEW request or attention kind, drafted by the lead developer from M4-E E7's event vocabulary, is sorted into pre-granted, denied or an operator-only halt; a confirmation is never pre-granted; a high anomaly that needs a disposition is an operator-only halt; the fixed texts go to the Lead's session as a user message; the designer confirms the table before the seal (MIC-04 to MIC-06). **M4-H's analysis bundle built (F19 plan v5, slice S11):** `eval/aew_eval/analysis.py` implements Q7 §13's fixed-cell Jeffreys rule (10^6 joint draws from numpy's `PCG64` under the sealed seed; the verdicts, with no selectable pooled or weighted estimator), its exact cross-check (a regularized incomplete beta by Lentz's continued fraction, posteriors discretized by CDF differences so all-pass and all-fail cells keep their mass, convolved in pure Python), the operating-characteristic simulation as a tool (`python -m aew_eval.analysis simulate`), the §6.3 cost axis (ratio of totals, undefined at zero successes, cell-stratified bootstrap), §13.7's safety axis, §12's U3 flag and the versioned §6.3 secondary outcomes; the `aew/m4h-analysis-plan/v1`, `aew/eval-analysis/v1` and `aew/m4h-simulation/v1` schemas, and a minimal `aew/m4h-reconciliation/v1` (per run, bound to the analysed runs and to the plan's sealed spend layer; `COST_UNRESOLVED` comes only from it, the sealed mismatch fraction and, under layer (c), the sealed `usage_estimated` share; S15 produces it and extends it with both figures per run, then the analysis recomputes each run's mismatch from them and refuses a disagreeing flag, and `campaign verify` checks the analysis's `reconciliation_sha256`; S18 produces the `usage_estimated` flag; the deciding rates are over the primary runs, F4's reported beside them); a draft plan and frozen test vectors, exact and seeded, in `eval/experiments/m4h-dogfood/`. numpy is the evaluator-only `eval` extra (pinned), which no other module imports. Proved in `tests/unit/test_eval_analysis.py`. **Cross-feature integration v0.5 ([cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §18; ledger CFI-106):** field-log #20, PR lifetime, is an evaluator / process metric candidate (F41.14). **The M4-H instrument (the F19 M4-H instrument plan v5, slices S0 to S18; note layout from 2026-10-10):** each slice's progress is its own paragraph of [implementation-status.md](implementation-status.md)'s section "The evaluation instrument (register F19)", so slices landing in parallel never edit this cell; this row keeps the decisions and gates. **S4 built (2026-10-10):** the evaluator/arm-host split's core ([ADR-0018](adr/0018-evaluator-arm-host-split.md), ledger EAS): a cell released to an arm host through a transport, registered before its bundle leaves, collected under hostile receive and finalized for deferred scoring on the evaluator, with a hash-chained release ledger and the run manifest `aew/m4h-run-manifest/v1`; scripted arm only until the run supervisor (S8), and no model arm or held-out case released until S5's preflight can establish isolation. **For F25's live usage (P1, sst/opencode tag v2.0.18):** session generation (called by `POST /api/session/{id}/generate`, the first-party `/btw`, the plugin host and the `warming` plugin) and the stateless generation (`POST /api/experimental/generate`, the plugin host) make model calls that record no usage, so the live figure cannot see them. A counted server sets no `warming` (L3's preflight refuses one), loads no plugin beyond OpenCode's own and has no TUI or app attached that could send `/btw`; otherwise the provider reconciliation (Q7 v0.3.1 §9.1) is the only backstop for that usage. **S8a built (2026-10-10):** the run supervisor's core; its status is in implementation-status.md's F19 section.

*Later notes: `notes.d/F19/`, oldest first (`python tools/register.py show F19`).*

### F21

**Work:** The M6b knowledge system: capture and admission of reusable knowledge (K0 references, K1 Cases, K2 Lessons, K3 held), guarded recall and context routing, and their shared semantics (identity, provenance, orthogonal state, receipts, visibility composition, provider boundary)

**Source (governing):** Serves `K01-01`, `K01-02`, `K01-03`, `K01-04`, `K01-06`, `K01-07`, `K01-08`, `K01-09`, `K01-10`, `K01-12`, `K01-13`, `K01-15`, `K01-16`, `K01-17`, `K01-18`, `K01-21`, `K01-25`, `K01-41`, `K01-42`, `K01-43`, `K01-44`, `K01-45`, `K01-46`, `K01-48`, `K01-49`, `AEW-FR-20.a`, `AEW-FR-20.b`, `AEW-FR-20.c`, `AEW-FR-20.d`, `AEW-FR-21.a`, `AEW-FR-21.b`, `AEW-FR-21.c`, `AEW-FR-21.d`, `AEW-FR-22.a`, `AEW-FR-22.b`, `AEW-FR-22.c`, `AEW-FR-22.e`, `AEW-FR-38.a`, `AEW-FR-38.b`, `AEW-FR-38.c`, `WIS-07.d`; contributes to `K01-05` (owned by other rows); position A-13; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: **Adopted and governing (operator, 2026-10-09; [adoption decision](../design/decisions-2026-10-09-knowledge-system-adoption.md), ledger KAD):** [knowledge capture/admission v0.4](../design/aew-knowledge-capture-admission-design-v0.4.md), [shared semantics v0.4](../design/aew-knowledge-capture-recall-shared-semantics-v0.4.md), [recall/routing v0.3](../design/aew-knowledge-recall-context-routing-and-agent-use-design-v0.3.md) and [ADR-0013](adr/0013-knowledge-storage-placement.md), adopted together; the designer's rulings on worker tool delivery and reviewer independence ([decision record](../design/decisions-2026-10-09-knowledge-tool-delivery-and-reviewer-independence.md), ledger KDR); research basis [v0.1](../research/aew-knowledge-capture-admission-and-agent-usefulness-v0.1.md)

**Belongs to or gated by:** **Internal alpha.** Straight after V-01's outcome row. Restored from HOLD-13 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** **Adopted (operator, 2026-10-09):** the three designs moved from `design/proposals/` to `design/` and govern M6b, with ADR-0013; the adoption accepts their architecture and authority boundaries and authorizes no K1/K2 production machinery ahead of the stop/go gates (KAD-02). Lookup is a normal capability of every admitted role, ordinarily discoverable, with broad tool availability and a narrow default payload; roles differ in answer depth, and request modes stay query intent, never authority (record §2 to §4). **Next work, the implementation-readiness package (record §8; KAD-12 to KAD-14), without returning to the operator:** reconcile and freeze field names and the glossary across the set; qualify ADR-0013's assumptions against the current tree; define the exact Arm B indexed corpus; the concrete request-mode/role matrix (with the designer's reviewer-independence rule: by default hide the current implementer's reasoning and private working state, keep the canonical objective, plan, diff, check results, findings, failures and whatever the role actually requires; broader historical prose from that Ticket can require an explicit investigation mode, which the matrix settles; KDR-03 to KDR-05); compact and expanded result shapes; the F19-compatible A/B corpus and rubric; K1 template replay only after Arm B is measurable; ranking, vectors, rerankers, discovery thresholds and K2 policy left to evidence. **Arm B stays first** (record §7): its prototype is built separately (PR #148, below). Worker delivery of knowledge tools is F15.3's `aew-run` bridge (KDR-01, KDR-02). Every requirement, including the 70 invariants to merge into the invariant index, is tracked in the requirements ledger (`docs/design/requirements-ledger.yaml`) (KCA, KSS, KRR, KRB). Review: v1 visibility is the project (ARR-09); qualified `workflow_disposition`/`knowledge_disposition` names; source class authenticates provenance, not validity; runtime receipts stop at `DELIVERY_ACKNOWLEDGED`. **Arm B prototype (designer and operator, 2026-10-07):** pulled forward as a prototype in its own worktree, not model-visible and absent from the Q7/M4-H treatment; the operator approved the dated ADR-0013 D8 clarification that `local/recall/history-fts.sqlite` may hold its separate rebuildable FTS substrate instead of `local/history.sqlite`, a change of physical placement only (locator-only rows, authentication before use, the full audit, disposable and non-authoritative status and every D8 guarantee unchanged), and not a decision about final K1/K2 physical consolidation. **Deterministic work conservation ([requirement v0.1](../design/deterministic-work-conservation-requirement-v0.1.md), adopted 2026-10-09; ledger WCR, row F34):** F21 is the primary owner of avoiding rediscovery of prior project experience (WCR-13, WCR-31); the adoption record §6 cites the requirement; a cross-reference, not new scope. **Agent-effectiveness adoption (2026-10-09, AEA-16, AEA-36):** Knowledge stays on-demand and tool-driven, never injected into worker context before Arm B's evaluation earns it; after Arm B, `knowledge.search` and `knowledge.get` are exposed through the same `aew-run` read surface (F15.8). The record's §14 repeats the reviewer-independence rule (AEA-40, consistent with KDR-03 to KDR-05) and places its enforcement in engine and context request binding; the pack half of the filter is F35. **Prototype built (2026-10-09, the lead developer's plan v6, independently reviewed CLEAR):** behind `recall.raw_history_search` in the execution policy (`"off"` by default, quoted since YAML reads a bare off as a boolean, which is refused with its cause and fix; read from the adopted bytes only; operational class), `aew history search` exists only when the switch is `explicit` and is otherwise absent from help, usage and the parser; it refuses inside an invocation's environment (a discoverability guard, not a security boundary). The substrate `local/recall/history-fts.sqlite` (`aew.engine.recall`) indexes each archived entry's record and the evidence it holds, never plans, unit or completion records, check logs or credential bundles; it is built only by a search (bounded: 2 s or 500 documents per call, then `coverage_incomplete`), `history reindex` and the full audit, and never on a commit path. Every hit is authenticated and re-matched against the authenticated text; a disagreeing row drops its candidate and marks the substrate stale. Not model-visible, not evaluated: no pack, resume, role guide, surface row, MCP tool or dashboard route, and absent from the Q7/M4-H treatment (the M4-H cold-start attestation must show `recall.raw_history_search: "off"` and no `local/recall/` directory; F19). The A/B evaluation is F19's, after the readiness package (adoption record §8). **Dashboard route (F20.8, operator 2026-10-09 and 2026-10-10):** an operator-facing `/history/search`, its own slice outside the prototype's scope fence, sits behind the same `recall.raw_history_search` switch, read from the request's snapshot and failing closed; it is absent while the switch is off, so it is absent in M4-H's sealed configuration, and it is never model-visible (operator session only). The dashboard's lock-free path never resets, discards or deletes the search substrate: a moved, stale, foreign or unusable substrate is a coverage reason, and the CLI's search or reindex repairs it. Its additive engine parameters are S2's, now that #148 has merged; #148 itself was not widened. **M6a authorization model ([v0.8](../design/proposals/m6a-capability-and-effect-authorization-model-v0.8.md), overlaid by [v0.9](../design/proposals/m6a-authorization-model-v0.9-gate-a-encoding-candidate.md); designer candidates, not yet governing; ledger CEA, GAE):** knowledge and evidence reads become `G_KNOWLEDGE_READ` and `G_EVIDENCE_READ`, with reviewer and verifier independence as plan selectors (CEA-54); v0.8's role table puts `G_KNOWLEDGE_READ` at P* for the Reviewer and the Verifier (an operator-approved named profile with plan-visible independence selectors), where this adoption makes lookup a default capability of every admitted role, reviewer and verifier lookup filtered rather than excluded (KAD-03, KAD-06, AEA-40, KDR-03 to KDR-05); likewise `G_DERIVED_READ` (map and index reads) at P for the Verifier, where KAD-06 lists project and repository navigation among every worker invocation's normal capabilities; a cross-reference, not new scope. **Decided by the designer (D2, 2026-10-10; [decision record](../design/decisions-2026-10-10-m6a-conflicts-and-codex.md), MCD-03 to MCD-05):** the adoption governs over v0.8's table: knowledge and safe navigation are C for every admitted role, and independence remains selector-controlled (the plan selectors of CEA-54; v0.8's * kept for the Reviewer and the Verifier). The ledger marks CEA-36 superseded by MCD-04 for its `G_KNOWLEDGE_READ` cells and, as far as safe navigation goes, its `G_DERIVED_READ` cells; which derived reads are safe navigation is F38's encoding to state, and until then the Verifier's P stands for the rest. **S2 built (2026-10-10):** `HistoryCommands.history_search_committed` searches from the request's committed snapshot with `may_reset=False`, one 1.25 s deadline, a catch-up budget and a candidate budget, after checking the snapshot's root and the tail together; the CLI's `history search` output is byte-identical to before (tested against the vendored pre-S2 module).

*Later notes: `notes.d/F21/`, oldest first (`python tools/register.py show F21`).*

### F22

**Work:** Project maps: the attributable architecture map, and the maps composed into one navigation/context view that qualifies each claim's contributing versions and never becomes an authority source. The deterministic structural map is built (F22.1, #126 and #143); its language-specific semantic extensions are F22.2 and its sibling derived indexes F22.3

**Source (governing):** Serves `P01-20`, `P01-22`; position A-14; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: KC §8.2 to §8.5, §13; architecture review G3; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05) G3, D-AR6; **the design is [project maps v0.5](../design/project-maps-design-v0.5.md)** (frozen by the designer and adopted by the operator 2026-10-05; ledger PMP; the repository's v0.4 and v0.3 are archived under `archive/superseded/`), with the research behind it in `docs/research/` (ledger CXS, CXP, SEF, QRC, LRB, PUI)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-14 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** A map is derived project context: never workflow authority, never K0 to K3 admission, never a dispatch gate (v0.5 §1, §3.3, §3.4, §14). `aew init` ships `null` maps and `UNKNOWN` fields today. **v0.5 adopted (2026-10-05)** after an independent hardening review: mechanically tracked structural inputs, the map registry with its own `map_revision`, the closed `map_service` writer, contained extraction from an exact source view, compile commands as data, compile-database provenance, negative-dependency freshness, root manifests over content-addressed chunks, untrusted map text, assurance monotonicity, configuration-qualified queries, and invariants T5-INV-01 to 12 with stable reason codes. The research cycle is closed (§18); implementation follows §16's slices T5-A to T5-E. **Deterministic work conservation ([requirement v0.1](../design/deterministic-work-conservation-requirement-v0.1.md), adopted 2026-10-09; ledger WCR, row F34):** project maps (T5) are the primary owner of deterministic repository orientation, locators, semantic relationships, test and constraint indexes and impact assistance, the requirement's flagship (WCR-05 to WCR-10, WCR-20, WCR-28); its success condition is that even a frontier model prefers the map's query surfaces to ad hoc search for supported questions; a cross-reference, not new scope. **Dashboard maps (F20.8, 2026-10-10):** the dashboard's projection keeps T5-INV-07 (map text is inert data: allowlisted fields, vocabulary-checked values, strings cut by bytes and rendered as plain text) and T5-INV-10 (STALE, PARTIAL and UNKNOWN stay visible with their reasons) through the API, and never generates a map from a request.

*Later notes: `notes.d/F22/`, oldest first (`python tools/register.py show F22`).*

### F22.2

**Work:** T5-B then T5-C. T5-B, the common semantic substrate: `aew/semantic-map/v1`, the capability, fact and quality schemas, the closed `map_service` writer (`map.artifact.*`, `map.registry.*`, `map.index.*`; its principal encoded by an amendment to ADR-0005's `service` kind), root manifests over content-addressed chunks with canonical, order-independent serialization, the unit/configuration/extractor/compile-database provenance schema, the derived local query index, retention and GC reachability, and the typed `map.*` surface (configuration-partitioned answers, terminal states, radius 1 free and radius 2 budgeted, candidates-only search). T5-C, the C/C++ extension: an exact source view and extraction contained through the ProcessTree choke point, compile commands parsed as data with side effects redirected and plugin loading refused, compile-database provenance, positive plus negative-resolution dependency freshness per unit, the composite AST plus codegen extractor identity, USR symbols with emitted instances, incremental rebuild, and the C and C++ oracle suites with hostile compile-command and checkout-mutation tests

**Source (governing):** Serves `P01-13`, `P01-14`, `P01-15`, `P01-16`, `P01-17`, `P01-19`, `P01-23`; contributes to `P01-18` (owned by other rows); position A-14; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [project maps v0.5](../design/project-maps-design-v0.5.md) §3.1, §3.2, §3.4, §3.5, §4 to §8, §16 T5-B and T5-C, §17 (ledger PMP-10 to PMP-14, PMP-19, PMP-20, PMP-31 to PMP-58, PMP-70, PMP-71); [semantic-extension framework](../research/semantic-extension-framework-2026-10-04.md) (SEF), [C/C++ extraction](../research/cxx-semantic-extraction-investigation-2026-10-04.md) (CXS), [the C++ contract check](../research/cxx-plus-plus-contract-check-2026-10-04.md) (CXP), [large-repository benchmark](../research/large-repository-benchmark-2026-10-04.md) (LRB), [query routing](../research/query-routing-and-retrieval-classification-2026-10-04.md) §7 (QRC-07)

**Belongs to or gated by:** **On measured need.** Restored from HOLD-14 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** The contract is frozen (v0.5 §15, thirty-nine decisions) and the research capped; the production C++ extractor's language is the implementer's (§18). Product inclusion of the semantic map is by ablation after the value gate (§13.2). **Agent-effectiveness adoption (2026-10-09):** the `aew-run` read half (F15.8) carries `map.*` rows to workers ahead of T5-B; it hosts the transport and structural-only answers under §7.2's contract, while the typed query semantics stay this row's; T5-B extends the same query module rather than a second one. The semantic public-surface projection of F22.3 waits for T5-B.

*Later notes: `notes.d/F22.2/`, oldest first (`python tools/register.py show F22.2`).*

### F22.3

**Work:** T5-D, sibling project-understanding indexes beside the maps, composed when their inputs exist and never fields of the structural record: the test relationship index (test to paths, symbols or components and the check lane, weaker path/name evidence without semantic facts, never making a test required), the constraint locator index (locators and terms for oracle rules, invariant-index ids, schema fields, guardrails, ADR sections, requirements-ledger ids and amendment-index entries, never rewritten prose), the semantic public-surface projection, and untrusted-string projection tests

**Source (governing):** Serves `P01-41`; contributes to `P01-31` (owned by other rows); position A-14; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [project maps v0.5](../design/project-maps-design-v0.5.md) §9, §4.9, §16 T5-D (ledger PMP-22, PMP-45, PMP-59 to PMP-61, PMP-72); [project understanding and impact analysis](../research/project-understanding-and-impact-analysis-2026-10-04.md) §7, §8 (ledger PUI-19, PUI-20)

**Belongs to or gated by:** **Unscheduled.** It can follow F35 after V-01. Restored from HOLD-14 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Each carries its own freshness; the test index degrades to its structural half without semantic data and says so. Raised because three of the adoption's mechanisms need it (R8's locator arm, R9's test and constraint questions, E1). Building the indexes changes no pack; serving their locators is F35's, behind its switch. The test relationship and constraint locator indexes need only F22.1; the semantic public-surface projection is derived from semantic facts (v0.5 §9.3) and waits for F22.2's T5-B, so this row closes only once that is built. Delta item D4 ([implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md)). **Cross-feature integration v0.5 (frozen 2026-10-10, [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §10; ledger CFI-46, CFI-47):** the advisory overlap projection is owned with T5 and the work graph (F41.7); a cross-reference, not new scope

*Later notes: `notes.d/F22.3/`, oldest first (`python tools/register.py show F22.3`).*

### F24

**Work:** A second real harness adapter (Codex app-server or Claude Code headless) through the existing conformance suite and the live lane. Slices filed by the hold match: F24.1, F24.2, F18.12

**Source (governing):** Serves `HEB-01.f`; contributes to `AEW-FR-23.e` (owned by other rows); position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: architecture review G4, F-E; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day. Its slices: F24.1, F24.2, F18.12, each filed by a note of that day

**Notes:** Validates `HarnessAdapter` and de-risks the unversioned OpenCode pin (E17). [Harness-native integration research v0.3](../research/harness-native-integration-research-v0.3.md) (ledger HNI; its two live probes, [OpenCode](../archive/reviews/architecture-review-2026-10-04/t9-live-probe-1-opencode.md) and [Codex](../archive/reviews/architecture-review-2026-10-04/t9-live-probe-2-codex.md), are archived with their request captures in `eval/reviews/architecture-2026-10-04/t9/`): Codex CLI 0.160.0's app-server is a workable private transport but not a supportable pin (AEW's MCP tools stay deferred behind `exec`; ungranted sub-agent tools and a bundled skill reach every request). Next is a bounded qualification spike: direct typed tools (`DynamicToolSpec` or a later pin) and a supported way to suppress collaboration tools and system skills. **Designer decisions for the Codex adapter (2026-10-10; [decision record](../design/decisions-2026-10-10-m6a-conflicts-and-codex.md), ledger MCD), answering F24.1's probe of Codex 0.162.1:** D4 (approve with qualification), Codex's automatic compaction has no off switch, so C1's `compaction.auto=false` design has no Codex equivalent: prefer an AEW-owned proactive budget if Codex can be qualified for it; otherwise accept Codex-native compaction as a recorded adapter residual; never reject Codex solely for mandatory compaction (MCD-07 to MCD-10). D5, a steer during an in-flight model call cancels the call and re-sends it with the input, and that cancel-and-restart satisfies F9-A's next-step semantics; held-session staging without message identity is refused, so the adapter refuses held-session delivery it cannot confirm by message id (MCD-11, MCD-12). D1 (F40) keeps the worker's shell with read-only source, so a Codex worker's shell writes are stopped by AEW's read-only layout, not by a shell-less worker

*Later notes: `notes.d/F24/`, oldest first (`python tools/register.py show F24`).*

### F25

**Work:** An engine-owned cost and usage ledger: per run (model/profile, token categories, wall time, provider-reported and price-table cost), rolled up per invocation, Ticket and parent. Slices filed by the hold match: U4

**Source (governing):** Serves `IF10-11`, `IF10-14`, `R01-04`; contributes to `IF12-15` (owned by other rows); position A-21; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: architecture review G7, F-D; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05); **the design is [the cost and usage ledger v0.2](../design/cost-usage-ledger-design-v0.2.md)** (adopted by the designer 2026-10-06 after a narrow revision; ledger CUL)

**Belongs to or gated by:** **V-01.** After the personal alpha. Restored from HOLD-21 by the hold match (operator, 2026-11-06); its matched scope is its note of that day. Its slices: U4, each filed by a note of that day

**Notes:** Needed by F19, routing comparisons and F15's efficiency claims. Absorbs U4 when built. **Adopted 2026-10-06:** R1 to R7, R9 and R10 approved; R8 revised to attachment and generation accounting (Q12), with Lead usage per attachment; R7 and R9 carry an explicit projection scope and completeness; PR numbers in the sequencing are implementation notes. E97 owns the pre-attachment relay diagnostic. F31 is the Lead attachment boundary. The attachment usage ledger remains here. **M4-H prerequisite ([Q7 v0.3.1](../design/q7-m4h-value-gate-experiment-v0.3.1.md) §9.2; operator, 2026-10-07):** live run-usage telemetry sufficient for the M4-H evaluator to enforce the sealed experimental USD cap. F25 stays measurement and ledger authority: the evaluator consumes its telemetry and performs experiment-local cap termination; general budget enforcement does not move into F25. **Slice 1 built** (the run-usage record, the OpenCode `usage_record`, the price table schema, the derivation and the projections; [implementation status](implementation-status.md)). The token semantics are qualified only for OpenCode 2.0.18 with `openai` (`disjoint`, from OpenCode's source); every other provider resolves to `unknown` and stays unpriced until it is qualified with a conformance fixture. **Slice 2a built** (the copy as a Lead-transaction finalizer, the control schema, invariant 46, `policy.pricing` as an operational policy file). The copy runs for every transaction that ends or relaunches an invocation rather than in each named handler (R5's paths are all such transactions), and copies only ended runs until archival, so a run is not fixed as absent while its invocation can still copy it. Archival copies every run (R5): one still live then, such as the run of a Ticket cancelled while its agent works, is recorded with its observed status and absent usage, and what it reports later stays in `local/`. Slice 2b's doctor checks are built (2026-10-09: `policy:pricing`, `pricing-snapshots`, `usage-ledger`). The snapshot check reads the hot state and the recently archived units only, never the whole archive, so a doctor run stays bounded; a snapshot named only by an older bundle is not checked there, and `aew usage show --all` (next) reports it unpriced when it is gone. `aew usage`, the `status` summary and the H2 re-measure are next. **M4-H live usage: slice L1 built** (2026-10-10): one sample shape, `aew/usage-live/v1`, and one meter for every OpenCode server, a run's or an evaluator-owned one (`harness/usage_live.py`), with probe P1's OpenCode 2.0.18 facts pinned and cited in a fixture (verified afterwards in sst/opencode tag v2.0.18: the summary agent is never called by 2.0.18 itself, and counted when a client or a configured command selects it; session generation (called by its endpoint, the first-party `/btw`, the plugin host and the `warming` plugin) and the experimental generation (its endpoint and the plugin host) make model calls that record no usage, which no live figure sees, and L3's preflight refuses a configuration that sets `warming`); measurement only. L2 (a supervised run publishes it), L3 (the measured total and preflight) and L4 (the evaluator's reader) follow. G1 approved (D1, MIC-01; L7 records it as CMB). **Deterministic work conservation ([requirement v0.1](../design/deterministic-work-conservation-requirement-v0.1.md), adopted 2026-10-09; ledger WCR, row F34):** F25 is the primary measurement substrate for whether model usage, time and expensive-model dependence actually fall (WCR-21 to WCR-24, WCR-33); a cross-reference, not new scope. **Designer decisions of 2026-10-10, evening ([decision record](../design/decisions-2026-10-10-m4h-instrument-and-claude-code.md), ledger MIC):** D1, F25's settlement boundary (its M4-H telemetry plan v4 §5) satisfies the M4-H cost requirement, so G1 is approved: M4-H counts F25's live, settled, inclusive figure for the AEW arm, the Lead included, with membership fixed at release (every OpenCode server started for the run id and all its sessions from server start, relaunches included), the close at every source final or 60 s after shutdown begins, late samples never changing the figure, and no experiment semantics in F25 (MIC-01). The plan's slice L7 records the ruling's content (ledger CMB), amending EVC-14's cost-block source for M4-H only; with G1 approved, no decisions-due item is needed for it. The Lead attachment usage ledger remains open and depends on F31 (v0.2 §5.7). E97 owns the earlier cooperative relay observations.

*Later notes: `notes.d/F25/`, oldest first (`python tools/register.py show F25`).*

### F30

**Work:** Requirement impact analysis and the Project Profile: `aew impact <work-id>`, one deterministic operation with two consumers (an inspectable Lead command, and Plan Assurance calling it at Story creation) that computes a surface from the requirement's seeds through the maps (symbols, files and units at radius 1 by default, radius 2 only when budgeted), the test index and the constraint locators, labelled by how each entry was found and with a coverage statement of what was unavailable; its judgement part fills plan assurance v0.4's first-pass artefact and premise list, never a record kind of its own; Epics run on structural directory roles with declared reduced coverage until `components[]` exist; Tickets inherit and narrow the Story's surface; the Project Profile is KC §8's maps plus WC §16.15 guardrails as evidence-bound records with per-claim freshness, not a new layer or document set

**Source (governing):** Serves `P01-31`; contributes to `P01-18` (owned by other rows); position A-14; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [project understanding and impact analysis](../research/project-understanding-and-impact-analysis-2026-10-04.md) (research, the designer's third brief; ledger PUI; its §10 holds the designer's decisions of 2026-10-05); plan assurance v0.4 §7, §8; KC §8, §13; ADR-0008; ADR-0013

**Belongs to or gated by:** **Evaluation.** Restored from HOLD-14 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** A later Profile/Impact design (not T5) owns the record family, the generators, the slot filling, the triggers and the narrowing rule. The probe: recall 1.00 at radius 1 for localized changes, 0.54 for a cross-cutting one, about two seconds per requirement. **First slice (agent-effectiveness adoption §7, 2026-10-09; ledger AEA-25, AES-07; [implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md) item D8):** the completion-impact nudge (E1), `aew impact --changed`. Before `request_review` AEW may surface a bounded set (at most eight, with the omitted count) of high-confidence related-but-untouched surfaces (generated or vendored files, git co-change above a threshold, tests naming a changed symbol or path, schema and constraint locators, compiler-known callers where a semantic extension exists), uncertainty and coverage shown; the worker dispositions each in `self_review.related_surfaces` as addressed, unaffected or unsure; one computed surface (`surface_sha256`) serves the worker, the reviewer's pack and later supervision. Advisory, never a gate because something is related: no completeness gate and no relation-derived required test (AES-20). The command is absent while its switch is off (registered only when on, as `history search` is in the F21 Arm B prototype; a test shows help and usage unchanged); on demand and off by default until `e1-completeness-nudge` measures false positives and dismissals after M4-H; the request-stage hook waits for M4-E's E5b. The generated and co-change relations need only F22.1; tests and constraints need F22.3

*Later notes: `notes.d/F30/`, oldest first (`python tools/register.py show F30`).*

### F31

**Work:** The Q12 attachment lifecycle: an AEW project attachment separate from the harness session (`aew open` attaches, by a fresh managed launch by default or an opt-in registered existing host, and `aew close` detaches it while the harness keeps running), a fresh Lead generation and fresh broker authority per attachment, re-hydration from canonical state on attach, stale authority for every older generation, no AEW project authority and no AEW-mediated project access through the detached attachment (read and query commands refused to that generation), a harness crash or host loss that revokes and stales the attachment's generation, the Lead attachment's requested and effective execution profile recorded, and the operator's disposition of running children when an attachment ends (close, crash, host loss, takeover or an uncarried handoff): drain by default (finish within a time limit, results held until a current Lead or the operator accepts them, any of the designer's stop conditions stops the run at once with an error report, while a legitimate negative result is held like any other), or, by the operator only at the operator terminal, stop now or release to manual; the integration custodian surviving an attachment's end with its lease held, its post-integration verifier draining, and no publish on a held result until the current generation accepts it. Slices filed by the hold match: F18.5, F18.7, F18.9

**Source (governing):** Serves `HEB-07.a`, `HEB-07.c`, `HEB-07.e`, `HEB-07.i`, `S01-16`, `IF13-13`; position A-17; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: Q12 [decision record of 2026-10-06](../design/decisions-2026-10-06-q12-hosting-and-lead-attachment.md) §4 to §9, §13 and §14 (ledger HSD); ADR-0004, ADR-0005, ADR-0009 and ADR-0010, amendments of 2026-10-06

**Belongs to or gated by:** **V-01.** Designed with E129 after first use. Restored from HOLD-17 by the hold match (operator, 2026-11-06); its matched scope is its note of that day. Its slices: F18.5, F18.7, F18.9, each filed by a note of that day

**Notes:** Replaces today's coupling of the Lead broker to the wrapped harness process (`aew lead session`, `aew opencode`), the automatic interruption of every in-flight invocation by takeover and of every uncarried one by handoff (stop now keeps it as an operator choice), and `lead release`'s refusal while invocations are active (record §11, §13). Also replaces the M4-D3 rule that a takeover or uncarried handoff ends the integration custodian and cancels its verifier (ADR-0004 amendment). The Lead's per-invocation cancel and stop stay Lead commands. Native harness subagents only where the adapter keeps AEW's invocation identity, role, custody, profile, parent, limits, evidence and provenance (with F13). No automatic verifier rerun while the lease is held (record §14.5); a bounded retry under the same custody would need its own recovery design. Built through the F18 hosting slices, which design the same lifecycle in detail (F18.5 states, F18.7 attach, F18.9 detached children and drain, F18.10 enablement). F31 also decides the Tickets' state under release to manual, which now stops the children as stop now does (the Q12 record's §13 revision) and differs from it only in handing the work to the operator

*Later notes: `notes.d/F31/`, oldest first (`python tools/register.py show F31`).*

### F33

**Work:** Operator-approved exact-commit push, a delivery capability: after a Ticket is accepted on its verified local result, the operator approves pushing that exact commit to an explicit remote and ref, never forced; AEW records an attributable receipt (the accepted local commit, the requested remote and ref, the resulting remote SHA and ref) and checks the pushed remote object resolves to the exact accepted commit; push is never part of correctness or `DONE`, needs no second verification for crossing the network, and its failure is a delivery failure, never a retroactive `VERIFICATION_FAILED`

**Source (governing):** Serves `CNI-06.d`; position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [F23 decision record](../design/decisions-2026-10-07-f23-internal-alpha-threat-model.md) §1 item 6 (ledger IAT-07)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** The bounded form of the remote integration target sketch's push leg; automated PR creation and provider merge handling stay deferred with Q14

*Later notes: `notes.d/F33/`, oldest first (`python tools/register.py show F33`).*

### F35

**Work:** Context-pack serving (R8), in the existing `ContextPacks` and `knowledge/context.py`, with no new component: a per-role, per-tier serving-policy table as archetype data (mandatory, opportunistic, on-demand, prohibited) with a conformance test per role; the derived-section rendering convention (source, revision, freshness and coverage or limitations in the heading, one item per line with an expansion reference, a degraded section as one labelled line); the execution profile's `context.budget_chars`, `context.orientation_max_chars` and `context.orientation` (minimal, standard or explicit) passed to the pack, the wiring E29 deferred; the criteria repeated last under explicit orientation if evaluation supports it; the reviewer's layout row; the pack's independence filter for reviewers and verifiers, with sentinel tests

**Source (governing):** Serves `P01-26`, `P01-01`, `AEW-FR-19.a`, `AEW-FR-19.d`; contributes to `P01-27` (owned by other rows); position A-13; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md) §4, §11, §14 (ledger AEA-04, AEA-14 to AEA-18, AEA-40); [project maps v0.5](../design/project-maps-design-v0.5.md) §11; [agent-effectiveness synthesis](../research/agent-effectiveness-and-model-leverage-synthesis-2026-10-09.md) §2, §6, §7 (ledger AES-01, AES-02, AES-09 to AES-11); E29 (§9)

**Belongs to or gated by:** **Internal alpha.** Straight after V-01's outcome row. Restored from HOLD-13 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Knowledge stays a tool, never injected into packs before M6b Arm B is measured (F21). L1 symbol rows in packs wait until T5-B covers the repository's language (AES-19). Stale or partial derived sections are visibly qualified. Independence: reviewer and verifier packs keep the canonical same-Ticket material the role needs (objective and requirements, accepted plan, diff, check results, unresolved findings, verification failures and evidence, governing decisions) and exclude the current implementer's reasoning and private working state by default; the knowledge request-binding half of the filter is F21's role matrix (KDR-03 to KDR-05). A disclosed departure: the record calls `context.*` and `tools.presentation` operational knobs (§4, §5; AEA-15, AEA-21) and the synthesis classes them `operational`; the delta reads that as a non-semantic tuning knob, not the A3 class, and classes a field that changes what a dispatched role receives `legality_affecting`, because a pack is regenerated at launch under the `launch.pack` guard, so an operational change between dispatch and launch would refuse the launch, and because A3 never silently defaults a field to operational (PBD-09); F22.1 PR B classes `maps.pack_slices` the same way (lead developer, 2026-10-09; delta §4 item 3; reversible). Evaluation: `r8-pack-arms` after M4-H (A today, B the structural switch, C with locators, D with the Knowledge tool, E explicit orientation); no default changes before it reports. Delta item D5 ([implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md))

*Later notes: `notes.d/F35/`, oldest first (`python tools/register.py show F35`).*

### F36

**Work:** Weak-worker continuity (R2-B), platform-owned: the bounded handoff note (R2: an optional, worker-authored note of at most 2 KiB in the role report, a claim with references, never authority, citing paths and evidence ids, delivered to a replacement invocation's pack as labelled reference data, never automatically Knowledge), then the recitation (a zero-model-cost restatement AEW assembles from canonical and derived state: the goal or active criterion, the remaining criteria, plan tasks, changed files against the planned scope, checks performed, open findings and blockers, the latest handoff note; delivered on sufficiently long or complex runs through the run's inbox on an operational trigger and recorded like `harness send`)

**Source (governing):** Serves `AEW-FR-27.d`, `R01-27`, `AEW-FR-25.c`; position A-15; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md) §6, §11 (ledger AEA-06, AEA-22 to AEA-24); [agent-effectiveness synthesis](../research/agent-effectiveness-and-model-leverage-synthesis-2026-10-09.md) §4, §7 (ledger AES-05, AES-06, AES-12); the R2 recommendation of the external-workflow research of 2026-10-05, which is not in this repository

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-15 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** No model-maintained working-state store, mandatory self-refresh, scratch-state record type, or Lead access to raw scratch or harness sessions (record §6, §13). The recitation thresholds (`recitation.calls`, `recitation.elapsed_s`, `recitation.every`) are operational (F15.4) and evaluated; trivial Tickets never cross the trigger. The run's supervisor already sees the tool calls and the elapsed time those thresholds count, delivers the recitation through the adapter's queue prompt (the path `harness send` takes) and records it in the run's log. Under F9-A the recitation becomes a durable instruction message; the worker-published `working_note` stays F9-B's. The note's conformance tests: no gate, transition or dispatch reads it, and a replacement invocation receives it bounded and labelled as its predecessor's claim. Evaluation: `r2b-coherence` after M4-H (none, note, recitation, recitation with the Lead's progress view). Delta items D6 and D11 ([implementation delta](agent-effectiveness-implementation-delta-2026-10-09.md)). **Cross-feature integration v0.5 (frozen 2026-10-10, [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §14; ledger CFI-57 to CFI-60):** the delta-review packet extends reviewer continuity (F41.10); a cross-reference, not new scope

*Later notes: `notes.d/F36/`, oldest first (`python tools/register.py show F36`).*

### F37

**Work:** Field diagnostics, so that an operator running a released AEW elsewhere can find out what went wrong in a run and hand the evidence to AEW's maintainers safely: correlation IDs and timing carried across the CLI, engine, supervisor, harness and bridge, so one run's events line up end to end; an `aew debug bundle` command that gathers a run's diagnostic material (logs, state and timings) into one archive; and work-safe sharing: a metadata-only mode, a manifest of every item that the operator reviews before anything leaves the machine, and scrubbing of secrets, paths, internal names and content

**Source (governing):** contributes to `AEW-FR-36.a` (owned by other rows); position A-02; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: operator request, 2026-10-09

**Belongs to or gated by:** **Internal alpha.** Restored from HOLD-02 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** No design yet; the operator asked for the row now and the plan later. The need: when something fails at a site where AEW was deployed, there is no single way to reconstruct what happened or to get that information back to the maintainers. Related rows: `aew doctor` (F18.2) checks a host's setup, not a run's history; the cost and usage ledger (F25) records per-run timings the bundle can include. Constraints agreed with the operator (2026-10-09): the bundle is operator-only, because agents can read run directories; it never includes the Lead's reasoning or the rationale F4 withholds; diagnostics never change behaviour; and the scrubbing must never weaken credential custody, so a bundle carries no credential material in any mode

*Later notes: `notes.d/F37/`, oldest first (`python tools/register.py show F37`).*

### F41.4

**Work:** Section-digest plan binding (E19-B with F5): every mutating descendant dispatch records the ancestor plan id and revision, the consumed section ids and an engine-computed normalized digest of each; the default consumed set (objective, requirements and acceptance criteria, the interfaces it names, its decomposition entry), narrowed only by the parent plan's structured decomposition; a governed, versioned normalization algorithm; staleness iff a consumed digest changes; the replacement-plan rules; `plan reconfirm --subtree` as an explicit recovery action that makes no evidence admissible

**Source (governing):** Serves `CNI-05.c`; contributes to `WIS-03.c` (owned by other rows); position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §6 to §6.3 (ledger CFI-25 to CFI-33); acceptance checks 7 and 8 (CFI-77, CFI-78)

**Belongs to or gated by:** **On measured need.** Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Until F5 governs change classes and this binding exists, every accepted revision affecting the parent plan stales the applicable binding and needs explicit reconfirmation; after F5, `EDITORIAL` preserves a binding only where the consumed digest is unchanged and F5 policy permits (CFI-29). Admissibility of existing evidence is computed against the new binding under E19-B §5.2 (CFI-33)

*Later notes: `notes.d/F41.4/`, oldest first (`python tools/register.py show F41.4`).*

### F41.7

**Work:** The overlap projection: read-only and advisory, coverage and unknowns first; signals from exact file overlap, declared blocking and interface dependencies, accepted interface digests, allocated identifiers and namespaces (from project policy data, not an AEW-global list), shared register, schema and config surfaces, build and test surfaces and qualified structural and symbol relationships; mechanically mergeable paths identified separately; unsupported Python import and symbol coverage reported as unknown; the advisory publish-overlap wake (§11 trigger 2)

**Source (governing):** Serves `AEW-FR-09.c`, `AEW-INV-COORD-002`; contributes to `EW-U05.c`, `P01-31` (owned by other rows); position A-14; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §10, §11 (ledger CFI-39, CFI-45 to CFI-47, CFI-49); acceptance check 13 (CFI-83)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-14 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Never authority: trigger 2 creates no hold. Builds on F22.3's indexes and the structural map (F22.1)

*Later notes: `notes.d/F41.7/`, oldest first (`python tools/register.py show F41.7`).*

### F41.9

**Work:** `operator_validation` evidence: a new evidence kind integrated with the operator queue, verification observation evidence (not review evidence, never a substitute for required independent verification); a model-proposed script runs only after the operator approves the target host (resolved through the operator-pinned host registry), the full rendered content, the intended action and the capture schema; secrets only through secret-input channels and never persisted; only capture-schema fields persisted; a requirement-to-step coverage check that never claims adequacy

**Source (governing):** Serves `AEV-05.c`, `AEV-05.g`, `AEV-05.h`, `AEW-FR-36.a`, `AEW-FR-36.b`; position A-07; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §13 to §13.3 (ledger CFI-53 to CFI-56); acceptance checks 18 to 20 (CFI-88 to CFI-90)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-07 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Approval of a digest alone is insufficient (CFI-54). Field-log entries #11, W5

*Later notes: `notes.d/F41.9/`, oldest first (`python tools/register.py show F41.9`).*

### F41.10

**Work:** The delta-review packet: engine-derived facts (prior finding ids and status, base and reviewed revision, the engine-computed diff, files changed), qualified-derived facts with provenance only where a qualified T5/F30 source supports them, and claims (the implementer's finding-to-fix map, claimed assumptions and intent) labelled as claims and never promoted to evidence

**Source (governing):** Serves `AEV-05.e`, `AEV-06.d`, `AEV-09.c`, `P01-40`; position A-07; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §14 (ledger CFI-57 to CFI-60); acceptance check 21 (CFI-91)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-07 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** No engine-derived "assumptions touched" field unless assumptions are structured plan or interface records (CFI-59). Harness-native reviewer continuation stays optional and F24-qualified (CFI-60)

*Later notes: `notes.d/F41.10/`, oldest first (`python tools/register.py show F41.10`).*

### F41.11

**Work:** The nit/observation fast path: the canonical severity vocabulary, with project `nit` presentation-only and an operator-pinned mapping to canonical `observation` that never remaps blocker, major or minor downward; after a CLEAR, eligible observation corrections get one cheap delta review over the full engine-computed delta; any blocker, major or minor finding, an unexpected behavioural change or a further cycle returns the work to the normal review path

**Source (governing):** Serves `AEV-01.c`, `AEV-01.g`, `AEW-FR-06.c`; contributes to `AEV-09.c` (owned by other rows); position A-07; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §15, §21 (ledger CFI-61 to CFI-63, CFI-97); acceptance check 22 (CFI-92)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-07 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Bounded to one post-CLEAR correction cycle; no evidence carry-forward shortcut (CFI-63). The product rule is deliberately stricter than this repository's AGENTS.md process (PR #181, no re-review after nits); which way the repository goes when this ships is the operator's decision, Q15

*Later notes: `notes.d/F41.11/`, oldest first (`python tools/register.py show F41.11`).*

### F41.12

**Work:** Plan underspecification signals (F14): no plan-length score; structured `mechanisms[]` fields filled or `n/a: reason` (an advisory author claim review may challenge); review finding a material schema, registry key, reason code, error class, authority owner or mechanism invented during implementation and absent from the accepted plan; a worker's `design_decision_required`

**Source (governing):** Serves `EW-U04.a`, `AEW-FR-03.b`; position A-04; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §5.1, §16 (ledger CFI-24, CFI-64, CFI-65); acceptance check 23 (CFI-93)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-04 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Field-log entry #17

*Later notes: `notes.d/F41.12/`, oldest first (`python tools/register.py show F41.12`).*

### F42.3

**Work:** Structured role-context and skill feedback: bounded feedback from each role, under the existing Observability and Feedback design, capturing the role, the task, the pack and skill versions, missing, wrong or noisy information, and rule candidates when applicable. No feedback is a valid answer. Feedback is advisory and never directly alters governed packs, skills or operator rules, and pack and skill versions stay stable within a review round

**Source (governing):** contributes to `AEW-FR-20.a` (owned by other rows); position A-10; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: Designer ruling, 2026-10-12, F1 (approved with amendment)

**Belongs to or gated by:** **Internal alpha.** With F21's L-profile slice. Restored from HOLD-10 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** A rule candidate becomes binding only through F50's operator-rule activation, never from feedback directly. Version stability holds because skills are hash-pinned on the invocation (F26, the subset of F13's registry). The same ruling's F2 keeps any threshold for installing a skill after a few uses as pilot practice, not a frozen product acceptance rule; future qualification weighs behavioural outcomes, recurring defects and cost

*Later notes: `notes.d/F42.3/`, oldest first (`python tools/register.py show F42.3`).*

### F43

**Work:** The attention spine, three ordered slices; S1 and S2 together absorb every duplicate derivation of next actions, as consumers or producers where appropriate. **S1 (AX-05):** `ActionProjection` is the single derivation of next actions: `resume`'s next actions and the dashboard's attention and health derivation converge on it. **S2 (AX-04):** typed outbox kinds for every consequential control fact (anomalies, stage intents, steering, dispositions, unseen coordination), and the consumers read them instead of re-deriving: the operator notifier's condition derivation, the steering loop's consumption of decisions and the wake interpretation of invocation status (the notifier stays the operator's delivery channel with no semantic "what changed" of its own). **S3 (AX-03):** Lead-actionable facts reach the Lead's one wake list (A-58, CLA-02) as reasons with no run, delivered by a wake and by the wait; one decision-keyed list

**Source (governing):** contributes to `PC-FR-02` (owned by other rows); position A-10; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.3, §3.13 (ledger AIR-16 to AIR-20, AIR-61); the architecture audit of 2026-10-11, AX-03 to AX-05; ADR-0012 D2, D5

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-10 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** v0.5 §11.1's "D5/F9 coordination lane" and the F9 lane of MIC-09 are S3's lane, not separate mechanisms. AX-08 (E58), AX-13 (E60) and E64's events fall out of S2 and S3. The new kinds need an ADR-0012 amendment

*Later notes: `notes.d/F43/`, oldest first (`python tools/register.py show F43`).*

### F44

**Work:** The consequential-fact owner registry: one row per semantic control fact or evidence kind that may influence dispatch, `ActionProjection`, a gate, progression, evidence admissibility, publication, Lead or operator attention, or reviewer, verifier or model context; each row records the fact, owner, producers, authoritative or advisory, the A3 classification reference (never restated), outbox consequences, the Lead or operator projection, consuming packs, the staleness or freshness rule, the data and redaction class and the schema version; it covers the top-level control keys and a declared unit-key inventory; CI and static checks fail on a fact with no complete row. Slices filed by the hold match: E69

**Source (governing):** Serves `PC-FR-02`, `PC-FR-06`; contributes to `OI-FR-05` (owned by other rows); position A-10; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.6, §3.13, §3.18 (ledger AIR-20, AIR-25 to AIR-28, AIR-54, AIR-55, AIR-74); the architecture audit of 2026-10-11, §8(b)

**Belongs to or gated by:** **Internal alpha.** Restored first of HOLD-10's rows. Restored from HOLD-10 by the hold match (operator, 2026-11-06); its matched scope is its note of that day. Its slices: E69, each filed by a note of that day

**Notes:** The intended failure: a consequential control fact was added, but nobody declared how the rest of AEW learns about it (the class of AX-04, AX-05 and AX-13). It also names the predicate and owner behind each liveness reason (E69) and each freshness or staleness predicate. The precedent is the Ticket field registry and its test. The second layer of composition enforcement (AIR-74)

*Later notes: `notes.d/F44/`, oldest first (`python tools/register.py show F44`).*

### F45

**Work:** Base-drift integration validation (AX-01): at prepare and rebuild the engine computes the drift between the Ticket's base and the integration base from Git and records its changed paths and their overlap with the Ticket's; the validation obligation consumes the recorded overlap under a legality-affecting key, `gates.post_integration.base_drift_overlap`; the integration verifier's pack gains an engine-derived section, the work integrated since this Ticket's base. The obligation's existing binding is the invalidation mechanism. Path and diff overlap alone triggers the obligation; intervening Ticket ids are best effort, and failing to recover one never suppresses detection

**Source (governing):** Serves `AEW-INV-INTEGRATE-001`, `AEW-FR-07.d`; position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.1 (ledger AIR-09 to AIR-13); the architecture audit of 2026-10-11, AX-01

**Belongs to or gated by:** **Internal alpha.** Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Migration (AIR-12): an absent key stays absent, so existing projects are byte-identical on upgrade; `aew init` writes the governing value; a project activated under F41 may not leave it absent or disabled, F41's activation gate verifies it, and migrating to F41 needs its explicit adoption. An overlap only escalates the validation mode, never relaxes it. Ticket ids join robustly once E59 (AX-12's trailers) lands

*Later notes: `notes.d/F45/`, oldest first (`python tools/register.py show F45`).*

### F47.6

**Work:** The discovery layer: mechanisms that find a whole class of problem without being pointed at it, over the vertical UAT. A static-text scan of what AEW tells the Lead and the operator (ids, commands, secrets, environment, unstructured refusals); directed exploration of the product's states along the `next` spine with a bounded number of deviations (fault, fuzz and operator-plane edges), in a dedicated environment whose installed `aew` is the commit under test, with rules for next actions, hints and remedies that must work as given, progress, cycles, agreement between surfaces, terminal traps, silence, readiness, evidence and blocking; then structured refusals, owners and a pinned error-code registry. Its acceptance is the 2026-10-11 operator acceptance session: each of its findings flagged at the pre-fix base by a specific witness.

**Source (governing):** Serves `OI-FR-05`; position A-02; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: the operator's standing rule of 2026-10-12 (build mechanisms that find a whole class, never "fix this one, handle the next later") and approval of the concept; the Lead's discovery-layer specification v3.4 (independently reviewed CLEAR, parked; not in the repository)

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-02 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** What it cannot see offline (a rejected provider key, a command a model invents) belongs to live preflight and a real-model variant. Its growth directions are the Lead's notes, outside the repository.

*Later notes: `notes.d/F47.6/`, oldest first (`python tools/register.py show F47.6`).*

### F48

**Work:** The Windows containment backend for the Lead and the workers, so Windows can qualify. **B5q,** measurement first: the Lead's harness completing a real turn under a Low-integrity token with a writable Low workspace, its MCP server reaching a Low-labelled broker pipe; whether the endpoint's console is reachable from Low (if B5q cannot show it unreachable, Windows keeps per-action console challenges after B5, F47.3); Lead and worker cross-access at Low; an AppContainer worker against a Low Lead, memory reads both ways; whether a Low process can read Credential Manager or DPAPI secrets; that a Low process cannot send input to the Medium console; and that it cannot write or delete the PIN store. **B5a,** the withheld set, the paths no run may read: the operator's secret directories, the harness login, `.aew/withheld/`, the endpoint's directory, the PIN store and its reset journal, each with its ancestors at Medium and never under a Low-labelled tree. "Exhaustive" is the engine-owned, versioned set, plus the policy's `hide`, plus an enumerated list of known credential stores, with a discovery check that finds candidate files rather than trusting the list. AEW applies NO_READ_UP with the original descriptors recorded, verifies it in doctor and preflight, and can restore it (`aew containment restore`); a per-path self-test attempts a read, a write and a delete; a missing label is detected and fails closed; `masked` equals the set; the label's `host` field lands here. **B5,** the Mandatory Integrity Control backend for workers and the Lead (the Lead's working tree writable, `.aew/` at Medium) on B5a's set, plus the required isolation between runs and of authority: AppContainer workers, or per-run restricting SIDs or write-restricted tokens, chosen from B5q's evidence. Sharing one Low level is not enough: the backend must keep a run from writing the operator's checkout and from reading another run's bridge key, the Lead's broker key or another run's private harness state (provider credentials included), at the governed reviewer and verifier boundary and the worker-to-Lead boundary, each proved by a self-test from a sibling run. It may split, with **B5b** as the isolation backend. **C7** (F47.4) selects native or WSL-hosted per installation or project.

**Source (governing):** Serves `AEW-FR-31.j`, `HEB-01.g`, `HEB-03.g`, `HEB-03.l`, `HEB-03.m`, `HEB-10.b`; position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: the designer's Windows containment decisions of 2026-10-11 and 2026-10-12 (relayed by the operator); ADR-0009 (labels); the Windows containment research of 2026-10-09 (not in the repository; a sanitized copy is owed through the ingestion gate)

**Belongs to or gated by:** **Internal alpha.** Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Decided (designer, 2026-10-11): ADR-0009 gains `filesystem: os_integrity_label` with `mechanism: mandatory_integrity_control`, and that MIC-only label states `runs_isolated_from_each_other: false`; `masked` is an exhaustive read-deny, proven per path; confirmers count as capable on Windows when the withheld set's requirements are met (every withheld path read-denied and verified), and the vertical path's plan further requires B5's isolated backend before a Windows label claims it; the Low-integrity Lead is qualified now, by probe, as the native containment floor; native MIC and WSL-hosted bubblewrap are both supported; AEW applies, verifies and restores the NO_READ_UP labels itself, with the operator's consent. Decided (designer, 2026-10-12): isolation between runs and of authority is required, and a truthful "not independent" label is not enough at the governed reviewer and verifier or the worker-to-Lead boundaries, which lifts the earlier deferral of AppContainer for Windows; the backend is chosen per project or profile, not per run; once a platform is qualified (its Lead contained and its self-tests passing), the operator endpoint drops `dev` there and records a non-dev guarantee, on Windows at the end of B5, or of B5b if it splits. Stores not held in files (Credential Manager, DPAPI) are a same-user store, not a boundary between runs: B5q determines whether the chosen backend blocks them, and if neither option does, the designer rules before B5b is declared qualifying. The isolated backend gets its own label value and mechanism, stating only what its self-tests prove; that wording, and the confirmation of B5a's definition of "exhaustive", are owed to the designer ([decisions due](decisions-due.md)). Until then Windows keeps today's `workdir_separation_only` label.

*Later notes: `notes.d/F48/`, oldest first (`python tools/register.py show F48`).*

### F49

**Work:** Scoped fix briefs, as a product feature. Every review finding names its class (the guarantee or invariant broken) as well as its site, and the known site is an example, not the task. A fix brief carries a **floor**: a sweep of that class over candidate sites the engine enumerates deterministically (from the structural map or symbol references), reported as a table that covers every site, broken or not and why, which the reviewer verifies; and a **ceiling**: the allowed files or areas, explicit non-goals (such as "the real fix is another Ticket") and an expected footprint, with anything outside it written up as a proposed follow-up. The reviewer diffs the fix commit on its own first ("what else did this change?"). A repeat-class detector flags a finding whose class was found and fixed before, so the next fix sweeps the class rather than the instance. The finding schema gains the class, its instances and the sweep scope; the fix attempt's launch contract carries the sweep obligation and its structured result; the fix lands as a property test of the invariant where it can.

**Source (governing):** Serves `AEV-04.g`, `AEW-FR-05.c`; contributes to `AEV-03.a`, `AEV-09.c` (owned by other rows); position A-07; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: the operator's rule of 2026-10-12 (fix the class, never one instance per round); the Lead's process observations of 2026-10-10: fixes reintroducing one instance of a finding class per review round, and the opposite failure, a bounded fix that over-reached

**Belongs to or gated by:** **Unscheduled.** Restored from HOLD-07 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Relates to F22.3 (candidate sites from the project-understanding indexes), F9 (a worker's scope request to the Lead, with a publish gate on admitted scope as the backstop while messaging is off), and F47.6 (class discovery in the product). Size limits stay soft for weaker models: a warning above the footprint, a scope request above a multiple of it.

*Later notes: `notes.d/F49/`, oldest first (`python tools/register.py show F49`).*

### STG-05

**Work:** Agent containment, built in slices (CS-1 to CS-4; CS-5 was cut with the WIS issuer, operator, 2026-10-24, design workspace `f206099`): the store's path and the control lock kept out of agents' reach, the store's modes, the masks (`/run`, sockets, display credentials, the terminal), the network namespace (CS-3, F28's network containment), and the launch self-test's rows, failing closed

**Source (governing):** the designer's STG-05 hand-offs and rulings (D-CS1-1 to D-CS1-13, and the amended D-CS1-10 and D-CS1-11); ADR-0009 and its amendments from 2026-10-21

**Belongs to or gated by:** **Stage.** STG-05, in the slice order the designer set: CS-1 (#230 and #231 merged; the CB-08 group follow-up closed when the operator cut the WIS issuer, 2026-10-24, and the store is owner-only again, #256), CS-2 (#244 merged), CS-3 (CS-3a, #246, and CS-3b, #257, merged), and CS-4 (#283, `da547f9a`, merged 2026-10-29)

**Notes:** One row per build stage, and each slice notes on it (designer, D-CS1-12, 2026-10-23). CS-1's notes moved here from the closed F2 row.

*Later notes: `notes.d/STG-05/`, oldest first (`python tools/register.py show STG-05`).*

### STG-12

**Work:** As-built reconciliation: a generated, CI-checked reference of what the code is (`docs/reference/`), from the code's own owners, so that a design-side trace can pair it with the requirements

**Source (governing):** the documentation recovery plan v0.3 (adopted 2026-10-23); the designer's S12-2 hand-off and its two addenda

**Belongs to or gated by:** **Stage.** STG-12; S12-2 builds the reference in pull requests one after another

**Notes:** No requirement ids or text in the repository: the trace is the design side's.

*Later notes: `notes.d/STG-12/`, oldest first (`python tools/register.py show STG-12`).*

### STG-13

**Work:** V-01's oracle rebuilt: the frozen vertical instrument re-derived as V-01's oracle and retired in the same PR (exempted by the operator)

**Source (governing):** the vertical-UAT ruling of 2026-10-23; the operator's decisions of 2026-10-24 (V-01's first row; the oracle rebuild's exemption); the register rebaseline (design workspace, `b598fdc`)

**Belongs to or gated by:** **Stage.** STG-13; V-01's first row. The rebuild merged as #306 (`efc98baa`); the Linux lane measures again from #307

**Notes:** One row per build stage, and each slice notes on it (designer, D-CS1-12, 2026-10-23).

*Later notes: `notes.d/STG-13/`, oldest first (`python tools/register.py show STG-13`).*

### STG-14

**Work:** I-6, the resource, model and host policy: the first of the wire increments V-01 needs, with O-01 0.8 (42 actions) as the selected command wire

**Source (governing):** A-39, I-6 at revision 3 (adopted by the operator on 2026-10-25, design workspace `43e14c0`)

**Belongs to or gated by:** **Stage.** STG-14; item 15 of the Now list (§1). A contract, not an activation: its protected rows stay held until G3 is established. CS-4 has merged (#283, `da547f9a`), and G3 was established on a Linux host by the operator's root session, 2026-11-10. Placed after the near-finish push (the operator, 2026-11-11: "yes we DO needc to do teh api and command update so teh dashboard and aew mainline can get back fully insync and compliant"). It takes over the STG-02 producer until its O-01 route lands (E356)

**Notes:** One row per build stage, and each slice notes on it (designer, D-CS1-12, 2026-10-23).

*Later notes: `notes.d/STG-14/`, oldest first (`python tools/register.py show STG-14`).*

### STG-15

**Work:** The capability register: CAP-1 (ripgrep), then the rest of the base bundle; MCP servers later, imported from SPT

**Source (governing):** A-38, the capability register position (revision 2.1, adopted by the operator on 2026-10-24; design workspace, `7fde841`); the operator's decision of 2026-10-24 (AEW brings its own base tools); the register rebaseline (design workspace, `b598fdc`)

**Belongs to or gated by:** **Stage.** STG-15; CAP-1 first, then the rest of the base bundle

**Notes:** One row per build stage, and each slice notes on it (designer, D-CS1-12, 2026-10-23).

*Later notes: `notes.d/STG-15/`, oldest first (`python tools/register.py show STG-15`).*

### STG-26

**Work:** The host assessor (A-51, AP5): the installed, hash-pinned, independently reviewed suite that runs on a host from the actual identities and records whether its deployed profile meets each adopted row (`AP5-01`, `AP5-R01`). Until a profile has its qualified record, every profile is unmet (`AP5-R02`), so `APPROVE_INTEGRATION` (W09, V01-01 step 7) and `DELEGATE_NEW_WORKER` (step 6, which also waits for the resource-ceilings row) stay held. None is built: the repository holds no assessor, only the `HOST_ASSESSOR` value in the vendored D-01 read schema. Done when a Linux host's deployed profile has a qualified assessment, and V-01's strict cases that reach steps 6 and 7 run on it

**Source (governing):** A-51, the AP5 position (`AP5-01`, `AP5-R01`, `AP5-R02`); the operator's decision of 2026-11-30 (design workspace record `2026-11-30-operator-build-the-host-assessor.md`, `91522c4`): "oh yeah build it this is basically a preflight. doctor is staticvc this would actively go out and test if aew can work in the enviroment yup makes sense"

**Belongs to or gated by:** **Stage.** STG-26; V-01's strict cases that reach V01-01 steps 6 and 7 wait for it, and are not excused (the operator, 2026-11-30). Its own design session comes after the designer's V-01 wire design (the Lead's reading: as a new system, it starts under the limit on half-built work, §1)

**Notes:** Filed by the register PR of 2026-11-30. One row per build stage, and each slice notes on it (designer, D-CS1-12, 2026-10-23). The operator's framing for the design, as the record words it (not a quote): an active preflight that goes out and tests whether AEW can work in the environment, beside `aew doctor`'s static checks. E308 records assessments and does not qualify a host

*Later notes: `notes.d/STG-26/`, oldest first (`python tools/register.py show STG-26`).*

### HOLD-04

**Work:** The register rows held on the adopted position A-04, the engineering workflow: 1 row still held after the hold match of 2026-11-06, with its old title and source in Notes

**Source (governing):** the adopted position A-04; the register rebaseline (design workspace, `b598fdc`), section 5

**Belongs to or gated by:** **After the trace.** The group leaves the hold only as the preamble's *Keeping it current* says

**Notes:** Members, each as the register held it at `b879f6bd` (its full row is there; the design documents it cites stay as inputs, not authority):
- **V3**, Whether review-type work should default to a plan-bound reviewer (source: the run: the Lead accepted all three plans with `--assurance none`; review and verification of the deep ticket were staffed by hand); note: with F14
- The other members left the hold on 2026-11-06 (the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)): restored: F14, F14.1, F41.12, O3; merged as notes: U3 into E160; dropped: F34

*Later notes: `notes.d/HOLD-04/`, oldest first (`python tools/register.py show HOLD-04`).*

### HOLD-05

**Work:** The register rows held on the adopted position A-05, authority, delegation and classification: 1 row still held after the hold match of 2026-11-06, with its old title and source in Notes

**Source (governing):** the adopted position A-05; the register rebaseline (design workspace, `b598fdc`), section 5

**Belongs to or gated by:** **After the trace.** The group leaves the hold only as the preamble's *Keeping it current* says

**Notes:** Members, each as the register held it at `b879f6bd` (its full row is there; the design documents it cites stay as inputs, not authority):
- **Q4**, Fail-closed rules for `verify classify` and risk class (source: F6); note: with F6
- The other members left the hold on 2026-11-06 (the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)): restored: F6, F7; dropped: F50

*Later notes: `notes.d/HOLD-05/`, oldest first (`python tools/register.py show HOLD-05`).*

### HOLD-07

**Work:** The register rows held on the adopted position A-07, assurance and evidence: 1 row still held after the hold match of 2026-11-06, with its old title and source in Notes

**Source (governing):** the adopted position A-07; the register rebaseline (design workspace, `b598fdc`), section 5

**Belongs to or gated by:** **After the trace.** The group leaves the hold only as the preamble's *Keeping it current* says

**Notes:** Members, each as the register held it at `b879f6bd` (its full row is there; the design documents it cites stay as inputs, not authority):
- **U10**, A small correction to an accepted record needs a full replacement record (source: the Lead's debrief)
- The other members left the hold on 2026-11-06 (the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)): restored: F17, F41.9, F41.10, F41.11, F49; merged as notes: F41.13 into E154; dropped: E61, E63, E77

*Later notes: `notes.d/HOLD-07/`, oldest first (`python tools/register.py show HOLD-07`).*

### HOLD-09

**Work:** The register rows held on the adopted position A-09, coordination and integration: 1 row still held after the hold match of 2026-11-06, with its old title and source in Notes

**Source (governing):** the adopted position A-09; the register rebaseline (design workspace, `b598fdc`), section 5

**Belongs to or gated by:** **After the trace.** The group leaves the hold only as the preamble's *Keeping it current* says

**Notes:** Members, each as the register held it at `b879f6bd` (its full row is there; the design documents it cites stay as inputs, not authority):
- **Q14**, The remote integration target's scope (not before internal alpha, the operator decided on 2026-10-07, F23): when the provider's merge commit differs from the candidate, does `DONE` need a second post-integration verification on it or is verification on the candidate plus containment enough? Also undecided: the first provider, whether AEW ever merges through the provider's API with a precondition, and how the proposal's CI checks relate to AEW's verification (source: [remote integration target sketch](../design/proposals/remote-integration-target-sketch-2026-10-04.md) §5 and "Not decided here" (ledger RIT-05, RIT-07); M4-D must not foreclose it (RIT-06). **Deferred (operator, 2026-10-07, [F23 decision](../design/decisions-2026-10-07-f23-internal-alpha-threat-model.md)):** not an internal-alpha gate; reopened when remote PR or merge integration becomes a product requirement); note: deferred by the operator, 2026-10-07
- The other members left the hold on 2026-11-06 (the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)): restored: E56, E58, F9, F9.1, F9.2, F33, F41.4, F45; merged as notes: E60 into E175, E78 into E174, F41.2 into E160, F41.14 into E101; dropped: E55, E57, E59, E64, F41, F41.1, F41.3, F41.5, F41.6

*Later notes: `notes.d/HOLD-09/`, oldest first (`python tools/register.py show HOLD-09`).*

### HOLD-19

**Work:** The register rows held on the adopted position A-19, operator intent: 1 row still held (F46), after the hold match of 2026-11-06 left 2 (F46 and F46.4) and F46.4 left on 2026-11-11; the Notes list the members as the register held them, each with its old title and source

**Source (governing):** the adopted position A-19; the register rebaseline (design workspace, `b598fdc`), section 5

**Belongs to or gated by:** **After the trace.** The group leaves the hold only as the preamble's *Keeping it current* says

**Notes:** Members, each as the register held it at `b879f6bd` (its full row is there; the design documents it cites stay as inputs, not authority):
- **F46**, The Operator Settings Surface: every operator-editable setting (marked by an explicit schema or registry annotation) has a dashboard editor showing its current value, description, valid values, classification, effective boundary, proposed value, validation result, diff and authority and effect; a generic schema renderer, custom editors where needed, and a completeness test proving every such setting has one (source: [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.16, §3.17, §6.1 to §6.3, §6.7 (ledger AIR-65 to AIR-73, AIR-78 to AIR-80, AIR-84); the operator's request of 2026-10-11); note: the operator wants it; CAPR-13's register editor is its first case
- **F46.4** (left the hold on 2026-11-11, retired into I-6 (STG-14): see the 2026-11-11 note), The web integration: the dashboard's configuration page on F46.1 to F46.3's accepted contracts and merged routes, with a compact, backend-supplied "What changes when I save?" explanation, and invocation pins, existing and future, accepted unchanged; the remaining configuration documents reuse the same workflow (source: the operator's approval of the F46 work breakdown and the aligned configuration page direction, with its authorized refinement (2026-10-11); F46)
- The other members left the hold on 2026-11-06 (the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)): merged as notes: F15.5 into STG-14, F46.2 into STG-14; closed as done: F46.1; dropped: F46.3

*Later notes: `notes.d/HOLD-19/`, oldest first (`python tools/register.py show HOLD-19`).*

## 3. Deferred by the M3 plan (out of M3 scope)

<!-- columns: # | Work | Source | Target and notes -->

(none, since the rebaseline)

## 4. Open questions awaiting a decision

<!-- columns: # | Question | Owner | Source -->

(none, since the rebaseline)

## 5. Dogfood findings left open (small)

<!-- columns: # | Finding | Source | Target and notes -->

### O2

**Finding:** The headless Lead's shell allow-list refused `git -C <dir>`, `git branch` and chained commands (`a; b`)

**Source:** M3 dogfood

**Target and notes:** **Unscheduled** (Lead UX). By design for the TUI, where the operator is asked. For headless use, consider a read-only allow-list that fits Lead investigation.

*Later notes: `notes.d/O2/`, oldest first (`python tools/register.py show O2`).*

### O3

**Finding:** A goal met by changing its own inputs: AEW integrated a wrong T4 change after the implementer edited the sample data the goal was stated against. Review and verification passed it.

**Source:** Serves `EW-U07.f`, `EW-U07.i`, `EW-U07.j`, `AEW-FR-13.a`; position A-04; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: `m3-dogfood-report.md` §6.2

**Target and notes:** **Internal alpha.** Restored from HOLD-04 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

*Later notes: `notes.d/O3/`, oldest first (`python tools/register.py show O3`).*

## 6. Engineering follow-ups (the M3 audits)

From `m3-audit-findings.md` and `m3-independent-audit-2026-09-29.md`, with the operator's and designer's dispositions of 2026-09-29. The findings fixed before the M3 review are recorded in those documents, not here.

<!-- columns: # | Work | Source | When | Notes -->

### E16

**Work:** Dashboard page-density and progressive-disclosure review

**Source:** Operator, 2026-10-03; `web/docs/design/plans/w03-journal.md`; [Work review](../../web/docs/reviews/page-density-2026-10-04.md), 2026-10-04; [cleanup plan](../../web/docs/design/plans/work-density-cleanup.md)

**When:** **Unscheduled** (the web developer's bounded passes): work checkpoint 1 merged (PR #52, 2026-10-04); further density work remains planned

**Notes:** Operator authorized incremental improvements, 2026-10-04. First checkpoint implements PD-04 child-results navigation/out-of-page labeling and small PD-01/02 content-first/disclosed metadata/copy ownership improvements. Independent review requested two phone focus/scroll corrections (F1/F2); corrections and exact-source evidence are in `web/docs/reviews/work-density-checkpoint-1-correction.md`. Operator reported reviewer approval, 2026-10-04; all CI passed and PR #52 merged at `4f0a710`. Original reviewer reports are preserved without manufacturing a new review artifact. PD-03 results setup and further detail organization remain separately planned; broader dashboard review Unscheduled, ownership pending. Preserve all features/contracts. Deferred from W03; no Engine records.

*Later notes: `notes.d/E16/`, oldest first (`python tools/register.py show E16`).*

### E3

**Work:** Watch CI for load-sensitive timing

**Source:** audit T2

**When:** **Unscheduled** (ongoing)

**Notes:** The step-3 case was a real race (M3-D11, fixed), and so was a run reported `lost` while it ended, on `main` after PR #7 (fixed: ADR-0009 amendment 2026-10-01, the heartbeat continues while a run ends). The launch acknowledgement wait (`AEW_LAUNCH_ACK_S`, 90 s) has timed out once, under two concurrent suites. `test_a_run_that_takes_long_to_end_is_not_reported_lost` failed once under coverage on 16 workers (M4-A, 2026-10-03): its 2 s stale window left 1 s over the 1 s beat; widened to 4 s, with the wait at 8 s. A run reported `lost` while it started (Windows, PR #132, 2026-10-09) was a real race too: its first record came before its first heartbeat (fixed: ADR-0009 amendment 2026-10-09). A single-run `aew harness wait` that returned a run still `running` (four CI failures in three adversarial tests, 2026-10-06 to 10-08, Linux and Windows) was a regression from wait-any (M4-D6, PR #79): its control lane, meant for `--any`, ended a single-run wait before the supervisor had written the run's end (fixed 2026-10-09: the control lane is `--any`'s only). A supervisor wedged while starting kept its heartbeat fresh with no limit, so a single-run wait read `starting` until its own timeout (noted by the independent review of PR #147, not seen in CI). The start now has a deadline, by default the sandbox self-test's and the harness adapter's own launch bounds plus 60 s (620 s for OpenCode at its defaults; `AEW_RUN_START_S` overrides it), so a wedged start reads `lost` within the deadline plus 10 s and never becomes `running` (ADR-0009 amendment 2026-10-09, a run's start has a deadline). A failed harness test now reports and keeps its runs' record and logs (testing strategy §3, 2026-10-09), so the next such failure names a stall (`lost`) or a crash. `test_a_waiter_parses_no_control_state_between_commits` (OBX-38) failed on a loaded Windows host, alone at `main` and once under 8 workers in PR #149's review (2026-10-09): its 4 s wait closed before the Ticket's commits landed, so only the initial read was counted. Fixed test-side: the commits land after the waiter's initial read, the test waits until the waiter has parsed the last of them, then ends the wait through a run's record; it counts parses against the commits' revisions, with no time window. Raise or restructure test-side timing, never the product's.

*Later notes: `notes.d/E3/`, oldest first (`python tools/register.py show E3`).*

### E4

**Work:** A scheduled live smoke run against the pinned OpenCode

**Source:** audit T4

**When:** **Unscheduled** (the operator's choice)

**Notes:** Launch-time capability probes already fail closed on drift within V2.

*Later notes: `notes.d/E4/`, oldest first (`python tools/register.py show E4`).*

### E6

**Work:** Let `whoami` through a run's bridge while a long `check.run` holds it

**Source:** audit A3

**When:** **On measured need**

**Notes:** Serializing a run's requests is conservative and correct.

*Later notes: `notes.d/E6/`, oldest first (`python tools/register.py show E6`).*

### E14

**Work:** CLI fixed cost: import `jsonschema` lazily, so commands that validate nothing do not pay for it

**Source:** a follow-up recorded during M3; `m3-performance.md` (the libyaml half is done there, P1)

**When:** **On measured need**

**Notes:** The bare CLI floor (`aew --version`) is 0.10 s on the M3 machine.

*Later notes: `notes.d/E14/`, oldest first (`python tools/register.py show E14`).*

### E18

**Work:** Two consumers of the built transaction outbox (ADR-0012 D8): the dashboard event endpoint (F20.7, which has no row of its own: `GET /api/v1/events?since=R` as a bounded long poll on the revision cursor, waking on `local/wake`, its reply naming which revisions changed which kinds and ids; built only once A-44's S11 is adopted, on the 0.1.x contract), and knowledge capture (F21's capture, E254). The outbox, wait-any and the `queue.*` kinds are built (#53, #60, #79, #65)

**Source:** [ADR-0012](adr/0012-transaction-outbox.md) (accepted 2026-10-04; ledger OBX); architecture review G11, K2; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05) D-AR3

**When:** **Unscheduled** (M4-D)

**Notes:** The transition log is the outbox: typed events derived in the store (so direct `Session.commit` sites are covered), `aew history log --since R` with the revision as the cursor, an advisory wake file, a 4,096-revision window sealed into 256-transition segments and never discarded, a hash chain. It meets the lead developer's review: an oversized transaction's full event list goes to an immutable staged sidecar that `last_transition` names and hashes. Ships with M4-D's schema decision (D10). **Status (2026-10-05):** partly built. Slice D1 (PR #53): typed events, the overflow sidecar, `aew history log` and its reader, the wake file, the hash chain. Slice D2 (PR #60): sealing into segments and `aew history compact`, doctor's window check, readers that resolve sealed segments, oracle rules 27 and 28, the git-cost measurement, and the fixes from the independent review of D1. The consumers (E1's wait-any, the dashboard endpoint, capture, the scheduler) and the `queue.*` kinds remain

*Later notes: `notes.d/E18/`, oldest first (`python tools/register.py show E18`).*

### E19

**Work:** A machine-readable amendment index beside `spec-pin.yaml` (each amendment, the sections it replaces, adoption date, a test that citing texts cite the amendment); after M4 a consolidated WC/KC re-freeze that also retires documents the ADRs absorbed

**Source:** architecture review G6, §9; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05) D-AR7; [spec amendment index design v0.2](../design/proposals/spec-amendment-index-design-v0.2.md) (design frozen, proposed; ledger SAI)

**When:** **Unscheduled** (the index); the re-freeze after M4-E and before internal alpha

**Notes:** The design (its [T7 index](../archive/reviews/architecture-review-2026-10-04/t7-amendment-index.md) and the [citation test run](../archive/reviews/architecture-review-2026-10-04/t7-citation-test-results.md) are archived: the index touches a third of all contract citations; the naive rule is noise, the refined topic rule found exactly one real defect, the acceptance guide's AT-9 row, closed as E38): `docs/spec-amendments.yaml` resolves the effective WC/KC section (frozen base plus adopted overlays; `design_frozen` never counts), unversioned citations mean the effective section, structural tests in `test_spec_amendments.py`. Its first slice also writes the missing Ticket-revision contract amendment (F4). **Designer (2026-10-05):** the re-freeze also consolidates WC §15.6 with the governing typed Lead surface v0.2 (MCP as the first normal transport; the CLI as parity, recovery and conformance). ARV-03, retiring the documents the ADRs absorbed at the re-freeze, is this row's (operator, 2026-10-05). **The index part is done (PR #73):** [`spec-amendments.yaml`](../spec-amendments.yaml) indexes three adopted overlays (the Class 0 amendment and its §9, replacing WC §7.4's Class 0 bullet and example, WC §7.5's Class 0 path and KC §26's parent-risk case; the typed Lead surface v0.2, extending WC §15.6), the effective sections and the Ticket-revision debt, and `test_spec_amendments.py` checks it structurally and that every citation names a real frozen section (SAI-14: no topic heuristic). **The Ticket-revision contract amendment is adopted (E19-B v0.4, operator, 2026-10-06, [amendment](../design/workflow-contract-amendment-ticket-revisions-2026-10-06.md)):** a fourth overlay extending WC §7, §8 and invariant 7 and KC §12, so the index's pending debt is empty. The row stays open for the re-freeze, which also replaces an external example project's name in the frozen texts with neutral wording (operator, 2026-10-06). **Editorial lines for the re-freeze ([agent-effectiveness adoption](../design/decisions-2026-10-09-agent-effectiveness-adoption.md), 2026-10-09; synthesis §7, AES-14; record §15, AEA-41 to AEA-43):** the KC §15.4 locations delivered as labelled locators; independent review excludes the implementer's working state; a role's handoff note is a bounded claim for its successor; and the designer's F4 ruling that moving a committed Ticket to another parent needs a replacement, while KC §9.4 promotion is a distinct operation

*Later notes: `notes.d/E19/`, oldest first (`python tools/register.py show E19`).*

### E22

**Work:** A `doctor` check that the supervisor heartbeat's staleness limit exceeds the measured re-parse on this host

**Source:** architecture review I9; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05)

**When:** **On measured need**: after large-host re-parse bounds are measured

**Notes:** |

*Later notes: `notes.d/E22/`, oldest first (`python tools/register.py show E22`).*

### E23

**Work:** Measure Windows coverage too and combine it with Linux, in the nightly `reference` run, not the merge gate

**Source:** architecture review I10; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05); [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P5.2, §5

**When:** **Unscheduled** (decided: the nightly, by the operator, CI redesign P5.2, 2026-10-06); to build

**Notes:** Job objects, console and file-replace retries are outside the number today. The merge gate would roughly double the Windows lanes and time out integration (measured on PR #69, closed); a shard has no room for it. A temporary placement for today's cost, revisited after P3 (E42)

*Later notes: `notes.d/E23/`, oldest first (`python tools/register.py show E23`).*

### E24

**Work:** Typed record models generated from the JSON schemas at build time, or checked `TypedDict`s

**Source:** architecture review §4.1; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05) 5.3

**When:** **Unscheduled**

**Notes:** No runtime dependency

*Later notes: `notes.d/E24/`, oldest first (`python tools/register.py show E24`).*

### E25

**Work:** A real Rocky 8 CI and live lane (self-hosted, real 4.18 kernel) for the containment lane and the live smoke run

**Source:** architecture review §4.1; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05) 5.5

**When:** **Unscheduled** (depends on available infrastructure)

**Notes:** Run by hand on the operator's VM today

*Later notes: `notes.d/E25/`, oldest first (`python tools/register.py show E25`).*

### E27

**Work:** OpenTelemetry-shaped local spans for commands and runs

**Source:** architecture review §4.1; [architecture review response](../design/architecture-review-response-2026-10-04.md) (accepted 2026-10-05) 5.8

**When:** **Unscheduled** (probe): only with a concrete consumer and an air-gap-safe retention plan

**Notes:** |

*Later notes: `notes.d/E27/`, oldest first (`python tools/register.py show E27`).*

### E31

**Work:** An in-process `Engine` test driver for the non-CLI parts of the dispatch and integration flows, so those lanes stop paying a process per step

**Source:** independent reviews of dispatch legality (note 6) and of integration and publication (note 10), 2026-10-03

**When:** **Unscheduled** (efficiency)

**Notes:** One driver serves both; the dispatch set took 5 minutes and the integration set 7 on Windows. The CLI conformance tests stay as they are

*Later notes: `notes.d/E31/`, oldest first (`python tools/register.py show E31`).*

### E33

**Work:** Consider credentials written as UTF-16 (transcripts on Windows) in the end-of-run credential scan

**Source:** independent review of authority and custody, note 5, 2026-10-03

**When:** **Unscheduled**, in the small-fixes lane, placed by the operator's 2026-12-06 Windows parity decisions (2026-12-06-operator-windows-parity-decisions.md), item 10

**Notes:** The streaming half is closed (§9, 2026-10-09); the scan matches the credential's ASCII bytes only

*Later notes: `notes.d/E33/`, oldest first (`python tools/register.py show E33`).*

### E35

**Work:** OpenCode support qualification and adapter seams: `codemode: false` on the Lead's AEW MCP server, with readiness checked through the broker (a missing server fails the Lead closed, never a session without AEW's control surface); `execute` and the desktop `browser` namespace denied explicitly in worker runs; a probe of whether `OPENCODE_DISABLE_PROJECT_CONFIG` also excludes `.opencode/` plugins and the remote `.well-known` layer; a "nothing else loaded" conformance scenario on the model-visible request; `tool_output` limits; `HarnessAdapter.capabilities()`, named `LaunchContract` fields (`skills`, `tools_allowed`, `native_sandbox`) and a native-sandbox label line

**Source:** [harness-native integration research v0.3](../research/harness-native-integration-research-v0.3.md) (ledger HNI)

**When:** **Now**: the worker-run parts; the Lead MCP parts land with F15's typed surface. Its probe is item 6 of the Now list; the rest is item 14

**Notes:** Codex qualification is F24; the capability registry is F13. ARV-05 (operator, 2026-10-05): whether the current OpenCode release still fits is this row's question. **M6a native edit/write decision (v0.9 §7, approved by the designer, D1 2026-10-10 (MCD-01, MCD-02); takes effect at M6; F40):** whether OpenCode's native `edit` and `write` can be hidden or denied in the worker's model-visible schema, not only refused when called, is first established in the worker profile here; shell writes are stopped by the read-only source, and the shell is kept; a cross-reference, not new scope

*Later notes: `notes.d/E35/`, oldest first (`python tools/register.py show E35`).*

### E39

**Work:** The requirements-ledger gate identifies a source's sections by document plus a hierarchical or explicit anchor instead of requiring every heading string in a document to be unique, so a repeated heading no longer forces an editorial rename

**Source:** Designer, 2026-10-05 (on the two heading disambiguations of the documentation consolidation, accepted as editorial)

**When:** **On measured need** (the next repeated heading in a source)

**Notes:** The gate is `tests/unit/test_requirements_ledger.py`; the ledger's `section:` field is the heading text today

*Later notes: `notes.d/E39/`, oldest first (`python tools/register.py show E39`).*

### E42

**Work:** CI redesign P3, shared setup: an in-process CLI driver for setup steps (isolated per invocation: the guards that fail a test leaking `AEW_*` variables or a changed working directory apply to every invocation, and it saves and restores cwd, environment, standard streams, logging, parser and module globals, thread locals and context variables, non-project caches, proven by its own tests) and snapshotted starting states (an immutable per-worker template from a declared, checked quiescent and relocatable state; each test an independent copy, worktrees repaired and paths rebound), each helper switched only after one semantic-equivalence oracle shows the same state both ways; then the expensive families migrated one at a time

**Source:** [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P3, §5 (ledger CRD-05 to CRD-09)

**When:** **Unscheduled**: after E43 and E44 (design §5, steps 4 and 5, then P3 as step 6)

**Notes:** The strategy rule it needs is amended in `testing-and-ci-strategy.md` §6 (2026-10-06). Expected 40 to 50% off the slow scenario files; it is what stops the suite's cost growing faster than the product. The integration lanes ran 21 to 26 of their 30 minutes, and `main`'s run for `389e32d` timed one out (30m45s, 2026-10-06)

*Later notes: `notes.d/E42/`, oldest first (`python tools/register.py show E42`).*

### E46

**Work:** Sweep the current fast-lane outliers (a 33.5 s randomized crash test, several 5 to 7 s surface-runner tests) and investigate the store crash slowdown (1 to 7 minutes before the outbox, over 60 after) as a performance regression, never by a bigger budget

**Source:** [cost-detection investigation](../research/ci-cost-detection-investigation-2026-10-06.md) §5.3; [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) §4 (ledger CCI-03, CRD-14)

**When:** **Unscheduled**, after E43, from its record

**Notes:** `CLAUDE.md`: a slower test is a regression to find, not a timeout to raise

*Later notes: `notes.d/E46/`, oldest first (`python tools/register.py show E46`).*

### E52

**Work:** Stop rebuilding a module-scoped fixture in every shard that runs one of its tests. The row's first part, finding why Windows serial tests became 1.75 to 1.9 times slower in the nightly `reference` run from 2026-10-05, is answered (Notes)

**Source:** [Testing and CI strategy](testing-and-ci-strategy.md) §8 and §12 (measured on the 2026-10-04 to 10-09 nightlies)

**When:** **Unscheduled**

**Notes:** First part answered (investigated 2026-10-09, A/B collected 2026-10-10): host variation plus code growth, not a dependency. The 10-04 baseline ran on an unusually fast runner (`westus3`): roughly 1.32 (that host) × 1.26 (code growth, also in the PR lanes) × 1.12 (variation between nightly hosts) ≈ 1.87. Against the PR runs at the same commits the nightly moved only within host variation (median per-test nightly/PR ratio 0.62 to 0.66 before, 0.66 to 0.82 after: about 1.14 on average, up to 1.3 on one night), nowhere near 1.87. The suspected `rpds-py` upgrade (2026.6.3 to 2026.9.1) is cleared: a CI A/B ran both versions on each of 3 Windows runners (run 38017570085) and measured a same-host ratio of 1.06 (95% CI 0.99 to 1.14; 1.04 adjusted for run order), inside one host's run-to-run spread of up to 12 %, while the hosts differed by up to 1.29 times. No pin. **From now on, compare Windows `reference` timings against the PR run at the same commit, or against the median of several nightlies, never against a single nightly.** A follow-up is merged: #157 removed the runtime `check_schema` of AEW's own schemas (about 220 ms per CLI call). The second part stays open: a module-scoped fixture is still rebuilt in every shard (testing strategy §12)

*Later notes: `notes.d/E52/`, oldest first (`python tools/register.py show E52`).*

### E53

**Work:** One affected-test selector for pull-request runs, widened to every changed `.py` file, with `main`'s push run and the nightly kept full and the selector plan's gates (shadow runs, mutations, the trip rate) kept (the operator's decision of 2026-10-24), built only if the operator decides to build it. The fast-tier experiment it replaces was retired by the test redesign of 2026-11-19

**Source:** [Testing and CI strategy](testing-and-ci-strategy.md) §3

**When:** **Unscheduled**. Later phases remain deferred. The fast-tier experiment ended before promotion.

**Notes:** Historical entry conditions in the retired fast-tier plan (v7 §9): Phase 1b, heavy-closure selection (Phase 1a enforced for four weeks with no confirmed miss, and PR runs whose only non-`fast` changes are heavy test modules or helpers saving at least 3 % of PR runner-minutes; then the v2 review's entry conditions V2-1, V2-2, V2-3, V2-5, V2-7 and V2-10), and Phase 2, the coverage map (the earlier phases in service with no miss, queue delay above 10 minutes, a refreshed marginal estimate of at least 8 %; entry condition V2-8). The original Phase 1a estimate was about 12.5 % of PR runner-minutes on the 27-PR sample (#117, #119, #120 and #145)

*Later notes: `notes.d/E53/`, oldest first (`python tools/register.py show E53`).*

### E54

**Work:** OpenCode 2.0.18's `steps` resets at each promoted input (`harness send`, F9 messages): the operator-adopted `max_steps` (a legality-classed key) bounds each delivered input, not the run. Options: accept for now (the run's deadline is run-wide and binds every run), or have the adapter enforce a run-wide count (count `session.step.started` and interrupt at `max_steps`) under its own plan

**Source:** F9-A MS0 probe, 2026-10-10 (`p2-steps-none` against `p2-steps-steer`; [evidence](adr/evidence/f9a-delivery-probe-2026-10-10/probe-results.md)); [ADR-0010](adr/0010-execution-profiles.md); [harness conformance](harness-conformance.md) §5; [ADR-0017](adr/0017-coordination-messages.md) D8, the step-limit residual (ledger CMG-31)

**When:** **On measured need**: the operator decided 2026-10-10 to accept the behaviour for now, with no cumulative hard step cap yet; revisit under ADR-0010

**Notes:** Not an F9 question: F9-A adds no new capability (`harness send` has restarted the counter since M3), only volume, which its caps bound weakly; U1 is observation-only, so it cannot host enforcement. AEW already treats a changed step limit as access-widening (the adapter's projection check refuses one), so the gap belongs to ADR-0010 and the harness. F9-A did not wait for the answer

*Later notes: `notes.d/E54/`, oldest first (`python tools/register.py show E54`).*

### E56

**Work:** Integration debt, audit AX-06 (P2): a `follow_up` disposition is not linked to the follow-up Ticket it promises (no back-link, and no anomaly when the follow-up is abandoned). Designer disposition: **pending / local-owner review**; registration does not adopt the audit's proposed repair

**Source:** contributes to `AEV-10.d` (owned by other rows); position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: The architecture audit of `main` at `1dd89d5` (2026-10-11), AX-06; [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.9 (ledger AIR-41)

**When:** **Internal alpha.** Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Evidence: `src/aew/engine/disposition_ops.py:445-483` (at `8f4dabb`). F44's unit-key inventory keeps such a fact from escaping the registry

*Later notes: `notes.d/E56/`, oldest first (`python tools/register.py show E56`).*

### E58

**Work:** Integration debt, audit AX-08 (P2): an ancestor plan's invalidation produces no event, no Lead decision and nothing for the worker. Designer disposition: **pending / local-owner review**

**Source:** Serves `CNI-01.c`; contributes to `EW-U09.h` (owned by other rows); position A-09; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: The architecture audit of `main` at `1dd89d5` (2026-10-11), AX-08; [decision record](../design/decisions-2026-10-11-architecture-integration.md) §3.9 (ledger AIR-41)

**When:** **Unscheduled.** Restored from HOLD-09 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Evidence: `src/aew/engine/evidence_ops.py:217-221` (at `8f4dabb`). Falls out of F43's typed kinds and lane

*Later notes: `notes.d/E58/`, oldest first (`python tools/register.py show E58`).*

### E71

**Work:** The M4 operator guide: a guide under `docs/guides/` for what M4 built, which today's guides (M1 to M3) do not cover: the typed Lead tools and `aew lead tool`; the operator endpoint, steering (Crawl/Walk/Run, the steering loop) and the operator notifier; concurrency and the integration queue (`defer`, `requeue`, `reorder`, the breaker); VALIDATE_ONLY and the custody worker; checks-mode validation (Linux only); `aew stage continue|abandon` and dispositions; `aew map`, raw-history search and F9 messaging; the containment labels per platform; usage (no `aew usage` command yet, and a price table needs a `policy.pricing` entry that `aew init` does not write); and a dashboard guide, of which there is none. It also corrects what is wrong today: `opencode.md`'s containment section still says every run is workdir separation only, stale for Linux; the dashboard's default port (4280) is undocumented; and Class 0 integration needs the CLI (`ticket_draft` cannot create a Class 0 Ticket, and `ticket_prepare` requires Ticket-level verification evidence), which no guide says

**Source:** The operator's request of 2026-10-11; `docs/guides/` (M1 to M3 only)

**When:** **V-01.** At M4-E's closeout, written after the operator's M4 UAT round (2026-10-11) so that it covers what confused the operator there. Owner: the lead developer

**Notes:** The guide row owns the `opencode.md` correction, so no other change fixes it first. F20 has no dashboard guide; this row writes it

*Later notes: `notes.d/E71/`, oldest first (`python tools/register.py show E71`).*

### E72

**Work:** The Windows integration shards run close to their bound: a fifth Windows integration shard, or a faster integration suite, so that a slow runner does not reach the session deadline. Each of the four shards has a job timeout of 34 minutes (the pre-G3a 30 plus the session deadline's clearance), and its pytest session deadline is 1800 s after the job starts (`--session-deadline 1800`)

**Source:** `main`'s push runs: the job wall times from the Actions API, and the per-shard pytest session times from each run's `cost-record` artifact (`platforms.win32.shards[].session_wall_s`); `.github/workflows/ci.yml` (`lanes`, the `windows-latest` integration entries, the 34-minute timeout and the 1800 s session deadline)

**When:** **Unscheduled**: waits for the operator's decision (decisions-due). Owner: CI capacity. The Lead recommends a fifth shard

**Notes:** Confirmed by the review of #223 from the Actions API and `ci.yml`: the Windows integration jobs took 17.0 to 26.6 minutes across runs 38271888021 (`938772c`), 38261462556 (`e69313b`), 38285596692 (`2129ac1`) and 38291227264 (`977d685`), against a 34-minute job timeout and an 1800 s session deadline. Per-shard pytest session times, from the `cost-record` artifacts (copied here because the artifacts expire after 7 days), in minutes: 17.1 to 25.3 on `938772c`, 20.9 to 25.5 on `e69313b`, 16.5 to 26.0 on `2129ac1` and 18.7 to 25.8 on `977d685`. A fifth shard adds one job per full run under the 40-job cap, so it falls under the operator's CI-capacity decisions. A faster suite is the other route ("a slower test is a regression to find, not a timeout to raise")

*Later notes: `notes.d/E72/`, oldest first (`python tools/register.py show E72`).*

### E74

**Work:** G2's code-registry scan resolves a module constant's name only where a code is passed as a call argument, so a code written through a constant anywhere else is invisible to it. `code_write_sites` in `tests/unit/test_discovery_registry.py` (at `977d685`) resolves names only for the arguments of callables that take a code (lines 65 to 76). A dict literal's `"code"` value, a `code=` keyword elsewhere, a class's `code =` and an `x.code =` assignment are read only as literals (lines 79 to 93), and `module_constants` binds only plain assignments (`ast.Assign`), so it misses constants assigned by tuple unpacking (`A, B = "A", "B"`) and annotated constants (`NAME: str = "X"`). The class is open on `main`, not only in #220. Five codes on `main` are written only through a module constant in a dict's `"code"` value; the scan does not see them, and the registry has no row for any: `GUARD_QUERY_DEFECT` (`src/aew/engine/guards.py:133`, constant at `:45`); `UNVERIFIED_ENTRIES_OVER_POLICY`, `UNVERIFIED_AGE_OVER_POLICY` and `FULL_VERIFICATION_OVERDUE` (`src/aew/engine/history_ops.py:550`, `:554`, `:567`, bound by tuple unpacking at `:65`, so both forms at once); and `RESOLVE_STAGE` (`src/aew/surface/availability.py:263`, constant at `:35`). G2 brings each into the scan and the registry, or excludes it explicitly. The fix is to resolve constant names wherever a code is written, proved by a planted test for each form: a dict value, a `code=` keyword, a class's `code =`, an `x.code =` assignment, a tuple-unpacked constant and an annotated constant

**Source:** The review of #223: an AST enumeration of every non-literal `code` write and every module string constant `module_constants` does not bind, over `src/aew` at `977d685`, then the merged scan (`code_write_sites`) and the registry run against the codes it found. The other non-literal forms it found are out of the class: attribute reads (`exc.code`) re-emit a code written as a literal where it is defined, and dynamic values (variables, `x["code"]`, `.get(...)`) carry no constant. Also #220 (F46.1 slice F1a), whose data codes add more members once it merges: `UNPROCESSABLE` in a dict literal's value, `NO_SUCH_PROFILE` and `NO_DEFAULT_ROUTE` bound by tuple unpacking, and the schema-keyword codes. #218 (G2) closed the same class for the call-argument form

**When:** **Unscheduled.** Owner: G2 (the discovery lane)

**Notes:** A silent gap: a code the scan cannot see fails no test, so a code missing from the registry passes. The same class as E73 and E76 (a reader that does not go through the one owner)

*Later notes: `notes.d/E74/`, oldest first (`python tools/register.py show E74`).*

### E75

**Work:** A wall-clock flake: `tests/integration/test_notifier.py::test_broker_liveness_is_local_and_beats_every_poll[wedged_watchdog_is_stale]` failed its healthy, pre-wedge assertion (line 258): `broker_liveness.judge()` returned stale ("the broker's watchdog has not completed an iteration for 1.2s (past 1.0s, its lock timeout plus 2 x POLL_S)"). The wedged case sets the store's `lock_timeout` to 0.5 s, so a healthy watchdog iteration that takes longer than 1.0 s on a loaded runner reads as stale. The fix is to prove the ordering with events or a controlled clock, never by comparing wall time with a threshold

**Source:** Run 38291135208, attempt 1 (`aa7e4d7`, the run of #221), `core (windows-latest)`, the serial lane; attempt 2 passed

**When:** **Unscheduled.** Owner: the hang-and-flake diagnosis plan, as the first wall-clock entry of its flake register (G3c); E3 holds it until that register exists

**Notes:** A test that fails and then passes on a re-run is a defect to investigate. The flake register closes an entry only with a named root cause and a test that reproduces it deterministically, by event or fault injection

*Later notes: `notes.d/E75/`, oldest first (`python tools/register.py show E75`).*

### E76

**Work:** A test helper reads control state raw while the engine replaces it: `tests/helpers/invariants.py`'s `load_control` (lines 39 to 41 at `977d685`) calls `Path.read_bytes` on `.aew/state/control.yaml`. That is a raw read racing the writer's replace, the Windows sharing-violation class. The fix is to route every test-helper read of control state through the one owner, the store's lock-free reader: `Store.read_committed` (`src/aew/engine/store.py:343-360`) today, which already retries a read that collides with the replace on Windows, and `read_lock_free` once #220 merges, for `project.yaml` and for reads that need the bytes. The hang-and-flake plan's test-helper retry (G3b, W1) is only for files outside the store's ownership. **Boundary: `tests/helpers`**, where the list is complete: `invariants.py:41` and `vertical/scripted_operator.py`'s `stage_intents` (lines 428 to 430: `exists()`, then `read_text`, of `state/control.yaml`), and the same shape outside `state/`, `invariants.py:138`, which reads `.aew/project.yaml`. **Test modules outside `tests/helpers`** hold 30 more raw `control.yaml` reads and 7 raw `project.yaml` reads. The rule for them is the row's own: a read moves to the owner only when a writer of the file can run during it. Three can, and move: `tests/integration/test_notifier.py:142` and `:146` (the operator endpoint `serve()` started holds an engine and can commit) and `tests/integration/test_harness_send_when.py:75` (around `harness send`, with the run's supervisor live). They compare bytes to prove nothing was written, so they take the owner's bytes reader (`read_lock_free`). The other 27 `control.yaml` reads stay raw, because no writer runs during them: `tests/integration/test_notifier.py:304` (after `broker.close()`); `tests/unit/test_notify.py:308` (before `watcher.start()`) and `:319` (after `watcher.close()`, and the watcher never commits); reads of a quiescent project or a bare store, `tests/acceptance/test_at4a_at7.py:57`, `tests/integration/test_authority.py:19` and `:398`, `tests/integration/test_coordination_store.py:95`, `tests/integration/test_guard_queries.py:610`, `tests/integration/test_migration.py:223`, `tests/integration/test_dashboard_api.py:536`, and `tests/unit/test_store.py:51`, `:55`, `:177`, `:186`, `:244` and `:254`; deliberate edits of the state (rewriting it to v1, corrupting it, injecting garbage), `tests/integration/test_dashboard_history_search.py:294` and `:362`, `tests/unit/test_store_cache.py:48` and `tests/integration/test_history_search.py:233`; beside a read-only dashboard server while the test holds the control lock, `tests/integration/test_dashboard_history_search.py:776` and `:780`; and before and after in-process commands, `tests/integration/test_history_search.py:632` and `:634` and `tests/integration/test_map_context.py:283`, `:285` and `:289`. The 7 `project.yaml` reads are manifest edits or reads of a quiescent project and stay raw: `tests/integration/test_authority.py:66` and `:294`, `tests/integration/test_history_search.py:216`, `tests/integration/test_stage_intent.py:162`, `tests/integration/test_usage_ledger.py:56` and `tests/regression/test_m4_control_state.py:28` and `:33`

**Source:** `main`'s push run 38291227264 (`977d685`), attempt 1, `integration 3/4 (windows-latest)`: `tests/integration/test_integration_stages.py::test_broker_spawned_custody_worker_registers` failed with `PermissionError: [Errno 13]` on `.aew/state/control.yaml`. Call path: `test_integration_stages.py:590` (the `_wait_for` condition, line 572), then `control` (line 81), then `invariants.py:41` `load_control`, then `Path.read_bytes`. The inventory comes from the review of #223, at `977d685`: a syntax-tree pass over every `.py` under `tests/` for `control.yaml` and `project.yaml`. For each `read_bytes`, `read_text` or `open` call, it resolves a bare-name receiver to its last assignment earlier in the same function. Its limits: it does not follow a path across functions (one passed in or returned is found only where it is built) or through containers. It found 40 reads: 3 in `tests/helpers` (2 of `control.yaml`, 1 of `project.yaml`) and, in test modules, 30 of `control.yaml` and 7 of `project.yaml`. An earlier one-line search had found only 15, because it missed every read through a variable

**When:** **Unscheduled.** Owner: the test helpers; the reads that need the bytes use `store.read_lock_free`, which #220 brought

**Notes:** The test-side twin of E73: the same class, readers that do not go through the one owner. E74 is the same class in the code-registry scan

*Later notes: `notes.d/E76/`, oldest first (`python tools/register.py show E76`).*

### E79

**Work:** Enumerated-domain guards: a change to an enumerated domain triggers every applicable domain guard. The guards' dependencies are derived and validated from the authoritative domain owners and the actual consumers, using F44's owner registry where appropriate. An existing test enumeration alone is not proof of complete coverage

**Source:** Designer ruling, 2026-10-12, C3 (approved with amendment)

**When:** **Unscheduled.** Owners: the domain owners and their guards, with F44 (the consequential-fact owner registry). Under the ruling's S1, it is not an A1 vertical-recovery gate dependency

**Notes:** F44 records each fact's owner and consumers; this row uses that record to decide which guards a domain change must run, rather than restating the dependencies by hand. The derived and validated "pins" relationships between tests and what they cover, with demonstrated detection of a missing or stale relationship, are already placed under E53 (affected-test selection) and F22.3's test relationship index (batch-3 ruling #30); this row builds on them and does not restate them

*Later notes: `notes.d/E79/`, oldest first (`python tools/register.py show E79`).*

### E81

**Work:** One bytes-level reader for kernel and OS text files (`/proc` and `/sys` records, mount tables, routing tables): it reads bytes, splits on `b"\n"` only, validates each record against its source's fixed format, and fails closed on a record it cannot parse. #250's mode check extends to the split. The method that closes the class, after three findings of it in one night

**Source:** Review findings #250 M1 and M2 (a comm read with `str.splitlines` could forge a line), a finding of the same class in #243 (closed unmerged), and #244's inventory (2026-10-24)

**When:** **After the trace.** Until it is built, containment builder briefs carry the rule: read such files as bytes and split on `b"\n"` only

**Notes:** Parked by the Lead on 2026-10-24 during the build freeze; the triage of stranded insights (design workspace, ST-10) asked for this row

*Later notes: `notes.d/E81/`, oldest first (`python tools/register.py show E81`).*

### E86

**Work:** The order of collection decides which `conftest` a helper imports. `tests/conftest.py` and `tests/discovery/conftest.py` both load as the module `conftest`, so a helper that runs `from conftest import ...` (`tests/helpers/vertical/scripted_operator.py`) gets the discovery one when `tests/discovery` is collected first in a session, and fails with an `ImportError`

**Source:** Seen locally on 2026-10-25, with `tests/unit/test_ci_tools.py` and `tests/discovery/test_static_texts.py` under `-n 4` in one session; reproduced at #277's head and at its base by #277's review (N4)

**When:** **Unscheduled**: no required lane collects `tests/discovery` with the other directories (`test_no_required_lane_collects_the_discovery_lane`), so only a local run that mixes them meets it

**Notes:** Filed by the Lead with #277, as its review's N4 asked

*Later notes: `notes.d/E86/`, oldest first (`python tools/register.py show E86`).*

### E89

**Work:** Re-point `spec_set` at the published contracts once D-A's first publication lands (FLAG-09). Retiring it instead would need a schema change, since `control.schema.json` requires it, and a read-as for old state

**Source:** The operator's decision on S12-4's first flags batch (design workspace `fb1fabe`)

**When:** **Internal alpha**, one of the trace's changes (S12-6), once D-A's first publication lands

**Notes:** Filed by the Lead from the decision record

*Later notes: `notes.d/E89/`, oldest first (`python tools/register.py show E89`).*

### E90

**Work:** An authority check must not read a failed check as "authority held". `LeadBroker._authority_lost` and `SteeringLoop._authority_lost` both catch `AEWError` and answer "still the Lead", so a lock timeout hides a lost seat until a check succeeds. Find every such handler mechanically (a check over the `_authority_lost`-style handlers that catch `AEWError`, not one instance at a time), and surface the last swallowed error in the beat or heartbeat that R-DEC-03's supervision reads

**Source:** The root-cause analysis behind #276 (the notifier's superseded case); the second instance, found on 2026-10-25 and checked on `main`; R-DEC-03, the built supervision set (the operator, 2026-10-25, design workspace `e1f1920`); the designer's ask that the row say how every instance is found

**When:** **V-01**: its unattended mission relies on R-DEC-03's supervision

**Notes:** The engine still refuses a superseded broker's requests, so no authority is gained: the defect is a seat loss that goes unseen and unrecorded

*Later notes: `notes.d/E90/`, oldest first (`python tools/register.py show E90`).*

### E91

**Work:** A static check that every pin in `tests/platform-skips.yaml` sits under the platform its module's or test's `skipif` skips. A pin under the wrong platform turns `assurance` red only in CI

**Source:** The quick check of #269, which found skip pins under `linux` for tests skipped on `win32`; its reviewer proposed the check as the class's mechanism

**When:** **Internal alpha**

**Notes:** Filed by the Lead

*Later notes: `notes.d/E91/`, oldest first (`python tools/register.py show E91`).*

### E93

**Work:** Serve a stored OpenCode (Zen) key to the contained Lead: map each `opencode/*` model's catalogue address from a pinned copy of the catalogue, never the live one. Each such model carries its own address, so a provider-level override does not catch it, and AEW cannot see the live catalogue

**Source:** CS-4's hand-off, addendum 2, ruling 2 (design workspace `655930b`); its target is the designer's ruling of 2026-10-25 on #280's targets, which replaces addendum 2's

**When:** **Internal alpha**, if the need is measured by then: its ambiguity report marks it in scope only if a stored Zen key is in use, and deferred otherwise, with that reason. Until then CS-4 fails closed, with a message naming the provider

**Notes:** The builder's start line is its input (addendum 2); the Lead adds it as a note when the builder sends it

*Later notes: `notes.d/E93/`, oldest first (`python tools/register.py show E93`).*

### E94

**Work:** The web package refresh (S3), from a source commit the web developer picks

**Source:** Serves `SCOPE/U04`; contributes to `K01-24` (owned by other rows); position A-12; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). As filed: The operator's decision of 2026-10-25 on the triage's ST-07 (design workspace `0d6292f`): it stays a target, as one row held in HOLD-12

**When:** **Unscheduled.** Restored from HOLD-12, where its own cell held it, by the hold match (operator, 2026-11-06): it waits for the site maps view's own selection after V-01, and is not built before V-01 unless the operator moves it

**Notes:** Owned by the web developer. Its acceptance follows their S3 preparation checklist of 2026-10-11

*Later notes: `notes.d/E94/`, oldest first (`python tools/register.py show E94`).*

### E95

**Work:** `tools/register.py check` refuses a new row whose target is not a milestone (Contained, V-01 or Internal alpha) or After the trace, as the preamble's rule for a new row says. A row is new when its id is above a high-water id recorded from the rebaseline

**Source:** The review of #280 (M1), which found five new rows off the rule that `check` does not test; its reviewer proposed the check as the class's mechanism

**When:** **Internal alpha**

**Notes:** Filed by the Lead

*Later notes: `notes.d/E95/`, oldest first (`python tools/register.py show E95`).*

### E96

**Work:** A rework round never starts without recorded findings, by any route of Lead transitions out of a failed review (R1-D2), with the check that finds the class: over the transition table, every path of Lead-chosen edges from an origin whose direct edge to a target carries a named guard, through hubs and phase states alike and with no discharging engine event on it, runs that guard or its discharge. A planted path is found, and the run shows what it found

**Source:** The designer's ruling of 2026-10-25 on an observation from #279's review (E85), which reads R1-D2 as covering a route to its end; the record stays private

**When:** **Internal alpha**, the same milestone as E85. E85's named outcome, "the rework round runs with no recorded findings", is closed only when this row lands, and S12-4's E85 claim closes with both

**Notes:** The designer asked for this row on 2026-10-25

*Later notes: `notes.d/E96/`, oldest first (`python tools/register.py show E96`).*

### E97

**Work:** The provider relay's meter, one of A-42's two build items (MSN-00, MSN-R03): every paid route a mission's run can reach is metered from outside the metered lineage, and each paid call the relay observes is bound to the operation it was admitted under, so that usage is taken from the meter (MSN-12, R01-08; the rule's second half is MSN-12's)

**Source:** A-42, the bounded unattended mission, with the operator's option (a) (adopted on 2026-10-25, design workspace `b2ade18`; MSN-R03, MSN-Q10); R01-08, IF10-13

**When:** **V-01**, one of its build items. In the build order, after I-6 (STG-14), and before the qualification (E98), which judges it. Until both land, a built mission's cap is issued `COOPERATIVE` and reads `NOT_ESTABLISHED` (MSN-05); and until the build serves `MSN-00` to `MSN-12`, only `MSN-Q01`'s attended runs are missions (A-42, Not claimed)

**Notes:** Filed by the Lead. Work on the same usage path: F18.15 (gateway usage convergence), merged here as a note, and F25 (the cost ledger), a V-01 row, both by the hold match of 2026-11-06

*Later notes: `notes.d/E97/`, oldest first (`python tools/register.py show E97`).*

### E98

**Work:** R-01's qualification of the paid class on a host and provider, one of A-42's two build items (MSN-00, MSN-05; R01-08, R01-09, R01-42, R01-43): where the class qualifies, a mission's cap is issued `MANDATORY_HARD`; elsewhere it reads `NOT_ESTABLISHED`

**Source:** A-42 with option (a) (design workspace `b2ade18`; MSN-00, MSN-05, MSN-R03, MSN-Q10); R01-08, R01-09, R01-42, R01-43, IF10-13

**When:** **V-01**, one of its build items, after the relay's meter (E97) and I-6 (STG-14)

**Notes:** Filed by the Lead

*Later notes: `notes.d/E98/`, oldest first (`python tools/register.py show E98`).*

### E99

**Work:** The offline install bundle. One manifest names every requirement: the Python wheels, the system packages per target operating system (for example `gtk3` and `python3-gobject` for the G3 confirmer), the pinned OpenCode build, ripgrep and the other base tools. Packaging downloads all of them into the bundle, built per target, and the install needs no network. A build's new prerequisite goes into the manifest. The intended install, one guided sequence that asks for root once: (1) unpack and verify the signed manifest (ADR-0014), then install AEW into its own environment and run a preflight that lists each prerequisite as found or missing, with the exact command, offline; (2) the system part as root (the bundle's system packages, then G3, its confirmer and their units: `g3/install.sh`, called for the operator); (3) the operator sets the PIN at their own terminal, handed to `aew-g3 set-pin`, which the installer never sees; (4) the self-tests, ending in one screen with each piece green or red. It resumes at the first unfinished step, refuses its root and PIN steps inside an AEW-contained session and names the operator's step to run at their own terminal instead, and ends with what was installed, where, and how to undo it

**Source:** The install and bootstrap UX v0.3, sections 5 and 5.1 (ledger IBU-12, IBU-13), and ADR-0014 (the signed manifest, verified before anything is consumed), whose build was held in HOLD-17 as F18.3 and D2 (merged here as notes by the hold match, 2026-11-06); brought forward to Internal alpha by the operator's decision of 2026-10-25, in chat, on G3-B's system packages (packaging bundles every requirement for an install with no internet), and extended by the per-target system packages and the guided sequence, the Lead's sketch of the same day

**When:** **Internal alpha**, as its packaging (the milestone's "an install the operator can run on their own machine and on a managed Linux host"). Item 13 of the Now list pulls it ahead of the work step. The designer designs it, by Internal alpha. F18.3 and D2 left HOLD-17 as notes on this row (the hold match, 2026-11-06), adding no scope to its build; E99's design takes IBU-12, IBU-13 and ADR-0014 as its inputs

**Notes:** Filed by the Lead. `g3/requirements-offline.txt` is the offline manifest the bundle's one manifest absorbs. Closest mechanisms today: CAP-1's capability register (STG-15) and H-3's bundle import (E35). Its decisions-due item waits until `test_register` admits a new item (#285's review, m5): the next register batch

*Later notes: `notes.d/E99/`, oldest first (`python tools/register.py show E99`).*

### E101

**Work:** Blocked-on-you's slice S1, the approvals view (A-44): a per-host record of each approval that `aew g3 request` starts, written and pruned only by that client; one attention module, whose single tier table gives every item its tier, lane, order and occurrence key; the waiting items first in the overview, on dashboard contract 0.1.3 unchanged; the same items in `aew status` with the site stopped; and the stale 403 reason corrected to name the dashboard half of the typed-surface projection, which E18 tracks. Nothing in it decides, answers or approves, and the dashboard never connects to G3

**Source:** A-44, blocked-on-you revision 2.1 (adopted by the operator on 2026-10-28 with Q1 to Q8 as recommended; design workspace `f2a561d`, tag `STG-20-boy-r2.1`), its slice S1 and Q1: `BOY-00` to `BOY-07` (with `BOY-02.a`, `BOY-03.a`, `BOY-03.b`, `BOY-04.a` and `BOY-05.a` to `BOY-05.e`) and `BOY-14`, with the gate rows that check them; the ids as D1 indexes them (design workspace `03eac0b`)

**When:** **Contained** (Q1), the first of A-44's slices. Each slice starts after CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead. It draws the hold-group members it serves out of their holds (Q1): F41.14 item 12's dashboard half (HOLD-09), F20 (HOLD-12, with S2) and F43's producer (HOLD-10). Which rules each slice builds is the Lead's reading of the slices table

*Later notes: `notes.d/E101/`, oldest first (`python tools/register.py show E101`).*

### E102

**Work:** Blocked-on-you's slice S2 (A-44): the `/waiting` read, `GET /api/v1/waiting` in dashboard contract 0.1.4 (one additive route, which renews C0 once), serving each item with its source record and that source's outcome and read time; and the Lead's open steering requests in the agent lane, in fixed words and never copied

**Source:** A-44 (design workspace `f2a561d`), its slice S2, its contract 0.1.4 interface, Q1 and Q2: `BOY-04`, `BOY-04.a` and `BOY-08.e`, with the gate rows that check them

**When:** **Contained** (Q1), after S1 (E101) and the C0 renewal. After CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead. With S1, it draws F20 out of HOLD-12 (Q1). The contract file and its C0 renewal are the web developer's (`BOY-R10`). Q2: D-01's three gaps (a category for a pending G3 approval, a raised-at time and a where-to-answer relation) are written into the D-01 revision shared with O-02, and the dashboard's own route serves until hold group 12 converges

*Later notes: `notes.d/E102/`, oldest first (`python tools/register.py show E102`).*

### E103

**Work:** Blocked-on-you's slice S2w, the hidden tab (A-44): while the site's tab is hidden, its title counts the backend's waiting items, a second icon marks a blocked-on-you one, and a failed read or an unknown source never shows a bare count; a dismissal is browser-local and binds the item's occurrence key; and an opt-in browser notification stands in only while the desktop notifier is not delivering, never for a G3 approval

**Source:** A-44 (design workspace `f2a561d`), its slice S2w and Q1: `BOY-10`, `BOY-13`, `BOY-13.a` and `BOY-13.b`, with the gate rows that check them

**When:** **Contained** (Q1), after S2 (E102). After CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead. Owned by the web developer (`BOY-R10`). It draws F20.6 out of HOLD-12 in part (Q1)

*Later notes: `notes.d/E103/`, oldest first (`python tools/register.py show E103`).*

### E104

**Work:** Blocked-on-you's slice S3, the default desktop notifier (A-44): `aew notify desktop`, written by `aew init` as the default `notify.command`; a new `unavailable` state (no command, a command that is not executable, or the default with no session bus), shown once with its fix; Run's gate refusing the default while it reports `unavailable`; the `aew/notify-event/v2` payload, which carries no agent text, beside v1 unchanged; and the partition, in which the confirmer alone announces G3 approvals

**Source:** A-44 (design workspace `f2a561d`), its slice S3, Q4 and Q6: `BOY-11`, `BOY-12`, `BOY-12.a`, `BOY-12.b` (but its withdrawal and replace-in-place, which are S4's), `BOY-12.c` and `BOY-12.d`, with the gate rows that check them

**When:** **V-01** (Q4), after S1 (E101). After CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead. **Q6 changes decision 1's precondition** (Run's notifier precondition): Run's gate refuses the shipped default while it reports `unavailable`, at the raise and at each Run activation, with a fix that names both ways back (`BOY-12.d`). A command the operator wrote keeps today's check, that it is executable, and `failed` refuses nothing. The refusal and `aew init`'s default land together in this slice. It draws F15.5's notifier clause out of HOLD-19. On Windows the notifier reads `unavailable` in V-01; the toast is E99's (Q7)

*Later notes: `notes.d/E104/`, oldest first (`python tools/register.py show E104`).*

### E105

**Work:** Blocked-on-you's slice S4 (A-44): AEW's desktop notification is withdrawn when its item clears, and an attention notification is replaced in place, one per combining key

**Source:** A-44 (design workspace `f2a561d`), its slice S4 and Q4: `BOY-12.b`'s withdrawal and replace-in-place, with the gate rows that check them

**When:** **V-01** (Q4), after S3 (E104). After CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead

*Later notes: `notes.d/E105/`, oldest first (`python tools/register.py show E105`).*

### E106

**Work:** Blocked-on-you's slice S5, the Lead's ask (A-44): one broker door, relayed to the contained Lead (candidate `aew ask`), that derives who asked and writes a committed question record that grants nothing and needs no steering mode or expected revision; one open question per root lineage, a newer ask superseding it; the same door withdraws the Lead's own open steering requests; and the steering loop reads a commit that only records an ask as moving nothing of its envelope

**Source:** A-44 (design workspace `f2a561d`), its slice S5, Q3 and Q4: `BOY-08`, `BOY-08.a` to `BOY-08.d` and `BOY-08.f`, with the gate rows that check them

**When:** **V-01** (Q4), after S2 (E102) and S3 (E104), and after CAP-1's PR 2 if both change the Lead's surface classification. After CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead. It draws F15.9's always-present part out of HOLD-10. Q3: the door's requirement is written into A-06's next revision. The door is a relayed command, not a 16th tool, so the Lead's tool list keeps its bytes (`BOY-R06`)

*Later notes: `notes.d/E106/`, oldest first (`python tools/register.py show E106`).*

### E107

**Work:** Blocked-on-you's slice S6, the fallback when the Lead goes quiet (A-44): AEW raises one "your turn" item itself when its loop has stopped for a silent Lead, or when the Lead has made no call for T with nothing running. It runs in host code with fixed text and AEW's attribution, folds into any open item for that Lead, never rises above attention, and only notifies: it stops, restarts and steers nothing

**Source:** A-44 (design workspace `f2a561d`), its slice S6, Q4 and Q5 (which selects it into `R-DEC-03`'s built set): `BOY-09` and `BOY-09.a` to `BOY-09.c`, with the gate rows that check them

**When:** **V-01** (Q4), after S2 (E102) and S4 (E105). After CS-4's merge, which is done (#283), so Q8's earlier start no longer arises

**Notes:** Filed by the Lead. U1 is an On measured need row (restored from HOLD-15 by the hold match, 2026-11-06). T is an execution-policy tripwire, 300 s by default, until the trial's measurement replaces it (`BOY-09.c`)

*Later notes: `notes.d/E107/`, oldest first (`python tools/register.py show E107`).*

### E108

**Work:** The independent outage reader (A-45): `aew read <route>`, the operator's own command, run outside AEW's sandbox, answers D-01 0.3.4's twenty reads from the store with no service running: twelve served and eight `unsupported`, each saying where its fact is read instead. No stamp is `present_current` or `qualified` (`O02-05`); an empty list reads "none committed as of" the read's time, never "none pending"; and it has no effect: it admits, queues and resumes nothing. It is a declared non-writer: it takes no lock, runs no recovery and writes nothing. Its pull request carries its surface-map entry

**Source:** A-45, O-02 revision 2.1 (adopted by the operator on 2026-10-28, design workspace `4f20c7d`; Q1 to Q3 confirmed, `2c538f6`; tag `STG-21-o02-r2.1`): `O02-00` to `O02-10`, the non-writer's `O02-01.a` and `O02-01.b` among them, and its gate, `O02-Q01` to `O02-Q08`; the ids as D1 indexes them (design workspace `3c68d57`)

**When:** **V-01**, after CS-4's merge, which is done (#283). Exempt from the hold: adopted documents cover it. Its gate, `O02-Q01` to `O02-Q08` run host by host, is G4's proof: a host's G4 record needs a built reader that passed the gate there and G3-12's containment holding there (`O02-09`). So G4 now waits on this build and on that condition, and Windows never qualifies (map v1.20)

**Notes:** Filed by the Lead. **`O02-11` binds other builds:** an operator need that an outage must show is a committed store record. Blocked-on-you's question record is one (E106); its G3 approval records stay per host, and the reader names them as a source it did not read (`O02-06.b`)

*Later notes: `notes.d/E108/`, oldest first (`python tools/register.py show E108`).*

### E109

**Work:** A probe of what AEW can observe of a pending dialog in the Lead's TUI: whether a session reads as active while a permission ask is pending, and whether forms persist. Its data goes to the pending-dialog row, and Q10 is asked with it. Whether AEW attaches and whether the TUI takes AEW's credential are closed: AEW hosts the server (A-58 `CL-R02`, #393).

**Source:** A-44 (design workspace `f2a561d`), its slice S7, for the chat-only and pending-ask cases, which the fallback (S6, E107) shows only as "your turn" until S7 and S8 (`BOY-R08`; the position's Risks)

**When:** **Evaluation**, as A-44's slices table places it: a probe with no product code. It waits only on CS-4, which has merged (#283)

**Notes:** Filed by the Lead. No hold-group member is drawn out by it

*Later notes: `notes.d/E109/`, oldest first (`python tools/register.py show E109`).*

### E110

**Work:** What the Lead is waiting on, shown on the site (A-58 `CL-R04`, replacing A-44's S8): the live runs, the outstanding wake and the broker's state where wakes post; where they don't, the live runs from control state, the wait in flight, and that no wakes post. A block in S2's `/waiting`, or a second C0 renewal if S2 ships first.

**Source:** A-58 `CL-R04`. It no longer waits on S7, Q9 or Q10.

**When:** **Unscheduled**, and the operator places it.

**Notes:** Filed by the Lead. A new row with no milestone, because the adopted position leaves its placement to the operator

*Later notes: `notes.d/E110/`, oldest first (`python tools/register.py show E110`).*

### E111

**Work:** The shard sizer's follow-ons from the reviews of #291 (the nightly's three causes) and #292 (the tier job's history path): seventeen points on the shard sizing and the fit pin's inputs, the cache paths and the transition table's order guard. They are #291's M1 to M5 and N1 to N7 and #292's F1 and N1 to N4, each fixed by its review's fix line, which this row's note quotes. #291's N7 is done by #292, apart from #292's N3

**Source:** The review of #291 at `be1ac0b8` (merged as `c71ebc7e`) and the review of #292 at `1bd70090` (merged as `e6b76141`), both of 2026-10-29; #298's review, m3, which gave them this row

**When:** **Unscheduled**, as #298's review (m3) places it. Owners: the hang-and-flake plan's G3a-r2, the job budgets (the sizing, the fit pin and the cache-path points), and G3d1, the global-state guard (the transition table's order)

**Notes:** Filed by the Lead. A row of its own, because E44, the shard sizer's row, is closed (review guide §7), and E75's Work is one wall-clock flake. Both pull requests merged moments after their reviews' CLEAR, so none of these was fixed in them

*Later notes: `notes.d/E111/`, oldest first (`python tools/register.py show E111`).*

### E113

**Work:** A headless contained OpenCode Lead, which would let the live lane exercise containment

**Source:** G3 addendum 7, ruling 1's tests and docs (the designer, 2026-10-29; design workspace `891f067`): "a follow-on for the Lead to place"

**When:** **Unscheduled**, against STG-05, after E112. Owner: the Lead, to place when a headless Lead is needed

**Notes:** Filed by the Lead. Once E112 merges, the live lane's lab sets `allow_weaker` until this is built

*Later notes: `notes.d/E113/`, oldest first (`python tools/register.py show E113`).*

### E117

**Work:** A seeded kit and the first real-model receipt: a sample repository with a neighbour test and a lint outside the configured check, and a run the operator starts, recording no-wake, validation width, scope, dead-end gates, the operator's yes or no on readability, and containment labels. It will likely be red. Also the personal alpha's named gate, reading the same ledgers as the oracle

**Source:** the operator's decision of 2026-11-02, a personal alpha before V-01 (design workspace `0c4ad71`)

**When:** **Now.**

**Notes:** Filed by the Lead

*Later notes: `notes.d/E117/`, oldest first (`python tools/register.py show E117`).*

### E118

**Work:** The contained Lead's saved permissions are cleared at start, and the Lead's server is moved out of the shell's reach. The same writer checks the `credential` table's columns before inserting, and degrades gracefully

**Source:** Harness ruling 11 of 2026-11-01

**When:** **Now.**

**Notes:** Filed by the Lead

*Later notes: `notes.d/E118/`, oldest first (`python tools/register.py show E118`).*

### E124

**Work:** An optional service, on G3's pattern but apart from G3's approval state, that holds a provider's mutual-TLS client key under a separate user, pins one upstream and logs use. It protects the key from other code running as the operator, and adds nothing against agents. Nothing is designed yet: the design is the designer's if it is selected

**Source:** The designer's ruling of 2026-11-02, the relay presents the certificate; the operator's "Yes, track it"

**When:** **Unscheduled**, after first use, outside the personal alpha's cut. It depends on checks the operator makes at their first live use

**Notes:** Filed by the Lead

*Later notes: `notes.d/E124/`, oldest first (`python tools/register.py show E124`).*

### E128

**Work:** `aew opencode`'s refusal can race its own exit: the broker's close leaves a thread stopping the listener, the exit finalizer also unlinks the socket, and a traceback follows the JSON on stderr. The broker's close waits for the listener's stop within `WAKE_TIMEOUT_S`, the test helper keeps stderr when it finds no error, and the same delay pins the fix

**Source:** Found while merging #321: reproduced with injected delays, and not proven to be what CI hit

**When:** **Unscheduled**, any idle slot

**Notes:** Filed by the Lead

*Later notes: `notes.d/E128/`, oldest first (`python tools/register.py show E128`).*

### E129

**Work:** Starting AEW takes one step. A session today needs a virtual environment, a binary's path, `ssh -t` on a remote host, the Lead's token pasted into each shell, and knowing not to pass `--acquire` when the seat is held. E119 helps a fresh setup only: a held seat still refuses, and `ATTACH_LEAD` alone does not answer it

**Source:** The operator, 2026-11-04, on what starting AEW took when looking at its output

**When:** **Unscheduled**, designed and built after first use (the operator, 2026-11-06). What it takes has not been designed

**Notes:** Filed by the Lead

*Later notes: `notes.d/E129/`, oldest first (`python tools/register.py show E129`).*

### E132

**Work:** Short `aew` output in a Lead session, so a shell call the Lead still makes does not fill the operator's screen. E121 covers typed results only

**Source:** The operator, 2026-11-04: "a ton of aews output is a huge chunk of text"; the count of 8 real sessions, where the top five shell commands were 134 calls and 1,198 rows

**When:** **Unscheduled**, after a re-count of real sessions since E130 (#331) shows what remains. The re-count is its first step, on a keyed, paid model the operator approves for that event

**Notes:** Filed by the Lead

*Later notes: `notes.d/E132/`, oldest first (`python tools/register.py show E132`).*

### E134

**Work:** A pack golden for each role, so any change to a pack's text shows in a diff, and a re-run of the A4 and A5 evaluations when what agents are told changes, counting typed share from the tool-call log. The second is the only check on what a model does

**Source:** The operator, 2026-11-04, on how little keeps packs accurate; the controls inventory of 2026-11-04

**When:** **Unscheduled**, after E139

**Notes:** Filed by the Lead. It replaces the pack-truth tracer, retired by the operator on 2026-11-04. 18 runs of A4 and A5 cost USD 0.61 on 2026-09-30

*Later notes: `notes.d/E134/`, oldest first (`python tools/register.py show E134`).*

### E135

**Work:** The skill evaluation: whether a skill helps the weaker models AEW's workers would use, whether such a model picks the right skill from descriptions, and what a listing and its loads cost, taken from paired runs' usage. Its runner is built (`eval/skill_eval/`); the qualification itself has not run

**Source:** The evaluation plan of 2026-10-28, with the operator's limit of USD 10; the designer's decisions of 2026-11-04

**When:** **Evaluation**, before anything beyond the personal alpha, since qualification is owed then for every skill served

**Notes:** Filed by the Lead. Earlier result: no detectable benefit on Sonnet and Haiku at about 1.5 times the cost, on cases that did not discriminate. E127's `loaded` record gives a lower bound on load cost

*Later notes: `notes.d/E135/`, oldest first (`python tools/register.py show E135`).*

### E136

**Work:** Serve the other eleven candidate skills from AEW's install, unevaluated, alpha only and labelled: `agent-security-review`, `security-control-validation`, `codebase-investigation`, `debugging-root-cause-analysis`, `test-design`, `engineering-planning`, `requirements-clarification`, `empirical-evaluation`, `ci-evidence-triage`, `mechanical-enumeration`, `technical-writing`. Each goes on the cards it fits as `optional_skills`, in explicit re-hash PRs that can be batched as each clears the checks. Fit includes one foundational skill, in `skills:`, for each role whose job has a method, its cost measured since it loads in every run of that card; and `python-development` and `c-development` as `optional_skills` on `code_reviewer`, with the `c_reviewer` card kept as it is

**Source:** The operator, 2026-11-04: "Yes, serve them"; the designer's decisions of 2026-11-04, section 4; the designer's decision of 2026-11-06, the Lead's skills and MCP servers, and documents and branch reviews as work (v2), the Lead's two items

**When:** **Now.** Item 24 of the Now list, after E142. Unfrozen by the operator, 2026-11-11: "yes serve the skills"; about three batched PRs, each with the per-skill public-text check

**Notes:** Filed by the Lead. Fit is the Lead's reading, judged in each PR's review. `frontend-design` and `delegation-handoffs` have no card that can reach them and wait. That these PRs do not gate first use is the designer's reading

*Later notes: `notes.d/E136/`, oldest first (`python tools/register.py show E136`).*

### E140

**Work:** Enforce the discovery layer's O-CMD and O-SECRET, in three PRs: the tooling (stale keys judged on completeness, a readable failure, safe removal, a lowered mode counted as growth), then the rules' precision and the text they fire on, then the flip, after `main` and a nightly show neither rule in new or stale

**Source:** The operator, 2026-11-04: "enforce those two"; a measurement over 22 full-tier runs, where the flip alone turned every PR and `main` red

**When:** **Now.** Item 21 of the Now list. The tooling merged as #332 (`abfa0727`), the rules as #335 (`a16f8a60`), and the flip of both rules is in (O-SECRET on 2026-11-19, O-CMD after its triage). What is left: each pull request open at the flip runs once on the flipped base before it merges, and the first nightly on the flipped base

**Notes:** Filed by the Lead, and already being built. After the merge, each open PR needs a run on the flipped base before it merges. `aew-reviewer` reviews each

*Later notes: `notes.d/E140/`, oldest first (`python tools/register.py show E140`).*

### E141

**Work:** Follow-ons to E140: which text the discovery layer scans (the worker preamble, role cards, MCP text and `readable.py` are outside it), and a bare command named in a sentence, which `test_printed_commands_parse.py` passes and O-CMD fails

**Source:** The measurement for E140, 2026-11-04

**When:** **Unscheduled**, after E140

**Notes:** Filed by the Lead. Listed keys hide a new violation at the same site: shrink the list, and add no residuals

*Later notes: `notes.d/E141/`, oldest first (`python tools/register.py show E141`).*

### E144

**Work:** The explanation route (`work_show` with `explain: true`) answers `-32603` from a `KeyError` at `engine/harness_ops.py:110` when called with a `work_id`, entrypoint `harness.launch` and no `invocation`. It should be an input error

**Source:** Found in the review of #328

**When:** **Unscheduled**, any idle slot

**Notes:** Filed by the Lead

*Later notes: `notes.d/E144/`, oldest first (`python tools/register.py show E144`).*

### E145

**Work:** `test_the_clis_search_output_is_byte_identical_to_before_s2` depends on the real clock: the current arm hit the 2-second catch-up budget on a slow runner. Remove the clock from the test rather than raising the budget. Separately, a walk that finished is reported as incomplete when the budget trips after its last entry, which is a product defect

**Source:** `ci` run 41947735176 on `main` at `05eafc4a`: 1 failure in at least 81 green `main` runs

**When:** **Unscheduled**, any idle slot, unless it recurs

**Notes:** Filed by the Lead

*Later notes: `notes.d/E145/`, oldest first (`python tools/register.py show E145`).*

### E146

**Work:** `test_notifier_timeout_kills_the_process_tree` depends on the real clock: the 1.5-second timeout can kill the notifier before it writes its record. Hand-shake through the `tree=` seam, so the timeout starts after the record

**Source:** `ci` run 41954626019, Windows, on #330's branch, whose diff does not touch it: 1 failure in at least 81 green `main` runs

**When:** **Unscheduled**, any idle slot, unless it recurs

**Notes:** Filed by the Lead. Cause inferred from the code and the log

*Later notes: `notes.d/E146/`, oldest first (`python tools/register.py show E146`).*

### E147

**Work:** `test_a_waiter_parses_no_control_state_between_commits` bounds parses by commits, while `harness_ops.py:423-425` says a commit between its two reads costs one more parse. Bound parses by the identity changes the waiter saw, and inject a commit there as the repro. One fact has three owners, whose tuple order differs: `store.control_identity`, `harness_ops._control_identity` and `api._control_identity`

**Source:** `ci` run 41957465614, Windows, on #330's branch, whose diff does not touch it: 1 real failure in at least 81 green `main` runs

**When:** **Unscheduled**, any idle slot, unless it recurs

**Notes:** Filed by the Lead. Cause inferred

*Later notes: `notes.d/E147/`, oldest first (`python tools/register.py show E147`).*

### E148

**Work:** Show a run's provider route on the site. E143's label reaches `harness status` only, and the dashboard has no containment reader, though it is the operator's main view

**Source:** The designer's ruling of 2026-11-05

**When:** **Unscheduled**, the web developer's to place

**Notes:** Filed by the Lead

*Later notes: `notes.d/E148/`, oldest first (`python tools/register.py show E148`).*

### E149

**Work:** The 429 re-drive: OpenCode's in-step retry stays, with no patch, and the run supervisor's adapter re-drives in the turn-end path with a "rate-limited, waiting" turn state. The relay classifies a 429 where one is present and sets `x-should-retry`; elsewhere the trigger is the harness's claim. A classified hard quota is a blocked-on-you source. The budget is per episode, counts against `deadline_s` and never re-arms `max_steps`

**Source:** The designer's rulings 9 and 10 of 2026-11-01, revision 2; the operator's decision of 2026-11-01, which amends BOY-03.a by addition

**When:** **Unscheduled**, after first use, unless 429s recur in it (the operator, 2026-11-06). The trigger is measured: retries in the usage ledger and 429s in run logs during first use

**Notes:** Filed by the Lead. It keys on a relay being present, not on the mode, because of E143. "AEW observed this; no agent raised it" overstates a park on E143's route. `aew-reviewer` reviews it

*Later notes: `notes.d/E149/`, oldest first (`python tools/register.py show E149`).*

### E150

**Work:** Turn endings: the pack tells workers to end with their role record, never a question, and when a turn succeeds with no role evidence sealed the adapter continues it, within a per-dispatch envelope. It never continues a step-capped turn, and applies to workers only

**Source:** The designer's rulings 9 and 10 of 2026-11-01, revision 2; the designer's decisions on the brief gap list of 2026-11-01, for the blocker

**When:** **Unscheduled**, after first use, unless 429s recur in it (the operator, 2026-11-06), and after E149, since they share the wait state and lock code

**Notes:** Filed by the Lead. The "scope exceeds plan" blocker is built with it. `aew-reviewer` reviews it

*Later notes: `notes.d/E150/`, oldest first (`python tools/register.py show E150`).*

### E152

**Work:** Measure one harness workaround from ruling 11, W1: the switch plus `OPENCODE_MODELS_PATH` through AEW's relayed launch, with the model offered and not config-declared. Measurement only

**Source:** The designer's harness ruling 11 of 2026-11-01, revision 2

**When:** **Unscheduled**, before any patch to the harness

**Notes:** Filed by the Lead. Results are not recorded here

*Later notes: `notes.d/E152/`, oldest first (`python tools/register.py show E152`).*

### E154

**Work:** Checked launch briefs (A-47, LB01): the brief checker's build, which passes LB01-Q01 to Q22; the `brief` group's registry line in its own PR; the pre-F4 `brief` correction; and the release adding the two lists, with its format value and migration step

**Source:** A-47, adopted 2026-11-01

**When:** **Unscheduled**, designed and built after first use (the operator, 2026-11-06)

**Notes:** Filed by the Lead. The child defaults follow LB01-B4. The fact process is containment-adjacent, so `aew-reviewer` reviews the checker

*Later notes: `notes.d/E154/`, oldest first (`python tools/register.py show E154`).*

### E155

**Work:** `docs/guides/quickstart.md`'s hand-driven path tells the operator to give an implementer its credential, while `cli/credentials.py` tells them to keep it out of any agent's reach. Decide which holds, then make both say it

**Source:** Found while making packs true, 2026-11-04

**When:** **Now.** Item 37 of the Now list, carried by E169

**Notes:** Filed by the Lead

*Later notes: `notes.d/E155/`, oldest first (`python tools/register.py show E155`).*

### E158

**Work:** The consult: one typed tool, `consult`, spawns a non-mutating card (investigator, researcher, planner, and `branch_reviewer` once built) on a question in one call. AEW creates a non-mutating Ticket with `mode: consult` at class 0, writes and accepts its plan, dispatches, and returns the Ticket and run ids at once. Its own gate path in the gates policy holds no assurance gate (no plan assessment, review or verification); the engine gate `execute_record`, which every non-mutating class carries, stays. The Lead's explicit read, `consult_show`, returns the body framed as data, does the ingest, and completes the consult in that call where the guard allows (A-58 `CL-R03`); the wake carries only fields the engine sets, in both deliveries. A consult's record is refused by `consumes`, proves no other unit's obligation, stays out of packs and derived knowledge, and is cited by any plan that draws on it. Steps and deadline are always bounded, from the profile or the consult policy, with measured defaults whose source is stated in the code; the Lead may ask for less, never more. Two PRs: the mode, gate path, tool, `consult_show` with the ingest, and the wake; then the bounds and allow-list, the isolation tests, `resume`'s list of unread records and the Lead's text

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), its further direction and its pointer answering the consult's two questions (`f0fa7e5`); the designer's decision of 2026-11-06, the Lead's consult (v2)

**When:** **Now.** Item 28 of the Now list, second in the alpha after the first-use list. A new system, so it starts only under the limit on half-built work, N = 12 (§1)

**Notes:** Filed by the Lead. It replaces the designer's earlier one-call non-mutating stage, which is withdrawn; a non-mutating Ticket in normal mode keeps today's steps and gates for a record that must carry assurance. A review the operator asks for on a consult is dispatched and attached (E159). The models the Lead may pin are E164 and E165

*Later notes: `notes.d/E158/`, oldest first (`python tools/register.py show E158`).*

### E159

**Work:** The Lead change, in the contained Lead only (refused uncontained, a stated limit): the Lead makes a small change the operator asks for in a Ticket workspace off the authoritative commit, with `edit` allowed only there and never in git metadata. AEW runs the configured checks on an export of the fingerprinted tree, re-runs the class 0 predicate on the final snapshot, and refuses a mechanical list of paths (AEW's state and authority, git metadata, what judges the change, and AEW's own containment sources when the project is AEW), naming the Ticket route; a change to tests is shown, not refused. The operator views the diff, rendered safely, and decides at their own terminal through an operator-decided command bound to its fingerprint. Class 0: the checks and the approval, on by default. Class 1: the checks (a verifier run where none are configured), the light review, required, and the approval, which replaces plan assessment and `review_r1`. The light review is one independent `code_reviewer`-type run on the exact diff, looking for side effects, not style; a material finding blocks approval until it is fixed and the new fingerprint reviewed, or the operator dismisses it. A review or verification the operator requests on any unit is a gate added, never one removed: the Lead records and dispatches it, and can neither decline nor waive it. Each `review_triggers` entry carries a level the operator owns: `review` adds the light review, `ticket` refuses the route. The Lead's text frames the route as occasional, with delegation the norm inside an Epic

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), items 1 to 3, with its pointers on the light review (`445aa39`) and on class 1 (`41f1061`); the designer's decision of 2026-11-06, the Lead makes small changes and writes documents itself (v2), §2 and §8

**When:** **Now.** Item 30 of the Now list, third in the alpha after the first-use list. A new system, so it starts only under the limit on half-built work, N = 12 (§1)

**Notes:** Filed by the Lead. Four to five PRs, the designer's reading, and about one more for requested reviews on consults and branch reviews. It supersedes the Lead mode of 2026-10-31 and amends that decision's condition 5; CS-4 addendum 14 widens to the route. Its containment changes go to `aew-reviewer`

*Later notes: `notes.d/E159/`, oldest first (`python tools/register.py show E159`).*

### E160

**Work:** The plan assessment gate: a `plan_assessment` gate on the gates policy's class paths from class 1, never waivable, which refuses a Ticket's implementation dispatch, or a parent's first dependent child dispatch, until an assessment of the accepted plan revision is current. A new record kind, `plan_assessment`, on the reviewer archetype (a requirement trace, the premises challenged, findings), bound to the revision and its sha256 (the `plan_revision` binding every record already carries, reused), from a new assessor entrypoint for Tickets and parents. The `plan_assessor` card extends `reviewer` with `requires_distinct_invocation_from: [planner]`, which the engine now enforces. A planner's proposal reviewed by that card and adopted unchanged counts as the assessment. One assessment counts per revision; the Lead's waiver refuses its findings, which the operator may dismiss at their own terminal. The Lead's text says when to staff a planner: a Story or Epic to decompose, or a plan resting on code the Lead hasn't read; otherwise the Lead writes the plan

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), items 5 and 8, answering A-04's open points (iii) and (iv); the operator's decision of 2026-10-31, plan assessment from class 1; the designer's decision of 2026-11-06, planner staffing and the plan assessor (v2)

**When:** **Now.** Item 31 of the Now list, fourth in the alpha after the first-use list. A new system, so it starts only under the limit on half-built work, N = 12 (§1)

**Notes:** Filed by the Lead. Three to four PRs, the designer's reading. It was V-01's item 10, which then reads as met by this build, with the work proposal carrying the findings. The Lead change (E159) is exempt at class 1. A test checks that a Lead with a Story to plan is told to staff a planner, in the text the run receives

*Later notes: `notes.d/E160/`, oldest first (`python tools/register.py show E160`).*

### E161

**Work:** Skills for the Lead, through E127's exposure mechanism: a `lead` list in AEW's skill manifest, not on the archetype, read by `lead_config` through the helper that decides what a run is exposed: `engineering-planning`, `requirements-clarification` and `delegation-handoffs`, all optional, unevaluated, alpha only and labelled. The contained Lead gets the exposed skills copied into its private state, allowed by id with every other id denied and the compatibility plugin off. The uncontained Lead adds AEW's path and ids beside the operator's own skills, with the rest at `ask`. What was exposed and loaded goes in the Lead session's own record, and the listing's and a loaded body's cost are measured. The Lead's text names its skills, derived from the list. A live test on Windows checks an absolute `skills` path and a colliding id

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), items 6 to 8; the designer's decision of 2026-11-06, the Lead's skills and MCP servers, and documents and branch reviews as work (v2), (a)

**When:** **Now.** Item 32 of the Now list, fifth in the alpha after the first-use list, after E127. A new system, so it starts only under the limit on half-built work, N = 12 (§1)

**Notes:** Filed by the Lead. One PR. No MCP servers beyond AEW's own for the Lead in the alpha (the operator, item 7); the operator's own servers in an uncontained Lead stay. Its live check runs on a keyed, paid model the operator approves for that event

*Later notes: `notes.d/E161/`, oldest first (`python tools/register.py show E161`).*

### E162

**Work:** Three fixes to what the Lead is told: the text and `next` name the operator's route for configuring the `unit` check (first configuration, E119); the text says `git commit` asks, and points to the Lead change (E159); and it names `steering`, `resolve`'s dispositions and `redispatch`, derived from the catalog as E130 does, so no tool the Lead has goes unnamed

**Source:** The designer's decisions of 2026-11-06 on a comparison of Lead sessions

**When:** **Now.** Item 33 of the Now list

**Notes:** Filed by the Lead. A test holds each line to the text the run receives

*Later notes: `notes.d/E162/`, oldest first (`python tools/register.py show E162`).*

### E163

**Work:** A typed tool for `plan accept` on the Lead's MCP server, with its surface-map entry

**Source:** The designer's decisions of 2026-11-06 on a comparison of Lead sessions

**When:** **Now.** Item 33 of the Now list, with E162

**Notes:** Filed by the Lead

*Later notes: `notes.d/E163/`, oldest first (`python tools/register.py show E163`).*

### E164

**Work:** `aew policy model allow <provider/model>`, and a profile add beside it: each is one command at the operator's terminal, refused in a Lead session and attributed through `require_operator_attribution`, that writes and adopts the execution policy's change in one step, with its surface-map entry. With them, `aew policy route <archetype> <provider/model>`: one typed operator action that routes an archetype to a model, reusing or adding that model's profile, and adopts the validated policy through the operator-terminal adopt (E331), with the displayed diff bound to the decision; the model must already be allowed, no restart is needed, and its record is functional, `NOT_ESTABLISHED` under IF13-10. The site's settings editor gets the same lever when the dashboard's settings work reaches the execution policy. The one-step write-and-adopt shape is superseded: the operator's ruling of 2026-11-30 delivers these as typed settings through I-6's settings door (notes.d/E164)

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), its pointer on the models the Lead may pin; the designer's decision of 2026-11-06, the Lead's consult (v2), its pointer on adding a model; the operator's answers of 2026-11-10 on the alpha's G3-held steps (design workspace record `2026-11-11-operator-alpha-g3-steps.md`), question 3, which adds the route command and revises the 2026-11-06 STG-14 disposition for the alpha's terminal path

**When:** **Now.** Item 29 of the Now list, its placement held: it waits for I-6's settings door (the operator, 2026-11-30; its note of that day). Before that: beside E158's second PR, for its allow half; its route half (`aew policy route`) adopts through E331 and comes last in the seat and settings chain (E336, E330, E331, E164)

**Notes:** Filed by the Lead. Without it, an allow-list that is empty by default only moves friction onto the operator

*Later notes: `notes.d/E164/`, oldest first (`python tools/register.py show E164`).*

### E165

**Work:** A Lead's model pin, on a Ticket's `--model` as on a consult, is admitted only from the execution policy's profiles plus the operator's `allowed_models`, empty by default. Today `--model` is checked only against the harness's model list, which admits every listed model, free `opencode/*` ones included. A pinned run always has a step cap and a deadline: today a `--model` pin runs with neither

**Source:** Found in the designer's decision of 2026-11-06, the Lead's consult (v2); the operator's answer of 2026-11-06, profiles plus an allow-list (`f0fa7e5`); the operator's decision of 2026-11-06, no reliance on OpenCode's free models (design workspace `513d843`)

**When:** **Now.** Item 29 of the Now list, beside E158's second PR

**Notes:** Filed by the Lead. The consult's bounds (E158) and this share one allow-list

*Later notes: `notes.d/E165/`, oldest first (`python tools/register.py show E165`).*

### E166

**Work:** First configuration (E119's `aew init`) proposes, for the operator to adopt there: a profile for each provider named in `provider_env`, naming a keyed, paid model, never a free `opencode/*` one; and `review_triggers` entries for the project's sensitive paths, each with its level (`review` or `ticket`), from the project's map. Proposing a profile doesn't qualify it: the roster and the operator decide that

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), its pointers; the designer's decision of 2026-11-06, the Lead makes small changes and writes documents itself (v2), §8; the designer's decision of 2026-11-06, the Lead's consult (v2), its pointer on adding a model

**When:** **Now.** Item 30 of the Now list, with E159

**Notes:** Filed by the Lead. The profiles serve E164 and E165, and the trigger levels serve E159

*Later notes: `notes.d/E166/`, oldest first (`python tools/register.py show E166`).*

### E168

**Work:** A review of any local branch or ref, as a non-mutating Ticket: the ref is resolved at dispatch and pinned to a commit, with its merge-base against the authoritative branch (AEW fetches nothing), and observed read-only there. A new record kind, `ref_review`, isn't source-bound to the authoritative commit: when the ref moves, the record says so and doesn't gate. A `branch_reviewer` card on the investigator archetype, which gains the kind, takes the requirement and the diff from the merge-base; its skill is the Lead's fit choice, checked in the PR. It never changes code or integrates

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), item 8; the designer's decision of 2026-11-06, the Lead's skills and MCP servers, and documents and branch reviews as work (v2), (d)

**When:** **Now.** Item 36 of the Now list, after first use and last in the designer's order. With E167 and E170, one new system (branch review and document work), so it starts only under the limit on half-built work, N = 12 (§1)

**Notes:** Filed by the Lead. One to two PRs, the designer's reading. The review is retrieved as E170 prints it

*Later notes: `notes.d/E168/`, oldest first (`python tools/register.py show E168`).*

### E169

**Work:** O-SECRET reads one canonical prohibition and stops parsing negation: "Never", one ask verb or two joined by "or", up to three words, the credential, then an ending from a closed list or none, at a sentence start, with code spans opaque and wrapped markdown lines joined. The negation constants and functions go, with their limits and tests, and the ablation and corpus scripts are rewritten; literal and unmasked values get no excuse. The non-ask guards and the safe path stay. The PR counts what the check flags on `main` and rewords each to the form or the safe path, naming any residual. With it, E155: the hand path stays, each role's block reading `AEW_INVOCATION_TOKEN` in the per-session hidden-input form and unsetting it at the end, and `_assignment`'s three placeholder carve-outs go

**Source:** The designer's decision of 2026-11-06, O-SECRET reads one fixed prohibition and stops parsing negation (D2); the operator, 2026-11-06, on #335's review rounds

**When:** **Now.** Item 37 of the Now list, at normal priority behind the chain; #335 and E140's flip, which it follows, have both merged

**Notes:** Filed by the Lead. Best effort over the ask surface, not over English: one full review, then a confirm-only check, and a gap found later is a follow-on. If the rewording costs more than the machinery it replaces, it stops at #335's rules and the designer is told. O-CMD is unchanged. #335's last quick check left notes for it

*Later notes: `notes.d/E169/`, oldest first (`python tools/register.py show E169`).*

### E170

**Work:** A raw-body output for any record, archived or not, printed as written rather than as an escaped string inside JSON, with its surface-map entry; the site shows the same. Today `aew history show` carries a body only for archived units

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), item 8; the designer's decision of 2026-11-06, the Lead's skills and MCP servers, and documents and branch reviews as work (v2), (c)

**When:** **Now.** Item 35 of the Now list. Part of E168's new system, under the same limit

**Notes:** Filed by the Lead. One small PR, the designer's reading

*Later notes: `notes.d/E170/`, oldest first (`python tools/register.py show E170`).*

### E172

**Work:** MCP servers for the Lead beyond AEW's own: none in the alpha. After it, a design question, with the designer's proposed bounds for a server AEW declares: the operator declares it in a settings document, never an agent; read-only servers first, with write tools at `ask` until the operator allows a named tool; its credential goes through the broker or relay, never into the Lead's environment; its egress is named in the declaration when the Lead is contained; and the Lead's text names it and what it's for. The operator's own servers in an uncontained Lead stay, and its start line names those that loaded

**Source:** The operator's decision of 2026-11-06, more leeway for the Lead (design workspace `9ed0eb2`), item 7; the designer's decision of 2026-11-06, the Lead's skills and MCP servers, and documents and branch reviews as work (v2), (b)

**When:** **Unscheduled**, after the alpha. The design is the designer's when the operator queues it

**Notes:** Filed by the Lead

*Later notes: `notes.d/E172/`, oldest first (`python tools/register.py show E172`).*

### E173

**Work:** Deterministic gate tools the Lead can call, typed and with no model judgement: merge readiness, public-text hygiene, brief checking, and a secret scan before a commit

**Source:** The Lead's comparison of Lead sessions (2026-11-06), endorsed in the designer's findings of 2026-11-06

**When:** **Unscheduled.** Designed when the operator queues it

**Notes:** Filed by the Lead

*Later notes: `notes.d/E173/`, oldest first (`python tools/register.py show E173`).*

### E174

**Work:** CI status at a given head as a typed read for the Lead, which wakes the Lead when the run ends

**Source:** The Lead's comparison of Lead sessions (2026-11-06), endorsed in the designer's findings of 2026-11-06

**When:** **Unscheduled.** Designed when the operator queues it

**Notes:** Filed by the Lead

*Later notes: `notes.d/E174/`, oldest first (`python tools/register.py show E174`).*

### E175

**Work:** Messaging with delivered and read state, built on E131's typed `harness send` rather than beside it. Mostly wiring, since ADR-0017 is the adopted transport

**Source:** The Lead's comparison of Lead sessions (2026-11-06), endorsed in the designer's findings of 2026-11-06

**When:** **Now.** Placed by the operator (2026-11-10), after E131: MS4+MS6, MS5, then MS5b and default-on

**Notes:** Filed by the Lead

*Later notes: `notes.d/E175/`, oldest first (`python tools/register.py show E175`).*

### E176

**Work:** The Lead's own memory and rules, kept across its sessions

**Source:** The Lead's comparison of Lead sessions (2026-11-06), endorsed in the designer's findings of 2026-11-06

**When:** **Unscheduled.** Designed when the operator queues it

**Notes:** Filed by the Lead

*Later notes: `notes.d/E176/`, oldest first (`python tools/register.py show E176`).*

### E177

**Work:** A typed tool that runs the project's checks through AEW's check runner

**Source:** The designer's findings of 2026-11-06 on a comparison of Lead sessions

**When:** **Unscheduled.** Designed when the operator queues it

**Notes:** Filed by the Lead

*Later notes: `notes.d/E177/`, oldest first (`python tools/register.py show E177`).*

### E178

**Work:** The contained Lead's sandbox masks the project's secret files, without breaking the operator's own commands

**Source:** The designer's findings of 2026-11-06 on a comparison of Lead sessions

**When:** **Unscheduled**, after E156

**Notes:** Filed by the Lead. Containment, so `aew-reviewer` reviews it

*Later notes: `notes.d/E178/`, oldest first (`python tools/register.py show E178`).*

### E179

**Work:** `ticket_request_verification` on a non-mutating Ticket commits two steps before it refuses, and the refusal doesn't say what to do. Its description, "launch the verifiers policy requires", launches a verifier when policy requires none

**Source:** Found in the review of #331 (E130), 2026-11-05: two pre-existing points under its finding F1

**When:** **Unscheduled**, any idle slot

**Notes:** Filed by the Lead

*Later notes: `notes.d/E179/`, oldest first (`python tools/register.py show E179`).*

### E187

**Work:** A context-aware Lead hand-off: once the Lead's per-request context passes a threshold, it hands off to a fresh session with `resume`. The threshold is computed from the provider's declared limit and window and the observed request rate, never a fixed number. Done when a Lead past the computed threshold hands off and the fresh session resumes from the record

**Source:** The designer's decision of 2026-11-06, rate limits that count cached tokens per request, ruling 4; `AEW-FR-26.b`, `AEW-FR-26.c`, `IF10-05`

**When:** **Unscheduled**, after first use, the operator's to place. Like the six designs of 2026-11-06, it starts only under the limit on half-built work, N = 12 (§1)

**Notes:** Filed by the Lead. The declared limit and window are the provider profile's `rate_basis` and window (the notes on E97 and STG-14)

*Later notes: `notes.d/E187/`, oldest first (`python tools/register.py show E187`).*

### E188

**Work:** The discovery layer's O-IDS backlog: each key new against the allow-list is reworded, cleared by a product change, or listed with its reason, and then O-IDS is switched on. O-WORDS stays in shadow (report-only) and is E402's. Done when O-IDS reports no key that is new against the allow-list

**Source:** The Lead's count of the shadow rules at `01380632`, 2026-11-06; the operator's decision of 2026-11-06 on the build board's open decisions (design workspace `e8fde77`), item 7; the operator's decision of 2026-11-28, which narrows it to O-IDS and separates O-WORDS (E402)

**When:** **Unscheduled**, the Lead places it: the operator lifted the hold through first use for O-IDS on 2026-11-28 ("for now get ids in", "finish ids"), so O-IDS is finished now, inside the feature freeze (§1), and switched to enforce once the triage's pull requests land. O-WORDS keeps the hold, and is E402's

**Notes:** Filed by the Lead

*Later notes: `notes.d/E188/`, oldest first (`python tools/register.py show E188`).*

### E190

**Work:** Test hygiene: test helpers take an environment or a token as the redacting `Env` type (`tests/helpers/fake_harness.py`), in function parameters as well as fields, so that a traceback's printed locals show names only. `HarnessLab.lead_env` takes a plain dict. Sweep the parameters of `tests/helpers` and `tests/live`, as #342 swept fields. Done when the sweep finds no parameter holding either as a plain dict

**Source:** Found in the quick check of #342 (E127), 2026-11-06

**When:** **Unscheduled**, any idle slot

**Notes:** Filed by the Lead. Test values only; no product code changes

*Later notes: `notes.d/E190/`, oldest first (`python tools/register.py show E190`).*

### E192

**Work:** `tests/integration/test_harness_send_when.py::test_harness_send_defaults_to_next_step_and_posts_steer` failed once on Windows, a timing race in messaging. Find the race and remove it from the test or the code; never raise a deadline or add a retry

**Source:** `ci` run 42174277062, Windows, on #343's branch at `60dc0d55`, whose diff doesn't touch it

**When:** **Unscheduled**, any idle slot, unless it recurs

**Notes:** Filed by the Lead. Owner, the Lead's reading, the messaging code's next builder (E131)

*Later notes: `notes.d/E192/`, oldest first (`python tools/register.py show E192`).*

### E195

**Work:** Split the `core (ubuntu-latest)` lane after a time series of its wall time on `main`: its serial lane was cut at the job's 1,200 s deadline once, with exit 70. Chart the lane's wall time over `main`'s history first, then split it; never raise the deadline or add a retry. Done when the series is recorded and the split lanes run inside the deadline with the headroom the series shows

**Source:** `ci` run 42167637423 on `main` at `a16f8a60`, 2026-11-06

**When:** **Unscheduled**, any idle slot, unless it recurs

**Notes:** Filed by the Lead. Owner, the Lead's reading, CI's lane sizing, beside E47

*Later notes: `notes.d/E195/`, oldest first (`python tools/register.py show E195`).*

### E197

**Work:** Gather the requirements MCP servers would have to meet for SPT, for when SPT is ready for them. Requirements only: no MCP server is declared or built. Done when the requirements are written and the operator has read them

**Source:** The operator's direction to the Lead, 2026-11-06, that there are no MCP servers for now, since SPT isn't ready for them, and that requirements for SPT can be gathered sometime

**When:** **Unscheduled**, the operator's to place

**Notes:** Filed by the Lead. The designer's ruling of 2026-11-06 stands (E172): no AEW-declared MCP servers in the alpha, and the operator's own servers kept in an uncontained Lead

*Later notes: `notes.d/E197/`, oldest first (`python tools/register.py show E197`).*

### E198

**Work:** What #333's review left owed in worker packs. Its M4: deliver the four inputs that KC §15.2, §15.3 and §15.6 list as typical and no pack delivers: `architecture_map` (investigator, planner), rendered from the recorded map reference; `validation_requirements` (planner) and `expected_observable_state` (verifier), each in a section that holds it; and `open_questions` (planner, researcher), which has no pin at dispatch, so it is a design item first. Its follow-on: `_input_summaries` keeps a consumed record's `unresolved_questions` and `uncertainties`, so a planner sees them. Done when a test holds each delivered input in the pack the run receives

**Source:** The review of #333 (E139), its M4 and follow-on; E139's note of 2026-11-06

**When:** **Unscheduled**, any idle slot; `open_questions` waits on its design

**Notes:** Filed by the Lead. No contract breaks today, since KC calls these inputs typical

*Later notes: `notes.d/E198/`, oldest first (`python tools/register.py show E198`).*

### E199

**Work:** The defaults OpenCode 2.2.6 added that AEW closes (deny verdicts, the 2.2.6 bump): session `warming` off and `experimental.image_generate` off in every worker's and the Lead's configuration; the Lead's MCP server never pooled (`pool: false`); every shell rule given as both `shell` and `bash`, since 2.2.5 runs a call to `bash` as `shell`; the browser tool and skill denied in the Lead's own rules, where OpenCode appends the same denies itself; the Console `library` (2.2.x: session instructions and skills the console sync delivers) denied, refused with the console sync wherever network containment is `proxy_only`. Each key AEW closes is a field the capability probe requires, so a release that respells one fails closed. Done in the bump's pull request, each with a test that fails without it; the row keeps the verdicts and their reasons until the feed watch (H-2) decides where verdicts live

**Source:** The OpenCode 2.2.6 bump (operator go, 2026-11-07); the upgrade check of 2026-11-07, its item 10

**When:** **Unscheduled**: the defaults are closed in the 2.2.6 bump; the row stays open as the verdicts' record until the feed watch (H-2) decides where verdicts live

**Notes:** Filed by the bump's builder. Reasons: warming sends model requests a provider's rate limit counts (2.2.6's own default is off, and a provider's `cache.warming` falls back to it: set anyway, so a default flip cannot open it); image generation is a tool whenever a connected provider has an image model; pooling shares one server connection across directories; the bash name is an alias, so both names decide alike; Console library instructions and skills are text from a remote origin that would enter a session, which AEW never takes from the harness. Where network containment is `not_provided` (Windows), the limit is stated (the operator, 2026-11-07): a Zen run receives the instructions and skills of the operator's OpenCode Console account, and AEW neither blocks nor records them; the operator keeps them empty if they do not want that

*Later notes: `notes.d/E199/`, oldest first (`python tools/register.py show E199`).*

### E200

**Work:** Re-read at OpenCode v2.2.6 the facts AEW cites from source rather than measures: probe P1's live-usage findings and bundled-code identifiers (`live-usage-2.0.18.json`; 2 of its 20 identifiers are in the 2.2.6 build, so `usage.live_citations` reports them not comparable, and `harness_qualify`'s `LIVE_USAGE_READ_AT` moves when they are re-read); the token semantics' source citations (`usage-2.2.6-openai.json` carries v2.0.18's, while its stored counts are measured on 2.2.6); what `readable.py` says OpenCode shows a person; the tool-output cut that `tests/helpers/lead_text.py` restates (`tool-output.ts` at v2.0.18); the TUI preferences file the Lead reads (`lead.py`); and the OAuth row's shape (`login.py`). Done when `live-usage-2.2.6.json` exists and `usage.live_citations` passes on the pinned binary, and each other citation names the v2.2.6 tag

**Source:** The OpenCode 2.2.6 bump (2026-11-07), its done-when item 2 (what cannot be measured offline stays a row)

**When:** **Unscheduled**, a hold: before steering builds on live usage on 2.2.6; the conformance suite passing is not evidence that `usage_live` holds on 2.2.6

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E200/`, oldest first (`python tools/register.py show E200`).*

### E201

**Work:** Map OpenCode's structured rate-limit facts into run outcomes (hold verdict): the error type (`provider.rate-limit`, `provider.quota`), `status` and `retryAfterMs`, and the `session.retry.scheduled` event, so a retry reads as "rate-limited, OpenCode retries at T" and wakes the Lead, not as a stall. Behind a LiteLLM proxy an upstream provider's `retry-after` does not reach OpenCode, so the deployed proxy's version, or one captured 429, decides how much it gives there

**Source:** The OpenCode upgrade check of 2026-11-07, adopt list item 1; the 2.2.6 bump brief, "Not in this PR"

**When:** **Unscheduled**, the operator's to place

**Notes:** Filed by the bump's builder. A consume verdict once built: AEW reads the signal and keeps its own wake

*Later notes: `notes.d/E201/`, oldest first (`python tools/register.py show E201`).*

### E202

**Work:** OpenCode policies for tools, MCP, skills, plugins and web search (`tool.use`, `mcp.use`, `skill.use`, `plugin.use`, `websearch.use`), as a layer beside the permission rules (hold verdict: never in place of AEW's own boundary). With it, move the Lead's provider deny from `experimental.policies` (deprecated in 2.2.6 and still merged with the top-level key) to the top-level `policies`, and the probe's required enum with it

**Source:** The OpenCode upgrade check of 2026-11-07, adopt list item 2; the 2.2.6 bump brief, "Not in this PR"

**When:** **Unscheduled**; the move to `policies` before a release drops the deprecated key

**Notes:** Filed by the bump's builder. Adopting needs both harnesses to declare the capability, or AEW keeps its permission rules alone for the one that lacks it

*Later notes: `notes.d/E202/`, oldest first (`python tools/register.py show E202`).*

### E203

**Work:** OpenCode's typed events and `GET /api/event?types=` (hold verdict): the wake path subscribes only to the idle, failed, retry and tool events it reads, and the probe checks those events' fields

**Source:** The OpenCode upgrade check of 2026-11-07, adopt list item 3; the 2.2.6 bump brief, "Not in this PR"

**When:** **Unscheduled**, the operator's to place; steering's push wake is its first consumer

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E203/`, oldest first (`python tools/register.py show E203`).*

### E204

**Work:** Client-hosted MCP (hold verdict, experimental in 2.2.6): the supervisor serves the Lead's typed tools over a WebSocket, so `aew lead mcp` no longer runs in the Lead's sandbox. It moves where the Lead's tools run, so it needs a containment review before any build

**Source:** The OpenCode upgrade check of 2026-11-07, adopt list item 4; the 2.2.6 bump brief, "Not in this PR"

**When:** **Unscheduled**, after it leaves experimental

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E204/`, oldest first (`python tools/register.py show E204`).*

### E205

**Work:** Plugin session instruction entries (hold verdict, 2.2.0): keyed steering notes that keep the prompt cache and survive compaction. They need an AEW plugin in the run

**Source:** The OpenCode upgrade check of 2026-11-07, adopt list item 5; the 2.2.6 bump brief, "Not in this PR"

**When:** **Unscheduled**; relevant to steering MS3 to MS6

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E205/`, oldest first (`python tools/register.py show E205`).*

### E206

**Work:** OpenCode's background job list (hold verdict): a worker that reads idle while its shells or subagents still run is not idle, so `worker_idle` wakes read the list (the 2.2.6 store's new `job` table holds it)

**Source:** The OpenCode upgrade check of 2026-11-07, adopt list item 6; the 2.2.6 bump brief, "Not in this PR"

**When:** **Unscheduled**, with steering's push wake

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E206/`, oldest first (`python tools/register.py show E206`).*

### E207

**Work:** A raw-arm eval experiment on the pinned OpenCode 2.2.6: its own preregistration, pinning `version: 2.2.6` and each platform's binary (`linux-x64` `50503d24577fa4117a7c95ee85b2cd679606a87eacf20ca54ed5db5c9e1cf895`, `win32-x64` `eafc3f9a9b2757809a3102aded913f3741373968f0130c924c2256a80d679abc`), on a keyed paid model the operator approves. The lower-bound preregistrations stay as they were frozen: a change after a run is a new experiment

**Source:** The OpenCode 2.2.6 bump brief, done-when item 1 (the eval raw arm's pin); the lane's own rule that a frozen preregistration is never edited

**When:** **Unscheduled**, the operator's to place; any raw-arm run on 2.2.6 needs it first

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E207/`, oldest first (`python tools/register.py show E207`).*

### E208

**Work:** A reason code of its own for a provider's quota or budget refusal on OpenCode 2.2.6 (a 402, a quota code, or a quota-worded 429, which 2.2.6 types `QuotaExceeded`, `provider.quota`, `free-limit`, `budget-limit`, `model-budget-limit` or `go-limit`). Today such a run ends with its type named only in the run's reason text, while a 401 or 403 (`provider.auth`) ends as `provider_auth_failed`; a code would let the Lead and the dashboard tell "the account is out of budget" from a failed model call without reading text

**Source:** The OpenCode 2.2.6 bump (2026-11-07), its provider-refusal tests; the operator's ruling that the code is filed, not built in the bump

**When:** **Unscheduled**, the operator's to place

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E208/`, oldest first (`python tools/register.py show E208`).*

### E209

**Work:** Measure the token semantics of OpenCode Zen's other routes on 2.2.6, one live turn each through AEW's relay, each approved by the operator: Anthropic messages (`@opencode/ai/providers/anthropic`), OpenAI-compatible chat (`@opencode/ai/providers/openai-compatible`), Google (`@opencode/ai/providers/google`) and Mistral (`@opencode/ai/providers/mistral`). Until a route is measured, its models' tokens read `unknown` and are never priced; each measured route adds its entry to `OpenCodeAdapter.token_semantics` with its calls as the fixture

**Source:** The OpenCode 2.2.6 bump (2026-11-07): Zen's Responses route was measured disjoint by one live turn, and the operator ruled that Zen is declared per route

**When:** **Unscheduled**, each run the operator's to approve

**Notes:** Filed by the bump's builder

*Later notes: `notes.d/E209/`, oldest first (`python tools/register.py show E209`).*

### E210

**Work:** Reach the Lead's OpenCode session from the Lead broker, so a push wake can be posted (`attach_to_operator_session`). The `--standalone` TUI starts its own private server, whose address and password AEW never learns, and on Linux that server is inside the Lead's sandbox. Built on Linux by steering PR 2 (AEW starts that server, and the broker reaches it), and switched on by steering PR 3 (#405). What is left is Windows: one real wake run there, where none has been run, which also shows a server lost under a real TUI (only a fake TUI has been run)

**Source:** Found while building steering PR 2 (2026-11-08); the steering design r4 §5 and §7 assumed the broker serves the Lead's server, and `adapter.py` declared so

**When:** **Unscheduled**, the Windows half on feature/post-uat after B5q and E213's Windows route closure, placed by the operator's 2026-12-06 Windows parity decisions (2026-12-06-operator-windows-parity-decisions.md), item 3. AEW starts the Lead's server (designer ruling, 2026-11-08)

**Notes:** Filed by the push wake's builder. It corrects a false capability declaration

*Later notes: `notes.d/E210/`, oldest first (`python tools/register.py show E210`).*

### E211

**Work:** Get a pasted attachment's local path back for the Lead. Under `--server`, OpenCode 2.2.6 sends a pasted image or other binary attachment with its bytes but without its path (`promptFilesForServer`), so the Lead's model can't name it, read it again or hand it to a worker. The ways: an upstream report, or a patch in AEW's own OpenCode build. Also measure whether Codex's `--remote` has the same loss: unmeasured

**Source:** Steering PR 2's measurement (ADR-0009's amendment of 2026-11-08); the designer's check of 2026-11-08, ruling 11. The operator accepted the cost for PR 2 on 2026-11-08

**When:** **Unscheduled**

**Notes:** Filed by the push wake's builder. Until then, an `@` mention or a typed path keeps the path, as the OpenCode guide says

*Later notes: `notes.d/E211/`, oldest first (`python tools/register.py show E211`).*

### E212

**Work:** Find out when the Lead's TUI runs on a model other than the one configured or chosen. OpenCode 2.2.6's `fallbackModel` (`packages/tui/src/context/local.tsx`) takes `--model`, the config's model, the recents, then the catalogue's first, each only if the server's current list has it. A `--prompt` submitted at start can go on a model chosen before that list and the config have loaded. Read in the source, not reproduced. Measure it, including a person typing at once, `aew opencode -- --model X`, and which model a wake runs on after a `/model` selection no prompt has committed yet. Then AEW names the Lead's model: the project's pinned model when there is one, otherwise the operator's recents, and the start says which model it's using (the operator's decision of 2026-11-08; serves HSD-02)

**Source:** Steering PR 2's measurements (2026-11-08): a scripted start sometimes ran on a model other than its configured default, under `--standalone` and `--server` alike

**When:** **Unscheduled**

**Notes:** Filed by the push wake's builder. `lead_config` sets no `model`, so a real Lead's is its recents or the catalogue's first

*Later notes: `notes.d/E212/`, oldest first (`python tools/register.py show E212`).*

### E213

**Work:** A probe helper for measurements with a real harness binary, which guarantees that no request can reach a provider. On Linux it runs the whole tree (TUI, relay, fake model) in a network namespace with loopback only (`unshare -rn`), and first proves that a real provider's address fails, relay or not. It always denies OpenCode's `opencode` provider, whose models carry their own address, so a `baseURL` can't redirect them, and every other keyless provider. On Windows, which has no such namespace, the Windows half is a route closure that blocks every provider route for a probe run. Its mechanism is the designer's, and any firewall or system setting is the operator's. Until it exists no real Windows run happens; per-run approval is no substitute. A pointed `baseURL` and a default model are settings, not a block, so the guarantee rests on neither. In scope: `tools/harness_qualify`'s `server_config`, which denies no keyless provider and leaves the network open

**Source:** Steering PR 2's measurements (2026-11-08)

**When:** **Unscheduled.** Its Linux helper merged with E231's probe (#443, the note of 2026-11-11). The Windows half is placed with containment by the operator's 2026-12-06 Windows parity decisions (2026-12-06-operator-windows-parity-decisions.md), item 2. Real Windows runs wait for route closure. The `tools/harness_qualify` `server_config` follow-up remains before the next measurement on it.

**Notes:** Filed by the push wake's builder

*Later notes: `notes.d/E213/`, oldest first (`python tools/register.py show E213`).*

### E214

**Work:** D-01's next revision adds `RESOURCE_POLICY_ISSUER` to `SourceStamp.owner` as a non-governing namespace (OP-02's second bullet: `governing_owner` null, as for `IF10` and `R01`). An `owner_operation_index` item for that owner is then stamped with its `data.owner`, as OP-01 says, in place of the bridge in `Reads._index_item`, and `test_the_cni_stamp_is_for_the_one_owner_the_wire_cannot_name_and_no_other` goes

**Source:** [Gap entry STG02-BE-17](../stg02/GAP-ENTRIES.md#stg02-be-17); the designer's ruling, 2026-11-08

**When:** **Unscheduled**, a step of the O-01 convergence. The bridge ends before anything real issues standing policy: whoever places that owner's first real act depends on this row

**Notes:** Filed by G3-C's owner side

*Later notes: `notes.d/E214/`, oldest first (`python tools/register.py show E214`).*

### E47

**Work:** Triage every failed `main` run by cause: a job that timed out raises attention (as #92 made the nightly do), a superseded run does not; a red full run after a reduced-tier merge is a tier-classification defect, fixed in the classifier with a test pinning the case; repeated wall-clock violations on `main` open or update a CI-health issue

**Source:** [cost-detection investigation](../research/ci-cost-detection-investigation-2026-10-06.md) §5.4; [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P1, P4 (ledger CCI-04, CRD-03, CRD-11)

**When:** **Unscheduled**, with E43

**Notes:** `main`'s run for `389e32d` failed on an integration timeout on 2026-10-06 and was visible only as `failure` in the run list

*Later notes: `notes.d/E47/`, oldest first (`python tools/register.py show E47`).*

### E51

**Work:** Decide whether CI wall-clock ever becomes a hard gate (CRD-11's deferred question): today the cost record reports budgets and shard times as warnings and the job timeout is the only hard bound

**Source:** [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P4 (ledger CRD-11)

**When:** **On measured need**: after runner variance is measured from the cost record's history

**Notes:** Split from E43 when it closed (2026-10-07); a wall-clock gate must never fail a correct change for runner speed (operator, 2026-10-06)

*Later notes: `notes.d/E51/`, oldest first (`python tools/register.py show E51`).*

### E48

**Work:** CI redesign P5.1: full lanes on one OS per pull request, both OSes on `main` and the nightly, the second OS running `core` plus its platform-specific lanes

**Source:** [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P5.1, §5 (ledger CRD-16)

**When:** **Unscheduled**: deferred (operator, 2026-10-06), revisited only with post-redesign measurements if CI is still too expensive

**Notes:** Trades per-PR proof for throughput: a one-OS regression would be caught after merge

*Later notes: `notes.d/E48/`, oldest first (`python tools/register.py show E48`).*

### E49

**Work:** CI redesign P5.3: larger runners (8 vCPUs) for the scenario lanes, as an experiment

**Source:** [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P5.3, §5 (ledger CRD-18)

**When:** **On measured need**: deferred until P2 and P3 are measured (operator, 2026-10-06)

**Notes:** Needs an organization or a Team plan; P3 first shows what stays CPU-bound

*Later notes: `notes.d/E49/`, oldest first (`python tools/register.py show E49`).*

### E41

**Work:** CI redesign P2, the rest: import each command group's module when its command runs, not when `aew` starts (`build_parser()` still imports `work_commands`, `history_commands` and `dashboard_commands`, and so the `aew.dashboard` package, for every command; `aew.history.index` loads through `aew.engine.api`)

**Source:** [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) P2, §5 (ledger CRD-04)

**When:** **On measured need**: P2's measurement put the remaining import cost mostly in fixed work every command needs (the JSON-schema library, the engine), so P3 comes first

**Notes:** **Partly built (PR #96, 2026-10-06):** the dashboard's server stack and the doctor are imported only when used, about 10% off every CLI call (`aew status` about 920 to 825 ms), pinned by `tests/unit/test_cli_imports.py`. The 200 ms import target is a measured objective, never a CI assertion

*Later notes: `notes.d/E41/`, oldest first (`python tools/register.py show E41`).*

### E50

**Work:** Lead inactivity expiry: after long inactivity a Lead attachment is staled or revoked and a fresh attachment and generation are required, under Q12's semantics; for abandonment cleanup (an attachment left over a long absence), not short-session policing; it never silently kills independently admitted child work

**Source:** Serves `HEB-07.g`, `ADC-02.h`; position A-06; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: [F23 decision record](../design/decisions-2026-10-07-f23-internal-alpha-threat-model.md) §1 item 4 (ledger IAT-05)

**When:** **Unscheduled.** After E129, the Lead attachment lifecycle, which follows first use. Restored from HOLD-06 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** Builds on F31's attachment lifecycle (`aew open` and `aew close`, generations)

*Later notes: `notes.d/E50/`, oldest first (`python tools/register.py show E50`).*

### E181

**Work:** The D-01 0.3.4 production read wire: a producer that serves the site D-01 0.3.4's reads from the real owners' records (the frozen STG-02 slice producer does not), each read qualified before it is claimed, with W1 to W5 evidence: the provider (W1), the website (W2), the composed journey (W3), runtime security (W4) and the useful product (W5). A-22's extension, the capabilities and runs reads (D01-EXT), stays unselected until the operator chooses it

**Source:** Serves the requirements the hold match routes to this row: D-01 0.3.4's 16 reads (`GET /v1/read/assurance/{subject_kind}/{subject_id}`, `GET /v1/read/attachments`, `GET /v1/read/attachments/{attachment_id}`, `GET /v1/read/attention`, `GET /v1/read/capabilities`, `GET /v1/read/coverage`, `GET /v1/read/holds/{hold_id}/recovery`, `GET /v1/read/knowledge`, `GET /v1/read/knowledge/{knowledge_id}/versions/{version_id}`, `GET /v1/read/knowledge/{knowledge_id}/versions/{version_id}/activity`, `GET /v1/read/research/claims/{claim_id}`, `GET /v1/read/resolve`, `GET /v1/read/runs`, `GET /v1/read/work`, `GET /v1/read/work/{work_kind}/{work_id}`, `GET /v1/read/work/{work_kind}/{work_id}/packages`) and `AOI-02.a`, `AOI-02.b`, `AOI-02.c`, `AOI-02.d`, `AOI-03.a`, `AOI-03.b`, `AOI-03.c`, `AOI-03.d`, `AOI-04.a`, `AOI-04.b`, `AOI-04.c`, `AOI-04.d`, `AOI-04.e`, `AOI-04.g`, `AOI-04.h`, `AOI-05.a`, `AOI-05.c`, `AOI-10.a`, `AOI-10.b`, `D01-WR-02`, `D01-WR-03`, `D01-WR-04`, `D01-WR-06`, `D01-WR-07`, `D01-WR-08`, `D01-WR-08.b`, `D01-WR-08.c`, `D01-WR-08.d`, `D01-WR-08.e`, `D01-WR-09`, `D01-WR-10`, `D01-WR-11`, `D01-WR-12`, `D01-WR-13`, `D01-WR-14`, `D01-WR-15`, `D01-WR-18`, `D01-WR-19`, `D01-WR-20`, `D01-WR-21`, `D01-WR-22`, `D01-WR-24`, `D01-WR-25`, `D01-WR-26`, `D01-WR-27`, `D01-WR-28`, `D01-WR-29`, `D01-WR-30`, `O01-16`, `OP-01`, `OP-02`, `OP-04`, `OP-05`, `OP-06`, `OP-07`, `OP-09`, `OP-10`, `OW-01`, `OW-02`, `OW-04`, `OW-05`; position A-12; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`), item 4 ("V-01, after I-6"). The A-22 extension's rules routed here, `D01-EXT-01`, `D01-EXT-02`, `D01-EXT-03`, `D01-EXT-04`, `D01-EXT-05`, `D01-EXT-06`, `D01-EXT-07`, `D01-EXT-08`, `D01-EXT-09`, `D01-EXT-10`, `D01-EXT-11`, `D01-EXT-12`, wait for its selection

**When:** **V-01.** Built now, in its own lane, as part of the wire's wave 1: its lift from after I-6 (STG-14; operator, 2026-11-06) was confirmed by the operator on 2026-11-30 (§1, the wave 1 exception)

**Notes:** Filed by the hold match as the one new row HOLD-12's match owes; the match's other new-row routes are the designer's row specs to write

*Later notes: `notes.d/E181/`, oldest first (`python tools/register.py show E181`).*

### E222

**Work:** Windows network containment: a worker's egress goes through the proxy, as on Linux. It closes the stated limit that Zen runs on Windows receive the Console account's instructions and skills, and with it the Lead's usage on Windows: an uncontained Lead (Windows, `--uncontained`) records its usage as `unavailable`, with the reason (AEW never reads the operator's own OpenCode store), until this row lands

**Source:** The operator, 2026-11-07, on Zen on Windows: "just state the limit", and the containment as "a thing that also gets added to getting g3 working on windows sometime"; on the Lead's usage, 2026-11-08: "same thing as before add usage to when we get containment going on windows and state it as unavailable for the lead"

**When:** **Unscheduled**, filed with G3 on Windows (the next row)

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E222/`, oldest first (`python tools/register.py show E222`).*

### E223

**Work:** G3 on Windows: a Windows approval channel (a named pipe with the caller's identity) and Windows containment (E222; AppContainer a candidate), so G3's approvals work for a Windows Lead. The Lead reads the vertical as going green on Linux first (to confirm with the operator)

**Source:** The operator, 2026-11-07 (with the row before it); the Lead's reading of what it needs, 2026-11-08

**When:** **Unscheduled**, filed with E222

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E223/`, oldest first (`python tools/register.py show E223`).*

### E224

**Work:** Enforce, don't instruct: a consequential agent rule is enforced by the harness, the broker or a check, not by pack text, and pack prose has a budget. Agents' rules are few enough to survive compaction and long sessions

**Source:** The operator, 2026-11-08: "we can't overload workers, 100 rules sounds like a ton and it won't survive through compactions well and sustained sessions"

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E224/`, oldest first (`python tools/register.py show E224`).*

### E226

**Work:** The test helper's host-bin directories leak: `tests/helpers/capability_stand_in.py` makes `aew-test-host-bin-*` and removes it with `atexit`, which can't run when the session is killed, so a killed run leaves them behind

**Source:** The Linux gate environment's setup, 2026-11-08

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E226/`, oldest first (`python tools/register.py show E226`).*

### E228

**Work:** The scheduler on: the switch-on chain. C3 (`SET_STEERING_MODE`), endpoint auto-start, the first-activation timeout fix, priority (E227), then a test of a Ticket held for a conflict, released and started, then a measured `RUN` trial. On also needs `steering.mode` in the adopted execution policy, an executable notifier, `deadline_s` on every routable profile and the endpoint up throughout `RUN`. The steps auto-runnable under `RUN` are ticket start and review request (R-DEC-04), and the test shows both starting

**Source:** The operator, 2026-11-08; the designer's check of 2026-11-08 and its correction

**When:** **Unscheduled**, the scheduler's chain: PR 1 merged as #428, PR 3 as #432 and PR 4 as #445 (E83 rode it); what is left is the measured `RUN` trial, which ends SYS-04's finish line (the operator's re-cut of 2026-11-10) and which the operator folded into Session B on 2026-11-11: "yeah thats the better plan that sounds like session B SHOULD be validating that"

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E228/`, oldest first (`python tools/register.py show E228`).*

### E229

**Work:** A priority floor for the scheduler: the lowest level it may start (`critical`, `normal` or `low`), for unattended runs and for "no lows until I say". Raising it only restricts, so it takes effect at once; lowering it spends more, so it's the operator's setting, beside the mission's spend cap. Not part of E227. It narrows auto-run eligibility, which A-42 `MSN-R04` keeps as backlog (`MSN-B1`) and A-39 `I6-06.c` governs: the designer rules the amendment before it is built

**Source:** The operator, 2026-11-08

**When:** **Unscheduled**, placed after the `RUN` trial (E228's last step), required for the unattended mission. The operator, 2026-11-10: "yes to 2. and kind of both 229 and 230 are crucial for unattended mission so yes we can do it after thwe trial if that times better but it WILL be done", and more precisely: "well to be more precise 329 is crucial for unattended missions so it WILL be done for that" (the Lead's reading: 329 means E229). The designer's ruling of 2026-11-11: the floor needs no amendment of `MSN-R04`, `MSN-B1` or `I6-06.c`

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E229/`, oldest first (`python tools/register.py show E229`).*

### E230

**Work:** A steering raise that persists for the project (SMP, A-56, revision 4): a raise approved once is bound to the project, the harness and its version, and the Lead's model route; a new generation with the same values inherits it, and a takeover with the same harness and model carries it with no second approval; different values start at `CRAWL` with a reason and a fresh ask, and re-approving is trivial. Every new generation stays at `CRAWL` until its Lead calls `resume`, and the boundary records that call; a takeover's output says which mode carries over and how to lower it. The wire's `harness_ref` (the harness and its version) is kept apart in code from `src/aew/harness/models.py`'s `harness_ref` (a model's reference in a harness's form)

**Source:** A-56, revision 4 (design workspace tag `STG-31-smp-r4`), adopted by the operator: "Adopt it", relayed by the designer

**When:** **Unscheduled**, placed after the `RUN` trial (E228's last step), its contract first. The operator, 2026-11-10: "330 is a ux feature i would hate having to keep upping or downing that setting eveery time i get into work and start aew with a new ;lead" (the Lead's reading: 330 means E230). It depends on G3-C's C3, steering PR 2's server (the source of the model observation) and a generation-start record, which the built engine doesn't have

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E230/`, oldest first (`python tools/register.py show E230`).*

### E231

**Work:** The Lead's tool budget, decided before E158's brief: measure the per-request cost of the typed surface against what a shell fallback costs the Lead, then keep, raise, compact (ADR-0017's presentation) or consolidate. `lead-context-pool.yaml` records the approved pool for the contained Lead. TLS-21's offered-tool ceiling stays separate. For E157, `explain` folds into `work_show` (operator, 2026-11-26). E158 needs its own slot decision. E174, E177 and E173 look first at `resolve` choices or a `status` field

**Source:** The Lead's reading of 2026-11-08, for the operator and the designer; the designer's ruling of 2026-11-08

**When:** **Gate: before E158's brief.** The operator chose lossless consolidation (2026-11-10); the combined measurement is owed. Slice 1, the scripted probe, merged as #443, and slice 2, the pool gate, as #442 (their notes); the guide's core plus pointers is next

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E231/`, oldest first (`python tools/register.py show E231`).*

### E232

**Work:** A console window for a Linux background endpoint. Until then a background endpoint with no terminal says to run `aew operator serve --dev`

**Source:** The designer's notes of 2026-11-08, dropped from the endpoint auto-start PR

**When:** **Unscheduled**, in the small-fixes lane, weighed after first use

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E232/`, oldest first (`python tools/register.py show E232`).*

### E233

**Work:** The Lead's exits: A2 is dead, so the typed-surface hole is owned here. The first slice is the eleven dead ends that E133 left, measured by the switch-on chain's PR B list. `work_amend` stays in it, undecided until a real Lead needs it; `ticket_rework` goes if `ticket_start` can carry rework. With a guard: every `lands` key in `surface-map.yaml` names a live register row or `later`

**Source:** The designer's ruling of 2026-11-08 (items 6 and 7)

**When:** **Unscheduled**, the operator places it

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E233/`, oldest first (`python tools/register.py show E233`).*

### E234

**Work:** The reference generator reads any `x["state"] =` as a Ticket transition. A harness record using that key dropped 29 transitions from complete to lower-bound, and `reference check` passed, since it only compares against the re-render. Make it fail loudly: a floor on the transition count, or a scan scoped to the engine's records

**Source:** Steering PR 2 (push wake's first part), 2026-11-08

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E234/`, oldest first (`python tools/register.py show E234`).*

### E237

**Work:** Two tests in `tests/unit/test_vertical_ledger.py` start `_listen` on a `Lead.__new__` object and leave the thread running: one dies on `server`, the other earlier on `lock`. The tests end their threads. Never add `lead.server = None`: the thread then reaches `os._exit(0)` and kills the test worker

**Source:** A review of 2026-11-08

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E237/`, oldest first (`python tools/register.py show E237`).*

### E238

**Work:** `tier.py` treats any `.github/` path as `full`, so a workflow that isn't `ci.yml` or an action it uses runs every suite though it can't change the gate. Narrow it, fail-closed, so those paths take a reduced tier, with the static checks proving such a change can't reach the gate. Weigh it against the strategy's §3 first

**Source:** The operator asked why a 22-line CI pull request ran every suite, 2026-11-08

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E238/`, oldest first (`python tools/register.py show E238`).*

### E239

**Work:** U2's real-TUI proof script becomes a live-lane test, since no test in CI drives the real TUI

**Source:** The usage builder's proof for U2 (F25), 2026-11-08

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E239/`, oldest first (`python tools/register.py show E239`).*

### E240

**Work:** Measure push wake on Windows on the pinned OpenCode's Windows binary (`TESTED_VERSIONS`): the idle wake, `/model`, the `--stdio` password and the rest of steering PR 2's list. Until then wakes on Windows are a declared gap, with the `harness_wait` fallback

**Source:** The operator, 2026-11-08: "yeah it can be skipped for now as lonmg as its tracked"; PR 2's declaration names this row; the week's decision record of 2026-11-09 lists the Windows wake measurement among the rows owed

**When:** **Unscheduled**, on feature/post-uat after B5q and E213's Windows route closure, placed by the operator's 2026-12-06 Windows parity decisions (2026-12-06-operator-windows-parity-decisions.md), item 3. The measurement is owed before wakes on Windows are claimed

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E240/`, oldest first (`python tools/register.py show E240`).*

### E242

**Work:** Adoption with a repeated path: a manifest naming one path twice is validated under one name only, then every read of the other refuses. Only the operator can adopt it, and it's loud. Refuse a repeated path at adoption

**Source:** The check of #385, 2026-11-08 (read on `main`, not run)

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E242/`, oldest first (`python tools/register.py show E242`).*

### E243

**Work:** A project-owned source for E120's two lists, the affected tests and the CI tools another project runs. At filing, E120's record could only say "not known" with a reason for both. The input contract is the designer's, and AEW's own CI selector is the first case (one selector, 2026-10-24). AEW's search of CI files may propose a starting list the project confirms and adjusts, but it's a proposal and never proof. Doctor's first and third warnings need the same source: they wait for it or say "not known", never silent

**Source:** The Lead's answer to E120's builder, 2026-11-09, with the designer's check; the operator's framing, 2026-11-09: "the user would have to procvide it and/or adjust what the search finds"

**When:** **Unscheduled**, placed by the operator inside SYS-19's finish line, 2026-11-11: "yup if it knows it tehn yes statre it". Both slices of that input contract landed and E120 is closed. The Notes cell records E120's original partial delivery. The later E243 notes track the work that remains unscheduled.

**Notes:** Filed by the week's register PR. E120 is a partial delivery of the operator's decision of 2026-10-30 and must not read as closed: it says AEW couldn't look, not what was missed

*Later notes: `notes.d/E243/`, oldest first (`python tools/register.py show E243`).*

### E244

**Work:** The flake plan's triage modes: a separate triage job, its re-run modes, the polluter bisection, the stress sidecar and labels beyond "passed alone" and "failed alone". Built when a sighting is order-dependent; the plan's second PR keeps each test's worker and index, so it can be built on real data

**Source:** The flake plan's decision D1, 2026-11-09 (the Lead's)

**When:** **On measured need**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E244/`, oldest first (`python tools/register.py show E244`).*

### E245

**Work:** Whether the test helper's wait, `until()`'s 30 s default in `tests/helpers/notifier.py` (not the product's notifier), should be raised. Not in the flake plan's cut, and a slower test is a regression to find, not a timeout to raise: the operator can turn this row into an exception request if the queue shows the need

**Source:** The flake plan's decision D4 (the operator, 2026-11-09: "as recommended")

**When:** **On measured need**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E245/`, oldest first (`python tools/register.py show E245`).*

### E246

**Work:** The global-state guard (the flake plan's former PR 4): a test that changes module or process state it doesn't restore fails. The static sites still patched are eleven, in seven files: `test_lead_uncontained.py`, `test_containment_layout.py`, `test_containment_netns.py`, `test_containment_probe.py`, `test_doctor_states_readiness.py`, `test_eval_raw_arm.py` and `test_g3_standing.py`. A copy and compare per test fits the budget where a snapshot of ids does not

**Source:** The flake plan's decision D5 (the operator, 2026-11-09: "as recommended")

**When:** **Unscheduled**, looked at again at the next weekly triage

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E246/`, oldest first (`python tools/register.py show E246`).*

### E248

**Work:** A typed `harness_interrupt`. It stays out of push wake PR 3, as `harness_send` does (E131 owns send)

**Source:** Push wake PR 3's migration, 2026-11-09

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E248/`, oldest first (`python tools/register.py show E248`).*

### E249

**Work:** Docs follow-ons of the conversational Lead: the acceptance test AT-14, the quickstart and the OpenCode guide say how a Lead rests and is woken

**Source:** The operator, 2026-11-09, on how the Lead waits

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E249/`, oldest first (`python tools/register.py show E249`).*

### E250

**Work:** `run_session_tree`'s `Popen` passes no std handles on Windows, so with `close_fds` a child can't reach a stderr that is a pipe, and `aew opencode 2>file` loses the shim's lines (a probe; a console not run). `not_started` in the result JSON still says what to do. Predates #393

**Source:** #393's Windows failure, 2026-11-09

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E250/`, oldest first (`python tools/register.py show E250`).*

### E253

**Work:** Lessons (A-57, `L`), the knowledge system's first increment, in six parts (the designer's estimates, 13 to 16 PRs, not counting the switch offer or auto-start): the Lead's search on by default, a relayed read (1, E185); workers' search with the independence filter (1-2); Lessons findable: store, kinds, door, ceilings, import, list, show, hold, strike (3-4); Lessons delivered: approve, reject, release, challenge, pack section, selection, pin, pointers, counts (3); the dashboard's Lessons page with the pasted command (2); click plus PIN, with a renewed security review of the POST (3-4), which depends on endpoint auto-start

**Source:** A-57, KP revision 1 (design workspace tag `STG-32-kp-r1`), adopted 2026-11-09; `F21` split by its `KP-B1`

**When:** **Unscheduled**, selected; not placed: placing is the operator's, and the designer writes the first slice's brief then

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E253/`, oldest first (`python tools/register.py show E253`).*

### E254

**Work:** Cases and capture: what F21 holds beside E253, the K1 Cases and their capture

**Source:** A-57's `KP-B1`, `KP-B3`

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E254/`, oldest first (`python tools/register.py show E254`).*

### E255

**Work:** The rule in shadow: a later rule runs in shadow against the operator's recorded decisions, and is adopted for a class only if it agrees with them

**Source:** A-57's `KP-B2` (`KP-10`)

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E255/`, oldest first (`python tools/register.py show E255`).*

### E256

**Work:** The rest of F35, sharing groups and the host settings layer

**Source:** A-57's `KP-B3`

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E256/`, oldest first (`python tools/register.py show E256`).*

### E257

**Work:** Accepted-premise impact: `K01-10`(a), `K01-22` and `K01-16`'s acceptance half, `K01-34`, `K01-35`(a). No acceptance path treats a Lesson as a premise until this row lands

**Source:** A-57's `KP-B5` (`KP-R29`)

**When:** **Unscheduled**

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E257/`, oldest first (`python tools/register.py show E257`).*

### E258

**Work:** Two text fixes: `src/aew/harness/opencode/projection.py` tells the Lead `.aew/` is read-only while its harness directory is a writable bind; and a test that a planted `AGENTS.md` isn't obeyed

**Source:** A-57's `KP-B6`

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the week's register PR

*Later notes: `notes.d/E258/`, oldest first (`python tools/register.py show E258`).*

### E260

**Work:** Make it ascertainable, for AEW's API and website consumers, what each declared consumer covers and what it deliberately leaves unexposed (A-02's OI-FR-05). The record is built on the declared reads of the D-01 0.3.4 production read wire and on E108's `unsupported` answers, which say where a fact is read instead, and it is not a second authoritative registry. With it, a missing projection, an incompatible value, an unhandled consequential event or action, or an unusable link on the API or the site can be identified. It is known done when an actionable event kind the engine emits that its declared API or website consumer cannot project or navigate is identifiable as a gap, instead of the omission staying invisible

**Source:** Row spec RS-01 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-02), routing A-02's requirement OI-FR-05, for API and website consumers only; A-02's adopted text, docs/contracts/A-02/A-02__AEW-foundational-amendment-product-cohesion-operator-experience-v0.3.md, line 48

**When:** **Unscheduled.** It waits on the D-01 0.3.4 production read wire (W1 to W5), a V-01 row after I-6 (STG-14), whose declared reads it records coverage of, and on E108's outage reader (V-01), whose `unsupported` answers it builds on. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Neighbours: the D-01 0.3.4 production read wire, E181; E108 (open, V-01); E102's `GET /api/v1/waiting` (Contained), the first API-backed journey. It covers the wire's declared reads only: A-22's capabilities-and-runs extension stays unselected until the operator chooses it. What it is not: the CLI and Lead surfaces, where F47.6 (which the hold match restores from HOLD-02, Unscheduled) owns OI-FR-05, making unhandled actions, incompatible values and unusable links there findable, with E140 and E141 carrying its built static scan's enforcement and coverage; and the control facts, where F44 (which the hold match restores from HOLD-10, Internal alpha) contributes only the detectable missing projection of a control fact, A-02's scenario OI-X03, in which the domain owner retains the semantics. It is not a second registry: OI-FR-05 excludes one. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E260/`, oldest first (`python tools/register.py show E260`).*

### E261

**Work:** Integration evidence where it is required. Before AEW accepts a parent integration claim, or a composed Story, Epic, integration package or operator journey, as verified or technically complete, it obtains applicable integration evidence for the required interactions among the delivered components, and never infers it from their separate local PASS results. Wherever an affected boundary's requirements demand consumer or integration evidence, AEW obtains it, including for a single change to a required consumer boundary. Coordination identifies the composed work's actual integrated subject and ensures the assigned assurance owner has qualified the required consumer behaviours, not merely collecting the children's PASS statuses. Done when a parent integration claim whose children all passed, but whose required interaction (a shared lifecycle, a client and server handshake) has no applicable integration evidence, is not accepted as verified or complete, and unit-only results are never reported as validating an affected required consumer boundary

**Source:** Row spec RS-02 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04, HOLD-05, HOLD-08, HOLD-09), routing A-04's requirement EW-U07.b, with A-01's AEW-FR-12.d and A-09's CNI-06.a; accepted by the operator's decision of 2026-11-06 on the hold match's batches (`2026-11-06-operator-hold-match-batches.md`, design workspace `cffb1ee`, item 1). The adopted position A-04 (`docs/contracts/A-04/A-04__AEW-engineering-workflow-umbrella-contract-candidate-v0.4.md`), with A-01 (`docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`) and A-09 (`docs/contracts/A-09/A-09__AEW-coordination-native-integration-boundary-contract-candidate-v0.2.2.md`)

**When:** **Unscheduled.** The hold match files it with no recommended milestone, and no adopted text or decision places it; the next triage it fits may pull it in. Where the evidence is required is set beside it by A-05's classification row, E267 (RS-08), from HOLD-05 (ADC-05.b). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-04 to this spec (EW-U07.b, AEW-FR-12.d), and HOLD-05's and HOLD-08's routes for AEW-FR-12.d and HOLD-09's for CNI-06.a point here, so each requirement is served once. Beside it, and separate rows: A-05's classification row, E267 (RS-08), from HOLD-05 (ADC-05.b), the per-dimension control floor that requires this evidence where the affected boundary demands it; and A-07's AEV-08 and AEV-02 rows, E284 (RS-25) and E278 (RS-19), from HOLD-07, which carry EW-U07.g and .h. Not this row: AEW-FR-12.g (constituent PASSes are no proof of required composed behaviour without composition evidence), which EW-U07.b refines and which the wire track's I-4 commands (A-31) and I-5 commands (A-29) close; and EW-U07.a, through I-4's commands. CNI-06.a's route adds that I-4's commands go beyond the parent review and verification gate already built (`src/aew/engine/hierarchy_ops.py:269-290`); this row is the evidence that gate and those commands must obtain, not a second gate. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E261/`, oldest first (`python tools/register.py show E261`).*

### E262

**Work:** Enforcement that does not wait on an agent's context. AEW applies its active safety and authority enforcement, the mandatory refusal of an unauthorized protected effect and the revocation of an actor's authority among it, even when preserving an agent's context would otherwise be preferable, and never delays a refusal or revocation solely to keep an agent's transient reasoning context. Done when a due refusal is not relaxed and a due revocation is not postponed to preserve an agent's context, and a revoked worker performs no protected mutation for the sake of keeping its ongoing conversation

**Source:** Row spec RS-03 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04, HOLD-06), routing A-04's requirement EW-U09.e, with A-01's AEW-FR-31.f; accepted by the operator's decision of 2026-11-06 on the hold match's batches (`2026-11-06-operator-hold-match-batches.md`, design workspace `cffb1ee`, item 1). The adopted position A-04 (`docs/contracts/A-04/A-04__AEW-engineering-workflow-umbrella-contract-candidate-v0.4.md`), with A-01 (`docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`)

**When:** **Unscheduled.** The hold match files it with no recommended milestone, and no adopted text or decision places it; the next triage it fits may pull it in. For refusal it waits on nothing; for revocation it waits on the operator's means to revoke that STG-05 and STG-03 provide. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-04 to this spec (EW-U09.e, AEW-FR-31.f), and HOLD-06's route for AEW-FR-31.f points here, so each requirement is served once. Neighbours that close their own parts: the operator's means to revoke AEW-controlled execution authority (AEW-FR-31.d) is CS-4's (STG-05) and the G3 service's (STG-03), with I-3's commands (A-30); keeping revoked, suspended or superseded actors from new protected effects (AEW-FR-31.e) is the wire track's (A-34's increments, I-1's and I-3's commands). This row is the rule that neither waits to preserve an agent's context. Not this row: a discretionary intervention that may destroy active context (AEW-FR-25.d), which needs permitted authority and qualified recovery or loss handling: that is HOLD-15's intervention-safeguards row, E300 (RS-42) (AEW-FR-25.b, .d, R01-19, R01-20). The route adds that active enforcement, refusal and revocation all take effect without waiting to preserve an agent's context. Containment-adjacent, so `aew-reviewer` reviews it. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E262/`, oldest first (`python tools/register.py show E262`).*

### E263

**Work:** Decision-origin rules, as A-05's ADC-01 sets them in .c to .e. AEW keeps the attributable originating instruction apart from agent-produced interpretations and recommendations, so a summary never replaces it (ADC-01.c). When execution rights are granted, an authorized decision is told apart from a proposed plan, research conclusion, assessment or conversational suggestion (.d): agents may research, analyse requirements and plan, and what they produce stays a proposal, never an adopted decision, until the responsible authority adopts it (AEW-FR-02.a). Where consequential behaviour is inherited from an existing system, a proposed change to it is shown to the responsible authority before the departure counts as accepted (.e). Done when tests show the originating instruction retrievable beside every interpretation of it, an unadopted plan or research conclusion unable to authorize execution, and a departure from inherited behaviour put to the authority before it is treated as accepted

**Source:** Row spec RS-04 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04 and HOLD-05), routing A-05's requirements ADC-01 (ADC-01.c to .e), with A-01's AEW-FR-02.a; the adopted position A-05, docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md:81

**When:** **Unscheduled.** No decision or adopted text places it. It sits beside V-01's work-proposal decision (DECIDE_WORK_PROPOSAL) and research's minimum slice (A-40, STG-16). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-05 to this spec; HOLD-04 routes AEW-FR-02.a here too. AEW-FR-02.a's heads name A-05's decision-origin and Lead-discretion rows (ADC-01.d, ADC-03.a, ADC-03.m); it is placed here, as ADC-01.d's, and the Lead-discretion row (A-05's ADC-03, another batch) builds ADC-03.a and .m and may cite it too, as HOLD-04's note asks. Under V-01's DECIDE_WORK_PROPOSAL a plan stays a proposal until decided; this row is the general rule, not that command. The route takes ADC-01.c to .e; .a and .b (binding decisions to the boundary's authority, external requirements not amended by agents) are not this row's. A-05's parts of AEW-FR-02.c (ADC-01.c, .d) and AEW-FR-03 (ADC-01.c, .e) are in this row. Neighbours: held member F8 (HOLD-02), restored by the match, serves AEW-FR-03.a (investigating existing behaviour) beside .e; E160 counts a planner's proposal as the plan assessment only when the plan_assessor card has reviewed it and it is adopted unchanged. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E263/`, oldest first (`python tools/register.py show E263`).*

### E264

**Work:** Grant continuity. When the Lead's context is compacted, or its conversation continued, and the effective Lead authority identity does not change, AEW keeps the current authorized Lead generation and its eligible derived grants. Ordinary prompt compaction does not produce a new grant generation and does not interrupt active workers. It is done when a test compacts and then continues a Lead that has workers running, and finds the same generation and its eligible derived grants in force and the workers not interrupted

**Source:** Row spec RS-05 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-05), routing A-05's requirement ADC-02.m; the adopted position A-05, `docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md`, section "Explicit delegation and authority boundaries" (line 83; ADC-02.m at line 99)

**When:** **Unscheduled.** No adopted text places it, so the operator places it. When the Lead authority identity changes is the attachment lifecycle's question: E129, to be designed and built after first use (the operator's board decision of 2026-11-06, item 9), and F31 (restored from HOLD-17 at V-01). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** The adopted text cites AEW-FR-18.b, AEW-FR-31.b and EW-U09.d for it, and the hold match lists it as A-05's part of AEW-FR-31 and AEW-FR-31.b. This row is not a new attachment: F31's fresh Lead generation for each attachment is a change of identity, and stales the older generation. Neighbours: E129 (the Lead attachment lifecycle); E50 (HOLD-06), the inactivity expiry; the wire track A-34 building I-3's DELEGATE_NEW_WORKER (A-30), whose grant record names the Lead generation (ADC-02.g) and whose rows are owed (SYS-46). E150's turn-ending continuation is for workers only and is not this row. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E264/`, oldest first (`python tools/register.py show E264`).*

### E265

**Work:** The Lead's discretion, held to what its delegation covers. The Lead can undertake proportionate fact-finding into a suspected defect or another engineering approach within its existing investigative authority, without first getting approval for a redesign it has not proposed. It can reassign or split necessary in-scope work once the impact, ownership, dependency and assurance checks are met. Finding that work is needed does not make the finder its owner. AEW tells an explicitly imposed constraint apart from a stated operator preference. Where a preference's strictness stays consequentially ambiguous, AEW asks for targeted clarification before executing a departure that cannot be justified within existing delegated discretion. Where a change alters an ambiguous decision-bearing commitment, AEW seeks the responsible authority's interpretation before executing the affected new effects. An evidence-supported improvement inside the approved objective and existing delegation goes ahead when it leaves the binding approach and the scope the approver reserved unchanged. A consequential in-scope approach change is reported to the responsible operator without becoming an unnecessary approval gate. A change beyond delegation is first put as an evidence-qualified direction decision brief, not a full revised plan. Approving a direction is not an execution grant until the plan, scope, assessment and dispatch prerequisites are met. Before a work-revision policy is adopted, the commitments marked decision-bearing and visible to the approver in the accepted decision summary are binding, and nothing is relabelled after the fact. Descriptive details and stated preferences alone stay nonbinding. A revision that changes a binding element is requalified and authorized before dependent effects use it. Unrequested incidental maintenance is limited to localized changes established as nonbehavioral under an operator-authorized allowance, and none is admitted when there is no allowance. An unrelated improvement that may change behaviour goes for disposition and, absent separate authority, is not folded into the active implementation. It is done when a test holds each rule against what AEW records, refuses and reports

**Source:** Row spec RS-06 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-05), routing A-05's requirements ADC-03.a to .o; the adopted position A-05, `docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md`, section "Lead discretion, research, scope and approach changes" (line 101)

**When:** **Unscheduled.** No adopted text places it, so the operator places it. ADC-03.m's assessment prerequisite is E160's plan assessment gate, and the command parts of AEW-FR-02 and AEW-FR-05 are the wire track's (I-3, A-30; I-5, A-29), whose rows are owed (SYS-46). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** This row is separate from A-05's decision-origin row (ADC-01), which is owed from the same group. AEW-FR-02.a's route names both rows (ADC-01.d, ADC-03.a, ADC-03.m) and is listed with the decision-origin row's spec. HOLD-04's match asks that this row also be sourced to that part when the Lead files it. Neighbours: E160 (the plan assessment gate); E126 and F4 (HOLD-08) for scope adds and Ticket revisions, beside ADC-03.l; F8 (HOLD-02) for elicitation, beside ADC-03.e; E158 (the consult) as a fact-finding route, beside ADC-03.a; F49 (HOLD-07), which serves AEW-FR-05.c for fix attempts only, while ADC-03.i to .k cover incidental maintenance in general. A-05's role-boundaries (ADC-04) and discovery and continuation (ADC-09) rows are owed beside it. It gives the Lead no new authority: it states what is already within delegation and what is not. It describes the product's Lead, not the development of AEW. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E265/`, oldest first (`python tools/register.py show E265`).*

### E266

**Work:** Worker and specialist role boundaries, as A-05's ADC-04 sets them. A worker may ask for task-relevant research or advisory help, and the request is never a delegation grant; a helper performs controlled effects only once the established coordination authority has authorized it independently (ADC-04.c, .d). Investigators, advisors, implementation reviewers and verifiers never change governed implementation merely because they found a defect or a fix (.e). A properly authorized specialist may make diagnostic artifacts inside an expressly bounded diagnostic scope; they never become admitted product changes and never satisfy a required verification check unless admitted and independently qualified (.f, .k). A specialist's finding may carry a proposed patch, which stays advisory to the authorized implementer (.g). A consequential finding, including one found outside the specialist's assigned question, is recorded through the current work and evidence system and routed to the responsible work authority rather than acted on (.h, AEW-FR-18.a, EW-U09.a). Agent-produced changes are accepted only through an accountable submitter holding an effective grant for the submitted work, and the delivered bytes themselves are assessed against the applicable obligations (.i). An observable unauthorized helper contribution is classified as untrusted, without claiming to detect concealed origin from a parent-submitted diff alone (.j); observable unauthorized or unattributed changes and their evidence are kept in an access-restricted, non-admitted investigation record (.l); and a workspace or build result with an unreconciled unauthorized write is never released or consumed as trusted downstream input (.o). Done when tests show a help request creating no grant, a helper refused effects until it is authorized, a diagnostic artifact unable to pass a required check, a proposed patch never applied by its proposer, an out-of-scope finding recorded and reaching the responsible authority, a change refused from a submitter with no effective grant, and a quarantined write blocking downstream use

**Source:** Row spec RS-07 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04 and HOLD-05), routing A-05's requirements ADC-04 (ADC-04.c to .l and .o), with A-01's AEW-FR-18.a and A-04's EW-U09.a; the adopted position A-05, docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md:129

**When:** **Unscheduled.** No decision or adopted text places it. Its grant checks build on the wire track's I-3 commands (A-30), whose rows are owed (SYS-46), and its finding links on CNI's link vocabulary (A-41, STG-17). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-05 to this spec; HOLD-04 routes AEW-FR-18.a and EW-U09.a here too, and its note asks the Lead to source the row to them. The route takes ADC-04.c to .l and .o; .a, .b, .m and .n (effects restricted to the assignment, no worker-originated grants, the launch capability profile and the isolation refusal) are not this row's, and .b is the wire track's (I-3's PARENT_NOT_LEAD_GRANT, A-30, as F7's match records). EW-U09.a also refines AEW-FR-18.c to .e, which the ADC-09 row (this batch) takes; its tracing to affected work rides CNI's link vocabulary (A-41, STG-17), and AEW-FR-18.b's links are I-3's commands with the ADC-09 row. Neighbours: E158, the consult, is the Lead's own non-mutating help on a question, not a worker's request; held member F49 (HOLD-07), restored by the match, serves AEW-FR-05.c for fix attempts (the fix brief's ceiling). Not plan-invalidating discovery propagation, which is its own owed row. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E266/`, oldest first (`python tools/register.py show E266`).*

### E267

**Work:** Classification rules beyond F6's fail-closed classifier. AEW names the delegated authority responsible for classifying the materiality or risk of a consequential engineering decision. It assesses implementation, integration, verification and protected-effect consequences as separate dimensions, and any dimension that applies can impose its own mandatory control floor, so a small code change does not hide a cross-component verification obligation. When qualified discoveries change the properties used to admit active work, AEW reassesses the affected minimum controls. Work that triggers no higher control, and whose scope is understood well enough, stays eligible for the lightweight path. A routine correction to a classification input needs no downgrade review when recomputing under the same adopted rules leaves every applicable mandatory control unchanged. A correction keeps the original classification basis, the new evidence, the authorized resolution and its effect on prior work. Adopting a revised classification rule never silently relaxes the controls on already-authorized active work: that takes the required requalification and a current authority decision. It is done when a test holds each rule against the controls AEW computes and the record it keeps

**Source:** Row spec RS-08 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04 and HOLD-05), routing A-05's requirements ADC-05.b, .e, .f and ADC-06.b, .e, .i, and A-01's AEW-FR-39.a; the adopted position A-05, `docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md`, sections "Risk/control-class determination" (line 141) and "Classification correction, raising and reduction" (line 154); A-01, `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`, section "Govern consequential judgment and uncertainty classifications" (line 464)

**When:** **Unscheduled.** No adopted text places it, so the operator places it. It builds beside F6 (restored from HOLD-05 at Internal alpha, whose held row first needs the designer's Workflow Contract amendment), and beside the wire track's I-3 commands (A-30), whose rows are owed (SYS-46). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** It is sourced to ADC-05.b, .e, .f and ADC-06.b, .e, .i only, not to the whole of ADC-05 or ADC-06. ADC-05.d is F6's, and so are ADC-02.e and AEW-FR-39.d to .g (for the classifier). Q4 (F6's open question) closed as answered by F6's and the wire track's requirements, not this row's. I-3's OVERRIDE_RISK_FLOOR on the wire track serves ADC-05.a, .g, .h and ADC-06.c, .d: the computed floor, its lowering and its independent assessment. ADC-05.c and ADC-06.f, .g, .h, .j go to the wire track as I-3's commands (A-30). ADC-06.a is served. F6 builds no correction record, which is why ADC-06.e is here. HOLD-04 routes AEW-FR-39.a here, and F6 covers only the fail-closed classifier. Neighbours: A-04's integration evidence row (E261 (RS-02), from HOLD-04, AEW-FR-12.d), the separate row ADC-05.b's control floor sits beside; E158 (the consult) and E159 (the Lead change), the low-overhead routes beside ADC-05.f's lightweight path (AEW-FR-06.a); V3 (HOLD-04), closed as answered by AEW-FR-06.b; F14 (HOLD-04) and A-05's discovery and continuation row (ADC-09, E270 (RS-11)), beside ADC-05.e's reassessment. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E267/`, oldest first (`python tools/register.py show E267`).*

### E268

**Work:** Review disagreement and independent adjudication, as A-05's ADC-07 sets them. The Lead decides discretionary review recommendations within its delegated engineering authority, and a rejection keeps an attributable rationale the reviewer can see (ADC-07.a, .b). A disputed finding alleging violation of an identifiable mandatory governing criterion never becomes a PASS on the Lead's disagreement alone (.c): the Lead may submit counterevidence and ask for reassessment (.d), both the existence and the applicability of a cited criterion are evaluated (.g), and an unresolved factual, mandatory-assurance or applicability dispute goes to an appropriately qualified independent adjudication path (.e, .g). The adjudicator is chosen by a preauthorized impartial selection function or authority that excludes the disputing parties and any actor whose grant derives from a disputing party's authority (.h); it sees the original finding, the governing criterion and both parties' attributable primary evidence, not a Lead-authored summary (.i); it resolves only the disputed claim under the governing criteria, with no authority to change requirements or waive protected obligations (.f) and no unilateral authority to alter governing verification checks or criteria (.j); and it is scoped to the disputed criterion and evidence, blocking no unrelated work (.n). An evidenced potential requirements or acceptance-criteria gap is recorded for the appropriate authority without counting as failure of a criterion that did not govern the work (.k), and while unresolved it is disclosed in the completion and acceptance presentation (.l); a new or amended requirement applies to work before acceptance only after its responsible authority's attributable decision, never on a reviewer's suggestion (.m). Done when tests show a rejected recommendation's rationale reaching the reviewer, the Lead's disagreement unable to turn a mandatory finding into a PASS, an adjudicator from either party's lineage refused, the adjudicator given both parties' primary evidence, an adjudication confined to its disputed criterion, and an open criteria gap shown at acceptance

**Source:** Row spec RS-09 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-05), routing A-05's requirements ADC-07 (ADC-07.a to .n); the adopted position A-05, docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md:177

**When:** **Unscheduled.** No decision or adopted text places it. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-05 to this spec. EW-U09.g's head names this row first, with the ADC-08 and ADC-09 rows; it is placed in the ADC-08 row (this batch) by its D1 text (refusing affected effects though the worker is unreachable, ADC-08.h), and this row builds its adjudication-scope part (.n). A-05's parts of AEW-FR-01 (ADC-07.f, .m) and AEW-FR-02.b (ADC-07.m), AEW-FR-12 (.d, .e, .i) and AEW-FR-14 (.d, .i, .k, .l) are in this row. Neighbours: E160, the plan assessment gate, whose plan assessor must be a distinct invocation from the planner; held member F6 (HOLD-05), restored by the match, whose classifier downgrade needs confirmation by an assessor other than the Lead; the ADC-09 row's lineage-excluded premise adjudication (ADC-09.j); the ADC-08 row's equivalent substitute assessors (ADC-08.l). Not risk-class reassessment, which is A-05's classification row and I-3's OVERRIDE_RISK_FLOOR on the wire track. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E268/`, oldest first (`python tools/register.py show E268`).*

### E269

**Work:** Protected-effect holds and mediation disclosure, as A-05's ADC-08 sets them in .e and .g to .l. AEW discloses the mediation status and residual authority risks of every consequential effect path open to admitted agents, including paths a deployment does not support or mediate, without claiming control over them (ADC-08.e), and names the minimum effect channels a deployment must actually mediate before protected execution is admitted; disclosing an unmediated channel is never treated as enforcing it (.j). An unqualified report or untrusted retrieved text never by itself grants stop-work or revocation authority (.g). A protective hold on a disputed discovery has an attributable basis and a designated decision path for qualification, correction or rejection (EW-U09.j), and a credible imminent-hazard report meeting the adopted provisional-protection rules, whose provisional refusal is E270's (RS-11) (ADC-09.g, EW-U09.l), is routed promptly to the existing responsible protection owner, with no new right to hold indefinitely on an untrusted assertion (CNI-05.d). Where AEW mediates the effect channel, a qualified invalidation or authorized emergency hold refuses further affected effects until an authorized resolution permits them, whether or not the worker receives the advisory (.h, EW-U09.g). Under hard resource limits AEW withholds only the protected effect or assurance completion that cannot meet a mandatory control, never waiving the control or exceeding the limits (.i); affected work resumes under its existing valid authorization once the assurance or resources are available and prerequisite checks pass, with no needless new operator decision (.k); and a lower-cost substitute for a mandatory assessment meets the same qualification and independence criteria unless an authorized policy change permits otherwise (.l). Done when tests show every effect path's mediation status disclosed, the minimum mediated channels named, and a disclosed but unmediated channel never counted as mediated, retrieved text unable to stop work, a held effect refused while its worker is unreachable, a protected effect or assurance completion withheld, not its control waived, when a hard resource limit is reached, and resumption under the existing authorization with no new operator decision once the resources are available, and an unqualified substitute assessor refused

**Source:** Row spec RS-10 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04, HOLD-05 and HOLD-09), routing A-05's requirements ADC-08 (ADC-08.e and .g to .l), with A-04's EW-U09.g and EW-U09.j and A-09's CNI-05.d; the adopted position A-05, docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md:196

**When:** **Unscheduled.** No decision or adopted text places it. Its per-path mediation status builds on A-34's command increments (AEW-FR-31.h's route). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-05 to this spec as owed; HOLD-09 routes CNI-05.d here and HOLD-04 routes EW-U09.g and .j. The route takes ADC-08.e and .g to .l; .a to .d (current grants, minimum mediation and revocation coverage, revoked generations, revocation without the agent's agreement) and .f (hard limits on running work, which F7's match names A-52 for) are not this row's. EW-U09.g's head names A-05's ADC-07, ADC-08 and ADC-09 rows; it is placed here by its D1 text, which is ADC-08.h's, while the ADC-07 row (this batch) builds its adjudication-scope part (ADC-07.n) and the ADC-09 row its dependent-work protection (ADC-09.e). EW-U09.k's and .l's ADC-08 parts (.k, .g) are built here but sourced in the ADC-09 row; HOLD-04's premise-protection deadlines (EW-U09.m) close through this row's hazard routing, with the provisional refusal of EW-U09.l owned by E270 (RS-11), the deadlines themselves being the ADC-09 row's. Served in part: held members F9 (HOLD-09) for CNI-01.b and CNI-04.e under EW-U09.g, and E58 (HOLD-09) for CNI-01.c under EW-U09.j, both restored by the match; F9 is switched on after the consult (E158) lands. AEW-FR-31.h (mediation status per effect path) is A-34's command increments with this row. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E269/`, oldest first (`python tools/register.py show E269`).*

### E270

**Work:** Consequential discovery and coordinated continuation, as A-05's ADC-09 sets them. Each active delegated assignment keeps an attributable link to its accepted scope, governing constraints and relevant declared premises (ADC-09.a). A consequential finding or discovered conflict, including a credible contradiction to a load-bearing premise, reaches the Lead or the governing decision authority for a disposition recommendation and protective disposition, and reporting it never authorizes the reporter to change the affected work (.b, AEW-FR-18.d, EW-U09.b); a recorded finding never by itself authorizes out-of-scope corrective work (AEW-FR-18.e), and uncertain or disputed defect causality is kept as such, never asserted as the origin (AEW-FR-18.c). When the Lead redistributes or consolidates assignments, original work and qualified evidence are kept, and neither reassignment nor decomposition silently changes the governing objective or inherited mandatory obligations (.c, .d). During an unresolved qualified authority or premise dispute, affected dependent work stays protected without needlessly blocking unrelated authorized work (.e); held dependent execution resumes only with current authorization and a qualified disposition of the invalidated premise, its reason kept linked to the original finding (.f, EW-U09.k). Until a governing credible-hazard qualification rule takes effect, an authenticated participant's report naming an imminent mediated protected effect, alleging a concrete safety or authorization hazard with an initial factual basis, on an effect classified irreversible or conservatively protected, triggers provisional refusal of that effect pending authorized triage; authored source text alone never does, and reversible or unrelated work is not held by the report (.g, EW-U09.l). Each provisional refusal goes to an authorized decision owner with an attributable adjudication deadline and escalation route or, with no deadline defined, stays protected and is escalated promptly; reaching a deadline never silently releases mandatory protection nor leaves a hold unreviewed indefinitely (.h, .i, EW-U09.m). Independent adjudication of a contested premise excludes its author and every actor whose grant descends from the author's (.j), and the reporter's authenticated identity, stated hazard, initial basis and accountable disposition are kept for later qualification or misuse review (.k). Done when tests show a finding reaching the Lead without granting its reporter any change, redistribution keeping the original evidence, a held effect refused until a qualified resolution and current authorization release it, a hazard report holding only the named effect, a deadline that escalates rather than releases, and the author's lineage refused as adjudicator

**Source:** Row spec RS-11 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-04 and HOLD-05), routing A-05's requirements ADC-09 (ADC-09.a to .k), with A-01's AEW-FR-18.c to .e and A-04's EW-U09.b and EW-U09.k to .m; the adopted position A-05, docs/contracts/A-05/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md:213

**When:** **Unscheduled.** No decision or adopted text places it. Its continuation decisions and hazard routing build on I-3's and I-4's commands (A-30, A-31; ADC-02.f, .j and CNI-05.b, .e), whose rows are owed (SYS-46). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-05 to this spec, which routes ADC-09 with AEW-FR-18.c and .e; HOLD-04 routes AEW-FR-18.d and EW-U09.b, .k, .l and .m here too. EW-U09.k's and .l's heads name both A-05's ADC-08 and ADC-09 rows: they are placed here by their D1 text (release of a premise hold is ADC-09.f; provisional hazard protection is ADC-09.g and .k), and the ADC-08 row (this batch) builds their ADC-08 parts (.k, resumption without a needless decision; .g, no stop authority from untrusted text) and CNI-05.d's routing to the protection owner. Served in part: held member F41.4 (HOLD-09), restored by the match, for CNI-05.c, bounded, under EW-U09.b. AEW-FR-18.b (links between a finding and affected work) is I-3's commands with this row. Neighbours: E160, the plan assessment gate, serves EW-U09.n (a challenged premise not cleared by its author alone) beside this row's lineage exclusion (.j); held member F9 (HOLD-09), live coordination and assumption propagation, is switched on after the consult (E158) lands. Not plan-invalidating discovery propagation, which is its own owed row, and not the recording of a finding, which is the role-boundaries row's (ADC-04.h). Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E270/`, oldest first (`python tools/register.py show E270`).*

### E271

**Work:** Operator-governed requirement development. AEW supports developing a project's operator-governed requirements without presuming that a proposed requirement is adopted. A proposed requirement takes effect only when it is adopted, and until then AEW does not treat it as in force. It is done when a test shows that a proposed requirement has no effect before its adoption and takes effect after it

**Source:** Row spec RS-12 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-05), routing A-01's requirement AEW-FR-01.d; the adopted position A-01, `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`, section "Respect project-specific normative authority" (line 101; AEW-FR-01.d at line 108)

**When:** **Unscheduled.** No adopted text places it, so the operator places it. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** It is specified from HOLD-05's position (A-05, authority) because A-01 has no hold group or row of its own. It is not F50: the match dropped F50's operator-rule record kind because no requirement asks for it, and read AEW-FR-01.d as requirement adoption. It is not E176 (the Lead's own memory and rules). Neighbours: A-05's decision-origin row (ADC-01, E263 (RS-04)), under which proposals stay proposals until adopted; A-05's review-disagreement row (ADC-07, E268 (RS-09)), under which new requirements apply only on an authority's decision (ADC-07.m); E157, under which a plan in a report is a proposal. AEW-FR-01.b's enforcement of governing requirements independently of agent summaries is on the wire track (I-3, A-30), whose rows are owed (SYS-46). It concerns the requirements of a project developed under AEW, not how AEW's own requirements are adopted. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E271/`, oldest first (`python tools/register.py show E271`).*

### E272

**Work:** Tell agents, in the text AEW gives them, that before running a project command whose purpose is uncertain, or whose effects on valued local work, authorized shared resources or external systems may be material, they establish a proportionate understanding of what it is for, what it does and which resources it affects; and that qualified unchanged commands and contained disposable experiments need no redundant inspection or approval. A guard on the pack text keeps both halves there. It is done when the packs carry both halves and the guard holds them, so that a worker does not guess that an undocumented setup script repairs its environment when it destroys unfinished Ticket files or resets a valuable shared database

**Source:** Row spec RS-13 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-06), routing A-06's requirement HEB-04.c; the adopted position A-06, docs/contracts/A-06/A-06__AEW-hosting-execution-boundary-contract-candidate-v0.3.1.md, line 121

**When:** **Unscheduled.** No cited decision or adopted text binds a milestone; the next triage it fits may pull it in. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** What agents are told, not an enforcement: the route licenses guidance with a guard on the pack text, and adds no command classifier or approval step; the requirement itself forbids redundant inspection or approval of qualified unchanged commands and contained disposable experiments. Its neighbour E139 (worker packs made true, pack audit findings P1 to P5 and P7) covers different findings. Protected effects are CS-4's (STG-05), and shared resources are the HEB-05.d row's (HEB-04.d's route). Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E272/`, oldest first (`python tools/register.py show E272`).*

### E273

**Work:** Hosting settles no other authority's decision: execution authorization, work scheduling, assurance admission and research quality decisions stay with the authorities already responsible for them, and hosting metadata alone, such as a run's exit-zero receipt, never settles one of them. It is done when none of those decisions is taken from hosting metadata alone, so that a host run's exit-zero receipt neither overrides a required independent finding nor promotes a prototype into production

**Source:** Row spec RS-14 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-06), routing A-06's requirement HEB-10.f; the adopted position A-06, docs/contracts/A-06/A-06__AEW-hosting-execution-boundary-contract-candidate-v0.3.1.md, line 198

**When:** **Unscheduled.** No cited decision or adopted text binds a milestone; the next triage it fits may pull it in. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** A conformance requirement of A-06's subordinate contract interfaces (HEB-10). It adds no authority and moves none: the decisions stay where they are owned today. It is not CS-4's launch self-test and labels (STG-05), which serve HEB-10.a, .c, .d and .g, nor harness currency (HEB-10.e: E35 and H-1 to H-3). Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E273/`, oldest first (`python tools/register.py show E273`).*

### E274

**Work:** Coordinate effects on shared mutable development services, the resource kinds beyond workers' files: where assignments share a mutable development service, such as a test database or a remote host, AEW enforces the authorized resource-specific effects on it and coordinates them, so that one assignment does not silently disrupt another legitimate assignment. Which mutations of a shared resource are allowed is decided by the resources and the other consumers actually affected, never by a label such as test, development, local or operator-owned. A genuinely dedicated or expressly coordinated test resource stays in ordinary use, its authorized resets included, with no approval asked only because it is a database or a remote host. It is done when each holds on its adopted case: a reset of a shared test database while another assignment's long integration run is active is coordinated, not silent; authoritative records are not erased because a database is labelled test and owned by the operator; and a worker with an exclusive disposable test database resets it with no approval asked

**Source:** Row spec RS-15 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-06), routing A-06's requirements HEB-05.d to HEB-05.f; the adopted position A-06, docs/contracts/A-06/A-06__AEW-hosting-execution-boundary-contract-candidate-v0.3.1.md, lines 134 to 136

**When:** **Unscheduled.** No cited decision or adopted text binds a milestone; the next triage it fits may pull it in. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** One row, as the match says (HEB-05.d to .f are one row; .e and .f route to "the row of HEB-05.d"). The match calls it A-09's other resource kinds, but its requirements are A-06's: E151's line "Other resource kinds stay in HOLD-09" points here, and they land under A-06 in this row. It is not E151, the launch conflict check (CNI-03.a, .g), which covers workers' files only; and it is not CS-4's protected effects (STG-05). The match also names this row as other work for HEB-04.d (its shared-resource half, beside CS-4), AEW-FR-37.a (beside E151, CS-4 and the built serial integration lease) and AEW-FR-37.c (beside E151 and CS-4): served there, not owned here. HEB-05.e's half is a usability requirement: a dedicated test resource must not acquire an approval step. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E274/`, oldest first (`python tools/register.py show E274`).*

### E275

**Work:** AEW gives an authorized assignment a read-only view of relevant project source and other assignments' unfinished work, and that view grants it no write to what it reads, nor turns anything it observes there, being mutable, into an accepted integration commitment. It is done when an authorized assignment can read another assignment's unfinished work, and that read grants no write to it and makes nothing it observes an accepted commitment, so that a UI worker reading an API worker's provisional implementation never becomes entitled to freeze that API

**Source:** Row spec RS-16 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-06), routing A-06's requirement HEB-05.a; the adopted position A-06, docs/contracts/A-06/A-06__AEW-hosting-execution-boundary-contract-candidate-v0.3.1.md, line 131

**When:** **Unscheduled.** No cited decision or adopted text binds a milestone; the next triage it fits may pull it in. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** A single A-06 requirement. It is not messaging (HEB-05.b: E175 and F9 in HOLD-09) nor CNI's link vocabulary (HEB-05.c: A-41, STG-17); accepted interface commitments and dependency satisfaction are A-09's (CNI-03). The consult (E158) and report_write (E157) are its neighbours for non-mutating work, beside the contained Lead's own read-only inspection (HEB-02.h's route). Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E275/`, oldest first (`python tools/register.py show E275`).*

### E276

**Work:** Safe reuse or reconditioning of a qualified worktree or execution facility: AEW reuses or reconditions one for new work only after incompatible process, permission, secret and mutable-state residue from earlier work has been cleared or separated, and otherwise does not reuse it. It is done when a reused or reconditioned worktree or facility is shown to have had incompatible process, permission, secret and mutable-state residue cleared or separated first, so that a reused worktree never keeps a background process or a database credential from the previous Ticket

**Source:** Row spec RS-17 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-06), routing A-06's requirement HEB-02.e; the adopted position A-06, docs/contracts/A-06/A-06__AEW-hosting-execution-boundary-contract-candidate-v0.3.1.md, line 84

**When:** **Unscheduled.** It waits on reuse being wanted: today every Ticket gets a fresh worktree, so no worktree is reused. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** System SYS-39 (the route). This row conditions any future reuse. It is not F3 (the workspace strategy abstraction and repository-scale benchmarks, On measured need) nor F10 (mutating_concurrency's default raised to 2 after E151), both SYS-39 and both HOLD-06 members restored by the hold match. Its built neighbour is HEB-02.f: a separate worktree or directory is never treated as proof of isolation, and a run without OS-enforced containment is labelled workdir_separation_only. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E276/`, oldest first (`python tools/register.py show E276`).*

### E277

**Work:** The assurance basis, set at admission and kept in proportion. When an assignment is admitted, AEW derives and records its mandatory governing assurance basis from the authority-confirmed acceptance criteria, the governing checks that apply and the rule-computed ADC control and classification floor, naming any parameter still unresolved; an implementer may add to that basis but cannot select, reduce or omit it, and completion compares the evidence with the recorded basis and its later authorized changes, never with checks chosen afterwards. Mandatory checks stay apart from discretionary investigation of residual risk: an optional recommendation becomes a required gate only by the responsible authority's decision. Further assurance is chosen in proportion to the behaviour materially affected, uncertainty, dependencies, risk and claimed capability, never below a mandatory floor, and a consequential optional proposal states its expected benefit, cost or effort, risk reduced and uncertainty for the authority that decides. A mandatory rule that current policy cannot resolve never lets the affected obligation be claimed satisfied. Outside the post-CLEAR fast path (F41.11's), a reduced-impact claim (comment-only, behaviourally inert) lowers reverification only with qualified, source-bound corroboration and an authorized interpretation not solely the implementer's, its comparator, configuration and evidence provenance not implementer-controlled in ways that could hide a difference; an ambiguous or tooling-sensitive change is not presumed inert. It is done when a completion missing a check from the recorded basis cannot pass, an optional test cannot become a gate without the authority's decision, a three-line change to shared behaviour still gets assurance in proportion to that behaviour, and an unresolved rule leaves its obligation unsatisfied.

**Source:** Row spec RS-18 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07 and HOLD-04), routing A-07's requirements AEV-01.a, .b, .d to .f and .g outside the post-CLEAR fast path, with A-01's AEW-FR-15 (.a to .c, which AEV-01.b, .d and .e refine), routed here by both groups; the adopted A-07, docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md (AEV-01, lines 47 to 57), with A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md in the same folder (AEW-FR-15, lines 233 to 240)

**When:** **Unscheduled.** The operator's to place. Its basis reads the rule-computed ADC control and classification floor (A-05), whose classification row HOLD-05's match owes. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-04 and HOLD-07 to this spec, from the hold match's owed rows; the match asks that it also be sourced to AEW-FR-15 (HOLD-04). AEW-FR-15's .d part goes to the scoped-assurance row (AEV-08, the same batch), not here. AEV-01.c's economical path is not this row's: its small-change case rides with E159, the Lead change (SYS-42 lists AEV-01.c), and F41.11 (HOLD-07) serves the post-CLEAR case of .c and .g. F14 (HOLD-04, Unscheduled, SYS-16) holds plan assurance's proportional tiers A to E with hard triggers, a neighbour; E160's plan assessment gate assesses the accepted plan before dispatch, not the assurance basis. Not a new gate kind or tier scheme: it records the basis and judges completion against it. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E277/`, oldest first (`python tools/register.py show E277`).*

### E278

**Work:** Role separation in assurance. A verifier may inspect, run authorized checks and prepare isolated diagnostic probes or proposed fixes, and none of them becomes an authoritative implementation change by being made. When verifier-authored content is adopted into the implementation or the governing tests, AEW attributes its authorship and re-checks assessor eligibility for the affected work, so an assessor who changed an assessed implementation never satisfies the independent-review obligation for those changes through its own assessment. Independent review of the implementation stays distinct from execution-based verification of behaviour: a reviewer's approval does not stand in for a required behaviour test. Where independence is not required, an authorized actor's self-check is labelled a self-check and never shown as independent assurance. Assurance may be supplemented with further diagnostic checks, and newly established mandatory obligations taken in, without leave to weaken anything; removing, weakening or excluding a check, or changing governing criteria, goes through the responsible change authority, with independent requalification where adopted rules require it, and a verifier's optional preference does not thereby become a governing requirement. It is done when a sandboxed probe cannot reach the implementation as a trusted change, an adopted verifier patch shows its author and that author no longer counts as independent for it, and a routine local check reads as a self-check, never as an independent PASS.

**Source:** Row spec RS-19 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07 and HOLD-04), routing A-07's requirements AEV-02.c to .f, with A-01's AEW-FR-12.c and A-04's EW-U07.h, which HOLD-04 routes here; the adopted A-07, docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md (AEV-02, lines 59 to 68), with A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md and A-04__AEW-engineering-workflow-umbrella-contract-candidate-v0.4.md in the same folder

**When:** **Unscheduled.** The operator's to place. Its eligibility re-check applies the ADC authority rules (A-05) as they stand, beside the A-05 rows HOLD-05's match owes. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-04 and HOLD-07 to this spec, from the hold match's owed rows; the match asks that it also be sourced to AEW-FR-12.c and EW-U07.h (HOLD-04). E159, the Lead change (SYS-42 lists AEV-02.e), labels the Lead's own checks and light review; this row carries the general self-check label. I-4's commands (A-31) carry execution-based verification; I-3's and I-4's (A-30, A-31) close AEW-FR-12.f, which EW-U07.h refines. O3 (HOLD-04, Internal alpha) serves EW-U07.f, .i and .j and AEW-FR-13.a, which AEV-02.f cites: a changed check or criterion is independently assessed before it proves an unchanged obligation; this row adds supplementation without leave to weaken. F41.9 (HOLD-07) keeps operator-validation evidence apart from independent verification. Not this row: AEV-02.a and .b, which its route does not name. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E278/`, oldest first (`python tools/register.py show E278`).*

### E279

**Work:** Defect demonstrations. For a consequential defect finding, the reviewer gives a bounded, safe reproduction or equivalent diagnostic where one is practical and would materially strengthen the assessment, or records why independently assessable evidence already establishes the finding, or why a reproduction would be disproportionate or unsafe; an executable reproducer is never universally mandatory when justified source, trace, controlled experiment or other qualified evidence establishes the finding. A reproduced defect names its inputs, subject, expected and observed outcomes, execution conditions and, as far as the observation supports, its causal mechanism. A synthetic demonstration of possible failure is kept apart from a defect demonstrated reachable in the assessed implementation, and AEW never promotes one into the other silently. Material reproduction artifacts, observed outputs, mechanism descriptions and diagnostic limitations stay with the finding, under the existing confidentiality and evidence-integrity controls. It is done when a finding with a practical probe carries the probe or its recorded reason, a reproduced defect states what ran, under which conditions and why it failed, a toy reproducer is shown as synthetic until reachability is shown, and the probe and trace remain with the finding after the fix.

**Source:** Row spec RS-20 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07), routing A-07's requirements AEV-03.b to .f; the adopted A-07, docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md (AEV-03, lines 70 to 79)

**When:** **Unscheduled.** The operator's to place; it waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 to this spec, from the hold match's owed rows. F17 (HOLD-07, Unscheduled until F19 is unfrozen) owns AEV-03.a, a blocking finding's evidence or reasoning, with F49 (HOLD-07) contributing its governing-obligation half; the match notes F17's levels are depth, not reachability, so AEV-03.e is this row's. AEV-03.f refines AEW-FR-17.b, whose other closers are the wire track's I-1, I-3, I-4 and I-5 commands (A-28, A-30, A-31, A-29); it also cites AEW-FR-17.a, which F4 (HOLD-08) serves. Not a requirement that every finding carry an executable reproducer. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E279/`, oldest first (`python tools/register.py show E279`).*

### E280

**Work:** Test capability and suite stewardship. When a deliverable claims to detect, prevent or verify a specified failure class, AEW requires evidence of that capability against representative relevant failures or a justified equivalent challenge, and the challenges do not rest solely on cases the test author chose unchecked: they have independent origin or independently grounded adequacy criteria, without an extra agent required where independent assessment is not mandatory. A challenge corpus that qualifies a test or verification facility discloses which failures came from outside its author's uncontrolled selection and which relevant failure classes stay unchallenged, and a successful run is not taken as shown detection capability. Before a regression check is added, relevant existing tests are weighed and may be extended where they meaningfully detect the regression; a material finding gets a regression disposition (routine automation, targeted or extended execution, equivalent existing coverage, or a preserved on-demand diagnostic) justified by detection value and cost. A new or modified check claimed to detect a corrected defect keeps attributable evidence, where safe and practical, that it detects the original failure and passes the corrected subject, or records an alternate detection demonstration or the claim's limitation. Changes to suite membership, selection, frequency or consolidation keep the coverage governing assurance requires, or take its authorized change and requalification path, and finding a suite's cost, redundancy, flakiness or CI failure does not license an agent to change unrelated suites, protected settings or governing assurance outside its scope and delegation. It is done when a detection claim shows its challenge set and what it leaves unchallenged, a new regression check shows it caught the original failure or says why not, and a required check cannot leave the mandatory gate to save time without the authorized change.

**Source:** Row spec RS-21 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07), routing A-07's requirements AEV-04.a to .h; the adopted A-07, docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md (AEV-04, lines 81 to 92)

**When:** **Unscheduled.** The operator's to place; it waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 to this spec, from the hold match's owed rows. F49 (HOLD-07) serves AEV-04.g for fix attempts only, through its fix brief's ceiling; this row carries .g for every other discovery. O3 (HOLD-04, Internal alpha) serves EW-U07.f, .i and .j and AEW-FR-13.a, which AEV-04.f cites: a changed check or input is independently assessed before it proves an unchanged obligation. One row, not split: its route names one row, and capability evidence and suite stewardship share the same assurance basis. Not AEW's own CI selection or test-suite repairs (such as E75 and E76): this is the product's handling of the projects it works on. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E280/`, oldest first (`python tools/register.py show E280`).*

### E281

**Work:** The record of why evidence counts, and of what it may show. When material evidence is accepted, excluded or superseded, AEW keeps the attributable rationale and the authority that decided it, and the excluded observation's occurrence stays in the history: a red observation cannot leave a package without a recorded disposition. Disclosure of assurance evidence applies the adopted secret-protection and access controls. Redaction asserted as part of protected evidence capture is done by a trusted boundary or an equivalently qualified independent process, not only by an agent-authored sanitizer inside the process under test, and material redaction, withholding or transformation is attributable and leaves authorized assessors able to see what the remaining evidence does and does not show. Sensitive information legitimately present in retained evidence and history keeps its applicable access and retention policy wherever it is linked from, so a restricted artifact does not become public through a work-history entry. Done when each of these holds on the evidence and history AEW keeps

**Source:** Row spec RS-22 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07), routing A-07's requirements AEV-05.f and AEV-05.h (its trusted-boundary redaction and attributable withholding), with A-01's AEW-FR-36.c; A-07 at `docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md` (AEV-05, lines 94 to 106), A-01 at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md` (line 454)

**When:** **Unscheduled.** It waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 to this spec, from the designer's row spec. The hold-match routes for AEV-05.h and AEW-FR-36.c name each other's row, so they are one row. Not F41.9 (HOLD-07, restored as a row by the hold match): that row serves .h's capture part and AEW-FR-36.a and .b (secret-input channels, nothing persisted beyond the capture schema), and F37 (HOLD-02) contributes one canonical source of redaction patterns. Not AEV-05.e: F41.10 (HOLD-07, restored by the hold match) keeps claims from being promoted in the review packet, and E120 (Now) carries validation's scope and limitations, which `2026-10-30-operator-validation-discloses-what-it-did-not-check.md` (design workspace `ea6e253`) places there. Not AEV-05.d, which STG-05, agent containment (SYS-02), closes. AEV-10.l, routed to E120, also cites AEW-FR-36.c for what operator surfaces may expose; this row owns the policy itself. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E281/`, oldest first (`python tools/register.py show E281`).*

### E282

**Work:** Reverification chosen by impact. After a change, AEW evaluates the material assurance dependencies of the claimed package or integration state, without requiring an exhaustive list of dependencies unrelated to that claim, and bases the reverification on the change's material behavioural, dependency, environmental and governing-criterion impact: build-only, targeted-test or broad-test, each as appropriately justified. A change to a shared authorization library a claim relies on gets its dependent assurance assessed rather than reused unassessed, while an unrelated README edit invalidates no Ticket and a comment edit does not trigger the full suite. Done when the path chosen for a change, with its justification, follows from the claim's assessed dependencies

**Source:** Row spec RS-23 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07), routing A-07's requirements AEV-06.d (its choice among build-only, targeted-test and broad-test paths) and AEV-06.f; A-07 at `docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md` (AEV-06, lines 108 to 118)

**When:** **Unscheduled.** It waits on no other row; F30's output is an input it may use when built, not a prerequisite. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 to this spec, from the designer's row spec. Not F30 (HOLD-14), requirement impact analysis, which serves only P01-31's advisory impact and P01-18; this row may use its output as input. Not .d's focused-inspection review side, which F41.10, the delta-review packet (HOLD-07, restored by the hold match), serves. AEV-06.b and .c are served by Q14 (HOLD-09), as the route records. The independent verifier's sufficiency call on post-change evidence (AEV-06.e) is not routed here. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E282/`, oldest first (`python tools/register.py show E282`).*

### E283

**Work:** Contradictions, flakiness and blocked checks. AEW keeps material contradictory observations, and retry counts, pass percentages or later green runs alone never dismiss a credible negative result. It tells apart an established product or requirement violation, a demonstrated invalid test, an unavailable or failed execution environment, and unresolved evidentiary uncertainty, and never infers an invalid test or benign flakiness from intermittent outcomes alone. A material discrepancy is investigated for a proportionate explanation of the competing observations and their comparability, not rerun until it passes. A credible unresolved contradiction withholds only the claims it materially undermines, with the claims that depend on them, and leaves independently satisfied claims and unrelated authorized work alone. An unreliable check is quarantined, repaired or replaced only with authority, with a recorded basis for isolation, its observations kept, the obligations it affects, who investigates and the conditions for re-entry; the root cause may stay explicitly unknown, and quarantine resolves no contradiction. An unexplained credible failure in a security-relevant or other mandatory check stays an unresolved contradiction against the claims it affects until evidence establishes its cause or resolves its applicability. Done when one failure followed by many green retries still stands as an unresolved contradiction, a CI timeout is recorded as a failed environment rather than a defect or a PASS, and one fixture flake leaves an unrelated change's claims untouched

**Source:** Row spec RS-24 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07), routing A-07's requirements AEV-07.a to .e and AEV-07.g; A-07 at `docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md` (AEV-07, lines 120 to 130)

**When:** **Unscheduled.** It waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 to this spec, from the designer's row spec. Not AEV-07.f's part where an external CI check is required: E78 (HOLD-09), merged into E174 (the typed read of CI status at a head), binds that a missing, pending, cancelled or timed-out run is never counted as passing and that a stale run never qualifies a newer head. The hold match names no owner for .f's quarantined-check half, and this row does not take it. AEW-FR-13.c's route runs through AEV-07.e here. AEV-05.b (the original outcome and negative evidence preserved across retries and corrections) is A-07's sibling and is not routed here. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E283/`, oldest first (`python tools/register.py show E283`).*

### E284

**Work:** Scoped assurance outcomes. AEW records assurance outcomes separately for identifiable obligations and scopes, never as a probability or a percentage of overall correctness, and neither a share of tested functionality nor a pass under only the observed conditions is taken as proof that the remaining, untested obligations are acceptable or met. An unresolved or defective obligation constrains downstream assurance only where the downstream claim materially relies on the affected behaviour, guarantee or environment. Releasing or accepting a verified subset that changes the authorized deliverable goes through the existing scope and revision change process and its responsible authority, never an assurance actor's own partial acceptance. While assurance is unresolved, independently authorized work on affected or downstream units may go on when it does not rely on the missing claim for protected effects, verification or publication. It is done when no view or record states correctness as a percentage, a pass on one configuration is shown for that configuration only, unrelated work is not held by another obligation's defect while work that relies on it is, and publishing the green part of a Ticket needs an authorized scope change.

**Source:** Row spec RS-25 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07 and HOLD-04), routing A-07's requirements AEV-08.a, .b, .d and .e, with A-01's AEW-FR-15.d and A-04's EW-U07.g, which HOLD-04 routes here; the adopted A-07, docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md (AEV-08, lines 132 to 140), with A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md and A-04__AEW-engineering-workflow-umbrella-contract-candidate-v0.4.md in the same folder

**When:** **Unscheduled.** The operator's to place. It uses the scope and revision change path as it stands and waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-04 and HOLD-07 to this spec, from the hold match's owed rows; the match asks that it also be sourced to AEW-FR-15.d and EW-U07.g (HOLD-04). AEW-FR-15's .d part lands here; its .a to .c are the assurance-basis row's (AEV-01, the same batch). I-3's and I-4's commands (A-30, A-31) carry AEW-FR-14.d, which EW-U07.g refines. F41.10 (HOLD-07) owns AEV-09.c, a re-review renewing assurance only for the affected obligations. AEV-08.b and .e cite AEW-FR-16.d, which the match routes to the unattended mission (A-42, STG-18), to A-05's part in HOLD-05's ADC-09 row, E270 (RS-11), and to the held-unit slot row from HOLD-15, E299 (RS-41) (with CNI-03.d, EW-U08.j and R01-12): unaffected authorized work goes on while a held scope's dependent effects and completion claims stay withheld. Both parts also cite ADC-09.e, protecting dependent work during an unresolved authority or premise dispute without blocking unrelated authorized work, which HOLD-05's ADC-09 row, E270 (RS-11) carries. Those two are this row's nearest neighbours: this row owns only the assurance side of AEV-08.b and .e (a downstream claim is constrained only where it relies on the unresolved obligation, and work that does not rely on it is not held for assurance), and the held-unit slot row builds the continue-while-held rule, so the two rows do not both build it. F14 (HOLD-04) serves AEW-FR-16.c. Not this row: AEV-08.c, which its route does not name. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E284/`, oldest first (`python tools/register.py show E284`).*

### E285

**Work:** Defects go back to the implementer, and blocked assurance is held, not weakened. A material implementation defect found in assurance returns to an authorized implementer for correction, with the verifier's independence and the original finding kept, so a verifier never makes a fix and then approves its own resulting package. When required assurance cannot be completed, AEW supports authorized diagnosis and in-scope repair; when no legitimate recovery path remains, it preserves the work, holds the affected assurance and notifies the responsible authority, rather than letting the Lead silently weaken a check after a timeout. Corrected work resubmits, relying on F41.10, for already-authorized proportionate reverification with no new operator intervention, unless an applicable scope, assurance or authority boundary requires it. Done when those three hold, and correcting a two-line defect does not make the operator reapprove the unchanged objective

**Source:** Row spec RS-26 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07), routing A-07's requirements AEV-09.a, AEV-09.e and AEV-09.f; A-07 at `docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md` (AEV-09, lines 142 to 151)

**When:** **Unscheduled.** It waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 to this spec, from the designer's row spec. Not AEV-09.c, renewed assurance only for the affected obligations: F41.10, the delta-review packet (HOLD-07, restored by the hold match), owns it, with F41.11's post-CLEAR fast path and F49's fix-brief bound contributing. F49 also serves AEW-FR-05.c for fix attempts, a neighbour of .e's in-scope repair. AEV-09.b and .d are not routed here. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E285/`, oldest first (`python tools/register.py show E285`).*

### E286

**Work:** Verifier dispositions and assurance outcomes for the functions that rely on them. A verifier's disposition distinguishes a demonstrated requirement violation, insufficient evidence, blocked execution and a non-blocking engineering recommendation, so missing evidence is not labelled a proven defect and a style preference does not block. Verification may PASS with explicitly non-blocking findings when every applicable mandatory obligation is satisfied, as review already may. Consequential assurance disagreements are reconciled on evidence, and neither the Lead nor the verifier can impose an unsupported mandatory criterion or waive an existing one. Unresolved non-blocking findings and their Lead dispositions are disclosed in the operator-facing completion report. Qualified per-obligation and package-level outcomes, unresolved holds, applicable findings and their provenance reach the coordination and integration functions that rely on them through specified consumer obligations, and those consumers do not redecide the result. Each determination stays tied to its exact obligation, basis, package and conditions and to an individually identified resolution. Done when coordination holds a dependent step on a held claim rather than a generic green flag, a new PASS on a different obligation or an unlinked later PASS does not clear an unresolved HOLD, and a replayed historical resolved HOLD does not bring the block back

**Source:** Row spec RS-27 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07 and HOLD-10), routing A-07's requirements AEV-10.a, .b, .e and .k and AEV-10.d's disclosure in the completion report, with A-10's AOI-05.d; A-07 at `docs/contracts/A-07/A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md` (AEV-10, lines 153 to 168), A-10 at `docs/contracts/A-10/A-10__AEW-api-operator-interface-semantic-boundary-contract-candidate-v0.2.2.md` (line 128)

**When:** **Unscheduled.** It waits on no other row; AEV-10.j's link to later contradictory evidence closes beside it, in the wire track's I-4 commands for V-01. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-07 and HOLD-10 to this spec, from the designer's row spec. HOLD-10's match routes AOI-05.d to the assurance-outcome consumer row HOLD-07's match files for AEV-10.k, so this is that row, not a second one. Review already refuses a pass with required findings and allows one with non-blocking findings (`src/aew/engine/evidence_ops.py:1029-1032`, as the route cites); .b gives verification the same. Not AEV-10.d's retention and Lead-disposition part, nor the elevation of residual concerns: F17 (HOLD-07, restored by the hold match) owns them, with E56 (HOLD-09) contributing a follow-up's visibility. Not AEV-10.j: the wire track's I-4 commands (A-31), built for V-01. Not AEV-10.l, which the hold match routes to E120 (Now), validation's coverage on the record. Not the D-01 0.3.4 production read wire (V-01, after I-6), which serves AOI-05.a and .c. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E286/`, oldest first (`python tools/register.py show E286`).*

### E287

**Work:** A-08's identity rules for packages, assurance determinations and the consumers that read them. Work, an accepted work revision, a deliverable package or experimental artifact, a research claim, an observation and an assurance determination stay distinguishable subjects wherever the difference changes authority, applicability, history or a consumer's conclusion, with no one-to-one storage mapping required. A package offered for assurance or acceptance names an exact immutable subject and its material inputs, dependencies, generated outputs and conditions, never a branch or workspace label; its closure is corroborated from the actual build, assembly or assessed integration by a protected or independently qualified observation the producer does not solely control, and a material input that cannot be observed stays a stated limitation. The assessed package or integration subject names its integrated inputs and their acceptance or availability status, so a rejected, provisional, stale or unintegrated output is never consumed as an accepted dependency; identity and closure detect consequential differences while keeping observation to material scope, with no whole-repository snapshot or global retest for irrelevant content, and AEV's applicability assessment, not the identity alone, decides whether earlier evidence carries forward. A determination names the work revision, package or research subject, the obligation or claim assessed, its governing basis, its applicability conditions and its supporting observations; determinations are individually identifiable and ordered in that context, and one supersedes another only through an explicit, attributable resolution link from an eligible assurance producer, so unlinked determinations coexist and an overlap or contradiction stays visible rather than being settled by timestamp or arrival order. Revisions, packages, claims and determinations keep their lineage and consumed-as-premise links for reverse impact assessment, and history is never rewritten as proof about another subject. A consumer that cannot establish the current accepted revision, the package and the applicable determinations infers no completion, mutation, integration or publication authority from a stable id or the latest timestamp; Coordination and Integration can tell these apart before their own progression decisions, and Work Identity decides none of those transitions; the API and the operator's interfaces carry the same distinctions (including stale or unavailable states) and never independently choose authoritative assurance or work status. The producer-consumer identities are allocated from accepted work and release obligations before the cross-domain work that needs them, with no duplicate registry and no substitute API contract. It is known done when A-08's falsification witnesses for these requirements are tests that fail to reproduce: an old PASS treated as a new package's, a producer manifest's omitted input letting an old PASS be reused, an integration built against an unaccepted package, a README change that triggers whole-repository testing or a shared library left out only because the implementer declared it irrelevant, a passing documentation determination for one package presented as global security verification for that package, a later documentation PASS clearing a security HOLD for the same package, a dependent integration decision that cannot be found when the research finding it consumed is contradicted, and a domain that exports only mutable strings so that the work or package identity has to be reverse-engineered from source

**Source:** Row spec RS-28 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-08), routing A-08's requirements WIS-01.e, WIS-04.a, WIS-04.c, WIS-04.e, WIS-06 (for .a to .c and .e), WIS-06.a to WIS-06.c, WIS-06.e, WIS-07.c, WIS-07.e and WIS-07.f, the ids as D1 indexes them; the adopted position A-08 (docs/contracts/A-08/A-08__AEW-work-identity-scope-boundary-contract-candidate-v0.2.1.md, sections WIS-01, WIS-04, WIS-06 and WIS-07); filing approved with the batches accepted as recommended (the operator's decision of 2026-11-06, item 1)

**When:** **Unscheduled.** No decision places it. It waits on the revisions it identifies: F4's Ticket revisions (HOLD-08, restored Unscheduled by the Lead's hold-match register PR) and the wire track's I-5 commands (A-29). The D-01 0.3.4 production read wire (V-01, after I-6) reads the package and determination identities this row defines (AOI-02.a, .c, .d), so any placement ahead of that wire is the operator's to choose. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** The hold match routes these eleven requirements, with WIS-06 as their parent, to one new row because neither HOLD-08 member designs them: F4 serves WIS-04.b and WIS-06.d (with I-5's commands, A-29), and F5 serves WIS-02.a, WIS-02.f and WIS-03.c. The D-01 0.3.4 production read wire, E181, takes its package and determination identities from this row (AOI-02.a, .c, .d); they are separate rows, and this one does not build the wire. A-07's assurance rows from HOLD-07, E277 (RS-18) to E286 (RS-27), own qualification: per WIS-06.b, AEV owns qualification and Coordination owns progression, not Work Identity. The rest of A-08 closes elsewhere: WIS-01.a, .b and .f and WIS-07.a and .b through I-5's commands (A-29); WIS-01.c and .d and WIS-04.f through research's minimum slice (A-40, STG-16); WIS-04.d through TB01's closing work; WIS-07.d with K-01's own increment after V-01. What it is not: a decision of PASS, completion or progression; a new registry, service or API contract; one record, one hash or one hand-authored form per subject (A-08 1.2 says identity is no such mandate). Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E287/`, oldest first (`python tools/register.py show E287`).*

### E288

**Work:** Keep a work scope's necessary producer-consumer relationships and accepted composition commitments attached to the scope they govern, through every authorized revision and restructuring: a revision, a restructuring or an implementation that omits one does not narrow it. It is known done when A-08's falsification witness for WIS-03.f is a test that fails to reproduce (review evidence is produced, but the planner never consumes it because no child claimed ownership), and when A-08's scenario WIS-X02 holds: three implementing Tickets each pass while the Story's promised workflow fails in integration, and the Ticket evidence is kept while the Story's outcome stays unverified and its governing checks remain

**Source:** Row spec RS-29 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-08), routing A-08's requirement WIS-03.f, the id as D1 indexes it; the adopted position A-08 (docs/contracts/A-08/A-08__AEW-work-identity-scope-boundary-contract-candidate-v0.2.1.md, section WIS-03); filing approved with the batches accepted as recommended (the operator's decision of 2026-11-06, item 1)

**When:** **Unscheduled.** No decision places it. It rides the authorized revision and restructuring paths it must survive: F4's Ticket revisions and F5's Story and Epic revisions (HOLD-08, restored Unscheduled by the Lead's hold-match register PR, F5 after F4) and the wire track's I-5 revision and replacement commands (A-29). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** No hold member serves WIS-03.f: F4's plan assigns structured composition commitments to F5, but F5's own design leaves them out. The closest open neighbour is E87 (Internal alpha): a promotion carries a dropped parent's obligations onto the promoted unit (`carried_obligations`, EW-U05.g, F4's plan v8 sections 3.3, 3.12 and 3.12a), the restructuring case of "stays attached". This row is not E87: E87 carries proof obligations across a promotion, while this row keeps producer-consumer relationships and composition commitments attached through every authorized revision and restructuring. F14.1 (HOLD-04) and F41.4 (HOLD-09) are neighbours that serve EW-U05.c, EW-U05.d, CNI-05.c and WIS-03.c (F5 owns WIS-03.c, the proportionate impact classification of descendants), not this requirement. WIS-03's other parts close elsewhere: .a, .b and .d through I-5's commands (A-29), .b in part by F4, .c by F5, and .e by the built parent closeout. What it is not: progression or dependency decisions, which stay Coordination's under A-08 1.1, the parallelism and interference assessment F14.1 owns, or E87's carrying of obligations across a promotion. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E288/`, oldest first (`python tools/register.py show E288`).*

### E289

**Work:** Channel-specific conformance for the CLI and digests and notifications, each where it is a committed channel: each channel is tested on its own against the one shared semantic fixture inventory and the versioned schemas that apply to it, never presumed conformant because another channel passes. The tests include the applicable cases of IF-01 to IF-34, the proposed IF-35 to IF-47 falsification cases once they are adopted, and the composed three-Ticket pilot, each with its exact expected projection or refusal and its safe text and disclosure; each channel's tests run against its declared supported-capability and qualification profile, and no channel is presumed to carry every journey or to use the same transport. Done when each of these channels that is committed passes its applicable fixtures from that inventory in its own suite

**Source:** Row spec RS-30 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-10), routing A-10's requirement AOI-12.b; the adopted text: A-10, docs/contracts/A-10/A-10__AEW-api-operator-interface-semantic-boundary-contract-candidate-v0.2.2.md

**When:** **Unscheduled.** No decision places it: the operator accepted HOLD-10's batch as recommended, and the match asked the operator whether to file it now or after the first receipt, with no recommendation, and accepting HOLD-10's batch as recommended does not choose. It shares the one fixture inventory with the D-01 0.3.4 production read wire (E181, V-01, after I-6) and with E108's gate (`O02-Q03`). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** A new row from the hold match; it draws no member out of a hold group. AOI-12.b names five channels; this row is two of them. The backend API and website channels, with D01-EXT-11's substitution, are in the D-01 0.3.4 production read wire, E181; the qualified outage reader's conformance is E108's gate, `O02-Q03`, which validates every result against D-01 0.3.4's schemas on the shared fixture inventory. It defines no inventory of its own: one inventory serves every channel. The notifications include E104's desktop notifier's. IF-35 to IF-47 enter its suite only once adopted. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E289/`, oldest first (`python tools/register.py show E289`).*

### E290

**Work:** Every consumer that holds present-current conclusions (the CLI, the Lead's surface and the notifier) downgrades them when their footing goes. When a consumer's source-qualified update continuity or renewal expires, even with no missed event it can detect, or when it detects missed, incomparable or disputed updates, it marks the affected present-current conclusions not current and re-queries the authorized owner-backed read where one is supported. Transport health, a fresh provider-local timestamp or a silent queue never extends a source's validity, and sorting arrivals, promoting the newest narrative or issuing a command never repairs missing authority. Status reporting tells observed state and qualified engineering progress apart from inferred activity or prediction: a consequential status with no current qualified observation stays unknown or stale, and a missing progress message neither manufactures success nor proves a process stopped. Done when each consumer's tests show the downgrade, and the re-query where an owner-backed read is supported, on a lapsed renewal and on missed, incomparable and disputed updates, and show that high CPU alone never reads as verified progress and a stopped heartbeat never reads as a stopped process

**Source:** Row spec RS-31 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-10 and HOLD-09), routing A-10's requirement AOI-08.c, with A-01's AEW-FR-29.c and A-09's CNI-08.e from HOLD-09; the adopted text: A-10, docs/contracts/A-10/A-10__AEW-api-operator-interface-semantic-boundary-contract-candidate-v0.2.2.md; A-01, docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md; A-09, docs/contracts/A-09/A-09__AEW-coordination-native-integration-boundary-contract-candidate-v0.2.2.md

**When:** **Unscheduled.** No decision places it: the operator accepted HOLD-10's batch as recommended, and the match asked the operator whether to file it now or after the first receipt, with no recommendation, and accepting HOLD-10's batch as recommended does not choose. The site's reads take the same rule in the D-01 0.3.4 production read wire (E181, V-01, after I-6), not here. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** A new row from the hold match; it draws no member out of a hold group. HOLD-09's match files no separate row for AEW-FR-29.c and CNI-08.e: they ride this one, as the observed-versus-inferred half. The site's reads carry the downgrade in the D-01 0.3.4 production read wire, E181; this row is the other consumers' (the CLI, the Lead's surface, the notifier). Neighbours, not this row: E108's outage reader, which stamps nothing `present_current` or `qualified` (`O02-05`) and covers the outage path; E107's fallback, which raises one "your turn" item for a silent Lead; E104's desktop notifier, one of the consumers it applies to. It adds no heartbeat, threshold or liveness vocabulary; it governs what a consumer may still claim when its source goes quiet. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E290/`, oldest first (`python tools/register.py show E290`).*

### E291

**Work:** AEV's G1 producer: a qualified assessment of whether the material changes in an offered package belong to the accepted work revision, its obligations or a separately authorized change, with an identified AEV assurance owner. It may be built within an existing eligible assurance path; no separate service is required. It can be resolved at every consequential package acceptance or progression CNI-04.d covers, including a qualified no-material-change result. Ordinary in-grant edits and provisional work need no assessment one by one and no new operator approval. It compares the offered package against the owner-resolved last protected accepted state, never an ancestor the submitter picks. Where that state predates G1, a competent operator decision may accept an exact, dated, bounded initial scope baseline, which accepts scope and is never a historical PASS. Where no accepted state exists, the same authority must explicitly establish the protected initial base. Neither may waive a security or containment obligation already in effect. The assessor, not the submitter, judges what is material, by the governing obligations and the observed bytes and behaviour. A reduction of a protection needs authority that names it. The producer issues three distinguishable dispositions: CONFORMING, NONCONFORMING and NOT_ESTABLISHED. Anything missing reads NOT_ESTABLISHED with a closed reason, never a PASS, a breach or a HOLD. A result applies only to the exact basis it was made on: when a material input changes it needs requalification or explicit qualified applicability, with no copy-forward green label, though evidence-supported bounded carry-forward stays possible. An implementer's self-check is evidence, never the sole positive. A positive needs a protected mechanical basis the implementing lineage cannot shape, or an eligible assessor outside that lineage where judgment is needed. AEV exposes its qualified determinations, outstanding or unknown obligations and each claim's exact extent (post-baseline change against inherited material, covered or excluded obligations, any inherited protection still unsupported) to authorized Coordination consumers. Verifier drafts and restricted evidence stay protected, and only authorized final or scoped conclusions are projected, under the existing AOI/AEV release constraints. The full obligations are A-11's table (lines 36 to 52). It is done when CNI compares the provided qualified extent for the exact package at its existing effect-time gate, a bounded post-baseline CONFORMING clears no uncovered inherited or composition obligation, and no read-time hint, omitted member or missing producer supplies a fallback PASS. Each result can be identified by its exact package, revision, applicability and provenance, with its qualified, unqualified or missing outcome (IM-G01)

**Source:** Row spec RS-32 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-07 and HOLD-10), routing A-11's requirements AEV-G1-01 to -17 (HOLD-07) and A-10's IM-G01 (HOLD-10, the consumer obligation on its result); A-11 at docs/contracts/A-11/A-11__AEW-AEV-G1-material-package-scope-conformance-producer-amendment-candidate-v0.2.1.md (lines 44 to 60), and IM-G01 at docs/contracts/A-10/A-10__AEW-api-operator-interface-semantic-boundary-contract-candidate-v0.2.2.md:222

**When:** **Unscheduled.** No cited decision or adopted text places it. It uses the assurance basis that the owed A-07 AEV-01 row derives (AEV-G1-03 cites AEV-01.a), and it sits beside the owed AEV-06 and AEV-08 rows. Any projection of its determinations to the API or website waits on the D-01 0.3.4 production read wire (V-01, after I-6). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** The route says no held member carries it. The match asked whether the Lead may file the A-07 rows and the A-11 producer row for the operator's placement (HOLD-MATCH.md line 629). The decision record's 'How it is applied' (the designer's reading) owes row specs for every route the match marks new row owed, and this is that spec; only its placement remains. It is the producer half of CNI-04.d. F9.2 (HOLD-09, restored at Internal alpha) binds the assessment-input half: review and verification packs carry each admitted Lead instruction, so an assessor can tell routed text from accepted scope. Neighbours: the D-01 0.3.4 production read wire (E181), whose routes cite this row (AOI-03.c for AEV-G1-16, AOI-04.b for AEV-G1-03 and -09); F41.10 and F41.11 (HOLD-07), restored for the delta review and the post-CLEAR fast path; A-07's owed AEV-01, AEV-06 and AEV-08 rows; F44 (HOLD-10), the consequential-fact owner registry, where a conformance result as a control fact would have its owner row. It is not E160, which assesses an accepted plan before dispatch. E159's small-change route is matched to AEV-01.c and AEW-FR-06.a; whether CNI-04.d applies to it is not decided here. It is not a grant, a promotion action or operator consent; CNI does not recreate the assessment, and HEB and ADC keep protected admissions and grants. It adds no new database, work owner, approval registry, scheduler, test runner or promotion service (A-11's scope). Filing it is a design allocation, not proof of a live G1 capability: G1 stays open until an independently observed implementation demonstrates it (A-11 section 4.4), and IM-G01 allows no claimed qualified scope PASS and no unattended consequential promotion that needs one until then. G2 to G4 stay separate. G1 here is A-10's activation gate (IM-G01), not the G1 gates of F25 or F19 named elsewhere in the register. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E291/`, oldest first (`python tools/register.py show E291`).*

### E292

**Work:** Task orientation shows the restrictions that matter to the current task, without loading full history. A card's assignment and decision context carries the material accepted dependencies, interface commitments, unresolved HOLDs and other current owner-qualified work restrictions, through WIS, CNI or AEV or a source-qualified reference, in the form the recipient may see. A known blocker on a required dependency is never left out of orientation, and no restriction is taken as absent because a cache is silent or a snapshot is stale. Protected details never reach a recipient not allowed them, and an orientation that cannot disclose a restriction never reports that there is none. Each authoritative reference it returns resolves, for that recipient, to its source owner, its exact subject or revision (or a qualified historical basis) and the condition under which it applies; a reference that does not resolve is shown as unresolved, never replaced by a model summary, and an external authority may stay external with no forced copy into the repository. Done when orientation for a task with a known blocker on a required dependency shows that blocker, a limited view never reads as no restriction, and an unresolvable reference reads as unresolved

**Source:** Row spec RS-34 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-14), routing A-14's requirements P01-03 and P01-05 and A-01's AEW-FR-19.c; A-14 adopted at `docs/contracts/A-14/A-14__AEW-P01-Project-Understanding-and-Maps-Contract-candidate-v0.2.1.md`, A-01 at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`

**When:** **Unscheduled.** Beside F35, after V-01, once I-7 (SYS-46) has built CNI's link vocabulary (A-41); the hold match recommends Unscheduled until then, and the operator accepted the batches as recommended (2026-11-06). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Its neighbour is F35, context-pack serving (restored by the hold match at Internal alpha, straight after V-01), which serves AEW-FR-19.a and .d, P01-01 and P01-26: the brief orientation with bounded expansion and the per-role budget. This row is not a part of F35. Nor is it P01-39's owner-qualified restriction-roster check or P01-30's context-delivery identity: those two, with P01-42, are P-DEC-04's route half, which the selection before I-7 leaves as I-7's own wire detail (SYS-46; HOLD-14's routes in HOLD-MATCH.md), and they stay I-7's, though P01-39 sits directly beside this row's restriction exposure (P01-05). It follows CNI's link vocabulary (A-41), which I-7 builds in V-01's wire track. AEW-FR-19's other child, AEW-FR-19.b, is served by E12 (HOLD-10), merged into E170 as a note. The route adds the order (after V-01, once A-41 is built) and the recipient-safe form; P01-05 names WIS, CNI and AEV as the carriers. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E292/`, oldest first (`python tools/register.py show E292`).*

### E294

**Work:** Advisor capacity admission. An ordinary request for advisor capacity is evaluated against the operator-approved policy and aggregate budgets, the lineage's quotas and the priority reserves, without the Lead mediating each request (R01-22, AEW-FR-26.c). Admission follows the operator's priorities, protects mandatory independent assurance and reserved high-capability capacity, keeps starvation bounds with their exceptions visible, and admits only permitted eligible work, so routine consultations cannot indefinitely displace a required review or verification and no first-come rule silently overrides the policy (R01-11, AEW-FR-26.b). Available capacity permits queuing or a reservation, not an advisor launch or a read by the recipient: before a protected invocation, a separately qualified authorization binds the advisor's identity and root lineage, its generation, the allowed subject, the diagnostic or read profile, what is disclosed to whom, the advisor-seat lease, the aggregate budget and the permitted recursion or attempt count, and effect admission checks those facts again on its own. A substitute serving mandatory assurance meets ADC-08.l's eligibility and independence, not only model compatibility (R01-22). Done when a required review is not indefinitely displaced by routine consultations under a policy that reserves capacity for it, a routine request within policy is queued or reserved with no Lead step, and available capacity alone never launches an advisor

**Source:** Row spec RS-36 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirements R01-11, R01-22 and A-01's AEW-FR-26.b, AEW-FR-26.c; A-15 is adopted at `docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md` and A-01 at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`

**When:** **Unscheduled.** It reserves through R-01's resource-control writer and admission path (E304 (RS-46), from HOLD-15: aggregate atomic allocation, reservation and release), since A-15 gives reservations to that writer. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** It is R-01's advisor share of AEW-INV-RESOURCE-001, which F7 (HOLD-05, restored by the hold match at Internal alpha) owns. Not this row: the advisor spend bounds row (AEW-FR-26.e), a separate row for cost; F7's non-spend fan-out counts (R01-23); F9.1 (HOLD-09), the typed worker consultation that serves AEW-FR-26.a and .d; E158, the Lead-started consult, which carries R01-21 and R01-24. ADC-08.l's substitute eligibility is held by the A-05 protected-effect holds row, E269 (RS-10) (ADC-08.e, .g to .l). R-01's conformance suite row, E302 (RS-44) (R01-41) lands with the writer and admission row and this one. A neighbour filed since this spec: E187, the context-aware Lead hand-off, which also cites AEW-FR-26.b and .c. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E294/`, oldest first (`python tools/register.py show E294`).*

### E295

**Work:** Advisor spend bounds for a root lineage. Recurring advisor escalation stays within the authorized resource budgets (AEW-FR-26.e). The requesting root lineage's aggregate reserved and unsettled advisor cost, across its children, concurrent helpers, restarts, models, generations and nested or duplicate questions, is capped under each applicable parent budget; unknown or unpriced usage consumes a conservative encumbrance the policy qualifies, and a missing bound holds the affected paid admission (R01-23's cost part). The advisor spend ceiling is keyed to the stable work identity and the original operation intent, so a reissued key, a reworded request or a changed tag does not reset it; only an attributable competent authorization grants more headroom, and exhaustion leads to a held or waiting decision (R01-31's advisor part, which E303 (RS-45) owns). Done when repeated inconclusive consultations in one lineage are held at the lineage's authorized budget rather than admitted, an unpriced consultation counts against that budget rather than as zero, and a reissued request does not reset it

**Source:** Row spec RS-37 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-01's requirement AEW-FR-26.e, with A-15's R01-23 (cost part) and R01-31 (advisor spend ceiling, owned by E303 (RS-45)); A-01 is adopted at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md` and A-15 at `docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md`

**When:** **Unscheduled.** Its consumption comes from the provider relay's meter (E97) as qualified by R-01's paid class (E98), both V-01, and its reservations and encumbrances from R-01's resource-control writer and admission path (E304 (RS-46), from HOLD-15). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** This is the advisor spend row R-01's recovery contract refers to. R01-23 is served by F7 (HOLD-05, restored at Internal alpha) for its fan-out counts (simultaneous consultations, attempts, depth, duplicate questions); this row carries only its cost and encumbrance part. R01-31 belongs to R-01's recovery contract row, E303 (RS-45), from HOLD-15 (R01-29 to R01-33); this row builds beside E303 (RS-45), which owns R01-31 and its advisor spend ceiling. Neighbours: E97 and E98 (V-01); A-52's resource hard ceilings (STG-27), a MANDATORY_HARD spend ceiling per metered unit (R01-03); F25 (HOLD-21, restored at V-01), the usage read side, where an unpriced figure is never shown as zero. Not the advisor capacity admission row, which schedules and reserves capacity. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E295/`, oldest first (`python tools/register.py show E295`).*

### E296

**Work:** Supervision under detach and custodian drain. The end of an attachment or a Lead generation, a custodian drain, a result a verifier holds, a run's custody and a reservation's status are recorded and shown as distinct states, never folded into one. A Lead or an autonomous supervisor cannot renew revoked authority by waking, yielding or retrying; a custodian continues only within protected scope admitted before, and a held result keeps its own publication limits. It is done when each of the five can be told apart after a detach and a drain, a wake, yield or retry after revocation gains no authority, and a custodian's continuation stays within its previously admitted scope

**Source:** Row spec RS-38 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-34; A-15's adopted text: docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md

**When:** **Unscheduled.** After first use, with E129 (item 9 of the operator's board decision of 2026-11-06), and over F31's attachment lifecycle. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-15 to this spec. It sits over F31's attachment lifecycle (a HOLD-17 member the match restores at V-01, with F18.5, F18.7 and F18.9 filed as its slices: attachment states, bootstrap, and detached child handling with drain) and comes after first use with E129 (the Lead attachment lifecycle, Unscheduled), which item 9 places after first use. It is neither of those. E50 (Lead inactivity expiry, restored Unscheduled, building on E129) is a neighbour. Reservation status comes from R-01's resource-control writer and admission row, E304 (RS-46), beside it. The recovery contract row, E303 (RS-45), owns R01-31's attempts and bills kept across detach and custodian drain, which this row builds beside, and R01-32's rule that custodian-held verifier results and old-generation communications confer no new authority. R-01's conformance suite tests late custodian bills and results. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E296/`, oldest first (`python tools/register.py show E296`).*

### E297

**Work:** Disclosure-safe supervision and accounting projections. The resource and progress views the operator, agents and the website read attribute each source separately: qualified resource-control admission and accounting, HEB's run observations, CNI's waiting, ADC's delegated policy, WIS's work and AEV's assurance. Effective-recipient noninterference covers a private review's resource usage, tokens, duration, cost, reserved capacity, the existence of a hidden pool, counts, ranking and ordering, as well as its result content. A stale, withheld, unsupported or unqualified source is never flattened into a positive status, and no view issues a grant. It is done when each projection names the source of what it shows, a recipient's view does not change with private review activity it is not entitled to see, and an unqualified source never reads as a positive status

**Source:** Row spec RS-39 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-36; A-15's adopted text: docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md

**When:** **Unscheduled.** It waits on the sources it projects, the relay's meter (E97) and R-01's resource-control writer and admission row among them. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-15 to this spec. The D-01 0.3.4 production read wire, E181 (V-01, after I-6; AOI-03.a, effective-recipient disclosure on every read), is the wire the site reads through; this row is what the supervision and accounting projections carry, not the wire. A-22's capabilities-and-runs extension stays unselected until the operator chooses it (item 4 of the hold-match decision) and is not this row. Neighbours: E97 (the relay's meter) and R-01's writer and admission row for accounting, and U1's run health projection (restored On measured need) for run observations. R-01's conformance suite tests resource-accounting disclosure. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E297/`, oldest first (`python tools/register.py show E297`).*

### E298

**Work:** Engineering nonconvergence as diagnostic evidence: AEW recognizes engineering nonconvergence apart from mechanical inactivity (AEW-FR-24.c) and reports it as attributable diagnostic evidence about the accepted objective, its revisions, repeated unsuccessful approaches, contradictions or unresolved decisions (R01-17). It is never equated with no tool activity, elapsed time or an engineering verification FAIL. The Lead or the competent owner decides redirection and the governing failure classification; the report decides neither (R01-17). Done when repeated design reversals with preserved evidence can be flagged to the Lead or an advisor as attributed evidence, and a run is not reported as nonconvergent because it is idle or slow

**Source:** Row spec RS-40 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-17 with A-01's AEW-FR-24.c; A-15, docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md; A-01, docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md

**When:** **Unscheduled.** It waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** It is separate from the intervention-safeguards row, E300 (RS-42), from the same match (AEW-FR-25.b, AEW-FR-25.d, R01-19, R01-20): this row reports evidence, and no cancel, terminate, reassign or skipped assurance may rest on it alone. U1 (restored On measured need) is stall detection and claims nothing of AEW-FR-24.c. Repeat-operation usefulness (R01-16) is its own row. A-01's scenario AS-11 cites AEW-FR-24.c and checks this row with the repeat-operation usefulness row, U1 and the intervention rows. It is not a verification verdict. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E298/`, oldest first (`python tools/register.py show E298`).*

### E299

**Work:** The held-unit slot: when one unit of work is held, escalated, blocked by a resource or dependency condition, or waiting on an acceptance, discretionary verification or authority decision, authorized, safe work that it does not affect keeps going (AEW-FR-16.d, EW-U08.j, CNI-03.d). The held unit's dependent effects and completion claims stay withheld until their actual governing conditions are met (CNI-03.d). R-01 keeps and shows CNI's existing authorization of independently eligible work and a source-qualified, scoped wait for the held unit; it imposes no universal stop and asks for no synthetic progress to keep a queue position, and it gains no authority to change CNI state (R01-12). Independence is affirmative: a missing impact relationship is not independence (R01-12). Done when a held or escalated unit leaves unrelated authorized work running while its own dependent effects and completion claims stay held, one optional investigation or one unrelated flaky test no longer freezes independent work, and work with no recorded impact relationship to the held unit is not run as independent on that ground

**Source:** Row spec RS-41 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-12 with A-09's CNI-03.d, A-04's EW-U08.j and A-01's AEW-FR-16.d; A-15, docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md; A-09, docs/contracts/A-09/A-09__AEW-coordination-native-integration-boundary-contract-candidate-v0.2.2.md; A-04, docs/contracts/A-04/A-04__AEW-engineering-workflow-umbrella-contract-candidate-v0.4.md; A-01, docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md

**When:** **Unscheduled.** It waits on no other row. It matters more once F10 raises mutating_concurrency's default to 2 after E151 merges, which the operator placed after first use (item 1 of the board decisions of 2026-11-06). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Neighbours: E151, the launch conflict check (CNI-03.a, .g), and F10 (HOLD-06, restored by the match at Internal alpha, HEB-06.c), the raise of mutating_concurrency to 2 after E151. It replaces F11, which the match dropped: F11's scheduler parts are built or are R-DEC-04's RUN auto-run, and this obligation is not a scheduler for ready work. The match lands it with the unattended mission (A-42, STG-18): A-42's checks MSN-Q13 and MSN-X02 expect independent Tickets to continue under RUN while a question is held, so the match ties this row to the mission; no decision places it in V-01 or any milestone, and that placement is the operator's. Other positions' requirements that cite AEW-FR-16.d (ADC-07.n, ADC-08.k, ADC-09.e, AEV-07.d, AEV-08.b, AEV-08.e, HEB-06.c) stay with their own rows, and A-01's scenario AS-27 cites it too. It is not the launch conflict check and not a concurrency raise. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E299/`, oldest first (`python tools/register.py show E299`).*

### E300

**Work:** Intervention safeguards for in-flight work. A destructive response (cancelling, terminating, changing privilege, reassigning scope or skipping assurance) never has a stall, nonconvergence or health heuristic as its only recorded basis, whoever acts: the Lead, another agent or a service. The decision that applies to that specific effect, the negative evidence, the current authorization and the loss and recovery policy must support it (R01-20, AEW-FR-25.b). A discretionary intervention that may destroy active context needs permitted authority and qualified recovery or loss handling (AEW-FR-25.d). For degradation that is not an emergency, the response starts with observation and proportionate non-destructive options (a diagnostic query, advice, waiting, a safe yield, a qualified relaunch), and every intervention, by the Lead or automatic, is recorded with its actor and that actor's authority, the exact subject, what was observed kept apart from what was inferred, the non-destructive steps tried or why none applied, the proposed benefit, the risk of lost context or unknown effect, and the expected outcome (R01-19). Qualified safety-critical protection and a separately authorized emergency act under their own adopted rules. Done when a conformance test shows that a destructive response whose only recorded basis is a heuristic is not taken, and that each intervention carries its record

**Source:** Row spec RS-42 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirements R01-19, R01-20 and A-01's AEW-FR-25.b, AEW-FR-25.d; A-15 is adopted at `docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md` and A-01 at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`

**When:** **Unscheduled.** Its conformance test against a heuristic basis is held when U1 (the run health projection, which the hold match restores from HOLD-15 at On measured need) lands, and U7's automatic interrupt waits on this row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Neighbours, both restored by the hold match: U1 produces the advisory `stalled` result this row keeps from being a destructive basis; it has no lifecycle authority, so it does not itself serve R01-20. U7's interrupt keeps the session but cancels the in-flight tool call (AEW-FR-25.a), so it waits on this row (accepted with the batches, item 1), and this row's R01-20 governs whether it may fire on U1's advisory STALLED alone. F36 (HOLD-15) serves AEW-FR-25.c, the context-preserving handoff. Not this row: the nonconvergence evidence and repeat-operation rows, E298 (RS-40) and E305 (RS-47), from HOLD-15 (AEW-FR-24.b, .c, .e, R01-16, R01-17), whose diagnoses this row keeps from being the sole basis; R-01's recovery contract row, E303 (RS-45) (R01-29 to R01-33); R-01's conformance suite row, E302 (RS-44) (R01-41), which collects this row's test. An operator's Stop now is HEB-07.c's operator disposition, not a response to degradation, so R01-19's ladder does not gate it (A-34's I2 profile restates R01-19 so, `docs/contracts/A-34/I2-PROFILE.md:124`). Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E300/`, oldest first (`python tools/register.py show E300`).*

### E301

**Work:** Plan-invalidating discovery propagation: a credible, material finding by a worker that invalidates the plan reaches the responsible coordination authority, CNI/ADC (AEW-FR-24.d), with qualified scope and basis identity and its source's qualification, including the consumers it affects and what is still unknown (R01-18). A health heuristic cannot itself revise accepted objectives, clear holds or announce a source contradiction as governing truth (R01-18). Done when a worker's discovery that an Epic dependency is invalid reaches the coordination authority with that identity instead of staying local to the worker

**Source:** Row spec RS-43 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-18 with A-01's AEW-FR-24.d; A-15, docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md; A-01, docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md

**When:** **Unscheduled.** After F41.12, which it builds on. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** It builds on F41.12 (HOLD-04, restored by the match, Unscheduled), whose worker design_decision_required raises an unplanned consequential choice. It is separate from A-05's ADC-09 row, E270 (RS-11), from HOLD-05: this row carries the finding to CNI/ADC, and the impact scope and protective disposition are decided there, never by this row. The other requirements that cite AEW-FR-24.d go elsewhere: A-04's EW-U03.d to E158 (the consult); EW-U09.b to A-05's ADC-09 row; EW-U09.i to CNI's link vocabulary (A-41, STG-17) and I-5's commands (A-29). A-01's scenario AS-37 is not a row: it checks this row together with A-05's ADC-09 row. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E301/`, oldest first (`python tools/register.py show E301`).*

### E302

**Work:** R-01's conformance suite. Independent producer, consumer, VM, advisor and operator tests cover shared-parent admission across generations and pools, meter and attribution forgery, protected settlement and gateway or credential bypass, owner-derived intent equivalence across client-key changes, unsettled provider charges, worst-case paid requests, effects during dispatch, refusal of an unqualified writer, healthy idle against a destructive heuristic, root-lineage advisor fan-out and unauthorized spawn, scoped HOLD and recovery, a missed wake and the maximum reconciliation interval, late custodian bills and results, resource-accounting disclosure, and safe unsupported modes. Each report states its subject, the exact policy or source witness, the profile, the supported limits, false-positive rates and residual unknowns. Tabletop JSON alone is not live conformance: it is done when the suite runs live against the built R-01 rows and reports those fields

**Source:** Row spec RS-44 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-41; A-15's adopted text: docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md

**When:** **Unscheduled.** It lands with R-01's resource-control writer and admission row, E304 (RS-46), and the other R-01 rows the match routes beside it, whose behaviour it tests. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-15 to this spec. It is a separate row from R-01's resource-control writer and admission row, E304 (RS-46) (R01-02, R01-05 to R01-07, R01-10, R01-39, R01-40), with which it lands; that row builds on E97 (the relay's meter) and E98 (the paid-class qualification). Its cases exercise the rows beside it: the recovery contract, E303 (RS-45) (scoped HOLD and recovery), advisor capacity admission, E294 (RS-36), advisor spend bounds, E295 (RS-37), and F7's fan-out caps (HOLD-05, Internal alpha) for root-lineage fan-out and unauthorized spawn, wakes, E307 (RS-49) (missed wake and the maximum reconciliation interval), supervision under detach and custodian drain (late custodian bills and results), intervention safeguards, E300 (RS-42) (healthy idle against a destructive heuristic) and the disclosure-safe projections (resource-accounting disclosure). It is not a tabletop exercise: tabletop JSON alone is not live conformance. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E302/`, oldest first (`python tools/register.py show E302`).*

### E303

**Work:** R-01's recovery contract. A crash, a refusal, a local tool error, an incomplete check, a design defect and inconclusive evidence stay distinct, each classified by its owner: HEB the observable process and effect outcomes, AEV the check evidence, and the Lead or an eligible adjudicator a judgment-bearing failure under ADC; a mechanically detected failure never becomes permission to repair scope or to override an assurance HOLD. Automatic repetition happens only for a recovery class that competent policy or profile declares idempotent or non-effecting, under the exact original operation intent, its attempt identity, unchanged qualified accepted input and a current resource and authority basis, and only when the competent owners qualify adverse evidence and unconfirmed effects as absent or resolved for that exact repeat; an unresolved HOLD on proven-independent work neither blocks it nor disappears, and missing impact closure is not proof of independence. Attempt, total cost, elapsed time and advisor spend ceilings are keyed to the stable work identity and the owner-qualified original intent with its ancestor policy scopes, so a reissued key, a reworded request or a changed client tag never resets one, and independent per-work and ancestor ceilings apply even when intent equivalence is unresolved; prior attempts, bills, encumbrances, adverse findings and the work basis carry across detach, handover, model or provider restart and custodian drain, only an attributable competent authorization grants extra headroom, and exhaustion leads to a held or waiting decision, not a new identity. An uncertain remote or non-idempotent effect stays UNKNOWN_EFFECT under its original intent and is reconciled through the protected effect and owner-specific result path, never retried as a second effect on timeout. A custodian-held verifier result or an old-generation communication confers no new authority. Recovery, retry, advisor intervention and model change keep the applicable findings and HOLDs, work versions, accepted closure and evidence lineage, and no retry success supersedes a separate adverse determination without explicit competent resolution. It is done when tests show each failure kind recorded apart under its owner, a repeat refused outside a declared class or while an effect is unknown, a ceiling holding across a reissued key, a custodian-held result or an old-generation message granting nothing, and a finding surviving a successful retry

**Source:** Row spec RS-45 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirements R01-29 to R01-33; A-15's adopted text: docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md

**When:** **Unscheduled.** It builds on F15.6, its launch-failure part, which the match places at V-01; R01-31's advisor spend ceiling waits for the advisor spend bounds row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Routed from HOLD-15 to this spec. F15.6 (a HOLD-06 member the match restores at V-01: R5-3, the fail-closed relaunch of a launch_failed run with its termination, credential and no-side-effect proofs) is the launch-failure part of R01-30 and the no-side-effect basis R01-32 builds on; it is not rebuilt here. F15.7 (restored On measured need) is a neighbour, and E149, the 429 re-drive (after first use, item 6 of the board decision of 2026-11-06), is a neighbouring automatic repetition. R01-31 sits in this row; it owns R01-31's advisor spend ceiling, and the advisor spend bounds row (E295 (RS-37)) builds beside it owed beside it (with AEW-FR-26.e and R01-23's cost part). It is not O-01's separately planned operator command profile, which R01-32 says is not an adopted clause or a bypass: protected operator commands stay governed by the adopted AOI, ADC and HEB text. R01-32's rule that custodian-held verifier results and old-generation communications confer no new authority is part of this row, beside the detach and drain row (R01-34). R-01's conformance suite tests scoped HOLD and recovery. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E303/`, oldest first (`python tools/register.py show E303`).*

### E304

**Work:** R-01's resource-control writer and admission path. Positive available capacity comes only from a protected resource-control writer naming the resource, its policy and ancestor scopes, the epoch, a qualified complete account of live leases, reservations and observed and unsettled provider consumption, a comparable price version and the policy witness; an agent report, an unprotected compare-and-swap on agent-writable storage, a stale usage read or a local UI estimate is not that proof (R01-06). Every consequential resource assertion names its competent producer, subject, exact work and run, root grant and generation as applicable, policy scope and ancestor scopes, policy and price version and original operation intent; the intent is assigned by the competent coordination or effect-admission owner, and a requester-supplied intent or idempotency key is only an attributed alias (R01-02). Resource decisions keep concurrency and scarce model, advisor and fixture capacity, and rate and quota limits, apart from monetary spend and wall duration, and no one dimension silently substitutes for another (R01-04 in part, (c) and (d)). Limits, prices, priorities and time windows keep a persistent policy-scope identity apart from any attachment, Lead generation, grant, run or call; every child allocation charges each enclosing shared limit, and a generation change, handover, nested advisor or alternate pool mints no new budget. Headroom is counted against settled consumption, active reservations, still-chargeable in-flight work and unpriced or late-billing exposure without omission or double deduction, and only the operator or ADC policy owner adds headroom (R01-05). Competing admissions for an exclusive seat or a shared parent cap are serialized against the same parent scope by a protected decision using conditional commit, fencing or an equivalent, and parallel child pools or a generation handover never reuse shared headroom (R01-07). A reservation keeps its original scopes through crash, handover, lost response or lease expiry until the competent owner proves release, settlement or an expressly bounded expiry that safely accounts for residual work and charges; a stopped heartbeat, an old generation's release or a duplicated receipt erases nothing (R01-10). A change in policy, price, entitlement, parent roster or shared capacity between observation and effect forces a new comparison and admission as relevant, and no local reservation token can be double-spent or renewed by a stale generation (R01-39). An unknown provider or quota state reads apart from confirmed exhaustion, permission denial and free capacity, and a missing bounded maximum stops a hard-limit claim for that paid class without stopping proven independent non-billable work (R01-40). Missing, contradictory or non-comparable identity reads NOT_ESTABLISHED, never positive availability. Done when the admission path gives these answers in each case the requirements name, and R-01's conformance suite checks them

**Source:** Row spec RS-46 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirements R01-02, R01-05 to R01-07, R01-10, R01-39 and R01-40, and R01-04 in part, (c) and (d); A-15, docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md

**When:** **Unscheduled.** After E97 (the provider relay's meter) and E98 (R-01's qualification of the paid class), V-01's build items after I-6, which it builds on. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** It builds on E97 and E98, which stay their own rows: the meter takes usage from outside the metered lineage and the qualification decides where a mission's cap is MANDATORY_HARD; this row is the writer and admission decision over them, not a second meter. On the accounting path: F25 (HOLD-21, restored by the match at V-01, the usage read side) and E97, which carries HOLD-20's F18.15 as a merge note. R01-04's parts (c), concurrency and scarce capacity, and (d), rate and quota limits, stay with this row; F25 serves (a) and (b). Neighbouring owed rows from the same match, each its own row: R-01's conformance suite (R01-41), which lands with this one; R-01's recovery contract (R01-29 to R01-33, beside F15.6); advisor capacity admission and advisor spend bounds. F7 (restored at Internal alpha) keeps the non-spend fanout budgets. Policy change for effects already in flight follows ADC-08.f, and a provider substitution serving mandatory assurance meets ADC-08.l. It is not the usage view and not the mission's cap issuance. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E304/`, oldest first (`python tools/register.py show E304`).*

### E305

**Work:** Repeat-operation usefulness: AEW detects credible repeated unproductive operations from the attempt outcomes and relevant work changes it has (AEW-FR-24.b). A suspected loop is judged against comparable attempts, material changes to input or configuration, new diagnostic evidence and meaningful outcomes, never against repeated command text or a similar activity pattern alone (R01-16, AEW-FR-24.e). Work that repeats on purpose, such as fuzzing, randomized validation or polling that is legitimately waiting on an external effect, stays eligible within declared comparability bounds (R01-16). Done when three materially unchanged timeout attempts with no new diagnostic information are recognized, and a valid, evidence-producing randomized regression run is not classed as unproductive because its invocation command is unchanged

**Source:** Row spec RS-47 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-16 with A-01's AEW-FR-24.b and AEW-FR-24.e; A-15, docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md; A-01, docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md

**When:** **Unscheduled.** It waits on no other row. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Neighbour: U1 (restored by the match On measured need, with F41.8 as its slice), which owns stall detection (AEW-FR-24.a) and claims nothing of AEW-FR-24.b or .c. With F19 frozen, U1 no longer carries D10's repetition field; this row may take it up as an input. What AEW does about a detected loop is not this row: no destructive response may rest on such a heuristic alone, which is the intervention-safeguards row, E300 (RS-42), from the same match (AEW-FR-25.b, AEW-FR-25.d, R01-19, R01-20). Nonconvergence is its own row (R01-17). A-01's scenario AS-11 checks this row with U1, the nonconvergence row (R01-17, AEW-FR-24.c) and the intervention rows. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E305/`, oldest first (`python tools/register.py show E305`).*

### E306

**Work:** Wait and yield. Work that cannot productively advance gives up execution capacity it does not need, with no manufactured busywork such as calling a model to hold its place in an advisor queue (AEW-FR-27.b). A blocked invocation may relinquish compute or advisor capacity under a competent HEB execution and custody transition, while CNI keeps the blocked work's identity, its outstanding dependency and its continuation intent. Yielding does not erase grants or imply they stay current indefinitely, and any in-flight effect and lost context are represented explicitly (R01-25). Done when a blocked invocation yields and its capacity is released while CNI still shows the work, what it waits on and that it is to continue, with no model call made to hold its place, and its record states the in-flight effect and the context lost

**Source:** Row spec RS-48 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-25 and A-01's AEW-FR-27.b; A-15 is adopted at `docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md` and A-01 at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`

**When:** **Unscheduled.** The HEB transition it uses is HEB's release of the capacity the child held (I2R1-8, A-34's I2 profile, `docs/contracts/A-34/I2-PROFILE.md:270`), A-34's only adopted transition in R01-25's sense; it rests on that and on CNI's waiting state (A-41's link vocabulary, STG-17), both named in R01-25. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** One of two rows: the wake reconciliation row, E307 (RS-49) (HOLD-15), makes a resolved blocker actionable again; this row only yields and keeps the blocked work. Not this row: AEW-FR-27.a, independent work continuing, which is the unattended mission's (A-42, STG-18) through CNI-03; AEW-FR-27.d and R01-27's work-content part, served by F36 (HOLD-15); requalifying before resuming (R01-28), the mission's preflight; releasing a stale reservation (R01-10), R-01's resource-control writer and admission row, E304 (RS-46), from HOLD-15. A yield that keeps the process alive (a quiesced execution) is not this row either: no adopted owner fact defines one (A-34's I2 profile, `docs/contracts/A-34/I2-PROFILE.md:31`), so it waits on I2-B1's owner fact (backlog at `:347`), and a builder does not invent a quiesce. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E306/`, oldest first (`python tools/register.py show E306`).*

### E307

**Work:** Wakes. A qualified resolution of a blocker becomes discoverable as bounded eligibility to continue or to be reassigned, without the waiting worker polling a model (AEW-FR-27.c). A qualified deterministic reconciliation owner that uses no model compares waiting items with CNI's current block-owner dependencies, at a maximum interval the selected profile declares and verifiably supports and on attach or resume, so a lost notice cannot strand work without a diagnosis anyone can see. If that bound passes after a qualified resolution with no delivery or reconciliation, it shows WAKE_OVERDUE to eligible Lead or operator attention, with the exact subject, the source and basis, the last comparable check and the uncertainty. Delayed, duplicated and reordered wakes recheck the current blockers, and a stale wake cannot clear a newer one. Where no qualified scheduling or reconciliation facility can meet the declared bound, the wake service reads NOT_ESTABLISHED rather than claiming supported liveness, and independent work is kept (R01-26). Done when a resolved blocker reaches its waiting item within the declared interval with no worker model call, a dropped notice is caught at the next reconciliation or shown as WAKE_OVERDUE, and a stale wake leaves a newer blocker in place

**Source:** Row spec RS-49 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-15), routing A-15's requirement R01-26 and A-01's AEW-FR-27.c; A-15 is adopted at `docs/contracts/A-15/A-15__AEW-R01-Resource-and-Progress-Supervision-Contract-candidate-v0.2.1.md` and A-01 at `docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md`

**When:** **Unscheduled.** After the wait/yield row, E306 (RS-48), whose waiting items it reconciles, over CNI's block-owner dependency membership (A-41's link vocabulary, STG-17). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** One of two rows: the wait/yield row, E306 (RS-48) (HOLD-15), is the yield; this row is the wake. Messaging (F9 with F9.1, HOLD-09, and E175), switched on after the consult by item 2 of the hold-match batches record, may carry a notice; this row is what catches one that is lost. E158's wake is the Lead's ingest of an ended consult at its next credentialed call, not this reconciliation owner for waiting work. E66 (held in HOLD-06) is dropped by the match: no requirement asks for wake parity between Linux and Windows, only honest per-profile qualification, which NOT_ESTABLISHED gives here. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E307/`, oldest first (`python tools/register.py show E307`).*

### E308

**Work:** IF-13's deployment-profile controller, beyond the first handlers I-6 builds (STG-14). It keeps the profile definition, the observation, the per-capability assessment, the snapshot and the transition receipt as separate records, each with its own owner, version and source (IF13-01). The profile, host installation, effective principal, harness, provider, plugin, tool and route inventories, generation, release binding and configuration revision are each identifiable on their own, and a user-supplied alias is never an owner-issued change or operation identity (IF13-02). The same canonical identities, authority rules, effect intent, refusal semantics and recipient duties hold under the general and workplace bindings, and OS, harness, network and provider stay typed deployment attributes, never substitutes for work, grant or operation identity (S01-01). A selected deployment manifest binds the profile ID and version, release context, host and principal, harness and effective config digest, reachable effects, provider route, credential boundary, protection evidence and capability classes, with its selected, observed and qualified fields kept distinguishable (S01-02). A versioned definition allocates each capability exactly once as a functional prerequisite, a protected-effect gate or optional, and declares its declared, observed and qualified facts machine-readably (IF13-04, S01-19). Each assessment names its capability class, scope, issuer basis, evidence, epoch and expiry, and one of QUALIFIED, NOT_ESTABLISHED, UNAVAILABLE, STALE, FUNCTIONAL_ONLY or UNSUPPORTED, with no aggregate ready status (IF13-06, S01-25). A missing, changed or incomparable basis downgrades only the affected claims (IF13-08); success on one host, route, account, OS or version establishes no protected capability on another combination without demonstrated comparability, and a workplace binding may add requirements but never relaxes the portable floors (S01-03); an identity change, replacement, expiry or revocation invalidates only the affected assessments (IF13-14). A requested target stays apart from the effective configuration: a transition carries a controller-issued identity bound to one request fingerprint, predecessor revision, target and source generation (IF13-11), its states REQUESTED, CHECKING, HELD, APPLYING, EFFECTIVE, FAILED, UNKNOWN_EFFECT and SUPERSEDED stay distinct per route, and a split between the stored revision and the actual route is UNKNOWN_EFFECT for that route until reconciled (IF13-12). Switching context, harness, plugin, adapter, account, principal or endpoint creates an attributable new effective basis and rechecks the applicable authority and qualifications; no stale credential access, protected lease, release grant or currentness witness carries across a noncomparable transition, and a website save or pending operation never reports activation before the protected transition or qualification succeeds (S01-22). A binding that meets its functional prerequisites may become functionally EFFECTIVE with controller_qualification=NOT_ESTABLISHED and its protected gates held, so General Local works with no organizational certificate, account or gateway (IF13-10, IF13-19, S01-05, IF12-07). Nothing the controller records grants execution, clears a hold or promotes policy: each consequential effect is still admitted at its own boundary with every required gate (IF13-09, S01-07, S01-23, S01-24), and a profile switch clears no source, recipient, grant, provenance or credential restriction (IF13-17). The CLI and the site show requested and effective apart, with the evidence class, freshness, transition state and a recipient-safe blocked reason, and a profile read reveals nothing hidden (IF13-15, IF13-16). Done when common fixtures run under the general and workplace bindings with the same allowed and denied outcomes for equivalent facts, differences in protection evidence shown rather than normalized away, and no G1 to G4 or D-01 W1 to W5 qualification carried over from functional parity (S01-27)

**Source:** Row spec RS-50 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-17 and HOLD-20), routing A-17's requirements S01-01 to S01-03, S01-05, S01-07, S01-19, S01-22 to S01-25 and S01-27, A-18's IF13-01, IF13-02, IF13-04, IF13-06, IF13-08 to IF13-12, IF13-14 to IF13-17 and IF13-19, and A-20's IF12-07; the adopted positions docs/contracts/A-17/A-17__AEW-S01-Portable-Hosting-and-Deployment-Profile-Contract-candidate-v0.2.1.md, A-18__AEW-IF13-Profile-State-and-Transition-Contract-candidate-v0.2.md and A-20__AEW-IF12-Model-Access-Delivery-and-Recipient-Boundary-Contract-candidate-v0.2.md

**When:** **Unscheduled.** After I-6 (STG-14), whose first IF-13 handlers it extends. Whether its design row comes now or after first use is the question the hold match put to the operator for HOLD-17; the batches record of 2026-11-06 does not answer it, so it stays the operator's. New design stops until the first receipt, except what first use surfaces (the operator's decision of 2026-11-02). Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** One row for both heads: HOLD-20's route for IF12-07 names the same new row HOLD-17 owes for S01-05 and S01-27. It is A-17's row, with A-18. What it is not: the first handlers stay STG-14's (I-6, A-39, Now item 15): IF-13 recording a successor revision and requesting its transition (I6-04, with IF13-03), the LOWERS_ADOPTED_FLOOR refusal (I6-04.b), EFFECT_CONFIRMED never meaning effective (I6-04.e) and the revocation (I6-08). Qualifying a host's deployed profile from outside the measured lineage (IF13-05, IF13-07, S01-09) is the host assessor's build (A-51, STG-26), whose register row is STG-26; this row records assessments and does not qualify a host. Likewise S01-02's observed reachability digest needs S01-09's independent completeness basis, which is the host assessor's (A-51, STG-26): this row records that basis and does not produce it. IF13-13 is F31's (HOLD-17, V-01); IF13-18 is E129's, after first use; S01-12 to S01-14 and S01-28 are E97 with E98 (V-01); S01-29 is E123's. IF13-17's last sentence, data migration on its own owner path, is the upgrade path's (A-46, U-01, STG-22; U01-07, U01-R12), whose row the build board's SYS-33 lists as owed. Two further parts of this row from HOLD-17's routes: the 'organization' launch provider's work binding, which HOLD-17's F18.4 merge sends to IF-13's controller while the rest of F18.4 merges into E123 (its provider_access profile) and E35's H-2 (its pin qualification half); and S01-21's profile statuses, which HOLD-17 routes to this row as other work (so S01-21 is not among this row's requirements), while STG-15 keeps the capability status and the D-01 read wire (E181) keeps the site's reads. From the routes and the match: the direct-provider route through the relay already runs with no gateway or organizational certificate (relay.py:1-24), and S01-28's honest meter class is E97 with E98; F18.10's 'existing-host attach only where the gateway path is proven', dropped by the match, is one instance of this row's activation predicate (IF13-04, S01-24), with its gateway HOLD-20's F18.8; F18.6, restored Unscheduled, keeps a shared-principal host as a NOT_ESTABLISHED label (IF13-19) rather than a refusal; the match also routes AEW-FR-34's deployment-profile half here. Neighbours: profile reads exposed on the dashboard follow D-01's projection rules (IF13-16), whose production read wire is the V-01 row after I-6, E181, a neighbour, not this row; the site shows requested and effective here, while a site write comes later on the typed command path after I-6's G3-consented change (the batches record, item 3); E125, the local readiness surface, names setup problems before any Ticket. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E308/`, oldest first (`python tools/register.py show E308`).*

### E309

**Work:** The IF-12 call record at the provider relay (IF12-01, IF12-03, IF12-12 to IF12-14, IF12-17). For each model call it keeps the original request and its effect, the exact recipient and the response, and issues no policy, budget, grant, accepted evidence or qualification of its own: a model call is a potentially chargeable and externally disclosive effect even with no write permission. The original call, each dispatch attempt, the provider's request id where one is supplied, the generation, the response or stream and the eventual billing item stay separate and mapped, so a reconnect, a retry or an SDK substitution never recasts the same uncertain call as a fresh paid effect. The original call also binds IF12-02's remaining fields, the WIS work and revision, the attachment and generation, and the selected IF-13 snapshot, and a user-generated request id, idempotency key or lineage header is held as an alias, never a fresh intent or spend reset. Each call is in one provider effect state: PREPARED, ADMISSION_HELD, DISPATCHING, SENT, STREAMING, COMPLETED_OBSERVED, FAILED_BEFORE_SEND, OUTCOME_UNKNOWN, RECONCILING or SETTLED_OR_CLOSED; a local timeout is not proof of no remote effect or charge. Where K-01 or P-01 context is delivered through it, the record names the ingress that actually receives and qualifies that packet (the relay only where it genuinely hosts that ingress) and that ingress's own stage, PREPARED, ATTEMPTED, DELIVERY_ACKNOWLEDGED or NOT_ESTABLISHED, never reading a provider's SENT or a streamed reply as that acknowledgement. A SENT or unknown call is never redispatched automatically after a timeout, detach, cancel or relay recovery without the provider's evidence of no effect or a separately qualified idempotent mechanism bound to the same original intent; it is reconciled by its original operation and provider references, and the uncertainty stays open. Cancel requested, local stream disconnected, upstream cancellation observed and no additional charge proven are four claims, never one; stop, drain or revoke fences new calls, keeps late results, and reports the provider effect and charge uncertainty as they are. Its logs, traces, retries, errors and live status carry no secret, no private work or reviewer existence and no restricted prompt derivative to a recipient or viewer not entitled to them, and usage and call status are shown only within AOI and D-01 rights. So a call interrupted after it was sent reads as unknown or reconciling, is not resent on its own, and no message says that no request was sent

**Source:** Row spec RS-51 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-20), routing A-20's requirements IF12-01, IF12-03, IF12-12 to IF12-14 and IF12-17; the adopted A-20 at docs/contracts/A-20/A-20__AEW-IF12-Model-Access-Delivery-and-Recipient-Boundary-Contract-candidate-v0.2.md

**When:** **Unscheduled.** IF12-12's context-ingress acknowledgement half follows the K-01 and P-01 increments, which V-01's wire track selects before I-7. The match recommended HOLD-20's other gateway rows Unscheduled while the designer's build board holds that gateway work frozen, except E123. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** One row: every route names the same record. E97 (the relay's meter, V-01) binds each paid call it observes to the operation it was admitted under (IF12-02, routed to E97 as other work); IF12-02's remainder (the WIS work and revision, the attachment and generation, the selected IF-13 snapshot, alias handling) is served with this row without being one of its requirements, as the source-release row does for S01-26. E149 (the 429 re-drive, placed after first use by the board decision's item 6) is the one redispatch so far admitted on the provider's evidence: the designer's ruling 9 in the decision record of 2026-10-30 reads a 429 as the provider's evidence of no effect (IF12-13), each retry its own attempt (IF12-03) checked again at dispatch (IF12-10). E156 already keeps refused proxy targets bounded and escaped in the run record. The relay already counts a stream cancelled only when the client left before the response's end (`relay.py`). Not F18.8, the dispatch-time route and model check, which at this register is still a HOLD-20 member and which the match restores as a row at Unscheduled. No hold member serves R01-31, R01-32 or R01-34, IF12-14's basis. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E309/`, oldest first (`python tools/register.py show E309`).*

### E310

**Work:** The source-release check at each external model delivery (S01-17, IF12-08, IF12-09). Before AEW delivers a governed payload or fragment to an external model, the actual provider, account and recipient, and the logging and retention destinations, are qualified against the restrictions of each source and work owner whose content the request carries, by one of two proofs: the owner-qualified lineage, versions, restrictions and allowed recipients of every material original or derived fragment and tool result; or the complete readable and introducible context of that invocation, later dynamic additions included, shown from outside the agent's lineage to be bounded and unchanged through delivery or competently invalidated, every member of which is owner-qualified for that recipient and those destinations. The proof is current at each actual disclosure, and covers request bodies, prompt fragments, tool outputs, streamed material, retries, diagnostics and logs. A request of mixed or unknown composition (summaries, paraphrase, embedded references, tool errors, agent memory, context added in a continuing session) respects the intersection of its sources' restrictions; where any reachable or newly introduced content may carry a narrower entitlement, the whole-universe proof does not apply, and only a per-fragment derivation qualified on its own will do. A mount list, an agent-authored index, a worker-set public flag, a profile string or permission to read never counts as either proof, and on a same-UID host closed coverage is never inferred from the workspace directory. The relay is not the source-policy authority: each source's owner decides who may receive it, and no semantic DLP is claimed without controls that provide it. So a delivery whose proof is missing or not current, or whose route or recipient entitlement is unqualified, is withheld, and the permitted work beside it goes on

**Source:** Row spec RS-52 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-17 and HOLD-20), routing A-17's requirement S01-17 and A-20's requirements IF12-08 and IF12-09; the adopted A-20 at docs/contracts/A-20/A-20__AEW-IF12-Model-Access-Delivery-and-Recipient-Boundary-Contract-candidate-v0.2.md, and the adopted A-17 at docs/contracts/A-17/A-17__AEW-S01-Portable-Hosting-and-Deployment-Profile-Contract-candidate-v0.2.1.md

**When:** **Unscheduled.** It comes after the K-01 and P-01 increments it reads, which V-01's wire track selects before I-7; V-01's knowledge is history and source lookup only. The match recommended HOLD-20's other gateway rows Unscheduled while the designer's build board holds that gateway work frozen, except E123. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** One row for IF12-08 and IF12-09: IF12-09's route is 'with IF12-08's row', and HOLD-17's match routes S01-17 to the same row. Not F18.8, which at this register is still a HOLD-20 member and which the match restores as a row at Unscheduled: F18.8 checks the route and model at each dispatch (IF12-10, that part), while this row checks what the request discloses to that route. S01-17's other claims (current source and status, the G1 material package, the W4 protected read, the G4 outage reader, assurance, map and Knowledge claims) are grounded in each source owner's own qualification and are not this row's work. HOLD-17's match routes S01-26's disclosure at the actual delivery boundary here as other work (its record-content half is STG-15's CAPR-10), so it is served with this row without being one of its requirements. Not the relay's meter (E97) or the paid class's qualification (E98), and not the relay's honest same-UID status, which is its own row (IF12-06). The IF-12 call record is a separate row. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E310/`, oldest first (`python tools/register.py show E310`).*

### E311

**Work:** The relay's honest status on a same-UID host (IF12-06). Where the relay and the active provider key run as the same user as the worker, the relay claims what it does there, transport, routing and cooperative usage observation, and reads credential custody, non-bypass, source-delivery enforcement and authoritative per-task metering as `NOT_ESTABLISHED` until independent proof qualifies each one. Passphrase protection at rest and one unlock at start are shown as hygiene and convenience, not as protection at run time. So on such a host no status, readiness line or report claims any of the four

**Source:** Row spec RS-53 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-20), routing A-20's requirement IF12-06; the adopted A-20 at docs/contracts/A-20/A-20__AEW-IF12-Model-Access-Delivery-and-Recipient-Boundary-Contract-candidate-v0.2.md

**When:** **Unscheduled.** No decision or adopted text places it. The match recommended HOLD-20's other gateway rows Unscheduled while the designer's build board holds that gateway work frozen, except E123. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** Neither E98 nor E124 is this row: E98 (V-01) qualifies only the paid class's meter on a host and provider, so per-task metering reads as qualified only where E98 qualifies it; E124 (Unscheduled, after first use) keeps the key from other code running as the operator and adds nothing against agents. E123 (Now) presents the provider's client certificate, and HOLD-17's match merges F18.4 into it as a note only, which labels custody NOT_ESTABLISHED on a shared-principal host under S01-11 and IF13-19: that note labels the client-certificate key's custody on E123's path, while this row is the relay's status across all four claims (custody, non-bypass, source-delivery enforcement, per-task metering). The match's F18.8 entry (still a HOLD-20 member at this register, restored as a row at Unscheduled) limits the relay's 'only custodian' claim on a same-UID host to transport and cooperative observation, by IF12-06 and S01-11; this row is where the status says so. The readiness surface (E125) is a neighbour, not this row. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E311/`, oldest first (`python tools/register.py show E311`).*

### E312

**Work:** IF-10's provider outage and uncertainty states (IF10-18): a provider call's outcome is distinguished as one of provider unreachable, quota exhausted, policy denied, ambiguous charge, attribution unresolved, cap source unavailable or `UNKNOWN_EFFECT`, never folded together. A gateway restart or a failed stream is never read as costing nothing, no second paid call is made silently and no provider is substituted silently, and independent source-only or mock work continues where it is entitled to. It is known done when each of the seven states is distinguishable; a gateway restart or a failed stream never yields a zero-cost record; no second paid call or provider substitution happens silently; and entitled source-only or mock work continues through an outage

**Source:** Row spec RS-54 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-21), routing A-21's requirement IF10-18; A-21 at docs/contracts/A-21/A-21__AEW-IF10-Resource-Policy-Admissibility-and-Accounting-Interface-Contract-candidate-v0.2.1.md:53

**When:** **Unscheduled.** It waits on the provider relay's meter (E97), the one accounting point on the provider path; on R-01's resource-control writer and admission path, E304 (RS-46) (A-15), which tells a provider outage from confirmed exhaustion at admission (R01-40, R01-02), so the outage distinction is not built twice; and on A-52's resource-ceilings row (STG-27), whose typed gate at each dispatch (IF10-08) returns `UNKNOWN_EFFECT`. Neither of those two rows has a register id yet. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** The route: neither A-52 nor I-6 cites IF10-18, and O-02's stage (STG-21, A-45) lists it as not an input. Closest neighbour: R-01's resource-control writer and admission path, E304 (RS-46) (A-15), to which the hold match routes R01-40 (A-15's provider and external quota outage: unknown availability, prices or chargeability kept apart from confirmed exhaustion, permission denial and free capacity, with only separately authorized provider substitution) and R01-02 (policy change, provider outage, after E97 and E98); IF10-18's own Basis line cites R01-08/40/43. This row is IF-10's interface states, not R-01's writer, which tells outage from exhaustion at admission. A-52's adopted rule (RHC-POSITION.md:40) that a broken connection, a timeout or a lost receipt never turns outstanding spend into zero (IF10-15, R01-08, R01-10) is owed in A-52's resource-ceilings row (STG-27) for encumbered spend through IF10-15; this row adds only the restart and failed-stream cases and the distinct states. Not E97, which cites only IF10-13 (the meter outside the metered lineage); not E108, the independent outage reader for AEW's own service (O-02), which does not take IF10-18; not F25's restored row (V-01), which shows an unpriced figure as unpriced rather than zero (IF10-14) but does not distinguish these states on the call path; not I-6's I6-07, which reconciles an operation's unknown or unpriced exposure afterwards. Neighbours: E98 (R-01's qualification of the paid class), and A-52's resource-ceilings row (STG-27), still to be filed as a stage row. A neighbour filed since this spec: E208, a reason code for a provider's quota refusal, which closes into E201. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E312/`, oldest first (`python tools/register.py show E312`).*

### E313

**Work:** A decision-ready request for a premium-cost strategy (AEW-FR-10.e): when a consequential strategy would cost more than the delegated discretion allows, AEW asks the responsible authority to decide, and the request states the strategy's cost and its benefit and how uncertain each is. Until that decision, the more expensive plan is not adopted. It is known done when no materially more expensive plan is adopted unapproved or without its tradeoff explained (AEW-FR-10.e's violation witness). The request decides nothing itself: a grant is the authority's, through I-6's widening (I6-03)

**Source:** Row spec RS-55 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-21), routing A-01's requirement AEW-FR-10.e; A-01 at docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md:198

**When:** **Unscheduled.** It waits on I-6 (STG-14), whose widening (I6-03, a successor revision of the standing policy decision issued under A-24's rules) is the path that grants what the request asks for. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** An A-01 requirement routed through HOLD-21 (IF-10's group). The route: I-6's widening (I6-03) is the path that grants such a strategy, not the proposal, so this row is the request and not I-6's widening. A pending decision of this kind would surface where blocked-on-you shows pending decisions (A-44, STG-20; E101, E102), as the hold match routes AEW-FR-29.b; this row adds no grant power there or anywhere (IF10-01). Not F25's restored row (V-01), which only measures. No open register row cites AEW-FR-10. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E313/`, oldest first (`python tools/register.py show E313`).*

### E314

**Work:** Operator priorities for time versus cost, set per project or per environment in resource policy (AEW-FR-10.d): the operator can give one project or environment a different time-versus-cost priority from another. It is known done when the operator can set different time-versus-cost priorities for two projects or environments, and no project or environment is forced onto one spending objective that cannot be configured (AEW-FR-10.d's violation witness)

**Source:** Row spec RS-56 of the hold match (`ROW-SPECS.yaml`, design workspace `a239a8e`). The hold match of 2026-11-06 (design workspace `cffb1ee`, HOLD-21), routing A-01's requirement AEW-FR-10.d; A-01 at docs/contracts/A-01/A-01__AEW-foundational-requirements-candidate-baseline-v0.4.md:197

**When:** **Unscheduled.** It waits on I-6 (STG-14), the resource policy issuer. Placed, not started: under N = 12 it starts only when the limit's count is under 12.

**Notes:** An A-01 requirement routed through HOLD-21 (IF-10's group); the route adds "in resource policy". No held member or closing work carries it. Not the fair-admission row for R01-11, E294 (RS-36) (operator priorities among admitted work); this row is the time-versus-cost objective per project or environment. Not F25's restored row (V-01, the usage read side), which only measures; not A-52's resource-ceilings row (STG-27, no register row yet), which enforces limits (AEW-FR-10.a, .f), not priorities. Its siblings close elsewhere: .a by F7 (HOLD-05), .b and .f by the wire track (A-34's increments, I-3's commands), .c by the built ledger; .e is its own row. No open register row cites AEW-FR-10. Filed from its row spec by the row-specs register PR

*Later notes: `notes.d/E314/`, oldest first (`python tools/register.py show E314`).*

### E215

**Work:** The pending dialog: a TUI permission ask or form in the Lead's terminal, named as an item. The floor until then is `BOY-09.a`'s idle source, which needs no run active.

**Source:** A-58 (design workspace tag `STG-33-cl-r1`), `CL-R04`, keeping A-44's pending-ask case. E109's data and Q10.

**When:** **Unscheduled.** Its decisions-due item names what the operator owes

**Notes:** Filed by the register PR for A-58

*Later notes: `notes.d/E215/`, oldest first (`python tools/register.py show E215`).*

### E216

**Work:** The wake's follow-on: `CL-B2`'s list, and the gates `CL-Q02` to `CL-Q07`, `CL-Q13`, `CL-Q15` and `CL-Q16`.

**Source:** A-58 (design workspace tag `STG-33-cl-r1`), `CL-B2`

**When:** **Unscheduled**, placed right after steering PR 3, in the small-fixes lane

**Notes:** Filed by the register PR for A-58

*Later notes: `notes.d/E216/`, oldest first (`python tools/register.py show E216`).*

### E217

**Work:** A wake's turn that fails: the Lead is told again once, then attention (`CL-B4`).

**Source:** A-58 (design workspace tag `STG-33-cl-r1`), `CL-B4`

**When:** **Unscheduled**

**Notes:** Filed by the register PR for A-58

*Later notes: `notes.d/E217/`, oldest first (`python tools/register.py show E217`).*

### E218

**Work:** Quiet at rest: `CL-B1`'s three states.

**Source:** A-58 (design workspace tag `STG-33-cl-r1`), `CL-B1`

**When:** **Unscheduled**, for whichever slice next touches attention

**Notes:** Filed by the register PR for A-58

*Later notes: `notes.d/E218/`, oldest first (`python tools/register.py show E218`).*

### E219

**Work:** The turn-end measurement: `CL-R05`'s five questions, and the texts `CL-R05` names change with it.

**Source:** A-58 (design workspace tag `STG-33-cl-r1`), `CL-R05`

**When:** **Unscheduled**, owed by M2 or E206, whichever comes first

**Notes:** Filed by the register PR for A-58

*Later notes: `notes.d/E219/`, oldest first (`python tools/register.py show E219`).*

### E220

**Work:** Provider shapes in what the Lead is shown: whether results and wakes scrub `CREDENTIAL_PATTERNS` as well as AEW's form, now that text is pushed to a model. A whole-channel change.

**Source:** E120's review (2026-11-09); A-58 (design workspace tag `STG-33-cl-r1`)

**When:** **Unscheduled**

**Notes:** Filed by the register PR for A-58: the row E120's review owes

*Later notes: `notes.d/E220/`, oldest first (`python tools/register.py show E220`).*

### E221

**Work:** A background shell reads as a pass: `_SEGMENT` in `progress.py` has no bare `&`, so `pytest tests > out.log 2>&1 &` with exit 0 gives `last_test` a pass and enters `green`. It reads as unknown instead. On `main` too.

**Source:** A reviewer printed it, and the designer read the regex; A-58 (design workspace tag `STG-33-cl-r1`)

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the register PR for A-58

*Later notes: `notes.d/E221/`, oldest first (`python tools/register.py show E221`).*

### E331

**Work:** Settings adopted at the operator's terminal, with no Lead token: `aew manifest adopt`, E164's `aew policy model allow` and `aew policy route`, and `aew authority accept` and `reject`, each through adopt or the authority operation itself, never a new write route. It is refused inside an AEW session, from a non-writer process and without a terminal. The prompt shows each file's diff against the pinned version, and the commit compares the digests shown (a C binding); the record is the operator's own (kind operator, `authorized_by` operator-tty, no Lead actor); a running Lead keeps its seat and meets STALE_POLICY at its next affected step. The code is the weaker-contexts register's to decide: while it is clear on this host the diff takes a plain confirmation, and while a weaker context is live or recent the typed-back code is asked, naming the weaker run. Its PR also rewrites `aew init`'s flagless and partial-flag `next` to the new path, and lands the amendments (ADR-0005 and ADR-0001's lines on who adopts, the surface map's adopt entry, the guides' seat dance)

**Source:** The designer's decision of 2026-11-10 replacing the project-wide revision check (design workspace `ab975c1`), part 3(a), decided by the operator the same day (decision 2); the operator's decision of 2026-11-10 that the weaker-contexts register decides the code; the designer's answer of 2026-11-10 on `init`'s `next`

**When:** **Unscheduled**, the seat and settings chain, after E327 merges; its code only when the weaker-contexts register is not clear

**Notes:** Filed by the register PR of 2026-11-10. It ends the seat dance a setting change needs today

*Later notes: `notes.d/E331/`, oldest first (`python tools/register.py show E331`).*

### E336

**Work:** Docs and printed commands: an operator who follows what AEW prints, or what the quickstart says, reaches a command that runs as printed. Where `aew opencode --acquire` does the job, the operator is pointed there and not through the seat dance; init's no-configuration `next` and `post_pin_route` say so; every printed `aew manifest adopt` has its `--expect-rev` and `--reason` and a path under `.aew/`, with a test that follows each printed line to its outcome (E251); the quickstart shows all three shells. Init's flagless and partial-flag `next` name what is missing and never print a second `aew init`

**Source:** The operator's question of 2026-11-10 on what still falls to them; the designer's answer of 2026-11-10 on `init`'s `next`; E251

**When:** **Unscheduled**, the first of the seat and settings chain (E336, E330, E331, then E164)

**Notes:** Filed by the register PR of 2026-11-10. It absorbs E251

*Later notes: `notes.d/E336/`, oldest first (`python tools/register.py show E336`).*

### E338

**Work:** With the operator's answers on the G3-held steps: reopen's excuse also covers its two unserved reads (attention and attachments), printed; the plan's sha and the publish candidate join the ledger, checked by this verdict alone; `pin_reentries` and `windows_console_challenges` are counted and shown, not gating; the rest of V2 joins after E330, and V4 after `aew policy route` (E164); and the raise's G3 binding is recognised in the oracle on the designer's three conditions, with E228, before a host qualification. The separate alpha verdict, the `held_by` G3 excuse with every hold printed, `oracle_key`, the operator's thresholds gating and V1 read fresh with steering off landed in #426

**Source:** The operator's decisions of 2026-11-10 on the vertical's re-measure: "yes send it, the counter split is fine"; the operator's answers of 2026-11-10 on the alpha's G3-held steps (design workspace record `2026-11-11-operator-alpha-g3-steps.md`): "yup i dont see any issues with these"

**When:** **Unscheduled**, the first of the lane and small guards chain (E338 to E340); the separate verdict merged as #426 (2026-11-10)

**Notes:** Filed by the register PR of 2026-11-10. It changes no gate of the strict lane, no PIN budget and no sealed file

*Later notes: `notes.d/E338/`, oldest first (`python tools/register.py show E338`).*

### E339

**Work:** `waive` checks that the gate is one of the unit's gates, and checks the unit's state (`waive` in `src/aew/engine/evidence_ops.py`), keeping inherited gates that cannot be waived as they are

**Source:** The designer's decision of 2026-11-10 replacing the project-wide revision check (design workspace `ab975c1`), part 1, rows noticed for the Lead

**When:** **Unscheduled**, the lane and small guards chain, after E327 or coordinated with it

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E339/`, oldest first (`python tools/register.py show E339`).*

### E340

**Work:** Policy consistency requires a higher risk class's paths to contain a lower one's (`PATH_TABLES` in `src/aew/policy/consistency.py`)

**Source:** The designer's decision of 2026-11-10 replacing the project-wide revision check (design workspace `ab975c1`), part 1, rows noticed for the Lead

**When:** **Unscheduled**, the lane and small guards chain, after E339

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E340/`, oldest first (`python tools/register.py show E340`).*

### E341

**Work:** Windows worker key custody: a relay and an isolation boundary, so a Windows worker can use a stored key with the guarantee a Linux worker has under E337, then native persistence (Credential Manager). Shared by both harnesses: neither claims protected Windows worker custody before it

**Source:** The operator's decision of 2026-11-10 on E337's design: "yes to both, linux now and file the windows row"; the designer's review of the same day

**When:** **Unscheduled**, after E337's Linux PR

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E341/`, oldest first (`python tools/register.py show E341`).*

### E342

**Work:** The operator endpoint's auto-start drops every `PROVIDER_KEY_ENV` name from its environment, not only the ones this session feeds (`endpoint_env` in `src/aew/harness/operator_autostart.py`), so "the endpoint uses none" is true by mechanism and not only in a comment

**Source:** The designer's review of E337's design, 2026-11-10, its ruling on the endpoint's environment

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E342/`, oldest first (`python tools/register.py show E342`).*

### E343

**Work:** A worker's run brief survives compaction. It is the first user message, and OpenCode's summary template leaves out "instructions and setup", so after compaction the worker holds only the summary (598 B in the probe) and the brief is gone unless the model's summary carries it. Pin the brief where compaction keeps it (the system text or instructions), with a test

**Source:** The E231 probe at main `8a3810b6` on OpenCode 2.2.6, 2026-11-10, keyless on the Linux gate environment, its worker leg

**When:** **Unscheduled**; the Lead ranks it high, as worker ability

**Notes:** Filed by the register PR of 2026-11-10. Whether a real model's summary keeps the brief was not measured

*Later notes: `notes.d/E343/`, oldest first (`python tools/register.py show E343`).*

### E344

**Work:** The harness features that reach the Lead unasked: OpenCode's Code Mode text and its `execute` tool (about 6.0 KB) although the `aew-lead` server is projected with `codemode: false`, and `question`, `webfetch` and `websearch` (2.7 KB). Each gets a harness-feature verdict, deny or keep, with its reason, and a denied one leaves the Lead's request

**Source:** The E231 probe at main `8a3810b6` on OpenCode 2.2.6, 2026-11-10, keyless on the Linux gate environment, the Lead's first request by part

**When:** **Unscheduled**; its bytes are E231's budget input

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E344/`, oldest first (`python tools/register.py show E344`).*

### E345

**Work:** `aew work show` in the contained Lead's shell runs the sandbox's own `aew`, which fails with a Python traceback (no `git` there), though `CONTAINED_LOCAL` in `src/aew/harness/lead_broker.py` classes it as a local read. It is refused, naming the typed `work_show`, or relayed

**Source:** The E231 probe at main `8a3810b6` on OpenCode 2.2.6, 2026-11-10, keyless on the Linux gate environment, typed against relayed reads

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E345/`, oldest first (`python tools/register.py show E345`).*

### E346

**Work:** Each Run activation's notifier check reads the operator endpoint's answer, not the Lead broker's environment: the endpoint's `ping` carries its notifier state, which the loop already pings for before each action (BOY-12.d). Main's `notifier_problem` (`src/aew/engine/steering.py`) only checks that `command[0]` of the adopted notifier resolves to an executable file where the check runs. With scheduler PR 3, an endpoint at the desktop with a Lead over ssh would be refused Run with a fix that is already satisfied, and the reverse would pass while every delivery fails

**Source:** The review of scheduler PR 3 (E228's run defaults), 2026-11-10, its finding F3

**When:** **Unscheduled**, after scheduler PR 3 merges

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E346/`, oldest first (`python tools/register.py show E346`).*

### E347

**Work:** The desktop notifier's event reader validates the notify-event schema (`notify-event.schema.json`), or its docstring says it trusts its caller. The endpoint always sends a validated payload, so nothing changes today

**Source:** The review of scheduler PR 3 (E228's run defaults), 2026-11-10, its nit N2

**When:** **Unscheduled**, after scheduler PR 3 merges, in the small-fixes lane

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E347/`, oldest first (`python tools/register.py show E347`).*

### E348

**Work:** On Windows, the desktop notifier runs `powershell.exe` and `aew` by the paths `shutil.which` resolves, not by bare names. Hardening

**Source:** The Lead's reading of scheduler PR 3, 2026-11-10

**When:** **Unscheduled**, after scheduler PR 3 merges, in the small-fixes lane

**Notes:** Filed by the register PR of 2026-11-10

*Later notes: `notes.d/E348/`, oldest first (`python tools/register.py show E348`).*

### E349

**Work:** E7d's custodian half, custody's and not steering's: the operator endpoint's watcher makes its own commit that ends a lost custodian, and records `custodian_lost[worker]`. Today a lost custodian is ended only at another caller's commit (`src/aew/engine/queue_ops.py`), and the watcher never commits. E7d's three PIC events lapsed with E6b

**Source:** The designer's ruling of 2026-11-11 on SYS-04's held items (`designer-decisions-2026-11-11-sys04-held-items.md`), part 3; the operator's "yes to 2" of 2026-11-10

**When:** **Unscheduled**, a small row, after E6a and E7a, which are built

**Notes:** Filed by the register PR of 2026-11-11

*Later notes: `notes.d/E349/`, oldest first (`python tools/register.py show E349`).*

### E350

**Work:** Decision owners against Lead reachability: `integrate publish`, `verify ingest` (PUBLISH's verifier variants), `verify classify` and `work reconcile` are in `LEAD_REACHABLE` (`src/aew/harness/lead_broker.py`) while E335's owner table makes them the operator's; for publish that is W09's G3 approval, not yet built. With it, the broker's own placements of `lead release` and `lead handoff cancel` are checked against L14 and L13. E335's test names the four as known gaps, citing this row

**Source:** The designer's ruling of 2026-11-11 on E334 and E335 (`designer-decisions-2026-11-11-e334-e335.md`), part 2's gaps

**When:** **Unscheduled**, after E335

**Notes:** Filed by the register PR of 2026-11-11

*Later notes: `notes.d/E350/`, oldest first (`python tools/register.py show E350`).*

### E352

**Work:** One name for the publish judgment: the tool's is `publish_candidate` (`src/aew/surface/contract.py`) and the primitive's is `publish_decision` (`src/aew/engine/primitives.py`)

**Source:** The designer's ruling of 2026-11-11 on E334 and E335 (`designer-decisions-2026-11-11-e334-e335.md`), its small-fixes row

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the register PR of 2026-11-11

*Later notes: `notes.d/E352/`, oldest first (`python tools/register.py show E352`).*

### E353

**Work:** The Windows Restart Manager holders scan in `tests/helpers/proctree.py`, run only by autopsy and the session deadline, makes about 0.09% of concurrent reads of the scanned files fail with Errno 13. Scan only after the session's processes have gone, or say why not

**Source:** Found while fixing the recurring CI timing races (#451), 2026-11-11

**When:** **Unscheduled**, in the small-fixes lane (test tooling)

**Notes:** Filed by the register PR of 2026-11-11

*Later notes: `notes.d/E353/`, oldest first (`python tools/register.py show E353`).*

### E355

**Work:** Which usage pot a worker draws from, PR 2, the worker route for a plan login and the selector: the execution policy gains `credentials: {<provider>: api_key | plan_login}`, which a profile's `credential` overrides, `api_key` when absent, classed `legality_affecting`; a `plan_login` worker reuses the Lead's read-only, per-request route, on the Linux relay route only, with its provider's key variable unused and no fallback to a key. The same PR revises the three E337 texts that become false: `worker_key_issue`'s "which workers never use" (`src/aew/harness/containment/netns.py`), ADR-0009's "workers use the named export" and `login.py`'s "OAuth is never used by workers"

**Source:** The operator's grant of 2026-11-11: "i wanted teh ability to choose which usage pot is being used"; the designer's ruling of the same day on the usage pot (revision 2, `RULING-usage-pot.md`), parts 1 and 2

**When:** **Unscheduled** as a row: PR 1 (E354) merged as #453 and this PR 2 as #468, with the offline qualification tool's fixes as #471 (the operator, 2026-11-11: "yup i think i have a chain that can do it and get it merged before expect rev is done so why not"). What is left is the keyless qualification the operator is asked for, which records the pinned version in `capabilities.PLAN_LOGIN_QUALIFIED_VERSIONS`; until then `plan_login` is refused at adoption

**Notes:** Filed by the register PR of 2026-11-11. `aew-reviewer` reviews it: it touches credentials

*Later notes: `notes.d/E355/`, oldest first (`python tools/register.py show E355`).*

### E356

**Work:** Retire the STG-02 producer (`src/aew/stg02/`: its server, reads, commands, ledger and fixture worlds) when I-6's real O-01 route lands, and move the G3 client's tests to the real route. Until then it stays the conformance slice and the G3 client's local O-01 target in tests, and is never extended. The vendored adopted contract files (`aew.stg02.adopted`, `aew.stg02.wire`) stay, under SYS-03

**Source:** The operator, 2026-11-11: "yes we DO needc to do teh api and command update so teh dashboard and aew mainline can get back fully insync and compliant BUT this just seems like something interacting with codfe called a system even when theres nothing to really build with it"

**When:** **Unscheduled**, with I-6 (STG-14), when its O-01 route lands

**Notes:** Filed by the register PR of 2026-11-11, which removes the STG-02 producer's own board entry

*Later notes: `notes.d/E356/`, oldest first (`python tools/register.py show E356`).*

### E357

**Work:** A configured `dependency_rules` entry shows in `aew doctor` as configured and not enforced, with its fix, so no operator is misled; today it shows only in the guardrails check's log. SYS-23 is then done as frozen

**Source:** The operator, 2026-11-11: "yes sys 23 is not in progress in any capacity so freeze it properly"; the build board's loose ends (BOARD v2 §4)

**When:** **Unscheduled**, the last of the near-finish small fixes in the lane and small guards chain, after E243's PR 1, which adds doctor rows

**Notes:** Filed by the register PR of 2026-11-11

*Later notes: `notes.d/E357/`, oldest first (`python tools/register.py show E357`).*

### E358

**Work:** AEW's base tools in contained Windows contexts: `_tool_fields` (`src/aew/harness/containment/layout.py`) binds nothing on win32, so a Windows context gets none of the base bundle. It waits for Windows containment

**Source:** The operator, 2026-11-11: "Yes linux only for now until we get time for windos contaiment"

**When:** **Unscheduled**, after Windows containment

**Notes:** Filed by the register PR of 2026-11-11. SYS-09's finish line is Linux only until it

*Later notes: `notes.d/E358/`, oldest first (`python tools/register.py show E358`).*

### E359

**Work:** Remove the dead verification half of `requires_disposition`: the schema keeps `unrequired_verification_results`, marked deprecated and ignored, since the gates policy is validated strictly; `aew doctor` warns a project that lists it, naming the line to delete; and the engine's readers go (`marks()`'s second element, the claim branch, `CLAIM_GATED`, the `claim` disposition kind, and the "claim" wording in help and docstrings). PIC clause 6's findings half stays

**Source:** AIR-08 (2026-10-11), which dropped D4's verification half; the designer's ruling of 2026-11-11 on SYS-08's D4 (`designer-decisions-2026-11-11-sys08-d4-and-sys19.md`)

**When:** **Unscheduled**, in the small-fixes lane, outside SYS-08's finish line; the operator places it once SYS-08 has finished

**Notes:** Filed by the register PR of 2026-11-11

*Later notes: `notes.d/E359/`, oldest first (`python tools/register.py show E359`).*

### E360

**Work:** Managed custody for a relay client key, opt in per provider: the operator imports an encrypted key once, entering its passphrase at a hidden prompt; AEW validates it against its certificate and keeps an independently protected, versioned copy, so moving, re-encrypting or deleting the source changes nothing until an explicit replace. Status, expiry warnings and staged renewal; import, activate or replace, re-enable and remove are operator-only and activating a version is a G3 action, while disabling needs no consent. A provider that does not opt in keeps today's custody: AEW reads the key from its path at start and never copies it. The protection backend is the host's: a TPM where the host has one, otherwise a host key no sandbox can see, and the doctor says which

**Source:** The operator's relay hardening and credential import handoff v0.1 (2026-11-23) and its Increment 1 map (2026-11-24); the operator, 2026-11-24: managed custody opt in, "with current behavior as a default"; credential operations as G3 actions, "yup making those g3 actions makes sense"

**When:** **Unscheduled**, after the designer's amendment to E123's custody ruling of 2026-11-02 and to I-6 (STG-14) for the credential operations

**Notes:** Filed by the register PR of 2026-11-24. It amends, not replaces, E123''s custody for providers that opt in

*Later notes: `notes.d/E360/`, oldest first (`python tools/register.py show E360`).*

### E363

**Work:** The test suite's duplication down to what is required or beneficial: isolation a test needs (a fresh repository where the test mutates it), parallel shards, and independence that proves something stay; any other expensive setup (a parsed source tree, a rendered document, a loaded schema, a repository a test only reads) is built once per process or per session and shared read-only, through one owner per value. The first instance is #553's `reference_render.context()` (one parse of `src/aew` per process for the reference-family test modules); the owner for the rest is `tests/helpers/shared_setup.py` (`once`). A guard holds the line: no test module keeps more than its stated budget of memory at import, in any session, or after its tests, in a serial one (`tests/helpers/module_heap.py`)

**Source:** The operator, 2026-11-24: "We should get duplication down to only required or beneficial duplication", after #553 (twelve test modules each kept a parse of `src/aew`, 2.4 GB in one serial process) and the local fast lanes' out-of-memory kills

**When:** **Now** (the operator placed it, 2026-11-24)

**Notes:** Filed with the sweep's first pull request, which builds the owner and the guard; its note holds the sweep's table and what remains

*Later notes: `notes.d/E363/`, oldest first (`python tools/register.py show E363`).*

### E364

**Work:** One owner for the untrusted-JSON nesting bound: `util.JSON_MAX_DEPTH` with a linear `json_too_deep(text)`, beside `util.YAML_MAX_DEPTH` (a different fact), from which the Lead MCP server (`surface/mcp.py` `MAX_DEPTH`, #556), the provider relay (`relay.MAX_NESTING`, #551) and the Lead broker derive the bound. The broker's `lead_broker._serve_tool` decodes `lead.tool` `arguments` catching only `ValueError`, so a value nested past the decoder's limit reaches the bridge's catch-all as `BRIDGE_ERROR`, and one between the interpreters' limits is decoded on 3.12+: it gets the same pre-decode bound, answered `INVALID_ARGUMENTS`, with a test. The other untrusted-JSON readers that rely on the decoder's `RecursionError` are listed in #556's hand-off and are checked against the owner in the same pull request

**Source:** #556's review, F2 and F3, and its quick check, F4 (2026-11-25); the F15.1 note `2026-11-24-fix-mcp-parse-depth.md`

**When:** **Unscheduled**, after #551 and #556, both merged; the operator places it

**Notes:** Filed by #556

*Later notes: `notes.d/E364/`, oldest first (`python tools/register.py show E364`).*

### E365

**Work:** The systems generator's later work, split from E182 when it closed: derive `serves` from each system's `serves_claims` and `as_built` against the requirements trace, and compute lanes from `touches` and `depends_on` (per slice, once each slice carries its own `touches` and `after`, as the board's format owes)

**Source:** E182's **Later** clause; the build board's format draft of 2026-11-06 (`FORMAT.md`, draft 3); the operator's decision of 2026-11-25 on the Lead's finish plan ("yes to the recommendations"), which drops it from SYS-48's finish line

**When:** **Unscheduled**, once the requirements trace is in the repository

**Notes:** Filed by the Lead. SYS-48 owns it, outside its finish line

*Later notes: `notes.d/E365/`, oldest first (`python tools/register.py show E365`).*

### E367

**Work:** The Lead's system text and tool list, rewritten so every line is true and needed. The false lines: "A shell mutation still needs `--expect-rev`" (`harness/opencode/projection.py:454`); approval channels "as the guide says" (`:463`), which the guide never states; Lead "handoff … refused" (`:486`), though `handoff cancel` is allowed; and `message_send`'s `when: turn-end`, which is always refused. The rewrite saves about 4.4 KB per request and needs no ruling. The typed `status` and `resume` results get a compact payload, about 3.9 KB less per status call. A Lead-text truth test checks each claim the text makes against the parser, `lead_broker` and the enums. For the designer: four schema changes worth about 3.1 KB, and whether the MCP server's instructions count in the Lead's pool. Related: E162 (the Lead text fixes, frozen on SYS-51), which this row does not absorb: it corrects and shortens the lines the Lead is told today, and E162's additions stay E162's, whose unfreezing is the operator's

**Source:** The operator, 2026-11-25, with the always-sent context audit reports of that day: the audit of the Lead's system text, guide and tool list

**When:** **Now**, after the Lead guide's core plus pointers (E231's next part, on branch `feat/e231-guide-core-pointers`); second in the always-sent context work (the operator's order of 2026-11-25)

**Notes:** Filed by the always-sent audit register PR. The four schema changes and the MCP instructions' place in the pool are the designer's (decisions-due). The cap is an anti-bloat guard, raised by measured amounts (E231's notes)

*Later notes: `notes.d/E367/`, oldest first (`python tools/register.py show E367`).*

### E368

**Work:** Worker packs as a core plus pointers. The false lines: the verifier is told to run tests with its shell; the system text says "The first message is your AEW launch contract" (`harness/opencode/projection.py:256`); the skills' texts contradict each other. Also: text duplicated across the system text, the pack and the skills; the map sent twice; no size budget in production; no pointer to re-read after compaction (`aew context show <INV> --section`, limited to the worker's own invocation). The audit estimates about 36 to 42% less per run. Pack-truth extensions: scope fit, restated values, the wrong mechanism, the consistency of all three texts with every switch on, a size budget, and references that resolve. Related: E150 (turn endings), E198 (the inputs no pack delivers), E224 (pack prose has a budget) and E134 (a pack golden per role)

**Source:** The operator, 2026-11-25, with the always-sent context audit reports of that day: the audit of the worker packs

**When:** **Now**, after E367; third in the always-sent context work (the operator's order of 2026-11-25)

**Notes:** Filed by the always-sent audit register PR

*Later notes: `notes.d/E368/`, oldest first (`python tools/register.py show E368`).*

### E369

**Work:** The always-sent context audit, recurring: the Lead's system text, guide and tool list and every worker pack, checked for truth, necessity, clarity, duplication, size and result bloat, with run records mined for refusals, rejected submissions, repeated lookups and turns that end in a question. Each audit re-renders the full card × scope × switch matrix, with byte diffs against the last one. A failure is the operator's: "a failure is recognized if the lead when after we strip it down now fails to use typed tools correctly, is using help all the time for shell commands, etc". Its cadence: before each release, and when a set number of features has touched always-sent text

**Source:** The operator, 2026-11-25, with the always-sent context audit reports of that day: "these are probably some of the highest value roi items to get perfect we have"; "I'll set it up as a scheduled audit"

**When:** **Now**, a standing item: the operator schedules it from their own environment

**Notes:** Filed by the always-sent audit register PR. Its findings become rows; E366 to E368 are the first audit's

*Later notes: `notes.d/E369/`, oldest first (`python tools/register.py show E369`).*

### E370

**Work:** The Ticket commit's long-pathspec branch (`src/aew/workspace/integration.py`) gets a planted case that fails when the branch is removed: `tests/integration/test_check_caches.py`'s 300-path fixture reaches it, but 300 paths (about 16.5k characters) still fit Windows' 32,767-character command line, so removing the branch still passes there. Plant enough paths to pass that capacity (about 700), or assert the branch was taken (`git status` ran with `--untracked-files=no`)

**Source:** The quick check of #463 (E334), its F2 (a), 2026-11-12: the nit it left; carried here when E334 closed (the register reconcile of 2026-11-26)

**When:** **Unscheduled**, any idle slot. Test only

**Notes:** Filed by the register reconcile of 2026-11-26

*Later notes: `notes.d/E370/`, oldest first (`python tools/register.py show E370`).*

### E371

**Work:** `OUTSIDE_REGISTRY` in `tests/unit/test_discovery_registry.py`, the dispatch blocker codes kept outside the refusal registry (`FILES_CONFLICT` and `PROTECTED_CONDITION_OVERLAP` among them), is pinned by hand. Derive it from `aew.engine.reasons.REASONS`, the blocker codes no error class writes, and say in the pull request which codes' standing that changes

**Source:** The review of #350 (E151), its n2, recorded on E151's note of 2026-11-06; carried here when E151 closed (the register reconcile of 2026-11-26)

**When:** **Unscheduled**, any idle slot

**Notes:** Filed by the register reconcile of 2026-11-26

*Later notes: `notes.d/E371/`, oldest first (`python tools/register.py show E371`).*

### E372

**Work:** Pin the provider request surfaces that the relay's body scope rests on: fixtures of each provider's request types (OpenAI's Responses and Chat Completions, Anthropic's Messages, Google's generateContent), with a test that every field and place in them that names a stored object, a file by reference or a tool the client does not run is held by `relay.BODY_FIELDS` or judged not to need it, so a provider's new field is seen when its pinned surface moves. With it, the residual body-field shapes #551's merge comment left on E361: each place in those types that can carry a held field and that a route's walk (`relay._ROUTES`) does not yet descend into gets a refused case in the relay's tests, or a stated reason it needs none

**Source:** The review of #551 (E361), its m7, recorded on E361's note `2026-11-24-relay-body-scope-request-surfaces.md`; and the residual body-field shapes that #551's merge comment lists as tracked on E361, which no note there carried; both carried here when E361 closed (the register reconcile of 2026-11-26)

**When:** **Unscheduled**; the operator places it

**Notes:** Filed by the register reconcile of 2026-11-26. Which fields each provider exposes comes from its pinned API surface, not from today's online documentation

*Later notes: `notes.d/E372/`, oldest first (`python tools/register.py show E372`).*

### E395

**Work:** A frontend-focused specialised role card, which carries the `frontend-design` skill. The operator: "It'll also align with the mcp servers and utilities we were planning on jnckuding anyway." Until it exists `frontend-design` stays an unserved candidate, since no built-in card fits it. The card's archetype, its capabilities and what it requests or offers are the designer's to shape

**Source:** The operator, 2026-11-26, on E136's remaining skills: "for 3 we should just track making a front-end focused specialized role card. It'll also align with the mcp servers and utilities we were planning on jnckuding anyway."

**When:** **Unscheduled.** After the designer shapes the card; E136 leaves `frontend-design` to this row

**Notes:** Filed by E136's fourth batch

*Later notes: `notes.d/E395/`, oldest first (`python tools/register.py show E395`).*

### E394

**Work:** A second `ProcessTree.spawn()` on POSIX fails with `PermissionError`: the first member is started in a new session (`start_new_session`), so its group is in another session, and `setpgid` cannot move a later child of the supervisor into it (`_spawn` in `src/aew/harness/procs.py`). It fails closed, since nothing starts and nothing leaves the tree, and no caller in `src` spawns twice in one tree today. Either make a later member join the group, or have the tree say it holds one command

**Source:** Found by the builder of #608 while testing E247, 2026-11-26; its review's M2 asks for the row

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Reproduced at #608's head: a tree with a sleeping member, then a second `spawn`

*Later notes: `notes.d/E394/`, oldest first (`python tools/register.py show E394`).*

### E400

**Work:** Continuing a stage whose killed run has ended with evidence is refused at its launch: after a forced kill mid-stage, the Lead's `resolve` (choice `continue`, the RESOLVE_STAGE decision filled in) of the stage left unfinished commits its rebind and stops at `dispatch.launch` with `HARNESS_LAUNCH_FAILED` ("step 2 recorded R-INV-0001-1, and its run ended (ended_with_evidence)"), counted as a refusal. What a stage whose run has already ended with its evidence should offer instead (for example taking that run's evidence) is not settled here

**Source:** The review of #630 (E388), its m1: V2-forced-mid-stage on #630's branch keeps one refusal, this one (ledger seq 26; on `main` the shell `aew stage continue` met it, seq 31). Neither C7 (E376) nor C16 (E386) covers it, and E374 is the steering loop's running stage, while this case runs with steering off

**When:** **Unscheduled**; the operator places it. Cited from C5 on the V-01 burn-down

**Notes:** Filed by #630. Reproduced by `pytest -p no:xdist --lane vertical tests/acceptance/test_vertical_path.py -k forced_kill_mid_stage` on #630's first commit, `282fa456` (the run was of its working tree, whose `src` and vertical helpers that commit holds unchanged), and the same by the full review's rerun at `2f09ed80`: refusals 1, help_calls 1, shell_aew_calls 2

*Later notes: `notes.d/E400/`, oldest first (`python tools/register.py show E400`).*

### E373

**Work:** An empty project offers the action for the operator's request: the project's projection offers `ticket_draft` as an AVAILABLE action on a project with no open Ticket, naming the inputs its call needs (title, scope, goal, plan), so a Lead asked for a fix starts from an offered action, not a guessed one. Today `_control_part` returns the project's part before any action (`src/aew/surface/projection.py:122`) and `_stage_actions` returns nothing for a non-Ticket (`:341-342`), so `ticket_draft`, a built stage (`src/aew/surface/availability.py:173`), is never projected. With it, the scripted Lead fills those inputs from its own draft (`tests/helpers/vertical/lead.py`, `judged`)

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C3), from the vertical's re-measure of 2026-11-26 at `3640b585`: `guessed_commands` in every case with a Lead; V01-01 step 4 (W15)

**When:** **V-01**, the strict track of the burn-down; it waits for the designer's answer to the plan's Q4 (whether the interim offer is `ticket_draft` or step 4 waits for `CREATE_PROPOSED_WORK`). It waits on no other row: E388, which #597 files, covers the choice and rationale of the `resolve` decisions, not an action's inputs, so naming `ticket_draft`'s inputs is this row's own

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E373/`, oldest first (`python tools/register.py show E373`).*

### E374

**Work:** RESOLVE_STAGE is offered only for a stage the Lead must resolve: a stage intent the steering loop is running (`auto_run`, the loop active, its next step pending) is not a RESOLVE_STAGE decision. Today `_stage_decisions` lists every unfinished stage intent, the loop's own included (`src/aew/surface/projection.py:233-243`). What an offered RESOLVE_STAGE carries (the `choice` and `rationale` that `resolve` requires, `src/aew/surface/contract.py:285-295`) is not this row's: it is E388's, the row #597 files for the `resolve` decisions' judgment inputs

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C5), from the vertical's re-measure of 2026-11-26 at `3640b585`: `resolve` refused `INVALID_ARGUMENTS` in each steering-on case and in V2's forced case, each time for a stage the loop was running or had left unfinished

**When:** **V-01**, the strict track of the burn-down, after E335 (the owner decides who fills the inputs); whether the loop's running stage is offered at all waits for the designer's answer to the plan's Q9

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26. Narrowed at its review (m2) to the loop's running stage: the arguments of an offered RESOLVE_STAGE are E388's (#597). Owed at the merge: whichever of #597 and #601 merges second adds `E388` to C5's Rows cell in `docs/implementation/v01-burn-down.md`, which nothing checks

*Later notes: `notes.d/E374/`, oldest first (`python tools/register.py show E374`).*

### E378

**Work:** A queue entry AWAITING_DISPOSITION for a conflict is a projected decision (requeue, back to RUNNING, or REPLAN_REQUIRED), with its owner and a typed route, and `ticket_prepare` is not AVAILABLE while the entry awaits disposition. Today `_ticket_actions` emits no decision there (`src/aew/surface/projection.py:246-299`), the only guidance is a hint to `aew integrate requeue` (`src/aew/engine/resume_ops.py:471-476`), and after each requeue `ticket_prepare` is projected AVAILABLE and refused `ILLEGAL_TRANSITION`. The scripted Lead's gap key includes the revision (`tests/helpers/vertical/lead.py:510-525`), so it loops on that hint until its step budget ends: this row also gives it a loop breaker

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C9), from the vertical's re-measure of 2026-11-26 at `3640b585`: V1 semantic-conflict held its hard limit (E333), then looped on the requeue hint

**When:** **V-01**, the strict track of the burn-down, after E335; it waits for the designer's answer to the plan's Q2

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E378/`, oldest first (`python tools/register.py show E378`).*

### E379

**Work:** A compatible rebuild of the same change needs a fresh publish approval, and the vertical expects it: the rebuilt candidate on a moved head is re-verified (new evidence, as "reuse work product, not proof" requires), and its publish is approved again, since an approval binds the exact package (I4-05, AOI-07.c, unchanged). Today the PUBLISH decision binds the validated candidate (`src/aew/surface/projection.py:270-289`) and the rebuilt one raises a new PUBLISH, which the ruling keeps. The work is the amendment of `vertical-uat.md` §4, the operator's own threshold, so that V1 compatible-move expects the second publish PIN within its budget rather than counting it as a breach. Done when V1 compatible-move reads that way

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C10), from the vertical's re-measure of 2026-11-26 at `3640b585`; `vertical-uat.md` §4, the compatible counterpart of the semantic conflict; the operator's answer of 2026-11-30 to the plan's Q3 (design workspace record `2026-11-30-operator-fresh-publish-pin-and-batched-publishing.md`, `4f6ac51`), option (a): "a, keep the fresh PIN for now. on teh condition that this is on a push/publish and not every ticket or commit"

**When:** **V-01**, the strict track of the burn-down; Q3 answered by the operator on 2026-11-30

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E379/`, oldest first (`python tools/register.py show E379`).*

### E380

**Work:** A gate refusal for a check that changes a tracked file is a projected decision, naming the path (E332 names it in the refusal), so the Lead is not left at RUNNING with nothing offered (`src/aew/surface/projection.py:334-372`, BLOCKED with no decision). With it, the vertical driver stops appending `--expect-rev` to a hinted read command (`tests/helpers/vertical/hints.py:79` appends it to every one), whose refusal it counts today

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C11), from the vertical's re-measure of 2026-11-26 at `3640b585`: V1 evidence-mismatch held its hard limit, then stuck at RUNNING

**When:** **V-01**, the strict track of the burn-down, after E335; which decision is offered, and whose, waits for the designer's answer to the plan's Q6

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E380/`, oldest first (`python tools/register.py show E380`).*

### E381

**Work:** `ATTACH_LEAD` on the O-01 wire: V01-01 step 3 (`open`, L01 and L02), admitted by the carrier and reaching its owner with the confirmer's PIN, so the oracle derives the step as landed and its G3 fallback stops (`tests/helpers/vertical/oracle.py`, `STEPS`). Today the vendored O-01 registry carries it registry-only and the carrier admits one origin (`oracle.py:196-210`). STG-03's closure left it "proposed, with no row"; F31 holds the owner-side attachment state behind it, not the command

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`: the open fallback in every failing case but G3-213

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E381/`, oldest first (`python tools/register.py show E381`).*

### E382

**Work:** `REATTACH_LEAD` on the O-01 wire: V01-01 step 10 (`reopen`, L03), so that with its reads the oracle derives the step as landed and V2's G3 reopen fallback stops. Today `REATTACH_LEAD` is registry-only. The step's reads are other rows': attention and attachments (U01, L07) are E181's, and waiting and continuation state (U01, catalog C18), which only STG-02 serves today, are E393's. STG-03's closure left it "proposed, with no row"

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`: the reopen fallback in every V2 case

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E382/`, oldest first (`python tools/register.py show E382`).*

### E383

**Work:** `APPROVE_INTEGRATION` on the O-01 wire: V01-01 step 7 (`publish`, W09 and catalog C10), held by G3, I4-06 and I4-B7, so the operator's publish is a confirmed approval and the oracle derives the step as landed. Today it is not in the vendored O-01 registry, and no row held it

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`: the publish fallback in every case that reaches a publish

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E383/`, oldest first (`python tools/register.py show E383`).*

### E390

**Work:** `DECIDE_WORK_PROPOSAL` on the O-01 wire: V01-01 step 5 (`plan`, W02; WIS the owner, G3-protected), so the operator's plan approval is a confirmed decision and the oracle derives the step as landed. Today it is not in the vendored O-01 registry, and the act is `plan accept` (`src/aew/cli/work_commands.py:367`). Its owner, WIS, is outside the pinned G3 wire's owner enum (`g3/aew_g3/g3-wire.schema.json`, `ConsumeRequest.owner`), so it cannot be consumed without a G3 wire change. E351 is the plan's decision kind in the projection, not this wire action

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`, and the wire sizing of 2026-11-26 at `eece01e5` (its §2 and §3), which names V-01's actions and reads

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26. It says what is owed; the designer's session decides the shape

*Later notes: `notes.d/E390/`, oldest first (`python tools/register.py show E390`).*

### E391

**Work:** `CREATE_PROPOSED_WORK` on the O-01 wire: V01-01 step 4 (`ask`, W15; WIS the owner, the successor-generation origin), so the Lead's draft of the operator's request goes through the wire and the oracle derives the step as landed. Today it is not in the vendored O-01 registry, the carrier admits no successor origin (`tests/helpers/vertical/oracle.py:196-210`), and the act is `work create` or the typed `ticket_draft`. E373 is the interim offer on the typed surface, not this wire action

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`, and the wire sizing of 2026-11-26 at `eece01e5` (its §2 and §3), which names V-01's actions and reads

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26. It says what is owed; the designer's session decides the shape

*Later notes: `notes.d/E391/`, oldest first (`python tools/register.py show E391`).*

### E392

**Work:** `DELEGATE_NEW_WORKER` on the O-01 wire: V01-01 step 6 (`work`, W10; ADC the owner, the successor-generation origin, a grant naming the Lead generation), so the oracle derives the step as landed. Today it is not in the vendored O-01 registry, and the act is `work assign` and `invoke create`. The step's other part, `CONTINUE_ELIGIBLE_WORK` (catalog C17), already reaches an owner, the STG-02 carrier's fixture HEB; its production owner goes with E356

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`, and the wire sizing of 2026-11-26 at `eece01e5` (its §2 and §3), which names V-01's actions and reads

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26. It says what is owed; the designer's session decides the shape

*Later notes: `notes.d/E392/`, oldest first (`python tools/register.py show E392`).*

### E393

**Work:** The four D-01 0.3.4 reads E181 does not list get a production producer: `/v1/read/waiting`, `/v1/read/continuation-state/{work_id}`, `/v1/read/runs/{execution_id}` and `/v1/read/owner-operations`. Today only the STG-02 slice producer serves them (`src/aew/stg02/server.py:220-240`), with unqualified stamps (under SYS-29), and E356 retires it. Two are on V01-01 step 10 (`reopen`: U01's waiting, catalog C18's continuation state), and the vertical's oracle already derives those two as served, by the slice producer, so this row changes no step's state today: it is owed so that they stay served once E356 retires that producer. Each read is qualified before it is claimed, as E181's are (W1 to W5). The designer's session decides the producer's shape

**Source:** The V-01 burn-down plan (`docs/implementation/v01-burn-down.md`, C12), from the vertical's re-measure of 2026-11-26 at `3640b585`, and the wire sizing of 2026-11-26 at `eece01e5` (its §2 and §3), which names V-01's actions and reads

**When:** **V-01**, the wire track of the burn-down (SYS-46): after the personal alpha, aligned with STG-14 (the operator's answer to the plan's Q7, 2026-11-26: "this seems after alpha when we align the wires")

**Notes:** Filed by the V-01 burn-down PR of 2026-11-26

*Later notes: `notes.d/E393/`, oldest first (`python tools/register.py show E393`).*

### E399

**Work:** An evidence record whose body holds a lone carriage return (one not followed by a line feed) is accepted at `submit`, and then its seal fails on every read. Later `evidence ingest` and `work accept` on that unit are refused too, also for a clean second record, until the file is removed by hand. The place to fix is the shared seal read, `knowledge.evidence.read`: it reads the file with universal newlines, so the carriage return comes back as a line feed and the text no longer matches the seal made at `submit`. Either the read keeps the bytes it sealed, or `submit` refuses or normalises such a body; a carriage return and line feed pair is unaffected. With a test that submits such a body and then ingests and accepts on the same unit

**Source:** Found while building E170's CLI half (#623); the later refusals were found and confirmed by its review (m6), which asked for this row

**When:** **Unscheduled**; the operator places it

**Notes:** Filed by #623, which does not fix it: the seal read is shared. That pull request's carriage-return test goes through a work unit's body, which is read as bytes

*Later notes: `notes.d/E399/`, oldest first (`python tools/register.py show E399`).*

### E401

**Work:** Bound recorded text in the pack sections that E198's quoting pass left unbounded or as they were, as #614 does for recovery items: an open finding's summary and location (quoted and whole since that pass; the implementer's, reviewer's and verifier's packs, where the section is mandatory and a bound needs a way to the whole finding first), and quote and bound a work unit's title in the requirement, hierarchy, request and child-work sections. The documents those sections print whole as Markdown by design (a requirement's body and acceptance criteria, an ancestor's, the accepted plan) are decided in the same pass: fenced as the record under review is, or left as they are with the reason. Done when `tests/unit/test_pack_truth.py`'s recorded-text guard plants in each of them, bounded

**Source:** E198's quoting pass (`fix/pack-recorded-text-quoting`, #639), which checked these sections and left them

**When:** **Unscheduled**, any idle slot; compatible with E368's rewrite, which may move these sections

**Notes:** Filed by the E198 quoting pass

*Later notes: `notes.d/E401/`, oldest first (`python tools/register.py show E401`).*

### E402

**Work:** The discovery layer's O-WORDS enforcement, separated from E188: O-WORDS fires on every refusal without the refusal schema (`cause`, `remedy`, `owner`), and no product refusal carries it, so no finding can be cleared by changing a refusal's text. Until it is switched on it stays in shadow, reporting and failing nothing. Done when the product's refusals carry the schema (DX3, part of F47.6), the designer and the operator have settled how O-WORDS is enforced, and O-WORDS reports no key that is new against the allow-list

**Source:** The operator's decision of 2026-11-28 on E188's triage: "So for now get ids in and words stays report onky until i can talk with the designer. Track words seperatly and finish ids", and "Yup this is a designer and inissue for after jat."

**When:** **Unscheduled**, blocked on DX3 (the refusal schema, under F47.6) and on the operator's discussion with the designer after the UAT, read as the personal alpha's gate run (§1; E117's first real-model receipt)

**Notes:** Filed by the register PR of 2026-11-28. SYS-12 (the discovery layer, D2)

*Later notes: `notes.d/E402/`, oldest first (`python tools/register.py show E402`).*

### E403

**Work:** Approvals that need security are authorized by G3, not by ceremony (design): decide which approvals move to G3 codes and which need no binding the operator types. A design consideration, not a ruling: the digest and revision binding (`plan accept` and `work accept` with `--revision` and `--approval-digest`, `integrate publish --candidate`) still detects approving a revision other than the one read, which is staleness and not authority; AEW could fill that binding itself rather than make it the operator's step. Done when the designer's decision on which approvals take G3 and what becomes of the bindings is recorded

**Source:** The operator's decision of 2026-11-28 on E188's triage, answering S6 (the operator's "r2" is the second question put to them, S6, not the triage's rule-precision R2): "For r2 funny enough thats exactly what i didnt like about the above. I dont see that as security that looks like ceremony. Like shown candidate hash can literally just be competed by the lead and they can approve it themselves. Real security isng3 approval otherwise this is obfuscation and ceremony and not security.  For now their fine. But eventually things that need security should probably just all be switched to g3 codes l, informal lead asked me for approval or just do it."

**When:** **Unscheduled**, after the UAT, read as the personal alpha's gate run (§1; E117's first real-model receipt); the designer designs it before anything is built

**Notes:** Filed by the register PR of 2026-11-28. Until then the bindings stay, and E188 lists their placeholders as residuals

*Later notes: `notes.d/E403/`, oldest first (`python tools/register.py show E403`).*

### E404

**Work:** UX, stretch: where AEW knows every step of a lookup chain the operator would otherwise follow by hand (run x, read a value, plug it into y, then z, to get an output), and no step has a side effect, AEW collapses the chain and gives the output, or the whole command with the value filled in. Done when the operator's known chains of that shape are collapsed

**Source:** The operator, 2026-11-28: "Only additionall stretch ux item is dome ask me to.do step x -> y -> z -> output if aew knows each step and to get that ojtput I have to follow that path and it doesn't do any side effects. For example that is fixed now but tucked before. I had to do lead show to get the expected rev just to plug that value into another shell command."

**When:** **Unscheduled**, a stretch item after the UAT, read as the personal alpha's gate run (§1; E117's first real-model receipt)

**Notes:** Filed by the register PR of 2026-11-28. The example the operator gives, the expected revision, went with E329

*Later notes: `notes.d/E404/`, oldest first (`python tools/register.py show E404`).*

### E405

**Work:** An operator-only unsafe mode for weaker contexts: a way for the operator to let a context with less than full containment run tests or code, which is refused by default. The operator named three ways to switch it on: an unsafe toggle, a G3 PIN, or a typed-back code. Whichever the designer picks, it is on the operator's out-of-band channel, never a flag or a reason string a model can produce. Its first user is E168's ref review, whose checks on an uncontained host are refused (`ref_check_uncontained`). Open questions for the designer, not the operator's words: whether the mode is time-boxed or per run, and whether each use is recorded in the register of weaker contexts (SYS-37). Done when the designer's shape is built and a ref review's check runs uncontained only under it

**Source:** The operator's ruling of 2026-11-27 on E168's Q1: "Im happy with following weaker context not allowed by default to run tests or code. Id like if we have time to add the unsafe toggle or a g3 pin or typed back code for unsafe mode for things like this."

**When:** **Unscheduled**, once the operator lifts the feature freeze (§1); the designer shapes it before anything is built

**Notes:** Filed by the register PR of 2026-11-28, as E168's note of 2026-11-27 asked

*Later notes: `notes.d/E405/`, oldest first (`python tools/register.py show E405`).*

### E406

**Work:** Batched publishing: finished Tickets' packages are published together under one `APPROVE_INTEGRATION` consent. The confirmer lists every Ticket and its diff, and one PIN publishes the batch. Its design decides what forms a batch (operator-triggered, or a Story boundary), how a rebuild of one member affects the batch, and what the consent binds. Done when the designer's design is recorded and built, and one PIN publishes several Tickets' packages

**Source:** The operator's decision of 2026-11-30 on the V-01 burn-down's Q3 (design workspace record `2026-11-30-operator-fresh-publish-pin-and-batched-publishing.md`, `4f6ac51`), item 3: "2, batched publishing with one PIN."

**When:** **Unscheduled**, after V-01, which publishes one Ticket per case and is unchanged by it; the designer designs it before anything is built

**Notes:** Filed by the register PR of 2026-11-30. The record names batching the main lever against the operator's concern about approval fatigue (E381's note of 2026-11-30)

*Later notes: `notes.d/E406/`, oldest first (`python tools/register.py show E406`).*

### E408

**Work:** Tell the Lead on Windows what its route lacks. The Lead and workers have workdir separation only and run uncontained. The route has no G3 or PIN and posts no wakes, so the Lead waits with `harness_wait`. Share the text owner with doctor's Windows line (`doctor.WINDOWS_WHY`) and keep it within E231's context budget. Done when a win32 projection test shows the text and Linux's projection is unchanged.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); `docs/guides/lead-guide.md` does not mention Windows.

**When:** **Unscheduled**, with the Lead's projected text on feature/post-uat

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E408/`, oldest first (`python tools/register.py show E408`).*

### E409

**Work:** Make the Windows guidance match doctor's UNQUALIFIED line. The OpenCode guide says "Windows is where real runs are tested", which contradicts doctor. The quickstart needs the UNQUALIFIED warning and `.venv\Scripts\Activate.ps1`. Describe G3 and the PIN as Linux-only. Done when each guide says what doctor says.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); `docs/guides/opencode.md`, `docs/guides/quickstart.md` and `src/aew/doctor.py`.

**When:** **Unscheduled**, docs (allowed under the feature freeze)

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E409/`, oldest first (`python tools/register.py show E409`).*

### E410

**Work:** Check the Windows OpenCode process daemon introduced at 2.3.0 using the pinned binary. Prove a Lead shell inherits `AEW_LEAD_BROKER` and reaches the broker, belongs to the Lead's kill-on-close job, and leaves nothing running after the Lead exits. Record what `procs.process_chain` shows on operator prompts and explain a missing pinned Desktop CLI folder. On windows-latest, exercise the tool with a fake harness and plant a child outside the job, one missing the broker variable and a survivor. The real run requires operator approval, an isolated harness config with no operator providers, and E213's Windows route closure. Doctor keeps UNQUALIFIED. Done when the tool catches all three plants and the real run writes its own verdict.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); the OpenCode 2.4.5 pin verdicts in PR #691 ("Windows process daemon (2.3.0)"). The pin carries no Windows condition, and the daemon check stays the Lead's follow-up, as recorded in `2026-12-06-operator-e407-no-windows-condition-on-the-pin.md`.

**When:** **Unscheduled**, tool half after the 2.4.5 pin reaches feature/post-uat; real run after E213's Windows route closure

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E410/`, oldest first (`python tools/register.py show E410`).*

### E411

**Work:** Identify each surviving Windows job process by PID and creation time, as Linux does by PID and start ID. Enumerate the job with `JobObjectBasicProcessIdList`. Done when a surviving process is named and its exit can be checked.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); `ProcessTree.survivors` and `run_session_tree` in `src/aew/harness/procs.py` represent Windows survivors as `(0, None)`. `seat.remaining` and `weaker_register.blockers` keep only a count.

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E411/`, oldest first (`python tools/register.py show E411`).*

### E412

**Work:** Cover hard-kill and out-of-memory failure-evidence proof on Windows. Done when each kind has hosted Windows proof or a record explains why it cannot apply.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); the `.github/workflows/evidence-proof.yml` matrix runs sigkill, oom, and the overflow and ring ablations on Ubuntu only.

**When:** **Unscheduled**, in the small-fixes lane

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E412/`, oldest first (`python tools/register.py show E412`).*

### E413

**Work:** Provide a `CREATE_NO_WINDOW`-safe process pool for eval analysis on Windows. Done when analysing with the pool starts no consoles and produces the same results as single-process analysis.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); `eval/aew_eval/analysis.py` uses single-process analysis on win32 because the pool's children would be console processes.

**When:** **Unscheduled**, in the small-fixes lane; low priority

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E413/`, oldest first (`python tools/register.py show E413`).*

### E414

**Work:** Measure Codex under a Windows Low-integrity token and establish how its native sandbox relates to AEW's boundary. Measure a real Codex turn with F48's B5q once Codex is available. The real run waits for E213's Windows route closure and uses an isolated `CODEX_HOME` with no operator login. Keep the harness-native sandbox off and do not rely on it before the designer decides whether it can be a second layer under ADR-0009's AEW-owned boundary. Done when the Low-integrity run has a verdict and the designer has recorded the second-layer decision.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); on feature/post-uat, `tests/fixtures/codex/facts-0.174.0.json` names `elevated_windows_sandbox` and `experimental_windows_sandbox`, and `schema-0.174.0.json` names `windowsSandbox/*`. The pinned facts and schema are not on main.

**When:** **Unscheduled**, with F24; the designer rules first

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E414/`, oldest first (`python tools/register.py show E414`).*

### E415

**Work:** Always run the Windows-specific process/job, console and endpoint modules on pull requests outside D2 selection. Done when a pull request that selects none of those modules through D2 still runs them on Windows.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); the operator's 2026-12-06 Windows parity decisions (2026-12-06-operator-windows-parity-decisions.md), item 7. The always-run module list is in `tools/ci/windows_selection.py`.

**When:** **Unscheduled**, the Lead builds the Windows PR selection change

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E415/`, oldest first (`python tools/register.py show E415`).*

### E416

**Work:** Close the Windows gaps in Codex adapter launch and readiness reporting. Cover binary discovery, a doctor row, `CREATE_NO_WINDOW` on children, 8.3 path resolution and the shared containment gate and weaker label. Done when Windows launch and doctor checks cover these behaviours at the Codex adapter seam.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); F24 and the existing seams in `src/aew/harness/procs.py`, `src/aew/harness/containment/__init__.py` and `src/aew/doctor.py`.

**When:** **Unscheduled**, with F24

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E416/`, oldest first (`python tools/register.py show E416`).*

### E417

**Work:** Prove every Windows Codex `exec_command` child stays in the app-server's process job and dies with it. Done when an escaped child and a child that survives teardown each fail the Windows check.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); F24 and `src/aew/harness/procs.py` (`ProcessTree`); E410 covers the analogous OpenCode path.

**When:** **Unscheduled**, with F24

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E417/`, oldest first (`python tools/register.py show E417`).*

### E418

**Work:** Make the harness capability table distinguish Windows support from Linux support. Done when the table declares the Windows gaps, including Codex attach, without carrying over a Linux support verdict.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); F24, SMP-08 and the platform-dependent capability declarations in `src/aew/harness/`.

**When:** **Unscheduled**, with F24

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E418/`, oldest first (`python tools/register.py show E418`).*

### E419

**Work:** Keep Windows Codex app-server attach a declared gap until it has a protected transport. Authenticated loopback WebSocket readiness is measurable, but a socket reachable by same-user processes does not establish containment. The real run waits for E213's Windows route closure and uses an isolated `CODEX_HOME` with no operator login. Done when the designer's Windows transport is built and qualification proves the boundary.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); F24; the pinned Codex pack's `check_listen` on feature/post-uat; F48's B5 and B5b.

**When:** **Unscheduled**, with F24, after F48's B5 and B5b and the designer's transport decision

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E419/`, oldest first (`python tools/register.py show E419`).*

### E420

**Work:** Keep Codex on a declared no-wake Lead route on Windows until a wake path is proved. The real run waits for E213's Windows route closure and uses an isolated `CODEX_HOME` with no operator login. Done when the Windows Codex Lead can post a wake with a recorded qualification run.

**Source:** The Lead's Windows parity audit of 2026-12-06 (not in the repository); F24; `attach_to_operator_session` is an OpenCode capability that `push_wake` needs. `wakes_post_here` gates wake posting. E210 and E240 cover OpenCode on Windows.

**When:** **Unscheduled**, with F24; use the wait fallback while the gap is open

**Notes:** Filed by the Windows parity register PR

*Later notes: `notes.d/E420/`, oldest first (`python tools/register.py show E420`).*

## 7. Operator acceptance session (UAT, 2026-09-30)

One operator-driven `aew opencode` session: an investigation of SPT (Lead GPT 6.1 Sol, roles mostly GPT 5.6 Luna), accepted as D-0017 in 47 minutes. The review, with the evidence for each item, and the operator's priorities: https://claude.ai/artifact/6FQhB6ihqHDTRTd5DYpqjE. The Lead's own debrief independently raised the plan-and-gate divergence (fixed below) and verification traceability (U2), and added the check-result guidance (fixed below) and U8 to U10.

Fixed before the M3 freeze (operator P0), with regressions in `tests/regression/test_uat_2026_09_30.py`: every plan revision declares its assurance (`--review`, `--verify` or `--assurance none`), and accepting it makes the declared cards required gates that only a new revision changes; cross-file policy consistency (`aew.policy.consistency`) in `aew doctor`, in the next actions of `status` and `resume`, and at the gate; next actions no longer offer a run's check results for `ingest`; each role's briefing names only the `aew` commands it may use.

<!-- columns: # | Work | Source | When | Notes -->

### U1

**Work:** Stall detection: `stalled`, a reason on the Lead's one wake list (A-58), delivered by a wake and returned by `aew harness wait`, naming the tool and how long, when a tool call has run N minutes with no events. Built as the run health projection: a field of `harness_status` (and `resume` and the dashboard run), never a store or authority, with H1's rules: terminal statuses pass through, robust p95 calibration, an incremental cache, `since` from telemetry, an edge-triggered wake. Slices filed by the hold match: F41.8

**Source:** Serves `AEW-FR-24.a`, `R01-15`, `R01-13`, `R01-14`, `MSN-B3`; position A-15; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: review finding 2; run R-INV-0006-1 hung 20 minutes on a truncated PowerShell here-string; [run health projection design v0.1](../design/run-health-projection-design-v0.1.md) (approved 2026-10-05; ledger RHP-01 to RHP-11), as amended by [H1, run health projection implementation note](../design/run-health-projection-implementation-note-v0.1.md) (approved 2026-10-05; ledger RHN-01 to RHN-10); [pre-F15.2 amendment set v0.1](../design/pre-f15-2-amendment-set-v0.1.md) §1, §4 (PFS-01, PFS-03)

**When:** **On measured need.** Pulled forward if first use repeats the 20-minute hang. Restored from HOLD-15 by the hold match (operator, 2026-11-06); its matched scope is its note of that day. Its slices: F41.8, each filed by a note of that day

**Notes:** `harness status` already shows "in a shell tool since …"; only the Lead's own polling found it. Also check whether the agent's shell can get end-of-file on stdin (OpenCode's choice or AEW's). H1 is required before STALLED/UNRESPONSIVE is a production operator signal; it blocks F15.2 only if F15.2 consumes health. The dashboard's run item and attention carry the same object (RHP-07), which is a dashboard contract change (F20). **Agent-effectiveness adoption (2026-10-09; [agent-effectiveness synthesis](../research/agent-effectiveness-and-model-leverage-synthesis-2026-10-09.md) §7, AES-08):** H1's implementation gains a `repetition` field (drift read from trajectory shape) and returns the telemetry watermark as `observed_through`, the second cursor of the Lead's `changes` query (F15.9); a recitation trigger on `repetition` (F36) waits for that field; the recitation's call and time triggers do not. Both fields ship off and absent by default behind one execution-policy switch, with a byte-identity test of `harness_status`, `resume` and `harness wait` while off, and are activated only after M4-H (Revision B; U1 itself is planned before the Q7 hard dogfood). Implementation-note additions, not new scope. **Cross-feature integration v0.5 (frozen 2026-10-10, [cross-feature integration design v0.5](../design/cross-feature-integration-design-v0.5.md) §12; ledger CFI-52):** two sanitized fields, `current_or_longest_child_process` and `age_of_last_durable_progress`, tracked as F41.8

*Later notes: `notes.d/U1/`, oldest first (`python tools/register.py show U1`).*

### U7

**Work:** Automatic stall recovery (interrupt plus a standard nudge)

**Source:** Serves `AEW-FR-25.a`; position A-15; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: review finding 2

**When:** **On measured need.** After U1. Restored from HOLD-15 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** The Lead's manual recovery worked once it saw the stall. Health never authorizes recovery; any automatic nudge stays this row's separate adoption ([H1, run health projection implementation note](../design/run-health-projection-implementation-note-v0.1.md) §8, RHN-09). The approved design keeps it deferred ([run health projection design v0.1](../design/run-health-projection-design-v0.1.md) §2, §11).

*Later notes: `notes.d/U7/`, oldest first (`python tools/register.py show U7`).*

(none, since the rebaseline)

## 8. AEW-Lead review of the M3 tag (dogfood, 2026-10-01)

AEW ran the independent review's own prompt as AEW work, with the same model (GPT 6 Sol), on a scratch clone of `aew-m3-freeze-2026-09-30`. It found one new defect (plan acceptance order, fixed: ADR-0006 amendment) and the R2 class. It missed R1, which the independent review found: it stated the primitive but did not trace its consequence, the pattern F17 addresses. The run also showed these operational gaps:

<!-- columns: # | Work | Source | When | Notes -->

### V4

**Work:** Long checks inside an agent shell: the full suite (about 15 minutes) cannot finish in one shell command, so the verifier ended inconclusive

**Source:** the run (T-0003)

**When:** **Unscheduled** (run UX)

**Notes:** Inconclusive was the honest result. Running long checks through `aew check run` with the policy's timeout would avoid it.

*Later notes: `notes.d/V4/`, oldest first (`python tools/register.py show V4`).*

### V5

**Work:** A rotated provider key without restarting `aew opencode`: the Lead broker picks up a new value of the variables `provider_env` names when it launches a run

**Source:** Serves `IF12-18`; position A-20; the operator's decision of 2026-11-06 on the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`). Design inputs as held, not authority: the 2026-10-10 incident (a daily key expired; relaunches from the Lead session kept failing until `aew opencode` restarted); PR #165, which closed V1 by reporting the failure

**When:** **Unscheduled.** Restored from HOLD-20 by the hold match (operator, 2026-11-06); its matched scope is its note of that day

**Notes:** A run launched from a Lead session is launched by the session's broker, inside the `aew opencode` process, whose environment is fixed when it starts; a relaunch from an operator shell already reads the key as it is then. Today the next action says to restart `aew opencode` with the new key. Any re-read must keep the key out of the Lead's model-visible environment and out of AEW's records.

*Later notes: `notes.d/V5/`, oldest first (`python tools/register.py show V5`).*

## 9. Closed

Entries leave the tables above when their work is accepted or another entry absorbs them. Their full text stays in the history (for those closed at M3's acceptance: the tag `aew-m3-accepted-2026-10-01`).

<!-- columns: # | Was | Closed | By -->

### Gate

**Was:** M3 acceptance: the dogfood and docs complete, then an independent review, before M4

**Closed:** 2026-10-01

**By:** The operator accepted M3 after the review fixes (PR #6; `review-response-2026-10-01.md`), without a re-review; merged by PR #5 (`169af1d`), tag `aew-m3-accepted-2026-10-01`

### Gate

**Was:** Before M4: ADR-0011 (hot and cold control state) implemented and accepted against H1 to H4, A1 and historical access, with E5 first

**Closed:** 2026-10-03

**By:** ADR-0011's implementation plan ([`adr-0011-implementation-plan.md`](../archive/milestones/adr-0011-implementation-plan.md)): P3's gate (H1 to H4) passed on Windows, Rocky 8.10 (WSL kernel) and Ubuntu (§7.4); the independent review's findings (P3-1, P3-2) and the re-review's (P3-R1, P3-R2) fixed in PR #24; merged by the operator as `42239e1`

### Gate

**Was:** Before M4-E: the designer promotes the F15 direction to governing

**Closed:** 2026-10-05

**By:** The typed Lead surface v0.2 moved from `docs/design/proposals/` to `docs/design/` as a governing design, text unchanged (the promotion PR of 2026-10-05); the idea note v0.4 stays adopted direction and governs only what the design defers to it; its requirements the design carries are marked absorbed in the ledger (TIS, LWE); the design's first-transport decision closes Q13's transport part; the Workflow Contract §15.6 consolidation goes to the re-freeze (E19)

### Gate

**Was:** Before feature work resumes, and before any release: the vertical UAT, the release gate (designer, 2026-10-11), runs in `enforce` on Linux (F47.5)

**Closed:** 2026-10-24

**By:** Replaced by the V-01 milestone (§1): the release gate is V-01's oracle, as the vertical-UAT ruling of 2026-10-23 re-derives it, and feature work stays paused until then (register rebaseline, design workspace, `b598fdc`)

### Gate

**Was:** Before internal alpha: network containment on Linux (F28) passes its live lane before any internal-alpha security claim calls Linux runs network-contained (designer, 2026-10-04)

**Closed:** 2026-10-24

**By:** Replaced by the Contained milestone (§1): CS-3b and CS-4 merged with their live lanes on Rocky 8; the security depth reset of 2026-10-24 narrows the claim to what a contained agent can reach (register rebaseline, design workspace, `b598fdc`)

### Gate

**Was:** Before internal alpha: the F18 and F28 canonical-state and credential boundaries hold on Rocky/Linux (operator, 2026-10-07, the F23 decision)

**Closed:** 2026-10-24

**By:** Replaced by the Contained milestone (§1): the security depth reset of 2026-10-24 narrows the claim to what a contained agent can reach (faking an approval or forging an owner fact, reading a credential, escaping) (register rebaseline, design workspace, `b598fdc`)

### Gate

**Was:** Before any real-repository dogfood, personal or internal alpha: real filesystem containment (F2) passes the containment regression gate

**Closed:** 2026-10-24

**By:** Met in M4-B (2026-10-03); folded into the Met row of §1 (register rebaseline, design workspace, `b598fdc`)

### Gate

**Was:** Before Linux runs rely on stop: POSIX process ownership (E13)

**Closed:** 2026-10-24

**By:** Met for contained runs in M4-B (2026-10-03); folded into the Met row of §1 (register rebaseline, design workspace, `b598fdc`)

### D1

**Was:** Bridge hardening by the peer process's ancestry

**Closed:** 2026-10-24

**By:** the operator's security depth reset of 2026-10-24, point 1: nothing a contained agent cannot reach is filed; and the operator's threat model of 2026-10-19: malicious host code is out of scope (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/D1/`, oldest first (`python tools/register.py show D1`).*

### D2

**Was:** An installer, and deeper harness integration (installed commands, one control surface)

**Closed:** 2026-11-06

**By:** merged into E99 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/D2/`, oldest first (`python tools/register.py show D2`).*

### D3

**Was:** Skills for AEW agents (Lead and role skills), made reachable through the capability registry

**Closed:** 2026-10-24

**By:** absorbed into STG-15

*Later notes: `notes.d/D3/`, oldest first (`python tools/register.py show D3`).*

### D4

**Was:** A deterministic `checks` adapter for integration-scope verifiers

**Closed:** 2026-10-05

**By:** M4-D5: `aew integrate validate` runs the policy's post-integration checks on the candidate under the lease, contained, with no model, when `gates.post_integration.validation` resolves to `checks` (by the Ticket's local class; an inherited verifier obligation overrides); engine-produced `check_result` evidence bound to the run's exact identity; fail-closed without immutable-source containment; a hard deadline; bounded infrastructure handling with a circuit breaker (ADR-0004's and ADR-0003's amendments of 2026-10-05). `verifier` stays the default; switching it is an evaluation (F19)

*Later notes: `notes.d/D4/`, oldest first (`python tools/register.py show D4`).*

### D5

**Was:** Model optimization and routing policy

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): The routing mechanism is built (card > class > archetype > default), and I-6 (STG-14) carries how a route is chosen and checked (I6-05)

*Later notes: `notes.d/D5/`, oldest first (`python tools/register.py show D5`).*

### E1

**Was:** `aew harness wait` on any of several runs, woken by the supervisor instead of polled

**Closed:** 2026-10-05

**By:** M4-D6: `aew harness wait R1 R2 … --any` blocks on the wake file, checks the run records and the committed control state on each wake (ADR-0012 D5), parses no control state between commits, and returns the first run to end with its next action; median wake 42.2 ms on Windows (`tools/perf/wake_latency.py`), Rocky 8 owed

*Later notes: `notes.d/E1/`, oldest first (`python tools/register.py show E1`).*

### E2

**Was:** Subprocess-aware coverage of the harness code (supervisor, bridge, broker, adapter)

**Closed:** 2026-10-03

**By:** M4-A: coverage.py measures `src/aew` and every subprocess the Linux lanes start, line and branch, with the other OS's code excluded by marker; `assurance` combines the shards and holds a ratchet against `tests/coverage-baseline.json` (`testing-and-ci-strategy.md` §3, "Coverage")

*Later notes: `notes.d/E2/`, oldest first (`python tools/register.py show E2`).*

### E5

**Was:** Explicit collaborators for the Engine's hook points, instead of 13 mixins

**Closed:** 2026-10-03

**By:** P1 of the ADR-0011 plan, PR #15 (`Kernel`, the collaborators, `engine/ports.py`, `engine/seams.py`), with its independent review fixed in the PR

*Later notes: `notes.d/E5/`, oldest first (`python tools/register.py show E5`).*

### E7

**Was:** Lint cleanup with a shared flake8 and pylint configuration

**Closed:** 2026-10-03

**By:** The tooling phase between M4-A and M4-B, replacing flake8 and pylint as decided: Ruff (lint, bugbear, Bandit security rules), Pyright (as Linux and as Windows) and pip-audit, each fixed to clean and required by `assurance` through the new `static` job; Pylint is a manual, advisory run (`testing-and-ci-strategy.md`, "Static checks")

*Later notes: `notes.d/E7/`, oldest first (`python tools/register.py show E7`).*

### E8

**Was:** Next actions that read the evidence (a failing report or check names `aew gate show`)

**Closed:** 2026-09-30

**By:** Done in M3; merged by PR #5

*Later notes: `notes.d/E8/`, oldest first (`python tools/register.py show E8`).*

### E9

**Was:** A remedy in the `outside_ticket_scope` refusal

**Closed:** 2026-09-30

**By:** Done in M3; merged by PR #5

*Later notes: `notes.d/E9/`, oldest first (`python tools/register.py show E9`).*

### E10

**Was:** Scope feedback at `aew work create` (globs that match no file)

**Closed:** 2026-09-30

**By:** Done in M3; merged by PR #5

*Later notes: `notes.d/E10/`, oldest first (`python tools/register.py show E10`).*

### E11

**Was:** Telling the Lead how it can read the project, and that scope is fixed

**Closed:** 2026-09-30

**By:** Done in M3; merged by PR #5

*Later notes: `notes.d/E11/`, oldest first (`python tools/register.py show E11`).*

### E12

**Was:** `aew evidence show <id>`, the canonical detailed Evidence read surface, through the existing projection layer with structured output for the typed Lead surface and bounded bodies; normal workflow surfaces keep the record's conclusion and Evidence ID

**Closed:** 2026-11-06

**By:** merged into E170 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/E12/`, oldest first (`python tools/register.py show E12`).*

### E13

**Was:** POSIX process ownership (`setsid` escaped the process group)

**Closed:** 2026-10-03

**By:** M4-B: contained runs live in a PID namespace; killing bubblewrap ends it, `setsid` included. Agent-reported pids are translated through `NSpid` (`procs.host_pid`)

*Later notes: `notes.d/E13/`, oldest first (`python tools/register.py show E13`).*

### E15

**Was:** GitHub Action majors behind (Node 20 runtimes; CodeQL Action v3 deprecated December 2026)

**Closed:** 2026-10-01

**By:** The post-M3 cleanup: checkout v7, setup-python v7, upload-artifact v7, download-artifact v8, codeql-action v4

*Later notes: `notes.d/E15/`, oldest first (`python tools/register.py show E15`).*

### E17

**Was:** OpenCode upgrades without a PR per patch release: the projection check compares meaning, not the literal rule tail (AEW's rules in order; anything OpenCode appends after them may only deny), then 2.0.22 on the live lane and into `TESTED_VERSIONS`

**Closed:** 2026-10-24

**By:** absorbed into E35

*Later notes: `notes.d/E17/`, oldest first (`python tools/register.py show E17`).*

### E20

**Was:** `--json` output on read commands, so the typed action surface wraps structured results, not prose

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for a CLI output format, and the row's purpose is already met: 34 read commands take --json, every non-string result is printed as JSON whatever the flag, and the typed surface calls the engine and returns a StageResult, not CLI prose

*Later notes: `notes.d/E20/`, oldest first (`python tools/register.py show E20`).*

### E21

**Was:** `aew init` proposes the test command it discovers (`pyproject.toml`, `package.json`, `Makefile`), never configuring it silently

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks init to discover and propose a test command; the fresh path the personal alpha chose is the operator naming it (E119's --check-command, built), and E166 (Now item 30) is where first configuration proposes values for the operator to adopt

*Later notes: `notes.d/E21/`, oldest first (`python tools/register.py show E21`).*

### E26

**Was:** The Windows serial nightly `reference` job, split instead of its timeout raised (it had grown to 150 minutes)

**Closed:** 2026-10-05

**By:** Sharded: Linux 3 and Windows 6 serial shards (`--shard k/N`), each under a 60 minute timeout, and a `reference-assurance` aggregate (`check_assurance.py`, now also failing on a missing shard) that `report` waits for (PR #70)

*Later notes: `notes.d/E26/`, oldest first (`python tools/register.py show E26`).*

### E28

**Was:** Structured `check.run` results: counts, first failures with locations, an artifact reference; the full log stays expandable evidence

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement binds the shape of check results

*Later notes: `notes.d/E28/`, oldest first (`python tools/register.py show E28`).*

### E29

**Was:** Context packs reserve context in a fixed order (constraints; work, authority and guardrails; source and evidence; then optional recall), written into the pack generator before any recall exists

**Closed:** 2026-10-05

**By:** `knowledge/context.py`: every section of a pack has a tier and `assemble(pack_inputs, budget)` spends a character budget tier by tier (the first two tiers are never cut, a lower tier is cut first, and every cut is written into the pack's budget notice and `Pack.truncations`); without a budget the pack is byte-identical. The engine passes no budget yet: wiring one in waits for a measured budget, and recall fills the last tier when it exists (PR #68)

*Later notes: `notes.d/E29/`, oldest first (`python tools/register.py show E29`).*

### E30

**Was:** Keep the register as structured data (YAML with a rendered view the dashboard can show), so milestone-start triage is mechanical

**Closed:** 2026-10-24

**By:** built: the register is YAML with a rendered view (register.py) (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/E30/`, oldest first (`python tools/register.py show E30`).*

### E32

**Was:** Integration hardening: `_interrupt_invocations` changes state through `set_state` (the single state-change path ADR-0004 relies on; `dependencies.py` and `hierarchy.py` do the same for derived states), and `aew doctor` lists worktrees under the workspaces root that no hot record references (a crash between DONE and the worktree removals leaves them)

**Closed:** 2026-10-24

**By:** the designer's family-5 ruling of 2026-10-24 (design workspace, ceaedbb): the direct state writes are by design; set_state's docstring is corrected in family 5's PR (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/E32/`, oldest first (`python tools/register.py show E32`).*

### E33 (part)

**Was:** Stream the credential scan of run state in chunks with overlap, instead of reading each file whole

**Closed:** 2026-10-09

**By:** PR #139: the end-of-run scan walks the run directory iteratively without entering links or reparse points, reads only regular files without following a link or blocking, in overlapping chunks with holes skipped, within one byte and entry budget; what it cannot read makes `credential_scan` incomplete (`unscanned`), never clean. The UTF-16 half stays as E33

### E34

**Was:** M4-D design inputs from the integration review: the worktree-sync classifier assumed one publisher, and a large publish's control-lock hold had no bound

**Closed:** 2026-10-05

**By:** M4-D3: the classifier accepts a path any commit between the candidate and the ref settled (up to 256); `gates.yaml` `max_publish_paths` (default 2,000) refuses a larger candidate at prepare. Measured with `tools/perf/publish_sync.py` on the Windows reference machine: about 4.5 to 5.5 ms a changed path after checking each path with one `lstat` instead of four, so 2,000 paths hold the lock about 10 s. Batched plumbing was not needed for that bound; the remaining cost is git's own hashing of the working copy

*Later notes: `notes.d/E34/`, oldest first (`python tools/register.py show E34`).*

### E36

**Was:** One definition of the v2-only control-state keys (the schema's v1 rule, `aew init` and the v1 test fixtures each spelled the set out)

**Closed:** 2026-10-04

**By:** PR #51: `engine.base.V2_ONLY_KEYS` and `as_v1`, with a test that the schema's v1 rule refuses exactly that set; source: the knowledge-manifest prototype lessons §3 (ledger KMP-02)

*Later notes: `notes.d/E36/`, oldest first (`python tools/register.py show E36`).*

### E37

**Was:** The service-credential amendments: ADR-0005 gains the `service` kind (scope `{service, family, issued_by}}`, no generation; Lead-issued, rotated and revoked; one live credential per principal; one closed family enforced by the store as `TRANSACTION_CLOSURE`; the Lead's custody rules; no mandatory expiry in v1); ADR-0009 gains the custody sentence and an environment-trust row for `AEW_SERVICE_TOKEN`; ADR-0013 D9 names the kind, states that a service transaction archives nothing, and gains oracle rule 33

**Closed:** 2026-10-05

**By:** The texts landed as amendments (designed, not built; the implementation is M6b's, F21); the closure rule the spike called 28 is ADR-0013's rule 29, its rule 30 is ADR-0013's 33

*Later notes: `notes.d/E37/`, oldest first (`python tools/register.py show E37`).*

### E38

**Was:** The acceptance guide's AT-9 row described the frozen KC §26 case (a locally Class 0 Ticket under a Class 3 Story keeps Class 0 and inherits the gate), which the Class 0 amendment §9.2 replaced and the row's own test refuses

**Closed:** 2026-10-05

**By:** Found by the architecture review's citation test ([T7 results](../archive/reviews/architecture-review-2026-10-04/t7-citation-test-results.md) §3); the row now states the amended behaviour (refused with `CLASS0_INHERITED_ELEVATED_OBLIGATION`, reclassified to Class 1, the gate still required), in the documentation consolidation

*Later notes: `notes.d/E38/`, oldest first (`python tools/register.py show E38`).*

### E40

**Was:** CI redesign P1: a merge gate tiered by what changed (`docs`, `web`, `full`), decided fail closed, with an always-full `main` run as the compensating control for the reduced tiers

**Closed:** 2026-10-06

**By:** PR #99 (`tools/ci/tier.py`, `assurance` recomputing the tier; `testing-and-ci-strategy.md` §3), tracked retroactively when the [CI redesign v0.2](../design/ci-redesign-design-v0.2.md) was ingested

*Later notes: `notes.d/E40/`, oldest first (`python tools/register.py show E40`).*

### E43

**Was:** CI redesign P4, the cost record: `assurance` writes, from the lane reports it already downloads, queue delay and wall clock, runner-minutes and wall time per lane and shard against `testing-and-ci-strategy.md` §8's budgets, total pytest time, the slowest 20 tests, each test's share of its lane, CLI calls per test and the share of collected tests in `durations.json`, as a job summary and an artifact; each lane also prints `--durations=20`; a shard over 20 minutes warns, over 25 is a CI-health violation; the job timeout stays the only hard bound; a PR's summary shows its new tests' cost, and the reviewer brief asks about it

**Closed:** 2026-10-07

**By:** `tools/ci/cost_record.py`, run by `assurance` after the assurance check (`if: always()`, `continue-on-error`: reported, never gated) from the lane reports and the run's jobs (GitHub API, `actions: read`): queue delay and end-to-end wall clock, runner-minutes per OS, wall time per job, total pytest time and per lane and shard, the slowest 20 tests with each one's share of its lane and its `aew` calls through the test helper (counted by `conftest.run_aew`; direct `python -m aew` starts and fake agents' calls are not counted, carried in the lane report's new `cli_calls`), the share of collected tests in `tests/durations.json`; a job summary plus the `cost-record` artifact; every lane and both core steps print `--durations=20`; a test job over 20 minutes warns, over 25 is a CI-health violation, the 30-minute timeout stays the only hard bound; §8's budgets are compared as warnings, as §8 defines them (Linux `core` within 3 minutes, the Linux fast lane's test time within 3, the run from its first job's creation to its last job done within 15); the time a run waits as pending before its first job is reported as a fact, not judged; on a re-run only that attempt's jobs count (carried-over jobs are listed and count for nothing). A PR's summary shows its new tests (in the files it touches and unknown to `tests/durations.json`) and every test in those files. The lead developer's reviewer brief asks about a change's test cost from 2026-10-07 (CCI-06). Repeated violations opening an issue stay E47; whether wall-clock ever becomes a hard gate is E51

*Later notes: `notes.d/E43/`, oldest first (`python tools/register.py show E43`).*

### E44

**Was:** Refresh and rebalance the shards from E43's record; duration history influences placement only, never which tests run: a missing, stale or corrupt cache falls back to balancing by test count, and the committed `tests/durations.json` is refreshed by an automated PR when drift passes a threshold

**Closed:** 2026-10-23

**By:** PR #235: every green push to `main` adds its lane reports to a rolling history in the Actions cache (`update_durations.py --history`, each test's last five durations), and every run balances its shards on the history's medians and sizes the `lanes` matrix from them (`tools/ci/shard_plan.py`: the fewest shards that fit on a runner twice as slow, the job's setup included; reported, never gating). The committed `tests/durations.json` is a run's table as the sizer writes it, with each lane's count, which is also that lane's floor (today's from `main`'s run 39900909868, sized as a first history would be). A run without a usable history (missing, unreadable or not of a history's shape) balances on it at twice its counts, the nightly reads the history so it does not expire, and every run warns when the committed table falls behind; the refresh is a copy of a green `main` run's `shard-durations` table in an ordinary pull request (the operator's ruling on CRD-13, 2026-10-23; `testing-and-ci-strategy.md` §7, §8). Exactly-once assurance still proves membership independently of the history

*Later notes: `notes.d/E44/`, oldest first (`python tools/register.py show E44`).*

### E45

**Was:** A per-test cost check: a test over a set share of its lane's time (for example 25%), or a fast-lane test over a set number of seconds, is a CI-health violation reported in the cost record; it **warns and never fails the gate** (operator, 2026-10-06). Any later performance gate is on metrics AEW controls (aggregate pytest time, CLI starts, expensive fixture constructions, the slow-test aggregate, cost per family), judged against baselines with their variance

**Closed:** 2026-10-07

**By:** Built with E43: a test over 25% of its lane's test time (in a lane of at least a minute), or a fast-lane test over 30 s, is a CI-health violation in the cost record, warned and never failing the gate (operator, 2026-10-06)

*Later notes: `notes.d/E45/`, oldest first (`python tools/register.py show E45`).*

### E55

**Was:** `--when next-step|turn-end` on `aew harness send` (the designer's decision of 2026-10-10)

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): HS1 is built: `aew harness send --when next-step|turn-end`, its three refusals and the help text

*Later notes: `notes.d/E55/`, oldest first (`python tools/register.py show E55`).*

### E57

**Was:** Integration debt, audit AX-07 (P2): an adopted plan's source freshness never reaches the dispatch predicate, so a plan premise is not rechecked

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Rechecking an adopted plan's source freshness at dispatch reacts to a change signal: a source-hash mismatch is neither the evidenced contradiction AEW-FR-04.d requires nor the qualified new evidence EW-U09.f requires, and the premise-protection trigger those texts do require is HOLD-04's

*Later notes: `notes.d/E57/`, oldest first (`python tools/register.py show E57`).*

### E59

**Was:** Integration debt, audit AX-12 (P4): the published commit names no integration record or evidence (no trailers), so joining a commit back to its Ticket relies on commit subjects

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Trailers that name the integration record on the published commit make a lookup easier

*Later notes: `notes.d/E59/`, oldest first (`python tools/register.py show E59`).*

### E60

**Was:** Integration debt, audit AX-13 (P3): `coordination_unseen` is not read by the projections, which blocks F9's worker-reply slice

**Closed:** 2026-11-06

**By:** merged into E175 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/E60/`, oldest first (`python tools/register.py show E60`).*

### E61

**Was:** Integration debt, audit AX-14 (P3): a re-review gets no delta against the prior review

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): E61 serves no requirement of its own: its held row names F41.10, the delta-review packet, as owner and only points at it, and F41.10 owns the requirements as a row here

*Later notes: `notes.d/E61/`, oldest first (`python tools/register.py show E61`).*

### E62

**Was:** Integration debt, audit AX-15 (P4): project maps reach only the investigator's pack, not the planner's, and are not regenerated on publish. Designer disposition: **pending / local-owner review**

**Closed:** 2026-11-20

**By:** #378 (`ee3f0737`), #441 (`39de9d9f`) and #480 (`434f8a2a`): the matched scope of 2026-11-06, maps on for every card. Every worker archetype's pack carries the bounded structural slice, each card's added bytes recorded (#378); a Lead's dispatch refreshes a STALE or absent map at use, with no manual step (#441, ADR-0015's amendment of 2026-11-11); and `maps.pack_slices: structural` is a new project's default, offered to an existing one (#480). Restored from HOLD-14 by the hold match (`2026-11-06-operator-hold-match-batches.md`), whose matched scope this is; the regenerate-on-publish half left the row then (its note of 2026-11-06), since freshness is computed against the work's base at use

*Later notes: `notes.d/E62/`, oldest first (`python tools/register.py show E62`).*

### E63

**Was:** A fix round names the review it answers: a minimal `answers` link on the repair or re-dispatch record, so review and fix rounds can be counted as cycles (observability inventory gap 3)

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for a fix round to name the review it answers

*Later notes: `notes.d/E63/`, oldest first (`python tools/register.py show E63`).*

### E64

**Was:** Identity-bearing block and queue-wait events: blocked time produced by the dependency engine, queue-wait time by the queue, each as canonical process facts that F42 aggregates (observability inventory gap 8)

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Blocked-time and queue-wait-time events feed F42's metrics

*Later notes: `notes.d/E64/`, oldest first (`python tools/register.py show E64`).*

### E65

**Was:** The second composition audit: a narrow, fresh-context, report-only audit of the new actors and control seams since `1dd89d5`, failure and recovery composed across owners, and credential, security and authority flow across the joins; for every recovery path what authority survived or was revoked, what is reconstructed, what evidence stays admissible, which generation or revision owns the result, what wakes whom, and whether stale authority can be resurrected

**Closed:** 2026-10-24

**By:** STG-12: the as-built reconciliation and its trace are the composition audit now (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/E65/`, oldest first (`python tools/register.py show E65`).*

### E66

**Was:** Platform asymmetry of the joins: check that packs, wakes and usage behave the same on Linux, where containment is real, and on Windows, where it is a label

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for behavioural parity of packs, wakes and usage between Linux and Windows; what the requirements ask of platforms is honest labelling and per-profile qualification (HEB-01.f, AEW-FR-31.g/.h), which the containment label already gives and F24 and F48 extend

*Later notes: `notes.d/E66/`, oldest first (`python tools/register.py show E66`).*

### E67

**Was:** Audit coverage debt: the first audit's UNKNOWN areas (F4 beyond S1, M6a Gates A and B, K1 and K2 capture, F36, F30 and F18's attachment, the queue with more than one lane on the real Rocky host)

**Closed:** 2026-10-24

**By:** STG-12: S12-4 traces every requirement and every module mechanically; M6a's gates are closed (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/E67/`, oldest first (`python tools/register.py show E67`).*

### E68

**Was:** Built-claim conformance: a machine check that the actual built claims (the free-text `status: done` entries of the requirements ledger and the "Implemented" or "Built" paragraphs of `implementation-status.md`) resolve to a test or path anchor

**Closed:** 2026-10-24

**By:** STG-12: the generated, CI-checked reference replaces free-text built claims (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/E68/`, oldest first (`python tools/register.py show E68`).*

### E69

**Was:** One canonical reason vocabulary for externally projected liveness outcomes where their meanings coincide (`lost`, `stale`, `wedged`, `gone`), used by the operator notifier and the projections; the run heartbeat, the broker's beat and the custody worker's identity keep their own mechanisms and thresholds

**Closed:** 2026-11-06

**By:** filed as a slice of F44, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/E69/`, oldest first (`python tools/register.py show E69`).*

### E70

**Was:** The hard deadline as one semantic fact: canonical in the error and reason vocabulary and projected into the spool, anomaly and steering-loop surfaces, replacing three independent spellings of it

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): OI-FR-04 binds the vocabulary of the API and website, and E70's surfaces are internal

*Later notes: `notes.d/E70/`, oldest first (`python tools/register.py show E70`).*

### E73

**Was:** The dashboard's registry reader treats `FileNotFoundError` as absent at once: `MapsReader.registry()` in `src/aew/dashboard/reader.py` (lines 224 to 250 at `977d685`) returns `NONE` on the first `FileNotFoundError` (lines 236 and 237), although it already retries a `PermissionError` on Windows (lines 242 to 246). On Windows a file in the middle of a writer's replace can be reported missing, so a present registry reads as absent. The fix is to converge on the store's one owner of lock-free reads, `aew.engine.store.read_lock_free`, which #220 adds with its retry of a missing file gated to Windows, once #220 merges, instead of keeping a second retry here

**Closed:** 2026-11-10

**By:** #423 (`58350121`): `MapsReader.registry()` reads through the store's `retry_lock_free` with its Windows missing-file policy (`src/aew/dashboard/reader.py`), keeping its bounded read and identity cache

*Later notes: `notes.d/E73/`, oldest first (`python tools/register.py show E73`).*

### E77

**Was:** Recurring finding classes across review rounds: a future AEW mechanism that detects a finding class recurring across review rounds and prompts method-level rework instead of repeated instance fixes

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks AEW to detect a finding class recurring across review rounds

*Later notes: `notes.d/E77/`, oldest first (`python tools/register.py show E77`).*

### E78

**Was:** Head-bound CI status in the product: the existing engine evidence and projection owners surface the CI status bound to the exact head in hand-backs, verdict records and the Lead projection

**Closed:** 2026-11-06

**By:** merged into E174 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/E78/`, oldest first (`python tools/register.py show E78`).*

### E82

**Was:** Prove the command set's fingerprint and its per-member order (CS-03, CS-05): a known-answer test of the SW-02 fingerprint, which G3-C binds consent to, and a two-member continuation set. Tests only

**Closed:** 2026-11-07

**By:** #363 (`117e2b88`): `tests/unit/test_stg02_set_fingerprint.py` checks the fingerprint against the adopted A-24 package's recorded digests, one of them a two-member set, and `tests/integration/test_stg02_slice.py` judges each member of a two-member set on its own, in request order. Its limit is in the row's note of 2026-11-07

*Later notes: `notes.d/E82/`, oldest first (`python tools/register.py show E82`).*

### E83

**Was:** Only the two declared steps auto-run, and only under RUN (R01-38, R-DEC-04): declare the set (`ticket_start` and `ticket_request_review`, under RUN only), and test that `classify.auto_runnable`'s set equals it

**Closed:** 2026-11-25

**By:** #445 (`5c51e388`), riding E228's fourth PR: `surface/classify.py` declares `AUTO_RUN` and derives `auto_run_set` from the contract, and `test_only_the_two_declared_steps_auto_run_each_called_without_execution` (`tests/unit/test_surface_contract.py`) holds the two equal and a call with `execution` never auto-runnable. That only Run lets them run unconfirmed is the steering loop's rule, tested in `tests/integration/test_steering_loop.py` (the row's note of 2026-11-11). Closed in the board's lag sweep; SYS-08 now awaits the operator's real Lead run

*Later notes: `notes.d/E83/`, oldest first (`python tools/register.py show E83`).*

### E84

**Was:** A move or a promotion keeps the moved work's inherited obligations, or is refused (EW-U05.g): a reorganization preserves the applicable proof obligations. One of the trace's FIX rows (S12-6), taken ahead of its milestone

**Closed:** 2026-10-25

**By:** #274 (`c81eb233`): a move or a promotion that would lower what a moved unit still to be proven inherits is refused (`OBLIGATIONS_DROPPED`), as ADR-0007's amendment of 2026-10-25 states. Carrying the obligations instead is E87

*Later notes: `notes.d/E84/`, oldest first (`python tools/register.py show E84`).*

### E85

**Was:** A return from escalation rechecks the gates of the phase it returns to (EW-U06.f). One of the trace's FIX rows (S12-6), taken ahead of its milestone

**Closed:** 2026-10-26

**By:** #279 (`32fc4ea3`): a return from escalation meets the gates of the phase it enters, and a reconcile the guard of its direct edge, as ADR-0003's amendment of 2026-10-25 states. The class by any route is E96, and E85's named outcome closes only when E96 lands (designer, 2026-10-25)

*Later notes: `notes.d/E85/`, oldest first (`python tools/register.py show E85`).*

### E87

**Was:** A promotion carries a dropped parent's obligations onto the promoted unit (`carried_obligations`) instead of being refused, as F4's plan v8 designs it (sections 3.3, 3.12 and 3.12a, which cover a Story or Epic move too). Since E84 (#274), such a promotion is refused, with the remedies its refusal names

**Closed:** 2026-11-27

**By:** A promotion copies what the ancestors it leaves behind impose (floor, rationale, mandatory gates) onto the unit it creates as `carried_obligations`, which binds that unit's descendants as its own policy does; every reader of an inherited floor or gate reads it through `hierarchy.ancestor_obligations`, and E84's check stays as the backstop (ADR-0007's amendment of 2026-11-27; invariant 64). A Story or Epic move still refuses; carrying edges, scope, guardrails and holds stays F4's (its note of 2026-11-27)

*Later notes: `notes.d/E87/`, oldest first (`python tools/register.py show E87`).*

### E88

**Was:** Remove nine reserved keys from `src/aew/schemas/ticket-field-registry.v1.json`'s bookkeeping list, as one change: FLAG-08's seven (`recorded_digests`, `revisions`, `revision_events`, `revision_impact_holds`, `revision_pending`, `revision_refusals`, `ticket_revision`) and FLAG-11's two (`hierarchy_baseline`, `coverage_obligations`). Check first that `coordination-message.schema.json`'s required `ticket_revision` field, which `coordination_ops` writes as null, does not rely on the registry's entry

**Closed:** 2026-11-27

**By:** Removed the nine reserved bookkeeping keys. Coordination messages still carry the independent required `ticket_revision` field, null while F4 is dormant. F4 restores registry entries when it introduces writers.

*Later notes: `notes.d/E88/`, oldest first (`python tools/register.py show E88`).*

### E92

**Was:** Forward plain `http://` requests through the contained egress under the same R-6 host check, instead of refusing them and naming the https form

**Closed:** 2026-11-25

**By:** #584 (`727b74f0`), on #582 (`7c788df8`): the egress proxy forwards an absolute-form `http://` request through CONNECT's host check on the URL's host:port, one request per connection, with every other shape refused before any DNS (ADR-0009, amendment of 2026-11-25; the row's note of 2026-11-25). The quick check of #584's m7, no 100 Continue to an HTTP/1.0 client, is fixed by #587. Tests in `tests/unit/test_egress_proxy.py`

*Later notes: `notes.d/E92/`, oldest first (`python tools/register.py show E92`).*

### E100

**Was:** An explicit `required` containment mode on a host that cannot meet it refuses the launch, on every platform; an unset mode still runs weaker, its `weaker_because` naming the platform

**Closed:** 2026-11-25

**By:** #578 (`752dc7f4`): an explicit `required` refuses the launch off Linux with `CONTAINMENT_UNAVAILABLE`, reason `unsupported_platform`, on every launch route (ADR-0009, amendment of 2026-11-25; the row's note of 2026-11-25). `tests/unit/test_containment_required_everywhere.py`

*Later notes: `notes.d/E100/`, oldest first (`python tools/register.py show E100`).*

### E112

**Was:** G3 addendum 7's ruling 1, before G3-C: under `required`, every launch whose containment fails is refused, whatever command or flag started it, with ruling 2's register of weaker contexts, the launch census (DV-2, DV-5) and DV-4

**Closed:** 2026-11-03

**By:** E112's pull request (`fix/e112-weaker-contexts`): `aew lead session` refused under `required` before any credential read or seat move; `run_session`'s `contained` required; the register of weaker contexts (`aew.harness.weaker_register`), entered by every weaker owner; `aew check run` contained or refused with the `policy/checks.py` backstop; the launch census (`tests/launch-census.yaml`); ADR-0009's and ADR-0004's amendments of 2026-11-01. The entry's end follows the designer's ruling of 2026-11-01 on E112's entry end

*Later notes: `notes.d/E112/`, oldest first (`python tools/register.py show E112`).*

### E114

**Was:** Report an argument-limit refusal at a check's spawn as the refusal it is, not as `VALIDATION_INTERRUPTED`

**Closed:** 2026-11-03

**By:** E112's pull request (`fix/e112-weaker-contexts`): a `ContainmentUnavailable` at a check's spawn is the run's containment refusal (`test_an_argument_limit_refusal_at_a_checks_start_is_reported_as_the_refusal_it_is`)

*Later notes: `notes.d/E114/`, oldest first (`python tools/register.py show E114`).*

### E115

**Was:** The vertical report leads with its progress: scenarios passing, steps landed, reached a result, and how long each has been flat, plus a per-run series. A display change: no threshold moves, and a landed step whose driver is owed shows as its own column

**Closed:** 2026-11-03

**By:** #324. The scoreboard is `tests/helpers/vertical/scoreboard.py`, the series `vertical-series.jsonl` in the job's artifact, carried by `actions/cache`. The first `main` push run after #324 merges writes the series' first line and shows it; the run after that is the first to restore it, and so the first whose "flat since" counts more than one run. Reached a result starts with that first run. **The Lead reads that second run after the merge,** on both jobs, in the summary or the artifact (the save has `continue-on-error`, which hides a failed save): its table must show both lines. That proves the save and restore round trip, and nothing about eviction or re-runs. It also adds the Now list's `closed:` form, which keeps a closed item's number

*Later notes: `notes.d/E115/`, oldest first (`python tools/register.py show E115`).*

### E116

**Was:** The vertical driver handles the placeholder `--expect-rev <revision from aew status>` that #319 printed, so the V2 forced-kill scenario no longer stalls at ASSIGNED. Tests only

**Closed:** 2026-11-04

**By:** #325. Forced-kill went from 32 to 59 on Linux and from 32 to 64 on Windows, and the pass and fail sets did not move. It also records `hint_usage_error` and `hint_not_followable`, printed uncapped in the summary, so a mangled hint is not silent again. A bare-word placeholder still goes through as literal tokens, a limit `hints.py` states

*Later notes: `notes.d/E116/`, oldest first (`python tools/register.py show E116`).*

### E119

**Was:** `aew init` takes the check command, the model and the provider names, and writes them before it pins, so first setup needs no hand-edited YAML, acquire or adopt, with an option-aware oracle part and the driver in one PR

**Closed:** 2026-11-06

**By:** #329 (`5625b8e1`). E119 §1's seat wording is carried by E171, and first configuration's proposals of keyed, paid profiles and `review_triggers` levels are E166

*Later notes: `notes.d/E119/`, oldest first (`python tools/register.py show E119`).*

### E120

**Was:** Validation's coverage goes on the record, saying what it did not check, and a failing check's lines go back to the worker. Results also list the skills a run asked for and did not get

**Closed:** 2026-11-25

**By:** #397 (`e1941dbe`) and #408 (`c363e59c`) return bounded failure diagnostics and show undelivered skills. #416 (`8a3810b6`) adds the shared coverage record. E243 supplies the adopted project inventories through #570 (`35f05077`). The closeout note records the checks and the instructions for the operator's first use.

*Later notes: `notes.d/E120/`, oldest first (`python tools/register.py show E120`).*

### E121

**Was:** A readable result: a headline per result in the Lead's chat

**Closed:** 2026-11-05

**By:** #328 (`7e06f876`)

*Later notes: `notes.d/E121/`, oldest first (`python tools/register.py show E121`).*

### E122

**Was:** The next step while the Lead waits on a run, so a mid-tier Lead does not stop or spin

**Closed:** 2026-11-07

**By:** #352 (`a7633b44`) and #358 (`f398f258`): each return of `harness_wait` is a decision point, and `WAKE_GUIDE` and `WAIT_TIMED_OUT` in `src/aew/harness/contract.py` own what each return says; the Lead's wait returns on a trigger

*Later notes: `notes.d/E122/`, oldest first (`python tools/register.py show E122`).*

### E123

**Was:** The relay presents a provider's client certificate. The policy names the certificate, key and CA paths; those paths are masked from every sandbox, and a launch refuses if they are not; a run with no relay refuses the provider. Tested against a throwaway CA. Also measures how a 429 reaches the harness, against a local fake upstream

**Closed:** 2026-11-10

**By:** #411 (`2d2b7ff2`), with its review's follow-ons on #414 (`e067fa32`) and #419 (`34f27c0d`): the policy names a provider's `cert`, `key` and `ca` under `containment.network.client_certs`, the relay presents the certificate (`src/aew/harness/containment/client_cert.py`), the certificate and key are masked from every contained run, a run with no relay refuses the provider, and the tests use a throwaway CA. The relay passes a 429 through as the upstream sent it; how OpenCode backs off on it is not measured (the row's note of 2026-11-09). AIR-85's live qualification at a provider that requires a certificate is the operator's, as SYS-47's sign-off check

*Later notes: `notes.d/E123/`, oldest first (`python tools/register.py show E123`).*

### E125

**Was:** The local readiness surface, V-01's row 11 as amended: before any Ticket, a setup problem is named with its cause and fix, using the same checks, so V3 can pass with no wire. P03 stays owed. The driver asserts the diagnosis in the same pull request, or the green is hollow. The surface and its command, with its surface-map entry, are chosen when it is briefed. It takes the amendment to `vertical-uat.md`

**Closed:** 2026-11-07

**By:** #360 (`6f918fa1`): `aew doctor` is the local readiness surface, a launch carries the rows it doesn't refuse on, and V3's driver asserts the diagnosis. P03's read stays owed, as the row said

*Later notes: `notes.d/E125/`, oldest first (`python tools/register.py show E125`).*

### E126

**Was:** A pre-F4 correction that F4 absorbs, not F4's first slice: the product's Lead adds one exact test path to one Ticket's scope, on the record with a reason, in place of cancel and replace. The Ticket's record never changes: an immutable correction record and one accessor for the effective scope. There is no size limit, and the review judges proportion from the lines shown. A removed test, fewer test definitions, a runner config or an existing shared file under a test directory stops for a sign-off, cited from a plan revision or quoted from the operator. Any other kind of path stays out of this slice, until use shows a test-only add is not enough

**Closed:** 2026-11-24

**By:** #540 (`3f6851c5`) and #545 (`5cac68f6`): `work.scope_add` adds one exact test path to a Ticket's scope on the record, an immutable scope correction read through one accessor for the effective scope, with the sign-off stops (#540); status, the projection, the guide and the reviewer's card show the added paths, with #540's quick-check follow-ons (#545). What the design itself defers stays with F4

*Later notes: `notes.d/E126/`, oldest first (`python tools/register.py show E126`).*

### E127

**Was:** Deliver `python-development`, `c-development`, `adversarial-review` and `acceptance-verification` from AEW's own install, with a manifest of hashes, labelled unevaluated, and `optional_skills` on the card

**Closed:** 2026-11-06

**By:** #342 (`bd27dc31`). Its live run used a paid model with a relayed key, never a free one. Qualification stays owed before anything beyond the personal alpha (E135). The skills after it are E142, E136 and the Lead's, E161. What its live run showed about skill uptake is a note on E162

*Later notes: `notes.d/E127/`, oldest first (`python tools/register.py show E127`).*

### E130

**Was:** What the Lead is told points at its typed tools and cannot go stale: `LEAD_SYSTEM`'s tool list derived from the catalog, and the guide naming the stage that covers a step, with the shell command as the named fallback

**Closed:** 2026-11-06

**By:** #331 (`80a2360c`). The re-count of real sessions moves to E132, as its first step

*Later notes: `notes.d/E130/`, oldest first (`python tools/register.py show E130`).*

### E131

**Was:** F9-A MS3's typed `message_send`, recording coordination without a control commit or redispatch. Live delivery and the recorded `harness send` path follow under E175

**Closed:** 2026-11-11

**By:** #422 (`d9a61f3d`): the typed `message_send` behind the adopted `coordination.messaging` switch, recorded with credential checks, revision CAS and idempotency, with no dispatch and no control commit. Live delivery and the recorded `harness send` path are E175's, as the row said

*Later notes: `notes.d/E131/`, oldest first (`python tools/register.py show E131`).*

### E133

**Was:** Typed exits that are missing. In verifier mode the projection offers no typed publish after the verifier reports (its decision has `tool: None` while the candidate is `prepared`, though `integration_publish` takes `verification_evidence`). No stage starts from REVIEW_PASSED, VERIFIED, or COMMIT_READY without a candidate, so after a shell ingest or a stopped stage only shell exits remain. The surface map omits REVIEW_PASSED to VERIFY_PENDING and VERIFIED to COMMIT_READY from `uncovered`, so it cannot see this

**Closed:** 2026-11-09

**By:** #402 (`f427fa6c`): REVIEW_PASSED, VERIFIED and COMMIT_READY with no candidate start their stages, and a verifier's report is a `PUBLISH` decision. The states still without an offered exit are pinned in `DEAD_ENDS` in `tests/integration/test_every_state_has_an_exit.py`, a list that may only shrink (the row's note of 2026-11-08); the Lead's exits are E233's

*Later notes: `notes.d/E133/`, oldest first (`python tools/register.py show E133`).*

### E137

**Was:** `integration_publish` can stop STALE_REVISION after its first commit, when another commit lands before it finishes. The ref does not move, but the Ticket stays `publishing`, a second publish is refused with a misleading reason, typed calls are refused, the lease blocks other integrations, and the only exit is shell `aew integrate reconcile`. The result says none of this. Other judgment stages also strand at their last committed step. Suspected, not confirmed: the custody worker's registration, which takes no expected revision

**Closed:** 2026-11-11

**By:** #437 (`9a627a1f`): a stage that stops stale after committing steps keeps its intent for an explicit `resolve` when its continue's rechecks pass, and names the stop; no committed step runs again and a judgment-bearing stage never retries. The publish case was fixed before it; custody registration keeps its locked-transaction contract (the row's note of 2026-11-11)

*Later notes: `notes.d/E137/`, oldest first (`python tools/register.py show E137`).*

### E138

**Was:** Typed calls that end in an implementation defect: 3 DEFECT (`ticket_request_review`, `resolve`, `checkpoint`) and 1 INTEGRITY_ERROR (`checkpoint`), codes only, cause unknown. Any non-AEW error escaping the runner reaches the Lead as `-32603` with no stage result, even if steps committed, and a stage may stay active. First step: record the exception's class where it can be read

**Closed:** 2026-11-11

**By:** #446 (`6c8c3227`): an unexpected failure through the typed Lead surface names the tool, the step, the exception class and a defect id; a runner defect returns a stage result with its committed steps, a failure building the result keeps `-32603` with a bounded typed diagnosis, and the redacted traceback goes to the local defects log (`src/aew/harness/defects.py`)

*Later notes: `notes.d/E138/`, oldest first (`python tools/register.py show E138`).*

### E139

**Was:** Make worker packs true: findings P1 to P5 and P7 of the pack audit, each with a plain guard, plus the refusal a worker gets with no credential and `lead.yaml`'s line on credentials

**Closed:** 2026-11-06

**By:** #333 (`c4874f7b`). P6 is met by E127's system text. Its review's M4 and `_input_summaries` follow-on, in this row's note of 2026-11-06, are E198. The notes on what the Lead is told that were owed here are on E162

*Later notes: `notes.d/E139/`, oldest first (`python tools/register.py show E139`).*

### E142

**Was:** Serve `security-review` and `c-review`, the two skills the role cards already request. They need no card change, and go from unavailable to delivered

**Closed:** 2026-11-11

**By:** #457 (`6baba0dd`): both ship with the other four, labelled unevaluated and split by the pointer rule inside a skill (ADR-0006, amended 2026-11-11); every built-in card's requested skill ships, and a test keeps it so. The split is unmeasured: neither skill has run on a model, and qualification stays owed (E135)

*Later notes: `notes.d/E142/`, oldest first (`python tools/register.py show E142`).*

### E143

**Was:** On the relay route, refuse a launch whose pinned model is of a family the relay's one upstream doesn't serve, read `unverified` when nothing decides; then one allowlist function for the self-test and the run, row 1 recording it, and the check on the launch's status line and network label

**Closed:** 2026-11-06

**By:** #338 (`63cd1ed1`) and #339 (`c11a61ea`). Its first scope, a free-model carve-out, closed unmerged (#336) on the operator's decision of 2026-11-06

*Later notes: `notes.d/E143/`, oldest first (`python tools/register.py show E143`).*

### E151

**Was:** The launch conflict check for concurrent workers' files (`CNI-03.a`, `.g`): at dispatch, compare the new invocation's declared scope with each live invocation's scope and touched paths, and hold or serialize on a conflict, or where a live invocation's paths cannot be established. The check runs again at effect. Other resource kinds stay in HOLD-09

**Closed:** 2026-11-07

**By:** #350 (`600caca9`): the `conflict.files` guard (`FILES_CONFLICT`) holds a mutating implementer's dispatch at `work assign`, a new implementer and every `harness launch` when its declared scope may meet another live Ticket's scope or changed paths, or those paths cannot be read. The default's raise to 2 is F10's and is in (F10's note of 2026-11-07). The review's n2, deriving `OUTSIDE_REGISTRY`, is E371

*Later notes: `notes.d/E151/`, oldest first (`python tools/register.py show E151`).*

### E153

**Was:** Detectors for V3's `check-changes-snapshot` and `model-not-listed` cases. Naming the failing file means running the check, while doctor is structural only and nothing runs at init, so no detector exists. V3's case fails today with "fell back to today's workaround"

**Closed:** 2026-11-08

**By:** #367 (`5f269544`): doctor reads the harness's model list by default, and `aew doctor --run-checks` names what a check writes; both V3 cases are detected

*Later notes: `notes.d/E153/`, oldest first (`python tools/register.py show E153`).*

### E156

**Was:** Refuse a launch that can't work for want of a provider key (`provider_key_missing`), close the Lead's OpenCode `opencode` and `opencode-go` providers, record refused proxy targets in the run record only, and Lead permission tightening

**Closed:** 2026-11-06

**By:** #340 (`e945b3ca`), with ADR-0009's amendment of 2026-11-06. Owed after it: the VM live check, on a keyed, paid model the operator approves for that event; its readiness line, which joins E125 when E125 is built; and the missing reason in `base.LAUNCH_REFUSALS`, E189. `eval/aew_eval/raw.py`'s two "free model" texts were reworded in the change that closed this row

*Later notes: `notes.d/E156/`, oldest first (`python tools/register.py show E156`).*

### E157

**Was:** The Lead writes bounded reports through `report_write`. AEW assigns the id and path, keeps reports apart from evidence, plans, gate inputs and worker packs, and provides an explicit read. The dashboard view was part of the design.

**Closed:** 2026-11-26

**By:** The SYS-40 backend delivery builds the typed tool, report store, Lead summaries, `aew report show` and plain-text backend accessor. The operator assigned the dashboard route, UI and browser verification to the separate frontend build on 2026-11-26. The SYS-40 board records the live Lead and CLI sign-off still owed.

*Later notes: `notes.d/E157/`, oldest first (`python tools/register.py show E157`).*

### E167

**Was:** A `technical_writer` card on the implementer archetype, to write or revise the repository's documentation (never the generated reference), with `technical-writing` in `skills:`; and `technical-writing` in `code_reviewer`'s `optional_skills`, with no separate document-review card. The checks are the project's own, proposed from the map and adopted by the operator

**Closed:** 2026-11-26

**By:** #611, E136's third batch: `technical-writing` ships from AEW's install, labelled unevaluated; the `technical_writer` card extends the implementer archetype with it in `skills:`, and `code_reviewer` offers it in `optional_skills` (ADR-0006, amendment 2026-11-26; the row's note of 2026-11-26). A project's document checks stay its own configuration. No model has run the card: a real run that ends with a document the operator reads is SYS-45's finish line, and qualification stays owed (E135)

*Later notes: `notes.d/E167/`, oldest first (`python tools/register.py show E167`).*

### E171

**Was:** The tool-consent prompt, CAP-1's follow-on: AEW downloads no tool without the operator's consent. The shipped capability record gains `needed`, with a reason naming what degrades without the tool, which the operator's record can override. One consent screen serves every caller: needed tools in full (name, purpose, version, size, source), optional ones as a count until "pick", the choices needed, all, pick or none, Enter only for what the screen names, and no timed default. `aew init` asks on a terminal; the Lead's start asks only when a needed tool is missing and not declined; a new operator-only `aew capability fetch` asks, with its surface-map entry. A worker's launch never asks or downloads, and off a terminal nothing downloads unless a flag names the tools. A "no" is remembered per tool and pinned version and stays visible in `aew doctor` and `next`; every run's record carries each missing tool with a closed reason. With it, E119 §1's seat wording

**Closed:** 2026-11-06

**By:** #343 (`c574068d`): `aew capability fetch` and `aew init --fetch-tool`, one consent screen (`src/aew/capability/consent.py`), and declines remembered and shown in `aew doctor`, and E119 §1's seat wording. Its review's point m8 is E191

*Later notes: `notes.d/E171/`, oldest first (`python tools/register.py show E171`).*

### E180

**Was:** The Lead's MCP server started as a bare `aew lead mcp`, so it ran whichever `aew` was first on the path and the Lead's typed tools failed with only "connection closed"; start it with the Lead's own interpreter and import path

**Closed:** 2026-11-08

**By:** #384 (`039a281e`), with its review's follow-ons on #391. What it does not reach is in this row's note

*Later notes: `notes.d/E180/`, oldest first (`python tools/register.py show E180`).*

### E182

**Was:** The systems generator: `docs/implementation/systems.yaml` and `tools/systems.py check` in the fast lane (PR 1), the rendered board (PR 2), and state read from the code with the N = 12 check (PR 3). Its later work, `serves` once the requirements trace is in the repository and lanes, is E365

**Closed:** 2026-11-25

**By:** #346 (`703afbc4`), #415 (`3df46bfa`) and #421 (`76e1cc64`), with the sign-off state and the lag check on #430 (`5395d072`): its done line holds, so CI fails on an unowned row, a line citation or a count above N. Closed on the operator's decision of 2026-11-25 on the Lead's finish plan ("yes to the recommendations"), which drops serves and lanes from SYS-48's finish line and files them as E365

*Later notes: `notes.d/E182/`, oldest first (`python tools/register.py show E182`).*

### E183

**Was:** The steering text and stop fix, with the `request_confirmation` hide: the steering tool's text and the Lead's say what works; the crawl and walk stop keeps its `CONFIRMATION_UNAVAILABLE` code, names the step, joins the quiet stops and is not notified; `request_confirmation` leaves the steering tool's enum and schema, and `request_raise` stays advertised; comments that promised E7c, E6b or E8b say what is built; and `confirmation_pending` and E7d's three PIC event names leave the notify-event enum

**Closed:** 2026-11-25

**By:** #577: the steering tool's actions derived from one owner (`lower`, `request_raise`), its text, the Lead's system text and raise refusal saying what works, the crawl and walk stop quiet and naming the Lead's step (still kept from the Lead's wake, per QC-1 (c), confirmed by the operator on the PR, 2026-11-25), and the notify-event enum trimmed

*Later notes: `notes.d/E183/`, oldest first (`python tools/register.py show E183`).*

### E184

**Was:** `maps.pack_slices` on for every card: every role's pack carries the bounded structural slice, not only the roles whose context names `codebase_map`. The PR measures each card's added pack tokens and records them, as a record and not a gate: every byte of a pack is paid on every request. Done when every card's pack carries the slice, and the tokens it adds are recorded per card

**Closed:** 2026-11-20

**By:** #378 (`ee3f0737`), #441 (`39de9d9f`) and #480 (`434f8a2a`): every card's pack carries the slice, with each card's added bytes recorded (#378); review items 2, 3 and 5 to 8 (#441); items 1 and 4, the dispatch result's pack without the slice body (`slice_bytes`) and the offer to existing projects, with the switch-on (#480)

*Later notes: `notes.d/E184/`, oldest first (`python tools/register.py show E184`).*

### E185

**Was:** History search for the Lead, on by default: `recall.raw_history_search` defaults on at `aew init`, an existing project is offered it through the shared switch offer, and the Lead reads it through a relayed `aew` command (`RELAYED_READS`, the lock-free committed path), not a typed tool, serving only what the history store holds under its existing redaction, with the refusal inside an invocation kept

**Closed:** 2026-11-27

**By:** #662: `aew init`'s execution template writes `recall.raw_history_search: explicit` (an absent key still reads off); the switch offer's `recall_raw_history_search` row offers an absent key; `aew history search` is in `lead_broker.RELAYED_READS`, and in a non-writer it takes `history_search_committed`; the client refuses inside an invocation before it relays. Tests: a new project has it on, the Lead's relayed read returns what the store holds and nothing unredacted, an invocation is still refused, and the offer takes an existing project. Workers' search stays with E253

*Later notes: `notes.d/E185/`, oldest first (`python tools/register.py show E185`).*

### E189

**Was:** `base.LAUNCH_REFUSALS` lacks `provider_key_missing`, so a supervisor-side refusal for a missing provider key reaches the run's record with no `refusal` field (at `e945b3ca`). Add it to the closed set, or say in ADR-0009 why it stays out. Done when the record of such a refusal carries its reason, or ADR-0009 says why not

**Closed:** 2026-11-08

**By:** #369 (`14b9755f`): `base.LAUNCH_REFUSALS` derives `provider_key_missing` from its owner, `netns.PROVIDER_KEY_MISSING`, so the run's record and acknowledgement carry the refusal; ADR-0009's amendment says so

*Later notes: `notes.d/E189/`, oldest first (`python tools/register.py show E189`).*

### E191

**Was:** `aew init` at a terminal has no up-front way to decline every tool download: `init`'s `--fetch-tool` option taking `none`, recorded as no answer, so the consent screen isn't shown. It grows `init`'s option pin. Done when that option downloads nothing, shows no screen, and leaves each tool unanswered

**Closed:** 2026-11-25

**By:** #460 (`83d68093`): `aew init --fetch-tool none` skips the consent screen and the downloads and leaves each tool unanswered, and a combination with named tools is refused before anything is written; tested in `tests/unit/test_capability_consent.py`, `tests/unit/test_first_configuration.py` and `tests/integration/test_init_first_configuration.py`, with `init`'s surface-map entry (the row's note of 2026-11-11). Closed in the board's lag sweep

*Later notes: `notes.d/E191/`, oldest first (`python tools/register.py show E191`).*

### E193

**Was:** `tests/integration/test_lead_tool.py::test_a_wait_never_holds_the_broker_and_channels_never_bleed` failed once on Windows and passed on re-run. Find the cause; never raise a deadline or add a retry

**Closed:** 2026-11-08

**By:** #370 (`06aa9b71`): the cause was the test, not the product: its 3 s bound timed the requests' own work. The test now checks order (each round answered while the wait is alive), with no clock, no wider bound and no retry, and a new test covers the wait's own timeout. The flake register's `broker-wait-clock` closed with it

*Later notes: `notes.d/E193/`, oldest first (`python tools/register.py show E193`).*

### E194

**Was:** `tests/integration/test_dashboard_maps.py::test_archived_architecture_evidence_never_takes_the_control_lock_or_waits_on_the_index[history_moved]` failed once on Windows: its 10 s wall-clock bound measured 13.3 s under load. Take the wall clock out of the test, bounding what it counts rather than how long it takes; never raise the bound or add a retry

**Closed:** 2026-11-10

**By:** #406 (`4caf8372`): the test asserts what its name says, that the control lock is never taken and every history-index connection waits no longer than `ARCHIVE_WAIT_S`, with no wall clock. The flake register's `archive-maps-clock` closed with it

*Later notes: `notes.d/E194/`, oldest first (`python tools/register.py show E194`).*

### E196

**Was:** Text in the code that no longer holds, in one small PR that changes comments and strings only: `dashboard/reasons.py`'s `AWAITS_ACTION_PROJECTION` ("until" F15.1), `capability/__init__.py`'s docstring (the bind "comes in the next" pull request), `engine/seams.py`'s "empty until ADR-0011's archival", and `surface/contract.py`'s docstring on rows still `DESIGNED`. Each is checked against `main` and reworded to what holds. Done when each says what `main` does

**Closed:** 2026-11-25

**By:** #460 (`83d68093`), with E191: the four texts reworded to what `main` does, in `dashboard/reasons.py`, `capability/__init__.py`, `engine/seams.py` and `surface/contract.py` (the row's note of 2026-11-11). Closed in the board's lag sweep

*Later notes: `notes.d/E196/`, oldest first (`python tools/register.py show E196`).*

### E225

**Was:** Audit AEW's own git wrapper (`src/aew/workspace/git.py`) so that a run launched from inside a git operation (a hook, a rebase) never acts on the wrong repository: the git environment variables a hook sets are cleared, as the test suite's are since #373

**Closed:** 2026-11-12

**By:** #461 (`7e7319c2`): AEW's Git wrapper drops inherited repository-local Git variables before it runs Git, its driver-configuration check included, with explicit per-call settings kept; a regression test runs Git against a target while the parent environment points at a decoy

*Later notes: `notes.d/E225/`, oldest first (`python tools/register.py show E225`).*

### E227

**Was:** Scheduler priority: a field on the Ticket, `critical`, `normal` (the default) or `low`, set at the draft only (the operator, 2026-11-10), and always a Lead judgment, never auto-run. The loop's `select` orders eligible Tickets by priority, then by how many Tickets each unblocks (derived from the dependency graph, never hand-kept), then by id; it starts a `low` Ticket only when no `normal` or `critical` one is eligible. No pre-emption: a critical Ticket waits for the next free slot. The Lead may also start a Ticket itself with `ticket_start`, CAS-checked, so the two can't double-start. `status` shows each Ticket's priority with its reason, and each `low` Ticket's age

**Closed:** 2026-11-10

**By:** #420 (`881bfb97`): the Ticket's priority, set at the draft, and the steering loop's order by it

*Later notes: `notes.d/E227/`, oldest first (`python tools/register.py show E227`).*

### E235

**Was:** `default_binary()` (`src/aew/harness/opencode/adapter.py`) looks for `%APPDATA%\ai.opencode.desktop\cli\<version>\opencode-cli.exe`, but OpenCode Desktop 2.2.6 keeps it in `cli\2.2.6-x64\`, and neither `opencode-cli` nor `opencode` is on PATH, so on such a machine `aew opencode` says there is no OpenCode binary unless `AEW_OPENCODE_BIN` is set

**Closed:** 2026-11-26

**By:** #609 (`42a6ea19`): `default_binary()` reads the pinned version's folder under the Desktop's `cli` folder, named for the version alone (first, the layout before 2.2.6) or for the version, a hyphen and `x64` (`2.2.6-x64`, the one architecture name seen: `DESKTOP_CLI_ARCHITECTURES`), and no other name, so never another version's, a pre-release's or another suffix's (#609's review, M1); the test plants the real folder name with nothing on PATH, and `docs/guides/opencode.md` names it. The Desktop's `Programs\ai.opencode.desktop\resources\` copy was weighed and is not looked for: its folder names no version, so the pin could not choose it, and the row records no path for it. Not run on a Windows machine with the Desktop installed: the folder name is the row's. `tests/unit/test_opencode_units.py`

*Later notes: `notes.d/E235/`, oldest first (`python tools/register.py show E235`).*

### E236

**Was:** `tests/unit/test_dashboard_client.py::test_the_probes_token_fails_naming_its_mismatch_and_what_held_the_port` fails on a Windows host (build 26300) whose `netstat -ano -p TCP` shows no `LISTENING` row for the process's own listener, though it answers requests. CI's Windows passes. The E75 diagnostic loses its listener row on such a host, so the fix is the diagnostic saying so, with the test holding that, not a skip

**Closed:** 2026-11-08

**By:** #383 (`002b2c9a`): the diagnostic says the netstat table has no `LISTENING` row for the port though something answered (`NO_LISTENING_ROW` in `tests/helpers/dashboard_client.py`), and the test holds that without a skip

*Later notes: `notes.d/E236/`, oldest first (`python tools/register.py show E236`).*

### E241

**Was:** The worker's route has no size check: `src/aew/cli/work_commands.py` calls `bridge.call` with none, so an oversized request there should still give the false "bridge closed" refusal that #388 fixed for the Lead's route

**Closed:** 2026-11-26

**By:** #610 (`31c9e598`): reproduced (an oversized `aew submit` inside a run answered `STALE_AUTHORITY`, "the AEW bridge closed during the request"), and fixed in the one place every route passes: `bridge.call` refuses a request over `bridge.MAX_REQUEST` before sending (`USAGE`, reason `request_too_large`, with its size and the limit), so the worker's commands and the typed tools get it too (the typed client reports it as `INVALID_ARGUMENTS` with the reason, size and limit, on #610's review), and the Lead's own check takes its size from the same encoder (`bridge.request_bytes`). `tests/unit/test_harness_units.py`

*Later notes: `notes.d/E241/`, oldest first (`python tools/register.py show E241`).*

### E247

**Was:** `ProcessTree.active()` on POSIX treats a group holding only a zombie as alive, so a `close()` caller with an unreaped `Popen` for a tree member waits its full timeout

**Closed:** 2026-11-26

**By:** #608 (`2ddfa1fd`): checked, and it was wrong on Linux, where `killpg(pgid, 0)` succeeds while an unreaped zombie holds the group, so `close()` and `survivors()` waited their whole bound and `survivors()` named the zombie. `active()` now reads the group's members from `/proc` and counts only one that runs. Another POSIX still answers 1 while the group exists (AEW runs on Linux and Windows). `tests/unit/test_process_tree.py`

*Later notes: `notes.d/E247/`, oldest first (`python tools/register.py show E247`).*

### E251

**Was:** A printed `aew manifest adopt` runs as printed: the switch offer's review counted 21 printed mentions in 8 files of `src/aew` that name it with no `--expect-rev` or `--reason`, some with a path missing `.aew/`. Each gets them, and a test follows each printed line to its outcome. The switch offer fixed its own

**Closed:** 2026-11-10

**By:** Absorbed into E336, docs and printed commands, which carries its work (the register PR of 2026-11-10)

*Later notes: `notes.d/E251/`, oldest first (`python tools/register.py show E251`).*

### E259

**Was:** Drop the unread `project.profile` field: `aew init` writes `base` (`src/aew/knowledge/manifest.py`) and `project.schema.json` declares it, but nothing reads it

**Closed:** 2026-11-12

**By:** #459 (`a3efc570`): `aew init` no longer writes `project.profile`; an existing `aew/project/v1` manifest that carries it still loads, with no migration

*Later notes: `notes.d/E259/`, oldest first (`python tools/register.py show E259`).*

### E293

**Was:** V-01's profile for the built structural maps (`src/aew/maps/`): it says which capabilities V-01 supports, holds the built code against A-14's obligations, and fixes any divergence. The structural record claims only repository shape, tracked paths, language and build descriptors and declared candidates drawn from the exact source it read, never runtime behaviour, call relationships, project intent or owner approval. Each map names its exact source revision, its generator and ruleset version, every input it actually read and what it left out, and its own digest or producer name counts as a claim, not proof. The Git-objects reader treats repository content, Git configuration, hooks, symlinks and LFS or submodule references as untrusted, never silently runs repository-controlled code, and runs any such code only under ADC/HEB authority. The at-use freshness check compares the recorded inputs and tracked paths with the work's source basis, and says unknown or partial, never current, when it cannot compare; a pinned historical slice stays usable for labelled navigation without being called current. The pack slices keep to their scope cut and row bounds, never the whole map, graph or history in every prompt, declare their bounds and omission counts, never let an omission caused by a cap be read as an absent project element, and name the explicit path for wider investigation, with its cost bound, its sources and how it fails made visible. The profile names, in P01-34's terms, the capabilities V-01 supports (structure, with orientation through the pack slices, per P-DEC-01) and the source and deployment limits it supports them at, and says that an absent map degrades to direct source reads and usable work, not to false success or a refusal. For the rest it states how far V-01's maps go, and builds what V-01 needs: each orientation names its work revision, source basis and recipient, and a map selected for one checkout never passes as current for another; a role sees only what it is authorized for, and an empty answer covers only what was searched and what that role may see; a map never calls a mutable governing fact current on its own timer, and consumers reconcile changed inputs before relying on them; making, selecting or reading a map authorizes nothing, and repository text inside a map stays inert data. Every map is labelled `AGENT_REACHABLE_DERIVED`, with no protected producer and no deterministic-class upgrade, and the Lead's selection is stated as no shared qualified selection, with local maps and at-use recomputation kept available. Done when the profile is written down and names V-01's supported capabilities with the source and deployment limits it supports them at, each qualified obligation has a test that holds on the built code (or the fix that makes it hold), each piece the row builds for the stated obligations (the orientation naming its work revision, source basis and recipient; scoped empty answers; no map calling a mutable fact current on its own timer; maps authorizing nothing) has a test that holds on the built code, and each stated obligation says how far V-01 meets it

**Closed:** 2026-11-25

**By:** #567 (`2962f12e`): V-01's maps profile, `maps-v01-profile.md`, holds each obligation the row routes against the code with the test that holds it, and the divergences are fixed. Its stated limits are owned elsewhere (F20.8's dashboard routes; P01-11's recomputation; F15.8's typed map reads), and its review's follow-ons (m1, n2 to n4) ride F15.8's mapping series, PR A (E293's note of 2026-11-25)

*Later notes: `notes.d/E293/`, oldest first (`python tools/register.py show E293`).*

### E326

**Was:** The revision check's PR 1, specs, request ids and the missing guards: one spec per engine operation, naming its class (A, the engine's guards decide; B, the caller sends the named item's prior value; C, the caller sends the digest of the content shown) and its binding, with a coverage test over every commit site; a request-id store, where the same key with the same arguments returns the first result and different arguments are refused; the single-active guards that are missing (one active reviewer and one active verifier per Ticket slot, one active parent verifier); and `plan.adopt` comparing the evidence's sha with the accepted record's. It only adds checks

**Closed:** 2026-11-11

**By:** #438 (`e43304e1`): a revision class and binding declared for each of the 65 checked control operations, with its coverage test; optional request ids for the six create operations, committed with their effects; the single-active reviewer and verifier guards per Ticket card and the parent verifier's; and `plan.adopt` comparing the proposal's sha with the accepted record's

*Later notes: `notes.d/E326/`, oldest first (`python tools/register.py show E326`).*

### E327

**Was:** The revision check's PR 2, the C bindings, optional until the switch-on (E329): `work.gate_replace` and a gate's waiver bind the gate context shown; `manifest.adopt` compares the bytes the operator saw, which closes the switch offer's race; and the authority attribution fix, where `authority accept` stops defaulting `decided_by` to the Lead and `authority reject` records who decided. Its test: `test_an_approval_never_pins_content_the_approver_was_not_shown`

**Closed:** 2026-11-14

**By:** #464 (`46b06058`): optional approval bindings for the class-C operations, checked inside the transaction; `manifest.adopt` compares the policy bytes offered to the operator, the switch offer's path included; `authority accept` and `reject` record who decided, with no default to the Lead. The project-wide revision check stays in force until E329

*Later notes: `notes.d/E327/`, oldest first (`python tools/register.py show E327`).*

### E328

**Was:** The revision check's PR 3, the B bindings and `CHANGED_SINCE_READ`: every `work.transition`, move, promote, staff, launch, `integrate.defer`, `integrate.requeue` and `steering.lower` carries the prior value its caller read, with a two-writer test for each. A refusal is `CHANGED_SINCE_READ`, naming the item, the field, the expected and current values, and the commit or record that changed it. Lead and loop callers are prefilled from their last result; at the operator's terminal the command reads the value itself, so no operator flag becomes required

**Closed:** 2026-11-20

**By:** #488 (`ae1dc628`): optional prior-value bindings for the eight class-B operations, compared under the control lock, with `CHANGED_SINCE_READ` as the one changed-since-read refusal (the class-C one folded into it), a two-writer test per operation generated from `CONTROL_OP_SPECS`, and Lead and loop callers prefilled. `expect_rev` is unchanged; E329 makes the bindings required

*Later notes: `notes.d/E328/`, oldest first (`python tools/register.py show E328`).*

### E329

**Was:** The revision check's PR 4, the switch-on: every B and C binding becomes required, and a B or C operation without its binding is refused; the project-wide compare is dropped at every site; `expect_rev` is removed outright (the operator, 2026-11-25); open stage intents are migrated; the amendments the ruling lists land in the same PR; and the vertical's `revision_args` and `stale_retries` are 0

**Closed:** 2026-11-27

**By:** #596 (`2db9b762`): every class B and C binding required, the project-wide compare dropped, `expect_rev` removed from the public Python, CLI and tool arguments, open stage intents migrated by `aew migrate`, and the amendments landed (`notes.d/E329/`). The vertical re-measure on `main` at `8c85f377` (V-01 burn-down, C4) showed `revision_args` and `stale_retries` at 0 in all 8 cases the alpha reads, where `revision_args` was 7, 9, 4 and 99 at `f848983e`; each case ran once

*Later notes: `notes.d/E329/`, oldest first (`python tools/register.py show E329`).*

### E330

**Was:** Seat resume: `aew opencode` resumes a held seat with a new seat operation, distinct from takeover. It applies only when the seat was taken by `aew opencode` (the seat records the acquisition's kind, host and user), on the same host and user, the old session's recorded process is gone, no handoff is pending, and the caller is not inside an AEW session, is not a non-writer process and has a terminal. It moves to a new generation with the old credentials revoked, carries the active invocations so no worker is killed, and records a `seat_resume` decision naming the operator, both generations, what was carried and the processes left. A typed-back code is asked once, only when invocations are carried or processes are left, and it names each. A live other Lead, a seat not taken that way, another host or user, a pending handoff or a failed check refuses, naming the holder and `aew lead takeover`. With it: `aew opencode` takes a vacant seat without `--acquire`, and the typed-token route stays when `AEW_LEAD_TOKEN` is set or a flag asks for the hidden prompt; and the vertical driver's `reopen()` starts `aew opencode` on the held seat, so resume takes it, where the alpha verdict fails the takeover branch and the strict instrument keeps it as its counted fallback. The amendments (ADR-0005's resume paragraph, ADR-0009's held-seat lines, and the flagless start's, which the designer words) land with it

**Closed:** 2026-11-12

**By:** #447 (`a41a0866`): plain `aew opencode` takes a vacant seat or resumes an eligible held one on the same host and user, carrying the active invocations, with one terminal confirmation when work is carried or processes are left; the vertical driver starts it on the held seat; the E330 amendments of ADR-0005 and ADR-0009

*Later notes: `notes.d/E330/`, oldest first (`python tools/register.py show E330`).*

### E332

**Was:** `aew check run` names the paths a check changed: a check that changes its own snapshot is answered today with `mutated_inputs: true` and `result: inconclusive` alone, so the worker cannot tell what to restore, the Lead what changed, and the operator is never told. The result names the changed paths and says what to do

**Closed:** 2026-11-11

**By:** #427 (`b2a7a287`): `aew check run`, on both the worker bridge and the direct route, returns `changed_paths` (tracked first, up to 20 in all) and a message that says what to restore and how to keep the check from writing, when a check changed its own inputs

*Later notes: `notes.d/E332/`, oldest first (`python tools/register.py show E332`).*

### E333

**Was:** The moved-head conflict refusal names the commit, its subject and the path in its message, so a reader can tell what moved the head without reading the history

**Closed:** 2026-11-11

**By:** #434 (`5258cdb1`): moved-head publish refusals keep `STALE_CANDIDATE` and name the new head by its sha, its quoted subject and the count of commits, and a conflict refusal names its paths and their total (`head_subject`, `commit_count`)

*Later notes: `notes.d/E333/`, oldest first (`python tools/register.py show E333`).*

### E334

**Was:** A check's own caches (`__pycache__`, `.pytest_cache`) never change its snapshot, or first configuration excludes them (U14). Today the gate counts them as a change and refuses with GATE_UNSATISFIED, and the vertical's operator clears them by hand: the one fallback that is a product question with no row

**Closed:** 2026-11-14

**By:** #463 (`c2c11c78`): `checks.<id>.caches` declares a check's caches, which leave the working snapshot, `changed_paths` and the Ticket commit, with tracked paths and `include_ignored` taking precedence; adoption refuses a pattern that would hide project paths; the starter kit declares pytest's caches and the vertical's U14 fallback is gone (ADR-0002, amendment of 2026-11-11). The quick check's remaining nit on the long-pathspec test is E370

*Later notes: `notes.d/E334/`, oldest first (`python tools/register.py show E334`).*

### E335

**Was:** The action projection states each decision's owner, so the acceptances that are the Lead's by design (review evidence and verification) are taken by the Lead and not asked of the operator. Today the projection has no owner field, so the Lead asks every decision and the vertical's exact-decision check fails

**Closed:** 2026-11-26

**By:** #597: every decision states its `owner`, one per decision kind, read from one table of primitive owners (`aew.owners.PRIMITIVE_OWNERS`), and one the table does not state is the operator's; the review and Ticket-verification acceptances are the Lead's and the scripted Lead takes them. `test_decision_owners` pins E350's four gaps; E351 is the plan's own kind

*Later notes: `notes.d/E335/`, oldest first (`python tools/register.py show E335`).*

### E337

**Was:** A provider key without a per-shell export, Linux first: a worker on the relay route (`proxy_only`, Linux) may spend the operator's stored OpenCode API-key login for its pinned provider when the policy's `provider_env` names that provider's key variable (the operator's consent for each provider) and the provider's upstream is the built-in one. A usable export where AEW launches wins; otherwise the engine's readiness check and the supervisor read the store on the host, read-only and bounded, and the key goes only to the run's relay, never to the sandbox, a harness configuration, the launch contract, a record, a log or an error. Never off the relay route, never to an upstream override, never a second credential after an upstream rejects one, never a write, and never a refreshing (OAuth) login. `aew doctor` and each launch record name the source, never the value. Each of the designer's seven custody conditions is a planted case with an ablation; a certificate-only provider makes no store read. ADR-0009's dated amendment, the login docstring, the OpenCode guide, the quickstart and init's `next` land in the same PR

**Closed:** 2026-11-11

**By:** #440 (`35388ef1`), with its follow-ons on #449 (`daf41fcc`): a contained Linux OpenCode worker on the relay route uses its provider's stored API-key login through the built-in upstream, a usable export first, and `aew doctor` names the source, never the value. Windows custody is E341; which usage pot a worker draws from is E354 and E355

*Later notes: `notes.d/E337/`, oldest first (`python tools/register.py show E337`).*

### E351

**Was:** Plan approval as a projection decision kind: `plan` (W01, W02 and W16, `DECIDE_WORK_PROPOSAL`, protected by G3) is not a kind the action projection emits today, so E335's owner table has no row for it. Its own decision kind, with its owner, is this row

**Closed:** 2026-11-26

**By:** #628: a proposed plan revision that `plan accept` would take now is the operator's `PLAN` decision (the kind's name is the operator's ruling of 2026-11-26, Q8), with `plan accept` bound to the plan's SHA-256 as its `cli_fallback` and the operator's confirmation command as `ask_operator`; the steering loop stops on it as the operator's. The wire action is E390, the typed accept E163

*Later notes: `notes.d/E351/`, oldest first (`python tools/register.py show E351`).*

### E354

**Was:** Which usage pot a worker draws from, PR 1, tightenings only: the stored-login resolver moves to `login.py` and reads one provider's deciding row, with name-only refusal causes and no path in its message; an unreadable store is retried within a named bound, then answered 503 `credential_unreadable`, not 401; a resolve-mode relay refuses any target outside its upstream's path prefix; and the Lead's refreshing login is relayed only to its built-in upstream, never to an override

**Closed:** 2026-11-11

**By:** #453 (`739f3a5c`), with the dated ADR-0009 amendment. E355 is the usage pot's PR 2

*Later notes: `notes.d/E354/`, oldest first (`python tools/register.py show E354`).*

### E361

**Was:** Body-level operation scope for the provider relay: a request's body is held to the provider's allowed operations as its path already is, so a field outside them is refused unless the provider's profile opts that field in, per provider and per field, in the policy the relay is started from, never by a request or the sandbox. A refusal names the field, is recorded `refused`, and sends nothing upstream. Inspecting the body before anything is sent means reading it whole within the relay's body bound (`relay.MAX_BODY`), where today it is streamed; that bound times the concurrency bound is the memory the change can cost, and its pull request states how it holds it. It also carries the client-reset follow-on of #542's quick check (m6): a client that resets its connection mid-body is recorded `refused` (`incomplete`), not `unknown`

**Closed:** 2026-11-25

**By:** #551 (`30048210`): the relay reads a model call's body whole within `relay.MAX_HELD` and refuses a field of `relay.BODY_FIELDS` or a tool the client does not run (403 `body_field_not_permitted`, recorded `refused`, nothing sent), unless `containment.network.relay_body_fields.<provider>` in the adopted policy opts it in; and a client reset mid-request is recorded `refused` (`incomplete`), #542's m6. The review's m7, pinning the providers' request surfaces, is E372

*Later notes: `notes.d/E361/`, oldest first (`python tools/register.py show E361`).*

### E362

**Was:** The containment self-test runs on a host whose kernel has no IPv6: `attempt()` in `src/aew/harness/containment/probe.py` creates its socket before its `try`, so on such a host `socket.socket(AF_INET6, ...)` raises EAFNOSUPPORT out of the probe, the self-test fails, and every contained launch with a network of its own (`proxy_only`, the default, or `isolated`) is refused `CONTAINMENT_UNAVAILABLE` (fail closed); a `shared` network never runs that probe. `socket.has_ipv6` is a build flag, not the kernel's. The probe should record EAFNOSUPPORT for that route, the true answer (no IPv6 route out), which the host-side judge already accepts for `direct6`; with a test

**Closed:** 2026-11-24

**By:** #549 (`39f68d7b`): the probe's `attempt()` creates its socket inside its handled region, so a kernel without IPv6 records EAFNOSUPPORT for `direct6`, which the host's judge accepts; the test is `test_a_host_without_ipv6_records_no_ipv6_route_and_still_passes_row_1`

*Later notes: `notes.d/E362/`, oldest first (`python tools/register.py show E362`).*

### E366

**Was:** The plan assessor's pack says what is true at its scope: the reviewer archetype's text fitted to the scope it is rendered at (`plan_assessment` and observation), with a pack-truth test of scope fit

**Closed:** 2026-11-26

**By:** #594: the archetype's text is scope-neutral, `knowledge.context._scope_duties` adds each scope's duties only where the pack delivers their input, and `test_pack_truth`'s scope-fit guard holds it. Parent scope, outside the row, gained only the change duty for the child diffs its pack carries, on #594's review (m1) (`notes.d/E366/`)

*Later notes: `notes.d/E366/`, oldest first (`python tools/register.py show E366`).*

### E375

**Was:** The scripted Lead's steering-on policy in the vertical UAT (cluster C6 of the V-01 burn-down, `docs/implementation/v01-burn-down.md`): it called a wait the projection marks `woken`, and took a self-clearing BLOCKED loop stop as a decline, so each steering-on V1 and V2 case counted `mechanical_calls`

**Closed:** 2026-11-26

**By:** PR #627: with steering on, the scripted Lead ends its turn on a `woken` wait until a wake reaches the fake TUI's session on the Lead's server or the operator speaks, and takes a BLOCKED stop as a decline only once its blocker still stands after the run ends, read with the loop's own selection; `vertical-uat.md` §2 and §3 amended with the operator's answers to the plan's Q1 and Q10 (2026-11-26). `mechanical_calls` fell from 5, 5 and 4 to 0 in the steering-on V1, V2-exit and V2-kill cases

*Later notes: `notes.d/E375/`, oldest first (`python tools/register.py show E375`).*

### E376

**Was:** V2's reopen reaches the seat resume: the vertical's offline world settles AEW's tool offers before the first open, as a setup fixture that is recorded and never counted (the operator's answer to the plan's Q5); the seat-resume code still counts under `pin_reentries` (cluster C7 of the V-01 burn-down, `docs/implementation/v01-burn-down.md`)

**Closed:** 2026-11-26

**By:** PR #603 (`1b854d6b`): `scripted_operator.settle_tool_offers` answers the consent screen before the first open from the owner (`consent.ask`), each decline recorded as a `setup_fixture` and never counted, and `vertical-uat.md`'s setup boundary quotes the ruling. In its vertical run at `637bc652` the five fresh-terminal reopens reached E330's seat resume with no takeover; they still fail strict on other clusters, among them C12's fallbacks and C1 to C4's counters. Whether the alpha gate now passes is for a rerun of the vertical to confirm

*Later notes: `notes.d/E376/`, oldest first (`python tools/register.py show E376`).*

### E377

**Was:** The scripted Lead's first words are the readable text of `resume`: the MCP result's `content[0].text`, not only `structuredContent` (cluster C8 of the V-01 burn-down)

**Closed:** 2026-11-26

**By:** PR #603 (`1b854d6b`): the scripted Lead keeps the MCP `content` text and takes its first words from the readable head, never the JSON. The rendered resume names T-0001 through its run line in the vertical world, so no product gap was found; a Ticket assigned with no harness run is named only through its runs or decisions, recorded on #603 as an observation

*Later notes: `notes.d/E377/`, oldest first (`python tools/register.py show E377`).*

### E384

**Was:** `aew doctor` has a seat row: a Lead seat held by a session that is no longer running is a WARN naming the dead session and the fix (plain `aew opencode` resumes it, E330; a takeover where resume is refused), and the vertical's `V3_HELD` cites this row instead of G3-C (cluster C14 of the V-01 burn-down, `docs/implementation/v01-burn-down.md`)

**Closed:** 2026-11-27

**By:** #640: doctor's `lead-seat` row, judged as resume judges the seat (one `resume_refusal` that resume and the row both read), PASS while the holding OpenCode session runs and WARN naming it, plain `aew opencode`, and the takeover once it is gone; no row for a vacant seat or one whose process this terminal cannot judge (another host or user, or inside a contained Lead's or a worker's sandbox). Strictly additive, pinned: every other doctor row and verdict is unchanged. The vertical's V3 stale-lead-session case now names cause and fix and stays red only on the open fallback (C12)

*Later notes: `notes.d/E384/`, oldest first (`python tools/register.py show E384`).*

### E385

**Was:** The #213 reconstruction sees the contained TUI's diagnostics: its children directory, which the autopsy names in the scripts directory, was outside the contained Lead's writable roots, so the TUI's childdiag events were lost with the sandbox (cluster C15 of the V-01 burn-down, `docs/implementation/v01-burn-down.md`; the fix STG-13's note of 2026-10-30 tracked)

**Closed:** 2026-11-26

**By:** PR #602 (`e58ffdb1`): the offline world's `containment.writable` fixture holds the test's children directory while an autopsy session runs, and the G3-213 vertical case passes on its unchanged assertions. Filed and closed by the V-01 burn-down PR (#601), which merged second

*Later notes: `notes.d/E385/`, oldest first (`python tools/register.py show E385`).*

### E386

**Was:** The forced kill's own refusal is not the Lead's: in V2's forced case, the call in flight when the test kills the session mid-stage (`ticket_start`, refused `BROKER_UNREACHABLE`) was counted under the Lead's `refusals` (cluster C16 of the V-01 burn-down, `docs/implementation/v01-burn-down.md`)

**Closed:** 2026-11-27

**By:** PR #636: the scripted operator tells the ledger which Lead session it killed and how many of its calls were already recorded, and the ledger records the first call that session records after the kill, when it is refused `BROKER_UNREACHABLE` and no other call follows it, as the scenario's (`killed_in_flight`, shown in the summary) instead of counting it under `refusals`; any other code, any other session, or a call the killed session made after it still counts (`vertical-uat.md` §4's `refusals` row amended). The re-measure of 2026-11-27 (`f848983e`) did not observe the refusal, so no counter moves today

*Later notes: `notes.d/E386/`, oldest first (`python tools/register.py show E386`).*

### E387

**Was:** The vertical's offline world stays offline under `aew doctor`: its `provider-relay` rows sent the world's synthetic OpenCode login to the real provider host, which answered HTTP 401, in every V3 case (cluster C17 of the V-01 burn-down, `docs/implementation/v01-burn-down.md`)

**Closed:** 2026-11-27

**By:** PR #635 (`1dfa6418`), test-only: the offline world (`scripted_operator.new_world`) starts its own provider, a loopback listener closed with the lab, and its `containment.network.upstreams` fixture names it as the upstream of every provider AEW knows an address for, so doctor's and init's relay probes of the world's login are answered there (HTTP 200) and no offline case reaches a real host. `aew doctor` itself is unchanged. `test_the_offline_worlds_doctor_never_sends_its_login_to_a_real_provider_host` proves it; the V3 and V1 verdicts are as on `main`

*Later notes: `notes.d/E387/`, oldest first (`python tools/register.py show E387`).*

### E388

**Was:** The Lead's `resolve` decisions name their judgment inputs: RESOLVE_STAGE and DISPOSE_FINDING, DISPOSE_CLAIM and DISPOSE_ANOMALY carried `arguments` with no `choice` and no `rationale`, so a Lead that called the typed `resolve` with exactly what the projection supplied was refused and fell back to the shell

**Closed:** 2026-11-27

**By:** PR #630: each decision whose call is `resolve` names `judgment_inputs`, the fields the `resolve` schema requires that its arguments leave out: the choice, offered as the choices that run the decision's primitives (`contract.RESOLVE_CHOICE_PRIMITIVE`, through `projection.DECISION_PRIMITIVES`), and the rationale, as the schema's own field; REPLACE_GATE and ADD_SCOPE name their rationale the same way. The result schema accepts the field, the readable next step names what to add, and the scripted Lead writes a rationale input in its own words (`vertical-uat.md` §2 amended). Whether the steering loop's own running stage is offered at all stays E374's (Q9)

*Later notes: `notes.d/E388/`, oldest first (`python tools/register.py show E388`).*

### E389

**Was:** Refine F19, the evaluation instrument, with the ProjectArchitect research plan's concepts: merge the good parts of the plan into F19's architecture and modernise F19 where needed, so that one instrument measures the value of AEW's features. Not a second evaluation system beside F19. A proposal comes first, read-only, and nothing is built from it until the operator has read it. Its inputs are the plan (judging a brief by what its recipient then achieves, its C1; its experiments A, brief effectiveness, B, question-scoped retrieval, and C, continuation) and R0, whose fixture lists, accounting and decision criteria are candidates and not a plan of record. Concepts only: no ProjectArchitect code, prompts or runtime. Done when the proposal is adopted and F19's plan and rows carry the result, or the operator refuses it and a note on this row gives the reason

**Closed:** 2026-11-26

**By:** Closed into F19 as F19's feature-cell backlog, where its work continues (the operator, 2026-11-26: "Yes to all 7 on the F19 proposal"; the second of the Lead's seven questions was "E389: close it into F19 as F19's feature-cell backlog, or keep the row? I recommend closing it into F19, which matches what you said about not having two systems.", so the yes is to the Lead's stated recommendation). Delivered: [the F19 refinement proposal](../research/f19-refinement-proposal-2026-11-26.md) (research, not adopted; ledger FRP), filed and answered in part, not adopted. What the operator decided and what stays open are in F19's note of 2026-11-26

*Later notes: `notes.d/E389/`, oldest first (`python tools/register.py show E389`).*

### E396

**Was:** A source-research skill, the `researcher` card's one foundational skill. The Lead suggests it cover: finding and preferring primary sources; naming the subject, its version and the source for every conclusion; provenance, so a reader can find the source again; and stated uncertainty where the sources are silent or disagree. `researcher` holds no skill in `skills:` until it exists, and takes it there when it ships. The operator has it created ("so I can have them created"), and it reaches the repository as a candidate with its public-text check

**Closed:** 2026-11-27

**By:** PR #643 and ADR-0006's 2026-11-27 delivery amendment. `source-research` 0.1.0 ships as the `researcher` v3 foundation, from the public text reviewed in #642. The card retains optional `empirical-evaluation`.

*Later notes: `notes.d/E396/`, oldest first (`python tools/register.py show E396`).*

### E397

**Was:** A general implementation skill, the `engineer` card's one foundational skill, replacing `test-design`, which it holds in the interim. The Lead suggests it cover how an implementer proceeds whatever the language: reading the Ticket, the plan and the scope before editing; specifying the behaviour with an executable check; changing incrementally and running the cheapest relevant check; stopping on a new failure; and self-review of the diff against the plan. When it ships, `engineer` requests it and offers `test-design` again. The operator has it created ("so I can have them created")

**Closed:** 2026-11-27

**By:** PR #643 and ADR-0006's 2026-11-27 delivery amendment. `general-implementation` 0.1.0 ships as the `engineer` v6 foundation, from the public text reviewed in #642. `test-design` returns to the optional list.

*Later notes: `notes.d/E397/`, oldest first (`python tools/register.py show E397`).*

### E398

**Was:** A standalone plan-review skill, the `plan_assessor` card's one foundational skill, replacing `adversarial-review`, which it holds in the interim. It is split from `adversarial-review`'s plan-review reference, so an assessor does not load the code-review procedure to reach it. The Lead suggests it cover judging a plan before the work starts: whether the plan meets the requirement, its interfaces, dependencies and order, its risks and escalation triggers, and whether its tests and verification can show the work done. When it ships, `plan_assessor` requests it. The interim has a known gap: `adversarial-review`'s core steps 5 and 6 need execution a plan assessor lacks, and no run has checked how an assessor behaves with it. The operator has it created ("so I can have them created")

**Closed:** 2026-11-27

**By:** PR #643 and ADR-0006's 2026-11-27 delivery amendment. `plan-review` 0.1.0 ships as the `plan_assessor` v4 foundation, from the public text reviewed in #642. The assessor uses its existing read-only operations and needs no execution.

*Later notes: `notes.d/E398/`, oldest first (`python tools/register.py show E398`).*

### F1

**Was:** Hot and cold control state (archival of terminal records)

**Closed:** 2026-10-03

**By:** ADR-0011 implemented: P1 #15, P2a #17 (cold-store core), P2b #18 (archival), P2c #20 (history surface and audit), P2d #21 (migration), P3 #24 (acceptance gate)

*Later notes: `notes.d/F1/`, oldest first (`python tools/register.py show F1`).*

### F2

**Was:** Real filesystem containment (protected writable roots, enforced by the OS)

**Closed:** 2026-10-03

**By:** M4-B: a bubblewrap sandbox per run, built from the role (exhaustive table, fail closed), applied by the run's process tree to every spawn and to its checks; run-private git state with the real metadata read-only; a launch self-test on the exact layout; truthful labels (filesystem integrity only; the host stays readable; network not provided). The designer's open questions settled as built: agents run no git write commands (the metadata is read-only), reviewers and verifiers get read-only source, network containment is not provided. ADR-0009, M4-B amendment; `m4-ambiguity-report.md`, "M4-B as built"

*Later notes: `notes.d/F2/`, oldest first (`python tools/register.py show F2`).*

### F10

**Was:** Mutating concurrency above 1: integration queue, merge revalidation

**Closed:** 2026-11-26

**By:** #65 (M4-D3: the queue, its lease and custodian), #77 (M4-D4: the one rebuild, disposition, defer, requeue and reorder), #91 (M4-D5: checks validation), #380 (`mutating_concurrency: 2` for a new project) and #407 (the switch offer for an existing project, which replaces the `gates.yaml` migration): the remaining scope of the hold match (`2026-11-06-operator-hold-match-batches.md`), which restored it from HOLD-06, the raise to 2 with that migration, is done (F10's notes of 2026-11-07, 2026-11-08 and 2026-11-26). The real run with two mutating workers stays SYS-39's sign-off (the operator, 2026-11-26)

*Later notes: `notes.d/F10/`, oldest first (`python tools/register.py show F10`).*

### F11

**Was:** Dynamic scheduler

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Its held work, the Workflow Contract's dynamic scheduler (READY/BLOCKED dependency transitions and bounded concurrency), is built in its parts: the transitions, the mutating and non-mutating concurrency caps, and automatic start of ready Tickets under RUN by R-DEC-04

*Later notes: `notes.d/F11/`, oldest first (`python tools/register.py show F11`).*

### F12

**Was:** Workbench capability manifests, resolver, provider health in `doctor`, an MCP adapter over the Engine API

**Closed:** 2026-10-24

**By:** absorbed into STG-15

*Later notes: `notes.d/F12/`, oldest first (`python tools/register.py show F12`).*

### F13

**Was:** Capability discovery and progressive disclosure: an Effective Capability Manifest per invocation that keeps available, authorized and active apart; lazy expansion from L0 awareness to L3 exact schema; adapters advertising harness-native capabilities (sandbox, compaction, native review or orchestration, resume); skills that name abstract capability classes; manifests and schemas recorded by reference and hash; a context-economy acceptance test (a large, unrelated MCP server must not inflate baseline context)

**Closed:** 2026-10-24

**By:** absorbed into STG-15

*Later notes: `notes.d/F13/`, oldest first (`python tools/register.py show F13`).*

### F15

**Was:** Lead workflow efficiency: stage commands named for the Lead's judgment (`draft`, `start`, `request-review`, `request-verification`, `prepare`), each a guarded sequence of existing operations with its own durable records, returning completed steps, revision, runs and a typed next action; publish stays a separate decision; exit-code instrumentation of the command log; a paired replay against the M3 dogfood baseline

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): The stage commands are built, and the trace keeps them as serving these five (the same claim serves AEW-FR-32.d only in part, through expect_rev, with the rest closed by A-46)

*Later notes: `notes.d/F15/`, oldest first (`python tools/register.py show F15`).*

### F15.1

**Was:** The typed Lead surface's read-only and transport slice (typed Lead surface v0.2 §3 to §5, §7, §8, §11's M4-D row): the catalog and runner, `lead.tool`, the `aew-lead` MCP transport, the query tools, `harness_wait`, `checkpoint`, `aew lead tool`, surface profiles, conformance and the `lead_mcp` channel

**Closed:** 2026-10-06

**By:** PRs #88, #93 and #95. #88 the contract: `aew.surface` (the v1 catalog with the stages designed and refused, the effective class, one runner, a tri-state `ActionProjection` with availability, callability and auto-run eligibility kept apart), `schemas/surface.schema.json` with A3's `policy_binding`. #93 the broker: `lead.tool` (cooperative, so a typed wait never holds the broker), the fail-closed Lead reachability classification, the recovery-only `cli` escape and `aew lead tool`. #95 the transport: `aew lead mcp` (no credential, no direct mode, never an engine), the Lead projection and probe against the pinned 2.0.18 (MCP timeouts in ms, default 12 h; tools named `<server>_<tool>`). Still open for F15.2: TLS-07, TLS-16 (`ticket_draft` equivalence), TLS-26, TLS-28; for E18: TLS-25's dashboard half

*Later notes: `notes.d/F15.1/`, oldest first (`python tools/register.py show F15.1`).*

### F15.2

**Was:** Governed mutating stages: the `StageIntent` journal (hot while active, cold when terminal), the policy/dependency digest and `STALE_POLICY`, effective-class promotion, queryable transition and ingest guards, policy-resolved review and verification card sets, `ticket_draft`/`ticket_start`/`ticket_request_review`/`ticket_request_verification`/`ticket_prepare` as governed stages, the typed `integration_publish` decision tool, stage/primitive equivalence tests and a live OpenCode 2.0.18 MCP spawn check

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): The row's Work is built: the StageIntent journal, STALE_POLICY on legality drift, the queryable guards, the governed Ticket stages, integration_publish and the equivalence tests; the MCP path is checked by a scripted client that spawns `aew lead mcp` as OpenCode does, and the live lane checks that OpenCode 2.0.18 loads the Lead projection naming that server, not a live spawn

*Later notes: `notes.d/F15.2/`, oldest first (`python tools/register.py show F15.2`).*

### F15.4

**Was:** Policy digest separation: every execution-policy field classified `legality_affecting` or `operational` (an unclassified field fails schema validation); each staged action records `legality_digest`, `operational_digest`, the revision, the authority generation and any action-specific authorization digest; only a legality mismatch is `STALE_POLICY`, an operational change takes effect at the next safe boundary, and a recovery action snapshots the operational settings it depends on

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Every policy field is classified, and an unclassified one fails validation; the legality and operational digests are recorded, and only a legality change is STALE_POLICY, so drift is exposed before resumed work relies on it (AEW-FR-23.d)

*Later notes: `notes.d/F15.4/`, oldest first (`python tools/register.py show F15.4`).*

### F15.5

**Was:** Crawl / Walk / Run steering over `ActionProjection`, with its operator authority boundary: `aew confirm`, autonomy increases and `PUBLISH_IF_CLEAN` grants only through an operator capability structurally absent from agent shells and model tools (the Lead may request, lower and continue); attributable mode-change records; Walk auto-runs only actions whose declared side effects are all in the allow-list `{control_state}`, with catalog conformance (observed effects within declared); the auto-run envelope (budget, admission, repetition N = 2, the loop deadline) and the invocation hard deadline as an authority-reducing safety action; an out-of-band operator notifier for unattended Run

**Closed:** 2026-11-06

**By:** merged into STG-14 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F15.5/`, oldest first (`python tools/register.py show F15.5`).*

### F16

**Was:** Explain AEW to the model Lead instead of leaving it to trial and error (operator, 2026-09-30)

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Built: the Lead's guide is generated from the project's gates and checks policy and the engine's transition table, and goes into the Lead's system text, so what the Lead is told about classes, gates and moves projects those owners instead of restating them

*Later notes: `notes.d/F16/`, oldest first (`python tools/register.py show F16`).*

### F18

**Was:** Operator bootstrap and host integration: setting up AEW and its harness on a host, and starting and attaching the operator's session within the hosting boundary Q12 decided (2026-10-06)

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): An umbrella with no work of its own: setup is E99 with F18.3 and D2, starting is E129 (S01-31 routed there, designed and built after first use), and attaching is F31, with F18.5, F18.7 and F18.9 filed as its slices

*Later notes: `notes.d/F18/`, oldest first (`python tools/register.py show F18`).*

### F18.1

**Was:** `aew init` proposes, the operator applies: the proposal file (`.aew/local/init-proposal.yaml`, with `proposal_id` and `inputs_sha256`), `init --apply` as one atomic attributable apply that refuses stale or expanded proposals, `--accept-proposal` for non-interactive use, static-before-trust repository inspection through the T5 generator, and the configuration ownership model (AEW edits no user or project harness file; supported Lead sessions use isolated generated configuration)

**Closed:** 2026-11-06

**By:** merged into E35 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F18.1/`, oldest first (`python tools/register.py show F18.1`).*

### F18.3

**Was:** The air-gap bundle, three side-by-side artifacts: `aew-bundle-<version>-rl8-py311.tar` with the wheelhouse and qualified harness pins, its canonical manifest `aew-bundle-<version>-rl8-py311.json` (committing to the archive's name, size and SHA-256 and to every member), and `aew-bundle-<version>-rl8-py311.json.sig`, a detached signature over the manifest from a release identity with an independently provisioned trust root; a verifier that rejects traversal, duplicates and mismatches before anything is consumed; `aew doctor --bundle --json` as the host acceptance record; tool upgrade separate from project migration with a declared restore point

**Closed:** 2026-11-06

**By:** merged into E99 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F18.3/`, oldest first (`python tools/register.py show F18.3`).*

### F18.4

**Was:** Organization launch and provider-access seams: the harness launch provider (`direct_binary`, `airgap_bundle` or `organization`) selecting a qualified pin that AEW independently verifies after launch; the `aew/harness-qualification/v1` manifest (AEW-shipped or organization-approved, the same mandatory conformance); the `provider_access` profile whose mTLS and PKI material stays supervisor-side behind the F28 relay; and the seven-point live qualification gate before the integration is called supported

**Closed:** 2026-11-06

**By:** merged into E123 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F18.4/`, oldest first (`python tools/register.py show F18.4`).*

### F18.5

**Was:** F18-A, contract and state: attachment states (NO_ATTACHMENT, PREPARING, FAILED, ACTIVE, SUSPENDED, DETACHED) and reason codes; the protected-set registry; the support manifest and executable content identity; hot and cold generation records (ADR-0011); guarantee labels (`guarantee: dev`); the operator-only lifecycle contract

**Closed:** 2026-11-06

**By:** filed as a slice of F31, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F18.5/`, oldest first (`python tools/register.py show F18.5`).*

### F18.7

**Was:** F18-B1, bootstrap: a bootstrap-only broker; explicit managed or registered-host selection; managed launch by default; PREPARING cleanup; the conversation-taint record and the reattach delta

**Closed:** 2026-11-06

**By:** filed as a slice of F31, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F18.7/`, oldest first (`python tools/register.py show F18.7`).*

### F18.9

**Was:** F18-D, detached child handling: close acknowledgement; detached-run attention; bounded credentials; the hard-deadline order; drain semantics, with the drain deadline as a stop condition; StageIntent stale-owner handling

**Closed:** 2026-11-06

**By:** filed as a slice of F31, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F18.9/`, oldest first (`python tools/register.py show F18.9`).*

### F18.10

**Was:** F18-E, production attachment enablement: F18.6, F18.7, F18.8 and F18.9 combined into managed project attach; existing-host attach enabled only where the forced gateway path is proven

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): An enablement step with no requirement of its own: managed attach is F31's with F18.5, F18.7 and F18.9, and 'existing-host attach only where the gateway path is proven' is one instance of IF-13's activation predicate (IF13-04, S01-24), routed to the profile controller owed

*Later notes: `notes.d/F18.10/`, oldest first (`python tools/register.py show F18.10`).*

### F18.11

**Was:** F18-F, OpenCode qualification: T9's remaining broker-only, configuration-isolation and model-visible conformance, plus the normalized-surface false-drift test

**Closed:** 2026-10-24

**By:** absorbed into E35

*Later notes: `notes.d/F18.11/`, oldest first (`python tools/register.py show F18.11`).*

### F18.12

**Was:** F18-G, Codex qualification: qualifying the intended pin with the same versioned suite, plus Codex's request, delegation and ambient-context checks

**Closed:** 2026-11-06

**By:** filed as a slice of F24, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F18.12/`, oldest first (`python tools/register.py show F18.12`).*

### F18.13

**Was:** F18-H, reference topology smoke: the Astra Lead with the Laguna default worker, and GPT-5.4 and open-source overrides where available

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for a named-model topology smoke

*Later notes: `notes.d/F18.13/`, oldest first (`python tools/register.py show F18.13`).*

### F18.15

**Was:** Gateway usage convergence: one accounting hook in the AEW Provider Gateway emits the authoritative provider-usage event; F19's slice S18 is an evaluator client of it, never a second, permanent metering proxy; F25 projects and cross-checks it, with a gateway trust and source value in its usage vocabulary

**Closed:** 2026-11-06

**By:** merged into E97 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F18.15/`, oldest first (`python tools/register.py show F18.15`).*

### F20

**Was:** Read-only operator dashboard, main-line integration

**Closed:** 2026-11-06

**By:** merged into E101 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F20/`, oldest first (`python tools/register.py show F20`).*

### F20.1

**Was:** Frontend merge and CI integration (`web.yml` called from `ci.yml`, folded into `assurance`; CodeQL `javascript-typescript`)

**Closed:** 2026-10-03

**By:** PR #26

*Later notes: `notes.d/F20.1/`, oldest first (`python tools/register.py show F20.1`).*

### F20.2

**Was:** Read-only API and conformance: the GET/HEAD projections of contract 0.1.2 with bounded cursors and filters, every response validated against the contract in Python tests

**Closed:** 2026-10-05

**By:** PR #67: `aew.dashboard` (server, lock-free reader, projections, cursors, contract, reasons), the additive engine reads (`read_committed`, `control_identity`, the History bounds, `over_policy_detail`); design note §4.5 to §4.11, §5.1

*Later notes: `notes.d/F20.2/`, oldest first (`python tools/register.py show F20.2`).*

### F20.3

**Was:** Dashboard session: the operator credential minted at the operator's terminal, the one-time URL exchanged for an `HttpOnly`, `SameSite=Strict` cookie; `aew dashboard serve`, `open` and `status`

**Closed:** 2026-10-05

**By:** PR #71: the `operator_session` credential kind (ADR-0005 amendment), the server-console challenge for `open`, one server per project under the endpoint lock, the security acceptance with its negative controls; design note §4.1 to §4.4, §5.2

*Later notes: `notes.d/F20.3/`, oldest first (`python tools/register.py show F20.3`).*

### F20.4

**Was:** Conditional requests and caching: ETags cover the whole envelope, `control_revision` and the session's scope included; 200 and 304 behaviour checked against live projections

**Closed:** 2026-10-05

**By:** PR #87: `aew.dashboard.etag`, a strong validator over the representation less the snapshot's time, in the request scope (path, project, normalized query); `If-None-Match` as a list, `W/` and `*` never matching; a `304` with the validator sent, no body, after authentication; tested against live projections (a commit, a revision-only commit, telemetry alone); design note §4.12, §5.3

*Later notes: `notes.d/F20.4/`, oldest first (`python tools/register.py show F20.4`).*

### F20.5

**Was:** Static serving and server security: the static build in the Python package with an SPA fallback for deep links; CSP and security headers; Host and Origin checks (DNS rebinding); request bounds; `127.0.0.1` only

**Closed:** 2026-10-05

**By:** PR #90: the frontend built from `4f0a710` (agreed with the web developer and the operator) by the pinned offline builder and committed under `src/aew/dashboard/static/` with `BUILD.json` (`tools/dashboard/import_build.py`); `aew.dashboard.frontend` (the SPA fallback, traversal refused); R21's header set on every response; the exact Host (`421`) and Origin and `Sec-Fetch-Site` (`403`) rules; methods (`405`) and request bounds (`400`, `414`, `431`, `503`); the redacted request log; `serve --static DIR`; design note §4.13, §4.14, §5.4

*Later notes: `notes.d/F20.5/`, oldest first (`python tools/register.py show F20.5`).*

### F20.6

**Was:** Integrated acceptance: the browser and security checks against authenticated live state, recorded separately from the frontend's acceptance

**Closed:** 2026-11-06

**By:** merged into E103 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F20.6/`, oldest first (`python tools/register.py show F20.6`).*

### F20.7

**Was:** The dashboard event endpoint (ADR-0012 D8): `GET /api/v1/events?since=R` as a bounded long poll on the revision cursor over the outbox's typed events, waking on `local/wake` through F20.2's lock-free reader; the reply names only which revisions changed which kinds and ids, and the frontend refetches the projections with their ETags

**Closed:** 2026-11-06

**By:** merged into E18 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F20.7/`, oldest first (`python tools/register.py show F20.7`).*

### F20.8

**Was:** Dashboard maps and raw-history search: contract 0.1.3

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Only the search half (S2) binds a D1 ID: the operator's explicit raw-history search is part of K-01's H profile, which V-01 serves as built, and the site's route is served behind the same policy switch as the CLI

*Later notes: `notes.d/F20.8/`, oldest first (`python tools/register.py show F20.8`).*

### F22.1

**Was:** T5-A, the structural core (project maps v0.5 §2, §3, §10, §11, §16 T5-A): the structural codebase map from Git objects with mechanically tracked inputs, its registry with its own `map_revision`, `aew map generate/show/diff`, architecture-reference selection and the bounded pack slices, as a parallel lane to M4-H (SMQ-01)

**Closed:** 2026-10-09

**By:** Two pull requests of the lead developer's plan (v4, independently reviewed CLEAR). PR #126 built the structural core and [ADR-0015](adr/0015-project-map-storage-and-registry.md) (ledger MSR). The second built `aew map select-architecture`, the execution policy's `maps.pack_slices` switch (`"off"` by default, written quoted because YAML reads a bare off as a boolean: packs and the resume view are then byte-identical to a project without maps, so the Q7/M4-H treatment is unchanged), the bounded slice in the packs of roles whose context names `codebase_map` (only the investigator: the operator decided on 2026-10-07 that role packs are not broadened for M4-H, implementer and reviewer packs keep their role-specific source and evidence inputs, and wider map serving must earn itself through later evaluation), pack provenance with pinned regeneration (a map removed or damaged after dispatch never changes the pack, so it never refuses a launch, relaunch or rotation), the resume row, the no-authority walk and `tools/perf/structural_map.py` (measured on Windows: 0.67 s at 10,000 paths and 3.0 s at 100,000, four git processes each; no very-large-repository support is claimed beyond 100,000 paths), with ADR-0015's amendment of 2026-10-07. Turning the switch on for M4-H is the operator's decision (SMQ-01). Ledger notes: PMP-17 and PMP-18 are carried by this slicing (T5-A only); PMP-73 is T5-E, evaluated with F19; PUI-20 is absorbed by PMP-07. The Q7 cold-start attestation checks `.aew/local/maps/`

*Later notes: `notes.d/F22.1/`, oldest first (`python tools/register.py show F22.1`).*

### F23

**Was:** Pre-internal-alpha hardening candidates: a two-account deployment profile, WSL-hosted runs for Windows operators, a remote PR integration target (`DONE` on an observed merge), terminal-authenticated operator attribution for consequential decisions, Lead lease expiry

**Closed:** 2026-10-07

**By:** The operator's internal-alpha threat-model decision ([decision record](../design/decisions-2026-10-07-f23-internal-alpha-threat-model.md); ledger IAT): F18/F28 canonical-state and credential boundaries and the Linux/Rocky target REQUIRED; trusted-engineer use and Windows/WSL development with truthful weaker labels ALLOWED; local OS and session operator attribution SUFFICIENT; a separate full model OS account NOT REQUIRED; Lead inactivity expiry DEFERRED (E50); an operator-approved exact-commit push ALLOWED as a delivery capability (F33); automated PR and merge-provider integration DEFERRED, and Q14 no longer an internal-alpha gate

*Later notes: `notes.d/F23/`, oldest first (`python tools/register.py show F23`).*

### F24.1

**Was:** Codex runtime-semantics probe, the first slice of any Codex adapter work: the pinned Codex app-server against a scripted loopback model, on Windows and AEW_RL8 under AEW's own containment, with no real provider or credential

**Closed:** 2026-11-06

**By:** filed as a slice of F24, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F24.1/`, oldest first (`python tools/register.py show F24.1`).*

### F24.2

**Was:** Claude Code headless as a further harness adapter, a stretch goal after the Codex adapter: the same F24.1-style runtime probe first, then the conformance suite and the live lane

**Closed:** 2026-11-06

**By:** filed as a slice of F24, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F24.2/`, oldest first (`python tools/register.py show F24.2`).*

### F26

**Was:** A minimal skill delivery path before the full registry: a project catalog, hash-pinned on the invocation, copied into the run's private harness state, as the smallest subset of the future F13 registry

**Closed:** 2026-10-24

**By:** absorbed into STG-15

*Later notes: `notes.d/F26/`, oldest first (`python tools/register.py show F26`).*

### F27

**Was:** Dogfood AEW on AEW: the register and AEW's own backlog as the real-repository dogfood

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Dogfooding AEW on its own register and backlog is a strategic process goal, not a product requirement: the nearest D1 texts, AEW-FR-33's evaluation obligations and AEW-INV-ISO-002's containment gate before real-repository use, are NOT-CODE

*Later notes: `notes.d/F27/`, oldest first (`python tools/register.py show F27`).*

### F28

**Was:** Network containment on Linux (F-F): model-controlled runs, the Lead's included, in a private network namespace; provider traffic through a secretless in-sandbox shim to a supervisor-owned credentialing reverse relay with a fixed upstream, so the provider key never enters the sandbox; optional non-provider egress through a separate credentialless allowlist proxy; the supervisor reaches the harness server through the same shim; labels `proxy_only`, `isolated`, `shared`, `not_provided`; a self-test for egress denial, the bridge and server paths and secret absence; checks default to `isolated` and never widen past policy; a sanitized, checksum-pinned OpenCode catalog seed for air-gapped bundles

**Closed:** 2026-10-24

**By:** absorbed into STG-05

*Later notes: `notes.d/F28/`, oldest first (`python tools/register.py show F28`).*

### F28.1

**Was:** R-6, a check that a proxied connection did not end on this host, whatever the host's own network configuration does with it: after the handshake and before any byte is relayed, the proxy confirms the connection did not end on this host, in both families and every TCP state; a failed or incomplete check refuses

**Closed:** 2026-10-24

**By:** the operator's security depth reset of 2026-10-24, point 1: nothing a contained agent cannot reach is filed; host network configuration; the operator's deferral of the same day can reopen it (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F28.1/`, oldest first (`python tools/register.py show F28.1`).*

### F32

**Was:** The reference execution profiles: the Lead on GPT-6 Astra, Laguna S2.1 as the default worker, GPT-5.4 and approved open-source models as selectable workers, each qualified through the pinned harness (exact provider and model ids, effort variants, a live-lane run) before it is relied on; no workflow semantics keyed to a model's name

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for a standing roster of reference models

*Later notes: `notes.d/F32/`, oldest first (`python tools/register.py show F32`).*

### F34

**Was:** Deterministic work conservation, the cross-cutting requirement's own obligations: the design review question (is the model being asked to do something AEW could safely and deterministically do itself?) asked of every significant feature or workflow, and the measurement that it works: navigation, workflow-ceremony and multi-agent metrics and the useful-reasoning ratio, on F25's usage substrate and F19's evaluation program

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): F34's own obligations are a design-review question and evaluation metrics, and neither would satisfy a D1 requirement's text if built

*Later notes: `notes.d/F34/`, oldest first (`python tools/register.py show F34`).*

### F38

**Was:** M6a Gate A, machine-policy closure: the M6a authorization model encoded as single-sourced machine data, and a checker that fails closed on any missing input (v0.9 §18's fifteen: the principal/status tuple table, the selector table, the implication table, the active grant-family mapping, the reserved-family registry, the active role-to-family table, the operator-approved named profile catalog, the shipped operation/projection catalog generated from the runtime definitions, the target and endpoint registries with canonical resource identities, the enforcement-path declaration table, the combination predicates, project policy overlays, pinned provider and harness projection hashes) and demonstrates every invariant over the actual shipped catalog: a total status with default `ILLEGAL`, deterministic attribution with its floors, implication closure, the active-family bijection with the reserved registry kept apart, selector coverage, profile safety and role liveness, operation catalog closure, one enforcement declaration per shipped tuple and delivery mechanism, registry consistency, and the Gate A fixtures

**Closed:** 2026-10-24

**By:** the operator's decision of 2026-10-24: M6a's rows close (design workspace, b9d6d01) (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F38/`, oldest first (`python tools/register.py show F38`).*

### F39

**Was:** M6a Gate B, deployed bypass-freedom: proof, against the exact pinned deployment (harness, providers, containment), that every model-reachable effect has a real enforcement owner, mediator and containment coverage is complete, no alternate harness or provider path bypasses policy, resource aliases cannot cross classes, project-authored code borrows no parent authority, and escape surfaces are absent or modeled; its preconditions (worker native authoritative edit/write hidden, F40; provider relay completeness; bridge and broker IPC isolation; the project-code process namespace; real mount and network containment; real target and endpoint canonicalization; filtered-shell enforcement; native child suppression or scoping; session-resume authority) and adversarial fixtures, with the written mediator-completeness argument for that deployment

**Closed:** 2026-10-24

**By:** the operator's decision of 2026-10-24: M6a's rows close (design workspace, b9d6d01) (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F39/`, oldest first (`python tools/register.py show F39`).*

### F40

**Was:** Worker source mutation only through an AEW source-mutation mediator (v0.9 §7, the designer's decision): harness-native authoritative source edit/write tools disabled in AEW worker profiles, the Implementer's included; a candidate delta or patch goes through the mediator, which checks the ticket revision, workspace and root before `write(source_tree)`; project-authored tools write only to the copy-on-write overlay or scratch and yield attributable candidate deltas; native `edit`, `write` and equivalents hidden or denied in the worker's model-visible schema, and provider and harness conformance proving them absent or unable to reach authoritative source; fixtures `native_source_edit_hidden`, `source_mutation_bypasses_mediator` and `source_tool_direct_write_blocked`

**Closed:** 2026-10-24

**By:** the operator's decision of 2026-10-24: M6a's rows close (design workspace, b9d6d01); MCD-01 and MCD-02 lapse with it (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F40/`, oldest first (`python tools/register.py show F40`).*

### F41

**Was:** Cross-feature integration, the activation gate: the design that connects the adopted owners (plans as governed parent work, section binding, a non-blocking interface-dependency edge, overlap, health, operator validation, delta review, plan underspecification) with no second lifecycle, invalidation, review-proof, health or coordination system; the activation gate that checks the required WC/F14 and WC §8 amendments are present (acceptance check 26); the field-log disposition table kept complete (check 25)

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): The activation gate of cross-feature design v0.5, which was never adopted

*Later notes: `notes.d/F41/`, oldest first (`python tools/register.py show F41`).*

### F41.1

**Was:** The Workflow Contract / F14 amendment for mandatory reviewed parent plans: every ancestor Epic and Story, Class 0 included, has a reviewed accepted plan, which changes `parent_paths["0"]` (the Class-0 parent path); the parent-plan guard as an input to F14 §17.1's single `DispatchDecision`, not a second dispatch engine; the reviewed-plan record contract (proposal, independent R1 review bound to the proposal's sha256, adoption by someone other than the proposer); the minimal Class-0 parent plan

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): A Workflow Contract amendment for the unadopted v0.5 design

*Later notes: `notes.d/F41.1/`, oldest first (`python tools/register.py show F41.1`).*

### F41.2

**Was:** The reviewed-plan contract, built: a derived `plan_phase` (no new stored parent work state); the parent-plan guard in `DispatchDecision`; plan proposal, review and adoption with the proposer barred from the reviewer and adopter slots (operator adoption or a Lead generation with a different admitted identity when the Lead proposed); the engine-derived planning/research child exemption (admitted purpose and the resolved effect envelope against the allow-list, never a label); the planner's own plan obligation met by its assignment; the migration of in-flight parents; Ticket planning kept conditional; `design_decision_required` as an attention reason, never a transition

**Closed:** 2026-11-06

**By:** merged into E160 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F41.2/`, oldest first (`python tools/register.py show F41.2`).*

### F41.3

**Was:** The `non_mutating_paths` migration: the planning-child exemption changes the existing `non_mutating_paths` default, so adoption migrates project policy in `policy/gates.yaml` and no existing project silently keeps the old rule

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): A policy migration needed only by F41.2's planning-child exemption, which is not carried

*Later notes: `notes.d/F41.3/`, oldest first (`python tools/register.py show F41.3`).*

### F41.5

**Was:** The Workflow Contract §8 amendment for the `interface_dependency` edge (V-1(b)): a new non-blocking edge kind for a contract or assumption dependency between work that may run in parallel, blocking edges keeping their meaning; the same amendment extends E19-B §7.5's `revision_impact_hold` trigger to accepted interface revisions on `interface_dependency` edges

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): A Workflow Contract amendment for v0.5's `interface_dependency` edge

*Later notes: `notes.d/F41.5/`, oldest first (`python tools/register.py show F41.5`).*

### F41.6

**Was:** The interface-dependency edge, built (E19-B with F9): the edge's fields; dispatch of a consumer while its provider is active when the accepted contract is current and the consumer is bound to its digest; engine-computed interface digests, never author-supplied, rename or removal counting as a change; the `INTERFACE_CONTRACT_DRIFT` integration and publish refusal; the E19-B `revision_impact_hold` on direct named consumers (dispatch, forward gates, publish; no recursive fan-out); hold clearing only by the Lead's F9 disposition (`RECONTEXTUALIZE` or `TICKET_REPLAN`) plus the engine's rebinding; the held worker can neither clear its own hold nor record either of those authority-bearing actions; a new attempt against the new digest

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): As written it builds v0.5's unadopted `interface_dependency` edge kind, superseded by the adopted link vocabulary: what it addressed (CNI-02.b to CNI-02.d) closes through A-41's interface_commitment link and I-5's commands in the V-01 wire (SYS-46), and keeping it would build a second mechanism

*Later notes: `notes.d/F41.6/`, oldest first (`python tools/register.py show F41.6`).*

### F41.8

**Was:** Two run-health fields (U1/H1): `current_or_longest_child_process`, sanitized (no command line, environment or model-authored arguments; a safe process or tool label, pid or identity where policy permits, age and status), and `age_of_last_durable_progress`

**Closed:** 2026-11-06

**By:** filed as a slice of U1, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/F41.8/`, oldest first (`python tools/register.py show F41.8`).*

### F41.13

**Was:** The engine-behavior citation rule: a claim about current engine behaviour used as a premise for a fix or a designer decision cites its code basis; AEW checks mechanically only that the cited path, symbol, test and revision resolve at the cited base commit; whether the code supports the claim stays a review judgment

**Closed:** 2026-11-06

**By:** merged into E154 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F41.13/`, oldest first (`python tools/register.py show F41.13`).*

### F41.14

**Was:** The cross-feature integration design's field-log dispositions that hand work to owners outside F41's own rows, each to be taken up by its owner: #4 test scope (the launch-contract / test-policy owner); #10 public/private review (a review-artifact policy follow-up); #12 operator waiting queue (the existing operator-attention / dashboard owner: F15.5 for the operator-attention half, F20 for the dashboard half); #15 disk budget (the doctor / workspace-retirement owner, F18.2); #16 CI external check (an external-check / `wait --any` integration candidate, F9); #20 PR lifetime (an evaluator / process metric candidate, F19)

**Closed:** 2026-11-06

**By:** merged into E101 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F41.14/`, oldest first (`python tools/register.py show F41.14`).*

### F42

**Was:** Observability and Feedback, the first cross-cutting integration note (Q1, Q2): attribute, aggregate, detect, triage and verify over one process-event model; detectors and their candidates advisory; an accepted improvement verified on the same metric it was meant to move

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for the attribute, detect, triage and verify program over AEW's own process; it is a measurement design for AEW's development, not product behaviour

*Later notes: `notes.d/F42/`, oldest first (`python tools/register.py show F42`).*

### F42.1

**Was:** The canonical process-event model: one read-time schema and vocabulary with common ids (a pull request opened, ready or merged; a review round opened or settled; a fix round; CI queued, started or settled; a merge-main round; a conflict and its resolution; a lane blocked or unblocked; an integration wait); the native producer derives events from the transition log, as F25 derives its projections; check and validation durations are elapsed resource use, never F25 model usage

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): A read-time process-event schema over PRs, review rounds and CI serves no D1 requirement, and run lifecycle is already observable through the spool and the transition log, which the trace keeps

*Later notes: `notes.d/F42.1/`, oldest first (`python tools/register.py show F42.1`).*

### F42.2

**Was:** The repository-process adapter: ingests pull request, CI, merge, review and blocking events from the repository host into F42.1's model, in its own append-only store outside control state, with a project id and a mapping from pull request to work unit for AEW's own development

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Ingesting the repository host's PR and CI events into an analytics store serves no D1 requirement

*Later notes: `notes.d/F42.2/`, oldest first (`python tools/register.py show F42.2`).*

### F46

**Was:** The Operator Settings Surface: every operator-editable setting (marked by an explicit schema or registry annotation) has a dashboard editor showing its current value, description, valid values, classification, effective boundary, proposed value, validation result, diff and authority and effect; a generic schema renderer, custom editors where needed, and a completeness test proving every such setting has one

**Closed:** 2026-10-24

**By:** held in HOLD-19

*Later notes: `notes.d/F46/`, oldest first (`python tools/register.py show F46`).*

### F46.1

**Was:** The configuration read projection, first: the selected project's execution profiles and model routing as an engine read projection with its F20 HTTP adapter, carrying the digest a later Save binds to

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): The engine read projection, its digest and `aew settings show` are built, and the trace keeps them as serving AEW-FR-01.c in part (an edit is never taken as adopted); the requirement itself stays a GAP closed by I-3's wire, so done closes this member, not the requirement

*Later notes: `notes.d/F46.1/`, oldest first (`python tools/register.py show F46.1`).*

### F46.2

**Was:** Validate, preview and apply inside the operator session: `aew settings set` and the dashboard's Save call `settings_apply` as the operator principal, which validates, previews the change bound to F46.1's digest, classifies it with F15.4 (a loosening re-authenticates), then writes, re-pins and records in one transaction with no pending-adoption window

**Closed:** 2026-11-06

**By:** merged into STG-14 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/F46.2/`, oldest first (`python tools/register.py show F46.2`).*

### F46.3

**Was:** The model catalog, direct-provider first: a direct OpenAI-compatible provider's catalog (`GET /v1/models`) and the chooser built on it, through the adapter-owned model-id mapping (F47.4) that binds a catalog entry exactly to AEW's separate provider and model fields; the supplied exact model identity, capabilities shown as not supplied where the provider gives none, and a configured model the catalog lacks shown as an unavailable reference

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for a chooser built on a provider's model catalog, and the exact-identity mapping it rests on is already built

*Later notes: `notes.d/F46.3/`, oldest first (`python tools/register.py show F46.3`).*

### F46.4

**Was:** The web integration: the dashboard's configuration page on F46.1 to F46.3's accepted contracts and merged routes, with a compact, backend-supplied "What changes when I save?" explanation, and invocation pins, existing and future, accepted unchanged; the remaining configuration documents reuse the same workflow

**Closed:** 2026-10-24

**By:** held in HOLD-19

*Later notes: `notes.d/F46.4/`, oldest first (`python tools/register.py show F46.4`).*

### F47

**Was:** The vertical path: the shifts the designer approved on 2026-10-11 after the M4 operator acceptance session, so that on a fresh project the operator authenticates at most once, asks for a fix and gets it published while handling none of AEW's machinery, and the Lead spends no attention rediscovering AEW, as measured by the vertical UAT ([`vertical-uat.md`](vertical-uat.md)), the release gate

**Closed:** 2026-10-24

**By:** the designer's vertical-UAT ruling of 2026-10-23 (V-UAT-1 to -6): re-derived as V-01's oracle, its table places each slice; the vertical path's outcomes are V-01's (STG-13) (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F47/`, oldest first (`python tools/register.py show F47`).*

### F47.1

**Was:** Shift 1, one door for the Lead

**Closed:** 2026-10-24

**By:** the designer's vertical-UAT ruling of 2026-10-23 (V-UAT-1 to -6): re-derived as V-01's oracle, its table places each slice; A1: D-01 and O-01 (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F47.1/`, oldest first (`python tools/register.py show F47.1`).*

### F47.2

**Was:** Shift 2, the engine owns its bookkeeping

**Closed:** 2026-10-24

**By:** the designer's vertical-UAT ruling of 2026-10-23 (V-UAT-1 to -6): re-derived as V-01's oracle, its table places each slice; A3: D-01 and O-01; A2 not placed (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F47.2/`, oldest first (`python tools/register.py show F47.2`).*

### F47.3

**Was:** Shift 3, one operator session; containment mandatory

**Closed:** 2026-10-24

**By:** the designer's vertical-UAT ruling of 2026-10-23 (V-UAT-1 to -6): re-derived as V-01's oracle, its table places each slice; B4: CS-4; B1: G3; B2: A-25 and A-28; B3: I-6 (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F47.3/`, oldest first (`python tools/register.py show F47.3`).*

### F47.4

**Was:** Shift 4, doctor, preflight and live preflight

**Closed:** 2026-10-24

**By:** the designer's vertical-UAT ruling of 2026-10-23 (V-UAT-1 to -6): re-derived as V-01's oracle, its table places each slice; C1: P04; C2: the capabilities read P03 (A-25) (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F47.4/`, oldest first (`python tools/register.py show F47.4`).*

### F47.5

**Was:** The vertical UAT enforced

**Closed:** 2026-10-24

**By:** the designer's vertical-UAT ruling of 2026-10-23 (V-UAT-1 to -6): re-derived as V-01's oracle, its table places each slice; the enforce step is the V-01 milestone (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F47.5/`, oldest first (`python tools/register.py show F47.5`).*

### F50

**Was:** Operator rules, the record contract: standing guidance the operator makes binding, as a **new governed record kind**, outside Knowledge's authority (not a Knowledge subtype)

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): No D1 requirement asks for a governed operator-rule record kind, operator activation of rules, or compiling active rules into role briefs

*Later notes: `notes.d/F50/`, oldest first (`python tools/register.py show F50`).*

### F51

**Was:** The network-egress qualification gap: the vertical gate qualifies authenticated publication only

**Closed:** 2026-10-24

**By:** absorbed into STG-05

*Later notes: `notes.d/F51/`, oldest first (`python tools/register.py show F51`).*

### F52

**Was:** The masks' host-only residuals: every socket a contained process can reach is masked, or found and judged, also on the hosts where the four known limits of ADR-0009's CS-2 amendment apply (the GSS-API proxy set up another way, socket names and the launcher's locale, shared listening sockets, a socket linked into place)

**Closed:** 2026-10-24

**By:** the operator's security depth reset of 2026-10-24, point 1: nothing a contained agent cannot reach is filed; every precondition is the host's own (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/F52/`, oldest first (`python tools/register.py show F52`).*

### HOLD-02

**Was:** The register rows held on the adopted position A-02, product cohesion and the operator's and Lead's experience

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-02/`, oldest first (`python tools/register.py show HOLD-02`).*

### HOLD-06

**Was:** The register rows held on the adopted position A-06, hosting and the execution boundary

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-06/`, oldest first (`python tools/register.py show HOLD-06`).*

### HOLD-08

**Was:** The register rows held on the adopted position A-08, work identity and scope

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-08/`, oldest first (`python tools/register.py show HOLD-08`).*

### HOLD-10

**Was:** The register rows held on the adopted position A-10, the operator and Lead interface

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-10/`, oldest first (`python tools/register.py show HOLD-10`).*

### HOLD-12

**Was:** The register rows held on the adopted position A-12, the shared read wire and the dashboard's reads

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-12/`, oldest first (`python tools/register.py show HOLD-12`).*

### HOLD-13

**Was:** The register rows held on the adopted position A-13, knowledge and context

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-13/`, oldest first (`python tools/register.py show HOLD-13`).*

### HOLD-14

**Was:** The register rows held on the adopted position A-14, project understanding and maps

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-14/`, oldest first (`python tools/register.py show HOLD-14`).*

### HOLD-15

**Was:** The register rows held on the adopted position A-15, resource and progress supervision

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-15/`, oldest first (`python tools/register.py show HOLD-15`).*

### HOLD-17

**Was:** The register rows held on the adopted position A-17, portable hosting and deployment

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-17/`, oldest first (`python tools/register.py show HOLD-17`).*

### HOLD-20

**Was:** The register rows held on the adopted position A-20, model access and provider delivery

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-20/`, oldest first (`python tools/register.py show HOLD-20`).*

### HOLD-21

**Was:** The register rows held on the adopted position A-21, resource accounting

**Closed:** 2026-11-06

**By:** every member matched by the 2026-11-06 hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/HOLD-21/`, oldest first (`python tools/register.py show HOLD-21`).*

### O1

**Was:** A file named `nul` failed the fingerprint with git's raw error

**Closed:** 2026-10-01

**By:** The post-M3 cleanup: the snapshot refuses it by name, with the cause and the remedy (`snapshot/fingerprint.py`; `tests/integration/test_fingerprint.py`)

*Later notes: `notes.d/O1/`, oldest first (`python tools/register.py show O1`).*

### O4

**Was:** The Lead is about 40% of AEW's cost

**Closed:** 2026-11-06

**By:** dropped with the operator's OK, serving no requirement, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): A cost finding, not work: its wait-any part is built (E1), its choreography part is F15's stages, now done, and no D1 requirement binds the Lead's share of cost

*Later notes: `notes.d/O4/`, oldest first (`python tools/register.py show O4`).*

### O5

**Was:** The dogfood brief misstated the Lead's shell and read tools

**Closed:** 2026-09-30

**By:** Brief corrected (rubric A7); merged by PR #5

*Later notes: `notes.d/O5/`, oldest first (`python tools/register.py show O5`).*

### Q1

**Was:** The completion thresholds for ADR-0011 (H1 to H4, A1)

**Closed:** 2026-10-01

**By:** Approved by the operator and designer: H1, H3 and A1 kept; H2 measured at fixed output cardinality; H4 replaced by a history-independent `resume` (ADR-0011)

*Later notes: `notes.d/Q1/`, oldest first (`python tools/register.py show Q1`).*

### Q2

**Was:** Whether `resume` should keep sweeping all historical evidence

**Closed:** 2026-10-01

**By:** No: `resume` is an active-state operation; full cold-history verification is an explicit audit, and cold history stays first-class and discoverable (ADR-0011)

*Later notes: `notes.d/Q2/`, oldest first (`python tools/register.py show Q2`).*

### Q3

**Was:** Whether containment is required for personal real-project dogfood, or only for internal alpha

**Closed:** 2026-10-01

**By:** Required for both; unprivileged bubblewrap is enough for personal dogfood once its Rocky 8 probes pass, and internal alpha also needs isolation performance and operability acceptance (designer; see F2 and [`containment-and-process-ownership-rocky8-research-2026-10-01.md`](../research/containment-and-process-ownership-rocky8-research-2026-10-01.md) §8)

*Later notes: `notes.d/Q3/`, oldest first (`python tools/register.py show Q3`).*

### Q4

**Was:** Fail-closed rules for `verify classify` and risk class

**Closed:** 2026-10-24

**By:** held in HOLD-05

*Later notes: `notes.d/Q4/`, oldest first (`python tools/register.py show Q4`).*

### Q5

**Was:** The open questions each design lists

**Closed:** 2026-10-24

**By:** the rebaseline: designs are re-derived from the adopted requirements (D1), and their open questions with them (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/Q5/`, oldest first (`python tools/register.py show Q5`).*

### Q6

**Was:** Whether "a goal met by changing its inputs" (O3) becomes a registry failure class

**Closed:** 2026-10-01

**By:** Yes: `ACCEPTANCE_CONDITION_MUTATION` is canonical, with `PROTECTED_ACCEPTANCE_OVERLAP` ([`plan-assurance-and-classification-decisions-2026-10-01.md`](../design/plan-assurance-and-classification-decisions-2026-10-01.md) §3.1). O3 stays open until F14's fix is accepted

*Later notes: `notes.d/Q6/`, oldest first (`python tools/register.py show Q6`).*

### Q7

**Was:** What the next dogfood should use: tasks where one model session fails or regresses, since this one's tasks hit a ceiling. The plan assurance design's §28 proposes task families (T4 replay, diagnosis contrast pairs, oracle weakening, vacuous red, …) and configurations A–F.

**Closed:** 2026-10-07

**By:** [Q7 v0.3.1](../design/q7-m4h-value-gate-experiment-v0.3.1.md), adopted and design frozen by the operator (ledger VGX): M4-H is a real value gate in the B+ design, six fixed F1 to F3 cells x 12 runs per arm (144 primary R versus A runs), 30 descriptive R+ runs, 20 separately reported F4 premise runs; the equal-weight fixed-cell risk difference as the estimand, under a Jeffreys-binomial model with a 90% posterior credible interval (benefit needs mean at least +10 points and lower bound above 0); evaluator-side held-out isolation (F19's rule); cold-start attestation; two blinded mergeability reviewers. Prerequisites before execution: F15.5/F15.6 unattended PUBLISH_IF_CLEAN, F19's evaluator/arm-host split and release runner, F25 live run-usage telemetry for the evaluator's experiment-local USD cap

*Later notes: `notes.d/Q7/`, oldest first (`python tools/register.py show Q7`).*

### Q8

**Was:** Reconcile the capability design's six candidate failure classes (`CAPABILITY_CONTEXT_BLOAT`, `CAPABILITY_DISCOVERY_FAILURE`, `CAPABILITY_AUTHORITY_CONFUSION`, `CAPABILITY_SCHEMA_OVEREXPOSURE`, `HARNESS_FEATURE_SUPPRESSION`, `HARNESS_AUTHORITY_LEAK`) with the failure-class registry, and add its invariants (§16) to the invariant index, before F13 is implemented

**Closed:** 2026-10-24

**By:** STG-15: CAPR-03's statuses replace the candidate failure classes (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/Q8/`, oldest first (`python tools/register.py show Q8`).*

### Q9 (decisions)

**Was:** The plan assurance design's §33 decisions and its order relative to ADR-0011 and M4

**Closed:** 2026-10-01

**By:** Adopted as the post-M3 direction; see F14 for the decisions. It does not block M4 after ADR-0011; assurance-compatible extension points and deterministic primitives land early enough that M4 creates no conflicting workflow semantics

### Q9 (reconciliation)

**Was:** Reconciling plan assurance's 15 candidate failure classes and its invariants with the registry and the invariant index

**Closed:** 2026-10-01

**By:** 12 canonical classes, 3 merged or represented as detail, refusal codes kept separate from class names, 10 new invariants ([`plan-assurance-and-classification-decisions-2026-10-01.md`](../design/plan-assurance-and-classification-decisions-2026-10-01.md) §3.1); the index edits are the designer's

### Q10

**Was:** Risk-class calibration (Class 0 unreachable for test-backed fixes; example anchoring; missing positive criteria)

**Closed:** 2026-10-01

**By:** One Class 0–4 system; Class 0 is defined by an engine-enforced eligibility predicate (structural checks, recorded semantic assertions, no active hard trigger), and a failing Class 0 request is refused with reasons, never silently reclassified ([`plan-assurance-and-classification-decisions-2026-10-01.md`](../design/plan-assurance-and-classification-decisions-2026-10-01.md) §2, §3.2); the Workflow Contract amendment is adopted ([`workflow-contract-amendment-class0-2026-10-01.md`](../design/workflow-contract-amendment-class0-2026-10-01.md))

*Later notes: `notes.d/Q10/`, oldest first (`python tools/register.py show Q10`).*

### Q11

**Was:** Reconcile the provider research (`../design/aew-phase6-airgap-capability-research-2026-10-01.md`) with M3's rules before F12 and F13 are designed further

**Closed:** 2026-10-24

**By:** STG-15: FIRST-BUNDLE.md and COVERAGE.md reconcile the research with the register (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/Q11/`, oldest first (`python tools/register.py show Q11`).*

### Q12

**Was:** Harness hosting, the operator session and native-feature integration: startup, the seat and session lifecycle, execution-profile resolution, wrapper ownership, hosting, and which native harness features are integrated (architecture review D-AR5)

**Closed:** 2026-10-06

**By:** The designer's decision, adopted with the operator ([decision record of 2026-10-06](../design/decisions-2026-10-06-q12-hosting-and-lead-attachment.md)): AEW owns the project attachment, the Lead seat, generations, profile selection and provenance, and the harness owns model execution. An attachment opens and closes (`aew open`, `aew close`) independently of the harness; closing or losing it revokes AEW authority and stales its generation without ending the model, the harness, its context or admitted child work; every attachment is a fresh generation that re-hydrates from canonical state. Reference models: GPT-6 Astra for the Lead, Laguna S2.1 the default worker, GPT-5.4 and approved open-source models selectable. Amends ADR-0004, ADR-0005, ADR-0009 and ADR-0010; F31 builds the lifecycle, F32 the reference profiles; F18, Q11 and U6 are unblocked. Where the knowledge, capability and dashboard services run goes to the F18 hosting design (record §12)

*Later notes: `notes.d/Q12/`, oldest first (`python tools/register.py show Q12`).*

### Q13

**Was:** Accept the architecture review response after the lead developer's review; promote its decisions to their homes; decide the five items it did not disposition (ARV-01 to ARV-05)

**Closed:** 2026-10-05

**By:** Accepted by the operator after the designer reconciled the three differences (MCP first; I1 and I2 built; the outbox sequencing per ADR-0012 and the M4-D split). The response moves to `docs/design/` as a decision record. Its decisions already have homes: ADR-0012, ADR-0013, the typed Lead surface v0.2, F21 to F27, E18 to E30. ARV-01: the review's "do not build yet" list accepted (F9, F3's sparse workspaces, F20's write actions: on measured need); ARV-02: E30 accepted as work; ARV-03: E19's; ARV-04: F15 and F8; ARV-05: F19 and E35

*Later notes: `notes.d/Q13/`, oldest first (`python tools/register.py show Q13`).*

### Q14

**Was:** The remote integration target's scope (not before internal alpha, the operator decided on 2026-10-07, F23): when the provider's merge commit differs from the candidate, does `DONE` need a second post-integration verification on it or is verification on the candidate plus containment enough? Also undecided: the first provider, whether AEW ever merges through the provider's API with a precondition, and how the proposal's CI checks relate to AEW's verification

**Closed:** 2026-10-24

**By:** held in HOLD-09

*Later notes: `notes.d/Q14/`, oldest first (`python tools/register.py show Q14`).*

### Q15

**Was:** The nit-rule divergence (cross-feature integration v0.5 §21): the product's rule (§15) needs one bounded delta review after nit corrections, while AGENTS.md (PR #181) had the author fix nits with no new review; the operator was to align AGENTS.md or keep an explicit, documented project-policy exception

**Closed:** 2026-10-10

**By:** The operator aligned AGENTS.md with the product rule in PR #193 (2026-10-10): after a CLEAR whose only open points are nits, the author fixes them and one short delta review covers the whole diff since the CLEAR, once per CLEAR (AGENTS.md §1, "Nits after a CLEAR get one short delta review"); no project-policy exception remains (ledger CFI-97, CFI-98). Recorded with the [architecture integration decision record](../design/decisions-2026-10-11-architecture-integration.md) §5

*Later notes: `notes.d/Q15/`, oldest first (`python tools/register.py show Q15`).*

### STG-03

**Was:** The G3 service build, beside CS-4, briefed from A-37 (G3 revision 7.1)

**Closed:** 2026-11-10

**By:** G3-A, G3-B and G3-D (#269, #282, #286); E82 (#363); G3-C (#365, #374, #386 and #389), whose first protected action is the steering raise (`SET_STEERING_MODE`), on the operator's decision of 2026-11-07 (design workspace record `2026-11-07-operator-g3-first-real-action-steering-raise.md`), applied through G3-C's overlay as the operator chose on 2026-11-08; and the operator's root session on a Linux host, 2026-11-10, which installed G3 and passed the raise's acceptance: approved in the confirmer with the PIN and admitted once by its owner, a replay refused, and after a weaker launch the next raise on the typed code with the standing's reason. `ATTACH_LEAD` and `REATTACH_LEAD` stay proposed, with no row. G3 on Windows is E223

*Later notes: `notes.d/STG-03/`, oldest first (`python tools/register.py show STG-03`).*

### U2

**Was:** An investigation-review coverage contract

**Closed:** 2026-10-01

**By:** Absorbed into F17 (designer; `8eac795`, PR #6)

*Later notes: `notes.d/U2/`, oldest first (`python tools/register.py show U2`).*

### U3

**Was:** F14 addendum: operator-provided factual premises can be decision-sensitive, not only explicit diagnoses

**Closed:** 2026-11-06

**By:** merged into E160 as a note, adding no scope to its build (the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`))

*Later notes: `notes.d/U3/`, oldest first (`python tools/register.py show U3`).*

### U4

**Was:** Lead usage, provider and cost observable in AEW

**Closed:** 2026-11-06

**By:** filed as a slice of F25, restored by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`)

*Later notes: `notes.d/U4/`, oldest first (`python tools/register.py show U4`).*

### U5

**Was:** Generated per-archetype command references in role briefings and the Lead's guide

**Closed:** 2026-11-06

**By:** done as built, by the hold match, `2026-11-06-operator-hold-match-batches.md` (design workspace `cffb1ee`): Built: each worker's preamble and pack list only the commands its role's operations allow, chosen from the role card and role definition, and the Lead's guide is generated (F16, E130)

*Later notes: `notes.d/U5/`, oldest first (`python tools/register.py show U5`).*

### U6

**Was:** A decision on Lead state isolation

**Closed:** 2026-10-24

**By:** decided by the F18 hosting design v0.6 section 5; its build is in HOLD-17 (register rebaseline, design workspace `b598fdc`)

*Later notes: `notes.d/U6/`, oldest first (`python tools/register.py show U6`).*

### U8

**Was:** Make a run that ended without its expected output conspicuous in `aew harness wait`

**Closed:** 2026-10-10

**By:** `aew harness wait` exits 20 (documented in its help; distinct from every error's 1 to 10) when the run it returns ended `ended_without_evidence`, and its result starts with a one-line `headline`; the result is printed as before, and a timed-out wait and every other ending still exit 0. The typed surface's `harness_wait` keeps its StageResult shape and description; its result carries the same headline (PR #165). `tests/regression/test_uat_2026_09_30.py`. Lands before the M4-H treatment freeze, so it is in the treatment: Lead guide +67 bytes; wait's headline and exit 20; reason_code on wait and status rows; new next-action wording. The typed surface is unchanged.

*Later notes: `notes.d/U8/`, oldest first (`python tools/register.py show U8`).*

### U9

**Was:** Review skills unavailable: reviewer cards request `code-review`, and nothing provides it to the run

**Closed:** 2026-10-24

**By:** absorbed into STG-15

*Later notes: `notes.d/U9/`, oldest first (`python tools/register.py show U9`).*

### U10

**Was:** A small correction to an accepted record needs a full replacement record

**Closed:** 2026-10-24

**By:** held in HOLD-07

*Later notes: `notes.d/U10/`, oldest first (`python tools/register.py show U10`).*

### V1

**Was:** A provider key that expires mid-run: relaunch should re-read the key, or report the auth failure as its own status

**Closed:** 2026-10-10

**By:** The OpenCode adapter classifies a turn that failed with 2.0.18's `provider.auth` (401, no retry) as `reason_code: provider_auth_failed` on the run record, in the existing `crashed` status (no new status); `harness status`, `harness wait` (with a headline) and the next action name the provider_env variables, never a value. AEW's own records (the run record, the event log, the snapshot, and the status, wait and next-action output) drop a provider message that may concern a credential (an auth-like type, or 401, 403 or 407), which can quote part of the key, and redact key-shaped text from any other; the harness's private state under the run's `harness/` directory keeps what the harness itself stores. A relaunch starts a new server whose environment is built from the launcher's at launch, so it reads the key as it is then; inside a Lead session the launcher is the session's broker, whose environment is fixed when `aew opencode` starts, so the next action says to restart it with the new key first, and V5 tracks picking the key up without the restart (PR #165). `tests/integration/test_opencode_adapter.py`. Lands before the M4-H treatment freeze, so it is in the treatment: Lead guide +67 bytes; wait's headline and exit 20; reason_code on wait and status rows; new next-action wording. The typed surface is unchanged.

*Later notes: `notes.d/V1/`, oldest first (`python tools/register.py show V1`).*

### V2

**Was:** A clearer path when the Lead wrapper exits with an invocation active: the seat stays held, the credential is gone with the wrapper, and re-acquiring is refused

**Closed:** 2026-10-05

**By:** `aew lead acquire`'s refusal names the holder (generation, session, acquired at), says that a gone session means `aew lead takeover` at an operator terminal, and derives what a takeover would do by running its interruption on a copy of the state: the active invocations it interrupts, the Tickets that become INTERRUPTED (recovered as `aew resume` lists), and only a lease that survives, for `aew integrate reconcile`; `next: aew lead takeover` in its details. Q12 keeps the wider seat lifecycle

*Later notes: `notes.d/V2/`, oldest first (`python tools/register.py show V2`).*

### V3

**Was:** Whether review-type work should default to a plan-bound reviewer

**Closed:** 2026-10-24

**By:** held in HOLD-04

*Later notes: `notes.d/V3/`, oldest first (`python tools/register.py show V3`).*
