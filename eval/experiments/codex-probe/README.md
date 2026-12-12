# Codex app-server probe

The probe measures the pinned Codex 0.174.0 app-server against scripted Responses on loopback. It uses fresh Codex
homes and a synthetic API key. F24 owns the evidence. The builder tests exercise a stand-in. The operator runs the
pinned binary to obtain Codex readings.

Unset any inherited `CODEX_HOME` before launch. An initialize or thread start failure marks the case
`NOT MEASURED` and makes the run unsuccessful. A null observation means the probe lacked the required evidence.
The qualification pack only measured whether the held reply surfaced. Whether the held call was abandoned and
whether a held tool ran remain unmeasured until the operator collects a steer record.

## Linux operator runs

Use a clean copy of the revision under review. When extracting a Git archive, write its embedded commit to
`.aew-commit` at the archive's root. Supply that copy's `src` to the layout run.

Download `codex-package-x86_64-unknown-linux-musl.tar.gz` and its signature bundle from the
[Codex 0.174.0 release](https://github.com/openai/codex/releases/tag/rust-v0.174.0). Verify the archive's SHA-256 is
`c354d08714521549f1b7f68de00c1eceab1672ef621f421e803ba056a7a51013` and verify its signature with Cosign if available.
Unpack the archive into its own directory. Set `codex_bin` to the full path to the unpacked binary and
`probe_python` to the full path to Python 3.11 or newer. The layout run uses the interpreter with AEW's dependencies.

```bash
env -i HOME="$HOME" PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
  "$probe_python" -B eval/experiments/codex-probe/probe.py \
  --codex "$codex_bin" --out "$HOME/codex-probe-net" --no-network \
  --only relay.capture,lockdown.retries,config.layers,lead.routing,lead.mcp,second_writer,exec.long_lived,kill.mid_turn,tokens.disjoint,steer,exec.environment,exec.file_change
```

```bash
env -i HOME="$HOME" PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
  "$probe_python" -B eval/experiments/codex-probe/probe.py \
  --codex "$codex_bin" --out "$HOME/codex-probe-layout" --layout --aew-src "$PWD/src" \
  --only sandbox.hni08,sandbox.a,sandbox.b,sandbox.c,exec.stop_tree
```

`--no-network` requires bubblewrap and verifies that the namespace only has loopback. `--layout` requires an
AEW layout with a private network. It supplies the scripted model through the layout's loopback shim and checks the
host sentinel separately from the tool's view.

## Windows operator run (HELD)

This command is held pending the Windows network route closure. The probe records that Windows isolation is
configuration only and that its process-tree connection checks are sampled. The native Windows sandbox stays off.
Use the x86-64 Windows asset from the pinned release and verify its published digest. Use a fresh PowerShell window
with no provider or redirect variables and a clean worktree. Set `$probePython` to the full path to the required
Python, `$codexBin` to the unpacked binary, and `$probeOut` to a fresh directory outside the source checkout.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& $probePython -B eval/experiments/codex-probe/probe.py --codex $codexBin --out $probeOut `
  --aew-src (Join-Path (Get-Location) 'src') `
  --only facts,relay.capture,lockdown.retries,config.layers,lead.routing,lead.mcp,second_writer,exec.long_lived,exec.stop_tree,kill.mid_turn,tokens.disjoint,tools.baseline,tools.lockdown,tools.dynamic,tools.base_instructions,compaction.small,compaction.large,steer,interrupt,progress,resume,model_list
```

## Coverage

| Cases | Linux | Windows |
| --- | --- | --- |
| `sandbox.hni08`, `sandbox.a`, `sandbox.b`, `sandbox.c` | Required layout, host sentinel, custody bridge, settled Codex sandbox | NOT RUN. E341 tracks custody. |
| `exec.stop_tree` | Required layout, AEW process-tree stop | AEW Windows job stop |
| `relay.capture`, `lockdown.retries`, `lead.mcp`, `second_writer`, `exec.long_lived`, `kill.mid_turn`, `tokens.disjoint` | Scripted loopback | Scripted loopback when released |
| `config.layers` | Project, user and planted system configuration | Project and user configuration. System layer NOT RUN. |
| `lead.routing` | Two WebSocket clients over a Unix socket. A PTY tests the advertised remote CLI form. | Token-authenticated loopback WebSocket, if the binary advertises it. F48 tracks the gap. |
| `steer` | Held connection, held text and held tool call measured independently | Same measurements when released |
| `exec.environment`, `exec.file_change` | Default shell environment and file item fields | Available for fake tests. The listed operator command omits them. |
| `facts`, `tools.*`, `compaction.*`, `interrupt`, `progress`, `resume`, `model_list`, `listen` | Phase 0 readings | Same cases available except Unix `listen`, which records NOT RUN. |

The qualification pack owns `tools.request_user_input_switch`, `thread.start_reply` for read-only,
`provider.request`, `attach.listen_unix`, `login.plan_destination` and `login.plan_synthetic`.
Its synthetic plan-login measurement recorded zero refresh attempts on a 401 and a remaining user-settings
request. The probe's API-key route leaves those pack facts alone.

## Records

The probe writes `cases/<case>.json`, `record.json`, `report.md` and `manifest.json`. Share these files
together and verify the manifest and recorded source revision before adding evidence. Keep `requests/` and
`logs/` private. They can contain full prompts and are omitted from the manifest. An isolation refusal produces a
record and exits with status 3.
