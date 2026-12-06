**Phase 0 of the Codex adapter: a re-probe at the current pin** (operator, 2026-12-05: start with a fresh probe, no
product code, inside the feature freeze). The October evidence is Codex 0.160.0 and 0.162.1; Codex's current stable
release is 0.174.0 (4 December 2026, package SHA-256 `c354d087…a51013`, binary `3ad531ae…44c1f`).
`eval/experiments/codex-probe/` holds a standard-library probe and its runbook: a scripted loopback Responses model,
no key, no provider, a private `CODEX_HOME` per case.

**First run, 2026-12-05, the operator's Rocky 8.10 VM, under `bwrap --unshare-net` (an outside connect failed).**
Measured, not inferred:
- *Direct typed tools: met.* A `dynamicTools` entry on `thread/start` (with `experimentalApi`) reaches the model as a
  top-level function tool, not deferred; its call comes back as the server request `item/tool/call` (`tool`,
  `arguments`, `callId`, `supportedResultFormat`) and its output reaches the next request. This was the condition the
  row named for a supportable pin.
- *Surface lockdown: nearly met.* Codex's defaults offer 12 tools (the five `multi_agent_v1` sub-agent tools and three
  goal tools among them). With the sub-agent, collaboration, goal and related features off, 4 remain:
  `exec_command`, `write_stdin`, `view_image` and `request_user_input`; `request_user_input` survives
  `default_mode_request_user_input = false` and still needs a supported off switch. `skills/config/write` disabled all
  six bundled skills. Codex warns that `[features].multi_agent` is deprecated in favour of `[agents].enabled = false`.
- *`baseInstructions` replaces the base prompt:* the first request's input falls from 18,948 to 1,450 bytes; the text
  travels as a developer input item (the Responses `instructions` field is empty).
- *D4's lever works:* with usage at 95% of 20,000 tokens, a 20,000-token declared window makes Codex send a
  summarisation request before the next turn; a 2,000,000-token window makes none. The launch message survives the
  compaction. The usage events still report `modelContextWindow` 258,400 (fallback metadata for an unknown model),
  so what the adapter declares and what Codex reports need reconciling.
- *Steer does not cancel here:* a held model call was not aborted by `turn/steer`, nor by `turn/start` on the busy
  thread, which Codex accepts and folds into the running turn as a steer (no native queue, as recorded). Both inputs
  arrive in the next request. `turn/interrupt` does abort the held call (the probe saw the client go), so the probe
  can see an abort: D5's cancel-and-restart did not occur on this pin.
- `thread/inject_items` with a developer-role message reaches the next request with that role; `turn/interrupt` ends
  the turn `interrupted` and the thread takes a new turn; `thread/resume` after a restart on the same home carries the
  first turn; `thread/tokenUsage/updated` reports input, cached, output and reasoning tokens as the provider sent
  them, per call (`last`) and cumulative (`total`); a shell call is a `commandExecution` item with its command, cwd,
  process id, streamed output and completion.
- `model/list` answers from Codex's bundled OpenAI catalog with no provider request, not from the configured
  provider, so a doctor read must filter it.
- Two probe defects, fixed in the same pull request: `--listen unix://` refused a socket directory other users could
  write to (Codex requires an owner-only parent, as AEW's run directories are), and `features list` ran before its
  home existed. With `shell_environment_policy.inherit = "none"` the shell had no `PATH`; the probe now sets one.

**Re-run with the fixes (same day, same VM, no network):** `--listen unix://` now creates its socket, mode 0600, so
the Lead launch shape (AEW hosts the app-server, the operator runs `codex --remote`) holds on this pin. With a `PATH`
set, the shell call completes with exit code 0, its output, duration and start and end times on the item. Adding
`[agents].enabled = false` leaves the same 4 tools. `features list` names no flag that removes `request_user_input`
in the part read (`default_mode_request_user_input` is a separate, under-development flag, off by default); the probe
now keeps the whole listing.

**Reading: a go for building on a 0.174.x pin.** One residual for the adapter: `request_user_input` reaches the
model. Until a supported switch is found, the adapter must refuse it when called; how such a call reaches the
client was not probed, and the qualification pack checks both.

**What remains.** All of F24's Work. Of the probe F24.1 filed, this run covers the Rocky 8 VM under a bare
`bwrap --unshare-net`, not under AEW's own containment layout, and not Windows; both runs are still to do, and its
thread-loss question was measured only as a clean restart and `thread/resume`, not as a server killed mid-turn. Then,
with the row moved off Unscheduled by the operator, the
Codex qualification pack, the worker adapter, credential and doctor parity, the Lead session and messaging, and the
kit and live lane.
