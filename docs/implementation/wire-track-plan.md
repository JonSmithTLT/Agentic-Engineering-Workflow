# The wire track: a build plan (STG-14 / I-6 first, then the rest of the wire V-01 needs)

- **Status:** Revision 4, 2026-12-06: build plan, revised from the designer's records; not yet approved by the operator.
- **What it is:** the Lead's build plan for the wire: PR order, sizing, lanes, file ownership and CI. It is not a
  design. The designs are the adopted contracts and the designer's records; this plan cites them and does not restate
  them (the designer's ruling of 2026-12-06 on this plan). Where an item is still with the designer, the plan says
  "waits on the designer" and plans no build for it.
- **What it changes:** nothing by itself. It changes no register row, board entry or threshold; those are W0's and the
  Lead's register PR's (§6). Requirement IDs appear only as IDs (AGENTS.md §7).
- **Base:** this plan and the wave-1 code PRs merge into `feature/post-uat` (the operator's answers of 2026-12-06, §9.1).
- **Read at:** `origin/main` `352bd9d9` (#715). Code that only `feature/post-uat` has is cited at `6469bf3d` (#697) and
  says so. Line numbers are at `352bd9d9` unless marked.
- **Names.** "PR A1" and so on are this plan's PRs, as the register and the contracts cite them ("#632 PR A3"). They
  are unrelated to `feature/post-uat`'s harness seams A1 to A6. "Answer R7" is the operator's answer of 2026-11-30 to
  the designer's recommendation R7; "risk R7" is §9.2's. "WD A6" is ruling A6 of the designer's V-01 wire design,
  revision 3 of 2026-11-30, which is not in the repository; its rulings are cited by number, and the operator's answers
  to it are on the register's notes.

## What governs the wire track now

- **The operator's answers of 2026-11-30 (R1 to R10)** to the designer's wire design, recorded on the register by #683
  in `docs/implementation/notes.d/<row>/2026-11-30-docs-register-wire-r1-r10.md` for STG-14, E164, E181, E331, E379,
  E381, E382, E383, E390, E391, E392 and F8. They replace this plan's earlier "author's reading" of the operator's words
  of 2026-11-27, and its §9.1 contradictions.
- **Wave 1 is a freeze exception** (the operator, 2026-11-30; [future-work.md](future-work.md) §1, "The wire's wave 1"):
  W0, A1, F1, F2, B1a, C1a, D1 and E181-R1 start now, dormant and additive, each with its pin test, and nothing the
  operator or the Lead uses changes before the UAT. "The rest of the freeze stands."
- **Adopted on 2026-12-05** (#687, #693; [the contracts' README](../contracts/README.md), rows A-59 to A-64):
  - A-59 SSC (the Lead's seat consent stands per unchanged setup), A-60 PLA (the Lead accepts Ticket plans; the
    operator approves at Story or Epic level; effective at F8's cut-over), A-61 HAS (the host assessor; register row STG-26, whose design stage is the designer's STG-36), A-64
    LBS (the Lead base read-only on the checkout's source);
  - A-62 (O-01 0.10) and A-63 (O-01 0.11). **The wire target is O-01 0.11** (A-63, "the current selected command
    wire"). New command work, the re-vendor and the batched reinstall target 0.11, never 0.10 alone.
  - **Until F8's cut-over, the operator's decision of 2026-12-06 that the Lead accepts Ticket plans before F8 (a UAT fix on main, not a wire-track PR; not register row U7) applies** (an interim delegation, and A-60's
    text is unchanged): the Lead accepts Ticket plans with no per-Ticket confirmation, and the operator sees a summary in chat.
    Story and Epic plans, and Ticket plans with a hard trigger, keep `aew operator confirm plan`.
  - The positions' own Status lines ("proposed, revision N") predate adoption. Builders cite them as "A-NN, adopted
    2026-12-05 (#687/#693)".
- **The designer's build order** (WD §C): Slice 1 (four typed-surface PRs, §2), then Slice 2: wave 1 with WD's
  re-cuts (§6), then the critical path (§4).
- **Adopted and selected on 2026-12-06: A-65, D-01 0.3.5** (the operator's adoption of 2026-12-06 (A-65), tag
  `STG-37-d01-0.3.5`). It is not yet published: the Lead's publication PR puts its files in `docs/contracts/` (§8), and
  adopting deploys nothing. It is the read wire, beside O-01 0.11 for commands. A-22's `/capabilities`, `/runs` and
  `/runs/{execution_id}` were selected with it, and the 2026-11-06 hold on that extension is lifted. Each
  content hold (A-53 CRD-04) lifts only when its read is built, served and passes its conformance cases. D1 indexes the
  24 new routes as `D01-0.3.5/GET …`.
- **Adopted on 2026-12-06: A-66, the instruction record** (IR revision 2; the operator's adoption of 2026-12-06 (A-66), "Adopt as stated"; design
  stage STG-39). Its adoption ask is done; the Lead's publication PR puts it in `docs/contracts/` (§8).
- **Still with the designer or the operator** (§7): the unsigned drafts in §7 and the dashboard's write door.

## History

- **Draft revisions 1 to 4 (2026-11-26 to 27, last at `345d16ce`):** the plan for STG-14, widened to the whole wire
  track, answering one independent review, and held for the operator's discussion. They carried the wire sizing of
  2026-11-26 as Appendix A.
- **Revision 4 (2026-12-06), this one:** rebuilt from the designer's wire design (revision 3), the operator's answers
  R1 to R10, A-59 to A-64 and the designer's ruling of 2026-12-06 on what this plan owns. §7 is now a pointer table.
  Restated designs are cut. Appendix A keeps only the two tables the register cites, as history. A follow-up commit
  of the same day plans STG-37 (D-01 0.3.5, A-65) and its deployment items, after the operator adopted and selected it.

**Contents:** 1 What governs; 2 Every increment, classified; 3 STG-14 in detail; 4 The graph and the critical path;
5 Lanes and files; 6 Wave 1; 7 The designer's items; 8 The later PRs; 9 Risks and questions; 10 Facts and owners;
Appendix A (history).

---

## 1. What governs, and what is true at `352bd9d9`

### 1.1 The governing sources

- **STG-14 / I-6:** A-39, `docs/contracts/A-39/I6-PROFILE.md`, admitted at 0.8's 42 actions
  (`action-registry-0.8.json`).
- **The wire:** O-01 0.11, `docs/contracts/A-63/` (registry, refusal map, schema and OpenAPI; what changed is in
  `O01-0.10-NOTES.md` and `O01-0.11-NOTES.md`). Only 0.11's schema and OpenAPI are published; A-43 keeps 0.9's
  registry and refusal map, and A-39 0.8's.
- **Amendments on I-6's actions:** A-43 (I-7), A-56 SMP (whose three SET_STEERING_MODE leaves are on the wire since
  0.10; the persistent raise itself is E230, unbuilt), A-46 U-01, A-52 RHC, and A-59, A-60 and A-61 above.
- **The read wire:** A-65 (D-01 0.3.5, selected beside A-25's 0.3.4, which the product vendors today).
- **The rest of the wire:** A-19, A-24 and A-25, A-28 (I-1), A-34 (I-2), A-30 (I-3), A-31 (I-4), A-29 (I-5),
  A-26/A-37 (G3), A-51 (AP5), A-49 (TB01), A-12 (D-01).
- **The binding model (E329):** `docs/design/scoped-control-bindings-amendment-2026-11-25.md`;
  `aew.engine.approval.prior`.

### 1.2 The requirement IDs (STG-14 / I-6)

The repository's ledger holds none, by design (STG-12; AGENTS.md §7). Each PR names the ones it serves:
- fit and ownership I6-00, I6-00a, I6-00b, I6-01, I6-01a, I6-01b; P06 I6-02, I6-02.a to .e; P07 I6-03; P14 I6-04,
  I6-04.a to .f; P04 I6-05; P08 I6-06, I6-06.a to .g (as amended by A-43 and A-56); P10 I6-07, I6-07.a to .e; P11/P12
  I6-08, I6-08.a to .d, I6-09 (served through A-61); I6-10, I6-11, I6-12; scenarios I6-X01 to I6-X10; rulings I6-R01 to
  I6-R04; backlog I6-B1 to I6-B7.
- **Wire claims:** SYS-29 today carries the STG-02 carrier's claims (`O01-0.7/...`, `O01-0.9/CONTINUE_ELIGIBLE_WORK/...`,
  `D01-0.3.4`), including `O01-0.7/ISSUE_STANDING_POLICY/ORIGIN_NOT_ESTABLISHED`. None of the five new 0.8 types has a
  claim. Each PR files its claims at the selected wire, `O01-0.11/<ACTION>` and `O01-0.11/<ACTION>/<REASON>`. Also from
  the notes: IF10-05, AEW-FR-10.c, AEW-FR-26.b, AEW-FR-26.c and O01-16. SSC-01 to SSC-14 bear on L02 and L03.

### 1.3 What exists for resource, model and host policy

| Concern | What is built (at `352bd9d9`) | Fit with the wire |
|---|---|---|
| The steering mode | `src/aew/engine/steering.py`: `effective` (`:172`), `raise_mode`, `lower`, `take_default` (`:108`), `_raise_problem` (`:538`) | No generation-start record. `raise_mode`'s refusals are engine errors, not 0.11's 20 SET_STEERING_MODE reasons. Reached only through the operator endpoint. WD A6 rules the on-switch and the lapse (B1a, B2) |
| SET_STEERING_MODE's G3 consent | `g3_adapter.py:37-39` (`OWNER = "ADC"`); the overlay `src/aew/stg02/g3_overlay.py`, `overlay/set-steering-mode.json`; `G3_WIRE = "g3-0.6.1-candidate"` (`g3client.py:52`); `ConsumeRequest.owner` still ADC, HEB, IF13, RESOURCE_POLICY_ISSUER | Answer R7 adopts WIS, CNI and R01 in content (not AEV); the `g3-0.6.2-candidate` bytes are pinned 2026-12-06 (the operator's decisions of 2026-11-30 and 2026-12-01, pointers of 2026-12-06); pinned, not deployed: A3's batched reinstall vendors it. The ADC label and the overlay retire at A3's batched reinstall |
| Settings read | `src/aew/engine/configuration.py` (`DIGEST_SCHEME`), `src/aew/policy/config_paths.py`, `aew settings show` | The digest is the natural snapshot and the locators the natural setting paths. No write half |
| Settings write | `aew manifest adopt` at the operator's terminal with no Lead credential (E331, #641; `src/aew/operator_adopt.py`, `engine/api.py:1237`): a diff against the pinned bytes, digest-bound, the operator's transaction | Still whole-file and instant, with no revision store or transition. Its route becomes ADOPT_MANIFEST_EDIT (C2); E164 waits for C3 (answer R9c) |
| Model routes | Execution policy; `harness/models.py`; #682 (E212) and #649 (E148). On `feature/post-uat` (`6469bf3d`): plan-login routes per harness (`policy/execution.py:165-168`, `profile_credential`) | 0.10's `harness_ref` and `lead_route_ref` derive from these. `models.ModelIdentity.harness_ref` is a model id, not O-01's `harness_ref`: the wire's field needs a distinct code name or a stated mapping |
| Resource limits, standing policy | Execution-policy limits and pricing; `harness/usage.py` (`NAMED`, `:35`). No issuer, no issued decision, no `rate_basis` | The issuer's records do not exist. Answer R8 places the first policy at setup (D1, C2) |
| Host qualification | Nothing | STG-26 builds A-61 (§8). Until IF-13, approval and revocation are the operator's interim root commands (A-61 HAS-11) |
| Charge reconciliation | `aew usage show` reads only | E97 and E98 come after I-6 |
| The O-01 route | The frozen STG-02 0.2 carrier (`src/aew/stg02/`) | E356 retires it (A4). Its `wire.py`, `adopted.py` and `outage*.py` are imported by `g3/aew_g3/wire.py:20-21`, `g3/acceptance_replay.py:9`, `src/aew/g3client.py:48-49`, `src/aew/harness/g3_adapter.py:34`, `src/aew/cli/read_commands.py:20-21`, `src/aew/capability/status.py:38`, `tests/helpers/vertical/oracle.py:182` and `tools/reference_families/stg02*.py`, so they outlive the carrier or move first |

### 1.4 The vertical's instrument

1. **The oracle needs a driver as well as a carrier.** A step lands only at `REACHES_OWNER` (`oracle.py`, `LANDED`;
   `part_state`, `:206-221`), and a landed step the scripted operator cannot drive fails as `no_driver`
   (`scripted_operator.py:209-216`). The PIN path is not wired (`ledger.py:312-313`). So every G3 step needs F2.
2. **The oracle reads one owner action** (`Facts.owner_action`, `oracle.py:143`) from the STG-02 carrier only
   (`code_facts`, `:178-203`). F1 makes it a set.
3. **The PIN budget is the oracle's today** (`pin_budget`, `oracle.py:271`; `vertical-uat.md` §4). It changes only at
   E379 (a rebuild's second publish PIN, answer R3), F8's cut-over (A-60) and the SSC build (A-59, SSC-R07), each with
   the operator's change to `vertical-uat.md`. The Ticket-plan decision of 2026-12-06 changes practice for Ticket plans
   through its UAT fix on main, not the oracle or the gate: step 5 stays as adopted until F8's cut-over (A-60 PLA-13.g;
   §9.1). The setup policy PIN is never counted (answer R8).

---

## 2. Every increment and row V-01 needs, classified

Key: **WAVE 1** started under the freeze exception; **NOW** buildable, outside wave 1; **FREEZE** waits for the
operator to lift the freeze; **AFTER x** waits on another increment; **WAITS ON THE DESIGNER** (§7); **ROW OWED** has
no register row yet (the Lead's register PR, §6).

| Row / increment | V-01 step | State at `352bd9d9` | Design |
|---|---|---|---|
| **Slice 1:** E374, E378, E380, E373 (4 PRs, no wire) | per WD §C | **NOW** (V-01 fixes under the freeze). No PR or remote branch | WD A9, A10, A11, A7; E163 closes with no build in the E373 PR (WD A8) |
| **STG-14 / SYS-29** (I-6) | 12, 13 | **WAVE 1:** A1, B1a, C1a, D1. **FREEZE:** A2 (unless additive), A3, B2, C2, C3, D2. **AFTER STG-26 PR 2, C2 and V-01:** E1. **AFTER the enum bytes and A3:** E2 | §3 |
| **E356** (retire STG-02) | none | **AFTER** A3, F1, F3, E393, STG-37's version set and web client (§8), and the web developer | §3.2 A4 |
| **E181** (D-01 production reads) | 3, 8, 10 | **WAVE 1:** E181-R1 (confirmed 2026-11-30), on the accessor's version (0.3.4 until STG-37's re-vendor). R2 and R3 build at whatever version the accessor holds (0.3.4 until STG-37's re-vendor), after F3 and the lift; R3 after R2 | A-12, A-25, A-65 |
| **E393** (the four reads STG-02 serves) | 10 | **AFTER** R2 (E181's framework and reads), as R3, at the accessor's version | WD A13: D-01 0.3.4's shape |
| **E381** ATTACH_LEAD + F31's record | 3 | **AFTER** the successor origin (WD A4). One PIN per act until SSC is built | answer R1, WD A12, A-59, A-63 |
| **E382** REATTACH_LEAD | 10 | **AFTER** E381 and the reopen reads | answers R1, R9b, R9d; A-59; A-63; the operator's record of 2026-12-05 on V2's reaffirm (not in the repo; note owed) |
| **E383** APPROVE_INTEGRATION | 7 | **AFTER** STG-26's qualified record, HAS-B3's fence owners (the ADC grant store, ATTACH's generation), CNI in the enum (with A3), AEV's TB01, the `packages` and `assurance` reads, and STG-37 | answers R2, R3, R4; WD A12 |
| **E390** DECIDE_WORK_PROPOSAL | 5 | **AFTER** A3 vendors the pinned g3-0.6.2 bytes (WIS), and in step with F8's cut-over (A-60). Step 5 is unchanged before the cut-over (A-60 PLA-13.g): the Ticket-plan decision of 2026-12-06 changes practice for Ticket plans, not the oracle or the gate, and the scoping of `aew operator confirm plan` to Story and Epic plans is carried by that UAT fix on main, not by this track. F8's cut-over joins V1's critical path (the operator's answer of 2026-12-06 (option a), §9.1) | answers R4, R5, R7; A-60; the Ticket-plan decision of 2026-12-06 |
| **E391** CREATE_PROPOSED_WORK | 4 | **AFTER** the successor origin and F8 §1's build (the OI record and `aew instruct` under F-a′, from IR-01 to IR-04 and IR-09); the instruction record's adoption is done (the operator's adoption of 2026-12-06 (A-66)); the capture verification (IR-08) is a separate F8 piece, run in parallel; it gates only records on the local-chat channel and is not on E391's path | answer R6; WD A3, A4, A7; A-66 |
| **The instruction record** and `aew instruct` (F8's first piece) | 4 | **ROW OWED** (the Lead's register PR). Adopted (the operator's adoption of 2026-12-06 (A-66); STG-39); built as F8 §1's build (the OI record and `aew instruct` under F-a′, from IR-01 to IR-04 and IR-09); the capture verification (IR-08) is a separate F8 piece, run in parallel; it gates only records on the local-chat channel and is not on E391's path; its question 1 is answered (the operator's answers of 2026-12-06, §9.1) | A-66; answer R6 (notes on E391 and F8); the operator's decisions of 2026-12-05 on admission through the local channel and on single use |
| **E392** DELEGATE_NEW_WORKER (+ CONTINUE_ELIGIBLE_WORK's real owner) | 6 | **AFTER** the successor origin (WD A4), the ADC grant store and delegated issuer, STG-26 with HAS-B5, and A-52 RHC's row | answer R2; WD A13 |
| **STG-26** the host assessor | 6, 7 | Designed and sized: four PRs (A-61, "First build cut"), plus the operator's root acts on the operator's Rocky 8 VM. Outside wave 1; it may start on `feature/post-uat` (the operator's answers of 2026-12-06, §9.1). PR 2's brief names the sudoers drop-in (HAS-B7, §9.1) as a precondition of the operator's root acts | A-61 |
| **A-64's product PR** (the read-only Lead base) | 6, 7 | **ROW OWED** (with LBS-B1 to LBS-B3); it may start on `feature/post-uat` (the operator's answers of 2026-12-06, §9.1) | A-64, briefed from LBS-07 |
| **The A-59 SSC build** (`seat_attach`, HEB's seat-setup hold SSC-14, the G3 current-key file SSC-R12) | 3, 10 | **ROW OWED.** `HEB_ALREADY_FENCED`'s wording is A-62's (0.10's notes, kept by 0.11) | A-59, A-62 |
| **ADC's transition classifier** (ADC-02.l) | 10 | **ROW OWED** | the operator's record of 2026-12-05 on V2's reaffirm (not in the repo) |
| **STG-37** (the design stage; the register PR assigns its row) D-01 0.3.5 and its deployment items | 7 (W09), 8, 10 | **ROW OWED.** Adopted and selected 2026-12-06 as A-65, with A-22's extension; publication through the Lead's PR, then the increments in §8, sized when its build is planned. Its build may start on `feature/post-uat` (the operator's answers of 2026-12-06, §9.1) | A-65 |
| **G3 owner enum** (g3-0.6.2) | 5, 7, 13 | Content adopted (answer R7); `g3-0.6.2-candidate` pinned 2026-12-06 (the operator's decisions of 2026-11-30 and 2026-12-01, pointers of 2026-12-06); pinned, not deployed: A3's batched reinstall vendors it | answer R7; A-59 SSC-R12 |
| **SYS-46** | none | `register: []`; W0 files E181 and the Lead's register PR the rest | - |
| **E97, E98; E308; E230** | none | After STG-14; Unscheduled; Unscheduled | - |
| **E406** batched publishing | none | After V-01 | answer R3 |
| **I-7's eleven 0.9 actions; the other 32 of 0.8's 42** | none | After V-01 | - |

**V-01's actions** (ten): CONTINUE_ELIGIBLE_WORK and DELEGATE_NEW_WORKER (E392), ATTACH_LEAD (E381), REATTACH_LEAD (E382),
REAFFIRM_ELIGIBLE_CHILD_GRANTS (with E382, no PIN: WD A12), CREATE_PROPOSED_WORK (E391), DECIDE_WORK_PROPOSAL (E390),
APPROVE_INTEGRATION (E383), ADOPT_MANIFEST_EDIT and SET_STEERING_MODE (STG-14). **Reads:** `attachments` (+ `{id}`),
`attention`, `assurance`, `resolve`, `work/{kind}/{id}`, `packages` (E181), `waiting`, `continuation-state` (E393).

---

## 3. STG-14 (I-6) in detail

### 3.1 What I-6 requires, against what exists

| Rule | Missing |
|---|---|
| I6-00a, I6-11, I6-12 | The vendored 0.11 wire, a generalised carrier, one member per subject, the owner dispatch table |
| I6-01b | Translating `ChangedSinceRead` to each owner's stale reason (`MODE_STALE`, `DEFINITION_STALE`, `POLICY_STALE`, `QUALIFICATION_STALE`, `EXPOSURE_STALE`) |
| I6-06 (P08) | The generation-start record, its version, 0.11's reasons, the O-01 owner handler, the endpoint's raise re-pointed |
| I6-04 (P14), I6-05 (P04), P11's profile half | IF-13's revision store, transitions, setting-type table and handlers; one settings mechanism for the CLI and TUI doors |
| I6-02, I6-03 (P06, P07) | The issuer, its decisions, narrowing and widening, `rate_basis` and window |
| I6-08, I6-09 (P12, P11) | IF-13's records; the assessor is STG-26 (A-61) |
| I6-07 (P10) | The handler (held `RESOURCE_WRITER_NOT_QUALIFIED` until E98) and R01's consume |
| I6-10 | A declaration's automation-row field; held steps |
| D-01 reads I-6 lists | Not D-01 0.3.4 routes; served locally by `aew settings show` and status lines until a D-01 revision carries them |

### 3.2 The PRs, in order

Sizes: S one small PR; M a normal PR; L large. Each PR names its requirement IDs and carries the surface-map entry of
any new command. **The wave-1 briefs (A1, B1a, C1a, D1) are complete here; §6 adds only their merge slot.**

**A1. The O-01 wire, vendored and unimported (S-M; wave 1).** New `src/aew/o01/`: `adopted.py` (accessors `registry()`,
`refusals()`, `schema()`, `o01_errors()`, `wire_version()`), the four wire files of `docs/contracts/A-63/` vendored by
sha under `src/aew/o01/adopted/` (with the `pyproject.toml` package-data line), and the package
`src/aew/o01/owners/__init__.py` (the owner-handler protocol, with an empty dispatch table). Nothing outside `aew.o01` imports it.
- **Admitted first:** 0.8's 42, derived from A-39's registry, never a hand list. The served set derives from the dispatch
  table, and a protected member with no owner is refused at the preview (WD A5).
- **No move of the canonical bytes before A3:** `canonical` and `set_digest` stay in `aew.stg02.wire`, which
  `g3_adapter.py:34`, `g3client.py`, `g3/aew_g3/wire.py` and `g3/acceptance_replay.py:9` use. A1 neither moves nor
  re-exports them.
- **The set-level problem table** stays STG-01 0.5.4's, read through `aew.stg02.adopted.set_problems()` (WD A13), and
  E356 keeps it.
- **Must not change:** `aew.stg02.*`, `g3/`, `g3client.py`, `g3_adapter.py`, `tests/unit/test_g3_overlay.py` or the
  overlay (they retire when A3 moves SET_STEERING_MODE onto `aew.o01`).
- **Tests:** `test_the_vendored_o01_wire_is_byte_equal_to_A-63`;
  `test_the_0_11_registry_carries_the_0_9_and_0_8_registries_byte_equal` (against A-43's and A-39's);
  `test_every_owner_reason_of_every_action_maps_to_an_adopted_code_and_an_unmapped_one_fails_closed` (keyed on
  `refusal-reasons-0.11`); `test_the_vendored_wire_ships_in_the_wheel`; `test_nothing_outside_aew_o01_imports_it_yet`;
  `test_nothing_under_src_or_tests_names_a_withdrawn_contract_copy`.
- **Evidence:** `assurance`; `tools/reference.py render`. IDs: I6-00a, I6-11, I6-12.

**A2. The O-01 carrier and route (M-L). FREEZE, unless additive; after A1, F1 and E181-R1 (the hosts' ADR).** `src/aew/o01/carrier.py`, `ledger.py`, `server.py`:
CS-01 to CS-09 and SW-04/06/07/08 generalised from `stg02/commands.py` and `stg02/ledger.py`; canonical bytes from
`aew.stg02.wire`; G3 consume at allocation; one member per subject before any owner state (I6-11); the served set and
the preview refusal per WD A5; successor and delegated origins `HELD ORIGIN_NOT_ESTABLISHED` until they exist. Loopback
for the operator's UID by peer check, recorded as an amendment section of the ADR E181-R1 creates.
- **Its fail-closed map covers** 0.11's `SEAT_SETUP_HELD` (on 19 of 53 actions) and ACCEPT_MISSION's
  `INHERITED_MODE_IN_FORCE`.
- **The additive condition:** no `aew` command, launch, broker or endpoint starts or calls it; its entry point
  (`process_kind.py`) is registered and not started; the dispatch table is empty. If a builder cannot meet that, A2
  waits for the freeze lift (§9.1); its base is `feature/post-uat`.
- **Tests** (port `stg02/server.py`'s conformance driver): one subject twice is `INVALID_REQUEST` before owner state
  (I6-X07); a replayed client key is a lookup; a protected member where G3 does not count is held; an action with no
  owner is never consumed; one result per member in order; `test_no_aew_command_starts_the_o01_route_by_default`.
- **Reference:** `o01_commands.py`/`o01_server.py` readers beside `tools/reference_families/stg02_*.py`. Lands after
  F1. IDs: I6-11, I6-01b, O01-02, O01-09, O01-13, CS-01 to CS-09.

**A3. G3 reads the new wire (S, plus the batched reinstall). FREEZE; after A2 and the enum bytes.** `g3/aew_g3/wire.py` takes the registry and
schema from `aew.o01.adopted`; `canonical`/`set_digest` move to `aew.o01.wire` (re-exported from `aew.stg02.wire` until
A4); O-01's `wire_version` becomes `o01-command-0.11-candidate`; the overlay retires and SET_STEERING_MODE's owner
becomes R01 (answer R7).
- **One reinstall unit per host, the operator's act** (answer R7; A-59 SSC-R12): A3, the g3-0.6.2 owner-enum PR and the
  KeyStore `current` file, with a wheel carrying O-01 0.11. A3 adds no G3 bytes. If they cannot land together, the
  operator is told before either reinstall is due.
- **Tests:** `test_canonical_bytes_and_the_set_digest_are_unchanged_by_the_move`;
  `test_g3_renders_every_i6_member_within_30_lines`; `test_g3_consumes_for_wis_cni_r01` (its bytes wait for the pinned
  g3-0.6.2); `tests/integration/test_g3_endpoint_adapter.py` on the new wire. IDs: I6-12, G3-03.

**B1a. R-01's per-generation mode record, dormant (S-M; wave 1).** A generation-start record at `CRAWL` with an
R-01-issued `mode_version`, and a null slot for SMP-03's inherited record (WD A6; A-56), beside today's steering state;
and a pure `steering.owner_check(state, target)` returning I6-06.a's reasons through `approval.prior`. It reads no
`steering.enabled`. The slot names the SMP-10 check that will read it; until E230 nothing is inherited, so
`INHERITED_MODE_IN_FORCE` never fires.
- **Must not change:** `effective`, `raise_mode`, `lower`, `_raise_problem` (`steering.py:538-545`; until B2 moves it to
  `steering.enabled`, WD A6), `take_default`, `g3_adapter.mode_version`/`raise_set`/`moved`, any refusal code, the
  surface map, Lead-facing text. It imports nothing from `aew.o01`.
- **Shared:** `control.schema.json`'s `steering` (`:634`; `:635` on `feature/post-uat`, which also adds a consult
  `mode`, a different key) and `tests/helpers/invariants.py` (risk R13).
- **Tests:** `test_a_new_lead_generation_gets_a_crawl_record_with_a_version`;
  `test_the_owner_check_refuses_a_superseded_mode_version_as_mode_stale`;
  `test_lead_mode_raise_and_lower_refusals_and_the_g3_raise_target_are_unchanged_by_b1a`;
  `test_effective_mode_is_unchanged_by_the_generation_record`; `test_steering_loop.py` and
  `test_g3_endpoint_adapter.py` green and unedited. IDs: I6-06.a, I6-06.g (record only).

**B2. SET_STEERING_MODE on the route, and the cut-over (M-L). FREEZE** (it changes Lead-facing text); after B1a, A2 and A3
(R01 is a G3 owner only from A3's reinstall). R-01's handler on
B1a's `owner_check`, and the cut-over WD A6 scopes: `steering.enabled`, its readers, the `execution.schema.json`
addition and the migration; `take_default`'s `"source": "default"` record and the standing fallback removed;
`raise_mode`/`lower` refusing with 0.11's reasons (`PERSISTENCE_*` as SMP-01/02 owner refusals while E230 is unbuilt,
the leaves sent null); `raise_set` submitting through the carrier. The typed-code fallback stays where G3 does not count.
- **Tests:** `test_a_new_lead_generation_starts_at_crawl_and_no_raise_can_name_it_before_its_record` (I6-X04);
  `test_a_generation_starts_at_crawl_and_lapses_to_crawl`; `test_a_policy_naming_mode_without_enabled_keeps_its_raises`;
  `test_a_raise_reaches_r01_only_through_the_o01_carrier`; `test_set_steering_mode_refusals_map_to_adopted_codes` (all
  20 at 0.11); `test_no_admission_check_reads_the_mode`.
- **Evidence:** step 13 reaches the owner and, with F2, lands; a vertical dispatch run at the head. IDs: I6-06, .a, .b,
  .f, .g, I6-R01, I6-X04.

**C1a. IF-13's revision store and setting-type table, dormant (M-L; wave 1).** `src/aew/engine/if13.py` (revisions,
transitions with a controller-issued identity, I6-04.a's checks returning owner reasons) and
`src/aew/policy/setting_types.py`, derived from `execution.schema.json` and reading `config_paths` for locators. It
classifies `steering.mode` as a setting per WD A6, and leaves room for `steering.enabled` (B2). It types E164's
`aew policy route` and `aew policy model allow` as settings (answer R9c). IF-13's store will later absorb HAS-11's
interim records (A-61 HAS-B2).
- **Must not change:** `manifest_pin_ok` and every launch read, `aew manifest adopt`, `config_paths`,
  `engine/configuration.py`, `aew settings show`'s output, the configuration digest. Nothing from `aew.o01`.
- **Shared:** `schemas/__init__.py` (`SCHEMAS`, `:25`), `invariants.py`, `control.schema.json` if the store is control
  state.
- **Tests:** the store-level I6-X03 and I6-X09 tests; `TRANSITION_UNSETTLED`;
  `test_the_containment_lane_is_not_a_setting`;
  `test_the_setting_types_cover_policy_route_and_model_allow_as_typed_settings`;
  `test_settings_show_and_the_configuration_digest_are_unchanged_by_c1a`;
  `test_launches_read_the_adopted_pin_not_the_store`. IDs: I6-04.a to .d, .f (store level), IF13-03, IF13-10 to 15.

**C2. ADOPT_MANIFEST_EDIT and REQUEST_PROFILE_CHANGE, and the cut-over (M-L). FREEZE; after C1a, A2 and D2.** IF-13's handlers;
launches and `manifest_pin_ok` read the effective revision after a migration (each adopted pin becomes revision 1);
`aew manifest adopt` (`operator_adopt.py`) re-routes to ADOPT_MANIFEST_EDIT (answer R9c); a route setting pins
in-flight invocations and is checked at dispatch under answer R8 (the paid test is
`profile_credential(...) == API_KEY` per harness and provider on `feature/post-uat`, never a new list).
- **Tests:** a project adopted before C2 keeps its pin as revision 1; a route edit leaves a running invocation on its
  route (I6-X02); a failed route never falls back; one test per reason; `test_a_subscription_login_route_is_not_paid_and_needs_no_policy`.
- **Evidence:** step 12 reaches the owner. IDs: I6-04, I6-04.e, I6-05, I6-09.

**C3. One settings mechanism for the CLI and TUI doors (M). FREEZE; after C2, F2 and B2 (risk R4).** From a typed `(path, operation, value)`
it builds, previews, asks the G3 consent, submits and reports the transition. `aew settings set` is its CLI door
(`OPERATOR_ONLY`, refused inside a session). E164's two commands ship as its typed settings (answer R9c). The dashboard
never approves (A-59's 2026-12-01 checkpoints record); its door **waits on the designer** and is not built here.
- **Tests:** `test_settings_set_needs_no_lead_seat_and_no_lead_credential`;
  `test_the_cli_and_tui_doors_reach_the_same_mechanism_and_refusals`; `test_a_dashboard_read_session_grants_no_write`.
- A scripted-operator driver for step 12, and the setup step's issuance PIN (recorded, uncounted; answer R8). IDs:
  I6-04, O01-16.

**D1. The resource policy issuer, dormant (M-L; wave 1).** `src/aew/policy/issuer.py` and
`standing-policy.schema.json`: decisions, revisions, revocation, narrowing rules, and `rate_basis` derived from
`usage.NAMED` (never a hand list) with its window.
- **Must not change:** `policy/execution.py`, `harness/usage.py`, `harness/usage_live.py`, or any admission, dispatch
  or launch. It reads the counters' names through `run-usage.schema.json`, never the live meter's internals.
- **Tests:** a widening is not a narrowing (I6-02.b); zero is a valid ceiling; an undeclared `rate_basis` counts every
  counter; a predecessor revision stays immutable; `test_no_admission_or_dispatch_path_reads_the_issuer_yet`;
  `test_the_first_policy_is_issued_per_provider_account_at_setup` (record level). IDs: I6-02.b, .c, I6-03, IF10-05.

**D2. NARROW_OR_REVOKE_STANDING_POLICY and ISSUE_STANDING_POLICY (M). FREEZE; after D1 and A2.** The issuer's handlers, the first
issuance at setup (answer R8), and I6-02.d at admission (reading the adapter-neutral meter, `harness/usage_live.py`).
- **Tests:** I6-X01; I6-03's race; a reducing type is never held by an activation row (I6-10). IDs: I6-02, .a, .d, .e,
  I6-03, I6-10.

**E1. REVOKE_HOST_QUALIFICATION (S-M). After C2, STG-26 PR 2 and V-01; not on V-01's path.** For V-01, revocation is
STG-26 PR 2's interim root command (A-61 HAS-11). E1 is IF-13's revocation identity and handler; it migrates the interim
revocations (HAS-B2) and refuses `NOTHING_QUALIFIED` until an assessment exists (HAS-06 reads `NOT_ESTABLISHED` then).
- **Tests:** I6-X10; `test_a_host_revocation_never_withdraws_g3` (I6-08.d); tests against PR 2's revoke records. IDs:
  I6-08, .a to .d, I6-R04.

**E2. REQUEST_CHARGE_RECONCILIATION (S). After the enum bytes and A3.** Held `RESOURCE_WRITER_NOT_QUALIFIED` until E98.
Tests: I6-X05; I6-07.c. IDs: I6-07, .a to .e, I6-R03.

**A4 = E356. Retire the STG-02 carrier and server (M). After A3, F1, F3, E393, STG-37's version set and the web
developer.**
- **Delete:** `stg02/commands.py`, `server.py`, `ledger.py`, `world.py`, `worlds/`, and `reads.py` once E393 serves its
  reads; retire `g3_overlay.py` and `overlay/` (after A3); the `aew.stg02.server` entry in `process_kind.py` (`:56`),
  the `stg02_commands*`/`stg02_server*` reference families, and `oracle.py`'s `commands, server` import (after F1/F3).
- **Keep:** `adopted.py`, `adopted/`, `wire.py` (re-export), `outage.py`, `outage_host.py`, `outage_store.py`.
- **Do not change `web/`.** A4 comes after STG-37's version set and the web developer's move to 0.3.5 (§8).
- **Tests:** the ported conformance cases on the real route; `test_no_module_imports_the_retired_carrier`.

**STG-14 total:** 13 PRs (A1, A2, A3, A4, B1a, B2, C1a, C2, C3, D1, D2, E1, E2). Four are in wave 1 (A1, B1a, C1a, D1),
plus A2 if additive.

---

## 4. The dependency graph and the critical path

`=LIFT=` marks the operator lifting the feature freeze. Left of it is dormant and additive; every cut-over is right of
it. The lift is the end of the UAT's second part, in the operator's words (§9.1).

```
 SLICE 1 (V-01 fixes): [E374] [E378] [E380] [E373 + E163 withdrawn]
 WAVE 1 (exception)                                   =LIFT=   CUT-OVERS
 [W0] [A1] + [F1] + [E181-R1] ------------------------> [A2] -> [A3 + enum bytes + KeyStore current = one reinstall]
 [F1] [F3, after F1] ---> [A4 = E356, after A3, E393, STG-37's version set and the web developer]
 [F2] -> [C3]
 [B1a] ---------------------------------------------> [B2, after A2 and A3] => step 13 (with F2)
 [D1] ----------------------------------------------> [D2: setup issuance, after A2] -> [C2] -> [C3, after B2 and F2] => step 12
 [C1a] --------------------------------------------------------------------^
 [E181-R1] + [F3] -----------------------------------> [R2 reads] -> [R3 = E393] -> A4   (at the accessor's version)
 STG-26 PR1 -> PR2 (+ the operator's root acts on the qualified host) -> PR3 -> PR4 (+ LBS-03's cases)
 [A-64 product PR]   C1a/C2 + STG-26 PR2 -> [E1, after V-01]
 [successor origin (WD A4)] -> [F31 + E381 ATTACH] -> [SSC build] -> [E382 REATTACH + reaffirm]  => steps 3, 10
 [A-66 adopted (done)] -> [F8 §1: OI record + aew instruct, under F-a′] -> [E391]                => step 4
 [capture verification (IR-08)]: a parallel F8 piece for local-chat records, off E391's path
 [enum bytes + A3] + [F8 cut-over (A-60)] -> [E390]                                               => step 5
 [enum bytes + A3] -> [E2] (held RESOURCE_WRITER_NOT_QUALIFIED until E98)
 [successor origin] + [ADC grant store + delegated issuer] + STG-26 + [HAS-B5] + [RHC row] -> [E392]  => step 6
 [A-65 publication] -> [0.3.5 re-vendor + version set] -> [0.3.5 reads] + [readers, G3 message] ; [web client]
 STG-26 + A-64 + [HAS-B3: grant store, ATTACH's generation] + [AEV TB01] + [packages/assurance reads]
   + [CNI with A3] + STG-37's reads -> [E383]                                                     => step 7
 E406: after V-01
```

Every action PR above (E381, E382, E390, E391, E392, E383) waits on A2 and the lift; each G3-protected one (E381,
E382, E390, E383) also on A3.

**The critical path to the strict gate** (V1, V2 and V4 green). V1's steps 3 to 8 all need their actions landed
(`tests/helpers/vertical/oracle.py:102-114`), and V2 and V4 inherit V1 (`INHERITS`, `:134`). Items 3 to 5 are parallel
chains after item 2; item 6 waits on 3 and 5:
0. Slice 1;
1. wave 1's approved eight (none started);
2. the freeze lift, then A2 and A3 (the route and G3 on 0.11). STG-26's four PRs with the operator's acts on the
   operator's Rocky 8 VM, A-64's product PR, and STG-37's publication and re-vendor may start now on
   `feature/post-uat` (§9.1), in parallel;
3. the successor origin (WD A4), then F31 + ATTACH (step 3);
4. the instruction record is adopted (A-66, done); F8 §1's build (the OI record and `aew instruct` under F-a′,
   from IR-01 to IR-04 and IR-09), then E391 (step 4); the capture verification (IR-08) runs in parallel, off this
   path; E390 (step 5) at F8's cut-over, so V1 green waits on F8 (§9.1);
5. the ADC grant store and delegated issuer, and STG-26's qualified result with HAS-B5, then E392 (step 6);
6. STG-37's reads and HAS-B3's fence owners (the grant store, ATTACH's generation), then E383 (step 7) and the step-8
   reads: V1 green, with item 4's E390 at F8's cut-over;
7. D2, then C2 (step 12): V4 green;
8. the SSC build, then E382 with the reaffirm (step 10): V2 green.

**The longest pole is STG-26:** designed and sized (A-61), but its result still needs the operator's root acts, HAS-B3,
HAS-B5 and A-64's split. A `QUALIFIED` result is not guaranteed by the four PRs (A-61, "Honest limit").

**The shortest visible win is STG-14's:** B2, C2, C3 and A3 (steps 13 and 12), with D2's setup issuance before C2. They
wait only on A2, wave 1 and the freeze lift.

---

## 5. Parallel lanes and their file ownership

One builder per lane. A file under "shared" is merged by risks R1 to R6 and R13.

| Lane | PRs | Owns | Touches shared | Waits on |
|---|---|---|---|---|
| **S. Slice 1** | E374, E378, E380, E373 | per WD §C | `v01-burn-down.md` | nothing |
| **A. Wire core** | A1, A2; then A3, A4 | `src/aew/o01/**` except `src/aew/o01/owners/<owner>.py`, which lanes B, C and D own; `tools/reference_families/o01_*.py`; `tests/unit/test_o01_*.py`, `tests/integration/test_o01_route.py`; from A3, `g3/aew_g3/wire.py`, `g3/aew_g3/keys.py` (`current`), `src/aew/g3client.py`, `src/aew/stg02/wire.py`, the retirement of `g3_overlay.py` and `overlay/`, the deletions in §3.2 A4 | `pyproject.toml`, `src/aew/process_kind.py`, `docs/reference/*`, the hosts' ADR | nothing (A1); A1, F1, E181-R1 (the hosts' ADR) (A2); the lift, A2, the enum bytes (A3); A3, F1, F3, E393, STG-37's version set, `web/` (A4) |
| **B. R-01 steering** | B1a; then B2 | `steering.py` (B1a adds functions only), `src/aew/o01/owners/r01_steering.py`, `tests/unit/test_steering_generation_record.py`; B2 also WD A6's readers (`api.py`, `presentation.py`, `errors.py`, `surface/contract.py`) and `g3_adapter.py` | `control.schema.json` (`steering`), `execution.schema.json` (B2), `invariants.py`, `docs/reference/*`, `surface-map.yaml` (B2) | nothing (B1a); the lift, B1a, A2, A3 (B2) |
| **C. IF-13 settings** | C1a; then C2, C3; E1 after V-01; E2 after A3 | `engine/if13.py`, `policy/setting_types.py`, `schemas/profile-revision.schema.json`, `tests/unit/test_if13*.py`; C2 `o01/owners/if13.py`, `operator_adopt.py`; C3 `settings_change.py`, `cli/settings_commands.py` | `schemas/__init__.py`, `control.schema.json` (if control state), `invariants.py`; C2 also `config_paths.py`, `configuration.py`, `engine/base.py`, `api.py`, `policy/execution.py`; reads `harness/containment/routes.py` (`feature/post-uat`); C3 also `lead_broker.py`, `surface-map.yaml` | nothing (C1a); the lift, C1a, A2, D2 (C2); C2, F2, B2 (C3); C2, STG-26 PR 2, V-01 (E1); A3 (E2) |
| **D. Issuer** | D1; then D2 | `policy/issuer.py`, `schemas/standing-policy.schema.json`, `tests/unit/test_issuer*.py`; D2 `o01/owners/issuer.py` | `schemas/__init__.py`, `invariants.py`; D2 also `policy/execution.py`, `harness/usage.py`, `harness/usage_live.py` (read), `api.py` | nothing (D1); the lift, D1, A2 (D2) |
| **E. D-01 reads** | R1; then R2, R3; STG-37's re-vendor and version set, its reads and the capability-status readers | `src/aew/d01/**`, `tests/unit/test_d01_*.py`, `tests/integration/test_d01_*.py` | `dashboard/server.py` (the switch only), `process_kind.py`, the hosts' ADR | nothing (R1); R1, F3, the lift (R2); R2 (R3) |
| **F. Vertical instrument** | F1, F2, F3 (one builder: F1, then F2, then F3) | `tests/helpers/vertical/*`, `tests/acceptance/test_vertical_path.py` | `v01-burn-down.md`; never `vertical-uat.md` | nothing (F1, F2); F1 (F3) |
| **G. Host assessor** | STG-26 PRs 1 to 4 | `aew.host_assessment` and its install (A-61) | `g3/install.sh`'s pattern (read), HEB's launch path, doctor | the operator's word on the freeze (PR 1); each PR on the one before |
| **L. Lead base** | A-64's product PR | per LBS-07 | the Lead's launch and containment | its register row; the operator's word on the freeze |
| **W. Board and register** | W0; the Lead's register PR | `systems.yaml`, `future-work.yaml` + `notes.d/`, `decisions-due.yaml` | the rendered pages | nothing |

**No wave-1 PR imports a module another wave-1 PR adds** (AGENTS.md §3). B1a, C1a and D1 import nothing from `aew.o01`;
their handlers are B2, C2 and D2. F3 reads `aew.d01` through a reference reader tolerant of its absence.

**Lanes G and L, and STG-37, open new systems.** On `feature/post-uat` the board's `wip_limit` (`systems.yaml:14`)
does not apply until that branch merges to `main`, where it applies again (the operator's answers of 2026-12-06, §9.1). Encoding it in `systems.yaml` and `tools/systems.py check` is the Lead's own small change on `feature/post-uat`, owed, not made here.

---

## 6. Wave 1: the list, in merge order, with the briefs §3 does not hold

**When.** The operator started wave 1 on 2026-11-30 as an exception to the feature freeze ([future-work.md](future-work.md)
§1). It runs two PRs at a time, within the Lead's open-PR cap. At `352bd9d9` no wave-1 branch or PR exists. Slice 1
(§2) runs before or beside it.

**The constraint every wave-1 brief carries** (the operator's, in the exception): dormant and additive, each PR with its
pin test, and nothing the operator or the Lead uses changes before the UAT: `aew` commands and their output, refusal
codes, defaults, effective steering modes, what launches read, G3 consent content, Lead-facing text and the vertical's
counts. The freeze stands until the operator finishes the UAT's second part: "the freeze is until today when i finish the
second part of the uat" (the operator's answers of 2026-12-06, §9.1). Every cut-over (A2 unless additive, A3, B2, C2, C3, D2, R2) waits for that lift. A reviewer who finds a
change to anything on that list raises it as a major.

**Bases.**
1. This plan merges into `feature/post-uat`.
2. The wave-1 code PRs target `feature/post-uat` (the operator's answers of 2026-12-06, §9.1).
3. Risk R13's shared-file rule also covers `feature/post-uat`'s edits: a wave-1 PR merged after them re-runs the
   schema, invariant and reference tests.
4. The cut-overs merge after `feature/post-uat` reaches `main`.

**Merge order** (the same as risk R12), in pairs: W0 + A1; F1 + F2 (one builder: F1, then F2); then B1a, C1a, D1 and E181-R1 two at a time.
These are the approved eight. Then F3 (after F1) and A2 (additive until the lift), which the operator has let start on
`feature/post-uat` (§9.1). A PR merges its base only when it conflicts.

1. **W0: the board and the wire target (S, docs only; lane W).**
   - **Scope:** list E181 under a system in `systems.yaml` (SYS-46, or its own read-wire system); correct STG-14's Work
     ("O-01 0.8 (42 actions)") and SYS-29's and SYS-46's framing to O-01 0.11 (A-63), by register notes; no
     `wip_allowance` is needed: the limit does not apply on `feature/post-uat` (risk R9).
   - **Done already:** the wave-1 list, E181's lift, the freeze exception (#683); C4 and E329 (#634).
   - **Its neighbour, the Lead's register PR for the 2026-12-01 and 2026-12-05 answers:** rows for STG-37, the
     follow-on rows A-65 names (O-02's move to 0.3.5, the IF-13 run-record format, G3 starter roles, SSC's owner note), the
     instruction record and `aew instruct` (A-66; its design stage STG-39), its capture verification, the local-channel
     confirmation (F-c), the SSC build, ADC's transition classifier, A-64's
     product PR and LBS-B1 to LBS-B3, and I5-08's `source.owner` question; notes for the 2026-12-05 adoptions and the
     ten 2026-12-01 operator records the adopted positions name; E382's case list; closing or narrowing decisions-due
     E381 and STG-26; SYS-46's register list; the instruction record's local-channel confirmation build; the
     `aew instruct` step-4 count in `vertical-uat.md` (the operator's change); the V2-forced and V2-kill oracle
     expectation (with E382). E390's decision-due item is met: g3-0.6.2 is pinned.
   - **Tests:** `tools/register.py render` committed; `python tools/systems.py check` on the actual base;
     `tests/unit/test_v01_burn_down.py`; the docs-link and ledger tests.
2. **A1** (§3.2).
3. **F1: the oracle reads a set of owner actions (S; lane F).** `Facts.owner_action` (`oracle.py:143`) becomes a set;
   `part_state` (`:206-221`) tests membership; `code_facts` (`:178-203`) unions the STG-02 carrier with `aew.o01.owners`'
   dispatch table (A1, O-01 0.11) through a reference reader tolerant of its absence, so F1 does not wait on A1.
   - **Must not change:** any step's state, any count, `vertical-uat.md`.
   - **Tests:** `test_the_oracle_derives_the_same_states_before_and_after_the_repoint` (golden over all 13 steps);
     `test_an_action_any_carrier_hands_to_an_owner_reaches_an_owner`; `tests/unit/test_v01_burn_down.py`.
4. **F2: the vertical's G3 driver, the raise path untouched (M; lane F).** A scripted-operator driver that types the
   PIN at the test G3 service (`tests/helpers/g3.py`) and records `Ledger.pin_entered` (`ledger.py:304-322`) only for a
   step whose wire action has landed. The test service stays on today's pinned owner enum, with the ADC label, until
   A3. If standing it up makes G3 count for the scenario's project, F2 is held until B2, and the PR says so.
   - **Must not change:** the steering raise's path, `approvals`, `pin_reentries`, any step state, `vertical-uat.md`,
     or `pin_budget` (`oracle.py:271`; the A-59, A-60 and answer-R8 budget changes are later amendments at their
     cut-overs).
   - **Tests:** the report's counts equal before and after F2; a PIN only at a landed G3 step; a PIN beyond the budget
     counts under `pin_reentries`; `test_g3_does_not_count_in_the_vertical_world_until_b2`.
   - **Evidence:** a vertical dispatch run at the head with counts equal to the last re-measure (`8c85f377`, or the
     latest at the base).
5. **B1a, C1a, D1** (§3.2).
6. **E181-R1: the D-01 framework, unmounted by default (M; lane E).** `src/aew/d01/`: the version header, no-store,
   nondisclosing 404s, recipient entitlement and the problem matrix, read from `aew.stg02.adopted` (no second copy), at
   whatever version the accessor holds: 0.3.4 today, 0.3.5 after STG-37's re-vendor (§8). It names no version itself. It serves no read
   and is mounted only behind an off-by-default switch. It creates the hosts' ADR.
   - **Must not change:** the default dashboard's routes, headers or security surface, `web/`, `aew read`.
   - **Tests:** `test_the_default_dashboard_serves_exactly_todays_routes`;
     `test_a_d01_route_answers_the_adopted_problem_for_an_unknown_id_without_disclosing`;
     `test_the_d01_framework_reads_the_schema_from_stg02_adopted`.
7. **Outside the approved eight:** F3 (the oracle reads E181's served routes through a reference reader, golden as F1;
   additive, test-helper only) and A2 if additive. Each needs the operator's word before it starts.

---

## 7. The designer's items: where each is answered

The designer's records rule; this table only points. "Waits on the designer" items are not planned here.

| # | Item | Answered by | Status | Unblocks |
|---|---|---|---|---|
| 1 | The host assessor | A-61 HAS (adopted 2026-12-05); answer R2 | Answered; register row STG-26 (the design stage is the designer's STG-36, A-61) builds it as four PRs | E383, E392, strict V1 |
| 2 | E381's designs: ATTACH_LEAD, REATTACH_LEAD, APPROVE_INTEGRATION; Q-C1, Q-C2, Q-C3, Q-D2 | answers R1, R4, R9d; WD A12; A-59 SSC; A-63 (nullable classification) | Answered | E381, E382, E383 |
| 3 | The G3 owner enum (Q-D5) | answer R7; A-59 SSC-R12; the operator's decisions of 2026-11-30 and 2026-12-01 (pointers of 2026-12-06) | Answered and pinned 2026-12-06: `g3-0.6.2-candidate` (WIS, CNI, R01; not AEV); pinned, not deployed; vendored, with the bridge's retirement, in A3's one batched reinstall. E390's decisions-due item is met | E390, E383, E2, A3 |
| 4 | How the Lead reaches the wire (Q-D3); the successor origin and its authentication (Q-D4) | WD A3, A4 | Answered; only where the O-01 route is hosted stays an implementation choice (the hosts' ADR) | E391, E392 |
| 5 | The dashboard's write door | - | **Waits on the designer** (undesigned), after V-01 and I-6's settings door. Settled: the dashboard never approves (A-59, quoting the operator's 2026-12-01 checkpoints record) | C3's dashboard door |
| 6 | The first standing policy | answer R8 | Answered | C2, D2 |
| 7 | An owner the deployment does not serve | WD A5 | Answered (the final form for V-01) | A2 |
| 8 | SMP's leaves and the wire target | A-62, A-63 | Answered: O-01 0.11 carries A-56's leaves | A1, A3, B2 |
| 9 | D-01 additions | A-65, D-01 0.3.5 (tag `STG-37-d01-0.3.5`): the operator's adoption of 2026-12-06 (A-65), in `docs/contracts/` once the publication PR lands | Answered: adopted and selected; built per §8 | E383 (W09), A4, E181's R2 and R3 |
| 10 | Steering's on-switch and lapse | WD A6 | Answered | B1a, B2, C1a |
| 11 | Confirmations | WD A13 | Answered; whether A-52 RHC releases step 6a is checked in E392's brief | E393, E392, A2 |
| - | O-01's next revision (`HEB_ALREADY_FENCED`'s meaning, the seat-target items) | A-62 (O-01 0.10: the two seat leaves, `SEAT_SETUP_HELD`, and `HEB_ALREADY_FENCED`'s meaning in its notes), kept by A-63; A-59 SSC-05 | Answered; nothing is owed | the SSC build, E382 |
| - | The instruction record's adoption | A-66; answer R6; the operator's decisions of 2026-12-05 | Done: the operator's adoption of 2026-12-06 (A-66), IR revision 2, design stage STG-39. `aew instruct` is the channel while capture is unverified, and a record is single use; its question 1 is answered (the operator's answers of 2026-12-06, §9.1). Its capture verification (IR-08) is a Lead or builder task, not design: a parallel F8 piece that gates only records on the local-chat channel, not E391 | E391 |
| - | Unsigned drafts: whether a continue may relaunch (E400); MCP instructions in the Lead's pool (E367); policy-bounded Lead waivers after F8's cut-over | - | **Wait on the designer** and the operator | later |
| - | Index rows for I-7's protected types (I7-R06) | - | The operator's question: the draft is done, and its questions 1 and 2 are the operator's, each with a recommendation | later |
| - | The qualified host's sudo credential cache (A-61 HAS-B7) | the operator's answers of 2026-12-06 | Answered: (b), no cache (§9.1) | STG-26 PR 2's precondition only |

---

## 8. The PRs after wave 1, sized, with their evidence

Each action PR carries its owner handler, a test for every reason of its map, its consent rendering test (≤30 lines),
its oracle part, its driver, and a vertical dispatch run at its head. Rows marked "row owed" wait for the Lead's
register PR.

| Increment | PRs | Size | Evidence |
|---|---|---|---|
| Slice 1 (WD §C) | 4 | S-M each | each closes its row, edits the burn-down, cites a vertical run at its head |
| Successor origin (WD A4) | 1 | M | `test_a_successor_member_needs_the_brokers_authenticated_session_never_a_body_field` |
| The instruction record + `aew instruct` under F-a′ (F8 §1's build, IR-01 to IR-04 and IR-09; register row owed by the Lead) | 1 | M | the consumed-record case refused `ORIGIN_SOURCE_MISSING` |
| The capture verification (IR-08): a parallel F8 verification task, off E391's path (register row owed by the Lead) | 1 | - | a local-chat record is admitted only after it passes |
| The local-channel confirmation (F-c, IR-04.c), the channel the 2026-12-05 decision gives `aew instruct` (register row owed by the Lead) | 1 | M | `aew instruct` confirmed through the local-channel check; a plain `yes` at the terminal until then |
| E391 CREATE_PROPOSED_WORK | 1-2 | M | step 4 reaches WIS; the cases in IR-09 |
| E390 DECIDE_WORK_PROPOSAL, after the enum bytes and with F8's cut-over | 1 | M | step 5 follows the unit's tier (no PIN below Class 3; a PIN at Class 3-4); the oracle takes step 5's protection from the class; the plan-accept shell call goes |
| ADC grant store + delegated issuer | 2-3 | L | `test_a_delegated_member_with_a_grant_for_another_intent_is_refused` |
| CONTINUE_ELIGIBLE_WORK real HEB + E392 | 2 | M-L | step 6 lands; maps include `SEAT_SETUP_HELD` |
| E181 reads R2 (`work/{id}`, `resolve`, `attention`, `assurance`, `packages`) | 3-4 | M each | W1 to W5 per read; step 8 served |
| E393 (R3) | 1-2 | M | step 10's two reads stay served after E356 |
| F31 + E381 ATTACH_LEAD + `attachments` | 2-3 | M-L | step 3 lands with one PIN until SSC is built |
| The A-59 SSC build (row owed) | sized from A-59 | M-L | none on an unchanged setup from the local channel; SSC-R07's counts |
| ADC's transition classifier (row owed) | 1 | M | V2-forced and V2-kill as the operator's 2026-12-05 record expects |
| E382 REATTACH_LEAD + the reaffirm step | 1-2 | M | step 10 lands; the resume code counts under `pin_reentries` only where it is used (answer R9b) |
| STG-26 (A-61, "First build cut") | 4 | L | gates HAS-Q01 to HAS-Q18 as A-61 assigns them |
| A-64's product PR (row owed) | 1 | M | per LBS-07 |
| AEV readiness with TB01 + CNI packages | 2-3 | L | W09's prerequisites |
| E383 APPROVE_INTEGRATION | 1-2 | L | step 7 lands; V1 strict green |
| G3 enum (g3-0.6.2), in A3's reinstall | 1 | S | `test_g3_consumes_for_wis_cni_r01` |
| The Lead's publication PR for A-66 (the instruction record), beside A-65's | 1 | S | the Lead opens it, outside #632 |
| STG-37 step 1: A-65's publication (its three wire files, `MANIFEST.json` and the README, by the design record's publication tool, as #687 and #693 were, its `--check` run named in the PR) | 1 | S | the Lead opens it, outside #632 |
| STG-37: the 0.3.5 re-vendor into `aew.stg02.adopted`, and STG-02's single `D01_VERSION` (`stg02/wire.py:27`) split into a version set | 1 | M | 0.3.4 and 0.3.5 bodies each validate at their own version; `capability/status.py`'s `D01_SCHEMA` (`:40`) reads the set, never a second constant. **Design choice not in the records:** whether the producer serves both versions during the move, or only 0.3.5 |
| STG-37: the 24 new reads, and A-22's capabilities-and-runs extension selected with them | about 6-8, grouped by owner | M each | each read built, served and passing its conformance cases, which lifts its A-53 CRD-04 hold; W09's reads first |
| STG-37: the capability-status readers | 1 | S-M | `aew read` and `capability/status.py` report 0.3.5 |
| STG-37: the web client (`web/src/stg02/`) | 1 | M | the web developer's, not this plan's builders: listed for order only |
| STG-37: G3's recovery message | 1 | S | **design choice:** its wording and where it shows are not in the repository; the Lead asks the designer if the adoption's deployment list does not fix them |
| STG-37: a G4 re-record | 0-1 | S | only if the outage reader (`aew.stg02.outage`) moves. This plan's A4 keeps it in place, so none is planned |
| E406 batched publishing | - | - | after V-01, not in the totals |

**Totals:** STG-14 13 PRs; Slice 1 4; STG-26 4; STG-37 about 10-13 (the web client and the publication outside them);
the rest of V-01's subset about 25-35 PRs.

**CI and proof lanes:** every PR has `assurance` green at its head, and its touched tests run locally with an absolute
`PYTHONPATH`. Action PRs cite a `vertical` dispatch run (shadow, not a gate) at the head. G3-touching PRs (A3, B2, the
enum PR) run `tests/integration/test_g3_endpoint_adapter.py` and say that hosts need the batched reinstall.

---

## 9. Risks, contradictions and questions

### 9.1 Settled, and the as-built notes that stand

**Settled** (each was a contradiction in the draft): the wire target (A-63 for commands, A-65 for reads); the first standing policy (answer R8);
steering's default and lapse (WD A6, with B2 carrying the split and the migration); and Q-C4, which classes G3 is worth
its cost for, answered class by class on 2026-11-30 (the operator's standing-seat-consent decision, items 1-3, and
answer R9d; A-59), with A-60's PLA-15 moving W01 and W16 below Class 3. What remains, which further approvals move to
G3 and the typed bindings, is E403: the designer's, best taken after V-01's PIN counts are measured.

**What V-01's step 5 proves before F8, given the 12-06 Ticket-plan decision:** the operator chose on 2026-12-06 that,
as adopted, F8's cut-over joins V1's critical path. Step 5 and the oracle are unchanged (the operator's answer of
2026-12-06 (option a)).

**Answered by the operator's answers of 2026-12-06:**
- **The wave-1 base:** the wave-1 code PRs base on `feature/post-uat` ("feature/post-uat").
- **Starts:** F3, A2, STG-26, A-64's product PR and STG-37's build may start, all on `feature/post-uat` ("they can
  start on the post uat branch").
- **The freeze lift:** "the freeze is until today when i finish the second part of the uat". Every cut-over waits on
  that; §6 and risk R9 follow from it.
- **HAS-B7** (A-61), as recommended: (b), no sudo credential cache on the qualified host. The operator installs a
  sudoers drop-in, `Defaults:<account> timestamp_timeout=0`, and checks it with `visudo -cf`. STG-26 PR 2's brief
  names that drop-in as a precondition of the operator's root acts; PR 2 is no longer blocked on HAS-B7.
- **The instruction record's question 1**, as recommended: (b). A redraft in the same Lead generation, of an open root
  proposal that has not been accepted, carries the consumed record forward, and the old proposal closes `SUPERSEDED`.
  One record still backs at most one root. E391's cases are the cases in IR-09. The record
  is adopted (the operator's adoption of 2026-12-06 (A-66)); E391 waits on F8 §1's build (the OI record and `aew instruct` under F-a′, from IR-01 to IR-04 and IR-09);
  the capture verification (IR-08) is a separate F8 piece, run in parallel; it gates only records on the local-chat channel and is not on E391's path.
- **The systems board's limit:** "drop the limit for feature/post-uat. when that branch merges the uat will be done and
  thus we will have signed off on almost half of current systems". The board's `wip_limit` does not apply on
  `feature/post-uat` until it merges to `main`; it applies again at that merge. Encoding it in `systems.yaml` and `tools/systems.py check` is the Lead's own small change on `feature/post-uat`, owed, not made here.

**Standing as-built notes:**
- **C4.** SET_STEERING_MODE's owner label is `ADC` (`g3_adapter.py:39`), a recorded bridge. It ends at A3's batched
  reinstall (answer R7).
- **C5.** `aew manifest adopt` stays and re-routes to ADOPT_MANIFEST_EDIT (E331, #641); E164's two commands are built
  as C3's typed settings (answer R9c).
- **C6.** The Lead's `lower` changes the mode outside SET_STEERING_MODE, as I-6 lists under "Not covered"; kept (the
  operator's board decisions of 2026-11-06, item 2; WD A6).
- **C7.** The paid class and the rate unit need per-request counters, which E97's meter supplies. D2 enforces at
  admission and between effects only, and says so.

### 9.2 Risks to running in parallel, and how merges stay green

- **R1.** `docs/reference/*` is regenerated by almost every PR: on a conflict run `tools/reference.py resolve`.
- **R2.** Register notes are `notes.d` files; `future-work.md` conflicts go through `tools/register.py resolve`. Only
  lane W edits `systems.yaml`.
- **R3.** `engine/api.py` and `errors.py`: each lane appends in its own section. Owner reasons are wire reasons, not
  new `AEWError` codes.
- **R4.** `surface-map.yaml` and `lead_broker.py`: only C3 adds a command; B2 changes refusal lists. C3 merges after B2.
- **R5.** The O-01 route is not an `aew` command, so it has no surface-map entry; `commands.md` is its as-built record.
- **R6.** One owner each: `aew.o01.adopted` for the O-01 wire (A1), the pinned G3 schema for G3. A3 merges alone, with
  the batched reinstall (answer R7).
- **R7.** A consent is never burned on an unbuilt owner: the preview refuses first (WD A5).
- **R8.** F1 before A2; F3 before R2 and A4; F2 before any G3 step lands. A PR that closes a C12 row edits the
  burn-down in the same change (`tests/unit/test_v01_burn_down.py`).
- **R9.** The board's limit: at `352bd9d9`, 9 of 12 (`systems.md`); 10 of 12 on `feature/post-uat` (`6469bf3d`, adding
  SYS-41). Wave 1 opens three systems: 12 on `main`, within the limit ([future-work.md](future-work.md) §1); 13 on
  `feature/post-uat`, the base the operator chose. The limit does not apply on `feature/post-uat` until it merges to
  `main`, and applies again at that merge (the operator's answers of 2026-12-06, §9.1). Encoding it in `systems.yaml` and `tools/systems.py check` is the Lead's own small change on `feature/post-uat`, owed, not made here. Run `python tools/systems.py
  check` on the actual base once that change lands.
- **R10.** `web/` is the web developer's. A4 lands only after they have moved off `web/src/stg02/`, and STG-02's four
  D-01 routes stay until E393 replaces them.
- **R11.** G3 reinstalls are the operator's acts on each host: one batched reinstall (A3, g3-0.6.2, the KeyStore
  `current` file, the O-01 0.11 wheel). None before the lift.
- **R12.** Merge order: wave 1 as §6; after the lift A2 (if held), A3 alone with the reinstall, B2, D2, C2, C3, R2, R3,
  then A4 last; E2 after A3; E390 at F8's cut-over; E1 after V-01. One at a time; a red base first.
- **R13.** Shared files: `pyproject.toml` package-data; `schemas/__init__.py` (`SCHEMAS`); `control.schema.json`
  (`steering`); `tests/helpers/invariants.py`; `policy/execution.py`; `surface/contract.py`; `harness/usage_live.py`;
  the hosts' ADR. `feature/post-uat` is a party to `control.schema.json`, `invariants.py`, `engine/api.py`,
  `policy/execution.py`, `surface/contract.py`, `surface-map.yaml`, `systems.yaml` and `harness/usage_live.py`, and adds
  `harness/opencode/meter.py` and `harness/run_events.py`. Append in a section of one's own, keep both on a conflict,
  and re-run the schema, invariant and reference tests after the merge.
- **R14.** The freeze: every wave-1 PR carries its pin test (§6).

### 9.3 Open questions for the operator

None remains open: the operator's answers of 2026-12-06 settled every question this plan put to the operator (§9.1).

The dashboard's write door is the designer's, after V-01 and I-6's settings door (§7 item 5). The operator's other
open questions (E400, E367, I7-R06, policy-bounded Lead waivers) do not block the wire.

The designer quick-checked §7 and §9 at `0a6b981c` (CLEAR).

---

## 10. The facts each PR consumes, and their owners (derive, don't restate)

| Fact | Owner (the one accessor) | Consumers |
|---|---|---|
| The action registry | `docs/contracts/A-63/action-registry-0.11.json` via `aew.o01.adopted.registry()`; 0.8's 42 from A-39's | A2, A3, F1, the reference reader, the served set |
| The refusal map | `refusal-reasons-0.11.json` via `aew.o01.adopted.refusals()` | every handler; tests enumerate it |
| Targets and `wire_version` | `o01-command-0.11.schema.json` via `aew.o01.adopted.schema()` | carrier validation, G3 render limits, B2/C2/D2 |
| Canonical bytes and the set digest | `aew.stg02.wire` until A3; `aew.o01.wire` (O-01 0.11) from A3 | carrier, G3, `aew read` |
| The set-level problem table | `aew.stg02.adopted.set_problems()` (WD A13), kept by E356 | A2 |
| The D-01 schema and problem matrix (0.3.4 today; 0.3.5, A-65, after the re-vendor) | `aew.stg02.adopted`, kept by E356; 0.3.5's source bytes are the designer's adopted copy until A-65's publication, then `docs/contracts/` and the vendored copy | E181-R1, R2, R3, F3, STG-37's reads |
| The D-01 versions served | STG-37's version set, replacing `aew.stg02.wire.D01_VERSION` | the producer, `capability/status.py`, `aew read` |
| What the D-01 producer serves | its route table, via a reference reader | the oracle |
| G3 standing | `aew.g3standing.standing` | carrier origin, `g3_adapter.choose` |
| The G3 owner enum | `g3/aew_g3/g3-wire.schema.json` (pinned) | A3, E2 |
| The current Lead generation | control state `lead` via `aew.engine.lead_ops` | B1a, B2 |
| The mode and its version | `steering.effective` today; B1a's record from B2 on | B2, the loop, status lines |
| Whether steering is on | `steering.enabled`, from B2 (WD A6); a row in C1a's table | B2's readers |
| Policy digests and pins | `Kernel.policy_digests`, `POLICY_PINS` | B1a, C1a (read only) |
| The functional snapshot | `aew.engine.configuration` | C2 |
| Setting paths, types and owners | `config_paths` (locators); `aew.policy.setting_types` from `execution.schema.json` | C1a, C2, C3 |
| A binding's prior value | `aew.engine.approval.prior` | B1a, C1a, D1 |
| The usage counters' names | `aew.harness.usage.NAMED`, `run-usage.schema.json`; the live meter (`harness/usage_live.py`, `harness/opencode/meter.py` on `feature/post-uat`) consumes them and is never forked | D1, D2 |
| A step's state and the PIN budget | `tests/helpers/vertical/oracle.py` | F1, F2, every PR's evidence |
| Thresholds | `docs/implementation/vertical-uat.md` (the operator's), amended by E379 (answer R3) and, at their cut-overs, A-59, A-60 and answer R8 | read only |
| What the code is | `docs/reference/` via `tools/reference.py` | every PR re-renders |

---

## Appendix A. History: the sizing of 2026-11-26 (A.2 and A.3 only)

Rows E390 to E393 and the burn-down cite "the wire sizing of 2026-11-26 at `eece01e5` (its §2 and §3)"; these are those
two tables, unchanged, with their citations at `eece01e5`. **They are history, not current:** §2 to §8 supersede them.
Read them with these changes: R(n) counts are 0.8's (0.11 changes fourteen actions, for example SET_STEERING_MODE 12 to
20); "G3*" owners are answered by answer R7; row 4's setup policy by answer R8; rows 8 and 9 by answers R1 and R9d and
A-59; row 10 by WD A12; rows 17 to 19 by answers R4 to R6 and R10 and A-60; row 23 by answer R2; row 31 by A-61 and
STG-26; row 39 by E331 (#641) and answer R9c; row 40 by A-62. In A.3, E393 owns the four STG-02 reads. The other
sections of the sizing (A.1 and A.4 to A.10, which the tables below still name) are in draft revision 4 of
this file, at `345d16ce` (this PR's history: reachable only if #632 is merged with a merge commit, as it is to be).

### A.2 The 42 O-01 actions

**Key.**
- **Wiring:**
  - **A** is admission: the registry row, the schema branch, the owner handler.
  - **G3** is the consume path. "G3*" means the owner is outside the pinned G3 wire's `ConsumeRequest.owner` enum
    `['ADC','HEB','IF13','RESOURCE_POLICY_ISSUER']` (`g3/aew_g3/g3-wire.schema.json`, `$defs/ConsumeRequest`), so it
    cannot consume without a G3 wire change (A.4.2).
  - **R(n)** is the refusal map, with n owner reasons in `refusal-reasons-0.8.json`.
  - **CAS** names the version the target binds (I6-01b; A-24 SW-07 idempotency through the shared key ledger, A.4.1).
- **V-01:**
  - **needs** means the oracle's 13 steps cite the action (`oracle.py:96-130`), or V01-01 holds it.
  - **later** means no step cites it.
  - **unknown** carries its evidence.
- **Size:** S is one small PR. M is one to two PRs. L is three or more, or an owner that does not exist yet.

"Exists today" is what on `main` does the same act, and is never the wire action itself. The only wire admissions that
exist are in the frozen STG-02 carrier, `src/aew/stg02/commands.py`: `CONTINUE_ELIGIBLE_WORK` against fixture HEB
(`:226-238`), and protected members consumed with no effect (`:196-225`).

| # | Action | Origin, direction | Owner | Exists today | Wiring | V-01 | Size | Dependencies | Open design questions |
|---|---|---|---|---|---|---|---|---|---|
| 1 | CLOSE_ATTACHMENT | G3, REDUCING | HEB | `aew lead release` (`cli/commands.py:233`) | A, G3, R(6), CAS attachment+generation | later (exit is the harness's own act, step 9) | M | the HEB attachment record (F31) | C02/C05's child dispositions on close |
| 2 | SUSPEND_GRANT | G3, REDUCING | ADC | nothing (no ADC grant record) | A, G3, R(6), CAS grant version | later | M | the ADC grant store | none |
| 3 | LIFT_OPERATOR_SUSPENSION | G3, P/I | ADC | nothing | A, G3, R(6), CAS suspension | later | S | #2 | none |
| 4 | ISSUE_STANDING_POLICY | G3, P/I | RESOURCE_POLICY_ISSUER | partly: the execution policy's limits through `manifest adopt` (`commands.py:155`) | A, G3, R(6), CAS predecessor revision | unknown: only V4 with a provider that needs a policy (I6-R02) | L | the issuer's records; E97 meter, E98 qualification; the rate unit (STG-14 note) | I6-B7 (the widening's display) |
| 5 | REQUEST_PROFILE_CHANGE | G3, P/I | IF13 | partly: `manifest adopt` | A, G3, R(6), CAS snapshot | later | M | the IF-13 controller (#39) | none |
| 6 | DELEGATED_CANCEL | delegated grant, REDUCING | HEB | `invoke cancel` (`work_commands.py:414`), `harness stop` (`:483`); in the STG-02 carrier it is `NOT_MODELLED` (`stg02/commands.py:180-181`) | A, delegated origin, R(4), CAS operation | later | M | the delegated-grant issuer (A.4.3) | none |
| 7 | CONTINUE_ELIGIBLE_WORK | delegated grant, P/I | HEB | `stage continue` (`commands.py:296`), `work dispatch` (`work_commands.py:216`); the STG-02 carrier admits it against fixture HEB (`stg02/commands.py:242-256`) | A, delegated origin, R(4) **plus the owner causes the map lacks** (`SLICE_OWNER_REASONS`, `stg02/commands.py:68-72`, gap STG02-BE-01), CAS work revision + attachment + generation | **needs** (step 6) | M | real HEB eligibility (C18 axes); the delegated-grant issuer | **The refusal map lacks HEB's own causes** (STG02-BE-01). A-43's 0.9 adds reasons to this action (erratum E-1). Check whether that closes it |
| 8 | ATTACH_LEAD | G3, P/I | HEB | `aew opencode` → `lead_acquire` (`lead_ops.py:198-219`), no challenge | A, G3, R(8), CAS predecessor generation | **needs** (step 3) | M–L | the HEB attachment state (F31), the attachments read, the oracle repointed (A.4.4) | **Q-C1** (ceremony); L02's functional association |
| 9 | REATTACH_LEAD | G3, P/I | HEB | seat resume (`lead_ops.py:244-290`), with a conditional typed code (`:258-265`) | A, G3, R(8), CAS predecessor + successor | **needs** (step 10) | M | #8; the attention, attachments and continuation reads; #10 | **Q-C2**; keep the resume code? (Q-O3) |
| 10 | REAFFIRM_ELIGIBLE_CHILD_GRANTS | successor, P/I | ADC | implicit: resume moves active invocations to the new generation (`lead_ops.py:284-290`) | A, successor origin, R(15), CAS child + prior grant version; "repeat is refused `PRECONDITION_STALE` (`ALREADY_REAFFIRMED`)" (A-25) | **unknown**: V2's reopen happens with work running (burn-down C7: "the counted takeover … interrupts the implementer"), and A-32 L03 says A04 "reaffirms only eligible child grants before protected effects". The oracle's step 10 does not cite A04 | M | ADC grants; ADC-02.l's routine classification | Is A04 on V01-01's path? (Q-D2) |
| 11 | SWITCH_ACTIVE_WORK_CONTEXT | successor, P/I | HEB | nothing direct | A, successor, R(7) | later | S | the successor origin | none |
| 12 | PREPARE_CONTEXT_HANDOFF | successor, P/I | HEB | nothing (A-32 L11: "do not alias existing `aew lead handoff`") | A, successor, R(6) | later | M | K-01 provenance | none |
| 13 | LEAD_RELEASE_OWN_SEAT | successor, REDUCING | HEB | `lead release` (Lead credential) | A, successor, R(5) | later | S | #8 | none |
| 14 | HANDOVER_LEAD | G3, P/I | HEB | `lead handoff offer|accept` (`commands.py:205-212`) | A, G3, R(13) | later | M | ADC's routine-or-compromise classification | none |
| 15 | TAKEOVER_LEAD | G3, P/I | HEB | `lead takeover`, typed code (`lead_ops.py:385-410`) | A, G3, R(10) | later (a breach in V-01, never on its path) | M | as #14 | none |
| 16 | CANCEL_PENDING_LEAD_HANDOFF | G3, REDUCING | HEB | `lead handoff cancel` (`commands.py:218`) | A, G3, R(9) | later | S | #14 | Why is a reduction of the Lead's own offer G3? (A.1.5) |
| 17 | CREATE_PROPOSED_WORK | successor, P/I | WIS | `work create` (`work_commands.py:122`); the typed tool `ticket_draft` (`surface/contract.py:313`), not projected on an empty project (burn-down C3) | A, successor, R(15), CAS project revision | **needs** (step 4) | M | the successor origin (A.4.3); the burn-down's E373 and Q4 | Q4 (interim `ticket_draft`?) |
| 18 | DECIDE_WORK_PROPOSAL | G3, P/I | WIS | `plan accept` (`work_commands.py:367`, `work_ops.py:758`); named only in a comment at `engine/scope_ops.py:6` | A, **G3***, R(16), CAS proposal revision | **needs** (step 5) | M | E351 (the plan decision kind), Q8; the G3 owner enum | Q-C3 |
| 19 | CANCEL_OR_REPLACE_TICKET | G3, P/I | WIS | `work cancel` (Story/Epic only, `work_commands.py:244`) | A, G3*, R(20) | later | M | WIS revisions | none |
| 20 | ANSWER_DECISION_NEED | G3, P/I | WIS | `authority accept|reject` (`commands.py:352-363`), partly | A, G3*, R(17) | later (E335's owner table routes the decisions on V1's path) | M | E335/E350; I5-08a's content read | none |
| 21 | APPROVE_INTERFACE_CHANGE | G3, P/I | CNI | nothing | A, G3*, R(17) | later | M | CNI links (A-41) | none |
| 22 | DECIDE_DISCRETIONARY_REVIEW | successor, P/I | AEV | `work dispose` (`work_commands.py:302`), partly | A, successor, R(16) | later (E335 makes review acceptances the Lead's) | M | AEV's finding classes | none |
| 23 | DELEGATE_NEW_WORKER | successor, P/I | ADC | `work assign` (`work_commands.py:178`), `invoke create` (`:403`) | A, successor, R(17), CAS grant | **needs** (step 6) | L | ADC grant issuance; **A-52's resource-ceilings row** ("step 6a's implementer, until the resource-ceilings row is adopted as well", A-51 AP5 Not covered); AP5-04 | Is RHC (A-52) enough to release step 6a? |
| 24 | REVOKE_LINEAGE | G3, REDUCING | ADC | nothing | A, G3, R(10) | later | M | ADC lineage records | none |
| 25 | ADJUST_LEAD_AUTONOMY | G3, P/I | ADC | nothing (steering is a different type) | A, G3, R(12) | later | M | ADC grants | Can it carry the "publish if clean" grant the ledger anticipates? (Q-C3) |
| 26 | OVERRIDE_RISK_FLOOR | G3, P/I | ADC | `gate waive` within policy (`work_commands.py:526`) | A, G3, R(20) | later | M | ADC floors | none |
| 27 | AUTHORIZE_EXTERNAL_EFFECT | G3, P/I | ADC | nothing | A, G3, R(21) | later | L | AP5-02, AP5-03, the host assessor | none |
| 28 | REQUEST_HOLD_RESOLUTION | successor, P/I | AEV | nothing as a request | A, successor, R(19) | later | M | AEV holds (I4-07) | none |
| 29 | REQUEST_INDEPENDENT_REASSESSMENT | successor, P/I | AEV | nothing | A, successor, R(16) | later | M | AEV independence row | none |
| 30 | REFER_HELD_RESULT | successor, P/I | HEB | nothing | A, successor, R(18) | later | M | HEB held results | none |
| 31 | APPROVE_INTEGRATION | G3, P/I | CNI | `integrate publish` (`work_commands.py:660`, `integration_ops.py:815`); the typed tool `integration_publish` (`contract.py:364`) | A, **G3***, R(22), CAS readiness version + package digest | **needs** (step 7) | **L** | (1) I5-08a: "held with `CONTENT_READ_UNAVAILABLE` until a selected read shows the package" (`I4-PROFILE.md:233`), so it needs the `packages` and `assurance` reads; (2) **I4-06/AP5: held `POLICY_UNAVAILABLE` until "the host assessor's current capability assessment … is qualified"** (A-51 AP5-01). A-51: "None exists today, for any profile". **The host assessor (STG-26) has no register row** (E308 Notes); (3) AEV readiness with a trust basis (A-49 TB01); (4) the G3 owner enum | Q-D1 (the assessor); Q3 (a compatible rebuild) |
| 32 | STOP_CHILD_NOW | G3, REDUCING | HEB | `harness stop` (`work_commands.py:483`) | A, G3, R(13) | later | M | HEB custody | none |
| 33 | RELEASE_CHILD_TO_MANUAL | G3, REDUCING | HEB | nothing | A, G3, R(13) | later | M | as #32 | none |
| 34 | CANCEL_CHILD_OPERATION | G3, REDUCING | HEB | `invoke cancel` | A, G3, R(13) | later | S | as #32 | none |
| 35 | DISCARD_HELD_RESULT | G3, REDUCING | HEB | nothing | A, G3, R(14) | later | S | HEB held results | none |
| 36 | REQUEST_BACKGROUND_RERUN | successor, P/I | HEB | `work redispatch` (non-mutating, `work_commands.py:223`) | A, successor, R(22) | later | M | IF12-13, no replay | none |
| 37 | ABANDON_INTERRUPTED_EXECUTION | successor, REDUCING | HEB | `stage abandon` (`commands.py:296`), `work reconcile` (`work_commands.py:294`) | A, successor, R(14) | later | S | none | none |
| 38 | NARROW_OR_REVOKE_STANDING_POLICY | G3, REDUCING | RESOURCE_POLICY_ISSUER | nothing | A, G3, R(13), CAS policy revision | later | M | #4 | none |
| 39 | ADOPT_MANIFEST_EDIT | G3, P/I | IF13 | `manifest adopt` (`commands.py:155`, `OPERATOR_DECIDED`, `lead_broker.py:95-96`); E331 and E164 planned | A, G3, R(18), CAS effective revision + snapshot | **needs** (step 12, V4) | **L** | the IF-13 revision store and transitions (I6-04.d; E308 is the rest); a typed settings schema; E331/E164 overlap; the STG-14 note of 2026-11-14 (one settings mechanism for the dashboard, the TUI and the CLI) | I6-B4 (several settings per consent); does E331's terminal adopt survive I-6? (Q-O4) |
| 40 | SET_STEERING_MODE | G3, P/I | R01 | **built through the operator endpoint, not O-01**: `lead mode raise` (`operator_commands.py:49`), the G3 bridge (`g3_adapter.py:37`), the overlay labelled owner `ADC` "because the pinned G3 wire allows only four owners" (`src/aew/stg02/g3_overlay.py:1-10`) | A, **G3*** (bridged today), R(12; 0.9 adds more) | **needs** (step 13, steering) | S–M | the G3 owner enum; A-56 SMP (unbuilt) | Does A-56's persistence ship with it? |
| 41 | REQUEST_CHARGE_RECONCILIATION | G3, P/I | R01 | nothing (`aew usage show` reads only, `cli/usage_commands.py:19`) | A, G3*, R(13) | later | M | E97 meter, E98 | none |
| 42 | REVOKE_HOST_QUALIFICATION | G3, REDUCING | IF13 | nothing | A, G3, R(11) | later | M | the host assessor's records | none |

**V-01 needs 10 actions** (#7, 8, 9, 17, 18, 23, 31, 39, 40, plus #10 if A04 is on the path): the seven the burn-down's
Q7 names, and the three non-G3 ones of steps 4 and 6. **The other 32 are later.**


### A.3 The D-01 reads

D-01 0.3.4 (A-25's OpenAPI) has **20** routes, not 16. E181 lists 16 and leaves out the four STG-02 serves:
`waiting`, `runs/{execution_id}`, `continuation-state/{work_id}` and `owner-operations`
(`src/aew/stg02/server.py:220-240`, "a D-01 route this slice does not serve (16 of the 20)"). Those four are served from
the fixture world, with the real engine state where `--project` is given (`stg02/world.py:126-165`, `EngineSource`),
and **every stamp unqualified** (`stg02/reads.py:1-8`). When E356 retires STG-02, **the four have no production row**
(Q-R1). Two of them are on V-01's path (step 10).

W1 is the provider, W2 the website, W3 the composed journey, W4 runtime security, W5 the useful product (E181). Every
read needs W1 and W4. A read on V-01's path also needs W3. A read the site shows needs W2, and a read the operator acts
on needs W5. "Dashboard today" is the provisional `/api/v1` route that already projects the same owner's records
(`src/aew/dashboard/server.py:248-300`): a source to port, not a D-01 producer.

| Route | Today's source | W-needs | V-01 | Size | Dependencies |
|---|---|---|---|---|---|
| `/v1/read/attachments` | nothing as D-01; the seat is in the engine's `lead` record (`lead_ops.py`) | W1, W3, W4, W5 | **needs** (steps 3 and 10, L01/L07) | M | the HEB attachment record (F31), #8 |
| `/v1/read/attachments/{attachment_id}` | nothing | W1, W4 | needs with the list (nondisclosing 404) | S | as above |
| `/v1/read/attention` | dashboard `/attention` | W1–W5 | **needs** (step 10, U01) | M | E335's owners; A-44 blocked-on-you |
| `/v1/read/assurance/{subject_kind}/{subject_id}` | dashboard `/evidence`, `/work/{id}` (partly) | W1–W5 | **needs** (step 8, U03; and W09's I5-08a read) | M–L | AEV readiness with a trust basis (I4-10, TB01) |
| `/v1/read/resolve` | nothing | W1, W3, W4 | **needs** (step 8, U03) | M | identity resolution over the owners |
| `/v1/read/work` | dashboard `/work` | W1–W5 | unknown (the site's journey; no step cites it) | M | WIS records |
| `/v1/read/work/{work_kind}/{work_id}` | dashboard `/work/{id}` | W1–W5 | **needs** (step 8, L12) | M | as above |
| `/v1/read/work/{work_kind}/{work_id}/packages` | nothing (candidates are in engine state) | W1, W3, W4, W5 | **needs, indirectly**: W09 is held without it (I5-08a) | M | CNI packages, `digest`, `source_closure_ref` |
| `/v1/read/capabilities` | dashboard `/capabilities` | W1, W2, W4 | later (step 11 uses `aew doctor`; "P03's read … stays owed", `oracle.py:124-125`) | M | IF-13 assessments (E308) |
| `/v1/read/coverage` | nothing | W1, W2, W4 | later (E260 builds on it) | M | E260, E108 |
| `/v1/read/holds/{hold_id}/recovery` | nothing | W1, W4, W5 | later | M | AEV-issued hold options |
| `/v1/read/knowledge` | dashboard `/knowledge` | W1, W2, W4 | later | S–M | K-01 |
| `/v1/read/knowledge/{knowledge_id}/versions/{version_id}` | dashboard `/knowledge/{id}` | W1, W2, W4 | later | S | K-01 versions |
| `/v1/read/knowledge/{…}/activity` | dashboard `/activity` (partly) | W1, W2, W4 | later | S | as above |
| `/v1/read/research/claims/{claim_id}` | nothing (RX-01 is not built) | W1, W4 | later | M | RX-01 (A-43's I-7) |
| `/v1/read/runs` | dashboard `/runs` | W1–W5 | unknown | M | HEB runs |
| *(not in E181)* `/v1/read/waiting` | STG-02, fixture + engine (`server.py:220`) | W1, W3, W4, W5 | **needs** (step 10, U01) | M (port) | Q-R1 |
| *(not in E181)* `/v1/read/continuation-state/{work_id}` | STG-02 (`server.py:227-228`) | W1, W3, W4 | **needs** (step 10, C18) | M (port) | the six owner axes (C18) |
| *(not in E181)* `/v1/read/runs/{execution_id}` | STG-02 | W1, W4 | unknown | S (port) | — |
| *(not in E181)* `/v1/read/owner-operations` | STG-02 (`server.py:223`) | W1, W4 | unknown: reconciling an O-01 receipt (A-25 U05/U09/L03) | M (port) | the real O-01 owners |

**V-01's read subset:** `attachments` (and `{id}`), `attention`, `assurance`, `resolve`, `work/{kind}/{id}` and
`packages`, plus `waiting` and `continuation-state` from STG-02. That is 8 to 9 routes.
