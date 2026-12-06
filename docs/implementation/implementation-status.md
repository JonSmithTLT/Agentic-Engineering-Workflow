# AEW Implementation Status

This is operational metadata (WC Appendix C). It does not replace the workflow state of any project that uses AEW. It uses the three states from WC §"Status and authority": **Implemented**, **Staged** and **Designed**. A row is Implemented only when the listed evidence exists and passes on both Windows (Python 3.13) and Linux (Python 3.11). The acceptance IDs are listed in `acceptance.md`.

**Spec set:** `aew-frozen-2026-09-25`.

- **M1** (serial slice) and **M2** (Epic/Story hierarchy, non-mutating Tickets, Investigator/Researcher/Planner dispatch) are accepted and merged. M2: `adef640`, PR #4, after two independent review rounds (`m2-reviewer-brief.md`, `review-response-2026-09-27.md`; ADR-0007, ADR-0008).

- **M3 (OpenCode V2 harness adapter) is accepted and merged:** `169af1d`, PR #5, tag `aew-m3-accepted-2026-10-01`. The plan is `m3-ambiguity-report.md`, and its evidence is `m3-reviewer-brief.md`. The independent review of the freeze (`aew-m3-freeze-2026-09-30`, `9372f44`) did not accept it, over R1 and R2. Those fixes, with B1 from AEW's own review of the same tag, are in `review-response-2026-10-01.md` and were merged by PR #6. The operator accepted M3 on 2026-10-01 on that basis, without a re-review. ADR-0009 and ADR-0010 are accepted, and `opencode.md` is the operator's guide.

- **The M4 prerequisite is done:** hot/cold control state (ADR-0011) is implemented and accepted, with E5 first, by the approved plan `adr-0011-implementation-plan.md`. P1 (E5) #15, P2a #17, P2b #18, P2c #20, P2d #21 and the acceptance gate P3 #24 (`42239e1`, 2026-10-03), after its independent review and re-review fixes.

- **M4 ended at the development hold of 2026-10-13** (mutating concurrency above 1; `m4-ambiguity-report.md`, approved). **M4-A is built:** one dispatch predicate (`DispatchDecision`) over a declared entrypoint registry, enforced at commit; protected conditions; Class 0 eligibility; plan lint; `aew work reclassify`; coverage with a ratchet in CI (E2). **M4-B is built:** OS filesystem containment and process ownership on Linux (bubblewrap per run, run-private git state, fail-closed launch, truthful labels). **M4-C is built** (2026-10-04): per-Ticket worktrees for N > 1 mutating Tickets, the cap as an admission rule, serialized CAS publication. **M4-D and M4-E were built in part** by the hold (the transaction outbox, the integration queue and lease, the stage commands and the operator notifier; each capability's paragraph below says which slices); M4-F to M4-H stayed planned (the docs map's phase table), and the rows they held were dispositioned by the rebaseline. **The milestones are now [`future-work.md`](future-work.md) §1** (Contained and reconciled, V-01, Internal alpha), and its Now list is the build order (register rebaseline, operator, 2026-10-24).

- Deferred and designed work is tracked in `future-work.md`, and each milestone's plan triages it. All findings of the independent M1 review, and of the focused re-review of its remediation, are resolved (`review-response-2026-09-26.md`), and all three reviewers' probe files pass unchanged as regressions in `tests/regression/`. Since 2026-09-27 CI runs the suite as parallel lanes per OS behind a single `assurance` merge gate; see `testing-and-ci-strategy.md`.

## Capabilities

