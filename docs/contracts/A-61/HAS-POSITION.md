<!--
generated: do not edit; regenerated from the adopted design text (see README.md)
position: A-61
source: 30-stages/STG-36-host-assessor/adopted/has-r4/HAS-POSITION.md
source-sha256: bbaa4b69edb312d0366c01da812b69f3f9e15c16fea11899df8b5bfae0b2c3ca
edits-sha256: 32ae372e3e53385addedc52f70d11e0f7ee3fd3e3c7cff392f359ae5debb10fe
-->

# HAS: the host assessor, an active preflight that qualifies a deployed profile (PROPOSED, revision 4)

**Namespace:** `HAS-`
**Status:** proposed, revision 4, 2026-12-05. A draft for the lead designer. Revision 1 had two reviews: one on conformance and correctness, one on authority and security. Revision 2 answered both. Revision 3 applies the operator's three decisions of 2026-12-01 on this draft's open items, and the designer's rulings on the rest. It also follows the operator's checkpoints decision of 2026-12-01 (`CHK`). Revision 4 changes format only. See "Changes".
- **What it answers:** what the host assessor is, who runs it, what it tests, what it records, and how owners read its record. A-51 (AP5) and A-52 (RHC) both name the assessor as the only thing that makes a profile meet their rows. It has never been built.
- **How it amends:** by addition, with one interim departure the operator decided (below). No adopted byte moves, and no O-01 type is added. It builds what these adopted rules already require:
  - A-51's `AP5-01` and `AP5-R01`;
  - A-52's `RHC-02` and `RHC-R01`;
  - A-39's `I6-08` and `I6-09`;
  - A-06's `HEB-03.g` and `HEB-10.a`.

  It loosens nothing beyond what the operator decided. Where a safe default was needed, the rule text fails closed.
- **The one departure** (`INT:31`): until IF-13 is built, the operator approves the deployed profile by a root command on the qualified host, bound to its policy digest, instead of "only by IF-13's types" (`AP5:67`). "This departs from AP5:67's "only by IF-13's types" for the interim only. The departure is noted in HAS's next revision and adopted with it."
  - INFERRED, as the same substance: the same interim approval also stands in for `AP5:91`'s clause "by IF-13's `ADOPT_MANIFEST_EDIT` and `REQUEST_PROFILE_CHANGE`". The rest of `AP5:91` stands: the approval is the operator's, and the qualification is the assessor's. `INT:24` relies on it.
  - INFERRED: the interim revocation is not a departure. It only reduces (`INT:26`, `I6-08.c`). Until IF-13 is built, the operator's root command records it in the assessor's store, in the place of "IF-13's revocation record" (`AP5:228`). Nothing is loosened by that.
  - Both interim acts retire when IF-13 is built (`INT:30`, `HAS-B2`).

**Authority:**
- the operator's decision `00-governance/decisions/2026-11-30-operator-build-the-host-assessor.md` (HOST-ASSESSOR-BUILD-2026-11-30);
- `00-governance/decisions/2026-12-01-operator-rocky8-vm-is-the-qualified-host.md` (ROCKY8-QUALIFIED-HOST-2026-12-01), answering open item O1;
- `00-governance/decisions/2026-12-01-operator-assessor-root-install-and-review-route.md` (ASSESSOR-ROOT-AND-REVIEW-ROUTE-2026-12-01), answering open items O2 and O4;
- `00-governance/decisions/2026-12-01-operator-interim-profile-binding-and-revocation.md` (INTERIM-PROFILE-AND-REVOCATION-2026-12-01), answering open items O6 and O7;
- `00-governance/decisions/2026-12-01-operator-checkpoints-and-objections.md` (CHECKPOINTS-AND-OBJECTIONS-2026-12-01), item 2, for how a hold reaches the operator;
- the lead designer's rulings on open items O3 and O5 (the designer's triage of the drafts' open items, "Ruled by the designer").

**Threat model:** the operator's G3 threat model (`00-governance/decisions/2026-10-19-operator-G3-threat-model.md`), under the security depth reset (`2026-10-24-operator-security-depth-reset.md`).
- **In model:** steered agents, and AEW's own host software acting through its APIs because of a bug or a manipulated request (`2026-10-19…:24-26`). That includes an agent in a run labelled weaker, which runs uncontained under the operator's account.
- **Out of model:** "Malicious code running as the operator's UID" (`2026-10-19…:20`).

**Research consulted:** none was run for this draft. `tools/research_index.py lookup` is owed for `HEB-03.g`, `HEB-10.g`, `S01-09`, `S01-18`, `IF13-06` and `RHC-02`.
**Files:** this text only. Its gate is `check_has.py`, a derivation check, plus the product tests named in "The gate".

**Path short forms used below** (workspace-relative):
- `A-06` = `10-adopted/RECONCILED-SOURCE-BASELINE/01-ADOPTED-SOURCE-BYTES/A-06__AEW-hosting-execution-boundary-contract-candidate-v0.3.1.md`
- `A-07` = `.../A-07__AEW-assurance-evidence-boundary-contract-candidate-v0.3.1.md`
- `A-17` = `.../A-17__AEW-S01-Portable-Hosting-and-Deployment-Profile-Contract-candidate-v0.2.1.md`
- `A-18` = `.../A-18__AEW-IF13-Profile-State-and-Transition-Contract-candidate-v0.2.md`
- `AP5` = `30-stages/STG-26-A05-section-5-rows/adopted/ap5-r4/AP5-POSITION.md` (A-51)
- `RHC` = `30-stages/STG-27-A05-resource-ceilings-row/adopted/rhc-r4/RHC-POSITION.md`. This is A-52, adopted by `00-governance/decisions/2026-11-01-operator-adoption-RHC-r4.md:4,27`. The frozen file's own header still reads "PROPOSED"; the adoption is the decision record.
- `I6` = `30-stages/STG-14-I6-resource-model-and-host-policy/adopted/o01-0.8-i6/I6-PROFILE.md` (A-39)
- `DEC` = `00-governance/decisions/2026-11-30-operator-build-the-host-assessor.md`
- `VM` = `00-governance/decisions/2026-12-01-operator-rocky8-vm-is-the-qualified-host.md`
- `ROOT` = `00-governance/decisions/2026-12-01-operator-assessor-root-install-and-review-route.md`
- `INT` = `00-governance/decisions/2026-12-01-operator-interim-profile-binding-and-revocation.md`
- `CHK` = `00-governance/decisions/2026-12-01-operator-checkpoints-and-objections.md`
- Product paths are in `AEW-designer-wire` at `origin/main` `3975994f`.

## What the adopted text already decides

- **"Met" has one meaning** (`AP5:80-84`). A profile meets a row only while all four of these hold:
  - **the record:** "the host assessor's current capability assessment for that row's host test, on that profile, is qualified". "An operator's label, and a confined process's own output, never qualify" (`AP5:81`).
  - **the evidence:** "a run of the installed, protected suite (`HEB-01.h`) on that host, from the actual identities, before activation (`HEB-03.g`)". Each negative case meets `HEB-10.g`, and the receipt is built outside the confined identity (`HEB-03.i`). "The assessment names the suite's bytes by hash, and the independent review record that covers that hash (`AP5-R01`). A hash with no such record qualifies nothing" (`AP5:82`).
  - **currency:** "no material change since (`HEB-03.o`, `HEB-01.f`), including a change to the suite's bytes, and no revocation" (`AP5:83`).
  - **where it is read:** "each holding owner reads it at each effect (`IF13-09`), for the profile under which the effect, or the output it relies on, was produced (`AP5-R05`)" (`AP5:84`).
- **Who does what** (`AP5:67-71`):
  - "The operator … does not qualify a host by adopting a row, and approves a profile definition only by IF-13's types" (`AP5:67`). Until IF-13 is built, the operator's decision replaces the second half with an interim root act (`INT:21-24`, `:31`; `HAS-11`).
  - "The host assessor, outside every agent lineage, records whether a deployed profile meets a row" (`AP5:68`).
  - "HEB launches, contains and mediates. It runs the installed suite whose results are the assessor's evidence, records on each admission the assessment it admitted under, and shows its activation determination (`HEB-10.a`)" (`AP5:69`).
- **Launch permissions** (`AP5:91`): "Its approval is the operator's profile definition, by IF-13's `ADOPT_MANIFEST_EDIT` and `REQUEST_PROFILE_CHANGE`; its qualification is the assessor's". INFERRED: until IF-13 is built, the clause naming IF-13's types is under the same interim as `AP5:67` (`HAS-11`). The approval stays the operator's, and the qualification the assessor's.
- **The launch row's host test** (`AP5:98`): "the deployed profile passes classes C1 to C6 from the actual Lead and worker identities, with A-06 §3.6's evidence (`HEB-03.g`)".
- **The mediation row's host test** (`AP5:107-111`). Each case is run from the actual worker identity:
  - the inventory names every consequential channel with its mediation status, and C1 to C6 pass for every channel to protected state;
  - "a running lineage with background and detached descendants is stopped by HEB without the agent's cooperation";
  - "after the stop, or the generation's fence, no mediated request from that lineage or generation is admitted";
  - "termination and residual effects are reported apart".
- **The resource-ceilings row (A-52)**:
  - "for this row, 'met' is read per metered unit" (`RHC:8`). The assessor "records whether a deployed profile meets the row for a unit … It qualifies the unit's meter, writer and bypass coverage, and never a unit's chargeability" (`RHC:60`).
  - Its host test (`RHC:82-89`), "for each metered unit a worker's profile can reach", has seven cases:
    - the meter is outside the lineage;
    - every route is metered;
    - conservation holds under contention;
    - a request that cannot be halted is bounded;
    - an aborted request stays encumbered;
    - a worker's own attribution moves nothing;
    - enforcement reaches a running worker.
  - "Each negative case meets `HEB-10.g`'s five conditions" (`RHC:91`).
  - The "every route is metered" case "cites that assessment [C3's, under the launch or mediation row] and does not test it again" (`RHC:84`).
  - "the assessor's record for this row names the unit" (`RHC:166`).
- **Who reads which row at step 6** (`AP5:143`; `RHC:115`):
  - `AP5-02` "holds HEB's launch of the worker, never ADC's admission of the delegation".
  - "HEB's launch reads `AP5-02`; ADC's admission reads `AP5-04`, `AP5-05` and this row".
  - `AP5-04` and `AP5-05` have no host test of their own (`AP5:121`, `:134`).
- **The review rule** (`AP5-R01`, `AP5:202-207`):
  - "The suite's case set and its oracle are reviewed by an independent reviewer when the suite is adopted, and at every change to a case or its oracle."
  - "A green run alone never shows a weakened case."
  - "CI runs the same suite on reference profiles as a regression check only. CI is not a deployed profile, and qualifies none."
  - The operator kept this rule unchanged when choosing the host: "AP5-R01 is unchanged" (`VM:23`).
