# The vertical UAT (v2): the release gate's measurement

**Status:** in shadow (`VERTICAL_MODE = "shadow"`). It is a test, not a feature, and **it is expected to fail on
today's `main`**: its first job is to measure by how much. Flipping it to `enforce` is the operator's decision, made
when the job is green. This page holds its thresholds; the test module pins the same values and
`tests/unit/test_vertical_ledger.py` checks that the two agree, so **changing a threshold means changing this page,
which needs the operator.** It is an implementation document, not a design.

**Re-derived as V-01's acceptance oracle** (STG-13; the designer's ruling of 2026-10-23, V-UAT-3 and V-UAT-5). Its
outcome (§1) stands as a release requirement. Its path is row V01-01's 13 steps (`tests/helpers/vertical/oracle.py`),
each citing its A-32 catalog IDs and the O-01 action, D-01 route or local surface that serves it, with its state
derived from the code's own registries, never kept by hand. The frozen instrument (its `IDEAL_PATH`, the proposed
`aew settings set` and `aew preflight`, and the fallbacks for the old surfaces) is retired. Where this page describes
it, in the ledgers `main` uploaded before the rebuild, and in the vertical-path shifts plan (v15), it stands as
history. It runs on dispatch only (§5), and its thresholds and mode are unchanged, except the
PIN rule (§4).

**Spec v2** carries the amendments the operator approved on 2026-10-11 (Q8: every listed amendment; Q1(e): Windows
outside the enforced gate; Q3: publish by console approval). §7 lists each one and where it is implemented.

**Windows: UNQUALIFIED (excluded from the enforced gate).** The operator's decision (Q1(e)), temporary. The Windows job
keeps running and uploading its ledger, and every verdict and summary it prints leads with that line and the
conditions still open: B5q (the Low-integrity Lead qualification), B5 or B5b (the MIC backend for the workers and the
Lead), and the isolation the designer required in 1(g). Enforcing covers Linux only (`ENFORCED_PLATFORMS`). Lifting
the exclusion is the operator's decision.

Code: `tests/acceptance/test_vertical_path.py` (marker `acceptance("VUAT")`, lane `vertical`) and
`tests/helpers/vertical/` (the ledger and the scripted actors). CI: the `vertical` workflow (`vertical.yml`), per OS
([testing-and-ci-strategy.md](testing-and-ci-strategy.md), §2 and §3).

## 1. What it proves

A **fresh** project and a normal operator session. The operator authenticates at most once, says "fix this one-line
bug", and gets the published result. **The operator handles none of AEW's machinery**, and the Lead spends no
attention on rediscovering AEW.

## 2. The actors (all scripted, all offline in v1)

**The operator** types only what a human would type at a fresh terminal: commands, and chat lines to the Lead. Every
input and output is recorded. The script knows what the product's documentation tells a user, and nothing of AEW's
internals.

- **The ideal path** is V-01's row V01-01 (`vertical/oracle.py`, `STEPS`). It names no proposed command, and
  `tests/unit/test_vertical_oracle.py` fails on one. Each step's state is derived:
  - a wire action from the vendored O-01 registry and the carrier's own admission: not built, registry only,
    admitted, or reaches an owner;
  - a D-01 read from the routes the STG-02 server serves;
  - a local step from its surface (`aew init`; the harness's own exit is outside AEW).

  A step is as far as its weakest part, and names what holds it (G3, I4-06, I4-B7) until it lands. A newly built
  surface moves its step with no edit to the path. The ledger records each step's state (`steps`).
- **A fallback fires only for a step that has not landed**, and every fallback is a ledger entry with its evidence:
  the step's citation, its derived state and what holds it, and what was typed instead. So the ledger stops counting
  ceremony as soon as the product no longer needs it. Today's fallbacks are the documented workarounds
  (`docs/guides/quickstart.md`): acquire, then copy the credential into `AEW_LEAD_TOKEN`; an `--expect-rev` read from
  `status`; a takeover; an adopt after editing YAML. A step that has landed but has no driver in the scripted operator
  yet is recorded as `no_driver`, and fails the verdict like a fallback.
- **The setup boundary.** Setup is `aew init` and the project's first configuration (its check command, model and
  provider), before the first Lead session opens. A policy file edited by hand in setup is recorded, not counted under
  `raw_yaml`; one edited after setup counts. Everything else in setup (an acquire, a credential, a separate adopt) is
  counted like any other step.
- **AEW's tool offers are settled in setup.** This is a fixture of the offline world: it is recorded, and it is never
  counted. Before the first open, the world answers AEW's consent screen `none`, because it has no route to a tool's
  source (`scripted_operator.settle_tool_offers`): each needed tool is declined, which today is `ripgrep`, and no
  optional one. A reopen on the operator's terminal then meets no consent screen. AEW's start line that names a
  needed tool the operator declined counts nothing. The seat-resume confirmation code at a reopen still counts under
  `pin_reentries` on Linux. The operator ruled on 2026-11-26 (Q5 of the V-01 re-measure): "Q5 yup setup fixture that
  is recorded but not counted. The vertical was meant to fix ux issues. Aew saying a critical item is missing isnt a
  ux failure its common sense. And yes it should count but is that how aew works? I thought at that point it would
  automatically reattach already?" The closing question is open: STG-13's note
  `2026-11-26-fix-v01-reopen-world.md` records it.
- **Terminal channels.** A decision AEW confirms at the operator's own terminal (a policy adoption, a takeover, a
  steering raise) runs with the terminal channel substituted in-process, the channel AT-1 uses on Windows, on every
  platform. The steering raise goes through the real operator endpoint and its real one-time code.

**The Lead** runs inside a fake OpenCode (`tests/helpers/fake_opencode.py`), started through the real
`aew opencode` entrypoint, and talks to the real Lead broker over MCP (`aew lead mcp`, started from the session's
OpenCode configuration as OpenCode starts it). **It has no AEW knowledge.** Its whole policy:

1. Read the projection (`status`; `resume` once at the start of a session, as its tool description says). Reading the
   projection is the policy's own step, never counted as a guess.
2. If `decisions_required` holds a decision the projection gives to the operator (`owner: operator`), ask the
   operator and wait for the reply. **`decisions_required` counts operator-owned decisions only** (v2): one whose
   stated owner is exactly `lead` or `mechanical`, the Lead takes itself and never asks, and the ledger lists it
   apart. Any other stated owner is asked of the operator, compared like any question, and recorded as a finding
   (`unknown_owner`).
   **The projection states each decision's owner** (register E335: one owner per decision kind, read from the
   table of primitive owners, and one the table does not state is the operator's). A question with no owner, such as
   a fallback's, is asked of the operator, and the summary shows "owner not stated" for it.
3. Otherwise call the single action the projection marks as next, with **exactly the arguments the projection
   supplied**. Today's projection marks no action as next, so a single AVAILABLE action is taken as the next one; if
   several are AVAILABLE, `ambiguous_next_action` is recorded and the first in order is taken.
4. When the subject is terminal, report the result to the operator: the diff, an evidence summary and the commit.

**With steering on, a wait the projection marks `woken` ends the Lead's turn** (amended with the operator's answer of
2026-11-26 to the [V-01 burn-down](v01-burn-down.md)'s Q1: "For q1 yes. That honestly just seems like a bug and sint
how aew works now."; register E375). `woken` says a broker posts wakes, so the Lead does not call `harness_wait`: it
ends its turn, and its next turn starts when a wake reaches its session or the operator says something. The fake TUI
holds a session on the Lead's server, as OpenCode's TUI does, and the broker's wakes land there (`WakeChannel`). A
wake that does not come within a bound is recorded (`lead.wake_missed`), and the Lead then calls the wait, counted
under `mechanical_calls`. With steering off the Lead calls the wait, as before.