This is the status table of WC Appendix C, one section per capability: a **Status** paragraph and an **Acceptance evidence / next action** paragraph, each on one line, with blank lines between, so that changes to different capabilities never touch neighbouring lines and merge without conflict (`tests/unit/test_docs_merge.py`). Add a capability as a new section where it belongs: two added at the same place are the one case git still conflicts on. **A capability built in slices** has a **Status** that names no slice (designed, partly built, built: it changes only when the whole capability's state does), then one paragraph per slice that has one, `**<slice>:** ...`, which only that slice's change edits; a slice with no paragraph here records what it built, with its evidence, as a note on the capability's register row (each such section ends with a **Later slices** paragraph naming the row). Every other paragraph of such a section opens with a bold label naming exactly one slice (`**E3a, the journal:**`, `**S2a, next:**`), and has one author: a paragraph about several slices (what is built, what comes next) is never written, since **Later slices** already says where they go. One author per paragraph is a convention that review keeps; `tests/unit/test_docs_merge.py` refuses only the shapes found so far (a Status or Acceptance paragraph that names a slice, a label naming several slices or none, a label naming only a register row the heading does not, a "next" paragraph that names another slice, an unlabelled paragraph, a missing or misplaced **Later slices**), not every wording. Two concurrent slices then never edit the same line, and never add paragraphs at the same place. No line records the last update: the history is `git log -- docs/implementation/implementation-status.md`. **Two changes to one paragraph always conflict**, so a capability's paragraphs say its current state and change only when that state does; what a change adds along the way, its evidence and its pointers, goes in a later note on the capability's register row ([`notes.d/`](notes.d/README.md)), never appended here.

### AEW v0.7 design + KC v0.4

**Status:** Implemented (frozen, pinned)

**Acceptance evidence / next action:** Tag `aew-spec-frozen-2026-09-25`, `docs/spec-pin.yaml`, `tests/test_spec_pin.py`

### Persistent Lead + reconstruction

**Status:** Implemented

**Acceptance evidence / next action:** AT-1 (session destroyed mid-flight, caches deleted, `aew resume`, operator takeover, reconcile, completion)

### Crash-safe, stale-writer-resistant control state

**Status:** Implemented

**Acceptance evidence / next action:** AT-4a/4b; ADR-0001, ADR-0005; review probes M1/M8; seeded adversarial walk with the invariant oracle (`tests/regression/`). `project.yaml` and every policy file it names are hash-pinned: an edit outside AEW refuses Lead changes until the operator's `aew manifest adopt` (ADR-0001, amendment 2026-10-06)

### Hot/cold control state (terminal records archived out of the commit point)

**Status:** **Implemented** (accepted at P3, PR #24, 2026-10-03)

**Acceptance evidence / next action:** ADR-0011; `adr-0011-implementation-plan.md`.<br>Built: `src/aew/history/`, meaning the hash-chained manifest (R1), sealed segments, the derived `local/history.sqlite` index, verification, and pre-written records (R8, `Session.prewritten`). Tests: `tests/unit/test_history_manifest.py`, `tests/integration/test_history_store.py`, and real-process kills at each history fault point in `test_store_processes.py`.<br>Archival (P2b): finished units leave the hot state at the commit that finishes them (`engine/archive_ops.py`). Tests: `tests/integration/test_archival.py`, `tests/unit/test_archive_model.py`, and oracle rules 19–23.<br>History surface and audit (P2c): `aew history show|list|links|load|audit|reindex` (`engine/history_ops.py`), audit status in `status`, and the Epic-closeout audit check. Tests: `tests/integration/test_history_surface.py`.<br>Migration (P2d): `aew migrate` (`engine/migrate_ops.py`); a v1 project's Lead mutations are refused until it runs. Tests: `tests/integration/test_migration.py`, and the H1 regression in `tests/regression/test_m3_control_plane_scale.py`.<br>Acceptance (P3): H1–H4 and A1 on Windows, Rocky 8.10 (WSL kernel) and Ubuntu; results in `adr-0011-implementation-plan.md` §7.4 and `eval/adr-0011/perf/`. Hot-state cost now tracks open work, not completed history.

### Explicit raw-history search (register F21, Arm B prototype)

**Status:** **Prototype built; on for a new project and absent while off; the Lead reads it relayed (register E185); not evaluated**

**Acceptance evidence / next action:** The lead developer's plan v6. `recall.raw_history_search: "off" | explicit` in the execution policy (`"off"` quoted: a YAML boolean is refused with its cause and fix), read from the adopted bytes only (`aew.engine.recall.recall_search_enabled`); `aew init` writes `explicit`, and an existing project without the key reads off and is offered it through the switch offer (register E185); off, `aew history search` is not registered (help, usage and argparse's choices unchanged) and no file is created. On, it searches `local/recall/history-fts.sqlite` (ADR-0013 D8's note of 2026-10-07), built only by a bounded search catch-up, `history reindex` and the full audit, never on a commit path; every hit is authenticated and re-matched against the authenticated text, so a tampered substrate can hide a result until it is rebuilt but never invent one. Refused inside an invocation (a discoverability guard). The contained Lead reads it through a relayed command (`lead_broker.RELAYED_READS`), which its broker runs on the host as a non-writer, on the lock-free committed path (register E185; A-57 KP-B1, KP-R32). No pack, resume, guide, typed surface row or MCP tool serves it; the one other reader is the operator's dashboard route (register F20.8, S2, below), behind the same switch; absent from the Q7/M4-H treatment. `tests/integration/test_history_search.py`, `tests/unit/test_history_search_parser.py`. Next: F19's A/B evaluation, after the implementation-readiness package of the knowledge adoption record (`decisions-2026-10-09-knowledge-system-adoption.md` §8; the designs were adopted 2026-10-09)

### The transaction outbox: the transition log as a typed, complete, chained event source

**Status:** **Partly built (M4-D)**: what each slice built is in its paragraph below or, for later slices, in a note on the register row named under **Later slices**

**Acceptance evidence / next action:** ADR-0012; ADR-0001 amendment 2026-10-04; oracle rules 24 to 26 (`tests/helpers/invariants.py`, `tests/helpers/store_model.py`); `tests/unit/test_outbox.py`, `tests/integration/test_transition_log.py`

**D1:** typed events derived in the store, the 64-event hot bound with an overflow sidecar, the hash chain, `aew history log --since R [--kind] [--follow]`, the `local/wake` signal.

**D2, sealing and compaction:** built (PR #60): sealing into 256-transition segments and `aew history compact`, the doctor's window check, readers that resolve sealed segments, and oracle rules 27 and 28.

**Later slices:** each records what it built, and its evidence, as a note on register row E18 ([`notes.d/E18/`](notes.d/README.md); `python tools/register.py show E18`), never by editing a paragraph here.

### Command/skill interaction layer

**Status:** Implemented (commands, OpenCode); skills Staged

**Acceptance evidence / next action:** `aew opencode` gives the Lead `/aew-resume`, `/aew-status`, `/aew-ticket`, `/aew-next`, `/aew-usage`, `/aew-handoff` (ADR-0009; `opencode.md`). Skills: see Specialist skills

### AEW Knowledge Contract

**Status:** Implemented (M1 slice + M2 hierarchy)

**Acceptance evidence / next action:** Manifest, logical names, current state, handoff/checkpoint, Ticket/Story/Epic records, plan revisions, provenance, guardrail/build-test policy, `init`/`status`/`resume`, cache loss, existing-authority project

### Ticket/Story/Epic work model

**Status:** Implemented (M2)

**Acceptance evidence / next action:** ADR-0007, ADR-0008; AT-8..AT-13; `tests/integration/test_hierarchy.py`, `test_non_mutating.py`; `tests/regression/test_m2_compositions.py`, `test_hierarchy_walk.py`, `test_m2_review_2026_09_27.py`; oracle rules 6–14. The parent state is derived; closeout and cancellation are Lead decisions; parent gates are evaluated against the parent snapshot; the non-mutating path (dispatch, attempts, observation workspaces, record freshness, `INPUT_STALE`, evidence-only completion); moves, promotion, dependency edits (never changing a started attempt's dependencies); fail-closed ancestor plan bindings on every risk path; attempts bound to the dependencies they were dispatched with; observation integrity rechecked at ingest

### Ticket revisions (register F4)

**Status:** **Partly built ([the F4 plan v8](f4-ticket-revisions-plan.md))**: what each slice built is in its paragraph below or, for later slices, in a note on the register row named under **Later slices**

**Acceptance evidence / next action:** [the F4 plan v8](f4-ticket-revisions-plan.md), ADR-0016; each slice's evidence is in its paragraph below.

**S1, the field-group registry, canonicalization and live digests (not yet called by the engine, so no behaviour changes and F4 is dormant everywhere):** Built: `src/aew/schemas/ticket-field-registry.v1.json` (identity `aew/ticket-field-registry/v1@<sha256>`), `engine/ticket_fields.py` (`canonical`, `live_digests`, `changed_groups` comparing registry versions, `material`); ADR-0016 §1. Every unit key and record field is classified (`test_every_ticket_field_is_classified`, invariant 50). Tests: `tests/unit/test_ticket_field_registry.py`, `tests/unit/test_ticket_digests.py`.

**S2a, next:** enablement, the format raise in the store's commit path, the interim hierarchy refusals.

**Later slices:** each records what it built, and its evidence, as a note on register row F4 ([`notes.d/F4/`](notes.d/README.md); `python tools/register.py show F4`), never by editing a paragraph here.

### Role archetypes + role-card catalog

**Status:** Implemented (M2 scope)

**Acceptance evidence / next action:** ADR-0006 (+ M2 amendment): investigator/researcher/planner dispatchable with built-in default cards; the executor card and `expected_kind` are pinned at dispatch. Per-card output-contract payload schemas: Designed

### Hierarchical context packs, resume and status

**Status:** Implemented (M2)

**Acceptance evidence / next action:** Hierarchy section in every pack; investigator/researcher/planner packs; parent reviewer/verifier packs with every child's own integrated change; `aew work tree`; resume shows attempts, inputs, acknowledgements and per-parent next actions (AT-11)

### A replacement invocation's recovery section (register F36, in part)

**Status:** Implemented (the recitation's part for a replacement; the handoff note and the recitation on a trigger: Designed)

**Acceptance evidence / next action:** An implementer, or the executor of a non-mutating Ticket, dispatched in the place of one that ended without completing gets a "Recovery reference" section that AEW assembles at dispatch and pins on the invocation: the predecessor, its status and recorded reason, its evidence ids (never a verdict), and for an implementer the workspace's paths against its base, bounded and labelled reference data. A reviewer, a verifier and a plan assessor never get it (`tests/integration/test_recovery_section.py`, `tests/unit/test_pack_truth.py`). It is always on when there is a predecessor (operator, 2026-11-26). Its effect on a worker is not measured; widening it to evaluators awaits the operator

### What the consumed inputs left open (register E198, in part)

**Status:** Implemented (the follow-on; the row's M4 inputs and the `open_questions` pin: not built)

**Acceptance evidence / next action:** An implementer, or the executor of a non-mutating Ticket, that consumes a record holding `unresolved_questions`, `uncertainties` or `constraints` gets an "Open questions and known limits recorded in the consumed inputs" section after its consumed inputs: each field under its schema name, per record, bounded (10 items, 240 characters, each cut counted), every item one quoted line, labelled as what the producing agent recorded and AEW has not verified or answered. A pack whose inputs hold none is unchanged, and no reviewer, verifier or plan assessor gets the section (`tests/integration/test_open_questions_in_packs.py`, `tests/unit/test_pack_truth.py`). Its effect on a worker is not measured; widening it to evaluators is the operator's decision.

### A review of a named local ref (register E168, in part)

**Status:** Implemented (PR 1: the pin, the `ref_review` kind and the `branch_reviewer` card; PR 2: the Lead-facing read side, the dashboard projection not built)

**Acceptance evidence / next action:** A non-mutating Ticket created with `--review-ref <ref>` (or `ticket_draft`'s `review_ref`) records the ref's full name; each dispatch pins its commit and merge-base, the executor observes that commit read-only, and the `branch_reviewer` writes a `ref_review` whose freshness is CURRENT or UNKNOWN with how the ref moved, never STALE and never gating; AEW fetches nothing (ADR-0008 and ADR-0006, amendments of 2026-11-27; `tests/unit/test_ref_review.py`, `tests/integration/test_ref_review_flow.py`). A check on a ref review runs only contained (the operator's ruling of 2026-11-27 on E168's Q1). `work show` and `status <T>` show the pin and, once the ref has moved, "the ref has moved since this review" with the step that reviews the new commit, which `status` and `resume` list as a next action for an unfinished Ticket; the Lead's guide names `branch_reviewer` with its `use_when` (E168 PR 2). Next: the dashboard projection, which waits on a dashboard contract version that admits it, and the real run

### Read-only concurrency

**Status:** Implemented (observation workspaces)

**Acceptance evidence / next action:** One detached observation per read-only invocation; optional `non_mutating_concurrency` policy (AT-12). Shared observations: not used (stricter than WC §8.1 permits)

### Project maps: the structural codebase map (register F22.1, T5-A)

**Status:** **Implemented (F22.1, two pull requests)**: `aew map generate [--commit H] [--select --expect-map-rev E:N]` and `aew map select-architecture EVIDENCE-ID --expect-map-rev E:N` (Lead), `aew map show [--commit H | --root SHA] [--section NAME]` and `aew map diff (--root SHA | --commit H) (--root SHA | --commit H)` (reads). `aew init` generates and selects the first map when the branch has a commit (register E184). The record (`aew/codebase-map/v1`) is generated from the Git objects of one commit through one tracked read API, stored immutable and content-addressed under `.aew/local/maps/`, and selected in the map registry with its own revision (`<epoch>:<map_revision>`, never `control_revision`); freshness against a commit is computed, never stored. The architecture reference is an existing discovery record, labelled with its evidence's freshness. **In context behind the execution policy's `maps.pack_slices: structural`, which `aew init` writes for a new project** (ADR-0015, amended 2026-11-11, second; an absent key reads `"off"`, so a project initialized before then keeps its packs until it takes the switch offer; `"off"` is written quoted: YAML reads a bare `off` as a boolean, refused with that cause; packs and the resume view are then byte-identical to a project without maps): the bounded slice in packs of roles whose context names `codebase_map` (every worker archetype, register E184), pinned in the pack's sources (with the slice itself, so a map removed or damaged after dispatch never changes a regenerated pack or refuses a launch), and the resume row. No pack, gate, transition, dispatch or launch depends on a map. Measured (Windows, `tools/perf/structural_map.py`): 0.67 s at 10,000 paths and 3.0 s at 100,000, four git processes each; no very-large-repository support is claimed beyond 100,000 paths

**Acceptance evidence / next action:** ADR-0015 (and its amendment of 2026-10-07); project maps v0.5 §2, §3, §10, §11; `src/aew/maps/`; `tests/unit/test_structural_map.py` (goldens in `tests/fixtures/maps/`, the no-side-path AST check), `tests/unit/test_map_store.py`, `tests/unit/test_map_slices.py` (the switch and its YAML-boolean refusal, bounds, placement, inert names, pinned regeneration), `tests/integration/test_structural_map_git.py` (Git-object binding, the differential oracle, freshness, edge cases, the partial-clone refusal, the commands), `tests/integration/test_map_context.py` (byte identity with the switch off, pinned provenance, the resume row, architecture selection and its untouched control state, the no-authority walk, a map damaged after dispatch through launch, relaunch and rotation), `tests/regression/test_structural_map_scale.py` (counts at 10,000 paths)

### Map reads: the shared map query module (register F15.8, the mapping series' PR A)

**Status:** **Partly built (PR A)**: one module, `aew.maps.query`, answers every map read under F15.8's envelope (`aew/map-answer/v1`: terminal state, basis, evidence class, observation, coverage, structural freshness, items and locators, omitted counts by cap, budget and scope, limits, the next wider step and its cost; at most 64 KiB): the orientation with its capability declaration, any section, the Ticket's scoped directories past the record's global cap (E293's `slices.scoped_rows`), and exact-then-lexical search (exact paths over the complete listing at the basis, then the capability register's `EXACT_CODE_SEARCH` provider rooted at the workspace, 2 s and its hit limit, NOT_SUPPORTED with the register's cause when unusable). The CLI serves it (`aew map show --scope ticket [--work T-n]`, `aew map search TEXT [--kind path|any] [--limit N] [--commit H]`, both relayed for a contained Lead), and a worker's run serves it through the bridge rows `map.show` and `map.search`, at its invocation's base, cooperative, reading only. **Behind `maps.reads: structural`, which `aew init` writes for a new project** (the operator, 2026-11-25, O1; an absent key reads `off`, and a run reads it once, into its launch snapshot); off, the worker's prompt and operations are byte-identical. Not yet: outline, symbol and relations (PR C, over F22.4's facts), and the row's other items

**Acceptance evidence / next action:** the mapping series' plan (revision 2) §3; `src/aew/maps/query.py`, `harness/bridge.py` (`MAP_OPERATIONS`), `harness/supervisor.py` (`bridge_tables`, `_map_read`), `engine/harness_ops.py` (`map_read_basis`, the launch snapshot); `tests/integration/test_map_query.py` (the envelope over every read, the byte budget, the scope past the cap, cap omissions never NOT_FOUND, exact before lexical, the lexical fallback's argv and its workspace guards, the invocation's base, escaped data, the new-project default), `tests/integration/test_map_bridge.py` (no basis in a request, the snapshot and `context.read` gate, the byte-identical prompt when off, cooperative reads, and a real worker run whose reads change no map state and agree with the Lead's at its base). Next: PR A2, then PR B

**PR A2, the Lead's typed `map` tool:** built. A switch-registered `MECHANICAL` query on the typed Lead surface, offered while `maps.reads` is `structural`: `read: show` (the orientation, a section, or a Ticket's directories with `scope: ticket` and `work_id`) or `read: search` (`text`, `kind`, `limit`), the worker bridge rows' reads and arguments (strings, bounded by `aew.maps.reads`), answered by `aew.maps.query` at `service.read_context`, the context `aew map search` reads at, under the same envelope. It writes no map state. Off, the Lead's tool lists, guide and system text are byte-identical (`tests/unit/test_lead_map_catalog.py`, `tests/integration/test_lead_map_tool.py`).

### Plan-driven child materialization

**Status:** Designed

**Acceptance evidence / next action:** Children are created by the Lead; a plan does not generate them

### The read-only dashboard's server (register F20.2 to F20.6)

**Status:** **Partly built (F20.2 to F20.6)**: what each part built is in its paragraph below or, for later work, in a note on the register row named under **Later slices**; F20.6's browser gate is open

**Acceptance evidence / next action:** [design note](../design/proposals/dashboard-main-line-api-design-v0.1.md) §4, §5; `src/aew/dashboard/`; `tests/integration/test_dashboard_api.py`, `tests/integration/test_dashboard_session.py`, `tests/integration/test_dashboard_conditional.py`, `tests/integration/test_dashboard_security.py`, `tests/integration/test_dashboard_acceptance.py`

**F20.2, the projections:** contract 0.1.2's GET and HEAD projections on stdlib `http.server`, each validated against the contract in the tests; a lock-free committed-state reader (`ControlStore.read_committed`); seq-pinned History cursors and revision-pinned hot cursors; `aew history list --before`.

**F20.3, the operator session:** `aew dashboard serve|open|status`, the `operator_session` credential kind (ADR-0005, 2026-10-05) minted after the typed-back code, delivered as a one-time URL, held as an `HttpOnly` cookie, verified by the engine's lookup over the server's in-memory table, dead when the server stops.

**F20.4, conditional requests:** a strong `ETag` over the representation less the snapshot's time, in the request scope; `If-None-Match` gives `304`, never for `W/` or `*`.

**F20.5, server security and the frontend:** the production build of frontend commit `4f0a710`, made by the pinned offline builder and committed in the package with `BUILD.json`, served with the SPA fallback; R21's header set on every response; the exact Host and Origin rules; methods and request bounds; the redacted request log.

**F20.6, integrated acceptance:** the server half is recorded in `docs/archive/reviews/dashboard-main-line-acceptance-2026-10-05.md`; the browser gate waits for the web side's live runner

**Later slices:** each records what it built, and its evidence, as a note on register row F20 ([`notes.d/F20/`](notes.d/README.md); `python tools/register.py show F20`), never by editing a paragraph here.

### The dashboard's maps routes (register F20.8, S1)

**Status:** **Built (S1)**: contract 0.1.3's five maps routes, GET and HEAD, envelope `0.1.3`, behind the operator session: `/maps` (the registry's state and `map_revision`, the selected structural map with its freshness against the authoritative head or `against`, the architecture reference with its evidence's freshness, the number of stored maps), `/maps/structural` (the stored maps, keyset-paged by root, `source_revision=` for the map of a commit, a scan bounded at 256 maps and 64 MiB read per request), `/maps/structural/{root}` (one map's sections projected from per-section allowlists with the API's caps, vocabulary checks, typed and ranged numbers and strings cut at 512 serialized bytes), `/maps/structural/{root}/inputs` (paged by position) and `/maps/diff` (a typed, linear comparison of two stored maps); the `maps` capability, `AVAILABLE` on every project. No AEW lock (neither the control lock nor the map registry's) and no write to the maps or to control state: the one derived file written is the history index under `local/`, synced as `/evidence/{id}` does when the selected architecture evidence is archived, with a 2 s bound on a busy index, whether it is being synced or queried, and no state re-read, so a busy index or a history that moved during the read reports the reference `UNKNOWN` (read again later), while a missing or altered history record stays `UNAVAILABLE`; every file read bounded and type-checked (`maps.store.read_bounded`: `lstat`, no-follow and non-blocking open, `fstat` identity, at most 16 MiB; the caches keyed by device, inode, size, `mtime` and, on POSIX, `ctime`, and a corrupt verdict never cached), git bounded at 10 s per process, and no map is ever generated from a request. A missing, corrupt or unreadable selected map is data on `/maps`; a named one the strict reader refuses is `422 MAP_ARTIFACT_CORRUPT`. Measured on Windows on the 100,000-path synthetic repository (`tools/perf/structural_map.py`'s): `/maps` 1.0 s cold and 80 ms warm, a full detail 0.8 s cold and 72 ms warm, each warm read two git processes (the partial-clone check and the head's `rev-parse`). `/history/search` is S2's (below)

**Acceptance evidence / next action:** [change note](../design/proposals/dashboard-maps-and-history-search-v0.1.md) §4 and Appendix A (adopted in contract 0.1.3); `src/aew/dashboard/mapview.py`, `projections.py`, `reader.py` (`MapsReader`), `cursors.py` (`Keyset`); `tests/integration/test_dashboard_maps.py` (conformance, states, planted, oversized, linked and FIFO artifacts and the swap race, freshness, the architecture reference, refusals before any file or git access, the bounded scan, paging, the typed and linear diff, the size ceilings on a generated and a planted worst case, no disclosure, no writes, no lock, conditional requests, git processes), `tests/unit/test_dashboard_mapview.py`. Next: S3, the build re-import and acceptance: the web developer's Maps page is on `main` (`web/src/pages/Maps.tsx`)

### The dashboard's raw-history search route (register F20.8, slice S2)

**Status:** **Built (S2)**: contract 0.1.3's conditional `/history/search` and the `history_search` capability, served only while the adopted execution policy sets `recall.raw_history_search: explicit` (read from the request's snapshot, failing closed); while it is off, every `/history/search` request is answered exactly as before and no `local/recall/` file is created. On, Arm B's search runs lock-free from the snapshot (`HistoryCommands.history_search_committed`): the root and the tail are checked together first (`SEARCH_HISTORY_MOVED` otherwise), the substrate is never reset, discarded or deleted (`may_reset=False`), and one 1.25 s deadline bounds the catch-up, SQLite's waits, the ranked query and the verification. The fence token is derived, so a quiescent search answers `304`. The web UI is on `main` (the web developer's search page, `web/src/pages/HistorySearch.tsx`); the build re-import is S3

**Acceptance evidence / next action:** [change note](../design/proposals/dashboard-maps-and-history-search-v0.1.md) §5; `tests/integration/test_dashboard_history_search.py`; the CLI's unchanged output, `tests/integration/test_history_search.py`; `tools/dashboard/acceptance_project.py --search`. Next: S3, the build re-import

### Backlog import (SPT remediation backlog)

**Status:** Staged

**Acceptance evidence / next action:** AT-13 proves a generic backlog of that shape is representable and executable; importing the real backlog follows M2's acceptance

### Card-level path restriction (`restrict.paths`)

**Status:** Designed

**Acceptance evidence / next action:** Review N1: the schema rejects it (fail closed); in M1, path limits come from Ticket scope + guardrails

### Harness boundary: runs, rotation, credential custody

**Status:** Implemented (M3)

**Acceptance evidence / next action:** ADR-0009, ADR-0005 amendment; AT-14..AT-17 (fake harness and OpenCode, CI and live); the five custody properties on both sides (`harness-conformance.md` §3); `tests/regression/test_m3_harness_adversarial.py`; oracle rules 17 and 18. No raw credential reaches a model-controlled process.<br>**Launch-failure reason codes (M4-E E8a; [plan v3](m4-e-plan-v3.md) n8):** every `launch_failed` record carries a closed `reason_code` (`harness/contract.py`: `spawn_race` to `unknown`, lowercase and disjoint from the adapter codes such as `provider_auth_failed`, which stay on every other status) beside its unchanged free-text `reason`, at each site: the supervisor refusing custody, the harness not starting, no usable credential handoff. The supervisor's acknowledgement carries the same code, and `HarnessLaunchFailed`'s details carry it with `reason_code_source`: `acknowledgement`, `launcher` (custody never acknowledged, or no supervisor process) or `run_record` (no started message reached the launcher; the code is then `unknown`, never the model-writable record's). Mapped by the error code at its site, only where tests reproduce it (`credential_denied` for a credential cancelled before custody; `incompatible_config` for `HARNESS_INCOMPATIBLE` at start: a harness that lacks what AEW needs, reproduced by the fake's probe and OpenCode's refused launches); everything else is `unknown`, including an error that names a `launch_cause`, such as OpenCode's two timing-dependent waits: `catalog_timeout` (a pinned model the catalog never offered within its wait) and `agent_load_timeout` (AEW's agent never listed within its wait, a slow server or an ignored configuration alike). A launch-failure code is written with the `launch_failed` status and never survives onto another ending. Nothing relaunches yet (E8b). Tests: `tests/integration/test_launch_failure_codes.py` (`test_launch_failure_carries_a_closed_reason_code[refuse,start,start_incompatible,handoff,handoff_malformed,launcher,launcher_spawn]`, `test_launch_failure_reason_text_is_unchanged`, `test_a_launch_the_launcher_never_saw_end_takes_no_code_from_the_run_record`, `test_a_launch_failure_code_never_survives_onto_a_later_ending`), `tests/integration/test_opencode_adapter.py::test_a_server_that_lists_no_agent_within_the_wait_is_not_an_incompatibility`, the `reason_code` assertions in `tests/integration/test_opencode_adapter.py`'s refused launches and the conformance `incompatible` scenario, `tests/unit/test_launch_failure_vocabulary.py` (`test_launch_and_adapter_reason_codes_are_disjoint_and_lowercase`, `test_the_adapters_provider_auth_comparisons_never_meet_a_launch_failure`, `test_unmapped_launch_failure_is_unknown`, `test_an_acknowledgement_without_a_closed_code_is_passed_on_as_unknown`, `test_a_closed_code_in_an_acknowledgement_is_passed_on`).

### Execution profiles (harness, provider, model, effort per invocation)

**Status:** Implemented (M3)

**Acceptance evidence / next action:** ADR-0010; `tests/unit/test_execution_policy.py`; AT-14 (per-role routing); `model_check` on every run (147 of 147 matched in the dogfood)

### Governed stages on the typed Lead surface: the StageIntent journal (M4-E E3, register F15.2)

**Status:** **Partly built ([the M4-E plan v3](m4-e-plan-v3.md))**: what each slice built is in its paragraph below or, for later slices, in a note on the register row named under **Later slices**

**Acceptance evidence / next action:** [the M4-E plan v3](m4-e-plan-v3.md); each slice's evidence and tests are in its paragraph below.

**E3a, the journal:** Built: the journal in the engine (`engine/stage_intents.py`, schema `aew/stage-intent/v1`). A stage opens its intent as its first commit, binding the call, both policy digests, the Lead generation, the subject's state and the planned, declared primitives. E329 checks any required first transition binding before this commit. Each step commits with its primitive under the key `<SI>:<n>`, recorded by a Lead-transaction finalizer that runs first and refuses a step that repeats or comes out of order, commits a primitive other than the one planned (`step_primitive_mismatch`), replays a judgment (`judgment_replay`), belongs to a superseded generation (`not_owner`: never continued implicitly) or runs under a changed legality digest (`STALE_POLICY`). Automated stages check both policy digests and the steering authority when opening the intent. Opening refuses an undeclared primitive, one that cannot run as one step (`not_a_step`: it commits twice, or shares its op so the commit cannot say which ran) and an effective class below the stage's or a step's (`class_understated`); a stop names the next step (`stop_out_of_order`); a unit, and the project, has at most one unfinished stage. An intent is hot only while ACTIVE; one that ends (COMPLETED, STOPPED_AT_BOUNDARY, REFUSED, ABANDONED) is written immutably under its unit (pointed to, then pinned and linked by its bundle), annotated on an archived unit, or kept in `records/stage-intents/`, and read back without scanning. Invariants 47-49. Tests: `tests/integration/test_stage_intent.py`, `tests/regression/test_m4e_stage_journal_scale.py`, `test_m4_schema_downgrade.py`.

**E3b, the executor** (`surface/stage.py`, called by `run_tool` for a tool with a planner): it opens the intent by CAS on the caller's `expect_rev` (a stale one commits nothing), runs the planned primitives from the revision the intent's commit returned, each through its step runner with its step armed, and stops at the first refusal, keeping the committed steps (rules 1 to 3). A later `STALE_REVISION` is retried once only under R5-1's five conditions (a non-judgment step of a non-judgment stage, the legality digest unchanged, authority still held, the action AVAILABLE now with the same arguments); a guard with no query form (neither a dispatch decision nor migrated by E4) is UNKNOWN and never retries, and the retry is marked on the intent and in `completed_steps` (rules 4 and 5). A moved legality digest stops it as `stale_policy`, before any retry (rule 6); an assignment made with `launch` records run 1 in its commit (`dispatch.launch`) and its step runner then hands the run to its supervisor, as `aew work assign --launch` does, so a launch that fails after its dispatch committed stops the stage as `launch_failed` with the run standing on the intent and in the result, and a stage never completes over a run that never started (rule 7). A stop it cannot record (a lost seat, a policy edit awaiting adoption) leaves the intent ACTIVE and the result says why; a refusal met while deciding on a retry stops the stage the same way, with its committed steps reported. A step's argument may name an id an earlier step recorded in the journal (`$from`); opening refuses a reference to a step that is not an earlier one or to a field no step records (`malformed_reference`, `reference_not_earlier`), so a bad plan commits nothing. The result carries `stage_intent_id` and `policy_binding`. When E3b landed, no stage tool was built (the Ticket stages land with E5 and E6), and its step runners were `checkpoint` and `work.assign`; this paragraph is E3b's record as of then. Tests at landing: `tests/integration/test_stage_runner.py` (`test_stage_intent_rules[cas,intent_first,first_refusal,stale_retry,no_replay,drift,launch_failed,takeover]`, `test_judgment_bearing_stages_never_retry`, `test_a_supervisor_that_cannot_start_stops_the_stage_as_launch_failed`, `test_a_takeover_before_the_retry_decision_means_no_retry`, `test_a_plan_with_a_bad_step_reference_commits_nothing`).

**E3c, resume and resolve** (`surface/stage.py`, `engine/stage_intents.py`; §3.4 rule 8). `resume`, the typed tool and `aew resume` alike, lists every unfinished intent with `safe_to_continue` (every recheck a continue makes passes now; a check that cannot be answered yet, a guard with no query form, counts as passing and is named in `unknown_checks`), each recheck (the policy, the stage contract and plan, the step runners, the subject, a launching step's run, the continue count, the next step's guard), the call a continue endorses (its bound arguments, judgment inputs and classes), the next planned step, the boundary a continue would stop at, and the owning and current generations; `status` and every projection name it as the `RESOLVE_STAGE` decision (no default). The typed `resolve` tool (`choice: continue | abandon`, a rationale that is never blank) and `aew stage continue|abandon` (the same runner and result; Lead-reachable) are the current Lead's explicit choice. **Abandon** ends the intent ABANDONED; committed steps stand. **Continue** re-resolves the stage contract and plan from the surface's catalog, refuses a next step whose guard refuses it now (`next_step_blocked`), and in one commit rechecks the legality digest (`STALE_POLICY`), the contract (`contract_changed`) and the subject as its last step left it (another primitive moved it: `subject_moved`), then rebinds the intent to the current generation (F18 §14; recorded in `rebound` with the rationale) and runs the remaining steps from the first uncommitted one under rules 3 to 7. A refused continue commits nothing and leaves the intent ACTIVE. E329 checks the caller's Lead credential and the digest of the reviewed continuation shown by `resume` in the same transaction. **The #142 obligations:** a launching last step's run with no supervisor record, or one no longer starting or running, stops the intent as `launch_failed` in the continue's own commit, never COMPLETED, with the run standing (a run that ended is advised to be read, `harness_status` and its report, before any relaunch); the continue never relaunches and never uses the credential lost with the crashed launcher: the relaunch is the Lead's `harness.launch` (`aew harness launch`), which records a new run under a rotated credential. `stage.resolve` is a declared judgment-bearing primitive that no stage may plan. Invariant 51 (each continue is a chained rebind; the latest resolution matches the record). `tests/helpers/stage_equivalence.py` compares end states without the journal's own records (plan v3 M11.5). The normal advertised surface is 5,135 bytes with `resolve` (4,486 before; `resolve` takes 648 (its compact `tool_entry`) of the 771 bytes §2.6 measured for it with E5's dispositions). Tests: `tests/integration/test_stage_resolve.py` (`test_continue_never_completes_a_stage_over_a_run_that_never_started[never_started,ended,live]`, `test_a_continued_launch_relaunches_only_through_harness_launch_with_a_rotated_credential`, `test_takeover_mid_stage_needs_explicit_continue`, `test_continue_after_an_intervening_primitive`, `test_drift_seeded_between_every_substep`, `test_policy_drift_between_steps_is_stale_policy`, `test_a_continued_stage_ends_where_an_uninterrupted_one_and_its_primitives_do`, `test_the_equivalence_view_keeps_real_differences`).

**E4a, queryable guards** (`engine/guards.py`, `surface/availability.py`; plan v3 E4, idea note §13). Each migrated guard is a pure `query(state, work_id, args)` returning a dispatch `Blocker` (the engine's own error code, message and details) or nothing, and its execute path calls the same query inside its transaction and raises the blocker unchanged before any effect, so a query equals the execution by construction. Migrated, one per commit: `work.transition` (the transition table, the reason, the unit's kind, the state hooks' refusal of the change, then the rule's named guard for the unit's kind), `implementer_active`, `ready_for_review`, `review_current` (mutating Tickets), `review.ingest` (a mutating Ticket's, as the KindRegistry selects it; its predicted state is the ingest's own outcome function), `work.create` (the argument checks and the scope lint, then the unit drafted on a copy of the state) and `plan.propose`. A guard with no query form answers UNKNOWN. A query that raises anything but a refusal also answers UNKNOWN (`GUARD_QUERY_DEFECT`) and is logged. MS5b (E175) adds read-only query forms for non-mutating and parent report ingestion. Those forms check the same report-finality refusal as the corresponding action. `Engine.guard_query` is the one answer (AVAILABLE, BLOCKED or UNKNOWN, with a dispatch primitive answered by its decision); `resume`'s guard recheck and R5-1's availability condition ask it. A stage's availability is composed per step: step 1 on the current state, a later step on the current state with the inputs earlier steps produce (declared `produced_by` on the catalog row: the unit, its state, an active implementer, the pinned report) taken as satisfied, a launch covered by its dispatch decision, and any unmigrated guard UNKNOWN. Migrated: `ticket_draft`, `ticket_start`, `ticket_request_review`, `ticket_request_verification`; the projection's next stage and a decision that accepts a report carry it, and a judgment-bearing stage is never auto-runnable. `work_show` with `explain: true` takes a stage and that stage's arguments and answers each step (the adapter checks them; the normal advertised surface is 5,133 bytes, 2 fewer). Tests: `tests/integration/test_guard_queries.py` (`test_guard_query_matches_execute_*` per guard on seeded states, the composed stages, the rechecks), `tests/unit/test_stage_availability.py`.

**E4b, the integration stages' guards** (`engine/evidence_ops.py`, `engine/integration_ops.py`). Migrated, one per commit: `verify.ingest` (Ticket scope) and `verify.ingest.integration`, one query for the ingest of a verification in either scope with each primitive refusing a report of the other scope, on execution too (its scoped entry, `verify_ingest(scope=...)`, requires its own query; the unscoped `aew verify ingest` takes either), its outcome predicted by the ingest's own `_verification_outcome`; `all_gates_current` (VERIFIED -> COMMIT_READY), whose query records the gate context the acceptance is taken from; `integrate.prepare`, the queue brought in line and the decision required on a deep copy, so asking grants no lease, starts no custodian and enqueues nothing; and `integrate.publish` (the live lease on a synced copy, the candidate's binding, the head, the obligations at acceptance, the post-integration validation, the authoritative worktree), whose two refusals the publish answers with a committed disposition (a superseded candidate, a moved head) are named in `found["outcome"]` and carry `disposition` (`requeue`, `rebuild`). **The rule: BLOCKED commits nothing, except a blocker carrying a `disposition`, whose call commits only that disposition and never the guarded effect** (PR #171 review). `work_show` in explanation mode, the projection's blockers and `resume` name it; `resume`'s recheck of such a step is `blocked_with_disposition`, passing with a stated consequence (safe to continue, the boundary `disposition:rebuild` or `disposition:requeue`), whose message for a moved head names the one rebuild of plan v3 §2.3, and `resolve continue` runs it, since running the step performs the designed disposition. `ticket_prepare` is composed: the ingest, the transition with the VERIFIED state and pinned report it produces, the prepare with the COMMIT_READY state and acceptance (new step inputs `acceptance` and `candidate`), and in verifier mode only (`Engine.validation_mode`) the integration verifier's decision asked on the candidate and lease the prepare produces (`Integration.candidate_overlay`: a deep copy, placeholders for the worktree and commit, nothing merged); it stays judgment-bearing. `integration_publish` is composed as its one step (E6a adds the verification acceptance), and the projection's PUBLISH decision carries its availability. Every equivalence case checks the keys its query reads against `GUARD_READS` (`tests/helpers/guard_reads.py`), and the integration cases that the control file, refs, index and worktrees are untouched by asking.

**E5a, the first Ticket stages** (`surface/stage.py`, `engine/primitives.py`, `engine/stage_intents.py`, `harness/tool_calls.py`; plan v3 E5). `ticket_draft` (create the Ticket from the Lead's proposition, then propose its plan when one is given; never accepted) and `ticket_start` (assign a READY mutating Ticket by policy with `launch`, then ASSIGNED -> RUNNING) are built and on the normal surface. Their planners take each step's guard arguments from `availability.STAGES`, so `resume`'s recheck and R5-1 ask each guard what `work_show` in explanation mode and the projection ask (PR #170 review, finding 3: the agreement test now binds); a stage leaves out a step only where availability leaves it unplanned (`ticket_draft` without a plan), never reordered. `work.create`, `plan.propose` (judgment-bearing, with the judgment each carries), `work.transition` (mechanical; a cancellation revokes credentials, removes its ended observations' worktrees and ends a live run's harness, all declared) and `dispatch.launch` (mechanical, `control_state+credential+harness_process`, its guard the dispatch's decision) have full `PrimitiveSpec`s, and the projection now offers `ticket_start` as callable and, while legal and without an execution override, auto-runnable. A stage whose subject (the unit, or the project for `ticket_draft`) an unfinished stage holds is BLOCKED with `RESOLVE_STAGE`, pointing at `resolve`, so it is never offered as auto-runnable while its opening would be refused (`open_intent`; PR #177 review). **The #142 obligation, discharged:** `dispatch.launch` has no transaction of its own (run 1 of a dispatch made with `launch`, covered by its decision; the provenance on the run is unchanged), so a stage plans it right after that dispatch (`COVERED_BY_PREVIOUS`; opening refuses it anywhere else, `not_covered`), and the dispatch's step, armed with `covers`, records both steps in its one commit: the dispatch with its invocation, the launch with the run (`covered_by`; invariant 47 extended). The run then goes to its supervisor; a launch that fails stops the stage at the next step as `launch_failed`, and a continue after a crash there stops the same way, so a Ticket is never moved to RUNNING over a run that never started. **The per-call typed-tool log (n7):** the broker appends one line per `lead.tool` call, input errors and refusals included, to `.aew/local/lead/tool-calls.jsonl` (tool, arguments digest, effective class, ok, boundary and error code, revisions before and after, stage intent, duration); every field the caller controls is cut to 128 characters, so a line stays under 2 KiB, and the file is bounded (1 MiB, four rotated files); building or writing a line never fails or changes the call, and its revision before is read in the broker's serialized section the call runs in; M4-H computes TLS-27 and VGX-21 from it. The normal advertised surface is 7,996 bytes, 11 tools (the two rows exactly as catalogued, so with every M4-E tool built it stays at 11,805 of 11,900). Tests: `tests/integration/test_stages_ticket.py` (`test_stage_matches_primitives[ticket_draft,ticket_start]` on two copies of one project with a real launch, `test_declared_effects_cover_observed_effects[work.create,plan.propose,work.transition,dispatch.launch]`, `test_a_cancellations_effects_are_declared[observation,live_run]`, the launch stops, `test_a_launch_is_planned_only_after_a_dispatch_made_with_launch`), `tests/unit/test_surface_contract.py::test_every_staged_primitive_is_declared`, the seeded corpus `tests/corpus/false_advance/` with `tests/integration/test_no_false_advance.py` (`test_no_false_advance[<case>]`, eight E5a cases, `unresolved_intent` among them), `tests/integration/test_lead_tool.py` (`lead_mcp` channel conformance of `ticket_start`, the tool-call log), `tests/unit/test_tool_calls.py`.

**E5b, the request stages, dispositions and anomalies** (`surface/stage.py`, `surface/availability.py`, `engine/disposition_ops.py`; plan v3 E5, §2.4). `ticket_request_review` (RUNNING -> REVIEW_PENDING, then a reviewer per card) and `ticket_request_verification` (accept the named review, REVIEW_PASSED -> VERIFY_PENDING, then a verifier per card) are built and on the normal surface. Each launches every card the effective gates require (`Roles.planned_cards`: each effective card whose own gate is not current, and a specialty requirement's only candidate); the dispatch and its covered launch repeat per card, availability asks each card's decision, and a requirement several cards satisfy refuses the call (`CARD_CHOICE_REQUIRED`: the Lead staffs it). `review.ingest`, `verify.ingest` (judgment-bearing; `control_state+credential+harness_process`) and `work.dispose` have full `PrimitiveSpec`s, and a stage that accepts evidence binds the obligations digest. **Dispositions:** `gates.requires_disposition: {review_severities, unrequired_verification_results}` (legality-affecting, empty by default) marks non-required findings and claims; both ingests refuse to advance past an undisposed marked item (`DISPOSITION_REQUIRED`, in the guard query both paths share); the verification half marks nothing yet (every listed claim result is already a gate failure), pending the definition designer decision D4 needs; the Lead disposes of it through `resolve` (`accept_risk`, `follow_up` with a Ticket, `not_applicable`; one transaction) or `aew work dispose`, recorded at `work/<T>/dispositions/<DP>.yaml` with a hot pointer that archival pins; the projection lists each as a decision with no default while an ingest could still be refused on it, and the dashboard's `requires_disposition` is the real value under the same rule. A follow-up is a Ticket in flight that is still to be done. A request stage that cannot choose a card refuses with `CARD_CHOICE_REQUIRED`, the code its availability answers. **Anomalies:** the hot `anomalies` key holds open ones only (`ANM-n`, distinct from the archive's `AN-n` annotations; deduplicated by an engine-derived key while open), from `WORKSPACE_MUTATED` and `OBSERVATION_MUTATED` refusals (a Lead transaction's recorded by a follow-up commit under the same credential, which the CLI's refusal reports beside the error; a worker's by a signal file under `.aew/local/anomalies/` the next Lead commit validates and records in the engine's own words, a bounded number per commit) and contradictions live both before and after a Lead commit (one the commit resolves, such as an adoption's drift, is not recorded, nor the engine's self-healing housekeeping; not disposable while still live, which the projection's decision answers too); a disposal moves one, with its disposition, to its cold record. A high anomaly adds no guard: the subject's projected actions keep their availability and are not auto-runnable. Invariants 59-61. The normal advertised surface is 9,991 bytes, 13 tools (with every M4-E tool built, 11,805 of 11,900). Tests: `tests/integration/test_stages_request.py` (`test_stage_matches_primitives[ticket_request_review,ticket_request_verification]`, `test_declared_effects_cover_observed_effects[review.ingest,verify.ingest,invoke.create.mutating,work.dispose]`, the disposition and anomaly cases, `test_disposed_anomalies_leave_hot_state_and_read_cold_quickly`), `tests/integration/test_guard_queries.py::test_guard_query_matches_execute_disposition_required`, the corpus's four E5b cases, `tests/unit/test_stage_availability.py` (per card). Next: E6a, `ticket_prepare`, `VALIDATE_ONLY` and the custody worker.

**Later slices:** each records what it built, and its evidence, as a note on register row F15.2 ([`notes.d/F15.2/`](notes.d/README.md); `python tools/register.py show F15.2`), never by editing a paragraph here.

### The evaluation instrument (register F19)

**Status:** **Partly built; each slice's paragraph below says where it stands**

**Acceptance evidence / next action:** `eval/aew_eval/`; the register row F19 holds the decisions and gates. The slices of the M4-H instrument (the F19 M4-H instrument plan v5, S0 to S18; S0 is this section's layout) each have a paragraph of their own below, the instrument's earlier slices one more, and each slice edits only its own paragraph, its status and its next step included, so slices that land in parallel never touch a shared line.

**Before M4-H (slices 1 to 3 and the lower-bound lane):** built. The schemas, preregistration and the append-only attempt ledger (slice 1, `tests/unit/test_eval_instrument.py`); fixtures, the scripted arm and the single-host runner (slice 2, `tests/unit/test_eval_runner.py`); the hidden-evaluator channel (slice 3, `tests/unit/test_eval_hidden.py`); the `raw` arm, profiles, retention and deferred scoring for the lower-bound qualification lane (D3, PR #153, `tests/unit/test_eval_raw_arm.py`, `test_eval_lbq_lane.py`).

**S4, the split core:** built (2026-10-10, [ADR-0018](adr/0018-evaluator-arm-host-split.md)). `campaign.run_released_cell` runs one preregistered cell on an arm host through a transport and never runs an arm itself: refusal before anything is counted (scripted arm only, deny by default; no retry while the verdicts are provisional), a preflight bound to the run, treatment, base and snapshot (nothing is released to a model arm or of a held-out case on one that is not established, and a claim without passing checks is refused; the refusal is recorded), registration with the attempt's `release` block before the bundle leaves, release, run, collection under hostile receive, and one finalize in `score_run`'s shape with every fact labelled in `outcome.attested_by` and the arm host's own words under their own keys. `armhost.py` (the forced-command agent: `release` and `run` once each, `collect` repeatable; bounds from its host record; it imports nothing that reads the corpus or the ledgers); `transport.py` (bounded, strict, schema-validated frames; bundles with a manifest; hostile receive: regular files, directories and links as data only, normalized UTF-8 paths, `O_EXCL`, bounds, typed refusals); `release.py` (the bundle from typed inputs, the run manifest `aew/m4h-run-manifest/v1`, the hash-chained and anchored `releases.jsonl`). `tests/unit/test_eval_release.py`. Next: S5, S6, S7, S10 and S16 may start; S8 is on the critical path (S4, S8, S12, then S13 after M4-E's E7c).

**S5, preflight, attestation and scoring hardening:** not built. Until it lands the agent's preflight establishes nothing, so only scripted cells of public and synthetic cases are released.

**S6, host control (SSH transport, hypervisor):** not built.

**S7, the dispatcher and the frozen validity classifier:** not built.

**S8, the run supervisor:** S8a built (2026-10-10, the core): `eval/aew_eval/supervisor.py` runs one counted run through an arm driver (R's in S9, A's in S13), from the first prompt (the task bytes checked against the run manifest; the wall clock starts there) to the settled cost: the responder (`responder.py`, `aew/m4h-responder/v1`: Q7's clarification and continuation texts verbatim, the denial an unsealed draft that no counted run may use, R's delivery through OpenCode 2.0.18's own reply operations), the quiescence machine (one continuation, then a second quiescence ends the run; it never reads correctness), per-worker meters built from `arm-tap`'s events with their own state under the evaluator's 0700 root and the passwords in memory only, F19's termination rule (`spend.py`: usd plus projection plus guard against the cap, the proxy's test, S_pot_hard, staleness and `unknown`), the shutdown order with its last reads, throttle events per run and partition, and the counted cost (the proxy's ledger under layer (c), the live figure a cross-check whose divergence above the run's tolerance is CF evidence; the counted cost under the fallback layers is a lower bound; layer (a) is not admissible for counted runs, and S12's seal refuses it too). Every exit from a run, a failed preparation or first prompt included, takes the shutdown order and returns its record; arm-written data never makes a supervisor fault. The helper contract is `helpers.py`; `tests/unit/test_eval_supervisor.py`. Next: S8b, the helpers made real (`arm-launch`, `arm-kill`, `arm-pack`, `arm-tap` as `arm`), after S8a merges.

**S9, the R and R+ arms under the supervisor:** not built.

**S10, the deliverable, export and review:** not built.

**S11, the analysis:** built (PR #188): `eval/aew_eval/analysis.py`, its schemas and the draft plan and frozen vectors in `eval/experiments/m4h-dogfood/`, as the register row F19 records; `tests/unit/test_eval_analysis.py`.

**S12, the seals:** not built.

**S13, the A arm:** not built (after M4-E's E7c).

**S14, the F25 binding:** not built (after F25 L4). It must pin that a source is `final` only from the evaluator's own `final()` call on its meter, never from a status the arm can write (S8a exempts `final` sources from the projection and the staleness ceiling).

**S15, scoring, audit and the report:** not built.

**S16, CF evidence and silent false success:** not built.

**S17, the host image and packaging:** not built.

**S18, the metering, key-injecting proxy:** not built.

### The run cost and usage ledger (register F25)

**Status:** **Partly built ([the design v0.2](../design/cost-usage-ledger-design-v0.2.md) §7, and M4-H's live usage)**: what each slice built is in its paragraph below or, for later slices, in a note on the register row named under **Later slices**

**Acceptance evidence / next action:** [the design v0.2](../design/cost-usage-ledger-design-v0.2.md) §7; each slice's evidence is in its paragraph below.

**Slice 1:** Built: the bounded `aew/run-usage/v1` record and `normalize()` with its trust labels and the closed `token_semantics` enumeration (`harness/usage.py`, `schemas/run-usage.schema.json`); the OpenCode adapter's `usage_record` (with `truncated` from its paging) and the supervisor's `result.usage_record` with the wall time; the adapter's per-version, per-provider semantics mapping, qualified only for OpenCode 2.0.18 with `openai` (`disjoint`, from source; every other provider is `unknown` and never priced); the price table schema `aew/pricing/v1`, its content-addressed snapshots, the derivation with every unpriced reason, `copy_run_usage`, and the projections with `scope`/`archive_complete` (`engine/usage_ops.py`). Tests: `tests/unit/test_usage_record.py`, `test_usage_ops.py`, `test_usage_conformance.py`.

**Slice 2a:** the copy (R5) as a Lead-transaction finalizer before archival (`usage_ops.UsageCopy`): every transaction that ends or relaunches an invocation copies its ended runs, and archival copies every run of the units it archives, so a bundle carries complete usage; a run still live stays `provisional` (R6) while its invocation can still copy it, and archival records one still live then with its observed status and absent usage (R5). A malformed run record or price snapshot never fails the transaction: the copy checks every field it reads, and a record that does not parse, nests past the parser's depth or holds a non-finite number is treated as no record. The run directory's reads (`harness/runlog.py`) follow no link, never block on a FIFO or device, and read a record only up to 16 MiB: a record or heartbeat that is not a regular file is none (`tests/unit/test_runlog_reads.py`). `inv.runs[]` and its `usage` are declared in the control schema; invariant 46 (a well-formed record of its own run, at most 2 KiB); a usage copy derives no event. The manifest's optional `policy.pricing` is a classified policy file, every field operational (a price edit never stales a dispatch decision), validated at adoption and read from its pinned bytes. Tests: `tests/integration/test_usage_ledger.py`.

**Slice 2b, the doctor:** `aew doctor` reports `policy:pricing` (no table is INFO, never a failure; a named table that is malformed, missing or drifted FAILs), `pricing-snapshots` (FAIL for a snapshot a hot or recently archived usage names that is missing or damaged, and for any file in `.aew/pricing/` that is not the snapshot its name says; bounded to the hot state and the recent ring: a snapshot only an older bundle names is not checked, and no command reports it yet: a usage read side is held in HOLD-21) and `usage-ledger` (hot runs recorded, provisional and missing; WARN when a run's usage is lost) (`usage_ops.pricing_doctor`, `snapshot_doctor`, `ledger_doctor`).

**M4-H live usage, slice L1** ([Q7 v0.3.1](../design/q7-m4h-value-gate-experiment-v0.3.1.md) §16): one sample shape, `aew/usage-live/v1` (`schemas/usage-live.schema.json`, at most 4 KiB, R1's fields from `normalize()`), and one meter for every OpenCode server, a run's private one or an evaluator-owned one (`harness/usage_live.py`: `Meter`, `OpenCodeMeter`). Each poll lists every session unfiltered and reads each moved session's new assistant and compaction messages from saved cursors; the figure is `max(high-water totals, counted messages)` per session and category, recomputed every poll; the part of the totals on no message is priced on the pinned model only when the caller proved it pinned; a decrease is flagged once and is `integrity` when it persists, never lowering the figure; bounded at 256 sessions, a 512 KiB state and a 4 KiB sample, and carried across a restart under a new epoch. Probe P1 pinned the OpenCode 2.0.18 facts it rests on, with citations, in `tests/fixtures/opencode/live-usage-2.0.18.json` (verified afterwards in the tag's source: 2.0.18 never calls the summary agent by itself, and when a client or a configured command selects it its steps are ordinary and counted; session generation (called by its endpoint, the first-party `/btw`, the plugin host and the `warming` plugin) and the stateless generation (its endpoint and the plugin host) make model calls that record no usage, so the live figure cannot see them, and the evaluator's preflight refuses a configuration that sets `warming`); the fake V2 server pages sessions and messages as 2.0.18 does and scripts usage ([harness conformance](harness-conformance.md) §5.1). Tests: `tests/unit/test_usage_live.py`. Measurement only: the evaluator (F19) terminates and charges. Next for M4-H: L2 (a supervised run publishes its spend), L3 (the measured total and preflight), then L4 (the evaluator's reader).

**Slice 2b, the rest (next):** `aew usage`, the `status` summary and the H2 re-measure with a 2 KiB usage on every open run; the Lead part waits for the designer (decisions-due, F25). This paragraph stays as written: each pull request that builds part of it records itself as a note on F25.

**Later slices:** each records what it built, and its evidence, as a note on register row F25 ([`notes.d/F25/`](notes.d/README.md); `python tools/register.py show F25`), never by editing a paragraph here.

### Lead-worker coordination messages (register F9, F9-A)

**Status:** **Partly built (the F9-A plan v4)**: what each slice built is in its paragraph below or, for later slices, in a note on the register row named under **Later slices**; off by default and absent while off

**Acceptance evidence / next action:** [ADR-0017](adr/0017-coordination-messages.md); each slice's evidence is in its paragraph below.

**MS1, the coordination store:** `coordination.messaging: disabled | enabled` in the execution policy (absent is disabled), read from the adopted bytes only; `surface.presentation: standard | compact` is accepted and changes nothing yet. Enabled, the engine records a Lead message to an active worker (`message_record_lead`, a class A write guarded by the active Lead and target invocation) and a worker's reply on its own thread (`message_record_worker`), and reads a thread (`message_thread`): one append-only, hash-chained JSONL file per invocation under `.aew/work/<T>/coordination/`, written under the control lock without a commit (no revision moves), with `MSG-<INV>-<n>` ids, idempotency scoped by sender and generation, replies within the thread, bounded and scoped refs, and the project marker `.aew/coordination/marker.yaml`. `message.send` is a declared primitive listed in `NOT_STEPS`. The tool, command and bridge wiring landed in the later slices below. Off (the default and M4-H's treatment), nothing is written and `aew init`'s policy bytes and digests are the ones from before F9-A. `tests/integration/test_coordination_store.py`.

**MS2 (sealing, 2026-10-10):** every commit that ends a messaged invocation seals its thread with an immutable, content-addressed seal record (`aew/coordination-seal/v1`: the thread's sha256 and size, `damaged` when its chain does not verify to the end, the undeliverable Lead messages and the worker messages no Lead saw), pointed at from the unit, named in the commit's refs, pinned by the unit's bundle and followed to the thread by `history audit --full`: the `Coordination.finalize` finalizer before archival, explicit calls on `lead acquire`, `lead handoff accept` and `lead takeover`, and `Session.commit`'s check, which seals a missed ending by fallback (recording `coordination.seal_fallback`) and refuses one in an archiving commit (`THREAD_UNSEALED`). A sealed thread accepts nothing. Unseen worker replies are held in `coordination_unseen` (at most 20, with an omitted count and range) until `message_mark_shown` records them, and `aew message unseen` recovers the omitted ones. Adopting `enabled` registers the project (`coordination_store`), which recording now needs and an engine before MS2 refuses. Evidence records the Lead messages its invocation had (`coordination_inputs`). `work show` and `history show` gain `coordination`, and the operator reads `aew message thread|list|unseen` exist only while messaging is on or a thread exists, never inside a run; `doctor` reports an ended thread without a seal. Oracle rules 52 to 58. `tests/integration/test_coordination_lifecycle.py`.

**MS0 done (2026-10-10):** the live-delivery probe of OpenCode 2.0.18 on both hosts decided the transport, `steer` (ADR-0017 D8, with its [evidence](adr/evidence/f9a-delivery-probe-2026-10-10/README.md)); the probe is `tests/live/f9a_delivery_probe/`, run by hand.

**HS1 built (2026-10-10; register E55, the F9-A plan's amendment 2):** `aew harness send --when next-step|turn-end`; `next-step` (OpenCode `steer`, at the agent's next step boundary) is the default, replacing `queue`; with messaging off `turn-end` is refused (`TURN_END_NEEDS_MESSAGING`), and with messaging on every send is refused until MS5b records it in the store (`HARNESS_SEND_NEEDS_STORE`, or `MESSAGING_SNAPSHOT_MISMATCH` while the run's launch snapshot disagrees); `tests/integration/test_harness_send_when.py`. MS3's E4, E3c and MS2 prerequisites are merged; its build is recorded on F9.

**Later slices:** each records what it built, and its evidence, as a note on register row F9 ([`notes.d/F9/`](notes.d/README.md); `python tools/register.py show F9`), never by editing a paragraph here.

### The operator notifier, the event spool and broker liveness (M4-E E7, register F15.5)

**Status:** **Partly built ([the M4-E plan v3](m4-e-plan-v3.md) as split by [its amendment 1](m4-e-plan-v3-amendment-1.md))**: what each slice built is in its paragraph below or, for later slices, in a note on the register row named under **Later slices**

**Acceptance evidence / next action:** [the M4-E plan v3](m4-e-plan-v3.md) as split by [its amendment 1](m4-e-plan-v3-amendment-1.md); each slice's evidence is in its paragraph below.

**E7a, the notifier, the event spool and broker liveness:** Built: `aew operator serve` runs the notifier's watcher (`harness/notify.py`) for its whole life, on threads of its own and through an engine of its own. It reads control state with the store's lock-free reader and commits nothing; it wakes at each commit (the outbox's wake file) and every `POLL_S`. **Events** (`aew/notify-event/v1`: plan v3's fields plus `source`, `authenticated`, true only for control state, and an optional `reason_code`): `generation_ended` (takeover, handoff and release from the transition log; crash and stale from the broker's liveness record, judged only for the current generation, a closed record being a clean end), `broker_gone` while Run is effective (crash, stale, or closed with the seat held), `raise_requested` and `confirmation_requested` (`steering.requests`), `breaker_tripped` (the validation breaker opening), `custodian_lost` (the lease's reconcile mark), `hard_deadline` and `launch_failed` (the supervisor's spool appends). Each is delivered once per occurrence, keyed in `.aew/local/notify/deliveries.jsonl`, across passes and endpoint restarts. **Delivery** (operator decision 1): the adopted `notify.command` as an argv with no shell, the event as JSON on stdin, the sanitized environment (the run bridge's keep-list minus every `AEW_*`, provider-key and credential-bearing variable), no console window on Windows and a new session on POSIX (`procs.ProcessTree`), `close_fds`; past `timeout_s` (default 10) the process tree is killed, and output past `max_output_bytes` (default 65,536) is discarded and counted (no output is kept). One delivery thread, which never holds the endpoint's `_authorizing` or `_engine_lock`, serves two lanes: control-state and liveness events first, never recorded with a non-final outcome, then spool events (a lane of 64). Each source (the transition log, the open conditions, the liveness record, the spool) is read in its own `try`, so one that fails never stops the others, and `status` shows it (`pass_error`). An event leaves the outstanding set only once the delivery log records it: the transition cursor saved never passes an unrecorded event, the lines of outstanding spool events are saved, then parsed and checked again exactly as fresh lines, and a delivery the endpoint's close kills is not a failure. A non-zero exit, a timeout, a spawn failure or a notifier not configured or not executable is a delivery failure: logged, summarized in `.aew/local/notify/state.json`, shown in `aew status` (`notifier`) and as the dashboard's `AT-notifier` attention (`NOTIFY_DELIVERY_FAILED`) while the latest delivery failed, with no workflow effect. **The event spool** (`harness/event_spool.py`): `.aew/local/events/<writer>.jsonl`, one file per writer; a run's supervisor appends `hard_deadline` at its deadline stop and `launch_failed` at its three launch-failure records (custody refused, the start failed, `main`'s two records before any supervisor), before the record that makes the run terminal; a launch whose custody is never acknowledged has no supervisor and no event. A line is untrusted: over 4 KiB it is dropped and counted, it is validated against its writer's closed event enum (`schemas/spool-event.schema.json`; the writer is the file's name, and a run speaks only of itself; the broker has no events before E7b), strings are capped at 512 characters with control characters removed, a pass reads at most 256 new lines per file and 64 files, oldest first, at most ten deliveries per writer and thirty across writers per minute (the excess dropped and counted in `status`), and a line from a run with no run directory is dropped and counted; a line is bounded by its encoded bytes when written. A run's file is deleted once the run is terminal and every line is delivered or dropped. **Broker liveness** (`harness/broker_liveness.py`): the Lead broker's beat thread, started and stopped with its watchdog and never reading the store, writes `.aew/local/lead/broker.json` every `POLL_S` with `watchdog_tick_at`, the watchdog's last completed iteration, and the wedge threshold `store.lock_timeout + 2 × POLL_S` of the broker's own store; a beat whose tick is older is stale, and `close()` and supersession write `closed_at`. The record is local, forgeable by the same uid, and only ever notifies. Tests: `tests/unit/test_notify.py` (`test_a_failing_source_never_stops_the_others_and_shows_in_status`, `test_spool_floods_never_displace_control_state_events`, `test_queued_events_survive_an_endpoint_restart`, `test_a_delivery_killed_by_close_is_not_a_failure`, `test_an_out_of_range_or_non_finite_liveness_record_is_rejected`, `test_generation_ended_names_each_control_state_reason[takeover,handoff,release]`, `test_notifier_timeout_kills_the_process_tree`, `test_notifier_output_is_bounded_and_counted`, `test_notifier_environment_is_sanitized`, `test_spool_lines_are_capped_validated_rate_bounded_and_unauthenticated`, `test_event_delivered_once_per_occurrence[<event>]`, `test_the_watcher_moves_no_revision`, `test_legality_modules_never_import_notify`), `tests/integration/test_notifier.py` (`test_notifies_with_no_broker_running[takeover,broker_crash,clean_close_in_run]`, `test_delivery_failure_is_visible_and_moves_no_revision`, `test_a_slow_notifier_never_delays_a_challenge`, `test_notifier_child_inherits_no_endpoint_handle`, `test_broker_liveness_is_local_and_beats_every_poll`, `test_broker_liveness_verdicts_on_a_stepped_broker[clean_close_is_not_a_crash,superseded_is_not_a_crash,slow_read_is_not_stale,wedged_watchdog_is_stale]`, `test_launch_failed_events_come_from_the_supervisor_only[refuse,start,handoff]`, `test_no_launch_failed_event_when_custody_is_never_acknowledged`). E7b added `anomaly_high` and `loop_stopped`. E7c and E6b lapsed on 2026-11-06, so `confirmation_pending` and E7d's E6 events (`envelope_ended`, `published_under_pic`, `pic_not_exercised`) left the event enum (register E183), and E8b's relaunch, with `reason_code`, is register F15.6's. **Who starts the endpoint:** `aew opencode` starts the project's operator endpoint itself (`harness/operator_autostart.py`), in the background, unless one is live; `AEW_OPERATOR_AUTOSTART=off` turns that off, and the session's start line and `--print-config` say so. It is reparented so that no Lead session is its ancestor, and it refuses under a Lead session as a terminal one does. Once no session it serves is live it delivers what the session's end left to tell, bounded, then stops. A G3 approval needs no console. For a typed code, Windows shows a hidden console of its own (`harness/operator_window.py`), whose first real use is the operator's check, since no test shows a window; Linux says to run `aew operator serve --dev` and hands over.

**Later slices:** each records what it built, and its evidence, as a note on register row F15.5 ([`notes.d/F15.5/`](notes.d/README.md); `python tools/register.py show F15.5`), never by editing a paragraph here.

### Filesystem containment for harness runs

**Status:** **Linux: built (M4-B).** Windows: workdir separation only

**Acceptance evidence / next action:** Linux: a bubblewrap sandbox per run from its role, applied to every harness process and check, fail closed with a launch self-test; filesystem integrity, not confidentiality (ADR-0009, M4-B amendment). Workers' runs get a network of their own, `proxy_only` by default: the provider relay and the egress allowlist are their only routes out (F28; STG-05 CS-3b, ADR-0009's amendment of 2026-10-24; its live lane passed that day). The Lead's OpenCode TUI runs contained too: a self-tested `lead` sandbox on a network of its own, with a relay per stored provider login and any-public egress, on a terminal AEW relays (STG-05 CS-4, ADR-0009's amendment of 2026-10-25). Windows: `workdir_separation_only`, labelled on every run and in `aew doctor`. Real-repository dogfood stays Linux-only and waits on the gate's remaining conditions (`future-work.md` §1)

### R1 Reviewer

**Status:** Implemented (scripted roles and real models)

**Acceptance evidence / next action:** AT-1, AT-5, AT-16; reviewer packs exclude implementer reasoning. Real models caught a seeded defect 9 of 9 (step 8), 4 of 4 (dogfood T5) and 6 of 6 (model comparison)

### Independent Verifier

**Status:** Implemented (scripted roles and real models)

**Acceptance evidence / next action:** AT-1, AT-3, AT-6; step 8 and the dogfood. It cannot catch a goal met by changing its own inputs (dogfood T4; `future-work.md` O3, F14)

### OpenCode harness adapter

**Status:** Implemented (M3; OpenCode V2 2.0.18, real runs on Windows)

**Acceptance evidence / next action:** ADR-0009; `opencode.md`; conformance in CI against a fake V2 server serving the real 2.0.18 API description, and live on 2.0.18 (`harness-conformance.md` §6); the paid dogfood (`m3-dogfood-report.md`). Linux: CI only

### Specialist skills

**Status:** Staged

**Acceptance evidence / next action:** Cards name skills, and a run is offered the ones AEW's install ships (`src/aew/skills/manifest.json`), each labelled unevaluated (ADR-0006 and its amendments); what is left, and the evaluation's qualification, are on the board's SYS-22 and register rows E136 and E135

### Host/container tools

**Status:** Designed

**Acceptance evidence / next action:** SPT Epic "Toolchain Readiness" (dogfood)

### Workbench Capability Contract

**Status:** Staged

**Acceptance evidence / next action:** Cards and archetypes carry capability names; authority-sensitive capabilities are enforced. Provider resolution and health come in M6. CAP-1 (register STG-15) built AEW's capability register for its own tools: the pinned ripgrep, its fetch and offline import, and its read-only bind into every contained context (#272, #330); the consent prompt is E171, and the rest of the base bundle is CAP-1 PR 3.

### Remote validation provider

**Status:** Designed

**Acceptance evidence / next action:** —

### Work graph / dynamic scheduler

**Status:** Graph Implemented; scheduler Designed

**Acceptance evidence / next action:** AT-2; the scheduler comes in M5

### Concurrent mutation isolation

**Status:** Built (M4-C), with the integration queue and its lease (M4-D slice D3)

**Acceptance evidence / next action:** Per-Ticket worktrees and a serialized, CAS-published integration. The cap is a dispatch guard that reads `gates.yaml` `mutating_concurrency` (default 2 for a new project, register F10 and ADR-0003's amendment of 2026-11-07; an existing project keeps the value its `gates.yaml` holds) and counts live workspaces whatever their state (review M2). Several mutating Tickets work at once and integrate one after another, through the integration queue and its lease (`engine/queue_ops.py`). Above a cap of 1, the launch conflict check (E151, ADR-0003's amendment of 2026-11-06) holds a worker whose declared scope can meet another live Ticket's scope or changed paths, or whose neighbour's paths cannot be read, at assignment and again at each harness launch.

### Controlled integration

**Status:** Implemented

**Acceptance evidence / next action:** AT-2, AT-4a (publish crashes), ADR-0004 (+ 2026-09-26 amendment); review probes B1/B2/M1/M6; `tests/integration/test_worktree_sync.py`

### Verification-failure classification

**Status:** Implemented

**Acceptance evidence / next action:** AT-6

### Validation provenance

**Status:** Implemented

**Acceptance evidence / next action:** AT-1, AT-3; evidence records what/who/when/against/how/result/evidence plus role card

### Plan assurance binding and policy consistency

**Status:** Implemented (UAT 2026-09-30)

**Acceptance evidence / next action:** ADR-0006 amendment 2026-09-30; every plan declares its review and verification (or `none`), and acceptance makes them required gates; cross-file policy contradictions in `aew doctor`, next actions and gates (`aew.policy.consistency`); `tests/regression/test_uat_2026_09_30.py`, `tests/unit/test_policy_consistency.py`. The full plan-assurance design is Designed (`future-work.md` F14)

### Project guardrails

**Status:** Implemented (deterministic subset)

**Acceptance evidence / next action:** Protected/generated paths, Ticket scope, review triggers (optionally naming a card); dependency rules are representable but not enforced

### Build/test impact analysis

**Status:** Designed

**Acceptance evidence / next action:** —

### SCM/Jira enforcement

**Status:** Designed

**Acceptance evidence / next action:** —

### Model-diverse review

**Status:** Staged

**Acceptance evidence / next action:** Expressible as an execution-policy route (ADR-0010) and run in the dogfood's model comparison. Policy and evaluation are later work (`future-work.md` D5)

### Plan assurance before mutating dispatch

**Status:** Partly implemented (M4-A): the dispatch predicate, protected conditions, Class 0 eligibility, plan lint. `ASSURED` and the assurance roles: Designed

**Acceptance evidence / next action:** `docs/design/plan-assurance-and-premise-validation-design-v0.4.md` (adopted 2026-10-01; the Class 0 Workflow Contract amendment with it). M4-A: `engine/dispatch.py`, `engine/assurance.py`, `tests/integration/test_dispatch_conformance.py`, `tests/regression/test_m4_dispatch.py`, AT-9 (KC §26 as amended). Gating dispatch on `ASSURED` needs a Workflow Contract amendment (`future-work.md` F14)

### Lease-expiry automatic Lead takeover

**Status:** Designed

**Acceptance evidence / next action:** Future ADR (ambiguity report A2)
