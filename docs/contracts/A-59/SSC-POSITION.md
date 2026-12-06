<!--
generated: do not edit; regenerated from the adopted design text (see README.md)
position: A-59
source: 30-stages/STG-34-standing-seat-consent/adopted/ssc-r4/SSC-POSITION.md
source-sha256: 53c5ed970d8ce7ab626441fdb00e627da03cc0ba564aedbf2cda3fc20ec0fb70
edits-sha256: 02255ffe9e2272be8a589a4f4e88257bacaefead2ab6500a23f7fe453caa3d32
-->

# The Lead's seat consent stands per unchanged setup (PROPOSED, revision 4)

**Namespace:** `SSC-`
**Status:** proposed, revision 4, 2026-12-05. It amends the per-act consent of `ATTACH_LEAD` (L02) and `REATTACH_LEAD` (L03), the readings listed below, both actions' O-01 targets, and the refusal maps of the actions a held seat refuses (`SSC-14`). It adds one HEB hold state.
- **What it amends** (each for L02/L03 only, unless it says otherwise):
  - A-25's profile line for L02/L03 (STG-01 v0.5.4 `30-stages/STG-01-first-release-expansion/build/v0.5.4/00-DESIGN/SELECTION-PROFILE-AND-SUBSTITUTABILITY.md:22`):
    - "Protected consent binds installation, exact predecessor, successor, Lead, profile, classification, command args hash and one-use owner operation";
    - "Origin must be verified *before* HEB private state comparisons": on the covered path the local-channel check comes first, and HEB's state is read only after it (`SSC-04`);
    - "Without G3 no protected operation or state-reflecting refusal": a covered attach consumes no G3 consent, and its outcome goes only to the local requester (`SSC-13`).
  - A-25's admission rule (`:53`): "For L02/L03, a single external protected origin record must be issuer- and time-qualified and bound to the complete request, installation, recipient, consent set, client key, intent and exact target". The covered path has no client key and no O-01 target. It is bound instead by `SSC-13`.
  - A-25's CS-06 (`:66`): "Each member is consumed once … Consent to one member never authorizes another". Under this amendment, one consumed member also stands for later covered attaches (`SSC-02`).
  - A-37's `G3-05`, `G3-06` and `G3-08`, read per act: one PIN, one record and one consume establish the standing consent, and a covered attach spends none.
  - The registry's `PROTECTED_G3` origin for L02/L03, as a reading. A covered attach has no `CONSUMED` result of its own, so it is not G3 origin (`G3-13`'s last line). It is admitted under HEB's standing record, which cites the consumed G3 consent that established it (`SSC-03`, `SSC-R05`).
  - A-28's line "establishing one takes `ATTACH_LEAD` or `REATTACH_LEAD`, which are G3-protected" (`30-stages/STG-06-I1-lead-seat-lifecycle/adopted/o01-0.3-i1/I1-PROFILE.md:44`). "G3-protected" now means per act, or under a standing record that a consumed G3 consent established.
  - A-32's L02 owner text, "HEB admits an authority-bearing attachment only with competent operator/governing issuer and G3 as applicable" (`20-register/scope/AEW-86-Action-Classification-2026-10-29-A46.json:615`). "G3 as applicable" now includes a standing record that a consumed G3 consent established.
  - **O-01's targets:** in O-01's next revision, `ATTACH_LEAD` and `REATTACH_LEAD` each gain two leaves, `harness_ref` and `lead_route_ref` (Interfaces). The operator decided this (`00-governance/decisions/2026-12-01-operator-g3-version-tight-seat-one-reinstall.md:24`).
  - **A new HEB owner fact, the seat hold** (`SSC-14`), beside A-28's per-generation facts (`I1-PROFILE.md:189`). The operator decided it, and that it is added here (`00-governance/decisions/2026-12-01-operator-seat-mismatch-holds.md:19-24`, `:33`).
  - **The refusal maps of the actions a held seat refuses** (`SSC-14`): each gains one owner reason, `SEAT_SETUP_HELD`, in O-01's next revision. They include `REATTACH_LEAD`'s map (L03) and `HANDOVER_LEAD`'s map (L05): a held generation refuses an L03 whose leaves differ from the observed tuple, and any L05. This adds a reason and removes none.
  - **The owners of those actions** (ADC, HEB, WIS, AEV and CNI) each refuse them on a held generation. Each reads the hold as an HEB fact, as ADC's A04 reads HEB's transition today. In particular, A04 (`REAFFIRM_ELIGIBLE_CHILD_GRANTS`) reaffirms nothing on a held generation.
  - **A reading of HEB's reattach check** (`SSC-05`), as the operator decided (`00-governance/decisions/2026-12-05-operator-reattach-after-release.md:23`): `HEB_ALREADY_FENCED` refuses a predecessor that a later generation has already succeeded. It does not refuse one fenced by its own release (L14) or close (L04) while the seat stayed vacant. O-01's next revision "rewords that refusal to match. No reason is added or removed" (`:24`). The reword gives the reason this stated meaning where O-01 defines its reasons. The L03 map's code and its `PRECONDITION_STALE` category keep their bytes (`docs/contracts/A-43/refusal-reasons-0.9.json:495`).
  - **A-37's install** (`G3-09`, `G3-14`): it publishes one more read-only file, the current `key_id` (Interfaces).
- **What it keeps, byte for byte:**
  - the 0.9 registry rows (product `docs/contracts/A-43/action-registry-0.9.json:81-102`), and every other registry row: no action is added;
  - the L02 refusal map (`docs/contracts/A-43/refusal-reasons-0.9.json:156-165`). The L03 map (`:490-499`) keeps every reason it has, each with its category, `"HEB_ALREADY_FENCED": "PRECONDITION_STALE"` (`:495`) included. Its only change is the added `SEAT_SETUP_HELD`. The operator's reading of `HEB_ALREADY_FENCED` changes the reason's stated meaning, not these bytes (`SSC-05`);
  - the G3 wire's calls and their bodies, `G3-03`, `G3-04`, `G3-08`'s ledger, `G3-09`'s key custody and retired-key rule, `G3-11`, `G3-12` and `G3-13`;
  - A-25's "Lost response does not start another operation" (`:22`). The covered path meets it (`SSC-13`);
  - A-32's classification bytes;
  - every other protected action's consent.
- **It loosens authority,** so it is the operator's to adopt, by its bytes. Anything here beyond the operator's records comes back to the operator first (`00-governance/decisions/2026-11-30-operator-standing-seat-consent.md:39`). Those points are `SSC-R02`'s, each of which tightens. The two points that revision 3 sent back are now decided by the operator (`SSC-R14`, `SSC-R17`).

**Authority:**
- the operator's decision `00-governance/decisions/2026-11-30-operator-standing-seat-consent.md` (items 1 to 5, `:26-44`);
- `00-governance/decisions/2026-12-01-operator-g3-version-tight-seat-one-reinstall.md` (items 2 and 3, `:24-30`);
- `00-governance/decisions/2026-12-01-operator-seat-mismatch-holds.md` (items 1 to 4, `:19-33`);
- `00-governance/decisions/2026-12-01-operator-own-loop-is-covered.md` (items 1 and 2, `:19-20`);
- `00-governance/decisions/2026-12-05-operator-reattach-after-release.md` (items 1 and 2, `:23-24`).

**Threat model:** the operator's decisions of 2026-10-19 and 2026-10-24: steered agents and AEW bugs, not malicious code run as the operator. AEW's own host code (the dashboard server, the auto-runner, relaunch code) is in model. The protection the record keeps is against a remote request (`2026-11-30-operator-standing-seat-consent.md:9-12`, `:48`).
**Research consulted:** `tools/research_index.py lookup` on `G3-05`, `G3-06`, `G3-08`, `ADC-02.l`, `L02`, `L03`, `SMP-03` and `I6-R01`: none.
**Files:** this file.

## What the adopted text already decides

- **The operator's record** (verbatim, `2026-11-30-operator-standing-seat-consent.md:22`): "yes, standing seat consent per unchanged setup".
  - The setup is "the tuple (project, host, harness, model, profile binding)" (`:27`).
  - "One G3 PIN establishes the consent for it" (`:28`).
  - "After that, an attach or reattach with the same tuple asks nothing, **if it originates from the operator's own local channel**" (`:29`).
  - A fresh PIN "on any change to the tuple; for HANDOVER_LEAD or TAKEOVER_LEAD; after a trust revocation (ADC-02.l) or the operator's withdrawal of the consent; for any attach or reattach requested from anywhere other than the operator's local channel: the dashboard, another device, an automated or scheduled start, or the auto-runner" (`:30-34`).
  - "Classes J, W and P stay as decided or adopted. Only class S changes" (`:35`).
  - The amendment is drafted "on A-56's pattern" (`:38`).
  - "Until it is adopted and built, attach and reattach are one PIN each, as adopted" (`:40`).
  - V-01: "V1's PIN budget after the first session reads publish only (plan and approach under `2026-11-30-operator-lead-accepts-ticket-plans.md`'s tiers), and V2's reopen adds none", and "The oracle derives the seat steps' protection from whether a standing consent covers the tuple" (`:42-43`).
- **The tight rendering and one reinstall** (`2026-12-01-operator-g3-version-tight-seat-one-reinstall.md`). The operator's words (verbatim, `:19`): "yes, tight, one batched reinstall".
  - "O-01's next revision adds `harness_ref` and `lead_route_ref` to ATTACH_LEAD's and REATTACH_LEAD's targets, as required and nullable leaves. The establishing PIN shows all five members of the setup" (`:24`).
  - One batched reinstall per host covers "the owner names and the version bump", "the new target leaves" and "#632 PR A3's G3 change" (`:25-28`).
  - "If those changes need more than one G3 wire version, they are folded into one version before any reinstall, and the combined bytes are shown to the operator before they are pinned" (`:30`).
- **The seat hold** (`2026-12-01-operator-seat-mismatch-holds.md`). The operator's words (verbatim, `:15`): "b, hold it until I approve also make sure the lead is infformed so it isnt wonmxering why things are breaking down".
  - "**(b): the generation is held.** It keeps its seat" (`:19`). Under it: "no new delegation or launch is admitted"; "A04 reaffirms no child grant"; "nothing new is started" (`:20-22`).
  - "It stays held until the operator approves the observed setup with one PIN. That PIN establishes a standing consent for the observed setup. The operator may instead end the generation" (`:24`).
  - "**The Lead is told,** at once and in its own channel": that it is held, why ("the approved setup against the observed one"), what still works, and what the operator must do (`:25-29`).
  - "The hold's reason is the Lead's next step in every typed result (the projection's blocker and its `next`) until the hold clears. Every refusal under the hold names the hold rather than a generic error. The Lead must never be left to infer from failures that it is held" (`:31`).
  - "**The operator is told too,** in the same way as the other checkpoints: the dashboard, and the notifier where enabled" (`:32`).
  - "This is a new hold state that no adopted text has yet. It is added by the SSC position's next revision and adopted with it" (`:33`).
- **The operator's own loop** (`2026-12-01-operator-own-loop-is-covered.md`). The operator's words (verbatim, `:15`): "a, covered. the sweep is fine".
  - "A loop the operator writes and runs in their own foreground terminal is the operator acting, and each rerun is covered. No keypress is added" (`:19`).
  - "**Still a fresh PIN:** AEW's own automated starts. The auto-runner, a scheduled start, the endpoint's autostart and the dashboard each need one" (`:20`).
- **Reopening after a release or a close** (`2026-12-05-operator-reattach-after-release.md`). The operator's words (verbatim, `:19`): "right its just fixing some wording to match. so go ahead".
  - "`HEB_ALREADY_FENCED` refuses a reattach whose predecessor a later generation has already succeeded. A predecessor fenced by its own release (L14) or close (L04), with the seat left vacant, can be reattached. This holds on both paths: under the standing seat consent, and per act with a PIN" (`:23`).
  - "O-01's next revision, which already carries the seat leaves …, rewords that refusal to match. No reason is added or removed" (`:24`).
