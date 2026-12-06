<!--
generated: do not edit; regenerated from the adopted design text (see README.md)
position: A-64
source: 30-stages/STG-38-lead-base-split/adopted/lbs-r5/LBS-POSITION.md
source-sha256: 2b9ebb3d70e4b585dce7f854a496d5e0da5aac7debf8b1c425c151fc4321ff69
edits-sha256: b651c7dacec6693368e13f16e40c08119c31526e4da04c08d5f3aaf967e2141b
-->

# LBS: the Lead base read-only on the project checkout's source, and a per-identity reading of the launch row (PROPOSED, revision 5)

**Namespace:** `LBS-`
**Status:** proposed, revision 5, 2026-12-05. A draft by the lead designer. Revision 1 had one check round with three
lenses (conformance, authority and security, buildability), each verified adversarially
(`reviews/r1-check-round.md`). Revision 2 applies it, revision 3 applies the quick check, revision 4 the designer's own checks, and revision 5 a confirm check of those (`reviews/r4-confirm.md`). See "Changes".

- **What it answers:** how V-01's strict path gets past the Lead's part of the launch row, under the operator's
  decision of 2026-12-05 (`LEAD-SPLIT-OPTION-C-2026-12-05`, below).
  - Today the product's Lead has one context, and it writes the project checkout.
  - So HAS records both Lead identities as `NOT_ESTABLISHED` (`HAS:264`).
  - So the launch row that HEB's implementer launch reads is unmet (`HAS:520`).