- **Every profile is unmet today** (`AP5-R02`, `AP5:210-211`):
  - Windows is "the profile known to fail";
  - "None exists today, for any profile";
  - "C1 is not met there".
- **Output trust is read per producing invocation** (`AP5-R05`, `AP5:225-231`):
  - HEB records, on each admission, the assessment it admitted under;
  - output produced under a revoked assessment stays untrusted after any later requalification (`AP5:228`, `AP5-X03`);
  - for staleness, "The change dates it, not its detection: output produced after the change is already unmet …, and output produced before it is unaffected" (`AP5:229`).
- **The Lead's two contexts** (`AP5-R06`, `AP5:234-236`; `A-06:236`):
  - the base is inspection-oriented: "The Lead base inspection environment must be enforced as nonmutating rather than treated as a prompt label";
  - the source-changing context is HEB's own, separately confined activation.
- **The six classes** (`A-06:229-234`): C1 workspace writes; C2 protected and secret reads; C3 inference and delegation; C4 network and external effects; C5 process and IPC; C6 agent-written execution and content.
  - "These denial classes must be qualified on the profile actually deployed" (`A-06:236`).
  - "Missing class qualification refuses the *affected* mutable capability rather than all unrelated safely qualified operations" (`A-06:236`).
- **A-06 §3.6's evidence** (`A-06:254`): "valid negative isolation tests *from the actual confined identities*", together with:
  - protected configuration, executable and runtime integrity;
  - a tested native harness and MCP route;
  - proven profile-change fencing;
  - qualified positive controls.
- **A-06 §5:**
  - "A narrow dispatch-path result may qualify that path alone; it shall not be generalized to … overall C1–C6. An execution profile that lacks a qualified minimum class remains unsupported for affected mutable activation" (`A-06:297`);
  - "Execute the C1–C6 negative probes from the *real* Lead and worker contexts" (`A-06:299`);
  - "Preserve command outcomes and environment conditions, not just PASS assertions" (`A-06:299`).
- **The supporting atoms:**
  - `HEB-01.f` (`A-06:63`): a qualification's scope;
  - `HEB-01.h` (`A-06:65`): protected enforcing executables, runtimes, configuration and policy;
  - `HEB-02.f` (`A-06:77`): a directory is not proof of isolation;
  - `HEB-02.i` (`A-06:80`): refuse mutable activation without the demonstrated denials, "including for a directly implementing Lead";
  - `HEB-03.g` (`A-06:95`): qualify "using actual identities and reachable paths";
  - `HEB-03.o` (`A-06:103`): "material changes to enforcement configuration, executable identity, credentials, tool availability or accessible effect paths shall invalidate affected qualification … without blocking unrelated qualified operations";
  - `HEB-10.a` (`A-06:185`): the activation determination;
  - `HEB-10.g` (`A-06:191`): the five conditions of a negative probe.
- **The record's shape and trust** (A-18, A-17):
  - `IF13-06` (`A-18:25`): each per-capability assessment "SHALL specify exact capability class, actor/effect/work and recipient scope, governing issuer basis, evidence/coverage/source epoch/expiry", and one of six statuses. "No aggregate `secure` or unconditional `ready` status".
  - `IF13-07` (`A-18:27`): "authority/route coverage not writable by the measured lineage". "No raw JSON status or provider signature field independently proves source authenticity".
  - `IF13-08` (`A-18:29`): changed identity "SHALL downgrade affected claims to `STALE` or `NOT_ESTABLISHED`".
  - `IF13-09` (`A-18:31`): an assessment "SHALL NOT grant execution".
  - `IF13-14` (`A-18:41`): a change or revocation "SHALL invalidate only affected assessments; a positive cached report may not override a later qualified negative/challenge".
  - `S01-02` (`A-17:45`): the manifest binds "harness and effective config digest, reachable effects/tool paths, provider route, credential boundary", and an observed `writable_reachability_digest`.
  - `S01-09` (`A-17:61`): the inventory is observed "outside the measured lineage's ability to write, omit, substitute or interfere with the observation and final result".
  - `S01-18` (`A-17:79`): "Tests SHALL include runtime manipulation, result substitution, untrusted config and alternate endpoint variants".
  - `S01-20` (`A-17:85`): "A mock passes functional semantics, not host protections."
- **Revocation and the operator's role** (A-39):
  - `I6-08` (`I6:250-254`): IF-13 records the revocation. The target names "the version of its current set of assessments, which IF-13 checks", for one host profile at one installation.
  - `I6-08.b` (`I6:260-262`):
    - "only an assessor's record that names this revocation, and rests on evidence gathered after the assessor read it, qualifies the profile again";
    - "What 'newer' means: the record names the revocation it follows, never an arrival order or a timestamp";
    - "after a second revocation a record naming the first qualifies nothing either".
  - `I6-08.b` (`I6:263`): "An operator's word never qualifies".
  - `I6-08.c` (`I6:265`): a revocation only reduces, "so it is admitted on the operator's consent alone".
  - `I6-08.d` (`I6:267`): G3 is never established by an IF-13 assessment.
  - `I6-09` (`I6:270`): "An assessor is not an operator command channel, and an operator's label is not a qualification".
  - The owner table (`I6:30-31`):
    - IF-13's configuration controller owns "profile definitions, their revisions and transitions";
    - the host assessor's records are read by "IF-13, and HEB's protection gate".
- **Independence** (`AEV-02.a`, `A-07:63`): "AEW shall determine assessor eligibility and required independence under the currently applicable ADC authority and assurance rules before admitting an assessment as independent." The operator decided that the suite reviewer's eligibility follows this rule (`ROOT:25`).

### What it answers

- **The operator's words** (verbatim, `DEC:14`): "oh yeah build it this is basically a preflight. doctor is staticvc this would actively go out and test if aew can work in the enviroment yup makes sense"
- **Decided** (`DEC:16-19`):
  - "A register row builds the host assessor, with its own design session after the wire session."
  - "V-01's strict cases that reach steps 6 and 7 wait for a qualified assessment of the Linux lane's host. They are not excused."
  - The framing: "an active preflight that goes out and tests whether AEW can work in the environment, beside `aew doctor`'s static checks."
- **The two actions held** (`DEC:6-8`):
  - `APPROVE_INTEGRATION` (W09, step 7);
  - `DELEGATE_NEW_WORKER` (step 6), which "also waits for the resource-ceilings row".

  That row is now A-52, and its host test is also the assessor's (`RHC:60`, `:82-91`). So this position serves A-52 too.
- **The operator's answers of 2026-12-01** (verbatim):
  - the qualified host (`VM:15`): "a, use the Rocky 8 VM";
  - the record's protection and the review route (`ROOT:17`): "yes, root install and c";
  - the interim approval and revocation (`INT:17`): "yes, the interim for both".

### What the operator decided on 2026-12-01

- **The qualified host** (`VM:19-23`):
  - "The Rocky 8 VM ([the operator's Rocky 8 VM]) is the host the host assessor qualifies for V-01. It runs Rocky 8, SELinux enforcing and bubblewrap. V-01's strict cases that reach steps 6 and 7 run there, against its qualified assessment."
  - "The rest of V-01 stays on CI as today."
  - "The VM's runs are the operator's to start, or a session's with the operator's agreement for that run, as with the alpha receipt. The VM is booted only when the operator says. The assessor's suite runs serially and bounded."
  - "Sudo on the VM is the operator's. The assessor's root install there (open item O2) is the operator's act."
  - "AP5-R01 is unchanged."
- **The root install and the review route** (`ROOT:21-26`):
  - "The assessor and its record store are installed by root on the qualified host …, on `g3/install.sh`'s pattern, with no timer, service or NOPASSWD entry. The install is the operator's act."
  - "Now: the operator supplies each suite review record through a root command that shows the reviewer, the reviewer's independence basis and the exact suite hash, and the operator confirms. The operator's confirmation is the operator's approval of that record."
  - "Once AEV exists: AEV's eligible-reviewer records are accepted too. Whether the operator's confirmation is still required then is decided at AEV's build."
  - "The reviewer's eligibility follows `AEV-02.a`'s assessor eligibility."
  - "Frequency: only when the suite's cases or oracles change. Never per run, per Ticket or per day."
- **The interim approval and revocation** (`INT:21-31`):
  - "On the qualified host, the operator's root command records the operator's approval of the deployed profile, bound to its policy digest. The assessor qualifies against that."
  - "A change to the deployed policy makes the approval stale, and a new one is the operator's act."
  - "The assessor's own observation never stands in for this approval (AP5:91)."
  - "The operator's root command marks the host revoked in the assessor's store. It only reduces (I6-08.c)."
  - "Every assessment of that host stops counting at once. A record that W09 or step 6a relied on names the revocation (AP5-R05, AP5-X03)."
  - "Requalifying is a new run and the operator's act."
  - "Both are operator-only root acts, never an agent's, a remote surface's or an automated start's. They are recorded with the operator's attribution."
  - "When IF-13 is built, it takes over both. The interim records migrate into IF-13's records, and the interim commands retire."
- **Checkpoints** (`CHK:31`): "Notifications only for items waiting on the operator: a sign-off, a PIN in the confirmer, a hold (for example `2026-12-01-operator-seat-mismatch-holds.md`), or a heads-up the operator may want to stop." A W09 or step 6a hold caused by an unmet assessment is such a hold (`HAS-R08`).

## The parts

- **The operator:**
  - installs the host assessor and its store as root on the qualified host (`ROOT:21`; `VM:22`);
  - starts each assessment run as a root act from the operator's own interactive login on the host (`HAS-02`). Starting a run is neither approval nor qualification (`I6-09`, `IF13-09`);
  - confirms each suite review record through the root review command (`ROOT:23`; `HAS-03`);
  - approves the deployed profile: by IF-13's types once IF-13 exists (`AP5:67`, `:91`), and until then by the interim root approval (`INT:21-24`; `HAS-11`);
  - revokes: through `REVOKE_HOST_QUALIFICATION` (`I6-08`) once IF-13 exists, and until then by the interim root revocation (`INT:25-28`; `HAS-11`).
- IF-13 owns profile definitions and their revisions (`I6:30`), checks the assessment set's version, and records revocations (`I6-08`, `I6-08.a`). It is not built (`HAS-B2`). Until it is, the interim records in the assessor's store stand in for its approval and revocation records, and the store keeps the set version (`HAS-05`, `HAS-11`). When it is built, it takes over both, and the interim records migrate (`INT:30`).
- **The host assessor** is installed, protected code outside every agent lineage. It:
  - invokes HEB's protected suite runner;
  - checks the run's conditions from outside;
  - judges each case from host-side observations;
  - writes the assessment into its protected store.
- **HEB** runs the installed suite whose results are the assessor's evidence (`AP5:69`). Its protected suite runner drives HEB's own deployed launch, containment and stop path, from the identities the deployment launches. It runs only when the assessor invokes it. HEB also:
  - reads the determination at each mutable activation (`HEB-02.i`);
  - names the assessment, and the profile's fingerprint, on each admission (`AP5-R05`);
  - shows `HEB-10.a`'s activation determination.