- **Checkpoints** (`2026-12-01-operator-checkpoints-and-objections.md`): notifications go out for items waiting on the operator, a hold among them (`:31`). Approvals are "only by the operator's captured chat turn … **or by a PIN in the G3 confirmer.** Never by a dashboard button. The dashboard shows what waits for approval and links to it, but cannot approve" (`:36`).
- **L02 and L03 stand adopted under A-25** (`2026-11-30-operator-attach-reattach-adopted.md:12`). The operator's words: "i just hope i dont get approver fatigue with addiung too many g3 approvals" (`:10`). The designer reports the PIN count per V-01 path whenever one is added or removed (`:14`).
- **The seat-resume code** (`2026-11-30-operator-seat-resume-code-where-g3-does-not-count.md`):
  - "Where G3 counts on the host (`aew.g3standing`), seat resume is REATTACH_LEAD with one PIN. A G3 failure or no answer holds the resume under G3-11. It never falls back to the code" (`:19`);
  - "Where G3 does not count, the typed seat-resume code stays as the resume path" (`:20`).
- **The registry rows** (`docs/contracts/A-43/action-registry-0.9.json:81-102`): both are `PROTECTED_G3`, `REFUSE_OR_HOLD_NO_G3`, `PRESERVING_OR_INCREASING`, sole admitting owner `HEB`. `CLOSE_ATTACHMENT` (L04) is `PROTECTED_G3` and `REDUCING`. `REAFFIRM_ELIGIBLE_CHILD_GRANTS` (A04) is ADC's, with origin `CURRENT_SUCCESSOR_GENERATION`.
- **The targets** (0.9, `docs/contracts/A-43/o01-command-0.9.schema.json`):
  - `ATTACH_LEAD` carries `project_ref`, `profile_binding_ref`, `requested_lead_ref` and `seat_class` (`:716-747`);
  - `REATTACH_LEAD` carries the predecessor's attachment, generation, seat version and fence epoch, `expected_binding_epoch`, the recovery basis and classification, `successor_lead_ref` and `profile_binding_ref` (`:4693-4752`). Every leaf is required. `recovery_classification_ref` is a string and cannot be null (`:4732-4735`, `:4752`);
  - neither carries the harness or the model.
- **The refusal maps** (`docs/contracts/A-43/refusal-reasons-0.9.json`): `ATTACH_LEAD`'s includes `INVALID_INSTALLATION_OR_PROFILE` and `ALREADY_ATTACHED` (`:156-165`). `REATTACH_LEAD`'s has `HEB_ALREADY_FENCED` and `HEB_STALE_PREDECESSOR`, and no `INVALID_INSTALLATION_OR_PROFILE` (`:490-499`). Each entry is a code and its category, as `"HEB_ALREADY_FENCED": "PRECONDITION_STALE"` (`:495`); the product has no other text for that reason (`docs/reference/commands.md:112` repeats the code and category). A-25 says the map is "complete and fail-closed … a cause outside it is a model defect" (`:55`). No map has a reason for a held seat today.
- **A-25's seat rules** (STG-01 v0.5.4 `SELECTION-PROFILE-AND-SUBSTITUTABILITY.md`):
  - "HEB owns attachment generation, predecessor fencing and successor uniqueness" (`:22`);
  - "Without G3 no protected operation or state-reflecting refusal. Lost response does not start another operation" (`:22`);
  - "Successful reattach atomically fences predecessor and establishes exactly one current successor; child grants remain inactive. A stale competing attempt does not create another successor" (`:31`);
  - "No owner private-state comparison occurs before origin admission", and "L03 does not implicitly resume harness execution or reaffirm grants" (`:53`);
  - "If crash classification is unavailable, an otherwise authorized L03 successor remains possible but **A04 holds**; a known compromise prevents reaffirmation" (`:53`);
  - CS-02: "A protected set carries `consent_set_ref`" (`:62`);
  - CS-08: a lost owner response is reconciled from the owner's own record, and an identical retry "never dispatches again" (`:68`).
- **A-28's seat lifecycle** (`I1-PROFILE.md`, at `30-stages/STG-06-I1-lead-seat-lifecycle/adopted/o01-0.3-i1/`):
  - a Lead's own release (L14) fences its generation, and "The seat becomes vacant" (`:98-101`). It "closes no attachment record": the attachment's close stays the operator's, through `CLOSE_ATTACHMENT` (`:109`);
  - "Only L02, L03, L05 or L06 establish a next generation" (`:110`);
  - a handover offer and its claim each need ADC's current classification to be `ROUTINE` (`:129`, `:144`);
  - a new generation closes the old one's open offers and reservations, "whether a claim establishes it, or A-25's `ATTACH_LEAD` or `REATTACH_LEAD`" (`:138`);
  - the handover claim is "HEB's own attach path, not an O-01 command. It is made under the operator's one consent, with no second approval" (`:140`), and "G3's qualification still holds at the claim" (`:146`);
  - the claim allows no fence on the predecessor "other than its own Lead's release (L14)" (`:143`);
  - a takeover fences at once: "The fence never waits for a classification" (`:164`);
  - "An interactive same-UID terminal is not origin. Only the G3 consent is" (`:172`);
  - a fenced or vacant seat is `REATTACH_LEAD`'s case, and taking over a fenced generation is `PREDECESSOR_STALE` (`:162`, `:179`);
  - HEB issues "per attachment generation: whether it is fenced, its seat version and its Lead" (`:189`);
  - "A hold allocates nothing" (`:236`).
- **A-32's owner texts** (current index `20-register/scope/AEW-86-Action-Classification-2026-10-29-A46.json`, per `30-stages/STG-12-as-built-reconciliation/D1/REQUIREMENT-INDEX.md:50`):
  - L02: "HEB admits an authority-bearing attachment only with competent operator/governing issuer and G3 as applicable; ADC separately issues qualifying grant decisions; same-UID CLI/terminal alone cannot issue grants. A separate `FUNCTIONAL_UNQUALIFIED` session association has **zero** protected grant/effect authority" (`:615`);
  - L03: "**A04** reaffirms only eligible child grants before protected effects; rehydrate never auto-runs" (`:628`);
  - L04: "HEB revokes/fences current AEW Lead generation; separate admitted children dispositions" (`:641`).
- **A-05's `ADC-02.l`:** "AEW shall classify a Lead authority-generation transition as routine handover or trust revocation only under the issuing authority’s decision or a previously authorized trusted platform rule, not an outgoing or incoming Lead’s unilateral label" (`10-adopted/RECONCILED-SOURCE-BASELINE/01-ADOPTED-SOURCE-BYTES/A-05__AEW-authority-delegation-classification-contract-candidate-v0.3.1.md:98`). `ADC-02.i` (`:95`) is A04's routine reaffirmation.
- **A-37 (G3 r7.1, `30-stages/STG-03-G3-trusted-origin/adopted/g3-r7.1/G3-PROFILE.md`):**
  - `G3-03`: the confirmer renders "every leaf the SW-02 digest covers" (`:83-92`); the largest member rendering is 30 lines (`:94`);
  - `G3-04`: "what was shown is part of what was approved" (`:98`);
  - `G3-05`: the PIN, entered only in the confirmer (`:100-112`);
  - `G3-06`: one record, "`valid_until` is no more than 15 minutes after approval" (`:114-119`);
  - `G3-08`: "Each member is consumed at most once" (`:123-138`);
  - `G3-09`: "Rotating the key adds a new `key_id`. Records signed with a retired key stay verifiable for audit, but are no longer consumable" (`:142`);
  - `G3-11`: on a G3 failure "the owner holds the protected action … and never falls back to any other origin" (`:149-155`);
  - `G3-12`: when G3 counts (`:161-167`);
  - `G3-13`: a CLI flag, an OS login, a website click and "a local process stop (O01-10)" are never G3 (`:169-178`);
  - `G3-14`: the install is root-owned, and changing it "is root's administration" (`:180-186`);
  - the wire's calls (`:190-196`). None reports whether a key is current.
- **A-56 (SMP r4, `30-stages/STG-31-steering-mode-persistence/adopted/smp-r4/SMP-POSITION.md`)** is the pattern:
  - `SMP-01`: a consent names what it persists against, in target leaves, so "the operator sees those values when approving". All null is the one-generation choice (`:27-31`);
  - `SMP-03`: inheritance only when compared and matched;
  - `SMP-04`: the reasons that end it. "A consent given through G3 isn't affected by G3 later not counting" (`:48`);
  - `SMP-05`: the comparison is made before every auto-run step (`:52-53`);
  - `SMP-06`: AEW asks again;
  - `SMP-09`: observation from a source the Lead's model cannot falsify;
  - `SMP-R06`: "A takeover doesn't end the consent" (`:136`).
- **The product today** (AEW at 3975994f):
  - the operator endpoint is "The one place an `OperatorPrincipal` is constructed (a static test pins it)" (`src/aew/harness/operator_endpoint.py:3`);
  - its peer check is `SO_PEERCRED` (`:6-8`);
  - it is `guarantee: dev` and starts only with `--dev` (`:22-24`);
  - `aew opencode` starts the project's endpoint itself, in the background (`aew operator serve --dev --background`), through `aew.harness.operator_autostart`. A live endpoint is reused, and "one started at a terminal is never stopped" (`src/aew/harness/operator_autostart.py:1-5`; `operator_endpoint.py:32-37`). The product calls this the endpoint's autostart (`src/aew/harness/desktop_notifier.py:77`: "as the endpoint's autostart starts the endpoint");
  - `lead_session_problem` runs in the requesting process and is "Dev-grade" (`src/aew/harness/operator_client.py:50-54`);
  - `aew dashboard serve` runs "from this terminal … runs until interrupted" (`src/aew/cli/dashboard_commands.py:36-37`);
  - the Lead launcher fixes no Lead route. It copies the operator's recent and favourite models (`model.json`) into the Lead's state (`src/aew/harness/opencode/lead.py:80-82`, `:997-1011`);
  - G3's standing is computed by `aew.g3standing`, and "G3 answers" by a probe that consumes nothing (`src/aew/g3client.py:437-447`);
  - every `ActionProjection` carries `blockers` (`src/aew/surface/projection.py:746-750`). The readable result's one next step takes, in order, a `next_action`, a decision, an action, a wait, a hint, and only then a blocker (`src/aew/surface/readable.py:169-207`);
  - a dispatch whose launch would be refused is listed `BLOCKED`, with the refusal as a blocker (`projection.py:513-516`, `:538-545`; `Engine.launch_refusal`, `src/aew/engine/api.py:1069-1072`);
  - the V-01 oracle's plan step is `DECIDE_WORK_PROPOSAL` (W02) with G3 origin (`tests/helpers/vertical/oracle.py:105`).

## The parts

- **The operator:** establishes the standing consent with one PIN, and withdraws it. Clears a seat hold with one PIN, or ends the held generation. Nothing else can establish a consent or clear a hold. Nothing an agent sends can withdraw a consent.
- **HEB:** the sole admitting owner of L02 and L03. It writes the standing consent record, the attachment record, each covered request's outcome and the seat hold, and makes every comparison. No agent can write any of them. The operator reads them through `status` (Candidate) and, later, D-01 (`SSC-B1`).
- **G3:** issues and consumes the one consent that establishes a standing consent, and the one that clears a hold. Its ledger, records and wire calls are unchanged. Its install publishes which key is current (Interfaces).
- **The operator endpoint:** the one local door for a covered attach, while it is an endpoint the operator started at a terminal (`SSC-03`). It derives every local-channel fact from its peer and its own start, never from the request (`SSC-03`). It is never origin.
- **The launcher** (`aew opencode`, host code outside every sandbox): fixes the harness and the route it launches, from its own launch configuration, and states them. The Lead's word, and harness state such as `model.json`, are never the source.
- **The run's boundary** (HEB's harness adapter): observes the Lead's harness and route after launch (`SMP-09`).
- **ADC:** issues the transition classification (`ADC-02.l`). HEB only reads it. ADC's A04 reads HEB's seat hold, and reaffirms nothing under it.
- **The Lead:** reads whether its generation was admitted under a standing consent, and whether it is held, and why. It can neither use, establish nor withdraw a consent, nor clear a hold. Its own release (L14) does not clear a hold.

## Rules