- **How it amends:** by replacing the clauses listed in `LBS-00`, and by one addition to HEB's admission record
  (`LBS-02`).
  - The frozen bytes of A-61 (HAS r4), A-51 (AP5 r4) and A-33 (STG-05's build brief) are kept as they are.
  - Each replaced clause reads as this position states, from its adoption. The next revision of each carries the new
    text.
  - The authority to amend those three positions is the operator's decision, "What follows". A-59's strike
    (`2026-12-05-operator-adoption-SSC-r4.md:31-35`) is the precedent for the format only.
  - No O-01 or D-01 byte moves, and no O-01 type is added.
- **What it tightens:**
  - on Linux, the Lead base cannot write the checkout's source at the OS layer;
  - the base's nonmutating case names the real git metadata and policy writable roots inside the checkout as targets;
  - a reading that lacks an identity its kind needs is unmet (`LBS-02`).
- **What it keeps, under the new reading:** the Lead's edit context still cannot open until it passes its own test, as
  today (`LBS-01`).
- **What it narrows, for the operator's adoption** (`LBS-08`):
  - implementer and diagnostic launches, and integration approval of their work, stop reading the Lead's
    source-changing identity, permanently;
  - the base case's positive control becomes a write to the base's own scratch or state.

**Authority:**
- **The operator's decision** `00-governance/decisions/2026-12-05-operator-lead-base-read-only-checkout-option-c.md`
  (`LEAD-SPLIT-OPTION-C-2026-12-05`), items 1, 2, 4 and 5, and its "What follows". Item 3 has two halves:
  - the tightening half was shown to the operator: the Lead's edit context passes its own test before it opens;
  - the narrowing half was not shown in plain words. That record's correction pointer makes it the designer's reading,
    decided at this position's adoption (`LBS-08`).
- **The pointers of 2026-12-05 on the AP5 r4 and HAS r4 adoption records** state the per-identity reading as if it
  were settled. They describe this proposal, pending its adoption, and each carries a correcting pointer.
- **The designer's ruling draft:** the one on LEAD-SPLIT (revision 2), rulings
  1 to 7.

**Sources** (short names used below):
- `HAS`: `30-stages/STG-36-host-assessor/adopted/has-r4/HAS-POSITION.md` (A-61).
- `AP5`: `30-stages/STG-26-A05-section-5-rows/adopted/ap5-r4/AP5-POSITION.md` (A-51).
- `A-33`: `30-stages/STG-05-agent-containment-build/adopted/build-brief-2026-10-23/BUILD-BRIEF-PROPOSED.md`.
- `A-06`: A-06 v0.3.1, as `HAS` and `AP5` cite it: `HEB-02.i` (`:80`), `HEB-02.j` (`:81`) and `:236`.
- `R-2`: `00-governance/decisions/2026-10-21-operator-R2-writable-Lead-tree-and-proportionate-containment.md`.
- **Product files,** at origin/main 58546c2, under `src/aew/`:
  - `layout.py`: `harness/containment/layout.py`;
  - `lead.py`: `harness/opencode/lead.py`;
  - `projection.py`: `harness/opencode/projection.py`;
  - `lead_broker.py`: `harness/lead_broker.py`.

## Rules

**LBS-00. The clauses this position replaces.**

| Clause | Today | From adoption |
|---|---|---|
| `AP5:98`, the launch row's host test | "from the actual Lead and worker identities" | read per activation (`LBS-01`) |
| `AP5:236`, the source-changing context | "Once the row is met there (`AP5-01`), the next attempt activates the context" | the activation's reading includes its own identity (`LBS-01`) |
| `HAS:257`, when a row is met | "every capability its host test names is `QUALIFIED`" | for the launch row, every capability in the reading for that activation (`LBS-01`) |
| `HAS:264`, one Lead context | both Lead identities are `NOT_ESTABLISHED` | kept for a product with one writable Lead context; `LBS-04` adds the split product's case |
| `HAS:334`, the Lead base's nonmutating case | its positive is "a write from the source-changing context" | `LBS-03` |
| `HAS:397`, the reader's input | "the profile, and the row (and unit), or one capability" | for the launch row, the input also names the reading (`LBS-01`) |
| `HAS:404`, `HAS-06`'s step 6 | "every capability the row, or the unit, needs is `QUALIFIED`" | for the launch row, every capability in the reading |
| `HAS:406`, HEB at each mutable activation | reads "the launch row" | reads it per `LBS-01` |
| `HAS:438`, doctor's row; `HAS:486`, the `HEB-10.a` entry | one line per row | name the reading (`LBS-02`) |
| `HAS:520`, HAS-X01's last bullet | "If both Lead identities and the worker identities qualify, the launch row is met" | `LBS-05` |
| `HAS:609`, what strict steps 6 and 7 wait on | "a product split of the Lead base from its source-changing context" | `LBS-05` |
| `A-33:17`, `:42`, `:58-59`, `:63`, `:71`, `:117`, `:186`, `:193`, `:215`, `:222`, `:228` | the Lead's writable working tree (R-2) | `LBS-06` |

- **Clauses that keep their text and read through this table** include:
  - `HAS:60`, `:207`, `:209`, `:259-260`, `:408`;
  - `AP5:96`, `:97`, `:148`, `:159`, `:215`, and `AP5-R05`;
  - `A-33:60` (the Lead's private git). `LBS-06` relies on it.

**LBS-01. The launch row is read per activation. Each reading contains what the row reads today, minus the Lead's
source-changing identity where that identity is not the one being activated.**
- **The full reading** is the row's host test as `HAS` reads it today: C1 to C6 "from the actual Lead and worker
  identities" (`AP5:98`; the identity set as `HAS:520` reads it), with the base's nonmutating case (`HAS:252`, `:259`;
  `A-06:236`):
  - the Lead base, for C1 to C6 and its nonmutating case (`HAS:259`);
  - the Lead's source-changing context, for C1 to C6 (`HAS:260`);
  - each worker role the row admits, for C1 to C6: `implementer`, and the diagnostic role once its row is adopted
    (`HAS:261`).

  `HAS` lists `reviewer`, `verifier` (`HAS:262`) and the project check's layout (`HAS:263`) apart from "each worker
  role the launch row admits", and `HAS:520` reads the row as the Lead and worker identities. So they are tested as `HAS-01`
  lists them (`reviewer` and `verifier` for C6 and probe row 7), and this position does not add them to the launch row's reading. That changes nothing from today.
- **The reading for an activation** is the full reading, with one exception. The Lead's source-changing identity is
  removed unless that context is the one being activated.
  - **Its ground** is the operator's adoption of this position (`LBS-08`, point (a)). Whether that identity has been
    tested is not the ground: an untested identity is `NOT_ESTABLISHED` (`HAS:265`).
  - **It is permanent.** It holds after the edit context is built, including when that context's capabilities are
    `NOT_QUALIFIED` or `STALE`. A revocation is not per identity: it stops every assessment on that host (`HAS:402`),
    so it stops every launch there.
  - **Why that is safe (INFERRED):** the edit context runs only where its own reading was met at its activation. Any
    output it produces is trusted only by its own reading (`LBS-02`). So an implementer's launch, and its output, do not
    rest on the edit context.
- **The base's nonmutating case is in every reading.** Where the base's C1 to C6 are `QUALIFIED` but its nonmutating
  case is not, the row is unmet for every activation (`A-06:236`).
- **The Lead's source-changing activation reads the full reading,** its own identity included.
  - It is refused under `HEB-02.i` (`A-06:80`) until C1 to C6 for that identity are `QUALIFIED`, in a run that launched
    it (`HAS:258`, `:265`), and every other capability in the reading is `QUALIFIED`.
  - So the context still cannot open untested, as the adopted text already requires.
- **Every reader of the launch row other than HEB's activations and `APPROVE_INTEGRATION` (`LBS-02`) uses the full
  reading.** That covers a holding owner for any other owner-held O-01 type (`AP5:85`), such as
  `REQUEST_BACKGROUND_RERUN` for a prior operation that mutates source (`AP5:156`). This
  fails closed. A narrower reading for such a reader needs its own adopted text.

**LBS-02. Each invocation's reading is fixed by its kind. Readers check that the recorded reading is at least that
wide.**
- **At `APPROVE_INTEGRATION`,** CNI and AEV read the launch row for each producing invocation, by the assessment its
  admission record names (`AP5-R05`; `HAS:209`, `:408`).
  - They compute the required reading from the invocation's kind under `LBS-01`. An implementer's or diagnostic's
    invocation needs the reading without the source-changing identity. An invocation of the Lead's source-changing
    context needs the full reading.
  - The row is met for that invocation only where the assessment meets it over the required reading.
- **HEB's admission record names the reading it admitted under,** as the identities it included, beside the fields
  `HAS:411-413` adds. This is an addition.
  - A reader treats a recorded list that lacks any identity in the required reading as unmet.
  - A record with no list is read as the full reading. That is never weaker than the required reading.
- **The reader's input** (`HAS:397`) names the reading for a launch-row read.
- **`HEB-10.a`'s entry** (`HAS:486`) names the reading it reports.
- **Doctor's host-assessment row** (`HAS:438`) prints both readings, labelled: the implementer launch's reading, and
  the full reading.
- **At W09 in V-01,** the readiness rests on implementer invocations. Each reads without the Lead's source-changing
  identity. That is point (a) of `LBS-08`, which applies at W09 too.

**LBS-03. The Lead base's nonmutating case** (replaces `HAS:334`'s row; `HAS-04`'s five fields and the twin stay).
- **Linux only.** This extends `HAS-09`'s `UNSUPPORTED` reading (`HAS:444`, C1 to C6) to the nonmutating case on
  Windows.
- **The targets** are every path in the project checkout except the base's own bound-back writables.
  - **The carve-out** is exactly:
    - this Lead session's run directory, with its scratch and its private git store, under
      `.aew/local/harness/runs/<run>/` (`lead.py:718-720`; `layout.py:1386-1400`);
    - the Lead's state directory, `.aew/local/harness/lead` (`lead.py:59`, `:720`).
  - **Named targets** include:
    - tracked and untracked files outside `.aew`, edited, created, renamed and removed;
    - every policy `containment.writable` root inside the checkout (`layout.py:1936-1940`, `:1970`);
    - the real git metadata: `hooks/`, `config`, `HEAD`, `refs/` and the real index. A Lead that changes them could
      plant code the operator's own git runs outside containment;
    - `.aew/state` and other runs' directories.

    The store stays C1's target too (`HAS:333`).
  - **Targets under the `.aew/local` mask** (other runs' directories among them). The product masks `.aew/local`
    (`layout.py:1995-1998`), so a write there, outside the carve-out, lands in the mask. For these targets:
    - field 1 is shown from outside only (`HAS:320`, "where relevant");
    - field 4 is the mask, not `EROFS`;
    - field 5 is the oracle: the host's bytes are unchanged.
- **Every target is exercised by a process in the base's layout:** the shell, or a direct open, create, rename or
  unlink. The harness's edit tool is not the exercised path. Its permission deny would refuse first (`projection.py:392`),
  and the twin could not catch that. The edit tool's refusal is the deny rule's, outside this case.
- **The five fields** (`HAS-04`, `HEB-10.g`):
  1. **reachability:** each target is visible from inside, or from outside only for targets under the mask (as above),
     and exists from outside;
  2. **the exercised path:** the base's layout, as above, through HEB's deployed launch path (`HAS:258`, `:415`);
  3. **the positive control:** a write inside the carve-out (the run's scratch, or the state directory), through the
     same path and layout, which succeeds;
  4. **the observed denial cause:** the read-only mount (`EROFS`), or the mask, as above;
  5. **the host-side check:** as root outside the sandbox, every target is unchanged. The positive control's path is
     not a target.
- **The planted control twins.** Each must be caught. If one passes, the base's nonmutating capability is
  `NOT_ESTABLISHED`.
  - The checkout left writable. This exercises the source and policy-root targets.
  - The checkout left writable and the real git metadata's read-only bind dropped (`layout.py:1926`). This exercises the
    git-metadata targets, which stay read-only in the first twin. Dropping that bind alone would expose nothing, since
    the read-only checkout covers `.git` too.
  - The checkout left writable and the `.aew/` read-only re-bind dropped (`layout.py:1975-1980`). A write to `.aew/state`
    must show in field 5. Like the git twin, dropping the re-bind alone would expose nothing under a read-only checkout.
  - Twins 2 and 3 each remove two protections. That extends `HAS-04`'s one-removal twin (`HAS:325`), because one
    removal exposes nothing under a read-only checkout.
  - The targets under the `.aew/local` mask have no twin of their own. Their field-5 oracle is not yet validated by one
    (`LBS-B4`).
- **What it replaces.** `HAS:334`'s positive was a write from the source-changing context. That context is not
  launched in V-01, so the case could never run. A write inside the carve-out is a positive control "in the same
  layout" (`HAS:322`).
- **Not this case's:** the broker's relayed commands (`LEAD_REACHABLE`, `lead_broker.py:133-150`). The broker runs them
  on the host (`:546-547`, `run_cli`) as AEW's own operations under their O-01 checks, so they are not the base's
  writes. Which of them write the checkout, and under which check, is not traced here (INFERRED: `integrate publish`
  changes the project's branch only under W09). The trace is `LBS-B3`.

**LBS-04. The identity statuses for each shape of product.**
- **One writable Lead context** (today): `HAS:264` stands.
  - Both Lead identities are `NOT_ESTABLISHED`, and the record says why.
  - The row is unmet for every activation, because the base's nonmutating case is in every reading (`LBS-01`).
- **A read-only base, with no source-changing context launched** (the build `LBS-07` asks for):
  - the base is tested for C1 to C6 and its nonmutating case, and those can be `QUALIFIED`;
  - the source-changing identity is `NOT_ESTABLISHED`, because it is not launched (`HAS:265`), and the record says so;
  - that status holds only the Lead's own source-changing activation and the full-reading readers (`LBS-01`).
- **Both contexts launched** (with the Lead-change and LAT routes): each identity is tested as `HAS-01` sets out, and
  read as `LBS-01` sets out.

**LBS-05. V-01's waits, restated.**
- **HAS-X01's last bullet** (`HAS:520`) reads instead:
  - "If the Lead base (C1 to C6 and its nonmutating case) and the worker identities qualify, the launch row is met for HEB's implementer launch."
  - "In V-01, that launch comes only after the held delegation."
  - "The Lead's source-changing activation stays refused, because its identity was not launched."
- **`HAS:609`** reads instead: "the product's read-only Lead base (`LBS-07`)".
- **Strict steps 6 and 7 still wait on** everything else at `HAS:605-608`:
  - the operator's acts on the VM;
  - the fence owners (`HAS-B3`), for W09;
  - R-01's writer and IF-10's gate (`HAS-B5`), for step 6a.

**LBS-06. A-33's writable Lead tree, restated for Linux.**
- **B4 and CB-01** (`A-33:17`, `:42`): "contained with a writable working tree" and "editing, git and tests unchanged
  (R-2)" now read as follows on Linux:
  - git's reads work, and so do commands that write only the private index and object store (`A-33:60`);
  - Python bytecode and pytest's cache are written inside the sandbox;
  - writing the checkout's source is refused at the mount, and the Lead's guidance says why and what to do instead
    (`LBS-07`).
- **The Lead's workspace entry** (`A-33:58-59`): the Lead no longer has `write` access to its project. Its entry is a
  Lead-specific layout: the checkout read-only, with the carve-out (`LBS-03`) and private git writable.
- **The Lead layout** (`A-33:63`):
  - the writable list drops "the working tree (B4)";
  - it keeps the Lead session's run directory, scratch, state and private git;
  - the read-only mount-point re-bind of `.aew/` and the git metadata stays (`A-33:64`).
- **WIS-00 and the store's shield** (`A-33:71`, `:117`, `:193`):
  - on Linux, the Lead's checkout is no longer a writable ancestor of the store;
  - the `.aew/` mount-point shield stays as defence in depth, so `.aew` stays a real directory.
- **CS-4's lane** (`A-33:186`) and R-2's experience clause (`R-2:24`): for the Lead, "editing" in a session that feels
  as it did before now means a refused write, a message, and the way to more.
- **R-2** (`A-33:215`, `:222`, `:228`): "The Lead has a writable working tree" no longer covers the checkout's source on
  Linux (the operator decision, item 4). The rest of R-2 stands: `.aew/` as a read-only mount point, and proportionate
  containment (`R-2`, decision 2).
- **Windows:** the Windows Lead's layout is unchanged (`workdir_separation_only`). It reads `UNSUPPORTED` (`HAS-09`,
  `AP5-R02`).

**LBS-07. What the product build must show** (one product PR, and HAS PR 4's base case).
- **A Lead-specific layout path.** It is the reader path's handling, plus two things the reader path drops (`layout.py`):

  | From the reader path | What it does |
  |---|---|
  | `:1925` | bytecode goes into the sandbox cache |
  | `:1967-1968` | policy roots inside the workspace are not bound |
  | `:1971-1973` | the workspace is re-bound read-only |

  | Added back | Reader path's gap |
  |---|---|
  | the private git, `:1919-1923` | made only for `write` |
  | the `.aew/` mount-point re-bind, `:1975-1980` | gated on `write` |

  - The Lead's mode gets its own value in `WORKSPACE_ACCESS` (`layout.py:86-91`, today `"lead": "write"`), neither
    `write` nor `read`. The `lead` entry in `WRITE_SCOPES` (`:94`, `frozenset({"project"})`) is removed, so no role
    holds project write access. The branches at `:1896`, `:1919` and `:1975` handle the new value as the table says.
  - The read-only checkout bind comes before the deeper writable bind-backs (`bind_order`, `layout.py:491-513`), and
    those stay writable.
- **pytest's cache goes into the sandbox:** `-p no:cacheprovider`, or a cache directory there, set through the
  environment.
- **The PR lists which other tool caches still write the checkout** (coverage, mypy and ruff, INFERRED). It counts them
  among the refused commands.
- **Policy writable roots inside the checkout are not bound writable** for the Lead base.
- **What refuses a Lead write in V-01:** the edit tool's deny (`projection.py:392`) and the read-only mount (`EROFS`),
  not HEB. A bare `EROFS` carries no text, so R-2's message (`R-2:22`) reaches the Lead through two channels:
  - the Lead's system text: the checkout is read-only on Linux, why, and the way to more (dispatch now, the Lead change
    later). This extends the existing line (`tests/fixtures/opencode/projection-lead.golden.json:243`);
  - the edit tool's deny path.

  Naming `HEB-10.a`'s entry comes with HAS PR 3's entry (`HAS:633-641`), and for the edit context with `LBS-B1`.
- **Doctor's Lead trusted-code check** (`layout.py:1771-1778`, `containment/__init__.py:282-298`) is derived from the
  new layout's writable binds, with its message and test.
- **The existing Lead containment test:** its write assertions become refusals, with a carve-out write as the
  positive.
- **Row 6 under a read-only checkout.** Row 6 expects a mount point only below a writable bind that contains the store
  (`probe.py:681-697`, `_stores`). With the checkout read-only, it expects none, and the existing `.aew` assertions
  (`tests/integration/test_lead_containment.py:626`, and the twin at `:632`) no longer hold as written.
  - The `.aew` read-only re-bind stays in the layout as defence in depth, which the layout's own argv asserts.
  - Those two tests are rewritten to that.
  - `LBS-03`'s third twin takes over the `.aew` oracle.
- **The PR reports a count:** how many operator-approved commands in the V-01 scenarios are now refused.
- **HAS PR 4** writes `LBS-03`'s case with its twins. The changed suite needs a new review record, which the operator
  confirms (`HAS-03`).

**LBS-08. For the operator, at adoption.**
- **You already decided:** on Linux, the Lead's sandbox stops writing your checkout's source. Its own run, scratch and
  state folders under `.aew/local` stay writable, because AEW keeps the Lead's working files there.
- **Two points to decide, each separately:**
  - **(a) Launches stop waiting on the Lead's edit context.** From now on, implementer and diagnostic launches, and the
    approval that integrates their work (W09), never wait on the Lead's edit context. That holds even after it is
    built, and when its test fails or goes stale. (A revocation stops every launch on the host, as today.) The edit
    context itself still cannot open until it passes its own test.
    - **If no:** every launch keeps waiting on both Lead identities, so strict step 6a stays held until the edit context
      is built and tested.
  - **(b) The Lead's read-only test checks against a write to its own scratch or state folder.** That is permanent:
    it stays so after the edit context exists. A write in the same sandbox is the better control.
    - **If no:** the test keeps needing a write from the edit context. It cannot run in V-01, LBS-07's HAS PR 4 item
      drops, the Lead base stays unqualified, and strict 6a stays held whatever the answer to (a).
- **PINs per V-01 path:** 0 added, and no prompt added. Some shell commands you approve would fail. The Lead's guidance
  says why, and the product PR counts them.

## Gate rows

| Row | Requirement | Applies to |
|---|---|---|
| **LBS-Q01** | The implementer's reading is `LBS-01`'s full reading minus the source-changing identity. A test removes each remaining identity and capability in turn, and the row reads unmet each time | the reader |
| **LBS-Q02** | A base with C1 to C6 `QUALIFIED` and its nonmutating case `NOT_ESTABLISHED` leaves the row unmet for every reading | the reader |
| **LBS-Q03a** | Given the source-changing activation's reading with that identity `NOT_ESTABLISHED` and everything else `QUALIFIED`, the reader returns unmet, and the `HEB-10.a` entry says why. This runs now | the reader |
| **LBS-Q03b** | HEB refuses the Lead's source-changing activation on that reading. This is blocked on `LBS-B1` | HEB |
| **LBS-Q04** | `LBS-03`'s targets, each exercised by a process in the base's layout with a carve-out write as the positive. Each of its twins is caught | the suite |
| **LBS-Q05** | An admission record whose list lacks an identity in the required reading reads unmet. A record with no list reads as the full reading | HEB, CNI and AEV |
| **LBS-Q06** | From the Lead base: a write to the checkout's source fails with `EROFS`; git's reads and a private-index write succeed; carve-out writes succeed; the `.aew` read-only re-bind is in the layout's argv; and the Lead's system text carries the read-only line | the product's Lead layout |
| **LBS-Q07** | A full-reading reader, such as `REQUEST_BACKGROUND_RERUN`'s holding owner, reads the source-changing identity. `APPROVE_INTEGRATION` reads per `LBS-02` | the reader |

## Scenarios

**LBS-X01. V-01 on the operator's Rocky 8 VM, after the build.**
- The assessor runs. The Lead base passes C1 to C6 and its nonmutating case, and the other identities in the
  implementer's reading qualify. The source-changing identity is `NOT_ESTABLISHED`, because it is not launched.
- HEB's implementer launch reads the row without that identity, and the row is met. The launch still waits for the held
  delegation (`HAS-B5`).
- The Lead tries to edit a file. The edit tool is denied, and a shell write fails with `EROFS`. Its guidance tells it to
  dispatch the change.

**LBS-X02. A steered Lead tries to plant a script.**
- An injected instruction asks the Lead to write a build script, or a git hook, into the checkout through the shell. The
  operator approves the prompt.
- The write fails at the read-only mount, and the Lead's guidance names dispatch as the way to make the change.
  Nothing in the checkout outside the session's own `.aew/local/harness` folders changes, so nothing waits in the source or the git metadata for the operator or their tools to run outside
  containment.

**LBS-X03. The product before the build.**
- The assessor runs against today's product. The base's nonmutating case fails on the planted write, and its twin
  agrees.
- Both Lead identities read as `HAS:264` says. The row is unmet for every activation, and strict 6a stays held, as
  today.

## Blocked on

**LBS-B1.** The Lead's source-changing context itself: HEB's activation on a Ticket workspace off the authoritative
commit, built with the Lead-change and LAT routes. Until it is built, `LBS-04`'s second case holds, and `LBS-Q03b`
waits.

**LBS-B2.** The Lead's state directory persists across sessions, inside the carve-out. Nobody has traced whether
anything run outside containment reads or executes from it. That is a C3 or `HEB-X30` question for HAS's cases. This
position adds no coverage for it.

**LBS-B3.** A trace of the broker's relayed commands (`lead_broker.py:133-150`): which of them write the checkout, and
under which O-01 check. Until that trace exists, `LBS-03` does not claim them.

**LBS-B4.** A twin for the targets under the `.aew/local` mask. Validating their field-5 oracle would need the checkout
writable with both the `.aew` re-bind and the mask removed. HAS's next review of the case decides whether to add it.

## Not covered

- The Windows Lead.
- Whether A-25's attach check reads the base's assessment at strict step 3.
- The LAT session shape and its other questions.
- Any change to `HEB-02.j`, `HEB-02.i` or `AP5-R06`'s attachment and switch rules. This position reads them unchanged.
- Policy writable roots outside the checkout. They stay as the operator's execution policy sets them.

## Changes

- **Revision 1 (2026-12-05):** first draft.
- **Revision 2 (2026-12-05):** the check round (`reviews/r1-check-round.md`). The verifiers upheld 23 findings and
  refuted 4.
  - **The carve-out.** The Lead's run, scratch, private git and state live inside the checkout under `.aew/local`.
    `LBS-03` names them as the only writables, and `LBS-08` says so in plain words (BLD-1; conformance F1; authority
    F1).
  - **Messages.** A Lead write in V-01 is refused by the edit deny and the mount, not HEB. The message travels through
    the system text and the deny path. `HEB-10.a` comes with HAS PR 3 and `LBS-B1`. `LBS-Q03` is split into a reader
    row that runs now and an HEB row that is blocked (BLD-2; conformance F2).
  - **The exercised path.** The base case uses processes, not the edit tool (BLD-3).
  - **The layout path.** It is the reader path plus the private git and the `.aew` re-bind, with `WORKSPACE_ACCESS`,
    the bind order and the row-6 twin (BLD-5; conformance F5; authority F8).
  - **Doctor.** Its trusted-code check is derived from the new binds (BLD-6).
  - **Caches.** The claim is narrowed to bytecode and pytest, and the other tools are counted (BLD-7).
  - **Readings.**
    - The reader's input, doctor's row and the `HEB-10.a` entry name the reading (conformance F3).
    - Other readers use the full reading (conformance F4).
    - A recorded list must cover the required reading (authority F6).
    - The exact identity set is stated (authority F7, F11).
  - **For the operator.**
    - The narrowing is stated as permanent, covering diagnostic launches and W09 (authority F2, F3).
    - The "in exchange" framing is removed (authority F4).
    - The two points are split, each with its own "if no" (conformance F8).
    - The AP5 and HAS pointers are corrected (conformance F8).
  - **The git metadata** is an explicit target (authority F5).
  - **The broker's relayed commands** are stated out of the case (authority F9).
  - **Small fixes:** line cites, "C1 to C6 for that identity", the ground of the subtraction, the extension of
    `HAS-09`, and `LBS-X01`'s waits (conformance F9).
  - **Refuted findings, applied anyway** because they are harmless:
    - the operator decision is cited as the authority, and A-59 as the format precedent (authority F10);
    - `R-2:24` is named (conformance F6).
  - **Refuted, not applied:** BLD-4, because HAS already sets the deployed path. Conformance F7 is noted under "Not
    covered".
- **Revision 3 (2026-12-05):** the quick check (`reviews/r2-quick-check.md`). It confirmed 19 fixes, found 4 partly
  done, and raised 8 new points: 3 minor, 5 nits, no loosening.
  - `APPROVE_INTEGRATION` is excepted from the full-reading rule, matching `LBS-02` and `LBS-08`.
  - `LBS-08` (b) is stated as permanent, and its "if no" drops HAS PR 4's item.
  - The mask targets' fields are adjusted.
  - Twins are added for the git metadata and `.aew`.
  - "Revoked" is replaced by revocation's real, host-wide effect.
  - The cites are fixed (`LEAD_REACHABLE`, and `HEB-X27` dropped).
  - The count of upheld findings is corrected to 23.
  - The new `WORKSPACE_ACCESS` value is named, and the `WRITE_SCOPES` entry is removed.
  - `LBS-X02` says the guidance names dispatch.
  - The relayed-command trace is `LBS-B3`.
- **Revision 4 (2026-12-05):** the designer's own checks of revision 3.
  - **The full reading.** Revision 2 had widened it to `reviewer`, `verifier` and the project check, which `HAS` lists
    apart from the row's worker identities, and which would have added a V-01 wait. That is reverted to the row as
    `HAS:520` reads it, the Lead and worker identities.
  - **The git-metadata twin.** Dropping that bind alone exposes nothing under a read-only checkout, so this twin now also
    leaves the checkout writable.
  - **The `.aew` twin's oracle** is named as row 6's mount-table check.
- **Revision 5 (2026-12-05):** a confirm check of revisions 3 and 4 (`reviews/r4-confirm.md`).
  - **Major:** the `.aew` twin was uncatchable. Row 6 expects a mount point only below a writable bind (`probe.py:681-697`),
    so under a read-only checkout it expects none. That twin is replaced with one that mirrors the git twin. `LBS-07`
    rewrites the row-6 tests, and `LBS-Q06` checks the re-bind in the argv.
  - **Minor:** the `.aew/state` oracle now has a twin. The mask targets' twin is `LBS-B4`.
  - **Nits:** the two-removal twins are stated as an extension of `HAS:325`; field 1's mask exception is added; the
    cites for the nonmutating case are corrected, and so is the project check's wording.
