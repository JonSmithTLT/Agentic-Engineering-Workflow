# Codex fixtures

The pinned facts of the Codex probe pack (`tools/harness_qualify/codex.py`): `schema-<version>.json` (the generated
app-server schema's methods, fields and digest) and `facts-<version>.json` (behaviour with the scripted loopback model
and AEW's lockdown). They are written only by a run of the pack against the real binary
(`python tools/harness_qualify --harness codex --binary <codex> --out <dir> --no-network --write-fixtures`), never by
hand and never from the test stand-in.

Until that run lands here, there are no pinned facts: every fact the pack measures is reported as new.