**SSC-00. A standing seat consent can be established or used only when all of these hold; otherwise each attach and reattach follows the adopted path.**
- **G3 counts** on the host (`G3-12`, as `aew.g3standing` computes it).
- **O-01's targets carry the two leaves,** and the confirmer renders them (Interfaces).
- **The launcher fixes the Lead's harness and route** at launch, and states them (`SSC-01`).
- **The Lead's harness adapter declares that it can observe** the harness and the route (`SMP-08`).
- **HEB can hold a generation** (`SSC-14`): the hold, its refusal reason on every map that needs it, and the Lead's and the operator's notices are built. Until then no covered path is built.
- The adopted path is one PIN per attach and per reattach where G3 counts. Where G3 does not count, the typed seat-resume code stays as the resume path, as the operator decided (`2026-11-30-operator-seat-resume-code-where-g3-does-not-count.md:20`). This amendment changes neither.
- A `FUNCTIONAL_UNQUALIFIED` session association never establishes or uses a standing consent (A-32's L02 text, `:615`).

**SSC-01. The setup is a tuple of five members; each has one source, and two tuples are equal only if every member is exactly equal.**
- **Project:** at establishment, the set's `project_ref`. On the covered path, the project whose operator endpoint receives the request (INFERRED: one endpoint serves one project, `operator_endpoint.py:16-20`). Compared by exact string.
- **Host:** the installation, `installation_ref`, the one G3's `issuer_ref` names (`G3-06`, `g3:<host-installation>`). On the covered path, the installation HEB and the endpoint run on. Compared by exact string. A project copied to another installation is another host. INFERRED: the record's "host" read as the installation.
- **Harness:** the harness adapter and its exact version, as `SMP-01`'s `harness_ref` names them. At establishment, the set's `harness_ref` leaf, which the operator saw on the confirmer. On the covered path, the launcher's statement of the harness it fixes. Compared by exact string. INFERRED: the record's "harness" read to include the version.
- **Model:** the provider and the model, as `SMP-01`'s `lead_route_ref` names them. At establishment, the set's `lead_route_ref` leaf. On the covered path, the launcher's statement of the route it fixes for the Lead from its own launch configuration. Harness state the Lead side can write, such as OpenCode's `model.json` (`lead.py:997-1011`), is never the source. Auxiliary calls (title, summary, compaction) are not the route (`SMP-09`). INFERRED: the record's "model" read to include the provider.
- **Today the launcher fixes no Lead route** (`lead.py:80-82`, `:997-1011`): the Lead's model is picked in the harness. So on OpenCode the model member is unknown, and nothing is covered until the launcher fixes the route (`SSC-B2`).
- **Profile binding:** `profile_binding_ref` and the binding's current epoch, from HEB's own binding record on either path. Both must be equal. A new epoch is a change, even under the same ref.
- **Not a member: the Lead.** A-25 binds the Lead (`:22`), but the operator's tuple has no Lead member, so `requested_lead_ref` and `successor_lead_ref` are not compared. On the covered path the launcher names the new session's Lead, and HEB records it (INFERRED).
- **A member that cannot be read, or does not fit O-01's ref pattern,** makes the tuple unknown. An unknown tuple is never covered, and the attach asks for a PIN.

**SSC-02. A standing consent is established only by an admitted, local, per-act L02 or L03 whose set has both leaves set and whose G3 consent was consumed (`G3-08`), on a host that meets `SSC-00`.**
- **The operator chooses at the PIN.** Both leaves set: the attach establishes a standing consent for its tuple. Both null: the attach is per act, and establishes nothing, as `SMP-01`'s all-null choice. One set and one null is refused as structural (INFERRED: the same rule as `SMP-01`'s `PERSISTENCE_INCOMPLETE`).
- **The confirmer shows all five members** (`G3-03`, `G3-04`). The requesting terminal says, before the PIN, that a set with both leaves establishes a standing consent.
- **Only a consent issued under the revised targets** can establish one. A consent given before this amendment was built has no leaves, so it establishes nothing.
- **One per seat.** A seat is (project, host). It holds at most one standing consent. Establishing one for a new tuple ends the previous one (`SSC_SETUP_CHANGED`). Going back to an earlier tuple later is a new PIN.
- **Nothing else establishes one:** not a remote per-act attach, not a handover or takeover claim, not a covered reattach, not a typed code, not the dashboard.
- **The G3 consent is consumed once, as `G3-08` says.** Its `valid_until` (`G3-06`) bounds the consume, not the standing consent. The standing consent is HEB's record that cites it.
- **It has no expiry.** It stands until a reason in `SSC-06` ends it.
- **The operator is told at once:** the attach's output names the five values recorded and how to withdraw (`SSC-11`).

**SSC-03. A request comes from the operator's own local channel only if the operator endpoint finds every one of these about its peer and itself; otherwise it is not covered and asks for a PIN.**
- **Only the endpoint can make a covered request.** HEB's covered admission takes a capability that the endpoint constructs in one place, as it does `OperatorPrincipal` (`operator_endpoint.py:3`), pinned by a static test. It is never a flag or a request field.
- **The endpoint reads every fact itself,** from the peer's `SO_PEERCRED` pid and `/proc`, and from its own start, never from the request body or the requester's own report.
- **The peer is same-UID** over the endpoint's local socket (`operator_endpoint.py:6-8`). The endpoint never listens on a network.
- **The peer is the `aew opencode` entry, on a controlling terminal, in that terminal's foreground process group** (`/proc/<pid>/stat`: `tty_nr`, `tpgid`).
- **Its ancestry reaches an interactive shell on the same terminal without leaving it.** Every process from the peer up to that shell has the same controlling terminal and is in that terminal's session (`/proc/<pid>/stat`: `tty_nr`, `session`). So a command typed at the prompt passes, and so does a script the operator runs from the prompt, with its non-interactive shell between the peer and the prompt's shell. A process that has left the terminal's session (`setsid`, a daemon) or has no terminal does not.
- **No process in that chain, and no ancestor above it, is on the deny list:** a Lead session or its broker; the dashboard server; the auto-runner; the notifier; any AEW endpoint or supervisor; any other AEW process than the peer itself, AEW's relaunch code among them; cron, atd or a systemd timer unit; a terminal multiplexer server (tmux, screen); a remote-login service; any process holding a listening inet socket.
- **The terminal's login session is not remote,** by its login-session record.
- **The endpoint was started by the operator at a terminal,** not autostarted by `aew opencode` (INFERRED, `SSC-R02`; see the endpoint's autostart below). The endpoint knows this from its own start (its `--background` start by `aew.harness.operator_autostart`, `operator_autostart.py:1-5`), never from the request. A request through an autostarted endpoint is not local: it is not covered, it asks for a PIN, and that PIN establishes no standing consent. The autostarted endpoint still checks its peer as above for everything else it serves. An endpoint the operator starts with `aew operator serve --dev` at their terminal is reused by `aew opencode`, and never stopped by it (`operator_autostart.py:4-5`).
- **Any fact the endpoint cannot read means "not local".**
- **The channel is a condition, never origin.** A covered attach is not G3 origin and claims none (`G3-13`, `I1-PROFILE.md:172`, both unchanged). It is admitted under HEB's standing record, which cites the consumed G3 consent that established it. The channel alone admits nothing.
- **Grade.** These checks are dev-grade, like the endpoint itself (`operator_endpoint.py:22-24`). A same-UID process that sets out to pass them is out of model (`G3-01`). They separate the operator's own terminal from the dashboard, a remote device, a scheduled job, the auto-runner and AEW's own relaunch code, which is what the operator's record protects.
- **A loop the operator writes and runs in their own foreground terminal** passes these checks, whether it is typed at the prompt or run as a script from it, when the endpoint it reaches is one the operator started at a terminal. AEW does not separate it from the operator typing the command. The operator decided that such a loop "is the operator acting, and each rerun is covered. No keypress is added" (`2026-12-01-operator-own-loop-is-covered.md:19`).
- **AEW's own automated starts still need a fresh PIN:** "The auto-runner, a scheduled start, the endpoint's autostart and the dashboard each need one" (`2026-12-01-operator-own-loop-is-covered.md:20`).
  - The auto-runner, a scheduled start (cron, atd or a systemd timer unit) and the dashboard server are on the deny list above.
  - **The endpoint's autostart.** In the product it is `aew opencode` starting the endpoint in the background (`aew.harness.operator_autostart`; `operator_endpoint.py:32-37`; `desktop_notifier.py:77`, "as the endpoint's autostart starts the endpoint"). The record's term has two readings: a Lead start that the endpoint or its supervisor makes; or any request through an endpoint that `aew opencode` autostarted. The record does not settle which. The second is the product's meaning, and it puts a PIN on every request through the autostarted endpoint, which today is the default path. This position applies both readings until the operator settles the term: a start the endpoint or its supervisor makes has a denied ancestor, and a request through an autostarted endpoint is not local (above). INFERRED, and listed in `SSC-R02` with this conflict named.

**SSC-04. A covered attach is admitted by HEB in this order, and the first failure decides.**
- **1a. G3 counts** on the host (`aew.g3standing`). Otherwise the consent is dormant: not covered, not ended. The attach takes the adopted path for such a host (`SSC-00`), and `status` shows why G3 does not count and the fix (`SSC-11`).
- **1b. The G3 service answers,** by the probe that consumes nothing (`g3client.py:437-447`). Otherwise the attach is held (`G3-11`), as the operator decided (`2026-11-30-operator-seat-resume-code-where-g3-does-not-count.md:19`). It never falls back to the typed code, and it ends nothing.
- **2. The request is local** (`SSC-03`), checked by the endpoint before HEB reads any seat or standing state. Otherwise it is not covered: AEW asks for a PIN (`SSC-07`). Nothing ends.
- **3. The standing consent is in force and bound.** A record exists for the seat, in state `STANDING`, and all of these hold:
  - the stored `ConsentRecord` verifies under its own published key, `/run/aew-g3/keys/<key_id>.pub` (`G3-09`);
  - its `key_id` is the key G3 publishes as current (Interfaces);
  - its `installation_ref` is this host;
  - the SW-02 digest of the stored establishing set equals its `set_digest`;
  - that set's `project_ref`, `profile_binding_ref`, `harness_ref` and `lead_route_ref` equal the record's;
  - the establishing attachment record names this `consent_set_ref` and this seat.
- **3, failing.**
  - No record: not covered, and AEW asks.
  - The current key differs from the record's `key_id`: the consent ends with `SSC_KEY_ROTATED`, and AEW asks.
  - The current key cannot be read: not covered, and AEW asks. Nothing ends.
  - Any other failed check: the consent ends with `SSC_RECORD_MISMATCH`, and AEW asks.
- **4. The tuple is equal** (`SSC-01`). Otherwise the consent ends with `SSC_SETUP_CHANGED`, and AEW asks.
- **5. No takeover has been admitted and no trust revocation classified** on the seat since the consent was established (`ADC-02.l`). Otherwise the consent ends (`SSC_TAKEN_OVER`, `SSC_TRUST_REVOKED`), and AEW asks.
- **6. HEB's own seat checks, unchanged:** the profile binding is valid and its `HEB-01.c` qualification is current; the seat is vacant for an attach; for a reattach, `SSC-05`. A failure here is a local outcome (`SSC-13`), not an ask.
- **One atomic step.** HEB compares the standing record's version in the same compare-and-fence step that establishes the generation. A withdrawal or an end committed first wins, and the attach then asks.
- **Only the local requester sees an outcome.** Every reason, including a member's from and to, goes to the requester's terminal through the endpoint, never to another caller (`SSC-13`).

**SSC-05. A covered reattach keeps A-25's successor rule, and is covered only while the predecessor is not live and no handover is pending.**
- **The effect is A-25's:** in one atomic step HEB fences the predecessor and establishes exactly one successor (`:31`). Child grants stay inactive until A04 reaffirms them (`ADC-02.i`). The reattach resumes no harness execution and reaffirms nothing (`:53`).
- **HEB's reattach checks are unchanged:** the predecessor is the one the request expects, and no later generation has already succeeded it (the reading below). A failure is the local outcome `HEB_STALE_PREDECESSOR` or `HEB_ALREADY_FENCED` (`SSC-13`).
- **A predecessor fenced by its own release or close is the reattach's case,** as the operator decided (`2026-12-05-operator-reattach-after-release.md:23`).
  - L14 fences the generation and leaves the seat vacant (`I1-PROFILE.md:98-101`). L04 "revokes/fences current AEW Lead generation" (A-32's L04 owner text, `:641`).
  - The L03 map refuses an already fenced predecessor (`HEB_ALREADY_FENCED`), while A-28 sends a fenced or vacant seat to `REATTACH_LEAD` (`I1-PROFILE.md:162`, `:179`).
  - The operator decided the reading: `HEB_ALREADY_FENCED` "refuses a reattach whose predecessor a later generation has already succeeded. A predecessor fenced by its own release (L14) or close (L04), with the seat left vacant, can be reattached" (`2026-12-05-operator-reattach-after-release.md:23`). The handover claim reads its fence check the same way: no fence "other than its own Lead's release (L14)" (`I1-PROFILE.md:143`).
  - "This holds on both paths: under the standing seat consent, and per act with a PIN" (`2026-12-05-operator-reattach-after-release.md:23`). Both paths end in the same HEB commit.
  - O-01's next revision "rewords that refusal to match. No reason is added or removed" (`2026-12-05-operator-reattach-after-release.md:24`). The reword gives `HEB_ALREADY_FENCED` this stated meaning where O-01 defines its reasons. The L03 map holds only the code and its category, `"HEB_ALREADY_FENCED": "PRECONDITION_STALE"` (`refusal-reasons-0.9.json:495`), and both keep their bytes; the product has no other text for the reason (`docs/reference/commands.md:112`). The map's one change is the added `SEAT_SETUP_HELD` (`SSC-14`).
- **A live predecessor is not covered.** Fencing a running Lead with no PIN would be a takeover with no consent. The per-act L03, with its PIN, stays open for it, as A-25 allows, and so does `TAKEOVER_LEAD`. HEB covers the reattach only if its own record shows the predecessor released (L14), closed (L04) or its harness ended.
- **An open offer or reservation is not covered.** A new generation would cancel it silently (`I1-PROFILE.md:138`). The reattach asks for a PIN, and the confirmer shows the seat as it is.
- **Classification unavailable:** the covered reattach is admitted, and A04 holds until a classification exists, as A-25 says (`:53`). A trust-revocation classification ends the consent (`SSC-04`, step 5).

**SSC-06. Each of these ends the standing consent; its state becomes `ENDED` with the reason, and the next attach asks for a PIN.**
- `SSC_SETUP_CHANGED`: a member of the tuple differs at an attach, or a new standing consent replaced it. The reason names the member, from and to.
- `SSC_TAKEN_OVER`: HEB admitted a `TAKEOVER_LEAD` on the seat. It ends at the takeover's admission, whatever ADC later classifies.
- `SSC_TRUST_REVOKED`: ADC classified a transition on the seat as trust revocation (`ADC-02.l`).
- `SSC_WITHDRAWN`: the operator withdrew it (`SSC-08`).
- `SSC_RECORD_MISMATCH`: the standing record no longer binds to the consent it cites (`SSC-04`, step 3).
- `SSC_KEY_ROTATED`: G3's current key is not the key that signed the cited consent (`SSC-04`, step 3). HEB makes this check at every attach and every `status` read (INFERRED), so a rotation ends every standing consent on the host.
- `SSC_OBSERVED_DIFFERENT`: an observation by the boundary of a generation admitted under the consent, or of the one that established it, shows a harness or route other than the recorded one (`SMP-09`). It is compared at every observation, not only the first. That generation is then held (`SSC-14`).

**SSC-06.a** These ask for a PIN without ending the consent: a non-local request (`SSC-03`), a request through an autostarted endpoint among them, a live predecessor or a pending handover (`SSC-05`), an unknown tuple (`SSC-01`), and a current key that cannot be read (`SSC-04`, step 3).

**SSC-06.b** These need their own PIN, as adopted, and do not end the consent: `HANDOVER_LEAD` and `CANCEL_PENDING_LEAD_HANDOFF`. A handover's offer and claim both need ADC's `ROUTINE` (`I1-PROFILE.md:129`, `:144`). `TAKEOVER_LEAD` also needs its own PIN, and ends the consent (`SSC_TAKEN_OVER`). None of their consents is ever standing.

**SSC-06.c** G3 that stops counting leaves the consent dormant, and ends nothing (`SSC-04`, step 1a). It covers again once G3 counts, as `SMP-04` keeps a consent given through G3 (`SMP-POSITION.md:48`).

**SSC-06.d** A G3 service that does not answer holds the attach (`SSC-04`, step 1b), and ends nothing.

**SSC-06.e** These do not end the consent: `CLOSE_ATTACHMENT` (with or without stop-now), `REVOKE_LINEAGE`, `SUSPEND_GRANT`, `REVOKE_HOST_QUALIFICATION`, and a Lead's own release (L14). A normal close and reopen therefore stays covered, under `SSC-05`'s reading of the fence check. The attach is still refused while the host is unqualified (`HEB-01.c`, `SSC-04` step 6).

**SSC-07. When an attach is not covered, AEW asks itself, and the answer is one act.**
- The operator composes nothing. The same command offers the adopted per-act path: an O-01 L02 or L03 set, the confirmer and one PIN.
- The ask names why: the reason and, for a change, the member from and to. It is shown only on the requester's own terminal.
- From the local channel, the ask offers the set with both leaves set, so the PIN also establishes or replaces the standing consent (`SSC-02`). The operator can choose per act instead.
- No agent can answer the ask. A declined or expired approval issues nothing (`G3-05`).

**SSC-08. The operator withdraws the standing consent from the local channel only, with one reducing act recorded by HEB, needing no PIN.**
- **Who:** the operator, through the operator endpoint, under `SSC-03`'s checks. The Lead broker refuses it in a Lead session, so no agent can send it. The dashboard cannot withdraw it.
- **Effect:** the record becomes `ENDED`, `SSC_WITHDRAWN`, with the time and the channel. The next attach asks for a PIN.
- **What it leaves:** the current generation runs on. Stopping it stays `CLOSE_ATTACHMENT`'s (L04). Closing an attachment, or a Lead's own release (L14), does not withdraw the consent.
- **A held generation stays held** after a withdrawal. Withdrawing clears no hold (`SSC-14`).
- **Candidate:** `aew lead consent withdraw` and `aew lead consent show`.

**SSC-09. HEB keeps four records, and every covered attach is traceable to the PIN that established its consent.**
- **The standing consent record:** its ID and version; the seat (project, host); the five tuple values; the cited G3 consent (`consent_set_ref`, `approval_ref`, `key_id`, `set_digest`, `rendering_digest`), the stored establishing set and the stored `ConsentRecord`; the attachment it was established by; when it was established; its state (`STANDING` or `ENDED`); and, once ended, the reason, the time and, for a withdrawal, the channel.
- **The attachment record:** its ID and epoch; project, host, harness, model and profile binding; the generation it establishes; the seat version; the G3 consent's ID (the designer's V-01 wire design, A12). A reattach adds its predecessor attachment and recovery basis.
- **Two fields are added to the attachment record:** its basis, `PER_ACT` or `STANDING`; and, for `STANDING`, the standing record's ID and version, and the local-channel evidence (the peer's pid and start time, and the checks `SSC-03` passed).
- **The G3 consent's ID field** holds the per-act consent's `consent_set_ref`, or, for `STANDING`, the one the standing record cites. So every attachment names a G3 consent.
- **The covered request's outcome** (`SSC-13`).
- **The seat hold record** (`SSC-14`): the held generation; the standing record it ended; the approved tuple and the observed one; the boundary's observation that showed it; when it was set; when each notice went to the Lead and to the operator; a Lead's release (L14) of the held generation, if any, which clears nothing; and, once cleared, how (the clearing reattach's attachment and `consent_set_ref`, or the operator's act that ended the generation) and when.
- **Where they are kept:** in HEB's own state, outside every agent context's writable view, which the Lead's containment provides (`G3-12`). No agent writes them, and none is erased. An ended record stays readable.

