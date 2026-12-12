# Testing and CI strategy

**Status:** implementation-level source of truth for how AEW's tests are organized and how CI provides assurance. Adopted 2026-09-27, after M1 (`main` at `6dd922e`).
- `pyproject.toml` (markers), `tests/helpers/lanes.py` (lanes, shards, reports, isolation guards), `.github/workflows/ci.yml`, `.github/workflows/nightly.yml` and `tools/ci/` **implement** this document. They are not the only place the design exists.
- A change to the rules here updates this document in the same pull request.

## 1. Non-negotiable rule

CI optimization never weakens established assurance.
- **No meaningful assertion is deleted, weakened, skipped or replaced to make CI faster.**
- **No deterministic regression runs only nightly.**
- **No real process, Git or crash boundary is replaced by an in-process shortcut** where that boundary is part of the property under test.
- Speed comes from scheduling (lanes, shards, parallel workers), from runner configuration, and from new tests choosing the cheapest boundary that still carries the property.
- **A pull request may run less only fail-closed, and only backed by `main`'s full push run** (operator, 2026-10-06 and 2026-10-09): the reduced tiers of §3 are for pull requests alone, every rule falls back to the full run when it cannot prove its case, and `main`'s push run and the nightly always run in full.

## 2. Test taxonomy

The **directory** says what a test is. **Markers** are used only for properties that cut across directories. Every test maps to exactly one **CI lane**, through a pure function of its path and markers (`lanes.lane_of`, first match wins). A test that maps to no lane stops the run with a usage error.

