# Codex app-server probe (register F24, Phase 0)

**Status:** first run on 2026-12-05 against Codex 0.174.0 on the operator's Rocky 8 VM, under `--no-network`. Its
reading is F24's note of that day (`docs/implementation/notes.d/F24/`). That run found two probe defects, since fixed
(the `listen` socket directory and the `features list` home); `facts`, `tools.lockdown`, `progress` and `listen` are
due a re-run with the fixes.

## What it is for

AEW has no Codex adapter. Register row F24 owns one, and its first slice (F24.1, filed into F24 by the hold match)
is a probe with no product code. The October probes measured Codex 0.160.0 and 0.162.1
([probe 2](../../../docs/archive/reviews/architecture-review-2026-10-04/t9-live-probe-2-codex.md) and F24's note of
2026-11-07). Since then Codex has moved to 0.174.0 (stable, 4 December 2026). This probe re-measures the open
questions on the current pin, so the operator can decide whether a Codex pin is worth building an adapter on:

| Case | Question | Why it matters |
|---|---|---|
| `tools.baseline`, `tools.lockdown` | What reaches the model by default, and what is left once sub-agent, collaboration, code-mode, app, plugin and memory features and every skill are switched off? | 0.160.0 sent the collaboration tools and the `imagegen` skill whatever flags were set (probe 2, §2.4 and §2.5). |
| `tools.dynamic` | Does a `dynamicTools` entry (behind `experimentalApi`) reach the model as a direct function tool, is it called back through `item/tool/call`, and does its output reach the next request? | AEW's tools were deferred inside Codex's `exec` runtime in 0.160.0. Direct typed tools are the condition F24 names for a supportable pin. |
| `tools.base_instructions` | Does `baseInstructions` replace Codex's own base prompt? | The launch contract should be the model's instructions, not Codex's 19 KB prompt. |
| `compaction.small`, `compaction.large` | With usage at 95% of a 20,000-token window, does Codex compact when the declared window is 20,000, and not when it is 2,000,000? | The designer's D4: prefer an AEW-owned budget if declaring a larger window lets AEW act first; otherwise record native compaction as a residual. |
| `steer` | Is `turn/start` on a busy thread refused or steered? Does `turn/steer` abort the in-flight call and re-send it with the input? Does `thread/inject_items` with a developer message reach the next request? | D5, the push-wake queue gap, and the non-operator mark. |
| `interrupt` | Does `turn/interrupt` end a held turn and keep the thread? | `interrupt_turn` in the capability table. |
| `progress` | What item notifications does a shell call produce, and does `thread/tokenUsage/updated` carry the provider's usage as reported? | `read_progress`, `read_usage` and `report_step_and_shell_calls`, all recorded as "not probed yet". |
| `resume` | After a restart on the same home, does `thread/resume` bring the first turn back into the next request? | Thread loss and relaunch (AEW-FR-23.e). |
| `model_list` | What does `model/list` return with only AEW's provider configured? | `read_model_list` for `aew doctor`. |
| `listen` | Does `app-server --listen unix://<path>` create its socket, and with what mode? | The Lead launch shape: AEW hosts the app-server, the operator runs `codex --remote`. |
| `facts` | Version, binary SHA-256, `features list`, and the generated app-server JSON schema. | The schema is the fixture a qualification pack will pin. |

The model is a scripted Responses endpoint on 127.0.0.1 that logs every request. There is no key, no provider and no
real model call. Each case gets a fresh private `CODEX_HOME` with the probe provider, `approval_policy = "never"`,
a read-only sandbox, hooks off and no inherited shell environment.

## Running it on the Rocky 8 VM

1. Download the release package and its signature bundle into a new, empty folder:
   `codex-package-x86_64-unknown-linux-musl.tar.gz` and its `.sigstore` from the `rust-v0.174.0` release of
   `openai/codex`. Check the SHA-256 is
   `c354d08714521549f1b7f68de00c1eceab1672ef621f421e803ba056a7a51013` (measured 2026-12-05), and verify the bundle
   with `cosign verify-blob` if cosign is installed. Unpack it into its own folder, not on `PATH`.
2. From a checkout of this branch, with any Python 3.11 or later (the probe uses only the standard library):

   ```bash
   python eval/experiments/codex-probe/probe.py --codex <unpacked>/bin/codex --out ~/codex-probe-$(date +%Y%m%d) --no-network
   ```

   `--no-network` reruns the probe under `bwrap --unshare-net`, so only loopback exists, and records that an outside
   connect failed. Without bwrap, run it without the flag; the record then says the network was not isolated.
3. It takes a few minutes. It writes `record.json`, `report.md`, the request bodies under `requests/`, the
   app-server logs under `logs/` and the generated schema under `schema/`. The request bodies hold Codex's own base
   prompt, so keep the output folder outside the checkout and share `report.md` and `record.json` only.
4. One case failing does not stop the rest; its error is in the record and in the report's last line. If
   `tools.lockdown` fails to start, a feature name in `LOCKDOWN_CANDIDATES` was refused: the app-server log names it.

## What comes after

The record goes into a note on F24 with a reading of each question, and a go or no-go for pinning 0.174.x. A go
starts Phase 1, the Codex qualification pack in `tools/harness_qualify`, which needs F24 moved off Unscheduled by the
operator.
