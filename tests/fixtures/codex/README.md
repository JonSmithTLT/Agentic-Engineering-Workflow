# Codex fixtures

The pinned facts of the Codex probe pack (`tools/harness_qualify/codex.py`): `schema-<version>.json` (the generated
app-server schema's methods, fields and digest) and `facts-<version>.json` (behaviour with the scripted loopback model
and AEW's lockdown). They are written only by a run of the pack against the real binary
(`python tools/harness_qualify --harness codex --binary <codex> --out <dir> --no-network --write-fixtures`), never by
hand and never from the test stand-in.

0.174.0's are pinned here, from a run against that binary on Linux under `--no-network` (every check passed). A run
of another version reports each fact that differs from them.