| Lane | Rule (in order) | What it holds | Class |
|---|---|---|---|
| `live` | `tests/live/**`, collected **only with `--live`** | Real harness binaries and real models: the harness conformance scenarios, the live twins of AT-14..AT-17 on OpenCode 2.0.18, and unscripted free-model trials (a Ticket through implementer, reviewer and verifier; and a seeded defect through rejection and rework), where AEW's invariants are asserted and the models' outcomes are recorded (M3). Opt-in and local; never part of CI or the assurance check, which never collect it. | Live evidence; not a merge gate |
| `vertical` | `tests/acceptance/test_vertical_path.py`, collected **only with `--lane vertical`** (or when named) | The vertical UAT ([vertical-uat.md](vertical-uat.md)): a fresh project from setup to a published one-line fix through the real `aew opencode`, broker and MCP, with a scripted operator, a scripted Lead and fake-harness workers, measured by its burden ledger. Expected to fail on today's `main`. No required lane's job collects it. | Shadow; not a merge gate |
| `discovery` | `tests/discovery/**`, collected **only with `--lane discovery`** (or when named) | The discovery layer ([vertical-uat.md](vertical-uat.md) §8): D2's output and text rules over the static texts. D2's capture of the suite's own outputs runs inside every lane job that writes a lane report, and `assurance` decides its findings against the allow-list. No required lane's job collects this lane. | Per-rule modes (all shadow); not a merge gate |
| `serial` | marker `serial` | Properties that *are* timing or real-process concurrency: 2×50 racing writers, a waiter's bounded wait for the lock (ADR-0001, amendment 2026-10-23), the real `os._exit` kill matrix and the cross-process stale writer (`tests/integration/test_store_processes.py`), and the pty operator takeover (AT-4b) | Deterministic regression; never parallel |
| `acceptance` | marker `acceptance(id)` | AT-1..AT-17 and KC §26 scenarios through the real CLI and real git; M3's AT-14..AT-17 through real supervisors and harness processes (the fake harness and the OpenCode adapter against a fake V2 server). `pytest -m acceptance` selects them all, including those in `serial` (not the vertical UAT, which is its own lane and collected only by it). | Deterministic merge gate |
| `adversarial` | marker `exploratory` | The seeded walks: the M1 composition walk (5 seeds × 60 steps) and the M2 hierarchy walk (5 seeds × 80 steps). Their default budgets are merge gates; larger budgets run nightly. | Seeded exploration, deterministic per seed |
| `fast` | `tests/unit/**`, `tests/test_spec_pin.py` | Pure logic, schemas, the store model and in-process fault injection, the frozen-spec pin, CI tooling | Deterministic |
| `integration` | `tests/integration/**` | Engine features over real git and the real CLI | Deterministic |
| `regression` | `tests/regression/**` | Independent-review probes (preserved **unchanged**), composition tests, the cross-operation invariant oracle, and the timing-free control-plane scale regression (M3: each command's counts of git processes, parses, commits and renders must not grow with the project; `m3-performance.md`) | **Permanent deterministic regression** |

### Deterministic regression versus exploration

- **Deterministic regressions** (review probes, compositions, crash matrices, acceptance scenarios) have fixed inputs and run on every full-tier pull request and in **`main`'s full push run**, one for every merge (§3, the tiers). A known failure, once fixed, is never demoted to nightly-only coverage.
- **Exploration** is seeded and randomized: the walk, randomized store crashes and repeated races.
  - Its default budget runs on every full-tier pull request and in `main`'s full push run.
  - Nightly runs larger budgets with rotating seeds, which are printed for reproduction.
  - When exploration finds a reproducible failure, the failing sequence becomes a deterministic test in `tests/regression/`, with or before its fix.

### Crash and race coverage (a property, not a lane)

Crash-injection tests live in several lanes:

| Where | Mechanism |
|---|---|
| `tests/unit/test_store.py` | In-process `AEW_FAULT_MODE=raise` at every transaction point, plus 200 randomized iterations |
| `tests/integration/test_store_processes.py` (`serial`) | Real process killed with `os._exit` |
| `tests/integration/test_integration.py::test_crash_during_publish_reconciles` | CLI child crashes at each publish point |
| `tests/acceptance/test_at4a_at7.py` | CLI transition and assignment crashes |
| `tests/regression/` | Crash then reconcile compositions |
| The walk | Random transaction and publish crashes |

Deterministic fault points are named code locations, not timings. That is why these tests may share a machine (§5).

## 3. What CI requires

| When | What runs | Blocking |
|---|---|---|
| A push run on `main` (one for every merge; see below), the merge queue, a manual run, and every pull request in the `full` tier | `core` per OS (the `fast` and `serial` lanes, each in its own jobs) + the `integration`, `acceptance`, `regression` and `adversarial` lanes per OS + `static` + `assurance` | **Yes** |
| A pull request in the `docs` or `web` tier | `core` per OS + `static` + `web` (which runs its checks when `web/` changed) + `assurance` | **Yes** |
| On dispatch only (not on pull requests: operator, 2026-10-23; not on pushes to `main` until the operator turns it back on: operator, 2026-11-08) | `vertical` per OS, in its own workflow (`vertical.yml`): the vertical UAT, frozen as a baseline, its ledgers and summaries uploaded as artifacts (`VERTICAL_MODE = "shadow"`; enforcing it is the operator's decision) | No: outside `ci.yml`, so its red never colours the gate's run, and not required; honestly red while the ledger is not zero |
| Every pull request and every push to `main` | `discovery` per OS, in its own workflow (`discovery.yml`): D2 over the static texts | No: not required; it fails only on a new or stale key of a rule in `enforce` (none today) |
| Nightly (07:17 UTC) and on demand | serial reference run, extended walk, race repetition, extended randomized crashes | No; failures open an issue |

- **The gate is tiered by what changed** (CI redesign P1, 2026-10-06). `tools/ci/tier.py` classifies the tested tree's diff, and fails closed. The diff is `git diff --no-renames --name-only GITHUB_SHA^1 GITHUB_SHA`: on a pull request `GITHUB_SHA` is the merge commit GitHub tests and its first parent is the base tip; anything but a two-parent merge is `full`.

  | Tier | Changed paths | Lanes required |
  |---|---|---|
  | `docs` | only `docs/**` and Markdown outside `src/`, `tests/`, `tools/`, `.github/` and `eval/`, or a verified edit to the flake register alone | `fast`, `serial` (every docs, ledger, register and link test is in them) |
  | `web` | only `docs` paths plus `web/**` | the same as `docs`, plus the web checks |
  | `full` | anything else, including fast-lane test modules, the spec pin, durations, any heavy test module, `conftest.py`, helper, fixture or other file under `tests/`, `src/**`, `tools/**`, `.github/**`, `eval/**` and `pyproject.toml`; the shared files in `tier.SHARED` (the dashboard contract, its approval and its change notes, and the surface map, whose probes the non-writer and containment tests run: code and the integration tests read them); a `full-ci` label or a `CI-Full: yes` trailer on the pull request's head commit; an empty diff; a diff git cannot compute; any selector error; a pull request into any branch but `main`; any event but a pull request | every lane |

  `eval/` is a code root (plan v7 §3.3): the dogfood regression reads `eval/m3/dogfood`, Markdown included, so `eval/**/*.md` is `full`, a deliberate narrowing of the `docs` tier.
- The fast lane runs two static checks on test isolation and repository file reads.
  - `test_nothing_outside_the_unit_lane_reaches_a_unit_module`: no `.py` outside `tests/unit` (conftest, helpers, every heavy test, `src`, `tools`, `eval` except the archived `eval/reviews`) imports a unit module or the spec pin at any depth, generates such an import in a string, names a file under `tests/unit` or the directory itself (in a string other than a docstring, or a path expression ending in `"unit"`), loads one through `importlib`, `__import__` or `runpy`, or puts the directory on `sys.path`. The lane classifier `lanes.lane_of` may name the directory.
  - `test_every_repository_file_read_outside_the_core_lanes_is_full_tier`: every repository file a non-core reader names classifies `full`. A literal with a `/`, a path expression of two or more parts or rooted at the repository (`ROOT`, `parents[n]`, `Path(__file__)`), and a glob name a file or a directory and cover everything below it; a non-literal tail covers everything below its literal prefix; root-level Markdown is matched. A bare one-word string (`"docs"`) is not a reference, and neither is a wildcard string no glob reads.
- **`assurance` recomputes the tier** from the same merge commit, with the label read live (one retry), and fails if the tier the jobs ran under is narrower: a `full-ci` label added during the run, or a label that could not be read; each has its own message, and both say Re-run all jobs. It requires every collected test of the tier's lanes, by the lane each lane report records for every collected test, and refuses a reduced tier on any event but a pull request. The full tier also checks the Linux coverage baseline.
- **A pin-only change reuses the lanes it would repeat (operator, 2026-11-08: "yes stack them, and build the pin-only shortcut").** When a pull request into `main` has a new head that differs from an earlier head of it only in `tests/platform-skips.yaml`, through single-parent commits, and that head's run for this pull request had every job but `assurance` succeed with `assurance`'s only complaint about skips, `core` and `lanes` don't run. It doesn't fire if `main`'s pins have changed since that run, since those reports can't then match this merge's pins, if `main` has changed what coverage measures since that run (`pin_shortcut.measured_paths`, from `[tool.coverage.run]`), since `assurance` reads that run's coverage against this merge's source and its line numbers would land on other statements (#592), or if the pull request touches CI's own code (`tier.CI_CODE`), whose tests are in `core`. `static` checks the pin file's content at the new head, since no lane does (`check_assurance.manifest_problems`). `assurance` judges that run's reports in full against the new head's pins, and works the decision out again itself, and the run's summary names the run reused. `tools/ci/pin_shortcut.py` lists every condition, and any doubt is the normal tier. A failure in a run the next push cancelled, at the nearer head, is passed over. The heads are compared, not the merge commits, so `main` may have moved between them outside the measured source: that's the exposure a pull request has today if its run went green while `main` moved, and `main`'s push run is behind both. What `main` changed outside the measured source can still fail the reused run falsely, never pass it: a raised `tests/coverage-baseline.json` whose tests that run lacks, or the D2 ratchet judging its discovery findings against this merge's `tests/helpers/discovery/allowed.yaml` and `modes.py`; `full-ci` gets past that. `main`'s push run, the nightly and a `full-ci` run stay in full.
- **Pre-merge assurance for the reduced tiers (operator, 2026-10-06).** A pre-merge full `merge_group` gate would be preferred, but GitHub does not provide merge queues for personal-account repositories, and AEW stays on the operator's personal account by prior decision. So the reduced tiers are backed by `main`'s always-full push run. This is an explicit reduction in pre-merge assurance for docs and web changes, accepted for throughput. A red `main` after a reduced-tier merge is triaged as a classification defect: correct `tier.py` and pin the case in `tests/unit/test_ci_tools.py`. If the repository moves to an organization, full merge-group assurance replaces this control; `ci.yml` keeps the `merge_group` trigger, and `merge_group` is always `full`, so no CI change is needed.
- **Every merge to `main` gets its own full push run (operator, 2026-10-25, ST-30).** This replaces the rule of 2026-10-07, under which push runs on `main` shared one concurrency group and GitHub kept only the newest *pending* run, so a merge that landed close behind another lost its run to the next one's. Each push run on `main` now has a concurrency group of its own commit, so none is cancelled or replaced, and a red run is triaged against the one merge it verifies. The cost is more queueing when merges land close together. A pull request keeps one group, and its newer push cancels its older run. **Exact-SHA validation** is still required wherever evidence, a freeze or a release binds to a specific commit (a tagged release, a frozen specification, the commit an M4-H run or other preregistered evaluation names): it is that commit's own push run, or a `workflow_dispatch` on a tag for it, recorded with the evidence.
- **The merge gate is the `assurance` job.** It fails unless, per OS and from the lane reports:
  - every job collected the same test set;
  - every collected test ran exactly once across all lanes and shards;
  - no session failed, which includes the isolation guard (§5);
  - no test failed or errored;
  - the skipped tests are exactly those pinned in `tests/platform-skips.yaml`;
  - no xfail/xpass occurred unless pinned.

  It also fails if any test job the tier requires, or `static`, did not succeed. Mark `assurance` as a **required status check** on `main`.

  It judges each shard's latest run attempt only (`check_assurance.latest_attempts`). A re-run job uploads its lane report under an artifact name of its own attempt (`-attempt-<n>`), because `download-artifact` keeps one artifact of a name, the one with the highest id, which is not always the newest. On 2026-10-24 the gate of PR #243's run 40059454181 read attempt 1's failed report after its re-run had passed. Per platform and lane, the latest attempt sets the shard plan: Re-run all jobs runs the tier job again, which may re-plan the shards, and the earlier plan's shards are then superseded whole. Per shard of that plan, every report of its latest attempt counts, so two reports of one attempt still run their tests twice. D2's ratchet (`discovery_ratchet.py`) leaves out the reports it supersedes and the findings files beside them (a findings file beside no report is still read), so an earlier attempt's capture error does not outlive the re-run that passed.
- **Windows PR selection trial (D2).** On an unforced full-tier PR into main, Windows integration and regression run changed modules, modules named in the flake register, and modules whose Python import closure reaches Windows-sensitive added or removed lines. An unresolved import keeps its module even when the diff contains no Windows-sensitive line. The tier job publishes the omitted module names with the shard table. All workers still collect the whole inventory, then the Windows workers filter those two lanes before partitioning them. Assurance independently recomputes the selection, reads the force label live and requires every selected test exactly once. All observed failures still count. Linux and the other Windows lanes run as before. Main, nightly, changes to platform pins or discovery expectations, unknown decisions, the `full-ci` label and the `CI-Full: yes` trailer retain their full Windows coverage. Pin reuse still requires a complete original run. The discovery ratchet still checks its allow-list against observed outputs. If a narrowed run lacks evidence for an existing runtime key, use the full override to verify it.
- **The dashboard joins the same gate** (F20.1, 2026-10-03). `ci.yml` calls `web.yml`, whose `changes` job decides whether `web/`, the shared contract (`docs/design/dashboard-api-v1-provisional.yaml`) or `web.yml` changed (merge base for pull requests and merge groups; it fails closed). If so, `checks` runs: locked install, the contract's acceptance digest, generated-artifact consistency, typecheck, lint, the frontend tests, the production build with its mock exclusion, the demo build and the compiled browser checks. Its `result` job passes only when the checks passed, or when nothing they cover changed, and `assurance` requires it. The Python lanes never need Node, and the web jobs never need Python.
- **The gate has already caught one gap.** On its first run it found that the frozen-spec tag `aew-spec-frozen-2026-09-25` had never been pushed to GitHub. So `test_spec_pin.py::test_tagged_revision_carries_pinned_blobs` had skipped silently in every earlier CI run. The tag was pushed on 2026-09-27, and the test now runs on both OSes.
- **The nightly lane has already found one gap.** On its first run (150 steps, fault rate 0.15), seeds 1014 and 1034 failed on both OSes, and the failure was in the walk harness, not in AEW.
  - A crash after an assignment's commit point left a live implementer invocation whose credential died with the process. The walk had no model for that state.
  - AEW's behaviour was correct: it refuses a second implementer while one is live, and the Lead recovers with `aew invoke cancel` followed by a fresh dispatch.
  - Per the policy, the failure became a deterministic CLI test, `test_compositions.py::test_an_assignment_committed_by_a_crashed_process_is_recovered_by_cancel_and_redispatch`. The walk now models the recovery. The default merge-gate seeds take step-for-step identical paths before and after that change.

### Flake register

`tests/flake-register.yaml` records a test or a session, its platform scope, lane, suspected cause, owner and dated
run and job evidence. `python tools/flake_register.py check` validates the file and resolves test functions in source.
Closing an entry records the merged fix and a deterministic proof by event, fault injection or fixed order. A
recurrence or a period without a sighting does not close it. Census-only nodes and diagnostic runs do not enter the queue.

A pull request into `main` that modifies only the existing register takes the docs tier when both merge parents and
the tested register can be verified. Creation, deletion, rename, mixed changes, invalid input and unverifiable history
take full CI. Core fast and serial both compare against the base. Existing entry IDs and their evidence are retained,
and changing an open entry's lane or platforms requires a valid closure. A later recurrence can open its own entry
with a link to the earlier closure.

`python tools/flake_register.py queue` ranks open entries by distinct sightings in the trailing seven days and marks
counts of three or more. The scheduled `flake-queue` job updates a standing issue on green and red nights. It combines
committed evidence and cancelled test jobs with no-response annotations or an observed
five-minute post-cancel stall. A limit reached in setup before pytest is infrastructure. Triage can preserve new
sightings with `python tools/flake_register.py record --repo OWNER/REPO`.

The second flake PR will publish a 14-day `flake-sighting-index` artifact for a run with sightings. Its single
`sightings.json` member will contain rows with `entry`, `job`, `at`, and optional `observation`. The run ID will come from
GitHub artifact metadata. Each row will retain its original timestamp across attempts. The queue accepts indexes from
this repository's `ci.yml` runs on `main` and reports malformed archives in the issue while reading other indexes.

The queue batches check-suite reads, then fetches details for matching cancelled jobs and active jobs on cancelled runs.
It records qualifying jobs against each matching session entry. The scheduled job has Checks read access for these
queries and reports an incomplete seven-day run listing as an error.

### Coverage (register E2, M4-A)

- **What is measured.** pytest-cov records line and branch coverage of `src/aew` in the Linux pytest controller and workers for the `fast`, `integration`, `acceptance`, `regression` and `adversarial` lanes. The `serial` lane and application subprocesses run without instrumentation.
- **Where the data goes.** pytest-cov combines the workers' data into one file under the runner's temp directory, at `COVERAGE_FILE`. A passing job uploads that file as a `coverage-*` artifact. Assurance combines those files after every shard's latest attempt passes. If two successful attempts used different partitions, artifact selection can mix the partitions and report a false coverage drop. Push again for a fresh run.
- **The ratchet.** `assurance` combines every job's data and runs `tools/ci/coverage_gate.py`. It writes the total and per-package table to the job summary, and fails when total line or branch coverage falls more than 0.3 percentage points below `tests/coverage-baseline.json`. Coverage may rise freely. Raising the baseline is a deliberate commit (`--update`), never automatic.
- **The other platform's code.** A block that can only run on one OS is marked `# pragma: windows-only` or `# pragma: posix-only`, and the measurement excludes the other OS's marker (`AEW_COVERAGE_OTHER_OS`, default `windows`, so CI on Linux needs no setting). Both sides still run in their own OS's lanes; only the number ignores code that cannot run where it is measured.
- **What it is for.** Coverage points to thin tests; it is not a target to game. The ratchet keeps it from silently falling. A new test is written for a behaviour, not for a line.

### Static checks (2026-10-03, between M4-A and M4-B)

The `static` job runs on Linux, independent of the test lanes, and `assurance` requires it. The tool versions are pinned in the `lint` extra, so a new release with new rules arrives as its own reviewed change.

| Tool | What it checks | Scope and configuration (`pyproject.toml`) |
|---|---|---|
| **Ruff** | pycodestyle (`E`, `W`), including its blank-line rules `E301`–`E306`, pyflakes (`F`), bugbear (`B`), Bandit's security rules (`S`), pyupgrade (`UP`) and import order (`I`); lines up to 120 characters | The whole repository except `web/` (it has its own lint) and the dogfood fixture project. The blank-line rules are preview-only in the pinned Ruff, so `static` runs them in a second step, `ruff check --preview --select E301,E302,E303,E304,E305,E306 .`: its `--select` replaces the config's selection, so preview applies to those six alone (the config's excludes and per-file ignores still hold); being a preview run, its annotations name the rule rather than the code (`blank-lines-top-level` is `E302`; `ruff rule E302` maps them). The config itself stays non-preview, because preview is one global switch: it would also change the detection and fixes of stable rules (`S`, `F401`, `F811`, `F822`, `UP`) and name rules instead of codes in the output (review of #222). Off everywhere: `S603`/`S607` (every subprocess call passes an argv list to tools found on `PATH`; `S602`, `shell=True`, stays on) and `S101` (asserts narrow types and state internal invariants; no authority or input check is an assert). Per-file exceptions, each with its reason: tests (fake credentials, temp paths, seeded randomness), `tools/perf` (closures timed on the spot), the frozen M3 spike probes and the dogfood driver's evaluation texts |
| **Pyright** (standard mode) | Types, using the hints the code already has | `src/`, checked twice: as Linux and as Windows, so each platform's branches are checked where they run. Platform branches use `sys.platform == "win32"` directly, which Pyright narrows (an alias such as `IS_WINDOWS` it cannot) |
| **pip-audit** | Known vulnerabilities (PyPI advisories and OSV) in every installed distribution: the runtime dependencies, the test extras, the lint tools and the `eval` extra (numpy, which only the M4-H analysis on the evaluator imports) | The exact installed set (`pip freeze --exclude-editable`, so AEW itself is left out), audited with `--strict`: any distribution that cannot be audited fails the job |

- **The register rows a pull request names (2026-11-26).** On a pull request, `static` runs `python tools/register.py
  cited --base <base sha> --event "$GITHUB_EVENT_PATH"`: an open register row that the pull request's title, or the
  lead of one of its own commits' subjects, names must at its head be closed, or carry a note the change adds with a
  fixed marker: `**What remains**` for a row it leaves open, or `**Cited, not implemented**` for one it only cites
  (`python tools/register.py note <id>`). That note is the recorded escape; no flag or label skips it, and a note
  that only says "built", or an edit of the row's cells, does not pass (the operator, 2026-11-26, on rows left open
  after their work merged; the review of #598). It reads the commits, not the checkout, and leaves out merges and a
  review's finding labels (`F1`, `N4`). It cannot see a row filed after its work merged, work that never names its
  row, or a title edited after the last push; its limits are in `tools/register.py`, *Rows a change names*. Its
  expected effect: replayed over the last 100 merged pull requests, it flags 36, mostly slice pull requests on rows
  that stay open, which would each have needed a `**What remains**` note. Locally:
  `python tools/register.py cited --base origin/main --title "<the title>"`.
- **Tracker ids in `src/`'s docstrings and comments only fall.** `python tools/ci/tracker_ids.py check` counts, per
  file, the register rows, plan and stage labels, review findings and pull-request numbers in docstrings and comments
  (one regex, its kinds and exclusions in the module), against `tests/tracker-id-allowance.json`. A count above its
  allowance fails; a count below it fails until the same change lowers it (`python tools/ci/tracker_ids.py write`,
  which refuses a rise). The fast lane's `tests/unit/test_tracker_ids.py` holds the counts; `static` runs the same
  check and, on a pull request, `--base <base sha>`, which fails an allowance entry that rose against the base.
  `python tools/ci/tracker_ids.py report` prints the total and the counts per package.
- **The generated reference's counts.** `static` also runs `python tools/reference.py counts` and puts the counts in the run's summary: reported, never gating (`continue-on-error`). The reference's index is not committed (operator, 2026-11-05), so this is where each pull request's counts are measured; the fast lane's `check` gates the pages.
- **A finding is fixed, not suppressed.** A `# noqa` is allowed only for a reviewed false positive and names the rule and the reason on that line or the one above (for example the history index's SQL, whose clauses are fixed strings with bound values).
- **What the first run found and fixed:** the OpenCode client sent the server password to whatever address the server announced, now refused unless it is `http://127.0.0.1:<port>` (S310); several values that could be `None` reaching code that cannot take one (a guardrail check on a workspace without a base commit, a dependency to a unit that vanished, a role slot with no default card, a worktree sync entry with no target); closures binding loop variables late (B023).
- **Pylint is not a gate.** Run it by hand now and then for its design checks (too many branches, duplicated code); its output is advice.
- **CodeQL** (`codeql.yml`) stays the deep data-flow security analysis (tainted input reaching a subprocess or a path), which Ruff's pattern rules cannot do.

### Containment (M4-B)

- **Every Linux harness test runs contained.** The setup action installs bubblewrap and lifts Ubuntu 24.04's AppArmor restriction on unprivileged user namespaces (`kernel.apparmor_restrict_unprivileged_userns=0`), which RHEL 8 does not have. It checks that a sandbox starts before any test runs. Under the default policy, a run whose sandbox cannot start is refused, so a runner without bubblewrap fails loudly rather than silently testing uncontained.
- **The containment tests** are Linux-only and pinned as Windows skips:
  - `tests/integration/test_containment.py`: the isolation design's §12 escapes, the git-metadata confused-deputy attempts, the self-test, fail-closed launch, teardown, and a check inside the layout;
  - the residual test in `tests/integration/test_opencode_adapter.py`.
- **Tests that read pids an agent reported** translate them with `fake_harness.watch_agent_pid`. Inside a run's PID namespace, the agent sees only namespace-local pids.
- **The lab's sync and script directories** are declared writable roots in the lab's execution policy. A contained run sees a private `/tmp`, while pytest's `tmp_path` lives under `/tmp`.
- **Once per phase, a full run on the Rocky 8 host** (SELinux enforcing, kernel 4.18) from a frozen worktree. CI's Ubuntu kernel is not the target kernel.
- **Operator-assisted, on that host:**
  - the live OpenCode lane under the real per-run layout. the pinned Linux CLI is the npm package `@opencode/cli-linux-x64` at that version (the Desktop package installs whatever version is current; its bundled `opencode-cli` can also be extracted per version, without root). Point `AEW_OPENCODE_BIN` at it;
  - the user-namespaces-disabled check (`sysctl user.max_user_namespaces=0`, then restored), which must refuse launches.
  - Last run: 2026-10-03, both passed (`m4-ambiguity-report.md`, "M4-B as built").

### Failure and merge-blocking policy

- **A merge also needs a clear independent review** at the same head commit ([`AGENTS.md`](../../AGENTS.md), rules 1 and 4).
- **Red `assurance` means no merge.** The operator described the old pattern on 2026-11-13 as “shrug rerun it and hope it reoccurs”. A re-run never closes a failure. A failure closes only by a fix that cites its bundle, or by a register entry that names its cause and its fix PR. Re-runs are allowed only for: (a) ruling out runner infrastructure; (b) the registered-flake re-run (G3 D6), which may turn a job green, while the entry stays open and gains a sighting; (c) the evidence re-run (G3 D7), which never turns a job green. A bundle that doesn't name the cause is a defect in the evidence mechanism, fixed with a matrix row in the same PR as the fix. When investigating lost evidence, check the downloaded artifact.
- **A test that hangs fails by name.** CI's lane and `core` steps pass `--test-timeout 600` (`tests/helpers/watchdog.py`), which is also its default for a local run (`bounds.TEST_TIMEOUT_S`, pinned in `test_ci_tools`; `--test-timeout 0` turns it off, as under a debugger). Every polled wait names a bound declared in `tests/helpers/bounds.py`, never a literal number; a wait on start-up or admission names `bounds.WATCHDOG`, the time left to the test's limit, so it never adds a tighter deadline of its own, and on Windows it still fails by name, just after the watchdog's dump. A test still running after 600 s gets every thread's stack written to a dump file beside the lane report, which is uploaded even when the job fails. On POSIX a `SIGALRM` then raises inside the test, so it fails in place with the stack in its report, and the shard carries on. Windows has no `SIGALRM`, so there the stack is only recorded and the test runs on. The limit sits well above the slowest recorded test (about 325 s), and a test growing towards it is a regression to find, never a reason to raise it. Before this, a hung test held its job until GitHub cancelled it at 30 minutes. A cancelled job writes no lane report, so the run named nothing: nine Linux integration jobs ended that way between 2026-10-06 and 2026-10-08. The one found was the dashboard control channel's `close`, which waited forever on a wake connection that the serving thread would no longer accept (fixed with a bounded wake).
- **A hang or a deadline leaves an autopsy** (the hang-and-flake diagnosis plan, G3a). Every pytest step in every workflow also passes `--session-deadline`, below its job's `timeout-minutes` with `bounds.JOB_MARGIN_S` to spare (`tests/helpers/bounds.py`; the plan requires at least 3 minutes, and `test_ci_tools` pins that), so a session ends itself, keeping its evidence, before GitHub cancels the job and nothing is written. Each such job's first step also sets `AEW_JOB_DEADLINE`, its original test budget after the job starts, which caps every session in the job, so sessions that run one after another (`core`'s fast and serial lanes, a loop of serial runs) all end in time. Under xdist the deadline is absolute: each worker collects and exits at it, and the lanes run with `--max-worker-restart 0`, so a crashed worker now ends the run instead of being replaced (a crash is evidence). The session's processes are its own job object on Windows and a subreaper with (pid, start time) on Linux, and a sentinel outside them ends them if the controller is wedged or dies without finishing; nothing of this exists without `--session-deadline`. On a failed setup, call or teardown, a watchdog fire, or a deadline, `tests/helpers/autopsy.py` writes `<hang dir>/autopsy/<test>/`. Ordinary failures keep bounded text and process evidence. Watchdog, deadline and marked-test autopsies also keep every thread's stack, the processes under the test, each helper child's periodic stacks, uncaught exceptions and output (`tests/helpers/childdiag.py`), the flight recorder (`tests/helpers/flight_recorder.py`), who holds the files of the last failed I/O, and a copy of the test's `tmp_path`. It writes only through `harness_diagnostics` (redacted, capped, never `.json`), and `check_assurance` and `update_durations` skip the `autopsy` directory as well. The lane action publishes scanned evidence after an unsuccessful test or collection step. Lane-report JSON is uploaded separately under `if: always()`. A failed test's `tmp_path` stays kept by pytest's default retention (the last 3 sessions). Every bound nests, pinned in `tests/unit/test_ci_tools.py` (`tests/helpers/bounds.py`): inner helper bound < scenario bound < `--test-timeout` < `--session-deadline` < the job's timeout.
- **A step lasts until its output closes, and a job at its timeout uploads nothing.** So ending in time comes first, and the sentinel doesn't take `session-finished` for the end: it ends a controller that hasn't exited a margin later (`stuck-after-finish`) and whatever of the session then still runs a margin on, since a child holding the step's output keeps the step open after pytest has exited 0 (`left-running`). The controller's last act freezes its heap (`gc.freeze`), so interpreter finalization's collections never walk what a serial session kept, and the assurance check names a `stuck-after-finish` as a problem of its own, the one autopsy file the reports-only bundle carries (register E3, the nightly's reference shards of 2026-11-17 to 11-22). A thread of its own ends the set if collecting evidence hangs (`sentinel-backstop`). A hang in native code holding the GIL stops the Python threads that would describe it, so `faulthandler`'s timer writes the stacks (`*-deadline-stacks`, `controller-after-finish-stacks`). What this can't do: end a process stuck in a kernel wait, or survive a dead runner. On Linux the set is a snapshot, so a child started as the controller exits can be missed. On Windows a test whose own timeout comes first has that one timer, so its stacks are written then, to the watchdog's file, rather than at the deadline.
- **On Windows, a venv's `python.exe` hides process leaks.** It's a launcher that keeps its child in a job with `KILL_ON_JOB_CLOSE`, so a leftover child dies as the session exits. CI runs the interpreter itself, in a job with no such flag (the session prints its nesting: `in an outer job, limit flags ...`), and the same child survives there. A local run through the venv can't show a leak that CI would see: use the base interpreter, as `test_a_child_left_holding_the_steps_output_after_a_clean_session_is_ended_and_named` does, and that test fails if it gets the launcher's nesting.
- **A failed harness test keeps its evidence.** When a test that created a `HarnessLab` fails, its report gains an `aew harness runs` section (`tests/helpers/harness_diagnostics.py`): each run's recorded status, what an observer sees (`observed_status`), its reason, the heartbeat's age and the tail of `supervisor.log`, `events.jsonl` and the fake agent's log and transcript. The same files, redacted, are copied as `.txt` to `harness-runs/` beside the lane report, which CI uploads even when the job fails (never as `*.json`: the assurance tools read every `*.json` there as a lane report). A missing transcript step names the run's state too. Before this, a Windows failure on 2026-10-09 said only "no transcript step 2": the run directory that would have told a stalled supervisor (`lost`) from a crashed one was deleted with the test's `tmp_path` (register E3).
- **Never mark a test xfail or skip to get green.** Changing `platform-skips.yaml` is a reviewed decision that names the platform that covers the test.
- **A nightly failure opens or updates a `nightly-failure` issue.** A scheduled job that times out ends `cancelled`; on a scheduled run that counts as a failure too, and the issue names each job's result. Triage it before the next merge to `main`. A reproducible failure becomes a deterministic regression test.

## 4. Platform responsibilities

| | Linux (Python 3.11: Rocky 8 / SPT wheelhouse target) | Windows (Python 3.13: developer workstation) |
|---|---|---|
| Runs | Everything, harness runs contained (bubblewrap) | Everything except the pinned POSIX-only and containment tests |
| Only here | pty operator takeover (AT-4b), executable-bit and symlink sync (review M6), filesystem containment and PID-namespace process ownership (M4-B) | `CREATE_NO_WINDOW` process launching; AT-1's in-process terminal substitute; Windows file-replace retry paths |
| Nightly extra | Python 3.13 | Python 3.11 |

**Linux runner image: pinned to `ubuntu-24.04`** (operator, 2026-11-01: "Pin 24.04, qualify 26.04"). GitHub moved `ubuntu-latest` to ubuntu-26.04 on 2026-11-01 (bubblewrap 0.9.0 to 0.11.1). There, `test_host_pid_reads_the_runs_namespace_level_and_never_guesses` (`tests/integration/test_containment.py`) cannot create a nested PID namespace inside the sandbox and skips, and `assurance` fails because the skip has no Linux pin. It skipped on 3 of 3 `main` runs on 26.04 (41321796244, 41322315720, 41324427403) and on 0 of the 47 before them on 24.04 (last: 41320665062). The skip is not pinned on Linux, because that would drop the PID-namespace coverage this column owns. So every Linux job's `runs-on` names `ubuntu-24.04`. Matrix `os` stays `ubuntu-latest` as a label, because job names (`core (ubuntu-latest)`), `tools/ci/shard_plan.py`'s `PLATFORM_OF_OS`, `--runner ubuntu-latest:3.11` and `cost_record.py`'s budget all key on it, and matrix jobs map it with `${{ matrix.os == 'ubuntu-latest' && 'ubuntu-24.04' || matrix.os }}`. `tests/unit/test_ci_tools.py` checks that every Linux job in every workflow runs on the pinned image. The pin holds until 26.04 is qualified: nested PID namespaces work under its bubblewrap, and a `main` run there is green. The runner-minutes report (`cost_record.py`) keys on the runner's own label, so from this change it reads `ubuntu-24.04`.

Platform-specific tests use `skipif` with a reason naming the platform semantics they need, and are pinned in `tests/platform-skips.yaml`. `tools/ci/skip_pins.py` reads the source for a skip with no pin and a pin with no test, in the fast lane and the `static` job, so most of these fail in a run's first minutes; `assurance` remains the check of what actually skipped, including what the source can't show (its docstring lists that). No test may appear on a desktop: CLI test processes run with `CREATE_NO_WINDOW` on Windows and `start_new_session` on POSIX.

## 5. Concurrency: what may run in parallel

- **Serial: never parallel.**
  - The `serial` lane runs in its own step with `-p no:xdist`.
  - A `serial` test collected by an xdist worker **errors** with instructions; it is never silently deselected.
  - Add `serial` when timing, real-process concurrency, lock contention, terminal interaction or a wall-clock deadline is itself the property.
- **Everything else may run under pytest-xdist**, within one CI job or locally, because isolation is demonstrated:
  1. Each test owns its `tmp_path` repository, `.aew` control store, lock files and worktrees. Nothing in `src/` or `tests/` touches HOME, the global git config or shared paths.
  2. Environment changes go through `monkeypatch`, and xdist workers are separate processes.
  3. Deterministic `AEW_FAULT` injection points are code locations, not timings.
  4. **Enforced every run.** An autouse fixture fails any test that leaks an `AEW_*` or `GIT_*` variable or changes the working directory. The controller's **isolation guard** fails the session if the AEW checkout or the session's global git config changed.
  - **No test writes to the enclosing repository** (`tests/helpers/git_isolation.py`). When `tests/conftest.py` is imported, in the controller and each worker, the variables that redirect git are cleared, `GIT_CEILING_DIRECTORIES` stops git walking up into the checkout, its parent or the temp root, and `GIT_CONFIG_GLOBAL` points at a file of the session's, which gives a commit with no identity of its own a test identity. A test's own `env=` for its own child still works. A cwd exactly at the checkout still reaches it, so tests can read it. A test's default cwd is the checkout, so a `git config` with no `cwd=` still writes to the shared file: nothing prevents that, and only the tripwire catches it, for its exact keys.
  - **The tripwire is the backstop.** One check for the run, in the controller, as its own plugin: it fails the session and names what changed. Other sessions share this `.git`, so it never compares refs or configuration wholesale. It fails only on `core.bare`, `core.worktree`, `user.name` or `user.email` changing (the user's own files too), this checkout's own HEAD changing, a new or moved branch or lightweight tag whose tip a test identity committed during this run, and a new worktree in a test's temp directory. The module's docstring lists what it does not see. The test identities are a closed set, `TEST_IDENTITIES`, without AEW's own run identities, and a test pins it against every address on a line of the tests and tools that holds `user.email` or `_EMAIL`: a new one there fails. Its report says not to repair: stop and tell the Lead or the operator.
  5. **Re-proven daily.** The nightly `reference` job runs the entire suite with no xdist on both OSes, split into duration-balanced serial shards (§11) whose aggregate proves every collected test ran exactly once.
- **Coarse parallelism comes first.** Lanes are separate GitHub Actions jobs, on separate machines. Within a lane job, `-n auto --dist worksteal` uses the runner's vCPUs and never oversubscribes them. Timeouts (CLI 180 s, lock 60 s) are sized for the serial run and are not raised to hide contention.
- **Windows runner configuration.** Microsoft Defender exclusions for the test paths were A/B-measured and are **not used**. Summed Windows pytest time was 1037 s and 1202 s with exclusions and 1131 s without, which is within runner noise, and the exclusion step added ~9 s of setup per job.

## 6. Fixtures and process isolation

- **Use the real `aew` CLI in a separate process** whenever the process boundary is part of the property: acceptance scenarios, authority and credential checks, exit codes and error payloads, crash and recovery by a fresh process, and role drivers acting through launch contracts (`tests/helpers/aewflow.py`).
- **Use the in-process Engine API** (`aew.engine.api.Engine`) for new tests that need only deterministic engine semantics and gain nothing from another interpreter. The walk does this and stubs only the operator-terminal channel.
- **Keep the process boundary where it is the property; setup may run in-process** (CI redesign P3, adopted 2026-10-06, [design](../design/ci-redesign-design-v0.2.md); register E42). This replaces the earlier rule "do not convert existing process-bound tests for speed":

  > A test keeps a real process boundary for the steps whose property is that boundary: the step under test, crash and fault injection, credentials and terminals, harness custody, and acceptance scenarios. Setup that only brings a project to a starting state may use the in-process driver.

  The harness's `Project.lead()` still reads the revision through a `lead show` subprocess where post-crash recovery by a fresh CLI process is the property. A setup helper moves to the in-process driver only under the design's constraints: the driver's isolation invariant, proven by its own tests, and one semantic-equivalence oracle showing the helper builds the same starting state both ways. The default stays subprocess.
- **Every test gets its own repository and project** (`make_git_repo`, `sample_project`). Under P3 a starting state may come from a snapshot: an immutable template built once per worker from a declared, checked snapshot-safe (quiescent and relocatable) state, with each test working in its own independent copy, and never where building the repository is the property under test. Until E42 builds it, every test builds its own. (The earlier figure of setup at ~7 % of runtime is out of date: the redesign measured 57 % in the slowest scenario files, 84 % in the queue tests.)
- **Duplication is kept to what is required or beneficial** (the operator, 2026-11-24; register E363). Isolation a test needs (its own repository where it mutates one), parallel shards and independence that proves something stay. Any other expensive setup a test module reads but never changes (a parsed source tree, a rendered document, a loaded schema) is built once per process through one owner, `tests/helpers/shared_setup.py` (`once`), or a session-scoped fixture, and is read-only to its consumers. **The module heap guard enforces it** (`tests/helpers/module_heap.py`): a test module that keeps more than its budget of allocated memory blocks (`module_heap.BUDGET_BLOCKS`, whose comment gives the figure and its reason; the module's docstring gives the measure's limits) fails, at import in every session and lane (its collection errors, naming it), and after its tests in a serial session (the session fails at its end, naming it). Shared setup and session fixtures are never charged to the module that asked first.

## 7. Caching

- **Cached:** pip's downloaded wheels (`actions/setup-python` `cache: pip`, keyed on `pyproject.toml`), and since 2026-11-10 the bubblewrap package Linux jobs install. Dependency resolution still runs every time.
- **Bubblewrap is a pinned package, cached** (`setup-aew`; the operator, 2026-11-10). A healthy Linux setup took 19 to 20 s at the median, about 7 s of it `apt-get update` and the bubblewrap install, and about 5 s pip (CI and nightly runs on `main`, and the last 40 pull-request runs, to 2026-11-10). But on 2026-11-10 the Ubuntu mirror stalled that apt step for 12 to 34 minutes in at least six Linux jobs, which then timed out or were cancelled before any test ran. So:
  - **One version.** `BUBBLEWRAP_VERSION` in `.github/actions/setup-aew/action.yml` is what the pinned image's archive gave on 2026-11-10. The cache key is `aew-bubblewrap-<release>-<architecture>-<version>`, and the install refuses a package that isn't that name and version, so a warm job always runs the binary a cold job would download.
  - **A warm job never touches the mirror.** It restores the `.deb` and installs it with `dpkg`. Its only dependencies (libc, libcap, libselinux) are on the image.
  - **A cold job is bounded.** On a miss it runs `apt-get update` under a 180 s limit and `apt-get download bubblewrap=<version>` under 120 s, then saves the package under the key. A stalled mirror fails the job in minutes, naming the stall; nothing is retried. If the archive has dropped the version, the error names the line to bump.
  - **Where the logs show it.** On a miss, the step `Cache miss: bubblewrap's pinned package from the archive, bounded (Linux)` runs and prints `bubblewrap cache miss: downloading <version>`. On a hit, the restore step prints `Cache restored from key: aew-bubblewrap-…` and both cache-miss steps are skipped. A pull request reads `main`'s entry, so only a new version, or the first run after this change, misses.
  - **pip is not cached further:** its wheels are cached already, and it never stalled in that period. Caching the installed packages would freeze the unpinned ranges, which a cold install would resolve afresh.
- **Never cached:**
  - virtualenvs: the dependency ranges are unpinned, so a cached venv would freeze versions silently;
  - `.pytest_cache`: CI runs `-p no:cacheprovider`, so nothing like `--lf` can change selection;
  - any `.aew` control state, fixture or temporary repositories, worktrees, or lane reports.
- **Shard-balancing durations are cached, from `main`'s green push runs** (register E44, since 2026-10-23). Durations affect only balance, never which tests run, and assurance proves every test ran exactly once whatever they say.
  - **The history.** Each push to `main` whose assurance envelope is complete (every test ran once and passed) adds its lane reports to a rolling history in the Actions cache (`update_durations.py --history`). Each test keeps its last five durations, so one slow runner moves nothing, and a re-run of a run already in the history adds nothing. The history also keeps the lane each test ran in, each platform's xdist workers, each lane's time outside its tests, and how much of the job's deadline its sessions started with.
  - **Overlapping push runs lose samples, never correctness** (review of #277, F2). Push runs on `main` can overlap, since each merge gets its own (§3). Each saves the history under its own key, and a run restores the newest save, so the last save wins. When N runs restore the same history before any of them saves, N-1 runs' reports are lost. When an older merge's run saves last, the history holds that tree's tests and lanes until the next green push run, so a newer merge's new tests are sized from the committed table meanwhile. The history only balances shards, and the committed counts stay each lane's floor, so the cost is at worst a lane sized short for a run or two.
  - **It never fails a run.** A history that cannot be read, or is not of a history's shape, is set aside, and the next green `main` run starts a new one from the committed table. The steps that update and save it cannot fail the gate, and one the update could not write is not saved.
  - **Every run uses it.** The `tier` job restores the newest history and computes the run's table: each test's median, and each lane's shard count as the history sizes it (§8). It uploads that table once (`shard-durations`), and every lane job balances on it, so all shards of a lane cut the same partition.
  - **It does not expire.** GitHub removes a cache entry nobody has read for seven days, so a week with no CI run would lose it. The nightly reads it every night and never saves one.
  - **`tests/durations.json`** is committed: a run's table as `shard_plan.py` writes it, with each lane's count (the first was sized from `main`'s run 39900909868 as a first history would be). It is the seed a missing history starts from. When a run has no usable history, it balances on this table and gives each lane twice its count (a count above the tripwire, `shard_plan.MAX_SHARDS`, counts as the tripwire, as it does with a history), so a stale table cannot time a run out unless a lane has more than doubled since it was refreshed. Each lane's count there is also its floor (§8). Every run with a history warns when the copy falls behind: a lane that needs more shards than it gives, or a table that knows under 90% of the history's tests. To refresh it, copy a green `main` push run's `shard-durations` artifact over it in an ordinary pull request: the warnings say when, and no automated pull request opens one (the operator's ruling on CRD-13, 2026-10-23). Local runs read it too. The nightly's `reference` shards use it as a fallback and balance on nightly timings when available (§11).

## 8. Runtime budgets

| Feedback loop | Budget | Measured (2026-09-27) |
|---|---|---|
| Targeted local run (one lane, `-n auto`, 16-thread Windows workstation) | 1–3 min | 55 s (integration) to 111 s (regression) |
| Local full run (`-n auto -m "not serial"` + `--lane serial`) | ≤ 5 min | 268 s (260 s parallel + 8 s serial lane) |
| First CI signal (`core`, Linux: frozen-spec pin + unit + serial) | ≤ 3 min | 29–32 s (Windows `core`: 71–123 s) |
| Full PR / merge assurance (first job created to `assurance` done) | ≤ 15 min (target 10) | **279–325 s** over 3 runs (383–409 s while sharing the 20-job concurrency limit with a nightly run) |
| Nightly | ≤ 90 min | first validation run: Linux jobs 98–1190 s; Windows jobs 196–1106 s, plus the Windows serial `reference`, the long pole, at 2675 s (~45 min). **Over budget since 2026-10-01:** that job took 76 min on 2026-09-30, then hit its 90 min job timeout three nights running, while the Linux one grew from 41 to 62 min. Its timeout was raised to 150 min so the nightly would finish. E26 then split the job into serial shards, each under a 60 minute timeout (the timeout is never raised again: a shard that nears 45 minutes gets another shard, `of` in the matrix). The current reference job sizes its serial shards from its own run history (§11). |

Every job with a session deadline had its timeout raised by exactly that clearance when the deadline arrived (G3a, 2026-10-12), so no job lost test time to it; `test_ci_tools` derives each from its timeout before G3a (`PRE_G3A_TIMEOUT_MIN`, the one table of them) and `bounds.py`.

Before and after:

| | Before (`0daf11f`, one serial job per OS, push + PR both ran) | After (12 jobs, xdist within lanes) |
|---|---|---|
| Longest Windows job | 2656–2781 s (pytest 2623–2752 s) | 267–313 s |
| Longest Linux job | 976–1037 s (pytest 967–1028 s) | 197–224 s |
| PR wall clock | ~46 min, and the run was duplicated by the push trigger | ~5 min |
| Runner minutes per PR commit | ~124 (2 × ~62) | 31–35 |
| Local Windows, whole suite serially | 1499 s (per-test sum; 552 tests) | 1520 s (602 tests: 597 passed, 5 pinned skips, the same outcomes as the parallel run) |

Through M2 the longest jobs were the Windows `adversarial` lane (the M1 walk's 5 seeds on 4 workers, 140–280 s per seed depending on the runner; the M2 hierarchy walk adds ~50 s) and the Windows `acceptance` shards (M2's AT-13 alone is ~300 s there); at `b542ee3` (2026-10-07) they are the Linux `integration` and `regression` shards (1207–1262 s each), with Windows `adversarial` and `acceptance` at 280–335 s. Since M2 the lane jobs are: Linux integration 1, acceptance 1, regression 2, adversarial 1; Windows integration 2, acceptance 2, regression 3, adversarial 2 (14 lane jobs, 17 with `core` and `assurance`, sized from the first two M2 CI runs); since M4-D3 Linux integration is 2 (one shard reached 29 of its 30 minutes on `main`, and the queue tests took it over); since M4-D5 Windows integration is 3 (a shard of 2 ran out its 30 minutes once checks-mode validation's tests were added); since 2026-10-06 integration is 3 on both platforms (with the typed Lead surface's and the dashboard's tests, every shard of 2 ran 24 to over 30 of its 30 minutes); since 2026-10-07 Linux integration is 5, Linux regression 4 and Windows integration 4, with `tests/durations.json` refreshed from the full `main` run at `b542ee3` (on a good runner Linux integration and regression shards took 19 to 20 minutes, so a slower runner timed out at 30, five times in two days; each shard is now about 12 minutes on a good runner, inside 30 at the 2× runner variance; the lasting fix is the redesign's P3 and P4, E42 to E44). The durations came from that run's parallel lane reports, not the nightly `reference` reports §7 then preferred, because the nightly had not succeeded since 2026-10-04; xdist contention and Linux coverage inflate their times roughly evenly, so balance is unaffected. Runner-to-runner variation is up to 2× for CPU-bound jobs.

**Since 2026-10-23 the `lanes` job's shard counts are computed for every run, not written by hand** (`tools/ci/shard_plan.py`, register E44). **Since 2026-11-07 `core`'s are too:** it runs the fast and serial lanes in every tier, one job per shard of each, sized by the same rule against its own deadlines (`--session-deadline 1200` in a job of `AEW_JOB_DEADLINE` 1200 s), with the serial lane estimated on one process. Before, `core` was one job per runner that ran the fast lane and then the serial lane under one deadline, and nothing sized it: from 2026-10-30 to 11-07 `main`'s Linux `core` job took 926 s at the median and 1178 s at p90 of its 1200 s, the fast lane's test time grew from 1244 to 1805 s on comparable runners in a week, and on 2026-11-07 a slow runner passed all 7,898 fast-lane tests and left the serial lane no time. A job's setup, which the budget subtracts, is the least any lane of the platform measured: the history from before has the serial lane starting with only what the fast lane left, a wait that would otherwise read as setup. Before that, the counts had been set by hand from one measurement and left there. From 2026-10-12 the slowest Windows integration shard took 26 to 28.6 of its 30 minutes on almost every full run, and a runner a third slower timed it out (2026-10-23).
- **The rule.** Each lane on each platform needs the fewest shards whose slowest shard fits on a runner twice as slow as the history's (the 2× variation above). On that runner the job's setup stretches too: the session must end by its own deadline and by the job's, which counts from the job's first step. The `tier` job computes it from the history (§7).
- **The estimate.** A shard is estimated as `lanes.partition` cuts it, with the same weights:
  - its tests' median seconds over the platform's xdist workers, or its longest test if that is more;
  - plus the lane's measured time outside its tests (collection, worker start, an uneven tail), the median of its kept runs.
  The setup is the job's deadline less what was left as the lane's sessions started, the median of its kept runs; until a lane has one, the slowest measured (`shard_plan.DEFAULT_SETUP_S`).
- **What grows the counts.** A lane that grows past its budget gets another shard on the first run after a green `main` run has measured the growth. So a pull request's new tests count toward the sizing once the first green `main` run after its merge has measured them.
- **The floor.** A run never gives a lane fewer shards than `tests/durations.json` does. A pull request that moves a lot of test time into one lane at once raises that lane's count there, so its own run fits before `main` has measured it.
- **Reported, never gating** (E51). Each run's summary lists each lane's count, what the history needs, the committed count, the estimate and the budget. It warns in these cases:
  - a single test longer than the budget;
  - a lane that would need more than 16 shards;
  - a full run that needs more than the account's 40 concurrent jobs;
  - a lane whose need is above its committed count, or a committed table that knows under 90% of a platform's tests: copy a green `main` run's `shard-durations` over `tests/durations.json` (§7);
  - no usable history, so each lane runs twice its committed count.
  The first three mean the suite is outgrowing sharding, and shared setup (E42) or one build of each module fixture (E52) is due.
- **The cost.** The counts are in `tests/durations.json` (`shards`). At `a3b33e3a` (2026-10-23) they came to 24 lane jobs against the 22 set by hand, with every shard estimated at under 14 minutes on the history's runners.

Do not move a slow lane to nightly.

## 9. Classifying a new test

1. Put it in the directory that says what it is:
   - `tests/unit` for in-process logic;
   - `tests/integration` for real git and/or the CLI;
   - `tests/regression` for a reproduced defect or composition, including review probes, which are preserved unchanged.
2. Add `acceptance("<id>")` if it is (part of) an acceptance scenario, and list it in `acceptance.md`.
3. Add `serial` if timing, real-process concurrency, lock contention, a pty or a wall-clock deadline is the property.
4. Add `exploratory` if it is seeded exploration whose budget can grow. Give it env knobs whose defaults are the merge-gate budget.
5. A new directory or lane needs a rule in `tests/helpers/lanes.py`, a unit test in `tests/unit/test_lanes.py`, a CI matrix entry, and an update to §2 of this document.
6. If it needs a platform, use `skipif` with the reason and pin it in `tests/platform-skips.yaml`.
7. Engine invariants live in `tests/helpers/invariants.py`; extend them when a new state appears.

## 10. Local commands

- **CI is the matrix** (Linux and Windows, sharded, with a coverage ratchet). Locally, run the tests you touched and
  their neighbours, then push. A full local run is for risky engine changes only.
- **Run long suites from a separate worktree** at the commit under test, so the checkout you edit stays free. Do not
  edit a checkout while its test run is in progress.

```bash
pip install -e ".[dev,parallel]"                       # parallel = pytest-xdist (optional)
pip install -e ".[eval]"                                # numpy, for the M4-H analysis tests (CI installs it everywhere)
pip install -e ".[lint]" && ruff check .                # static checks, as the `static` job runs them
ruff check --preview --select E301,E302,E303,E304,E305,E306 .   # the blank-line rules (preview-only), its second Ruff step
pyright --pythonplatform Linux && pyright --pythonplatform Windows
pip freeze --exclude-editable > installed.txt && pip-audit --strict --no-deps --disable-pip -r installed.txt
python -m pytest -q                                     # everything, serially (always valid)
python -m pytest --lane fast -q                         # seconds: unit + frozen-spec pin
python -m pytest --lane regression -n auto -q           # one lane in parallel
python -m pytest -n auto -m "not serial" -q && python -m pytest --lane serial -q   # full, fast
python -m pytest -m acceptance -q                       # all acceptance scenarios
COVERAGE_FILE=/tmp/aew-cov/.coverage python -m pytest --cov --cov-report= -n auto -m "not serial" -q
python tools/ci/coverage_gate.py /tmp/aew-cov --baseline tests/coverage-baseline.json   # report and check the ratchet
# On Windows, also set AEW_COVERAGE_OTHER_OS=posix, and keep COVERAGE_FILE outside the checkout.
AEW_WALK_SEEDS=4242 AEW_WALK_STEPS=150 python -m pytest --lane adversarial -q     # reproduce a nightly seed
AEW_LIVE_OPENCODE_MODEL=<provider/model> python -m pytest --live tests/live -n 4 -q   # live lane: real OpenCode (AEW_OPENCODE_BIN), a keyed paid model approved for the run
python -m pytest --live tests/live/test_opencode_acceptance_live.py -p no:xdist -q   # AT-14..AT-17 on real OpenCode
AEW_LIVE_RESULTS=trials.jsonl python -m pytest --live tests/live/test_opencode_model_live.py -p no:xdist -q   # unscripted: also AEW_LIVE_PROVIDER_KEY_ENV (costs money)
AEW_LIVE_ROUTING=implementer=openai/gpt-5.6-luna AEW_LIVE_PROVIDER_KEY_ENV=OPENAI_API_KEY \n  python -m pytest --live tests/live/test_opencode_model_live.py -p no:xdist -q   # paid models, per role (costs money)
AEW_LIVE_LEAD_SKILLS_MODEL=<provider/model> AEW_LIVE_PROVIDER_KEY_ENV=<VARIABLE> AEW_LIVE_RESULTS=lead-skills.jsonl \n  python -m pytest --live tests/live/test_lead_skills_live.py -p no:xdist -q   # the Lead's skills (E161): the listing needs no model; the model test costs money
```

The paid dogfood (M3 step 9) is not a test lane. It is an evaluation with its own driver, fixtures, hidden tests and pre-registered rubric in `eval/m3/dogfood/` (see its README), reported in `m3-dogfood-report.md`.

Seeds and budgets are controlled by these environment knobs; the defaults are the merge-gate values:

| Knob | Default |
|---|---|
| `AEW_WALK_SEEDS` | 11,23,37,41,53 |
| `AEW_WALK_STEPS` | 60 |
| `AEW_WALK_FAULT_RATE` | 0.08 |
| `AEW_HWALK_SEEDS` | 7,19,31,43,59 |
| `AEW_HWALK_STEPS` | 80 |
| `AEW_HWALK_FAULT_RATE` | 0.06 |
| `AEW_RACE_WRITES` | 50 |
| `AEW_CRASH_SEED` | 20260925 |
| `AEW_CRASH_ITERATIONS` | 200 |

## 11. Nightly lane

| Job | What | Why |
|---|---|---|
| `reference-plan` | `shard_plan.py --reference`: each OS's shard count, the fewest whose slowest shard's estimate is at most the 45-minute rule over the platform's allowance (`reference_allowance`: the largest measured-over-estimated ratio of any of its shards over the last five nights, between 1.09 and 2; about 1.55 before a night is measured), from the nightly's own history of its reference shards (cache `reference-durations-`), never more shards than the account's 40 concurrent jobs leave beside the nightly's others; with no history, the jobs the account's 40 concurrent ones leave beside the nightly's others, split by `tests/durations.json`'s minutes | The rule since E26: grow the count when a shard nears 45 minutes, never the timeout. The merge gate's history cannot size a serial shard: its xdist workers (and coverage on Linux) put the suite at 1.4× (Windows) and 2.8× (Linux) its serial time. Static counts (Linux 4, Windows 8) ran out on 2026-10-26 and 10-28 |
| `reference` | Linux Python 3.13 and Windows Python 3.11. Whole suite, serial (no xdist), both OSes, in the shards `reference-plan` sized (`--shard k/N`, balanced on its one table, each under its timeout before G3a (`PRE_G3A_TIMEOUT_MIN` in `tests/unit/test_ci_tools.py`) plus the session deadline's clearance) | Checks the alternate Python version on each OS and measures each test's serial time |
| `reference-assurance` | `check_assurance.py` over every `reference` shard's lane report, with `--require linux,win32`, and a check that every shard's job succeeded; then each shard whose session passed joins the reference history, and so do the finished tests of a shard the deadline ended (`update_durations.py --passed-only --partial`) | The shards together are the unsharded run: a shard that did not run, did not upload or failed fails this job, never a silently smaller green nightly (E26). A red night still records its green shards |
| `walk-extended` | 3 blocks × 6 rotating seeds per OS for both walks, 150 steps, fault rate 0.15 (hierarchy walk: 250 steps, fault rate 0.12) | More adversarial sequences and crashes |
| `race-repeat` | Serial lane ×10, then 200 racing writes per writer | Heavier race and kill repetition |
| `crash-extended` | 2000 randomized store crash iterations, seed = run number | Larger randomized crash counts |

`race-repeat`'s and `crash-extended`'s sessions run in one process with no shard, so the shard sizer does not size them. Their `--test-timeout`, `--session-deadline` and job deadline are pinned to fit the recorded time of the tests they run (`tests/durations.json`), with a cold start and a margin, and so that a hang anywhere in a pass fails by name before its session ends (`tests/unit/test_repetition_fit.py`, register E75). When the pin fails, first find which tests grew against the record. For a test that got slower, find why: a slower test is a regression to find, not a budget to raise. Raise the budget to what the pin prints only for growth that new tests bring. The pin sees tests' time only, not collection time.

**Code scanning** (`.github/workflows/codeql.yml`) runs CodeQL for Python, GitHub Actions and JavaScript/TypeScript (the dashboard, since F20.1) on pull requests, on pushes to `main` and weekly. It is not part of `assurance`. It replaces GitHub's default setup so that `eval/` can be excluded (`.github/codeql/codeql-config.yml`): those are research and evaluation scripts the operator runs by hand, whose path and command findings are their intended use (PR #5 triage).

## 12. Known cost drivers and follow-ups

- **CLI subprocesses dominate test time** (about 80 % when measured for M2). Then, a read-only `aew` call cost about 250 ms, including about 65 ms of pure-Python YAML parsing of `control.yaml`. M3 step 7 changed the persistence core: YAML now goes through libyaml where PyYAML has it (`aew doctor` reports which), and identical control-state bytes reuse their parse within a process. The bare CLI floor is now about 0.1 s (`m3-performance.md`). The remaining cost is linear in `control.yaml`'s size, which ADR-0011 addresses before M4.
- **The M1 walk re-parses `control.yaml` for every harness query** (~40 times per step). The M2 hierarchy walk caches the parsed state by the file's identity, which cut a seed from 150–320 s to ~20 s with step-for-step identical paths; applying the same harness change to `test_composition_walk.py` is a separately reviewed change to an M1 regression file.
- **Coverage is measured on Linux only in the merge gate.** Windows-only code (process jobs, the console, file-replace retries) runs in the Windows lanes but is not in the number. **Decided (operator, CI redesign P5.2, 2026-10-06):** Windows coverage moves to the nightly `reference` run, combined with Linux there, not into the merge gate, where it would roughly double the Windows lanes and time out integration (measured on PR #69). It is a placement for today's cost, revisited after P3 (register E23, to build).
- **Cost is reported by the gate, never gated** (CI redesign P4, E43 and E45, built 2026-10-07). `assurance` writes the cost record (`tools/ci/cost_record.py`) as a job summary and the `cost-record` artifact: queue delay, end-to-end wall clock and runner-minutes from the run's jobs; pytest time per lane and shard; the slowest 20 tests with each one's share of its lane and its `aew` calls (the lane report's `cli_calls`, counted by `conftest.run_aew`); the share of collected tests in `tests/durations.json`; and, on a pull request, the cost of the tests in the test files it changes. CI-health findings are warnings: a test job over 20 minutes warns and over 25 is a violation, as is a test over 25% of its lane's time or a fast-lane test over 30 s. A test job whose sessions used more than half of its job deadline (`AEW_JOB_DEADLINE`, read from `ci.yml`) warns: on a runner twice as slow it would not finish, the rule `shard_plan.py` sizes every shard by, so it reads what each job actually used against what the sizing expected (before `core` was sized, 2026-11-07: every fast-lane test passed and the serial lane ran out of time). Each job's timeout (`ci.yml`) stays the only hard bound, and the record's own step cannot fail the gate. It was built after a 648-second test ran in the Linux fast lane, against §8's 3-minute budget, until it timed the job out ([investigation](../research/ci-cost-detection-investigation-2026-10-06.md)). Still to build: refreshing the durations from the record (E44) and repeated violations on `main` opening an issue (E47).
- **Windows serial tests got slower on 2026-10-05, and only there** (register E52). In the nightly `reference` run the same tests take 1.75 to 1.9 times as long on Windows from that night on as on 2026-10-04 (502 tests: 103 to 193 test-minutes), with the same runner image and Python, and with no trend through a session. The Windows PR lanes at the same commits rose only 3 to 14 %, and Linux's `reference` 0 to 13 % by 2026-10-09. Whole-suite Windows time is now about 294 serial test-minutes against about 70 minutes of xdist on 4 vCPUs, which suggests the serial tests mostly wait rather than compute. **Explained (2026-10-10): host variation plus code growth, not a dependency.** The 10-04 baseline ran on an unusually fast runner, and against the PR runs at the same commits the nightly moved only within host variation (median per-test nightly/PR ratio about 1.14 times its earlier level, up to 1.3 on one night), nowhere near 1.87. The one environment change found, the resolved `rpds-py` (2026.6.3 to 2026.9.1, through `jsonschema`), is cleared: run on the same Windows runner, the two versions measured a ratio of 1.06 (95% CI 0.99 to 1.14) across 3 runners, inside one runner's run-to-run spread, while the runners differed by up to 1.29 times. So **compare Windows `reference` timings against the PR run at the same commit, or the median of several nightlies, never a single nightly.** Details are on register E52.
- **A module-scoped fixture is built once per shard (and per xdist worker) that runs one of its tests.** The dashboard API, conditional-request and acceptance modules build their worlds in about 60 to 75 s on Windows (20 to 30 s on Linux), so the 6 Windows `reference` shards spent about 13 minutes rebuilding them. The cost is charged to whichever test runs first, which also skews `tests/durations.json` for those tests.
- **A Rocky Linux 8 container job** (the SPT target) is a candidate for the nightly lane.
- **Action majors.** The workflows pin `actions/checkout@v4`, `setup-python@v5` and `upload/download-artifact@v4`. GitHub runs these Node 20 actions on Node 24 with a deprecation warning. Bumping to the current majors (checkout v7, setup-python v7, upload-artifact v7, download-artifact v8) is a separate change that needs a check of their changelogs.

### Evidence states at publication

Core, sharded, nightly, vertical and flake-dispatch test lanes use the shared lane action. Collection and process
cleanup precede publication. The publisher
scans priority files, lane reports and full autopsies before uploading them. It masks scanner findings in place,
rescans the result and records each omission. Missing failure or death evidence and an unavailable scanner are
evidence defects. A scanner outage publishes only its inventory.

The controller writes the lane report atomically after each failing collection, setup, call or teardown report.
Each entry holds pytest's failure text and crash location. Text larger than the ordinary autopsy's per-file limit
keeps its head and tail in the report and its full text in a scanned overflow file. An interrupted report has
`complete: false`. The evidence check compares failures observed by the worker with the published report.

A watchdog file starts with the test name, its UTC start, the limit and a note that a dump below records a fire. A timeout appends its elapsed time
and stacks. Normal completion removes the working file. Deadline timers write an armed header once and remove it
when cancelled without a dump. The inventory classifies each published file as `finding`, `armed-placeholder` or
`empty`. A placeholder names work interrupted before its timer wrote stacks. It supplies no stack or timeout claim.
The writer registry in `tests/helpers/evidence_files.py` covers the evidence directory.

The evidence proof executes real xdist lanes and verifies their downloaded artifacts against hosted job conclusions.
Its expected failing plants are labelled in the run summary. The `verify` job checks that deliberately removed
stacks and deliberately false file states are detected. Attachment permissions, tool installation, post-test timing
and artifact availability are checked on the first hosted run. External deaths without a snapshot remain a stated
limit until the snapshot ring is enabled.

The enclosing workflow step bounds the shared lane action, including its publication. Composite steps inherit that
bound from their caller. Each later workflow step has its own timeout. `bounds.publication_job_minutes` sums these
limits with the sentinel's longest path, its cutoff clearance and collection. Three scanned bundles share a four-minute scanner budget, and four artifact uploads have a reserved budget. Existing absolute test deadlines are preserved. Upload reserves are
provisional until the first hosted run measures them. The verifier reports the hosted steps' elapsed times.

### Cancellation evidence

The lane cleanup records what it can observe before upload. Assurance reads the completed check-run annotations
again. A concurrency cancellation names the replacement run, commit and event when GitHub's group and run history
establish a unique successor. A manual/API cancellation records GitHub's message and a cancellation actor only
where one is available. A canceled job with a failed phase in its partial report counts as a test failure. Queued
supersessions retain their job IDs and do not count as failed test runs. A verified run-wide cancellation also
covers sibling jobs with no annotation of their own, such as the matrix jobs GitHub creates unrendered after the job
that defines their matrix was cancelled, both in the completed run and in assurance, which reads its run before it
concludes. A pull request's `ci` run cancelled before any of its jobs existed has no check run, so no annotation names
its group: the completed-run record derives the group from the run and names the successor from run history alone
(`cancel_evidence.superseded_before_any_job`), under the same rule, exactly one other run of that group created within
the cancelled run's life. It then reads "Superseded before any job was recorded" and counts no gap; with no such run,
or more than one, or a run of any other workflow or event, the `[cancel-reason]` gap stays. It is an inference from
run history, made for a first attempt only (a re-run keeps the first attempt's creation time), and a run of the same
second counts only with a higher id.

A lane cancelled while its sessions are still starting has no worker in a test to observe and no running test to name.
The lane supervisor at the signal, on either platform, or the cancellation collection, then records
`runner-resources-before-tests.txt`, but only from positive observations: no watchdog header or running name, and each
session either still starting, or finished after a graceful interrupt, with every worker's receipt short of
execution and the lane report showing no test ran. A session is still starting when the lifecycle receipt of each of
its processes that run tests, read from its live writer, stands before its first test: an xdist session's registered
workers, or a serial session's controller, which runs its tests itself and keeps the same receipt under its own name
(`session_deadline.PhaseReceipt`; since 2026-11-26, after the serial lane of PR #608's run 45782924831 was cancelled
2.4 s into its pytest step and typed as a test interrupted). No session registered at all is recorded too: that
reading of an absence holds while every lane command passes `--session-deadline` with its hang directory the lane
root or one level under it, which `test_every_lane_command_keeps_its_sessions_where_the_collection_looks` pins. The
evidence check types
such a lane `before tests` and accepts the record as its death evidence only while every session, worker (by pid and
start), lifecycle receipt, autopsy and lane-report result in the bundle bears it out, and a session with no worker
roster that had not finished lists its controller on the same terms; anything else is a `[before-tests]` defect. The
proof's two start-up controls each cancel a lane that holds its collection, one in its xdist workers (`start`) and
one in a serial session's controller (`start-serial`), and require that typing with no defect; its `verify` job
ablates the rule on each `normal` plant. Two states are still never recorded, so their gap stays a defect: a
controller that has registered its session and not yet begun its collection has no receipt (nor has an xdist session
before its worker roster, which cannot be told from it), and a serial controller once it has entered its first test's
protocol, which owes its watchdog header, its observation and its running name like any worker in a test.
The record says that no test had started, not that the start-up was healthy: a session stuck in its collection (an
import that hangs) and cancelled before its deadline is typed `before tests` with no defect and no stack, a serial one
as an xdist one. What shows it is each listed process's `collecting_s` in the record, the seconds since its
`collecting` stamp when its receipt was read: at the signal in the supervisor's record, at the later collection in the
cancellation collection's.

The completed-run workflow reads the default branch's recorder and binds the record to the canceled attempt, even
when its own assurance job never started. A canceled attempt with no recorded jobs keeps a run-level entry. The
recorder scans detailed A3 diagnostics before publication and stores the complete check as an artifact when it
exceeds GitHub's summary limit. The flake register accepts test sightings from its existing trusted main sources.
PR failures remain visible in their own run's evidence. GitHub delivers the completed-run event for the scheduled
or account-dispatched proof parent. The observer uses that event to find the two token-dispatched children by their
parent attempt, workflow, event, commit and branch, verify their worker artifacts, and read back each child's
persisted evidence check. GitHub can suppress a completion event for a token-dispatched child. The superseding run's assurance also reports its predecessor when established.
Use `python tools/ci/evidence_scorecard.py --runs 30` for the red jobs in recent CI runs or
`python tools/ci/evidence_scorecard.py --jobs 12345 12346` for specific job IDs. The scorecard reports the death
kind, A1 failure evidence, A2 death evidence, missing rules and artifact links. It uses the same evidence checker
as assurance and excludes the proof workflow.

**A live worker's interruption stack.** A worker that a cancellation observes alive inside a test's protocol owes a
stack taken at that interruption (the Linux supervisor's pre-signal warning, or the cancellation collection) that
holds a frame of its test function; without one the check reports `[live-stack]`. A worker outside its test's call has
no such frame to give, so its typed outcome stands in for it, only for the same worker, test and collection instant,
and only with a retained stack of the same interruption whose frames classify the same
(`evidence_files.STACK_NOT_OWED`, `evidence_problems.outside_call`): setup, teardown or between tests at the
cancellation collection (#561), and setup or teardown at the Linux warning. The second reverses #573's rule that none
of the warning's outcomes excuses a stack: asked whether a Linux worker caught in setup or teardown at the cancel
signal should be accepted as Windows already accepts it, the operator answered "Yes" (2026-11-26). Nothing else of the
warning's is accepted: a dump inside the call without the test's frame, a worker that changed tests or exited during
the attach, and a failed attach all still owe the stack. The defect names the typed outcome, for example
`interrupted-2470.txt: live worker lacks its interruption stack (warning outcome: straddled a test change)`, so a
sighting needs no artifact download. The proof's Linux cancel plant spends its odd cases' seconds in a fixture's
setup, so its supersede control can catch a worker there; `verify_evidence.observe_cancel` accepts for it exactly
what the check accepts and prints how many workers it caught outside their call.
