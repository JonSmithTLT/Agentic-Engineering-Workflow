**Phase 0 of the Codex adapter: a re-probe at the current pin** (operator, 2026-12-05: start with a fresh probe, no
product code, inside the feature freeze). The October evidence is Codex 0.160.0 and 0.162.1; Codex's current stable
release is 0.174.0 (4 December 2026, package SHA-256 `c354d087…a51013`). `eval/experiments/codex-probe/` holds a
standard-library probe and its runbook. Against a scripted loopback Responses model, with no key and no provider, it
measures each open question: what reaches the model by default and after switching off sub-agent, collaboration,
code-mode, app, plugin and memory features and every skill; whether a `dynamicTools` entry (behind `experimentalApi`)
is a direct function tool with its output returned through `item/tool/call`; whether `baseInstructions` replaces the
base prompt; D4's declared-window lever for compaction; `turn/start` on a busy thread, D5's steer cancel-and-resend,
and `thread/inject_items`; interrupt; command items and token usage; `thread/resume` after a restart; `model/list`; and
`app-server --listen unix://`. It also saves the generated app-server schema, the fixture a qualification pack would
pin. A read of the 0.174.0 binary's strings, not a run, shows `dynamicTools`, `DynamicToolSpec`, `experimentalApi`,
`baseInstructions`, `thread/inject_items`, `turn/steer` with `expectedTurnId`, `item/tool/call`, `model/list` and
`skills/config/write` all still present. Not run yet: the first run is the operator's, on the Rocky 8 VM, and its
record comes back here as a note with a go or no-go for pinning 0.174.x.

**What remains.** All of F24's Work: the probe's first real run and its reading (a go or no-go for pinning 0.174.x),
then, on a go, the Codex qualification pack, the worker adapter, credential and doctor parity, the Lead session and
messaging, and the kit and live lane. The row stays Unscheduled until the operator moves it.