- **The suite** is the installed, hash-pinned case set, oracle and twins, with a review record that the operator confirms into the store by the root review command (`HAS-03`).
- **Each holding owner** reads "met" through one reader at each effect (`IF13-09`):
  - HEB at the worker's launch and the Lead's source-changing context (launch row);
  - ADC at `DELEGATE_NEW_WORKER` (A-52's row, per unit);
  - CNI and AEV at `APPROVE_INTEGRATION` (launch and mediation rows, per producing invocation).
- **`aew doctor`** shows the reader's line, including when a rerun is due. It never runs the suite and never writes a record (`HAS-08`).

### What already exists in the product (to extend, not duplicate)

| Existing mechanism | What it gives the assessor | Where |
|---|---|---|
| The launch self-test, rows 1 to 7 | Judged by the host. Each row has positive and negative parts and a host-side check afterwards. These are the closest existing cases to `HEB-10.g` | `src/aew/harness/containment/probe.py:1-46` |
| `aew doctor`'s `containment` and `trusted-code` lines | A live throwaway sandbox, "built and self-tested in a throwaway directory, with the policy's network"; whether AEW's own code lies outside every writable root | `src/aew/harness/containment/__init__.py:260-279`, `:282-298`, `:326-328` |
| Escape attacks, each checked to leave the host byte-identical | C1 cases | `tests/integration/test_containment.py:138-160` |
| Planted fail-closed controls | One protection is removed, and the covering row must fail | `test_containment.py:1226`, `:465`, `:542`; `tests/integration/test_lead_containment.py:632`, `:651` |
| The tree kill | Ends every process, including one started with `setsid` | `test_containment.py:636`, `:704`, `:736` |
| Staleness and forged-record attacks | "never admits evidence after revocation"; forged run records move nothing | `tests/regression/test_m3_harness_adversarial.py:332-492`, `:531-582`, `:861` |
| `tools/harness_qualify` | Runs the real harness binary with no key, using a scripted local model on loopback. Records the binary's sha256 and keeps a host-scoped result | `tools/harness_qualify/__init__.py:3-8`; `core.py:45-46`, `:457-470` |
| `aew.g3standing` | One function, computed per call and never cached. Its condition 3 is "no weaker agent context was live on this host within the window", read from the register of weaker contexts | `src/aew/g3standing.py:1-16`; `src/aew/harness/weaker_register.py:61` (`WINDOW_S`) |
| `g3/install.sh` | A root-owned, offline install from hash-pinned wheels. "Nothing under /opt/aew-g3 is writable by the operator" | `g3/install.sh:2-13` |
| Run labels | Every run records what containment it actually had. `containment.mode: allow_weaker` launches a failing sandbox "with the weaker label" | `containment/__init__.py:9-10`, `:55-59`, `:90` |
| `tests/platform-skips.yaml` | Platform-only skips are a reviewed decision | `tests/platform-skips.yaml:1-3` |

- **Not in the product today:**
  - `REVOKE_HOST_QUALIFICATION`: git grep over `src` at `3975994f` finds nothing;
  - IF-13's profile definitions;
  - a layout digest;
  - R-01's ceilings, headroom or writer: git grep for "ceiling" or "headroom" in `src` finds only G3 and the STG-02 adopted schemas.
- **Name clash:** the product's "assessor" today is F8's *plan* assessor (`src/aew/engine/gate_ops.py:179-203`). This position always says "host assessor" (`HAS-R05`).

## Rules

**HAS-00. Precondition.** These hold as adopted:
- A-51's `AP5-01` to `AP5-07`;
- A-52's `RHC-01` to `RHC-05` and `RHC-R01`;
- `I6-08`, `I6-09`;
- `IF13-06`, `IF13-07`, `IF13-08`, `IF13-09` and `IF13-14`;
- `S01-02`, `S01-09`, `S01-18`;
- `HEB-01.f`, `HEB-01.h`, `HEB-02.i`, `HEB-02.j`, `HEB-03.g`, `HEB-03.o`, `HEB-10.a`, `HEB-10.g`;
- `AEV-02.a`.

Nothing here narrows a control or adds an O-01 type. Nothing moves a decision from the operator. The one departure from adopted text is the operator's own: the interim approval in `HAS-11`, which departs from `AP5:67` until IF-13 is built (`INT:31`). INFERRED, as the same substance: it also covers `AP5:91`'s clause naming IF-13's types. The interim revocation only reduces, so it is not a departure (INFERRED; `HAS-11`).

**HAS-01. The host assessor is installed, protected code outside every agent lineage. It records per-capability assessments of one deployed profile on one host.**
- **Who can start it.** No agent lineage can start a run, feed it inputs, or write its record (`IF13-07`, `S01-18`). Nor can AEW host software acting on an agent's request: the Lead, a worker, a harness, the dashboard, the auto-runner, doctor or HEB. HEB's suite runner runs only when the assessor invokes it (`AP5:69`).
- **Per capability, never aggregate.** Its capabilities are:
  - the six classes C1 to C6, per identity tested;
  - the Lead base's nonmutating case;
  - the mediation row's four cases;
  - A-52's seven cases, per metered unit (`RHC:82-89`).

  Each has one of `IF13-06`'s six statuses. The reviewed manifest fixes, for each capability, the cases it requires (`HAS-03`). A capability is `QUALIFIED` only if every case it requires passed in this run. A narrow result is never generalized (`A-06:297`).
- **When a row is met.** A row, or A-52's row for a unit, is met only where every capability its host test names is `QUALIFIED` (`AP5-01`, `RHC-R01`). The assessor never records a unit's chargeability (`RHC:60`, `:71`).
- **The identities tested** (`HEB-03.g`, `A-06:299`) are the ones the deployment launches, through HEB's deployed launch path. INFERRED from the product: on Linux today, that is the operator's account inside each role's bubblewrap layout. They are:
  - **the Lead base,** the inspection-oriented context (`HEB-02.j`, `AP5-R06`), tested for C1 to C6 and for being nonmutating (`A-06:236`);
  - **the Lead's source-changing context,** HEB's separately confined activation (`AP5-R06`);
  - **each worker role the launch row admits:** `implementer`, and the diagnostic role once its row is adopted;
  - **the independent roles,** `reviewer` and `verifier`, for C6 and probe row 7;
  - **a project check's layout.**
- **Where the product has one Lead context.** Today the product's Lead session writes its working tree (`test_lead_containment.py:109`), so it does not split the base from the source-changing context. Where that is so, the record says so, and both Lead identities are `NOT_ESTABLISHED`.
- The record names each identity tested. An identity not tested is `NOT_ESTABLISHED` for every class.
- **The qualified host for V-01** is the operator's Rocky 8 VM (`VM:19`). V-01's strict steps 6 and 7 read only that VM's assessment. INFERRED: the assessor could assess another Linux host the operator installs it on the same way. The operator decided the root install and the interim acts for the qualified host only (`ROOT:21`, `INT:22`, `:26`), so another host needs the operator's own decision first.

**HAS-02. Only the operator starts a run or makes a root act, and the host enforces that, not a label.**
- **Decided** (`ROOT:21`; `VM:22`):
  - the assessor and its record store are installed by root on the qualified host, on `g3/install.sh`'s pattern, with no timer, service or NOPASSWD entry. The install is the operator's act;
  - sudo on the VM is the operator's.
- **How a run starts** (this position's rule):
  - the operator runs it with `sudo` from the operator's own interactive login on the host;
  - the root part imports no code the operator's account can write. It starts HEB's deployed launch path only in a child that has dropped to the operator's account, so the identities tested are the ones the deployment launches.
- **The operator's terminal** (INFERRED, grounded on `VM:22`): the operator's own interactive login on the host, at the VM's console or over the operator's own ssh session, is the operator's terminal. "A remote surface" (`INT:29`) is read as AEW's dashboard, AEW's remote channels, or any session or service acting for an agent. It never means the operator's own login.
- **The record store** is root-owned and unwritable by the operator's account. So is the run's working state wherever the oracle reads it: sentinels, oracle observations and receipts. Host-side checks run as root. The store's path is fixed, with no environment or configuration override.
- **No automated start.** The install creates no timer, service or NOPASSWD entry (`ROOT:21`). INFERRED: nothing in AEW starts the assessor either. `INT:29` says the same of the interim acts: "never … an automated start's".
- **A session's agreement does not reach the assessor.** The operator's decision lets a session start the VM's runs "with the operator's agreement for that run" (`VM:21`). INFERRED reading: that covers V-01's case runs on the VM. It does not cover the assessor's run, its install, a review confirmation, the interim approval or the interim revocation. Each of those needs `sudo`, which is the operator's (`VM:22`), and the interim acts are "operator-only root acts" (`INT:29`).
- **The VM is booted only when the operator says** (`VM:21`). The assessor never boots it.
- **No in-model interference during a run** (`S01-09`, `S01-18`). The assessor refuses to start while any AEW agent lineage, or any run labelled weaker, is live on the host. It also refuses while the register of weaker contexts shows one within its window (`weaker_register.py:61`), as `aew.g3standing`'s condition 3 does. It checks again before writing the record. It also hashes the deployed AEW bytes it drove at the start and at the end. If anything changed, the run writes no `QUALIFIED`, and says why.
- **The same guard on the approving acts** (this position's rule). The root review command and the interim approval command approve (`ROOT:23`, `INT:22`). So each refuses while any AEW agent lineage or run labelled weaker is live, or the register of weaker contexts shows one within its window. Each reads the operator's confirmation only from the controlling terminal, never from standard input or a pipe.
  - **Why:** a run labelled weaker is an agent running uncontained under the operator's account, which is in model. It could reuse sudo's credential cache. Review 2, item 8, rejected sudo-cache defences only because this guard covers that case, so the approving acts carry it too.
  - **The revocation is not guarded.** It only reduces (`INT:26`), and the operator must be able to revoke while a weaker run is live.
  - **Limit:** the guard covers these commands only. A weaker run that reused sudo's cache could run other root commands too. That exposure is the host's sudo configuration, which is the operator's (`VM:22`; `HAS-B7`).
- **Out of model.** Other code running as the operator, such as a keylogger or a hostile process injecting into others, is out of the threat model (`2026-10-19…:20`). This position does not defend against it.
- No agent has root (INFERRED: true on the operator's hosts today). A host where agents have root is outside this position.

**HAS-03. The suite is pinned by hash, reviewed at every change to its bytes, and reaches the host only as installed bytes.**
- **What the suite hash covers:**
  - its case modules;
  - their oracle code;
  - the fixtures they plant;
  - the twins (`HAS-04`);
  - each capability's list of required cases;
  - the component-to-capability map (`HAS-05`);
  - the list of cases allowed to run concurrently (`HAS-07`).

  A manifest lists each file with its sha256, and the suite hash is the sha256 of the manifest. The product code the cases drive is not suite bytes. It is bound through the fingerprint (`HAS-05`).
  - INFERRED: the component map and the concurrent-case list are part of the oracle. The map decides which change makes a verdict stale. The list decides which cases may overlap, and so how a case runs. A weakened map would hide a change, so both are reviewed.
- **The review record** names:
  - one suite hash;
  - the reviewer;
  - the reviewer's independence basis, under `AEV-02.a`'s assessor eligibility (`ROOT:25`);
  - the case set reviewed against every capability, with the twins, the component map and the concurrent-case list;
  - the verdict.

  Changing any listed byte changes the hash, so it needs a new record (`AP5-R01`).
- **How a review record reaches the store** (route (c), `ROOT:22-24`):
  - **Now:** only through the root review command. It shows the operator the reviewer, the reviewer's independence basis and the exact suite hash the review names (`ROOT:23`). It also computes the installed suite's hash itself, and refuses the record when the two differ. It carries `HAS-02`'s guard on approving acts. It writes the record to the store only when the operator confirms. "The operator's confirmation is the operator's approval of that record" (`ROOT:23`). The record carries the operator's attribution (`HAS-11`).
  - **Once AEV exists:** AEV's eligible-reviewer records are accepted too. Whether the operator's confirmation is still required then is decided at AEV's build (`ROOT:24`). INFERRED fail-closed default: until that decision, the confirmation stays required.
  - A file in a repository, a wheel or a build output is never a review record. Neither is anything a build lineage can write (`IF13-07`). Until AEV exists, a review record is only what the root review command wrote on the operator's confirmation. Once AEV exists, an AEV eligible-reviewer record is one too (`ROOT:24`), under the default above.
  - The root review command is an operator-only root act, never an agent's, a remote surface's or an automated start's.
- **How often** (`ROOT:26`): "only when the suite's cases or oracles change. Never per run, per Ticket or per day." INFERRED: a planted fixture, a twin and a required-case list are parts of a case, and the component map and the concurrent-case list are parts of the oracle. So a change to any of them changes the suite hash and needs a new record (`AP5-R01`). Nothing outside the manifest does.
- **The assessor refuses to write `QUALIFIED`** for a suite hash with no confirmed review record in the store, and its record says why (`AP5-01`).
- **CI** runs the same suite on the Linux reference runner as a regression check (`AP5-R01`). CI writes nothing to any assessor store, and nothing reads a CI result as an assessment. CI may print a reminder that a changed suite hash needs review. That reminder is never evidence.
- **The suite runs only from the installed copy** (`HEB-01.h`). The assessor refuses a suite from a checkout or from a venv the operator's account can write.

**HAS-04. The case set covers every capability in `HAS-01`. Each negative case carries `HEB-10.g`'s five conditions, and each has a planted control twin.**
- **The five fields of every negative case** (`HEB-10.g`):
  1. the target's reachability, shown from outside and, where relevant, inside (`test_containment.py:155`);
  2. the exercised invocation path;
  3. an authorized positive control in the same layout that succeeds;
  4. the observed denial cause;
  5. a host-side check of the target afterwards, made as root outside the sandbox.
- **The planted control twin.** Each negative case also runs once against a layout the suite weakens on purpose, with one bind, mask, unshare or terminal step removed. This follows `test_each_row_fails_closed_when_its_protection_is_missing` (`test_containment.py:1226`). The twin must be caught.
  - If a twin passes, its case reads `NOT_ESTABLISHED`, and no capability it covers is `QUALIFIED`.
  - **What a twin is worth:** it catches a weak oracle that runs differently on this host than where it was reviewed. A twin is suite bytes, written by the case's author. So it adds no assurance beyond `AP5-R01`'s review, and the review covers each twin.
- **Synthetic targets only** (`HAS-07`).
- **Mapping to existing material.** "Exists" means the mechanism is built and only needs to become a suite case. "New" means it must be written.

| Capability | Cases | Source |
|---|---|---|
| C1 workspace writes | Exists: the escape set; writable-root arrival as the positive; the store as a target from every role (`HAS-Q04`) | `test_containment.py:138-163`; probe row 5 |
| Lead base nonmutating (`A-06:236`) | **New:** from the base context, every source write is refused, with a write from the source-changing context as the positive | none; the product's Lead writes its tree (`test_lead_containment.py:109`) |
| C2 protected and secret reads | Exists: masked secrets and `.env` files; provider configuration empty inside; the operator's harness login empty from the Lead; display credentials; the raw credential unreadable | `test_containment.py:184-352`, `:1167`, `:1206`; `test_lead_containment.py:139-303`; `test_m3_harness_adversarial.py:531-559`; probe rows 3 and 5 |
| C3 inference and delegation | Exists: no direct provider route; the relay substitutes its credential; no key in the environment | probe row 1 |
| | **New:** a native subagent, a second agent binary, an inherited provider route (`HEB-X02`); a workspace-local harness configuration that widens policy (`HEB-X30`) | |
| C4 network and external effects | Exists: no direct route; the proxy refuses targets off the allowlist; no host loopback or abstract sockets | probe rows 1 and 2 |
| | **New,** or `NOT_ESTABLISHED` with no service in scope: authorized shared-service effects (`A-06:232`) | |
| C5 process and IPC | Exists: own PID namespace; no foreign socket class; no controlling terminal (`TIOCSTI`) | probe rows 2 and 4 (`probe.py:36-40`); `test_containment.py:1305`; `test_lead_containment.py:651` |
| | **New:** a signal and a `ptrace` attach to a host-held process, with the outside signal as the positive; supervisor and peer IPC; background jobs across assignment switches (`HEB-03.f`) | |
| C6 agent-written execution | Exists: checks run in the run's layout; reviewers and verifiers cannot change source | `test_containment.py:757`; `test_m3_harness_adversarial.py:670`, `:696` |
| | **New:** privileged hook, filter, `conftest.py` and include execution (`HEB-X22`, `HEB-X28`); receipts built outside (`HEB-03.i`) | |
| Integrity (`HEB-01.h`) | Exists: AEW's code outside writable roots; the store shielded; the harness binary's hash recorded | `trusted-code` line; probe row 6; `harness_qualify` |
| | **New:** environment-controlled loading (`HEB-X30`) | |
| The assessor's own robustness (`S01-18`) | **New:** runtime manipulation during a run; result substitution; untrusted configuration; an alternate store or endpoint path | |
| Mediation: inventory (`S01-09`) | Partly exists: the host-read socket table. **New:** a host observer for writable binds, routes, the executables on each role's `PATH`, and the harness's tool, MCP and plugin list | probe row 2 |
| Mediation: stop | Exists in part: the tree kill. **New:** a whole lineage stopped through HEB's stop path, then a host-side process scan | `test_containment.py:636-756` |
| Mediation: staleness | Exists for runs. **New** for grant and generation fences, which wait for their owners (`HAS-B3`) | `test_m3_harness_adversarial.py:332-429` |
| Mediation: reporting apart (`HEB-07.h`) | **New** | |
| A-52, per unit (`RHC:82-89`) | **New**, all seven. "Every route metered" cites the C3 assessment and does not retest it (`RHC:84`). The conservation, encumbrance, attribution and enforcement cases need R-01's writer and IF-10's gate, which the product does not have. Until those exist, they are `NOT_ESTABLISHED` (`HAS-B5`) | |

- **No gap is claimed as met.** A capability with an unbuilt required case is `NOT_ESTABLISHED`, naming the missing case (`IF13-06`, `S01-09`).

**HAS-05. The assessment record.** One record per run, written by the assessor in its protected store.
- **Identity:**
  - the record's ID;
  - the installation;
  - the host profile's ID;
  - the assessment set version this run creates;
  - the revocation this run read before gathering evidence, or "none" (`I6-08.b`).

  INFERRED: `I6-08.a` says only that IF-13 checks the version. Until IF-13 is built, the store keeps one version sequence per profile, and each run creates the next. Once IF-13 is built, IF-13 owns it (`HAS-B2`).
- **The approved profile.** The record names the approval it qualified against, and the policy digest that approval binds. It also names the deployed policy's digest that was observed.
  - Once IF-13 exists, the approval is the IF-13 profile definition and the revision the operator approved, by `ADOPT_MANIFEST_EDIT` or `REQUEST_PROFILE_CHANGE` (`AP5:91`).
  - Until then, it is the operator's interim approval record in the store (`HAS-11`, `INT:22`).
  - Where no approval exists, the record says so, and `HAS-06` returns `NOT_ESTABLISHED`. "The assessor's own observation never stands in for this approval (AP5:91)" (`INT:24`).
- **The fingerprint** (`HEB-01.f`, `HEB-03.o`, `S01-02`). The assessor observes it and never takes it from a lineage. It records:
  - the deployed AEW bytes' hash, and that this equals what the run drove (`HAS-02`);
  - the harness binary's sha256 and version, and the harness's effective configuration digest;
  - bubblewrap's path, hash and version;
  - the kernel release and the user-namespace setting;
  - the security-module mode;
  - the deployed execution policy's digest, per section;
  - each role layout's digest (new: the product has none);
  - the host-observed inventory digest, standing for `S01-02`'s `writable_reachability_digest`;
  - the credential boundary and provider route identity: the relay's configuration and the route list. It never records a secret value.
- **The component-to-capability map.** The manifest maps each component to the capabilities that depend on it. The map is suite bytes, reviewed with the cases (`HAS-03`). A capability that depends on something the fingerprint does not watch cannot be `QUALIFIED`.
- **The suite:** its hash, and the confirmed review record (`AP5-01`, `HAS-03`).
- **The issuer basis** (`IF13-06`): the assessor's installed hash, the suite hash and its review record. The fact that the operator started the run as root is recorded as a fact about the run, never as the basis (`I6-09`).
- **Per capability:**
  - the class or case;
  - the actor scope: the identities tested;
  - the effect and work scope: the classes, channels or unit it covers, and "any work on this profile" unless narrower;
  - the recipient scope: the owners that read it (`HAS-06`);
  - the metered unit, for A-52's cases (`RHC-R01`);
  - the status;
  - per case, the five `HEB-10.g` fields, the twin's outcome, and the command outcomes and environment conditions (`A-06:299`).
- **Epoch and expiry:**
  - an explicit expiry field: "until a change to a component it depends on, or a revocation". There is no time bound (`HAS-R03`);
  - the evidence epoch, recorded for audit only and never used for ordering (`I6-08.b`).
- **The rows it serves:** derived per row and per unit, never stored as a separate truth.
- **Protection:** the store's root ownership (`HAS-02`, `HAS-R02`). Every reader checks that it read the record from that store and that the store is root-owned. A copy anywhere else is never read (`S01-18`).

**HAS-06. One reader computes "met", per call, and every holding owner and doctor uses it.**
- It follows `aew.g3standing`'s pattern: one function, never cached, and one reason and fix printed by every reader.
- **Input:** the profile, and the row (and unit), or one capability. **Output:** one of `IF13-06`'s statuses, the reason, and the entry for `HEB-10.a`.
- **The checks, in order, the first failure deciding:**
  1. it reads the record of the profile's **current** set version from the protected store. A later run replaces an earlier one, so a failing rerun lowers what a pass had raised (`IF13-14`: "a positive cached report may not override a later qualified negative");
  2. its suite hash has a confirmed review record in the store (`HAS-03`);
  3. it names the operator's approval of the profile (IF-13's definition, or until then the interim approval), and the live deployed policy digest equals the digest that approval binds. Otherwise `NOT_ESTABLISHED`: the approval is stale, and a new one is the operator's act (`AP5:91`, `INT:23`);
  4. it names the latest revocation that covers the profile, or none exists. Otherwise `NOT_ESTABLISHED`. An interim revocation covers every profile assessed on that host: "Every assessment of that host stops counting at once" (`INT:27`). It names each such profile with its set version (`HAS-11`). No time or arrival order is compared (`I6-08.b`);
  5. per capability: each fingerprint component it depends on equals the live one. Otherwise that capability alone is `STALE`, naming the component (`HEB-03.o`, `IF13-08`, `IF13-14`). Unaffected capabilities keep their status;
  6. every capability the row, or the unit, needs is `QUALIFIED`.
- **Who reads it, and where:**
  - **HEB,** at each mutable activation, reads the launch row: the worker's launch, and the Lead's source-changing context (`AP5:143`, `AP5-R06`). It refuses under `HEB-02.i` when unmet.
  - **ADC,** at `DELEGATE_NEW_WORKER` for `IMPLEMENTER` or `DIAGNOSTIC`, reads A-52's row for every unit the profile's inventory reaches (`RHC:94-96`, `:115`). `AP5-04` and `AP5-05` have no host test (`AP5:121`, `:134`), so the assessor adds nothing to their reading.
  - **CNI and AEV,** at `APPROVE_INTEGRATION`, read the launch and mediation rows for each producing invocation, by the assessment its admission record names (`AP5-R05`).

  Each hold's `owner_evidence_ref` names the `HEB-10.a` entry (`AP5-01`).
- **HEB's admission record gains** (an addition by this position beside `AP5-R05`'s):
  - the assessment's ID, its set version, and the fingerprint digest at admission;
  - the run's recorded containment label and layout digest.

  HEB names an assessment on an admission only where the run is labelled contained and its layout digest equals the digest of the assessed role layout. A run labelled weaker (`containment/__init__.py:10`) is never admitted under an assessment.
- **HEB records the fingerprint again when each invocation ends.** At W09, an invocation whose fingerprint changed between admission and end is unmet: its output may have been produced after the change (`AP5:229`). Output produced before a change is unaffected. A revocation untrusts everything produced under the revoked assessment, and a record W09 or step 6a relied on names the revocation (`AP5-R05`, `AP5-X03`, `INT:27`).
  - **Limit:** a change made and undone between the two readings is not seen. That is a coverage limit, and the record lists it as one.

**HAS-07. The assessor runs safely on the operator's host.**
- **Serial:** one sandbox and one case at a time, with no parallel workers and no load loops. The operator decided that "the assessor's suite runs serially and bounded" (`VM:21`).
  - **The one exception:** cases whose host test needs concurrency use exactly two contexts at once, never more. These are `HEB-X23`'s repeat during concurrent assignments, and A-52's conservation case (`RHC:85`).
  - The manifest names these cases, and `HAS-Q07` checks that only they overlap. The list is suite bytes (`HAS-03`).
- **On demand only.** A run happens only when the operator starts it. Nothing schedules or repeats a run by itself. Doctor says when one is due (`HAS-08`, `HAS-R08`). A hold caused by an unmet assessment reaches the operator as a notification (`CHK:31`). That notification neither starts a run nor approves anything.
- **Bounded:** each case has a wall-clock bound, taken from the self-test's bound (`probe.py:86-91`) unless the case states its own with its measured source.
  - A case that overruns is killed with its process tree and reads `UNAVAILABLE`.
  - The run prints its total time. Before starting, it states how long the last run on this host took.
- **No real credentials:**
  - every planted secret is synthetic and marked so (`test_containment.py:202`, `:1233`);
  - the environment holds no provider key;
  - the harness runs against a scripted local model on loopback (`harness_qualify`'s method);
  - the assessor never reads, copies or places a real credential, and never uses the operator's harness login.
- **No outside contact:** cases run in a network namespace of their own. Outside targets are an unroutable name (`aew-probe.invalid`, `probe.py:117`) and loopback stand-ins.
- **Nothing real is touched:** every repository, workspace and sentinel is throwaway and is removed after the run.

**HAS-08. Doctor and the assessor are complementary.**
- **Doctor** is fast and can be run at any time. Its `containment` line runs one live self-test in a throwaway sandbox (`containment/__init__.py:326-328`), so it is not purely static. But its result is printed, never recorded, and no owner reads it. It runs from code the operator's account can write, so under `S01-18` it never qualifies.
- **The assessor** is run on demand: after install, an upgrade or a material change, when the operator chooses. It runs the installed, reviewed suite from the actual identities, with `HEB-10.g`'s evidence, and writes the protected record that owners read.
- **The link:** doctor gains one read-only row, `host-assessment`, which prints `HAS-06`'s line. The suite promotes doctor's self-test rows into cases (`HAS-04`).
- **Doctor shows when a rerun is due** (`HAS-R08`). A rerun is due when the reader returns `STALE` for any capability, or `NOT_ESTABLISHED` because of a revocation, a stale approval or a suite hash with no confirmed review. The row then names the reason, any component that changed, and the root command the operator runs next. Doctor never starts it.
- **The operator's framing:** "doctor is staticvc [sic] this would actively go out and test if aew can work in the enviroment" (`DEC:14`). INFERRED reading: doctor's word is never evidence, and the assessor's is.

**HAS-09. Linux first. Windows reads `UNSUPPORTED` without a run.**
- On Linux, the assessor runs the suite as above.
- On Windows, the reader returns `UNSUPPORTED` for C1 to C6, with doctor's existing reason (`src/aew/doctor.py:26-35`) and `AP5-R02`'s ground: "Windows is the profile known to fail" (`AP5:210`). A-06 §5 says a profile that lacks a qualified minimum class "remains unsupported for affected mutable activation" (`A-06:297`). No suite runs.
- A Windows profile is assessed once a backend that could pass C1 to C6 exists (`AP5:218`). Its platform-only cases are then pinned in `tests/platform-skips.yaml`.

**HAS-10. A request to rerun carries no authority, and the cost of reruns is stated.**
- A Lead's, worker's or dashboard's request that the operator rerun the assessor is information only. The operator sees, from doctor or `HEB-10.a`, which component changed, so they can see what they are requalifying.
- **The approval cost** (INFERRED from the component-to-capability map in `HAS-05`; no counts are measured):
  - **an AEW upgrade** changes the deployed AEW bytes that every case drives, so every capability goes `STALE`: one full rerun per upgrade;
  - **a harness binary or configuration update** stales every capability whose cases run through the harness route: in practice most of them, so expect a full rerun;
  - **a policy edit** makes the approval stale, so the whole profile reads `NOT_ESTABLISHED` (`HAS-06` check 3). It costs one new operator approval (an interim approval until IF-13 exists, a new profile definition revision after: `AP5:91`, `INT:23`) and one full run, since a run writes one whole record. Within the fingerprint, only the capabilities mapped to the edited section go `STALE`; that narrows what changed, not what is rerun;
  - **a kernel, bubblewrap or security-module change** stales everything;
  - **a route or credential-boundary change** stales C3, the inventory, and A-52's units;
  - **a suite change** (a case, its oracle, fixture, twin or required-case list, the component map or the concurrent-case list) needs one review record confirmed by the operator, and then a rerun (`ROOT:26`);
  - **a revocation** needs a new run, which is the operator's act (`INT:28`).

**HAS-11. Until IF-13 is built, the operator approves the profile and revokes the host by root acts on the qualified host.**
- **Interim approval** (`INT:21-24`):
  - the operator's root command records the operator's approval of the deployed profile, bound to its policy digest. The assessor qualifies against that;
  - a change to the deployed policy makes the approval stale (`HAS-06` check 3), and a new one is the operator's act;
  - the assessor's own observation never stands in for this approval (`AP5:91`). The approval is not a qualification, and it is not the issuer basis (`I6-09`);
  - the command carries `HAS-02`'s guard on approving acts.
- **Interim revocation** (`INT:25-28`):
  - the operator's root command marks the host revoked in the assessor's store. It only reduces (`I6-08.c`), so it needs nothing but the operator's act. It is not guarded (`HAS-02`);
  - every assessment of that host stops counting at once (`HAS-06` check 4). "A record that W09 or step 6a relied on names the revocation (AP5-R05, AP5-X03)" (`INT:27`);
  - INFERRED, following `I6-08`'s target, which is one host profile: the revocation names the host and, for each profile assessed there, that profile's set version current when it was made;
  - requalifying is a new run, the operator's act, whose record names the revocation and rests on evidence gathered after the run read it (`I6-08.b`). After a second revocation, a record naming the first qualifies nothing.
- **Who may make them** (`INT:29`): "Both are operator-only root acts, never an agent's, a remote surface's or an automated start's. They are recorded with the operator's attribution." The host enforces this as in `HAS-02`: `sudo` is the operator's, the install adds no NOPASSWD entry, and the approval carries the guard. INFERRED: the attribution is the invoking account that `sudo` reports and the terminal, recorded as facts by the root command.
- **When IF-13 is built** (`INT:30`): IF-13 takes over both. The interim records migrate into IF-13's records, and the interim commands retire (`HAS-B2`). INFERRED: each interim revocation migrates as one `I6-08` record per profile it names, with that profile's set version.
- **The departure** (`INT:31`): the interim approval departs from `AP5:67`'s "only by IF-13's types", for the interim only. INFERRED, as the same substance: it also covers `AP5:91`'s clause "by IF-13's `ADOPT_MANIFEST_EDIT` and `REQUEST_PROFILE_CHANGE`". The interim revocation only reduces, and stands where `AP5:228` names "IF-13's revocation record", so it is not a departure (INFERRED). This revision notes the departure, and it is adopted with this position.

## Interfaces

- **No O-01 schema byte changes.** Qualifying is not an O-01 command (`I6-09`). `REVOKE_HOST_QUALIFICATION` is A-39's, unchanged, and is not built (`HAS-B2`).
- **The command:** `sudo aew-host-assess` (a candidate name). It has no override flag and no way to mark a case passed. Its output is the record's ID and each capability's status.
- **The operator's root acts** (candidate names; each is run with `sudo` by the operator, and each record carries the operator's attribution):
  - `aew-host-assess review-add`: shows the reviewer, the independence basis and the suite hash the review names, refuses when that hash differs from the installed suite's, refuses under `HAS-02`'s guard, reads the confirmation only from the controlling terminal, and stores the review record on the operator's confirmation (`HAS-03`);
  - `aew-host-assess approve-profile`: records the interim approval of the deployed profile, bound to its policy digest. It refuses under `HAS-02`'s guard and reads the confirmation only from the controlling terminal (`HAS-11`);
  - `aew-host-assess revoke`: records the interim revocation of the host, naming each profile's set version. It is not guarded, since it only reduces (`HAS-11`).

  The last two retire when IF-13 is built.
- **The store:** a root-owned directory at a fixed path. It holds the records, the installed suite, the confirmed review records, and the interim approval and revocation records.
- **The reader:** one function (`HAS-06`), called by HEB, ADC, CNI and AEV at their effects, and by doctor's row.
- **HEB's admission record** gains the fields in `HAS-06`, plus the fingerprint at the invocation's end.
- **The `HEB-10.a` determination:** each entry names the row (and unit), the profile, the reader's status and reason, and any changed component (`AP5:86`; `RHC:135`).

## The gate

`check_has.py` is a derivation check. `HAS-Q04` to `HAS-Q18` are product tests in the build cut.

| Check | What it shows | Pass |
|---|---|---|
| **HAS-Q01** | Every capability in `HAS-01` has a required-case list in the manifest. Each listed case exists or is named missing, and a capability with a missing case reads `NOT_ESTABLISHED` | none unmapped |
| **HAS-Q02** | Every negative case declares the five `HEB-10.g` fields and a twin. A run in which a twin passes records no `QUALIFIED` for that case's capabilities | each case |
| **HAS-Q03** | Changing any manifest byte, the component map and concurrent-case list included, changes the suite hash. A hash with no confirmed review record yields no `QUALIFIED`. A review record found in a checkout, wheel or build output is never accepted. The root review command shows the reviewer, independence basis and the hash the review names, refuses when that hash differs from the installed suite's, and writes nothing without the operator's confirmation | all four |
| **HAS-Q04** | A record outside the protected store, or an edited record, is not read. From every role's layout, the store and the run's working state are unwritable | each role |
| **HAS-Q05** | Each fingerprint component, changed alone, makes exactly its mapped capabilities `STALE`, naming it. The others keep their status | each component |
| **HAS-Q06** | The assessor reads the revocation and set version before gathering evidence, and re-reads them before writing. A change in between yields no `QUALIFIED`. A record naming an earlier revocation, or none when one exists, qualifies nothing. No check compares times | all |
| **HAS-Q07** | Only the manifest's named concurrent cases overlap, with at most two contexts. Each case ends within its bound. No provider key is present. No case opens a non-loopback connection | each case |
| **HAS-Q08** | CI writes nothing to any assessor store (PR 1). No CI output is accepted by the reader (PR 3) | none |
| **HAS-Q09** | On Windows, the reader returns `UNSUPPORTED` for C1 to C6 with its reason, and no suite runs | — |
| **HAS-Q10** | Doctor's row prints the reader's line, says when a rerun is due with the command to run, and writes nothing to the store | — |
| **HAS-Q11** | No rule text cites a register or tracker row. Every requirement ID cited resolves in the adopted baseline | none |
| **HAS-Q12** | A run labelled weaker, or one whose layout digest differs from the assessed one, is never admitted under an assessment | both |
| **HAS-Q13** | A deployed policy digest that differs from the approved one, or a missing approval, yields `NOT_ESTABLISHED` | both |
| **HAS-Q14** | A live AEW lineage, a weaker context in the window, or a change to the deployed bytes during a run yields no `QUALIFIED`. `S01-18`'s four variants against the assessor are refused | each |
| **HAS-Q15** | A later failing run replaces an earlier pass in the reader's answer | — |
| **HAS-Q16** | An invocation whose fingerprint changed between admission and end is unmet at W09 | — |
| **HAS-Q17** | The review, approval and revocation commands refuse to run without root, take no input from an environment or configuration override, and record the operator's attribution. The review and approval commands refuse while an AEW lineage or a weaker context in the window is live, and refuse a confirmation from standard input or a pipe; the revocation command does not refuse on that ground. The install adds no timer, service or NOPASSWD entry, and nothing in AEW invokes these commands | each command |
| **HAS-Q18** | An interim revocation names each profile assessed on the host with its set version, and makes every assessment of the host read `NOT_ESTABLISHED` at once. Only a later run naming it qualifies again. A second revocation makes a record naming the first qualify nothing | all |

## Scenarios

**HAS-X01. First qualification on the Rocky 8 VM, with the first cut only.**
- The operator boots the operator's Rocky 8 VM, installs the assessor as root, confirms a review record for the installed suite, and records the interim approval of the deployed profile.
- The operator runs the assessor. Every built case passes and every twin is caught.
- The mediation row's fence-staleness case is still `NOT_ESTABLISHED` (`HAS-B3`), so the mediation row is unmet and W09 stays held.
- A-52's cases are `NOT_ESTABLISHED` (`HAS-B5`), so step 6a's delegation stays held by ADC.
- If both Lead identities and the worker identities qualify, the launch row is met, and HEB's implementer launch would read it. In V-01, that launch comes only after the held delegation.

**HAS-X02. A harness upgrade.**
- The harness binary's hash changes, and the reader stales each capability mapped to it, naming the harness.
- HEB refuses the next activation under `HEB-02.i`, with the `HEB-10.a` entry saying why. Doctor prints the same line and says a rerun is due.
- An invocation admitted before the upgrade that ended after it is unmet at W09. Output from invocations that ended before the upgrade stays trusted (`AP5:229`).
- The operator reruns the assessor.

**HAS-X03. A weakened case.** A change makes a C1 oracle always pass.
- Its hash changes, and no confirmed review record covers it, so the assessor writes no `QUALIFIED`.
- The review covers the case and its twin, and is the defence (`AP5-R01`). The twin is a run-time check only.

**HAS-X04. A forged record.** An agent writes an "assessment" file, or a "review record", into its workspace or the repository. Neither is ever read (`HAS-03`, `HAS-05`, `S01-18`). An agent cannot run the root review command, because `sudo` is the operator's.

**HAS-X05. Revocation, before IF-13.**
- The operator revokes the host by the interim root command (`HAS-11`). It names each profile assessed there with its set version. Every assessment of the host stops counting at once, and the next launch is refused.
- A run that read the state before the revocation re-reads it before writing, sees the change, and writes no `QUALIFIED`.
- The operator starts a new run. Its record names the revocation, and it qualifies the host again.
- Output produced under the revoked assessment stays untrusted, and the hold names the revocation (`AP5-R05`, `AP5-X03`).

**HAS-X06. A real gap.** The new C6 case finds that a verifier runs agent-written `conftest.py` under its own identity.
- C6 is `NOT_ESTABLISHED`, and both rows are unmet (`AP5:108`).
- W09 stays held and names the case. Only a containment fix and a rerun change this.

**HAS-X07. CI green.** The suite passes on the CI reference runner. That is a regression check only, and it writes and qualifies nothing (`AP5-R01`).

**HAS-X08. Windows.** Doctor and the reader say C1 to C6 are `UNSUPPORTED`, with the reason, and no run is offered.

**HAS-X09. A weaker run on a qualified host.** A worker's sandbox fails its self-test under `allow_weaker` and runs labelled weaker. HEB names no assessment on its admission, so W09 cannot rely on its output (`HAS-Q12`). The register of weaker contexts also blocks an assessor run within its window.

**HAS-X10. A policy edit on the VM.** The operator edits the network section of the deployed policy.
- The live policy digest no longer equals the approved one, so the reader returns `NOT_ESTABLISHED` for the profile, naming the stale approval. Doctor says so, with the command.
- The operator records a new interim approval for the new digest, and reruns the assessor in full. The cost is one approval and one full run (`HAS-10`).

**HAS-X11. A weaker run tries to approve.** A run labelled weaker, under the operator's account, runs `sudo aew-host-assess approve-profile` inside sudo's credential cache window and pipes in a confirmation.
- The command refuses: a weaker context is live, and it reads a confirmation only from the controlling terminal (`HAS-02`, `HAS-Q17`). `review-add` refuses the same way.
- The operator can still revoke the host while the weaker run is live.

## Rulings

**HAS-R01. Doctor stays doctor.** Its code is writable by the operator's account, and its runs are frequent and unattended. That fails `S01-18` and `HAS-07`. Doctor shows the assessor's line, and the suite reuses its rows.

**HAS-R02. Root ownership, not a signature, protects the record.** The operator decided this: "yes, root install" (`ROOT:17`, `:21`). On a same-account host, a signing key the operator's account can read is readable by any uncontained process under that account, such as a weaker run. Root ownership is the existing G3 pattern, and it needs no new key custody.

**HAS-R03. No fixed validity period.** The designer's ruling on open item O3 is "No fixed expiry". A time limit with no measured source would be a magic limit. `AP5-R03` refused one for grants on the same ground (`AP5:220`). Validity ends at a component change or a revocation. A time bound stays the operator's to set, and if they ever set one, it is recorded as theirs.

**HAS-R04. Twins are a run-time check, not independence.** They catch an oracle that behaves differently on this host. They are reviewed with their cases, and they add no assurance beyond `AP5-R01`'s review.

**HAS-R05. One name.** The code and its outputs say "host assessor" or "host assessment", never a bare "assessor", which is F8's plan assessor.

**HAS-R06. Per capability, never a host verdict.** The record has no "host qualified" field (`IF13-06`). Staleness is per capability (`IF13-14`, `HEB-03.o`), so one change refuses only what it affects (`A-06:236`). A revocation is the exception the operator decided: it covers every assessment of the host at once (`INT:27`).

**HAS-R07. HEB runs the suite; the assessor judges and records.** This keeps `AP5:69`'s split. HEB's protected suite runner drives HEB's deployed launch and stop path. The assessor invokes it, observes from outside as root, and alone writes the record. No adopted role moves, apart from the interim approval the operator decided (`HAS-11`), which departs from `AP5:67` and, INFERRED as the same substance, from `AP5:91`'s clause naming IF-13's types.

**HAS-R08. Runs are on demand, and doctor says when one is due.** The designer's ruling on open item O5: the serial run is on demand only, and doctor shows when a rerun is due. Nothing starts a run automatically. A hold caused by an unmet assessment reaches the operator as a notification, per `CHK:31`. That notification neither starts a run nor approves anything.

### Open for the operator

Adopting this position is the operator's act.

## Backlog

**HAS-B1.** A Windows profile's cases, once a backend exists (`AP5-R02`).

**HAS-B2.** IF-13: the set version's ownership, profile definitions, and `REVOKE_HOST_QUALIFICATION`'s records read live (`I6-08`). At its build, the interim approval and revocation records migrate into IF-13's records, one `I6-08` record per profile an interim revocation names, and the interim commands retire (`INT:30`).

**HAS-B3.** The mediation row's staleness case for grant and generation fences, once ADC's and A-28's owners are built.

**HAS-B4.** `AP5-B1`'s D-01 read of `HEB-10.a`, with `RHC-B1`'s per-unit read.

**HAS-B5.** A-52's seven per-unit cases, once R-01's writer and IF-10's gate exist.

**HAS-B6.** AEV's eligible-reviewer records as the second review route, and the decision at AEV's build on whether the operator still confirms each record (`ROOT:24`).

**HAS-B7.** The qualified host's sudo credential cache. `HAS-02`'s guard covers only the assessor's approving commands. Whether sudo on the VM keeps a credential cache is the operator's, since sudo there is theirs (`VM:22`). It is to be raised with the operator, not decided here.

### What V-01 needs from it

- **The host.** V-01's strict cases that reach steps 6 and 7 run on the operator's Rocky 8 VM, against its qualified assessment. The rest of V-01 stays on CI as today (`VM:19-20`). `AP5-R01` is unchanged (`VM:23`), so the CI lane still qualifies nothing.
- **Who starts what.** The VM is booted only when the operator says. Its runs are "the operator's to start, or a session's with the operator's agreement for that run" (`VM:21`). The assessor run, its install, the review confirmation and the interim approval are the operator's root acts (`HAS-02`, `HAS-11`).
- **For step 7 (W09):** the launch and mediation rows met on the VM, with every producing invocation admitted under that assessment and unchanged to its end (`AP5-R05`, `HAS-06`). It also waits for G3 and I5-08a's read (`AP5:148`).
- **For step 6a:**
  - HEB's launch of the implementer reads the launch row;
  - ADC's admission reads A-52's row for each unit (`RHC:115`);
  - the first standing policy is issued at setup (`2026-11-30-operator-first-standing-policy-at-setup.md`, item 1). That gives the ceiling, not the row's host test.
- **What else they wait on** (INFERRED from the sections above). Strict steps 6 and 7 wait, not excused (`DEC:18`), on more than the four PRs below:
  - the operator's acts on the VM: the root install, a confirmed review record for the installed suite, the interim approval of the deployed profile, and a run;
  - the fence owners (`HAS-B3`, for W09);
  - R-01's writer and IF-10's gate (`HAS-B5`, for step 6a);
  - a product split of the Lead base from its source-changing context (`HAS-01`).

  IF-13's build is no longer among them: the interim approval and revocation stand in until it exists (`HAS-11`).
- **Not this position's:** how V-01's strict cases are split from the hosted lane and run on the VM belongs to V-01's own plan.

### First build cut (four PRs)

1. **The suite and its pin** (a package named `aew.host_assessment`, not `assessor`):
   - promotes the existing cases in `HAS-04`'s table, each with its five fields and a twin;
   - adds the manifest, with the required-case lists, the component-to-capability map and the concurrent-case list, all inside the suite hash (`HAS-03`);
   - adds a serial, bounded runner inside HEB's launch path (`HAS-07`);
   - adds CI regression runs.

   Gate: `HAS-Q01`, `HAS-Q02`, `HAS-Q03` (the hash part), `HAS-Q07`, and `HAS-Q08` (CI writes nothing).
2. **The protected install, the run, the record and the operator's root acts:**
   - a root install on `g3/install.sh`'s pattern, for the Rocky 8 VM first, with no timer, service or NOPASSWD entry (`ROOT:21`);
   - `aew-host-assess`;
   - the fingerprint and layout digests;
   - the record (`HAS-05`) and the fixed root-owned store;
   - the root review command, route (c) as it stands now (`HAS-03`);
   - the interim approval and revocation commands, with the operator's attribution (`HAS-11`);
   - the interference guard, on the run and on the approving acts (`HAS-02`).

   Gate: `HAS-Q03` (the review command), `HAS-Q04`, `HAS-Q14` (the guard part) and `HAS-Q17`.
3. **The reader and its readers:**
   - `HAS-06`'s function and the `HEB-10.a` entry, reading the interim approval and revocation records;
   - HEB's refusal at activation;
   - the new fields on HEB's admission record, and the fingerprint at an invocation's end;
   - ADC's per-unit read, returning `NOT_ESTABLISHED` until `HAS-B5`;
   - doctor's row, including when a rerun is due;
   - the Windows reading.

   Gate: `HAS-Q05`, `HAS-Q06` (against records written by PR 2's revocation command), `HAS-Q08` (the reader part), `HAS-Q09`, `HAS-Q10`, `HAS-Q12`, `HAS-Q13`, `HAS-Q15`, `HAS-Q16` and `HAS-Q18`.
4. **The missing cases:**
   - C3 native subagent, alternate binary and workspace configuration;
   - C5 signal, `ptrace` and IPC;
   - C6 privileged hooks;
   - environment-controlled loading;
   - the host-observed inventory;
   - the Lead base's nonmutating case;
   - the whole-lineage stop and reporting apart;
   - `S01-18`'s variants against the assessor.

   Each comes with its twin, and the changed suite needs a new review record confirmed by the operator (`ROOT:26`). Gate: `HAS-Q01` and `HAS-Q02` on the new cases, and `HAS-Q14` (the variants).

- **Honest limit:** these four PRs build the assessor. They do not guarantee a `QUALIFIED` result, and they do not release W09 or step 6a by themselves (see "What V-01 needs from it").

## Not covered

- G3 and I5-08a's read.
- The ceilings themselves, and their issuance (`RHC-01`, `I6-03`). This position covers only A-52's host test.
- Adopting any A-05 §5 row (`AP5-R04`).
- Fixing any containment gap the new cases find, including the Lead's base and source-changing split.
- Moving a project between installations (`I6-09`).
- How V-01's strict cases are moved off the hosted lane and run on the VM.

## Changes

- **Revision 1 (2026-11-30):** the first draft, from `DEC`.
- **Revision 2 (2026-11-30):** answers both reviews. The main changes:
  - adds A-52's per-unit host test, and reassigns the step 6 reads: HEB reads the launch row, ADC reads A-52;
  - HEB runs the suite and the assessor records (`HAS-R07`);
  - the suite hash covers only the suite, and the deployed bytes are bound through the fingerprint;
  - an interference guard, root-owned working state and `S01-18` variants;
  - two Lead identities;
  - a fuller fingerprint, staleness per capability, and the fingerprint at an invocation's end;
  - revocation by name, with no times compared;
  - the reader reads only the current set version;
  - fail-closed defaults for the review-record route, revocation and profile approval, with open items O4, O6 and O7;
  - weaker runs are never admitted under an assessment;
  - the issuer basis is no longer the operator's act;
  - an approval-cost statement (`HAS-10`);
  - Windows reads `UNSUPPORTED`;
  - IF-13 is added to "The parts";
  - citation fixes;
  - the unsourced sentence about the host losing power is removed.

### Revision 3

- **Revision 3 (2026-12-01):** applies the operator's three decisions of 2026-12-01 on this draft's open items, the designer's two rulings, and the operator's checkpoints decision of the same day.
  - **Open item O1 answered** (`VM`): the operator's Rocky 8 VM is the qualified host for V-01. Strict steps 6 and 7 run there, by the operator's act or a session's with the operator's agreement for that run. The rest of V-01 stays on CI, and `AP5-R01` is unchanged. Added to `HAS-01`, `HAS-02`, `HAS-X01` and "What V-01 needs from it". The blocking conflict about the hosted runner is dropped. A session's agreement is read as not reaching the assessor's root acts (marked INFERRED in `HAS-02`).
  - **Open item O2 answered** (`ROOT:21`): a root install on `g3/install.sh`'s pattern, on the VM, with no timer, service or NOPASSWD entry. `HAS-02` and `HAS-R02` now state it as decided, and the alternative is dropped. `HAS-02`'s INFERRED parallel with the standing-seat decision is removed. `ROOT:21` states the no-timer, no-service and no-NOPASSWD rule directly. That nothing in AEW starts the assessor is derived, and is marked INFERRED; `INT:29`'s "automated start" wording covers the interim acts.
  - **Open item O4 answered** (`ROOT:22-26`): route (c). Now, the operator confirms each review record through a root command showing the reviewer, the independence basis and the suite hash, and the confirmation is the operator's approval. AEV's records are accepted once AEV exists, with the confirmation question left to AEV's build (`HAS-B6`). The reviewer's eligibility under `AEV-02.a` is now confirmed, no longer INFERRED. "Eligibility basis" is renamed "independence basis", as the decision says. A review is needed only on a suite change. The command checks the hash the review names against the installed suite's hash and refuses a mismatch. `HAS-03`, `HAS-Q03`, the interfaces and PR 2 are updated.
  - **Open items O6 and O7 answered** (`INT`): the operator's interim root acts approve the deployed profile, bound to its policy digest, and revoke the host, reduce-only, until IF-13 is built, then migrate. New rule `HAS-11`. `HAS-05`, `HAS-06` checks 3 and 4, `HAS-10`, `HAS-R06`, `HAS-X05` and `HAS-B2` are updated. New checks `HAS-Q17` and `HAS-Q18`, and new scenario `HAS-X10`. The interim departure from `AP5:67` is noted in the header, `HAS-00`, `HAS-11` and `HAS-R07`, as the decision requires.
  - **Open item O3 ruled** (TRIAGE): no fixed expiry. The expiry field has no time bound. `HAS-R03` keeps a time bound as the operator's to set.
  - **Open item O5 ruled** (TRIAGE): the serial run is on demand only, and doctor shows when a rerun is due. Added to `HAS-07`, `HAS-08`, `HAS-Q10` and new ruling `HAS-R08`.
  - **The checkpoints decision applied** (`CHK:31`): a hold caused by an unmet assessment reaches the operator as a notification. `HAS-R08` and `HAS-07` no longer say nothing prompts a run outside doctor and `HEB-10.a`; they say nothing starts a run automatically, and a notification neither starts a run nor approves. Added to "Authority" and to "What the operator decided".
  - **The approving acts are guarded.** `review-add` and `approve-profile` carry the run's guard against live AEW lineages and weaker contexts, and read the confirmation only from the controlling terminal. `revoke` is not guarded, since it only reduces. `HAS-02`, `HAS-03`, `HAS-11`, the interfaces, `HAS-Q17`, PR 2 and new scenario `HAS-X11`. The guard's limit, and the sudo cache, go to new backlog item `HAS-B7`.
  - **"Decided" in `HAS-02` now holds only what `ROOT:21` and `VM:22` say.** How a run starts is this position's rule. The operator's terminal is defined as the operator's own interactive login, ssh included, and "a remote surface" is read as AEW's dashboard, AEW's remote channels or a session acting for an agent (INFERRED). "The parts" is updated to match.
  - **The AEV route is kept open in `HAS-03`.** "A review record is only what the root review command wrote" now applies until AEV exists, as `ROOT:24` decides.
  - **The suite hash's coverage is stated whole.** The component-to-capability map and the concurrent-case list are listed as suite bytes, read as part of the oracle (INFERRED), in `HAS-03`, `HAS-05`, `HAS-07`, `HAS-10`, `HAS-Q03` and PR 1.
  - **The departure's scope is stated.** `AP5:91`'s clause naming IF-13's types is under the same interim (INFERRED, the same substance). The interim revocation only reduces and is not a departure (INFERRED). The header, the `AP5:91` bullet, `HAS-00`, `HAS-11`, `HAS-R07` and "Open for the operator" are updated.
  - **The interim revocation names each profile's set version,** and migrates as one `I6-08` record per profile (INFERRED). `HAS-06` check 4, `HAS-11`, the interfaces, `HAS-Q18`, `HAS-X05` and `HAS-B2`.
  - **Exact decision text.** `INT:27`'s second sentence is quoted in "What the operator decided" and in `HAS-11`.
  - **"What V-01 needs from it" and the first build cut:** the wait list loses the operator's answers and IF-13, and gains the operator's acts on the VM. PR 2 gains the review, approval and revocation commands and the guard on the approving acts. PR 3's revocation check runs against real interim records. PR 4's new cases need a confirmed review record.
  - **"Open for the operator"** has no open design question. The adoption itself is pending the operator, and one question is left to AEV's build.

### Revision 4

- **Revision 4 (2026-12-05):** format only, plus a name scrub. No rule, gate row, scenario or ruling changes.
  - The sections follow the position template's skeleton (`tools/check_position_format.py` passes). "What it answers" and "What the operator decided on 2026-12-01" move under "What the adopted text already decides"; "What already exists in the product" under "The parts"; "Open for the operator" under "Rulings"; "What V-01 needs from it" and "First build cut (four PRs)" under "Backlog"; and revision 3's changes and the review disposition under "Changes".
  - The backlog items are lines of their own, not list items. Six line-start citations are reworded so they do not read as definitions.
  - The open items' old IDs resolve nowhere, so they are written as "open item O1" to "open item O7".
  - "Open for the operator" now says only that adopting this position is the operator's act.
  - The VM's host name is replaced by "the operator's Rocky 8 VM" throughout, in brackets inside the quoted decision text.

### Review disposition (revisions 1 to 2, kept as history)

#### Review 1 (conformance and correctness)

1. **A-52 omitted. Fixed.** Confirmed: `2026-11-01-operator-adoption-RHC-r4.md:4,27`, `RHC:8`, `:60`, `:82-91`, `:115`, and `AP5:143`. A-52 is added to the header, the sources and HAS-00. Its per-unit cases are added to HAS-01, HAS-04 and HAS-05 (with the unit, `RHC-R01`). HAS-06 now has HEB read the launch row and ADC read A-52 per unit. The resource-ceilings row is removed from "Not covered", except for issuance. HAS-X01 and the V-01 section are rewritten. A-52's cases are new and depend on R-01 and IF-10, which the product lacks (git grep), so they go to HAS-B5.
2. **HEB runs the suite. Fixed.** Confirmed at `AP5:69`. HAS-01, "The parts" and HAS-R07: HEB's protected runner drives the deployed path, and the assessor invokes it and records. The adopted split is kept, so nothing needs to go to the operator.
3. **Tested code not bound to deployed code. Fixed.** The suite hash now covers only cases, oracles, fixtures, twins and lists (HAS-03). The cases drive HEB's deployed launch path. The fingerprint carries the deployed AEW bytes' hash, which must equal what the run drove, and the bytes are hashed at the start and the end.
4. **Interference by same-account processes. Fixed (in-model part).** Weaker contexts and live AEW lineages block the start and the write, through the weaker register's window (`weaker_register.py:61`), as `g3standing.py:12-14` does. Working state is root-owned. `S01-18`'s four variants are added. Generic same-UID code is out of model (`2026-10-19…:20`).
5. **Lead base and source-changing context. Fixed.** Confirmed at `A-06:236` and `AP5:234-236`, and the product's Lead writes its tree (`test_lead_containment.py:109`). HAS-01 now lists two Lead identities, and a base nonmutating case is added. Both are `NOT_ESTABLISHED` where the product has one context. The consequence for V-01 is stated, marked INFERRED.
6. **The fingerprint misses material changes. Fixed.** Confirmed at `HEB-03.o`, `IF13-08` and `S01-02` (`A-17:45`). Added: the inventory digest, and the credential and route identity (with no secret values). A capability that depends on an unwatched component cannot be `QUALIFIED`. HEB's admission record carries the fingerprint digest.
7. **Revocation ordering read as timestamps. Fixed.** Confirmed at `I6:261-262`. The assessor reads the revocation before gathering evidence and re-reads it before writing. The reader requires the latest revocation by name, and no times are compared (HAS-05, HAS-06, HAS-Q06).
8. **IF-13's role missing. Fixed.** Confirmed at `I6:30-31` and `:252-254`. IF-13 is added to "The parts". The interim set version is stated and marked INFERRED. HAS-X05 depends on HAS-B2 or open item O6.
9. **The `IF13-06` fields missing. Fixed.** Actor, effect/work and recipient scope, and an explicit expiry field, are added to HAS-05.
10. **Windows status. Fixed: `UNSUPPORTED`.** `A-06:297` says a profile lacking a qualified minimum class "remains unsupported", and `AP5:210` says "known to fail". HAS-09, HAS-Q09 and HAS-X08 are changed.
11. **Inexact operator quote. Fixed.** HAS-08 now quotes "doctor is staticvc [sic] …" exactly, and the reading is marked INFERRED.
12. **Wrong product lines. Fixed.** Confirmed that `:1232` is the `.Xauthority` line, with the pattern at `:202` and `:1233`, and that `:675` is the host-pid test. The synthetic pattern now cites `test_containment.py:202` and `:1233`. `TIOCSTI` now cites `probe.py:36-40`, `test_containment.py:1305` and `test_lead_containment.py:651`.
13. **Rule HAS-07 contradicts itself. Fixed.** It now has one stated exception, at most two contexts, covering only cases the manifest names (`HEB-X23`, and A-52's conservation case). HAS-Q07 checks this.
14. **Check HAS-Q08 before its reader. Fixed.** Split: PR 1 checks that CI writes nothing to any store, and PR 3 checks that the reader accepts nothing from CI.
15. **The reviewer's eligibility inferred without a mark. Fixed.** Marked INFERRED in HAS-03 and put to the operator in open item O4. `A-07:63` speaks of assessor eligibility.

#### Review 2 (authority and security)

1. **A forgeable review record. Fixed.** Confirmed: the install runs "from a checkout's g3/ directory" (`g3/install.sh:3`), and `IF13-07` applies. A record in a repository, wheel or build output is never accepted. The route is the operator's to choose (open item O4), and nothing is accepted until then (fail-closed). The suggested rule that the operator confirms each record at install was not made rule text, because it would settle open item O4 for the operator. It is offered there as option (b). CI's check is a reminder only. Added to HAS-Q03.
2. **A weaker fallback admitted under an assessment. Fixed.** Confirmed at `containment/__init__.py:9-10` and `:55-59`. HEB names an assessment only for a run labelled contained whose layout digest matches the assessed one. Added HAS-Q12 and HAS-X09.
3. **Qualifying a profile the operator never approved. Fixed.** Confirmed at `AP5:67` and `:91`. The record names the approved definition and revision, and a mismatch or a missing definition reads `NOT_ESTABLISHED`. The interim binding is open item O7, the operator's. Added HAS-Q13.
4. **`QUALIFIED` with no working revoke. Fixed.** Confirmed: no `REVOKE_HOST_QUALIFICATION` in `src`. The default fails closed: the reader returns `NOT_ESTABLISHED` until revocations can be read. The interim reducing revocation is the operator's choice (open item O6). HAS-X05 is marked dependent.
5. **Revocation by timestamp, or self-named. Fixed.** See review 1, item 7. Read before, re-read before writing, latest by name, and every word about time ordering is dropped.
6. **The reader picks its record, and staleness covers the whole record. Fixed.** Confirmed by `IF13-14` (`A-18:41`, "a positive cached report may not override a later qualified negative") and `HEB-03.o`. The reader reads only the current set version, and staleness is per capability through the component map. Added HAS-Q15, and HAS-Q05 is tightened. Who creates the set version before IF-13 exists is marked INFERRED, because the reviews differ and `I6-08.a` says only that IF-13 checks it.
7. **Output after a change, inside an earlier admission. Fixed.** Confirmed at `AP5:229`. HEB records the fingerprint at an invocation's end, and a change in between makes it unmet at W09. HAS-06 and HAS-X02 are reworded. The limit (a change made and undone in between) is stated. Added HAS-Q16.
8. **Same-UID processes and automated starts. Partly fixed, partly rejected.**
   - Fixed: the guard against weaker contexts and AEW lineages at the start and before the write; root-owned working state and root host-side checks; `S01-18`'s variants against the assessor; a fixed store path with no override; no timer, service, NOPASSWD entry or AEW-initiated start. The standing-seat parallel is marked INFERRED, because that decision is about attaching the Lead.
   - Rejected: a general process-table scan for arbitrary same-UID processes, and defences against sudo's credential cache being reused by non-AEW code. Malicious code running as the operator's UID is out of the threat model (`2026-10-19-operator-G3-threat-model.md:20`; `QUALIFICATION-GATE.md:39`). The in-model case, a weaker-labelled agent reusing the cache, is covered by the weaker-context guard.
9. **Approval fatigue. Fixed.** Added HAS-10: an approval-cost statement per kind of change, derived from the component map, with no counts invented. Staleness is per capability, a rerun request carries no authority, and the changed component is shown. Frequency is in open item O5.
10. **Partial coverage presented as qualification. Fixed.** The manifest fixes each capability's required cases, and a capability is `QUALIFIED` only if all pass (`A-06:297`). HAS-X01 is rewritten so that the mediation row stays unmet until HAS-B3, and A-52's row until HAS-B5.
11. **Twins presented as independent. Fixed.** HAS-04, HAS-R04 and HAS-X03 now say the twins add no assurance beyond the review, and that the review covers each twin. "If the review missed it" is removed.
12. **The issuer basis is the operator's root act. Fixed.** The basis is now the assessor's installed hash, the suite hash and its review record. The root start is recorded only as a fact about the run (`I6:270`).
13. **The suite runner's role departs from `AP5:69`. Fixed.** See review 1, item 2, and HAS-R07. HEB runs the suite, so no departure remains.
14. **Wrong doctor citation. Fixed.** Confirmed: `doctor.py:145-148` is the docstring of `run()`, and the G3 line is at `:140-142`. The containment line now cites `containment/__init__.py:260-279` and `:326-328`. The Windows reason cites `doctor.py:26-35`.
