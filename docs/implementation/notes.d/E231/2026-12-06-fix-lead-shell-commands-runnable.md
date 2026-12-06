**Every shell command AEW hands the Lead runs as given and says what it does (2026-12-06).** The first real-model UAT
run's Lead looked up `--help` nine times. None led to misuse; each followed a command AEW's own text named bare: the
runnable forms sit in the guide's sections, `status` and `resume` attached shell fallbacks (`integrate requeue`,
`work dispose`) as argv with no line saying what they do, and the `recovery` section's relaunch line named
`aew harness status` and its `launch_argv` rather than a command.

- **One owner for a command's purpose:** the parser's own `help=`, read by `aew.cli.purposes`. Every argv a typed
  result offers carries it beside it: an action's and a decision's `cli_purpose`, the projection's own `cli_purpose` by
  the `cli_fallback` key, `harness_status`'s `launch_purpose`, and the reads' `plan_accept_purpose`,
  `hierarchy_purpose`, `staff_purpose`, an approval subject's `purpose` and an input's `acknowledgement_purpose`. The
  19 subcommands registered with no `help=` got one, and the help lines a Lead is handed say what the command does,
  with no tracker ids. The payload shapes are additive (`surface.schema.json`). The status read's promote argv offers
  `--to <story|epic>`, the choices its parser takes, where it said `<kind>`, and its move argv `--parent <S>`.
- **`harness_status` with no invocation** now gives each relaunchable current run its own `launch_argv` (the
  named-invocation answer's form), so a lost or crashed run's relaunch needs no second call.
- **Guide text:** every `aew <words>` in the core and the sections runs as printed. The core's bare `aew evidence
  ingest` has its arguments; a transition and the authority candidates' accept and reject are said without a bare
  command; `plan lint` and the history commands have their arguments. The `setup` section gives the operator's own
  `aew authority accept` and `reject` forms, on a line that says they are refused here. The `recovery` section gains
  the failed integration verification: from AWAITING_DISPOSITION, requeue it, return it to RUNNING, replan it, or
  cancel it and draft a replacement. These are the engine's own hint for that state, and
  `tests/integration/test_failed_integration_routes.py` runs each printed command from there. Its relaunch line says
  "a lost or crashed run" with the runnable relaunch form.
- **The guard,** `tests/unit/test_lead_shell_commands.py`: the guide, core and sections, and the Lead's system text in
  every variant, each command runnable or a mention its line explains (refused here, from the broker's own lists; or a
  steering command `contract.steer_commands` writes whole); every argv the projection's source and its owners can
  offer has a purpose; the offered payloads carry the parser's line (`printed_commands.offered_problems`, also in the
  exits walk over every state). The steering allowance covers the system text's own lines only. Planted controls: a
  bare command, a nonexistent subcommand, a complete one, a bare steering command outside the system text.

**Measured with the pool gate's own render:** the core is 5 B smaller, messaging on (10,603 -> 10,598 B) and off
(10,383 -> 10,378 B); the system, join and MCP bytes are unchanged.