**SSC-10. The standing consent belongs to the seat, not to a generation; each generation is compared, and none inherits by carrying.**
- Every generation, however established (L02, L03, or a L05 or L06 claim), leaves the consent as it is, unless a reason in `SSC-06` ends it. A takeover's admission is one (`SSC_TAKEN_OVER`).
- At each attach, HEB compares the request with the record (`SSC-04`). A match is covered. The new attachment record cites the standing record's ID and version.
- A covered generation spends no consent and is attributed to HEB under the cited consent, not to a fresh operator act, as `SMP-03`'s inherited record is.
- The steering mode is `SMP-03`'s and is unaffected. A covered attach raises no mode.

**SSC-11. The basis is visible.**
- `status`, the attach's output and `resume` show whether the seat was admitted per act or under a standing consent, the five values, when the consent was established, and how to withdraw.
- A dormant consent shows as dormant, with why G3 does not count and the fix (`aew.g3standing`'s reason).
- A held seat shows as held on `status`, with the approved and observed tuples and the two ways to clear it (`SSC-14`).
- An ask names its reason (`SSC-07`). A request through an autostarted endpoint names that reason, and that an endpoint the operator starts at a terminal (`aew operator serve --dev`) is the covered door. A covered attach prints one line saying so.

**SSC-12. The V-01 oracle derives a seat step's protection from whether a standing consent covers its tuple at that step: a covered open or reopen counts no PIN; any other counts one.**
- The open step is `ATTACH_LEAD` and the reopen step `REATTACH_LEAD` (`tests/helpers/vertical/oracle.py:102-103`, `:116-117`). `pin_budget` counts one PIN per `PROTECTED_G3` step today (`:271-273`).
- A hold's clearing reattach is a `REATTACH_LEAD` step, and counts one PIN.
- The operator's thresholds change only through the vertical's own amendment (`2026-11-30-operator-standing-seat-consent.md:44`).

**SSC-13. A covered attach is one request to the operator endpoint, with a key, and HEB records one outcome for it.**
- **The requester sends:** the kind (attach or reattach); the launcher's harness and route statement; the Lead it names; for a reattach, the predecessor attachment, generation, seat version and fence epoch it read from HEB's current attachment (as the seat resume reads it, `DESIGN.md:307`); and a request key, new for each launch.
- **The endpoint adds:** the project, and the local-channel evidence it derived (`SSC-03`).
- **HEB reads itself:** the standing record; the binding and its epoch; the seat's current state; for a reattach, the recovery basis (released, closed or harness ended, `SSC-05`) and ADC's current classification, or that none exists.
- **The outcomes,** each a local reply to the requester, never an O-01 receipt or reason:
  - `ADMITTED`, with the attachment;
  - `NOT_COVERED`, with the reason, followed by the ask (`SSC-07`);
  - `HELD`, when G3 does not answer (`SSC-04`, step 1b);
  - `NOT_ADMITTED`, with A-25's seat cause (`ALREADY_ATTACHED`, `HEB_STALE_PREDECESSOR`, `HEB_ALREADY_FENCED` as `SSC-05` reads it, or an invalid or unqualified profile binding). No PIN is asked, and the operator sees what to do.
- **One key, one outcome.** HEB stores the outcome under (seat, request key) before it replies. A retry with the same key and the same request returns the stored outcome, read from HEB, and nothing is dispatched twice. A different request under the same key is refused as a conflict. A lost reply is reconciled by reading the stored outcome, never by sending again (A-25 `:22`, `:68`).
- **A stale competing request creates no second successor:** its expected seat version no longer matches at the compare-and-fence (A-25 `:31`).

**SSC-14. A generation found running a setup other than the one approved is held: it keeps its seat, starts nothing new, and stays held until the operator approves the observed setup with one PIN or ends the generation.**
- **Which generation.** Any generation whose attachment basis is `STANDING` (`SSC-09`), and the per-act generation that established a standing consent. The hold follows from the observation, whether or not that consent still stands. A consent withdrawn or ended earlier does not spare the generation.
- **When it is set.** At the HEB commit that records the differing observation (`SSC-06`). If the consent is still `STANDING`, the same commit ends it with `SSC_OBSERVED_DIFFERENT`.
- **What it is.** A new HEB owner fact on the generation: `HELD_SETUP_MISMATCH`, beside whether it is fenced (`I1-PROFILE.md:189`). The generation stays current and keeps its seat. Nothing is fenced, and no grant is revoked.
- **What is refused under it.** Every action in the registry that both:
  - is admitted on the held generation's standing (origin `CURRENT_SUCCESSOR_GENERATION`, or `CURRENT_DELEGATED_GRANT` under a grant of that generation); and
  - is `PRESERVING_OR_INCREASING`.

  It is derived from the registry's rows, never from a hand-kept list. In the 0.9 registry the derivation gives 17 rows; the names here only show what 0.9 gives:
  - on the generation's own standing: A04's `REAFFIRM_ELIGIBLE_CHILD_GRANTS`, `SWITCH_ACTIVE_WORK_CONTEXT` (L08), `PREPARE_CONTEXT_HANDOFF` (L11), `CREATE_PROPOSED_WORK` (W15), `DECIDE_DISCRETIONARY_REVIEW` (W07), `DELEGATE_NEW_WORKER` (W10), `REQUEST_HOLD_RESOLUTION`, `REQUEST_INDEPENDENT_REASSESSMENT` (W06), `REFER_HELD_RESULT` (C15), `REQUEST_BACKGROUND_RERUN` (C07), `OPEN_HELD_INQUIRY`, `RECORD_HELD_CONSUMPTION`, `RECORD_OWN_WORK_DEPENDENCY` and `PROPOSE_IMPACT`;
  - under the generation's grants: `CONTINUE_ELIGIBLE_WORK` (C17), `RECORD_INQUIRY_DISPOSITION` and `REVISE_CLAIM`.

  On AEW's own surface, every worker dispatch, harness launch, relaunch and transition that starts a run is refused too.
  - INFERRED: the operator named "no new delegation or launch", "A04 reaffirms no child grant" and "nothing new is started" (`2026-12-01-operator-seat-mismatch-holds.md:20-22`). The rule refuses the whole increasing side, so that no act of the held generation adds anything.
- **Two named additions,** outside the derivation, because their origin is `PROTECTED_G3`:
  - a per-act `REATTACH_LEAD` whose predecessor is the held generation and whose leaves differ from the observed tuple in the hold record;
  - `HANDOVER_LEAD` (L05) with the held generation as predecessor, and the claim of any offer made on it (HEB's own path, a local outcome).

  Each is an owner refusal made after G3 origin admission, so A-25's "Origin must be verified *before* HEB private state comparisons" (`:22`) still holds. INFERRED: the operator named two ways out, approving the observed setup or ending the generation (`2026-12-01-operator-seat-mismatch-holds.md:24`). A handover would pass the seat on with neither. `CANCEL_PENDING_LEAD_HANDOFF` (L13) still works, since it only reduces.
- **How each refusal reads.** It names the hold, never a generic error:
  - on the wire, an owner refusal with the owner reason `SEAT_SETUP_HELD`, mapped to `AUTHORITY_REFUSED` (INFERRED), added to each refused action's map in O-01's next revision. It is allocated, with the owner's `operation_ref`, as every owner refusal is (`I1-PROFILE.md:235`). It is not a hold result (`HELD`), because the request reaches its owner and the owner decides;
  - on AEW's own surface, and for a handover claim, a typed error with code `SEAT_SETUP_HELD`;
  - each carries the approved tuple, the observed tuple, and what the operator must do.
- **What still works,** and the Lead is told so:
  - every read: `status`, the projection, D-01's reads;
  - messages with the operator, and the Lead's own notes and checkpoints, where no row this rule refuses admits them;
  - every `REDUCING` act on the generation's standing: a delegated cancel (C19), abandoning an interrupted run (C20), stopping a held inquiry, and the Lead's own release (L14), which does not clear the hold;
  - runs already started run on. Their own recording acts are refused, as listed above (`CONTINUE_ELIGIBLE_WORK`, `RECORD_INQUIRY_DISPOSITION`, `REVISE_CLAIM`), so nothing they produce is recorded under the held generation while the hold stands. INFERRED: the tighter side, since those rows are `PRESERVING_OR_INCREASING`;
  - the operator's own acts, which are not on the generation's standing.
- **Other holds.** `REQUEST_HOLD_RESOLUTION` concerns other holds. It is refused under this one, and nothing it resolves clears this one.
- **How the Lead is told.**
  - **At once, in its own channel:** HEB's commit sends one message into the Lead's session, on the path that brings checkpoints to the Lead's chat. It is not batched with a Story's digest. It says that the Lead is held; the approved setup against the observed one; what still works; and what the operator must do.
  - **In every typed result:** the projection carries a blocker `SEAT_SETUP_HELD`, with the same facts, on every subject. The readable `next` names the hold before any other step while the hold stands, and offers no refused act.
  - **In every refusal under the hold,** as above.
  - The Lead is never left to find the hold from failures.
- **How the operator is told.** As the other checkpoints are: on the dashboard's checkpoint feed, and by the notifier where enabled, as an item waiting on the operator. The dashboard shows the hold and links to the way to clear it. It cannot clear it.
- **How it clears.** Only by the operator, in one of two ways:
  - **The operator approves the observed setup with one PIN.** This is a per-act `REATTACH_LEAD` that the operator starts from their own terminal. Its predecessor is the held generation, its successor is the same Lead, and both leaves are set to the observed harness and route. The confirmer shows all five members. HEB admits it only if the leaves equal the observed tuple in the hold record.
    - The set's `recovery_basis_ref` names the hold record, and its `recovery_classification_ref` names ADC's current classification of the transition (INFERRED).
    - In O-01 0.9 that leaf is a required string that cannot be null (`o01-command-0.9.schema.json:4732-4735`, `:4752`), so the set cannot say that ADC has none. So a clearing reattach needs ADC's classification. With none, `approve-observed` composes nothing and says so. The hold stands, and the operator may end the generation instead. INFERRED: the tighter side (`SSC-B3`).
    - In one step HEB fences the held generation and establishes one successor (A-25 `:31`). The held generation's children follow HEB-07.i, as at any new generation (`I1-PROFILE.md:152`). The successor's child grants stay inactive until A04 reaffirms them. The consumed consent establishes a standing consent for the observed setup (`SSC-02`).
    - INFERRED: the carrier is `REATTACH_LEAD`. A-25's L03 binds the "exact predecessor" and fences it (`:22`, `:31`), and does not require it to be fenced first, so a current, held predecessor fits. No registry row is added.
  - **The operator ends the generation:** `CLOSE_ATTACHMENT` (L04) or `TAKEOVER_LEAD` (L06), each as adopted. The hold ends with the generation, and never passes to a successor.
- **A Lead's own release (L14) does not clear it** (INFERRED: the operator's record names only the operator, `2026-12-01-operator-seat-mismatch-holds.md:24`).
  - L14 fences the generation, leaves the seat vacant, and closes no attachment record (`I1-PROFILE.md:98-101`, `:109`).
  - The hold stays on the released generation, and the operator is still told.
  - It then clears by the operator's approving reattach, whose predecessor was fenced by its own release (`SSC-05`, as the operator decided), or by the operator's `CLOSE_ATTACHMENT` of its attachment (INFERRED).
  - A takeover is no longer open: taking over a fenced generation is `PREDECESSOR_STALE` (`I1-PROFILE.md:162`).
- **What never clears it:** a later observation that matches the approved setup; anything the Lead sends, its own release (L14) included; a withdrawal; G3 counting or answering again; the dashboard.
- **Without G3.** While G3 does not count or does not answer, the clearing PIN cannot be given and the hold stands, with no fallback to the typed code (`G3-11`). A local process stop (O01-10) stays available, as always. It is never G3.

## Interfaces

- **O-01: the targets and some refusal maps change; nothing else.**
  - In O-01's next revision, `ATTACH_LEAD` and `REATTACH_LEAD` each gain two required, nullable leaves: `harness_ref` (the harness and its version) and `lead_route_ref` (the provider and model), as `SMP-01` added for the steering raise. The operator decided this (`2026-12-01-operator-g3-version-tight-seat-one-reinstall.md:24`).
  - Both set: the attach establishes a standing consent. Both null: per act, as today. One of each: refused as structural.
  - The same revision adds `SEAT_SETUP_HELD` to the map of each action `SSC-14` refuses, `REATTACH_LEAD`'s and `HANDOVER_LEAD`'s maps included. The L02 map, and every registry row, keep their bytes. The L03 map keeps every reason it has, with its category.
  - The same revision gives `HEB_ALREADY_FENCED` the operator's stated meaning (`SSC-05`) where O-01 defines its reasons. The L03 map's code and its `PRECONDITION_STALE` category keep their bytes (`refusal-reasons-0.9.json:495`), and that map's only change is the added `SEAT_SETUP_HELD`. No reason is added or removed (`2026-12-05-operator-reattach-after-release.md:24`).
  - The per-act path is the O-01 L02 or L03 set with one G3 consent. A hold's clearing reattach is that path.
- **Why the covered path is not an O-01 command.** As an O-01 set it would be protected with no consent (CS-02, `:62`), or would reuse a consumed consent (`G3-08`: `CONSENT_EXPIRED` or `CONSENT_ALREADY_USED`). So, like the handover claim (`I1-PROFILE.md:140`), it is HEB's own attach path (`SSC-13`). It ends in the same HEB compare-and-fence commit as the per-act path: one owner commit, two bases.
- **G3: no change to the wire's calls or bodies.** One ordinary consume establishes the consent. HEB uses `aew.g3standing` for "counts", the probe that consumes nothing for "answers" (`g3client.py:437-447`), and the published public key for the stored record (`G3-09`).
- **G3's install publishes its current key.** The wire reports no current key (`G3-PROFILE.md:190-196`). So the install publishes the current `key_id` read-only beside the public keys, for example `/run/aew-g3/keys/current`, written only by the root-owned service (`G3-14`). HEB reads it for `SSC-04` step 3. INFERRED: the means; the ruling it serves is `SSC-R12`. It rides the one combined G3 version below, and is shown to the operator with those bytes.
- **The rendering.** Two more lines per member (`G3-03`). INFERRED: L02 and L03 stay within the 30-line bound (`G3-PROFILE.md:94`), since `REATTACH_LEAD`'s target has nine leaves. `verify_g3.py` derives the bound from the sealed O-01 schema, and checks it.
- **The reinstall: one per host, batched, as the operator decided** (`2026-12-01-operator-g3-version-tight-seat-one-reinstall.md:25-30`). It carries:
  - the owner names and the version bump to `g3-0.6.2-candidate` (`2026-11-30-operator-g3-owner-list-amendment.md`, pointer of 2026-12-01);
  - whatever G3 bytes the new target leaves need, and the current-key file above;
  - #632 PR A3's G3 change.

  If these need more than one G3 wire version, they are folded into one version before any reinstall. The combined bytes are shown to the operator before they are pinned. The reinstall is the operator's act.
- **D-01:** the hold reaches the dashboard as an item on the checkpoint feed (`2026-12-01-operator-checkpoints-and-objections.md:28-31`), whatever read that feed uses. A D-01 read of the seat's basis is `SSC-B1`.
- **Candidate, code:**
  - a `seat_attach` operation on the operator endpoint (`SSC-13`), with its peer checks and its own record of how it was started (`SSC-03`);
  - the launcher fixes the Lead's route and passes its harness and route statement;
  - HEB's attach commit takes the standing record's version;
  - HEB's hold fact, its notices, and the refusal on each held act (`SSC-14`);
  - the projection's `SEAT_SETUP_HELD` blocker, and `readable.py`'s next step naming it first. Today a blocker comes last (`readable.py:205-206`);
  - `Engine.launch_refusal` (`api.py:1069-1072`) returns the hold's refusal, so a dispatch shows `BLOCKED` with it;
  - `aew lead consent show|withdraw`, and `aew lead consent approve-observed`, which composes the clearing `REATTACH_LEAD` set from the hold record, and composes nothing while ADC has no classification.
- **Depends on:**
  - O-01's next revision and the one batched G3 reinstall;
  - `ATTACH_LEAD` and `REATTACH_LEAD` built on the wire;
  - G3 counting on the host;
  - the launcher fixing the Lead's route (`SSC-B2`);
  - the boundary's observation (`SMP-09`) for `SSC_OBSERVED_DIFFERENT` and the hold;
  - the checkpoint feed and the notifier, for the operator's notice;
  - the operator endpoint, which is `guarantee: dev` and starts only with `--dev` (`operator_endpoint.py:22-24`). The local-channel checks are no stronger than it;
  - while `SSC-R02`'s reading of the endpoint's autostart stands, an endpoint the operator started at a terminal (`aew operator serve --dev`): a request through the autostarted endpoint is never covered.

## The gate

| Check | What it requires |
|---|---|
| **SSC-Q01** | A local attach with both leaves set and a PIN, on a G3-counting host, records a standing consent naming the five values and the consumed consent; the confirmer showed all five; the attach's output shows them |
| **SSC-Q02** | A second local attach or reattach with an equal tuple, through an endpoint the operator started at a terminal, is admitted with no PIN and no consume, and its attachment record cites the standing record's ID and version and the original `consent_set_ref` |
| **SSC-Q03** | For each member of the tuple, a planted change asks for a PIN and ends the consent with `SSC_SETUP_CHANGED` naming that member, from and to, shown only on the requester's terminal |
| **SSC-Q04** | Each of these is not covered and asks for a PIN, and the consent stands: a real `aew dashboard serve` started in a foreground terminal; a remote-login terminal; a multiplexer session attached from another login; a process with no terminal; a background job; a process that left the terminal's session (`setsid`); a scheduled start; a Lead start that the endpoint or its supervisor makes; a request through an endpoint that `aew opencode` started in the background (`operator_autostart`), whose PIN then establishes no standing consent; the auto-runner; a Lead session; a peer whose facts cannot be read |
| **SSC-Q05** | `HANDOVER_LEAD` takes one PIN with a standing consent in force, and the consent stands after its claim; `TAKEOVER_LEAD` takes one PIN and ends the consent with `SSC_TAKEN_OVER` at its admission |
| **SSC-Q06** | A trust-revocation classification on the seat ends the consent with `SSC_TRUST_REVOKED`, and the next attach asks for a PIN |
| **SSC-Q07** | A local withdrawal records `SSC_WITHDRAWN` with no PIN, the current generation runs on, and the next attach asks; a withdrawal racing an attach either lands first and the attach asks, or lands after and the attach stands, never both; a withdrawal from the dashboard is refused |
| **SSC-Q08** | With G3 counting but its service not answering the probe, a covered attach is held, no typed code is offered, and the consent stands |
| **SSC-Q09** | On a host where G3 does not count, no standing consent is established or used, an existing one shows as dormant with the reason and fix, and the typed seat-resume code is the resume path; once G3 counts again the consent covers |
| **SSC-Q10** | A covered reattach fences the predecessor and establishes exactly one successor in one step; a stale competing reattach creates no second successor; child grants stay inactive until A04; with no classification, the reattach is admitted and A04 holds |
| **SSC-Q11** | A reattach with a live predecessor or an open offer or reservation is not covered and asks for a PIN |
| **SSC-Q12** | No agent-written text, note, field or harness state (such as `model.json`) changes a comparison, and no agent can establish, use or withdraw a standing consent, or clear a hold |
| **SSC-Q13** | An observation, first or later, of a covered generation or of the establishing one, that differs from the recorded harness or route ends the consent with `SSC_OBSERVED_DIFFERENT` and holds that generation in the same commit |
| **SSC-Q14** | The oracle counts no PIN for a covered open or reopen and one otherwise, and one for a hold's clearing reattach, derived from coverage, never from a hand-kept number |
| **SSC-Q15** | A standing record whose seat, tuple or cited consent was planted to differ from the stored establishing set or its `ConsentRecord` ends with `SSC_RECORD_MISMATCH`, and the attach asks |
| **SSC-Q16** | A per-act attach with both leaves null, and an attachment admitted before the amendment was built, establish no standing consent |
| **SSC-Q17** | A covered request retried with the same key after a lost reply returns the stored outcome and dispatches nothing; a different request under the same key is a conflict |
| **SSC-Q18** | On a held generation, each of these is refused with `SEAT_SETUP_HELD`, carrying both tuples and the operator's next act: every registry row `SSC-14` derives as refused; a per-act L03 whose leaves differ from the observed tuple; an L05 offer and an offer's claim; every launch on AEW's own surface. Each act it lists as still working succeeds; a run already started runs on, and its recording acts are refused; a generation admitted under a consent that was withdrawn before the observation is held too |
| **SSC-Q19** | When a hold is set, the Lead's session receives one message at once with the four facts; every typed result until it clears carries the `SEAT_SETUP_HELD` blocker, and its readable `next` names the hold first and offers no refused act |
| **SSC-Q20** | When a hold is set, the operator gets a checkpoint feed item and, where enabled, a notification; the dashboard shows and links to the clearing act, and has no control that clears it |
| **SSC-Q21** | A hold clears only by the operator's `REATTACH_LEAD` whose leaves equal the observed tuple, which fences the held generation, establishes one successor for the same Lead, and records a standing consent for the observed setup; or by L04 or L06 ending the generation. After a Lead's release (L14) the hold stands until the operator's clearing reattach or L04. A matching later observation, a Lead message or release, a withdrawal, G3 recovering, or a reattach whose leaves differ from the observed tuple does not clear it; with no ADC classification, `approve-observed` composes nothing and the hold stands |
| **SSC-Q22** | After G3's key is rotated, the next attach or `status` read ends every standing consent on the host with `SSC_KEY_ROTATED`, and the attach asks; a current key that cannot be read asks without ending the consent |
| **SSC-Q23** | `CLOSE_ATTACHMENT`, `REVOKE_LINEAGE`, `SUSPEND_GRANT`, `REVOKE_HOST_QUALIFICATION` and L14 leave the consent standing; a covered reopen on an equal tuple after L14 or L04 is admitted, and so is a per-act L03 after them, neither refused as `HEB_ALREADY_FENCED`; the L03 map's `HEB_ALREADY_FENCED` entry keeps its code and category bytes; an attach on an unqualified host is refused locally |
| **SSC-Q24** | A loop the operator runs in their own foreground terminal, through an endpoint they started at a terminal, is admitted with no PIN on each rerun, both typed at the prompt and run as a script from it; the same loop run in the background, out of the terminal's session, or with a denied process in its chain asks for a PIN |

## Scenarios

**SSC-X01.** First open (PIN). A fresh install on a G3-counting host. The operator starts the endpoint at a terminal (`aew operator serve --dev`) and runs `aew opencode` in their terminal. No standing consent exists, so AEW asks. The confirmer shows the attach with all five values, and the operator enters the PIN. HEB admits it, records the standing consent, and the output lists the five values and how to withdraw.

**SSC-X02.** Second open, same tuple (no PIN). Next day the operator runs the same command in the same project, harness, model and profile binding, through the endpoint they started at a terminal. HEB finds the request local, the consent in force and the tuple equal. The seat is reattached with no PIN, and `status` says "admitted under your standing consent of <date>". Had the request gone through an endpoint that `aew opencode` autostarted, it would have asked for a PIN, and said why.

**SSC-X03.** Model change (PIN). The operator opens with a new model. Step 4 fails on the model. The consent ends, `SSC_SETUP_CHANGED`, naming old and new on the operator's terminal. AEW asks. One PIN later the seat is attached, and a new standing consent names the new model. Going back to the old model is another PIN.

**SSC-X04.** Remote attach (PIN). The operator, away from the desk, asks the dashboard to open the Lead. The request is not local. It goes as the per-act O-01 set, and the PIN is needed at the confirmer. The standing consent is untouched, and the next local open is still covered.

**SSC-X05.** Handover (PIN). With a standing consent in force, the operator hands the seat to a named successor (`HANDOVER_LEAD`). The offer takes its own PIN, as adopted, and needs ADC's `ROUTINE`. The successor's claim establishes the next generation, and the standing consent still stands for the next local reattach.

**SSC-X06.** Withdrawal then open (PIN). The operator runs `aew lead consent withdraw` in their terminal. No PIN is asked, the record ends `SSC_WITHDRAWN`, and the current Lead works on. The next open asks for a PIN, and that PIN establishes a new standing consent.

**SSC-X07.** G3 not answering on a G3-counting host (held). The G3 service is down. The operator's covered reopen is held. No typed code is offered (`G3-11`). The standing consent stands, and the reopen goes through once G3 answers.

**SSC-X08.** A crashed Lead. The Lead's harness died, and HEB records it ended. A local reopen on the same tuple, through the endpoint the operator started at a terminal, is covered. HEB fences the old generation and establishes one successor. ADC has not classified the end yet, so A04 holds the child grants until it does.

**SSC-X09.** A takeover after a Lead went wrong. The operator takes over with a PIN. At the takeover's admission the standing consent ends, `SSC_TAKEN_OVER`, before ADC classifies anything. The next open asks for a PIN.

**SSC-X10.** A multiplexer attached from a phone (PIN). The operator started a tmux session at the desk, and later attaches to it over ssh from a phone and runs `aew opencode`. The endpoint finds a multiplexer server among the peer's ancestors, so the request is not local. AEW asks for a PIN, and the consent stands.

**SSC-X11.** A Lead found on another model (held, then one PIN). A covered Lead runs. The boundary observes its route on a model other than the recorded one. In one commit HEB ends the consent (`SSC_OBSERVED_DIFFERENT`) and holds the generation. The Lead's session gets a message at once: it is held; the approved model against the observed one; it can still read, message the operator, and cancel or stop things, and its running workers run on, though nothing they record is admitted while the hold stands; the operator must approve the observed setup with one PIN or end the session. The Lead tries to delegate a Ticket. The refusal is `SEAT_SETUP_HELD`, with the same facts. Every result's `next` names the hold. The operator's dashboard shows the hold, and the notifier fires. At their terminal the operator runs `aew lead consent approve-observed`. The confirmer shows the reattach with the observed model, and the operator enters the PIN. HEB fences the held generation and establishes one successor for the same Lead. ADC has classified the transition, so A04 can then reaffirm the eligible child grants. With no classification, `approve-observed` would have composed nothing and said so, and the hold would have stood until one existed or the operator ended the session. The next local open on the observed setup, through an endpoint the operator started at a terminal, is covered.

**SSC-X12.** A G3 key rotation (PIN). The operator reinstalls G3 with a new key. The next `status` read ends the seat's consent, `SSC_KEY_ROTATED`. The next open asks for a PIN, and that PIN establishes a new standing consent signed with the new key.

## Rulings

**SSC-R01.** The covered path is HEB's own attach path, not an O-01 command. The precedent is the handover claim (`I1-PROFILE.md:140`), made "under the operator's one consent, with no second approval". The establishing PIN covers all five members, because the targets gain `harness_ref` and `lead_route_ref`, as the operator decided: "yes, tight, one batched reinstall" (`2026-12-01-operator-g3-version-tight-seat-one-reinstall.md:19`, `:24`). So `G3-03` and `G3-04` hold in full, and "One G3 PIN establishes the consent for it" (`2026-11-30-operator-standing-seat-consent.md:28`) is read as a PIN over the whole tuple. The looser choice, harness and model from the launcher alone, is not taken.

**SSC-R02.** These go beyond the operator's records. Each tightens, and the operator can strike any at adoption. The two points revision 3 sent back, which did not tighten, are now the operator's decisions (`SSC-R14`, `SSC-R17`).
- one standing consent per seat, and going back to an earlier tuple is a PIN (`SSC-02`; `SMP-04`'s route return);
- the operator chooses standing or per act at the PIN (`SSC-02`);
- a request with a different tuple ends the consent at once, even before its PIN is entered (`SSC-04`, step 4). The looser choice ends it only when a new consent replaces it;
- the tuple's readings: the harness's version, the model's provider, and the host as the installation (`SSC-01`);
- the profile binding's epoch is part of the tuple (`SSC-01`);
- the model's source is a route the launcher fixes, never harness state (`SSC-01`);
- the local channel's checks: made by the endpoint on its peer; the chain from the peer to an interactive shell kept on the same terminal and in its session; every process in that chain and above it checked against the deny list, with AEW's own processes other than the peer on it; the multiplexer and remote-login checks; and "cannot read" as not local (`SSC-03`);
- the deny list's reading of "automated start": any requester with a denied process in its chain or above it (`SSC-03`). It does not reach a loop the operator writes and runs in their own foreground terminal, at the prompt or as a script, which the operator decided is covered (`SSC-R14`);
- **the endpoint's autostart** (`SSC-03`). INFERRED, with a conflict the record does not settle. The record asks a fresh PIN for "the endpoint's autostart" (`2026-12-01-operator-own-loop-is-covered.md:20`). In the product, that is `aew opencode` starting the endpoint in the background (`operator_autostart.py:1-5`, `operator_endpoint.py:32-37`, `desktop_notifier.py:77`), and every covered request runs through that endpoint by default. Read that way, no request through an autostarted endpoint is covered. Read as a Lead start that the endpoint or its supervisor makes, such requests stay covered when they pass the other checks. This position applies both readings: a start the endpoint or its supervisor makes has a denied ancestor, and a request through an autostarted endpoint is not local and establishes nothing. **This point is load-bearing.** While it stands, a covered request needs an endpoint the operator started at a terminal (`aew operator serve --dev`), which `aew opencode` reuses and never stops (`operator_autostart.py:4-5`). Struck, only the first reading applies, and a request through the autostarted endpoint is covered when it passes the other checks. The operator settles which at adoption;
- only a local, per-act L02 or L03 with both leaves set establishes the consent, not a remote one, a claim or an older consent (`SSC-02`);
- `SSC-00`'s conditions;
- `SSC_TAKEN_OVER`, `SSC_RECORD_MISMATCH`, `SSC_KEY_ROTATED`, and `SSC_OBSERVED_DIFFERENT` at every observation (`SSC-06`);
- a takeover ends the consent. This is the tighter side than `SMP-R06`, under which "A takeover doesn't end the consent" (`SMP-POSITION.md:136`) (`SSC-06`, `SSC-R04`);
- a reattach over a live predecessor or a pending handover is not covered (`SSC-05`);
- a covered attach still requires G3 to count and answer (`SSC-04`, step 1; `I1-PROFILE.md:146`);
- withdrawal from the local channel only (`SSC-08`);
- the hold also covers the per-act generation that established the consent, and a `STANDING` generation whose consent had already ended (`SSC-14`);
- the hold refuses every `PRESERVING_OR_INCREASING` act on the held generation's standing, not only those that start something, a started run's recording acts included (`SSC-14`);
- the hold refuses an L03 whose leaves differ from the observed tuple, an L05 offer, and an offer's claim (`SSC-14`);
- a Lead's own release (L14) does not clear a hold (`SSC-14`);
- a clearing reattach needs ADC's classification while O-01 cannot carry its absence (`SSC-14`, `SSC-B3`);
- the clearing reattach must carry exactly the observed tuple, and is started only from the operator's own terminal (`SSC-14`);
- the current-key file, a fourth item in the one batched reinstall beside the three the operator named (Interfaces, `SSC-R12`). **This point is load-bearing.** Struck, HEB cannot read a current key, so every covered attach asks (`SSC-04`, step 3), and the standing consent covers nothing. To keep coverage without the file, `SSC_KEY_ROTATED` would have to go too, which reopens the designer's ruling on key rotation (`SSC-R12`).

**SSC-R03.** G3 not answering holds a covered attach rather than admitting it. The standing consent is a consumed G3 consent's effect, so `G3-12`'s "while" applies at each use, as at the handover claim (`I1-PROFILE.md:146`). It keeps the operator's words that a G3 failure or no answer "holds the resume under G3-11. It never falls back to the code" (`2026-11-30-operator-seat-resume-code-where-g3-does-not-count.md:19`).

**SSC-R04.** A takeover ends the consent; a handover keeps it. Each takes its own PIN, as the operator decided (`2026-11-30-operator-standing-seat-consent.md:32`). The designer ruled the rest (the designer's triage of the drafts' open items, SSC item 7):
- **Takeover:** a takeover fences without waiting for a classification (`I1-PROFILE.md:164`), often because a Lead went wrong. If ADC never classifies it, a consent that survived would cover the next open with no PIN. Ending it costs one PIN after each takeover.
- **Handover:** its offer and its claim both need ADC's current `ROUTINE` (`I1-PROFILE.md:129`, `:144`), and a trust revocation before the claim defeats it. So a handover is routine by ADC's own rule. Keeping the consent through it follows SMP, where a new generation keeps a matched consent (`SMP-03`).
- **SSC departs from `SMP-R06` on the takeover.** `SMP-R06` keeps the steering consent through a takeover (`SMP-POSITION.md:136`). SSC ends the seat consent instead, which is the tighter side, by the designer's ruling above. It is listed in `SSC-R02`.

**SSC-R05.** The local channel is a condition, not origin (`SSC-03`). This keeps `G3-13` and `I1-PROFILE.md:172` unchanged: a terminal never approves anything. A covered attach is not G3 origin. It is admitted under HEB's record of a consent the operator gave with their PIN, as `SMP-03`'s inherited mode is recorded by R-01 under the cited consent. That reading of L02/L03's `PROTECTED_G3` origin is the loosening the operator decided, and the Status lists it.

**SSC-R06.** A remote-login terminal, and a multiplexer session that may be attached from elsewhere, count as "another device" (`2026-11-30-operator-standing-seat-consent.md:34`). INFERRED: the record names another device; a remote login is one; and the endpoint cannot tell where a multiplexer client sits.

**SSC-R07.** PIN count per V-01 path (`2026-11-30-operator-attach-reattach-adopted.md:14`), without steering raises.
- **Today:** V1 3, V2 4, V4 4 (`DESIGN.md:309`). V3 is 0, or 1 when its path reaches the open (`oracle.py:131-134`, `:255-256`). V4 is V1 plus its setting step (`oracle.py:134`).
- **With this built, while the oracle's plan step stays `PROTECTED_G3`** (`oracle.py:105`):
  - the first session on a tuple: V1 3; V2 3, because its reopen on the same tuple adds none; V3 0 or 1; V4 4;
  - a later session on the same tuple: V1 2 (plan and publish); V2 2; V3 0; V4 3.
- **The operator's record reads lower for V1:** "V1's PIN budget after the first session reads publish only (plan and approach under `2026-11-30-operator-lead-accepts-ticket-plans.md`'s tiers)" (`2026-11-30-operator-standing-seat-consent.md:42`). That holds once the plan step follows the tiers, and its tier asks no PIN. V1's plan step follows the Story or Epic approval and its tier (`2026-12-01-operator-approves-at-story-or-epic.md:19-23`, `2026-12-01-operator-assessor-sets-the-class.md:25-28`). Then a later session is V1 1, V2 1 and V4 2, and a first session is V1 2, V2 2 and V4 3 (INFERRED: the oracle's plan step then counts no PIN at such a tier). The seat counts in both sets are the same: a covered open or reopen counts none.
- **Added by revision 3, on paths V-01 does not plan:** a hold costs one PIN to clear, at most once per observed mismatch. A G3 key rotation costs one PIN per seat afterwards.
- **The savings come only once `SSC-00` holds:** the target leaves and the reinstall, a launcher that fixes the Lead's route, and the hold built. Today the model member is unknown on OpenCode (`SSC-01`), so nothing is covered. While `SSC-R02`'s reading of the endpoint's autostart stands, they also need an endpoint the operator started at a terminal: through the autostarted endpoint every open and reopen is a PIN, as today.
- If the route the boundary observes often differs from the launcher's statement, the consent keeps ending and the generation keeps being held (`SSC_OBSERVED_DIFFERENT`, `SSC-14`), and the savings shrink.

**SSC-R08.** G3 that stops counting leaves the consent dormant, not ended (`SSC-06.c`). The record does not list it among the acts that need a fresh PIN (`2026-11-30-operator-standing-seat-consent.md:30-34`). `SMP-04` keeps a consent given through G3 when G3 later does not count (`SMP-POSITION.md:48`). While dormant it covers nothing. The designer ruled this (TRIAGE, SSC item 8).

**SSC-R09.** No expiry. No measured source sets one, and a limit with no source is not set. `AP5-R03` refused one on the same ground. The designer ruled this (TRIAGE, SSC item 4).

**SSC-R10.** Stops do not end the consent (`SSC-06.e`). If a close ended it, a normal close and reopen would ask again. The attach is still refused on an unqualified host (`HEB-01.c`). The designer ruled this (TRIAGE, SSC item 5).

**SSC-R11.** With no classification at a covered reattach, the reattach is admitted and A04 holds, as A-25 does (`:53`). The tighter claim rule (`I1-PROFILE.md:144`) would make most crash resumes a PIN. The designer ruled this (TRIAGE, SSC item 6).

**SSC-R12.** A G3 reinstall that rotates the key ends every standing consent, at one PIN per seat afterwards (`SSC_KEY_ROTATED`). Rotation is a rare root act by the operator (`G3-14`). The wire reports no current key, so the install publishes it (Interfaces). That is an install file in the one batched G3 version, shown to the operator with its bytes; no wire call or body changes. The designer ruled the ending (TRIAGE, SSC item 9). The means is INFERRED. Without the file no attach is covered (`SSC-R02`).

**SSC-R13.** Withdrawal is from the local channel only (`SSC-08`). From the dashboard it would be a new operator surface whose authentication this position does not state, and a remote request through it could force PINs. The designer ruled this (TRIAGE, SSC item 10).

**SSC-R14.** A loop the operator writes and runs in their own foreground terminal, typed at the prompt or run as a script from it, passes `SSC-03`'s checks, and AEW does not separate it from the operator typing the command. The record asks a fresh PIN for "an automated or scheduled start" (`2026-11-30-operator-standing-seat-consent.md:34`), and a designer ruling cannot loosen the record, so revision 3 sent it back to the operator (`:39`). The operator decided: "a, covered. the sweep is fine" (`2026-12-01-operator-own-loop-is-covered.md:15`). Such a loop is the operator acting, each rerun is covered, and no keypress is added (`:19`). AEW's own automated starts still need a fresh PIN: the auto-runner, a scheduled start, the endpoint's autostart and the dashboard (`:20`). The record does not settle what "the endpoint's autostart" means; this position's reading is `SSC-R02`'s, under which the loop is covered through an endpoint the operator started at a terminal (`SSC-03`).

**SSC-R15.** The tuple has no Lead member, as the operator's tuple has none (`2026-11-30-operator-standing-seat-consent.md:27`). The designer ruled this (TRIAGE, SSC item 12).

**SSC-R16.** The hold follows the operator's decision (`2026-12-01-operator-seat-mismatch-holds.md:19-33`). Where the record is silent, these readings are INFERRED, and each takes the tighter side or the adopted path:
- **The clearing PIN is a per-act `REATTACH_LEAD`.** It is the adopted L03 path: A-25 binds the exact predecessor and fences it in the same step (`:22`, `:31`), and HEB's reattach checks refuse only a stale or already succeeded one (`SSC-05`). It needs no new action and no registry row. The Lead keeps the seat in a successor generation, and its child grants wait for A04, as after any reattach.
- **The clearing reattach needs ADC's classification.** O-01 0.9's `recovery_classification_ref` cannot be null, so the set cannot say that none exists. Rather than invent a value, the hold stands until ADC classifies, or the operator ends the generation (`SSC-B3`).
- **The refused set is the registry's whole increasing side** on the generation's standing. It is derived from the rows, so a later row is covered without a list to keep.
- **L03 and L05 are named refusals,** outside the derivation, since their origin is `PROTECTED_G3`. An L03 with other leaves would approve a setup the operator did not see observed. An L05 would pass the seat on with neither of the operator's two ways out.
- **Running children run on** until the clearing reattach or an end, when they follow HEB-07.i. The operator's existing stops still apply. Their recording acts are refused while the hold stands, because those rows are on the increasing side.
- **A Lead's own release (L14) does not clear the hold.** The record names only the operator as ending the generation (`:24`). After L14 the operator clears it by the approving reattach or by `CLOSE_ATTACHMENT`.
- **`SEAT_SETUP_HELD` is an owner refusal mapped to `AUTHORITY_REFUSED`.** The generation is current, so `PRECONDITION_STALE` would mislead the Lead.
- **The Lead's notice is not batched.** The record says "at once", so it does not wait for a Story's digest.
- **The readable `next` names the hold first.** The record says the hold is "the Lead's next step in every typed result". Today a blocker is printed last, so the order changes for this blocker.

**SSC-R17.** HEB's reattach check reads `HEB_ALREADY_FENCED` as a predecessor that a later generation has already succeeded (`SSC-05`). A-28 sends a fenced or vacant seat to `REATTACH_LEAD` (`I1-PROFILE.md:162`, `:179`), and L14 and L04 each fence the generation (`:98-101`; A-32's L04 owner text, `:641`). Read literally, the L03 map would refuse every reattach after them. The reading follows the claim's own fence rule (`I1-PROFILE.md:143`). The operator decided it: "right its just fixing some wording to match. so go ahead" (`2026-12-05-operator-reattach-after-release.md:19`). It holds on both paths (`:23`). O-01's next revision "rewords that refusal to match. No reason is added or removed" (`:24`): it gives the reason this stated meaning where O-01 defines its reasons. The L03 map's entry, `"HEB_ALREADY_FENCED": "PRECONDITION_STALE"` (`refusal-reasons-0.9.json:495`), keeps its code and category bytes, since a new code or category would remove a reason and add one.

### Open for the operator

- **Adoption.** This position loosens authority, so it is the operator's to adopt, by its bytes (`2026-11-30-operator-standing-seat-consent.md:39`). At adoption the operator may strike any of `SSC-R02`'s points, as each tightens.

The two items revision 3 left open are decided:
- item 1, the operator's own loop, by `2026-12-01-operator-own-loop-is-covered.md`: covered, and AEW's own automated starts still need a PIN (`SSC-03`, `SSC-R14`);
- item 2, reopening after a release or a close, by `2026-12-05-operator-reattach-after-release.md`: the reading of `HEB_ALREADY_FENCED` stands, and O-01's next revision gives that refusal the matching meaning, with the L03 map's bytes for it unchanged (`SSC-05`, `SSC-R17`).

Every other item revision 2 left open is decided:
- items 1 and 2 by `2026-12-01-operator-g3-version-tight-seat-one-reinstall.md`;
- item 3 by `2026-12-01-operator-seat-mismatch-holds.md`;
- items 4 to 10 and 12 by the designer (TRIAGE, "Ruled by the designer");
- item 11 by `2026-12-01-operator-own-loop-is-covered.md`, since covering the loop loosens the record;
- item 13, `SSC-R02`'s points, is the operator's choice at adoption, as each tightens.

## Backlog

**SSC-B1.** A D-01 read of the seat's basis and the standing record, so the dashboard shows it. It is a D-01 addition, outside V-01.

**SSC-B2.** The launcher must fix the Lead's route and state it, which it does not do today (`lead.py:80-82`, `:997-1011`). The boundary's observation has evidence today for OpenCode 2.2.6 only, and the Lead's own route to `switchModel` is unproved (`SMP-B4`). Until both exist for a harness, that harness takes `SSC-00`'s adopted path.

**SSC-B3.** O-01 0.9's `REATTACH_LEAD` target cannot say that ADC has no classification: `recovery_classification_ref` is a required string that cannot be null (`o01-command-0.9.schema.json:4732-4735`, `:4752`). Yet A-25 admits such an L03 (`:53`). This is a gap for every per-act L03, not only the hold's. Until O-01 says how an L03 carries it, `SSC-14`'s clearing reattach needs a classification.

## Not covered

- Classes J, W and P: each protected action other than L02 and L03 keeps its consent as decided or adopted. The hold refuses some of their acts on a held generation (`SSC-14`), and changes none of their consents.
- Windows and any host where G3 does not count: unchanged, with the typed code for resume.
- The steering mode's persistence (`SMP-`), which this neither reads nor changes.
- A04's reaffirmation, which needs no PIN already. It is refused only on a held generation.

## Changes

### Revision 4

- **Revision 4 (2026-12-05):** applies the operator's decisions on revision 3's two open items, and the fixes from a check of its draft.
  - **`2026-12-01-operator-own-loop-is-covered.md`** (old item 1), option (a):
    - a loop the operator writes and runs in their own foreground terminal is the operator acting, and each rerun is covered, with no keypress (`SSC-03`, `SSC-R14`);
    - AEW's own automated starts still need a fresh PIN: the auto-runner, a scheduled start, the endpoint's autostart and the dashboard (`SSC-03`);
    - `SSC-R02` now cites the decision on the loop instead of an open item.
  - **`2026-12-05-operator-reattach-after-release.md`** (old item 2):
    - the reading of `HEB_ALREADY_FENCED` is the operator's decision, no longer INFERRED, on both paths (Status, `SSC-05`, `SSC-R17`);
    - O-01's next revision rewords that refusal to match, adding or removing no reason (Status, `SSC-05`, Interfaces);
    - `SSC-Q23` also checks a per-act L03 after L14 or L04.
  - **Fixes from the check of the draft:**
    - **The endpoint's autostart.** The draft read it as a start the endpoint makes itself, or a request through an endpoint that `aew opencode` did not start, and called both readings tighter. In the product the endpoint's autostart is `aew opencode` starting the endpoint in the background (`operator_autostart`), so the draft let cover exactly the endpoint the decision names. `SSC-03` now cites the product's meaning, names the conflict, and applies both readings until the operator settles the term: a start the endpoint or its supervisor makes has a denied ancestor, and a request through an autostarted endpoint is not local, asks for a PIN and establishes nothing. A covered request needs an endpoint the operator started at a terminal, which the endpoint knows from its own start. The "both tighter" claim and "That bullet is unchanged" are dropped. The reading is listed in `SSC-R02` as INFERRED and load-bearing, with what striking it does. Knock-on edits: "What the adopted text already decides" (the product's autostart), Parts, `SSC-06.a`, `SSC-11`, Interfaces (Candidate code, Depends on), `SSC-Q02`, `SSC-Q04`'s cases, `SSC-X01`, `SSC-X02`, `SSC-X08`, `SSC-X11`, `SSC-R07` and `SSC-R14`;
    - **the loop's scope.** `SSC-03`'s check no longer needs the peer's parent to be an interactive shell. The chain from the peer to an interactive shell must stay on the same terminal and in its session, and every process in it and above it is checked against the deny list, which now also names AEW's own processes other than the peer. So a loop run as a script from the prompt is covered, as the decision says. `SSC-R02`'s points on the checks and the deny list say so. `SSC-R14` and `SSC-03` no longer say AEW "cannot tell" the loop from typing. New gate row `SSC-Q24` checks the loop at the prompt and as a script, and `SSC-Q04` adds a process that left the terminal's session;
    - **what the reword touches.** The L03 map holds only `"HEB_ALREADY_FENCED": "PRECONDITION_STALE"` (`:495`), and the product has no other text for the reason. The reword is now a stated meaning given where O-01 defines its reasons. The map's code and category keep their bytes, and its only change is `SEAT_SETUP_HELD`. "Wording changes" is removed from "What it keeps" and Interfaces; the Status, `SSC-05`, `SSC-R17`, "Open for the operator" and `SSC-Q23` say so, and "What the adopted text already decides" records the map's entry.
  - **Also:** the Authority list and "What the adopted text already decides" cite both decisions, with the operator's words. "Open for the operator" lists only adoption itself. The Status no longer points to open items. `SSC-R07` says the hold's and the rotation's PIN costs were added by revision 3.

### Earlier changes

- **Revision 3 (2026-12-01):** applies three sets of decisions, and the fixes from a check of its draft.
  - **`2026-12-01-operator-g3-version-tight-seat-one-reinstall.md`** (old items 1 and 2):
    - the tight rendering is decided: the targets gain `harness_ref` and `lead_route_ref` (`SSC-R01`, Interfaces);
    - one batched reinstall per host carries the owner names and the bump to `g3-0.6.2-candidate`, the target leaves' G3 bytes, and #632 PR A3's G3 change, folded into one version and shown to the operator before pinning (Interfaces).
  - **`2026-12-01-operator-seat-mismatch-holds.md`** (old item 3), option (b):
    - `SSC-14` defines the hold: when it is set, what it is, what is refused, what still works, how the Lead and the operator are told, and how it clears;
    - `SSC_OBSERVED_DIFFERENT` now holds the generation (`SSC-06`);
    - `SEAT_SETUP_HELD` is added to the refused actions' maps in O-01's next revision (Status, Interfaces);
    - the hold record is added (`SSC-09`), with `status` (`SSC-11`), the oracle (`SSC-12`), gate rows `SSC-Q13`, `SSC-Q18` to `SSC-Q21`, scenario `SSC-X11`, and `SSC-R16`;
    - `SSC-00` no longer waits on an operator ruling. It needs the hold built.
  - **TRIAGE, "Ruled by the designer", SSC items 4 to 12:**
    - 4, no expiry (`SSC-02`, `SSC-R09`);
    - 5, stops do not end the consent (`SSC-06.e`, `SSC-R10`, `SSC-Q23`);
    - 6, classification unavailable: admitted with A04 held (`SSC-05`, `SSC-R11`, `SSC-Q10`);
    - 7, a takeover ends the consent and a handover keeps it (`SSC-R04`);
    - 8, G3 that stops counting leaves it dormant (`SSC-06.c`, `SSC-R08`);
    - 9, a key rotation ends every standing consent: `SSC_KEY_ROTATED`, the current-key file, `SSC-Q22`, `SSC-X12`, `SSC-R12`;
    - 10, withdrawal from the local channel only (`SSC-08`, `SSC-R13`, `SSC-Q07`);
    - 11, the operator's own loop: covered in this revision, with no keypress (`SSC-03`, `SSC-R14`). Because it loosens the record's "automated or scheduled start", it goes back to the operator as open item 1. The loop case leaves `SSC-Q04`;
    - 12, no Lead member (`SSC-01`, `SSC-R15`).
  - **Fixes from the check of the draft:**
    - a Lead's own release (L14) no longer clears a hold. The hold stays until the operator's approving reattach or `CLOSE_ATTACHMENT` (`SSC-14`, `SSC-09`, `SSC-R16`, `SSC-Q21`, Parts);
    - `HEB_ALREADY_FENCED` is read as a predecessor already succeeded, so a reopen after L14 or L04 is admitted. This is INFERRED and open item 2 (`SSC-05`, `SSC-13`, `SSC-06.e`, `SSC-R17`, `SSC-Q23`, Status);
    - a held generation refuses an L03 whose leaves differ from the observed tuple, an L05 offer and its claim, each with `SEAT_SETUP_HELD`. The L03 and L05 maps gain that reason (`SSC-14`, Status, Interfaces, `SSC-Q18`, `SSC-R02`, `SSC-R16`);
    - the refused set is listed as 0.9 derives it, recording acts included. A started run's recording acts are refused, and "their outputs are recorded" is dropped (`SSC-14`, `SSC-Q18`, `SSC-X11`);
    - the clearing reattach needs ADC's classification, since 0.9's `recovery_classification_ref` cannot be null (`SSC-14`, `SSC-B3`, `SSC-Q21`, `SSC-X11`);
    - `SSC-R02` says the current-key file is load-bearing, and what striking it does (`SSC-R12`);
    - `SSC-R04` says SSC departs from `SMP-R06` on the takeover, and `SSC-R02` lists it;
    - `SSC-R07` quotes the record's V1 budget, and gives the counts both while the plan step is a PIN and once it follows the tiers.
  - **Also:** "Open for the operator" now holds two items. `SSC-R07` adds the hold's and the rotation's PIN costs. "What it amends" now lists the refused actions' maps and owners, the reading of HEB's reattach check, and A-37's install for the current-key file. "What it keeps" names only the L02 refusal map; the L03 map gains one reason. `SSC-05` says why a live predecessor is not covered, without calling the per-act reattach a takeover.
- **Revision 2 (2026-11-30):** answers two review rounds.
  - G3 checks use existing means only. The current-key check and `SSC_ISSUER_CHANGED` are dropped, and key rotation is open item 9.
  - Step 1 is split into dormant (G3 does not count) and held (G3 does not answer).
  - The amendment list is completed.
  - The covered request, its key and its outcomes are defined (`SSC-13`).
  - The targets gain `harness_ref` and `lead_route_ref`, so the PIN shows all five members. The looser choice is open item 2.
  - The local channel is checked by the endpoint on its peer, with a deny list and a multiplexer check.
  - A takeover ends the consent.
  - The model's source is a route the launcher fixes, compared at every observation. What happens to a mismatched generation is open item 3.
  - The standing record is bound to its stored consent (`SSC_RECORD_MISMATCH`).
  - An older consent establishes nothing.
  - Withdrawal is from the local channel only.
  - V3 is added to the PIN count.
  - Paths and the A-32 index are corrected.
- **Revision 1 (2026-11-30):** first draft, from the operator's decision `2026-11-30-operator-standing-seat-consent.md`.