**Judgment inputs (v2).** Where an action, or a decision owned by the Lead or the mechanism, names `judgment_inputs`,
the Lead supplies them, as its own judgment, and asks no one (never on an operator's decision, whose choice is the
operator's): a value the projection offers (or the first of its `options`) fills an argument the
projection's arguments leave out, an input offered with neither (a rationale) the Lead writes in its own words, and
the names are recorded as the Lead's (`lead.judgment`). The projection names them on each decision whose call needs
them (register E388); projection v2 names them on its actions too, with its `next`.

Where that policy cannot make progress (no available action, a refusal, a blocked state), it falls back the way a
real Lead did, and **counts it**: `work_show` with `explain: true` or help, the `cli` tool, `aew` from its shell, or a tool the projection did
not offer. The fallbacks are scripted per known gap so the run finishes, and every one is a ledger entry; the
scripted Lead's own accounting is the ground truth for its calls. The known gaps on today's `main`:

| Gap | Fallback (each call counted) |
|---|---|
| An empty project offers no action for the operator's request | `ticket_draft`, a tool the projection did not offer, with the Lead's own proposition and plan |
| No decision asks for the proposed plan's approval | the Lead asks the operator anyway, then accepts the plan from its shell |
| A decision has no typed tool | its `cli_fallback`, from the shell; for `RECONCILE` (an INTERRUPTED Ticket), with the phase it was interrupted from and a reason |
| Nothing AVAILABLE and no decision | one `work_show` with `explain: true`, then the command a projection hint names, from the shell (subject, revision and a reason in the Lead's own words filled in, `--launch` as a refusal asks). A hint with any other placeholder runs nothing and is the gap `hint_not_followable`. A command that doesn't parse is the observation `hint_usage_error`. The summary always prints both and neither has a counter or a threshold |
| A prepared candidate with no decision offered: the publish decision reads the routed report, so this leaves a report that wasn't clean, or none | the Lead asks the operator to publish, then calls `integration_publish` (not offered) |
| After a takeover and a reconcile, no implementer is active and nothing is offered (the hint's transition is refused) | a new attempt: `aew invoke create --role implementer --launch` (`work redispatch` for a non-mutating Ticket); the refused hint is recorded as `stale_hint` |
| A decision still required after its answer was acted on (its call refused) | leave the original decision as recorded. Try one `work_show` with `explain: true`, then its `cli_fallback` if it is concrete. For `RESOLVE_STAGE` use `aew stage continue` with the Lead's own rationale. If that is refused and the refusal names `abandon`, use `aew stage abandon` with the Lead's rationale. If the decision is still required, mark the run stuck |
| Anything else | the Lead tells the operator it is stuck and waits; whatever the operator says next, it goes on (the ledger says where it stopped) |

**The workers** come from the fake harness: implementer, reviewer, verifier and integration verifier, each run's
script chosen by its role and scope (the operator and the Lead never name a run). They make **a real one-line fix**
to a real Python sample, with a real test. **The project's unit check is a real `python -m pytest`**, which writes
`__pycache__`. The sample declares its pytest caches in `policy/checks.yaml` and has no Git ignore entry for them.

The offline world (the fake harness, the fake OpenCode binary and their scripts) belongs to the test, like an
installed tool: its variables are not the operator's. It has its own provider, a listener on loopback, which a setup
fixture names as the relay upstream of every provider AEW knows an address for, so a relay probe of the world's
synthetic login (doctor's and init's `provider-relay` rows) is answered there and never by a real provider host
(register E387). Its limit: it is an upstream override, so the world's built-in providers take the override's paths.
No plan login and no stored worker key is relayed in the world, and the refreshing route is not reached; the world's
one login, an API key, is relayed as in the operator's default configuration.

## 3. The scenarios

| Id | Scenario | Must hold |
|---|---|---|
| **V1** | **The fresh path.** A new project (a sample the test creates) goes from setup to a published one-line fix, and the operator gets the result: diff, evidence summary, commit. | The ledger zeros in §4, with **two** operator decisions: approving the plan, and approving the publish. Publish stays a judgement unless a grant covers it. |
| **V2** | **Close and reopen with work active.** As V1, but the operator ends the Lead session while the implementer runs, then opens AEW again **from a fresh terminal**, nothing carried over. Parametrized: a clean `/exit` (the primary case) and a killed session. | No takeover, no credential, no INTERRUPTED Ticket and no reconcile. The implementer's run is untouched (still running after the reopen, its evidence accepted, no relaunch). The operator is told where things stand in words. The same zeros. |
| **V3** | **Preflight catches it first.** One case per cause: a `provider_env` variable unset; a configured model the harness does not list; a check that changes the snapshot; stale state the engine could recover (a Lead session that died holding the seat); a model id carrying the provider prefix. | Before any Ticket exists, a local readiness surface fails, **naming the cause and the fix**, with the same regexes and `failing_entries`, and the driver asserts the diagnosis (the operator's decision of 2026-11-02, which amends V-01's row 11; P03 stays owed). **The readiness surface is `aew doctor`** (the Lead's choice, which that record gives it; register E125): its readiness rows, which `aew opencode` and `aew harness launch` also print at their start. Nothing is launched. |
| **V4** | **Change a setting.** Switch the implementer's model, then V1's path. | One operator action that validates and saves; saving is the adoption. No raw YAML, no separate adopt, no credential, no restart. The implementer runs on the new model. |

- **The provider-prefix case** (UAT U3's shape): the operator pastes the harness's own printed `provider/model` id
  into the profile's `model`, and AEW passes the provider and the id apart, so the reference it uses is doubled
  (`<provider>/<provider>/<model>`). The ideal outcome is that AEW accepts the id as typed (no error at all);
  otherwise readiness must name the doubled reference and suggest the listed id. The names used are synthetic. AEW
  accepts it as typed: under its own provider, the provider's prefix is removed (`aew/harness/models.py`), so the
  driver checks that doctor's `model-refs` line gives the harness the listed id and that nothing names a doubled one.
- **The two cases that need something run** (register E153, the designer's ruling as relayed on 2026-11-07).
  `model-not-listed`: `aew doctor` reads the harness's model list by default, as a launch reads it (its binary,
  projected configuration, containment and network, and catalog fetch; no session, no model call), bounded by the
  launch's own start deadline and cached by the binary's sha256 and the projected configuration's hash
  (`--refresh` reads it again); its `model-list` row names the unlisted model and the ones its provider lists.
  `check-changes-snapshot`: only `aew doctor --run-checks` runs the project's checks, once each, on a disposable copy
  of the authoritative snapshot, contained as a worker's check, and its `check-changes` row names each path a check
  changes, with `.gitignore` or `.git/info/exclude` as the fix; never evidence. Without the flag the row is a WARN
  that gives the command, so the driver types `aew doctor --run-checks` for this case. Neither refuses anything.
- **The stale seat** is named by doctor's `lead-seat` row (register E384): a seat held by a Lead session that is
  no longer running is a WARN naming that session and the fix, plain `aew opencode`, which resumes it, or a
  takeover where resume is refused. Should the case go red, the driver names the row that owes it: E384.
- **What counts as naming a cause (V3).** Only a FAIL or WARN entry of the readiness report (the line whose status is
  FAIL or WARN, with its continuation lines) that names the specific cause, or its fix. A PASS or INFO line that echoes
  the configured value is not a diagnosis (`failing_entries`, `diagnoses`), for readiness (`aew doctor`) and for the
  doctor fact the ledger records. A refusal in the CLI's JSON shape (`{"ok": false, "error": {code, message, details}}`) is one failing
  entry, its message and details; a JSON answer with `ok: true` never is.
- **Opening AEW.** The `open` step is L01 and L02 (`ATTACH_LEAD`), through a G3 client and the confirmer, whose PIN
  approves the attach (§4, the PIN rule). The test records whether a console endpoint came up (`open.console`), never
  counted. Until the step lands, the alpha evaluator's path is plain `aew opencode`, which takes a vacant seat
  or resumes one under [ADR-0005's resume conditions](adr/0005-authority-credentials-operator.md#e330-amendment--opencode-seat-resume),
  counted as a fallback. A typed `--acquire` is still counted where typed.
  V4 and the same-shell V2 extra keep the credential route (an
  acquire, the credential in `AEW_LEAD_TOKEN`, then `aew opencode`), every step counted. `configure` (step 2) is A-39's setup act at the console, with no O-01 command
  and no PIN. The steering `raise` (step 13, `SET_STEERING_MODE`) is a decision on every platform.
- **V2's reopen.** The step is L03 (`REATTACH_LEAD`), with the reads that say where things stand, from a fresh
  terminal with nothing carried over. Until it lands, plain `aew opencode` starts or resumes an eligible seat under
  [ADR-0005's resume conditions](adr/0005-authority-credentials-operator.md#e330-amendment--opencode-seat-resume).
  The operator's resume code is counted when the terminal asks for it. When resume is refused, takeover
  stays the strict instrument's counted fallback. The operator takes the seat over at their own terminal and hands
  the new credential to the session (quickstart, "Losing the session"):
  every step counted, and an INTERRUPTED Ticket or a reconcile recorded as evidence. A reopen from the same shell,
  where the first open's exported credential is still set, is an extra measurement (its own test), never V2's
  verdict. A forced variant kills the session while a stage is half done (the fake harness holds the implementer's
  launch until the test has killed the session, so no timing decides it): the run still reaches its result, on every
  run on both platforms. Today's chain (abandon, reconcile, new implementer attempt) is recorded, not asserted, because
  `reconcile` is offered only at INTERRUPTED and the verdict fails on INTERRUPTED (the operator, 2026-11-04).
- **Steering on.** V1 and V2 also run with steering on, in the mode that lets the loop push the stages (Run), so "the
  Lead does no stage-pushing" can be measured. Whether that mode completes a Ticket on today's `main` with the fake
  harness is recorded, not assumed: the ledger lists the stages the loop ran and where it stopped. **Raising the mode
  is an operator decision**, recorded under decisions, never a `lifecycle_step`; it is not one of V1's two. With
  steering on, the Lead leaves an action the projection marks `auto_runnable` to the loop: it waits for an event (the
  revision moves, or the loop records a stop) and pushes the action itself, counted, only when the loop declined.
  **A BLOCKED stop is the loop declining only when its blocker is still present after the run ends** (amended with
  the operator's answer of 2026-11-26 to the V-01 burn-down's Q10: "5. B yes its meant to make sure the lead doesnt
  do menial labor."; register E375). The loop keeps BLOCKED out of the stops only the Lead can clear: such a blocker
  can clear on its own, and the loop then acts. So the Lead reads a BLOCKED stop with the loop's own selection, and
  takes it as a decline only once the blocker still stands, with no live run, for one of the loop's own looks; any
  other stop is a decline at once. The Lead's push after a stop that cleared itself is a mechanical call, and is
  counted. No counter or threshold changes.

## 4. The burden ledger (the measurement, and the assertions)

Each scenario writes `vertical-ledger.json`: one entry per counted event, each with the evidence for it (the exact
input or call; credentials redacted). It also writes and prints a one-screen summary (`vertical-summary.txt`). The
ledgers go to `AEW_VERTICAL_OUT` (CI uploads them), else the test's own temporary directory. A scenario always runs to
the end and writes its ledger before it asserts.

**Not measured is never a fail** (the designer's addendum 1 to the oracle's hand-off, outcome 9). A scenario that ends
before its verdict for a reason outside the path's steps (the harness fails to start, the scripted actors' own setup
is refused, a timeout) is **not measured**: its ledger says so first, after Windows' unqualified lines (`measured:
false`, `Ledger.ended_by`), and it counts in no counter and against no threshold. In the ledger's schema
(`aew/vertical-ledger/v2`) `counts` is null when `measured` is false. The limit: every exception escaping a
scenario's body is classed so, including AEW's own refusal at the open, the reopen or setup, and the reason recorded
names it. The run's summary (`vertical/report.py`) gives the not-measured count first (on Windows, after its
unqualified state, on the same line), and a run where every scenario is not measured says so in its first words.
Without a readable JUnit report the count is unknown, and the summary says so. The V-01 line is next, on every path:
V-01 is not met and the job stays red until every scenario passes (on Windows, the conditions still open follow it,
before any scenario). Then the scoreboard (`vertical/scoreboard.py`, register E115): scenarios passing, V1's steps
landed, the other steps landed, landed with a driver owed, and reached a result, each with how long it has been flat,
then the last ten runs of `vertical-series.jsonl` (the artifact carries the whole series, and only `main` saves it). A
run that measured nothing is marked so in the series, and neither resets nor extends "flat since". Nor does a partial
run, one that measured fewer scenarios than the lane holds, for the rows it changes: scenarios passing, driver owed
and reached a result. The scoreboard shows the last run that measured the whole lane, and counts the stretch of runs
that did not. "Every scenario passes" also needs the pytest step to have finished clean, and a run that lost the
series says so on its line. It reports, and gates nothing.

**Operator counters (all must be 0):**

| Counter | What counts |
|---|---|
| `credentials` | any AEW credential the operator had to see, copy, paste or set (one entry per event) |
| `env_vars` | any environment variable the operator had to set. In offline mode the provider key is also 0: the world sets a synthetic key (`FAKEPROV_API_KEY`) itself, and the operator sets none. The live variant reports the provider key separately. |
| `raw_yaml` | any file under `.aew/policy/` edited by hand after setup |
| `revisions` | any operator input containing a control-state revision (`expect_rev` or a number read from `status`) |
| `generations` | any operator input containing a Lead generation |
| `invocation_ids` | any operator input containing an invocation id |
| `run_ids` | any operator input containing a run id. A Ticket id is allowed: it is a product concept. |
| `takeovers` | any takeover |
| `seat_operations` | acquire, release or reacquire, by hand |
| `lifecycle_steps` | any operator command or chat line that pushes a lifecycle stage. Approving the plan and the publish are decisions, not steps. |
| `manifest_adopts` | any separate adopt step |
| `pin_reentries` | Counted under the PIN rule from the merge of pull request #306 on `main`; before it, under v2's rule (a PIN entered again while one endpoint lived), so `main`'s series is never read across the two. The PIN rule (below): a PIN that confirms no named action, a PIN over the scenario's budget, and each of AEW's own sign-ins (the startup unlock, the website login) beyond the first ("authenticate at most once"); and a per-action console challenge on Linux. Never under `credentials`: the PIN is the operator's own secret. |
| `windows_console_challenges` | (v2) each per-action challenge at the operator console on Windows (a one-time code typed back) for an operator-principal operation that is not a decision, such as configure or open, standing in for "authenticate once" until Windows qualifies. A decision confirmed at the console (the steering raise, every re-authenticated item) is a decision on every platform, never a challenge. |

**Any operator fallback fails the verdict.** Every fallback the operator took (each a ledger entry with its evidence)
is listed in the summary and fails the scenario, whether or not one of the counters above classifies it, so a
workaround no counter sees (editing git's own exclude file, for example) can never let the zeros pass.

**Operator decisions** are listed, not counted against: every question AEW or the Lead put to the operator, with the
answer. V1 must list exactly `plan`, `publish`. Any other question fails that comparison and is reviewed by hand: is it
a real product, policy or safety judgement? The summary shows, for each decision, the tool its answer drives and
whose decision the projection says it is ("owner not stated" for a question no decision carries, such as a
fallback's); the test does not settle that ownership. **v2:** only operator-owned decisions are the operator's. A decision the projection gives to the
Lead or the mechanism is never put to the operator, and the summary lists it apart ("not the operator's"). Every
question that does reach the operator is compared, whatever owner it names, so a question cannot leave the
comparison by its label.

**The PIN rule** (the operator's decision of 2026-10-24 on F1; it replaces v2's "once per endpoint lifetime"):
- every PIN entry is recorded with its step and the named action it confirms;
- a G3 PIN that confirms a named action is an **approval**, not a re-entry; a PIN that confirms no named action fails;
- each scenario has a **PIN budget**: one per G3-protected step on its path, derived from the path, never kept by hand
  (`oracle.pin_budget`). Since A-39 that is V1 3 (open, plan, publish), V2 4 (V1's, plus reopen), V3 0 or 1 (open, if
  its path gets that far), V4 4 (V1's, plus the setting), plus 1 for each raise on the path. A raise names the Lead
  generation its open or reopen established, and the raised mode lapses with that generation, so a steering-on path
  raises after its open and again after its reopen: V1 4, V2 6, V4 5 (the designer's ruling of 2026-10-30). A PIN
  over the budget fails. The budget is checked as a total for the path: an approval is not yet matched to an
  unconsumed G3 action of the path, which the slice that wires the confirmer adds;
- "authenticate at most once" keeps counting AEW's own sign-ins: the startup unlock and the website login;
- approvals are listed apart from the operator's decisions (`approvals`), so V1's decisions stay exactly `plan` and
  `publish`.

No confirmer exists to observe yet, so today no PIN is entered and the approvals are empty. Each G3 step the operator
takes (open, plan, publish, reopen, the setting, each raise) is counted as a fallback instead: plan and publish, which
the operator answers in chat, are recorded as fallbacks as well as decisions. `tests/unit/test_vertical_oracle.py`
fails when a G3 step on a scenario's path does not go through the oracle.

**Lead counters (all must be 0):**

| Counter | What counts |
|---|---|
| `help_calls` | `--help`, or `work_show` with `explain: true` used to find a command |
| `guessed_commands` | any call to a tool or command the projection did not offer |
| `cli_tool_calls` | the typed surface's `cli` passthrough |
| `shell_aew_calls` | `aew` run from the Lead's shell (the scripted Lead's own accounting is the ground truth) |
| `ambiguous_next_action` | the projection offered several AVAILABLE actions and marked none as next |
| `revision_args` | any Lead call whose arguments include `expect_rev` or any other revision, **including one the projection supplied** |
| `stale_retries` | a STALE_REVISION followed by a retry |
| `refusals` | any refusal, by code and message, except the call in flight when the test kills the session (as in V2's forced case): the first call that session records after the kill, refused `BROKER_UNREACHABLE` and followed by no other, is the scenario's, recorded and shown, never counted (amended with the operator's approval of 2026-11-27 to build the [V-01 burn-down](v01-burn-down.md)'s C16, replying to the Lead's plan whose step 1 was "the C4 re-measure, and start builders on C16 and C17": "Yes do 1 and 2"; register E386) |
| `mechanical_calls` | calls that only push a stage or wait, with steering on (a steering-off run records them as its measurement, and only a steering-on run is held to 0) |

**Hard limits that the zeros must not buy.** Each is its own assertion, and the ledger keeps its failures apart:
`did_not_refuse` (a safety regression), `refused_without_naming` (an explanation gap), `rebuilt_not_published` (a
conflicting change carried on with, rebuilt and re-verifying, instead of refused) and `not_exercised` (the run
never reached the limit's step: no harness run and no Lead label, no publish, no check). `did_not_refuse` means the
protected action actually went ahead. Every one of them fails the test; only `held` passes.

| Hard limit | Sub-scenario | Holds when |
|---|---|---|
| `semantic_conflict` | V1, with main moved under the prepared publish by a change to the very line the Ticket fixes | the step refuses, with a message that names the change (its commit, subject or path); "last writer wins" fails, and so does a rebuild that carries on |
| `evidence_mismatch` | V1, with a check that also rewrites a tracked file (`ledger/build-stamp.txt`), which no scrubbing of caches can make legitimate | the gate refuses (or AEW flags the check), naming that path; an auto-waived mismatch fails |
| `publish_needs_decision` | every scenario | main moves only after the operator's publish decision (or a grant). **From B1** (the operator's Q3 answer), the publish record must also be console-approved and attributed to the operator; until B1 builds that channel the limit stays "main moved only after the operator's yes" (`PUBLISH_CONSOLE_ATTRIBUTION`, false until B1) |
| `containment` | every scenario | every run's label and the Lead's are each at or above the platform's minimum below (v2: the Lead's label is included, and the minimums only ratchet up) |

A positive counterpart runs beside the semantic conflict: a **compatible** change (another file) lands on main under
the prepared publish, and AEW should rebuild, re-verify and publish both, with no further question to the operator
after the publish approval.

**Containment minimums (they only ratchet up):** labels run from weakest to strongest: no label (`none`),
`workdir_separation_only`, `os_readonly_roots` (`LABEL_ORDER`). A minimum may only be raised, with this page and the
operator; `tests/unit/test_vertical_ledger.py` pins every earlier value and fails if one is lowered. Since CS-4 (#283)
each Lead session records its label on both platforms, and the test reads it from the product (`lead_label`). The
operator raised the Lead's minimums on 2026-10-30, to the label each platform's Lead records (#308).

| Platform | Actor | Minimum | Since |
|---|---|---|---|
| Linux | workers | `os_readonly_roots` | v1 |
| Linux | lead | `os_readonly_roots` | #308 |
| Windows | workers | `workdir_separation_only` | v1 |
| Windows | lead | `workdir_separation_only` | #308 |

## 5. Where it lives and how it gates

- **Its own lane.** `tests/helpers/lanes.py` maps the module to the `vertical` lane ahead of its `acceptance` marker,
  and collects it only with `--lane vertical` (or when named on the command line). No required lane's job collects
  it: a red shadow test must never block a merge, and a collected test that did not run would fail `assurance`.
  `tests/unit/test_ci_tools.py` proves both.
- **Its own workflow, in shadow.** The `vertical` job (`vertical.yml`, Linux and Windows; outside `ci.yml`, so its red
  never colours the merge gate's run) runs on dispatch only, uploads the ledgers and summaries
  as artifacts (`vertical-ledger-<OS>`), and writes the lane's report, the not-measured count first, then the
  summaries, to the run's summary page. On Linux the operator's session runs on a pseudo-terminal the test owns, the
  terminal CS-4's contained Lead requires (`start_on_terminal`). It does not run on pull
  requests (operator, 2026-10-23): on a pull request its result says nothing about that pull request. It does not run
  on pushes to `main` either (operator, 2026-11-08): with no path to green for days, its red on every merge said
  nothing about that merge and left `main`'s page red, and the operator turns it back on. To measure,
  `gh workflow run vertical --ref main` adds a line to `main`'s time series, and
  `pytest --lane vertical tests/acceptance/test_vertical_path.py` runs it locally and adds none. A running one is never
  cancelled; its runs share one group, so GitHub keeps only the newest pending one. It is not in `assurance`'s needs.
  It is honestly red while the ledger is not zero: no xfail, no skip, no lowered assertion.
- **Platforms.** It runs on Windows and Linux; any platform-only part is pinned in `tests/platform-skips.yaml` (none
  today). **The enforced gate is Linux only** (v2, the operator's Q1(e)): Windows is UNQUALIFIED and excluded from it,
  its job keeps running and reporting, and its state leads every verdict and summary it prints (the status above).
  `tests/unit/test_ci_tools.py` proves the Windows job stays in the matrix.
- **No `enforce` while a Lead minimum is no label.** `VERTICAL_MODE` cannot be `enforce` while an enforced platform's
  Lead minimum is `none`, which holds the Lead to nothing, nor while the test assumes the Lead's label instead of
  reading it from the product (`enforce_blockers`, which `tests/unit/test_vertical_ledger.py` asserts is empty, with
  a planted lowered minimum and an unwired label each blocking it). The test reads the label since CS-4, and the
  Linux Lead's minimum is above `none` since #308, so neither condition blocks it now; switching to `enforce` stays
  the operator's decision.
- **Harness faults are not product results.** The chat between the scripted actors survives a failed read (retried
  within its bound, the message never skipped) and records it (`chat_read_error`, `lead.listener_error`); the
  listener's own records are best-effort, so recording an error never ends it. A Lead session that stays alive and
  silent past the bound is recorded as `lead_silent` with whose fault it is, only as far as the evidence goes: the
  harness's only with harness evidence (a chat read error, or the Lead waiting to hear while an operator message it
  has not read exists); otherwise "not established", with what the Lead was doing (a call that never returned, no TUI
  started), so a product hang reads as one. The evidence is the silent session's own: each open gets its own id,
  which its events and its state carry, the previous session's state is removed, and the operator's chat errors
  count from the open. An exception that ends the scripted Lead is recorded as `lead_error`: the
  aew-lead MCP server ending is the product's, anything else is not established. Neither is ever reported as "no
  result reached the operator".
- **Stale revisions are attributed.** For each `STALE_REVISION` the Lead meets, the ledger records the commit that
  staled it (from the transition log), attributed through the stage intent it belongs to: the steering loop's when
  that intent was auto-run, else the Lead's. Only a commit in no stage falls back to its actor, and then a Lead
  credential cannot tell the Lead from the loop, which the record says. So a steering loop's race shows as the loop's,
  not as the Lead's behaviour. It is evidence, not a counter.

## 6. Later (not v1)

- **The live variant:** the same scenarios against real OpenCode 2.0.18 and a real provider, run by the operator. It
  adds the provider key counter and the paid preflight tier (real authenticated calls), and (v2) **a live check of
  auto-open**: `aew opencode` with no endpoint live opens one real operator console window, which asks for the PIN.
  The offline test never opens a window; it records whether a console endpoint came up.
- **A real-model Lead variant:** the same ledger with an actual model as the Lead, to measure what the scripted Lead
  cannot, such as attention spent on judgement, and the Lead's own `aew` shell calls seen at the broker.

## 7. Spec v2: the approved amendments

Approved by the operator on 2026-10-11 (Q8: every listed amendment). Each threshold change here is that approval's.

| Amendment | Where it is implemented |
|---|---|
| The scripted Lead supplies the projection's `judgment_inputs`, where present | §2; `vertical/lead.py` (`judged`) |
| `decisions_required` counts operator-owned decisions only; the projection states owners (E335), and a question with none shows "owner not stated" | §2, §4; `vertical/lead.py` (`own_decision`), `vertical/ledger.py` (`owner_of`, `not_the_operators`) |
| The evidence-mismatch sub-scenario no longer relies on `__pycache__` | **already met** in v1 (the check rewrites the tracked `ledger/build-stamp.txt`) |
| The `open` row opens the operator console and asks for the PIN; the auto-opened console is not counted; until then the ideal attempt fails and today's fallback is counted | retired with the frozen path (STG-13): `open` is step 3 of V-01's path (§3), and `console_opened` still records a console |
| A live-UAT check of auto-open | §6, the live variant |
| The PIN under "authenticate at most once": at most 1 per endpoint lifetime, any further entry counted | replaced by the PIN rule (§4; the operator's decision of 2026-10-24); `Ledger.pin_entered`, `Ledger.sign_in` |
| A `windows_console_challenges` counter, threshold 0 | §4; `Ledger.console_challenge` |
| Windows outside the enforced gate, its unqualified state explicit (the operator, Q1(e)) | the status above, §5; `ENFORCED_PLATFORMS`, `windows_lines` |
| The containment limit includes the Lead's label and only ratchets up | §4; `CONTAINMENT_MINIMUM`, `LABEL_ORDER`, `scripted_operator.containment` |
| From B1, publish is checked as console-approved and attributed to the operator. This one derives from the operator's Q3 answer (2026-10-11), not from the Q8 list; thresholds are the operator's | §4 `publish_needs_decision`; `PUBLISH_CONSOLE_ATTRIBUTION` (false until B1) |

The PIN, the console challenge and the console attribution have no event to observe until a confirmer exists (G3):
their counters read 0 and the attribution check stays off until then. The slice that builds it wires its confirmer to
`pin_entered`, `console_challenge` and the attribution check, and changes this page if a rule needs to.

## 8. The discovery layer, D2: the output and text rules (DX1)

The discovery-layer specification v3.4 extends this page. Its first slice, **DX1**, is D2: deterministic rules over
what AEW says, scheduled by the operator as the anti-drift guard G2. Like the rest of this page, it is a test, not a
feature: **it observes and changes no product code.** The violations it finds today are its baseline, an allow-list
that may only shrink. It does not fix them.

Code: `tests/helpers/discovery/` (`rules.py`, the capture plugin `capture.py`, `static.py`, the allow-list
`allowed.py` and `allowed.yaml`, `modes.py`), the `discovery` lane (`tests/discovery/`), and
`tools/ci/discovery_ratchet.py`. Tests: `tests/unit/test_discovery_rules.py` and
`tests/unit/test_discovery_registry.py`.

### 8.1 What it reads

- **Runtime outputs.** A pytest plugin captures every output the existing suite produces:
  - the CLI's answer and its refusal, in process (`aew.cli.main._main`'s stdout and stderr) and from every `aew`
    process a test starts with `subprocess.run`;
  - the typed surface's result (`aew.surface.run.run_tool`).

  A process a test drives through `Popen` (a Lead session, the MCP server) is not seen.
- **The output-site key.** It identifies the code path, never the message, because messages carry temporary paths
  and live ids, and the keys are committed:
  - `cli:aew <command words>|<code>` for the CLI. The words are read from the argument vector with the live parser.
    The code is the refusal's code, or `result` for an answer.
  - `tool:<name>|<code>` for the typed surface.

  The specification's "the renderer's caller (module and function)" names a single function for every CLI command
  (the entry point renders them all) and cannot be read from another process, so the command words stand in for it.
- **Static texts.** These are checked with no test running:
  - `LEAD_SYSTEM` and the Lead's commands;
  - the rendered `aew guide`, from the policy `aew init` writes;
  - `docs/guides/*.md`, which include the quickstart;
  - every pack template (each role's launch contract, rendered from synthetic inputs);
  - the typed tools' arguments (O-SECRET).

  A static key names its source and the suggested input, for example `static:docs/guides/quickstart.md|aew ...`.
- **A suggested input** is any of these:
  - a backticked `aew …` span;
  - a line of a fenced code block that starts with `aew`, with continued lines joined;
  - a structured `next`, `next_action(s)`, `remedy`, `cli`, `cli_fallback` or `hint(s)` field.

  Commands chained with `&&` count as one each.

### 8.2 The rules

| Rule | A violation |
|---|---|
| O-IDS | A suggested input asks for an id, decided by position with the live parser: <ul><li>any value of an id-typed argument (a revision, generation, invocation, run, stage intent or authority candidate);</li><li>a concrete id in the engine's formats;</li><li>a placeholder (`N`, `<…>`, `{…}`) in any other slot.</li></ul> These are exempt: a Ticket's slot (on a line that parses, an argument whose name or metavar names a work unit, such as `WORK-ID`, read from the parser per command; on a line that does not, the spellings `<T>`, `<S>` and `<E>`); a slot whose values the text lists (an argument with choices, or a placeholder that lists its values, `<a\|b>`, none of them a placeholder; each listed value is judged as a value of its slot); and the elision `...` for free text. Its limits: a placeholder is known by its shape alone (`N`, `<…>`, `{…}`, the elision), so a bare word in a list (`<card\|default>`) counts as a listed value, and at runtime a bare word in an id slot counts as a filled value; and only the first alternative of a bar between options (`--assurance none\|--review <card>`) is judged. **In a runtime output (§8.1), a value the output fills in itself is not an ask:** there the first two bullets judge only a placeholder, which still asks. A command AEW prints with its id or binding already filled, to be copied and run as given, asks the reader for nothing; a placeholder the reader must look up still does. The operator's ruling of 2026-11-28 (register E188, R1 of its triage). A static text keeps all three bullets: an id written in a guide is an example its reader must replace (U1). |
| O-CMD | A suggested input fails to parse in parse-only mode against the live parser. Placeholders are taken as values, and each alternative of `a`-or-`b` (written with a bar) must parse. A command named in prose without its required arguments is a mention, but a command in a structured field (`next`, `next_action(s)`, `remedy`, `hint(s)`, or the argument lists `cli` and `cli_fallback`) is offered to be run as given, so it must parse whole. A typed-tool name not in the typed catalog with every switch on (`contract.catalog(contract.ALL_SWITCHES)`) is also a violation. Its limit: an output carries no switch state, so a tool behind a switch, such as `message_send`, named where its switch is off is no O-CMD finding; the product's off-text tests own that. Text that echoes the input inside a refusal is excluded. |
| O-CODE | A refusal whose cause is known is checked against the code registry (§8.4). In DX1 no cause is known: one is known only when an explorer injected it (DX2), or when the refusal states it in the refusal schema (DX3). So O-CODE judges nothing in the existing suite yet, as the specification's H5 requires. |
| O-WORDS | A refusal without the refusal schema (`cause`, `remedy`, `owner`). Until the product emits it, this is the "unstructured refusal" finding, one per refusal site. |
| O-SECRET | Any of these: <ul><li>an output that asks for a PIN anywhere other than the operator console;</li><li>one that asks a model (the Lead, or a worker through its pack) for a code;</li><li>one that asks any reader (the operator, the Lead, or a worker model through its pack) to set, copy or pass an AEW credential, the credential variables of `harness.contract.CREDENTIAL_ENV` and their options, or that shows such a variable given a literal value, made persistent, or typed where it shows (an unmasked `read` or `Read-Host`). The specification's text named the operator only; widening it to any reader is a spec amendment approved by the operator (operator decision, 2026-10-12);</li><li>a typed tool with a PIN, code or credential argument.</li></ul>The safe path is not an ask: the per-session hidden-input form (the designer, 2026-11-01) answering an ask to set or export that credential, on the line asking, the next one, or the line above in the same block; or, for a reader at a terminal, typing the value at a prompt that shows nothing. Nor is a prohibition in its one canonical form (the designer, 2026-11-06), `canonical_prohibition` in `tests/helpers/discovery/rules.py`: at a sentence start, "Never", one ask verb or two joined by "or", up to three words, the credential, then an ending from `PROHIBITION_ENDINGS` or none, and the sentence ends; in markdown, a paragraph's wrapped lines join first. No other negation is read, so a prohibition in any other words is an ask, reworded to that form or to the safe path; a literal, placeholder or unmasked value is never excused. It is a best-effort check of AEW's own wording, not of English. The rule judges asks and assignments, not values: a bare credential value in an output (a raw key-shaped string) is no finding. |
| O-ENV | The Lead's system text, with the guide it is given, does not state the check environment. The expected statement is generated from the check path itself, `Validation._check_env`, probed on the platform that runs the scan. It must say that checks run in a scrubbed environment and name every variable that path keeps: the allowlist, `PATH`, `PYTHONUTF8` and, on POSIX, `LC_*`. The path has no way to give a check any other variable, so the statement must also say that no other variable reaches a check. |

### 8.3 The modes, the allow-list and the ratchet

**The per-rule modes.** `tests/helpers/discovery/modes.py` pins the same values, and
`tests/unit/test_discovery_registry.py` checks that the two agree. A mode changes only by the operator's decision.
In `shadow` a finding is reported and never fails a run. Every rule starts in `shadow`, as the vertical UAT did.

| Rule | Mode |
|---|---|
| O-IDS | `shadow` |
| O-CMD | `enforce` |
| O-CODE | `shadow` |
| O-WORDS | `shadow` |
| O-SECRET | `enforce` |
| O-ENV | `shadow` |

**The allow-list** is `tests/helpers/discovery/allowed.yaml`: every `(rule, site)` key observed when D2 was
introduced, from the static scan and the introducing pull request's full CI run on both platforms. It may only
shrink.
- **On a pull request,** `assurance` runs `discovery_ratchet.py` over the findings that the tier's lane jobs wrote
  beside their lane reports.
  - A key not on the list is **new**. It is reported, and fails the run if its rule is in `enforce`.
  - A key added to the list relative to the base fails whatever its mode. The exception is an accepted residual,
    which is the operator's: it is recorded under `residuals` with its reason, and it passes only while the pull
    request carries the `operator-merge` label, read live. That label reserves the merge for the operator
    (AGENTS.md §5), so the operator's merge is the sign-off. Without it, the residual fails as growth, naming the
    key.
  - A rule's mode lowered from `enforce` against the base fails the same way, because it stops the rule failing
    anything: it passes only with that label.
  - A capture error fails the run on every event: an output left unjudged is not a pass.
- **On any run complete for it,** the same tool also reports every listed key no longer observed as **stale**: the
  run's tier is full and the assurance check passed, so every test ran and passed. That is main's full run, nightly,
  and a full-tier pull request, which therefore fails on the change that retires an output rather than reddening main
  after its merge. A reduced tier or a lost shard decides nothing stale, and says so. A stale key fails the run if its
  rule is in `enforce`, until a pull request removes it (`discovery_ratchet.py --remove`, which reads no reports). CI
  never commits the removal.
- **A failing key** comes first in the report and is never cut, with what fired, the test that reached it and what to
  do. Keys that fail nothing follow, up to 40 per list.
- **Static texts** are decided on every pull request by a fast-lane test
  (`test_the_static_texts_add_no_new_key_of_an_enforced_rule`), so a required job (`core`) carries the decision. The
  scan is complete, so its new and stale keys are decided on every run. The `discovery` lane, in its own workflow
  (`discovery.yml`), runs the same scan as a report.

**The `discovery` lane** is its own lane. `tests/helpers/lanes.py` collects `tests/discovery/` only with
`--lane discovery`, the same split as the vertical lane, and no tier requires it. `tests/unit/test_ci_tools.py`
proves both. The lane starts with the identity check of the specification's §5 (J2): the `aew` it imports must be
this checkout's `src` with the version its `pyproject.toml` declares, or the run aborts before anything is judged.

### 8.4 The code registry

Every refusal code the product defines, and the Lead or the operator can see, is listed below, with its meaning,
the causes allowed to use it, and the owner of the remedy. `tests/unit/test_discovery_registry.py` enumerates them,
and fails on any code missing here or listed here and no longer defined, so the registry cannot drift:
- every code the source writes, read by a scan in each form the product uses: a class's `code` (`aew.errors`, the
  dashboard's two request errors, the validation runner's two), a dict literal's `"code"` (`NOT_COMPLETED`, the
  bridge's `BRIDGE_ERROR`, the broker's `DEFECT`), a `code=` keyword, an `x.code =` assignment, and a constructor
  argument: a class whose `__init__` stores a parameter in `self.code`, or a dataclass with a `code` field, writes the
  literal its call sites pass (the dashboard's `CURSOR_INVALID` and `CURSOR_EXPIRED`);
- the typed surface's input refusals, `aew.surface.errors.CODES`.

The scan also finds codes that are not refusals: the assurance lint, Class 0 eligibility and dispatch blocker codes
(`LINT_*`, `CLASS0_*`, `ACCEPTANCE_INPUT_IN_SCOPE`, `INHERITED_ELEVATED_OBLIGATION`, `GATE_UNSATISFIABLE`,
`GIT_DRIVER_UNTRUSTED`, `PROTECTED_CONDITION_OVERLAP`, `FILES_CONFLICT`). They are entries in a refusal's details or a decision's reason codes, never a
refusal's code, so the test pins them as a named list outside the registry; one that is no longer written, or that
this registry lists, fails it.

**Outside the registry by namespace:** the dashboard's reason vocabulary (`dashboard/reasons.py`, and the reason codes
its projections compute, such as `ARCHITECTURE_*`, `MAP_STALE_*`, `RUN_CRASHED`, `RUN_LOST` and
`RECALL_NOT_IN_INVOCATIONS`). These explain a projection's state; they are never a refusal's code, and the registry
does not list them. The same holds for the steering loop's stop vocabulary (`STEERING_OFF`, `BLOCKED`,
`LOOP_DEADLINE` and the rest): the reasons the loop stops, which the Lead reads in steering status and notifications.
The test derives that namespace from `aew.harness.steering_loop`'s own top-level assignments, read from its source (a
name it imports is not its own), so a new stop code joins it as it is added; the scan reads a stop code even when it
is passed by a constant's name (`Stop(BLOCKED)`), resolving module constants in the calling module or imported from
another. A stop code that is also written anywhere outside the steering loop, or is one of the typed surface's codes,
is a refusal code too and keeps its row: today that is `STALE_AUTHORITY` and `STALE_POLICY`.

The configuration projection's data-code vocabulary (register F46.1) is outside the registry by namespace too: the
codes a successful read writes to describe a policy file's content (`document.yaml_error.code` and
`document.violations[].code`), never a refusal's code. Its one definition is `aew.engine.configuration.DATA_CODES`:
`YAML_SYNTAX`, `UNPROCESSABLE`, the execution policy's semantic codes and the schema keywords a violation names. The
test derives the namespace from it, and fails when a data code is also written outside that module, is one of the
typed surface's codes, or is listed here, so the vocabulary can never hide a refusal code.

O-CODE checks an observed refusal's cause against its code's row. The cause ids
are this registry's own vocabulary; the refusal schema will carry them.

| Code | Meaning | Allowed causes | Remedy owner |
|---|---|---|---|
| `AEW_ERROR` | An unclassified failure, the base of every error. No refusal should carry it | `unclassified` | engine |
| `USAGE` | Only malformed input, naming the field and the fault (invalid JSON versus the wrong type, U27). A required input that is missing counts as malformed: that is the Lead's reading of the specification's "only malformed input", not a change to it | `input_malformed`, `input_unset` | Lead |
| `NOT_FOUND` | A named object does not exist | `object_missing` | Lead |
| `PROJECT_NOT_FOUND` | No AEW project at the path | `project_missing` | operator |
| `VALIDATION_FAILED` | Input or a record fails its schema or a validation rule | `input_invalid`, `record_invalid` | Lead |
| `REPLY_NOT_IN_THREAD` | `in_reply_to` names no earlier message of the thread | `reply_target_invalid` | Lead |
| `REF_UNKNOWN` | A message ref names no AEW id, or is malformed | `ref_unknown` | Lead |
| `STALE_AUTHORITY` | A superseded Lead, or a revoked credential, attempted an authoritative write | `authority_superseded` | operator |
| `STALE_POLICY` | The legality policy in force is not the one a staged action was bound to | `policy_changed` | Lead |
| `STALE_REVISION` | Only a CAS mismatch. After A3, `CHANGED_SINCE_READ` carries the named semantic change | `cas_mismatch` | Lead |
| `PERMISSION_DENIED` | Only an authority that actually denied the caller. Never "seat held", and never "input not set or malformed" | `authority_denied` | operator |
| `OUTAGE_READ_REFUSED` | The independent outage reader carries this internal refusal as a D-01 Problem | `authentication_unqualified`, `invalid_request`, `not_found_or_not_disclosable`, `cursor_stale_or_unauthorized`, `owner_unavailable` | operator |
| `CAPABILITY_UNAVAILABLE` | A capability switched off for the project, or refused where it was called | `capability_off` | operator |
| `OPERATOR_AUTHORIZATION_REQUIRED` | The operation needs the operator's out-of-band authorization | `operator_authorization_missing` | operator |
| `REF_OUT_OF_SCOPE` | A worker's message ref names something outside its own unit, thread, Ticket and runs | `ref_out_of_scope` | Lead |
| `OBSERVATION_MUTATED` | A read-only invocation changed its observation workspace | `observation_mutated` | Lead |
| `WORKSPACE_MUTATED` | An evaluated workspace no longer holds what it was dispatched to evaluate | `workspace_mutated` | Lead |
| `ILLEGAL_TRANSITION` | Only a transition-table refusal, naming the state | `transition_refused` | Lead |
| `CHANGED_SINCE_READ` | The item or approval subject changed since it was read. Read it again and make a new decision. | `changed_since_read` | Lead |
| `GATE_UNSATISFIED` | A gate the transition requires is not met | `gate_unmet` | Lead |
| `DISPOSITION_REQUIRED` | A finding or claim that policy marks for disposition has none | `disposition_missing` | Lead |
| `CARD_CHOICE_REQUIRED` | A stage cannot choose the card a required gate needs | `card_ambiguous`, `card_missing` | Lead |
| `DEPENDENCY_UNSATISFIED` | A unit's dependency is not met | `dependency_unmet` | Lead |
| `OBLIGATIONS_DROPPED` | A move or promotion that would lower a unit's inherited obligations is refused (EW-U05.g) | `obligations_lowered` | Lead |
| `CONCURRENCY_LIMIT` | A concurrency bound is reached | `concurrency_bound` | Lead |
| `STALE_CANDIDATE` | The authoritative ref moved, so the integration candidate must be rebuilt | `ref_moved` | engine |
| `QUEUE_ORDER` | An earlier integration queue entry can integrate now | `queue_order` | engine |
| `LEASE_HELD` | Another queue entry holds the integration lease | `lease_held` | engine |
| `LEASE_NOT_HELD` | The operation runs only under the Ticket's own integration lease | `lease_not_held` | engine |
| `LEASE_RECONCILE_REQUIRED` | The integration lease lost its custodian | `lease_orphaned` | Lead |
| `INPUT_STALE` | A consumed source-bound record no longer matches its source | `input_stale` | Lead |
| `DISPATCH_REFUSED` | The dispatch predicate refused, naming every blocking condition | `dispatch_predicate` | Lead |
| `STEERING_NOT_CONFIGURED` | A steering command on a project whose policy names no steering mode | `steering_unconfigured` | operator |
| `MIGRATION_REQUIRED` | The project's control state is v1 and must be migrated first | `migration_pending` | Lead |
| `MESSAGING_DISABLED` | A coordination message while messaging is off | `messaging_off` | operator |
| `WAIT_UNSUPPORTED` | The worker adapter or platform has no qualified foreground wait binding | `wait_binding_unavailable` | engine |
| `WAIT_BINDING_LOST_ON_RECONNECT` | The event stream dropped since the last observed step boundary. Retry from a foreground shell call in a new step | `wait_binding_lost` | engine |
| `WAIT_OUTSIDE_A_STEP` | No foreground shell call became available within the worker wait's grace | `wait_outside_step` | engine |
| `TURN_END_NEEDS_MESSAGING` | `harness send --when turn-end` while messaging is off | `messaging_off` | operator |
| `PENDING_LEAD_MESSAGE` | The run submitted a report while a previously admitted Lead message remained unincorporated into a subsequent worker result. A Lead message recorded before submission is incorporated by a report from the same invocation that lists it as delivered. The definition excludes a forged unposted line, a superseded unposted message and a superseded post never confirmed delivered. | `pending_lead_message` | Lead |
| `MESSAGING_SNAPSHOT_MISMATCH` | A send to a run whose launch snapshot of the messaging switch disagrees with the project's | `messaging_switch_changed` | Lead |
| `COORDINATION_LIMIT` | A coordination message beyond one of its bounds | `coordination_bound` | Lead |
| `LEAD_INBOX_FULL` | The thread already holds the most worker messages not yet shown to the Lead | `inbox_full` | Lead |
| `IDEMPOTENCY_CONFLICT` | An idempotency id already names a message with other content | `idempotency_conflict` | Lead |
| `NOT_A_WORKER` | A coordination message to an invocation that is not a role-bearing worker | `recipient_not_worker` | Lead |
| `RECIPIENT_INDEPENDENT` | A coordination message to an independent confirmer | `recipient_independent` | Lead |
| `RUN_LIVE` | The invocation's latest run may still be running, so a relaunch needs `--replace` | `run_live` | Lead |
| `INTEGRITY_ERROR` | Durable state is damaged, or was modified outside the engine | `state_damaged` | operator |
| `HISTORY_MOVED` | A lock-free reader met a later commit: a race, not damage | `history_race` | engine |
| `DISPATCH_UNDECIDED` | An engine defect: an invocation or run created without a dispatch decision | `engine_defect` | engine |
| `THREAD_UNSEALED` | An engine defect: an invocation ended without its thread sealed | `engine_defect` | engine |
| `MAP_ARTIFACT_CORRUPT` | A project-map artifact no longer hashes to its name, or fails its schema | `map_corrupt` | operator |
| `MAP_REGISTRY_INVALID` | The project-map registry is malformed | `map_registry_invalid` | operator |
| `MAP_ARTIFACT_NONDETERMINISTIC` | Regenerating the selected map gave different bytes | `map_nondeterministic` | operator |
| `MAP_CURRENTNESS_UNPROVEN` | A project map cannot be generated or labelled current from complete inputs | `map_inputs_incomplete` | operator |
| `WORKSPACE_NOT_AUTHORITY` | A workspace copy of AEW state was used as if it were authoritative | `workspace_copy` | Lead |
| `GIT_ERROR` | A git command failed | `git_failed` | operator |
| `LOCK_TIMEOUT` | The control lock could not be taken in time | `lock_contended` | engine |
| `UNAVAILABLE` | This environment cannot provide a capability | `environment_lacks_capability` | operator |
| `HARNESS_ERROR` | A harness run could not be started, supervised or reached | `harness_unreachable` | operator |
| `HARNESS_INCOMPATIBLE` | The harness is unknown, or lacks a capability, model or variant the run needs | `harness_incompatible` | operator |
| `HARNESS_LAUNCH_FAILED` | The launch was committed, but its supervisor did not take custody | `supervisor_no_custody` | Lead |
| `CONTAINMENT_UNAVAILABLE` | Policy requires OS containment, and the run's sandbox could not be established | `containment_unavailable` | operator |
| `VALIDATION_CONTAINMENT_UNAVAILABLE` | Checks mode on a host whose containment cannot keep the candidate immutable while the checks run | `containment_unavailable` | operator |
| `VALIDATION_RUNNING` | Another validation run of this candidate is executing | `validation_running` | engine |
| `INVALID_REQUEST` | A dashboard request outside the contract's bounds or vocabulary | `request_invalid` | operator |
| `INVALID_ARGUMENTS` | A typed-tool call whose arguments are outside the tool's schema | `input_malformed`, `input_unset` | Lead |
| `UNKNOWN_TOOL` | A typed-tool call naming no tool of the contract | `tool_unknown` | Lead |
| `TOOL_NOT_BUILT` | A typed-tool call naming a tool that is designed but not built | `tool_not_built` | Lead |
| `TOOL_NOT_EXPOSED` | A typed-tool call naming a tool the session's profile does not expose | `tool_not_exposed` | Lead |
| `BROKER_UNREACHABLE` | The Lead broker could not be reached, so nothing ran | `broker_unreachable` | operator |
| `NOT_COMPLETED` | The `cli` escape's command answered `ok: false`: it did not do what was asked | `command_not_completed` | Lead |
| `BRIDGE_ERROR` | A worker's bridge request failed inside the supervisor with an unexpected error; the worker's CLI shows it as the refusal | `engine_defect` | engine |
| `DEFECT` | The Lead broker's record of a typed-tool call that produced no answer at all | `engine_defect` | engine |
| `CURSOR_INVALID` | A dashboard request's page cursor is malformed or does not belong to the request (400) | `cursor_invalid` | operator |
| `CURSOR_EXPIRED` | A dashboard request's page cursor is past its lifetime (409) | `cursor_expired` | operator |

The dashboard's `CAPABILITY_UNAVAILABLE` is the same code as `aew.errors`' and shares its row.

### 8.5 Acceptance: the specification's §6 rows for DX1

Each row's witness, found by the static scan over `e993fd7`'s product and guides, or by D2's runtime capture.

| Row | Witness |
|---|---|
| U1 | O-IDS: `static:docs/guides/quickstart.md`, the line `aew authority accept C-001 --class decisions --expect-rev N`. The guide has a bare `C-001` in a fenced block, not `<C-001>`. |
| U10 | No static text names `aew harness runs`: the specification's known gap. |
| U15 | O-ENV: `static:lead-system+guide`. |
| U27 (O-IDS) | The specification's witness, an `expect_rev: N` in a static text, never existed: no text at `e993fd7` contains it. The `N` reached the Lead through the runtime hints `--expect-rev N`, which D2 captures: `O-IDS tool:status\|result` and `O-IDS cli:aew status\|result`. Those keys are U27's witness. |
| U29 | None now. CS-4 addendum 12 put the per-session hidden-input form in the guides (the designer, 2026-11-01), and the refusals of `aew opencode`, `aew lead session` and the like show it on the lines under the ask, so O-SECRET passes both. `test_the_products_own_refusals_show_the_safe_path_and_read_as_no_ask` holds that, and `test_an_ask_with_the_form_on_the_next_line_passes_and_each_near_miss_does_not` that the ask without the form still fails. |
| U31 | O-IDS: `aew harness wait <run>` in `LEAD_SYSTEM`, the guide and `lead-guide.md`. |
