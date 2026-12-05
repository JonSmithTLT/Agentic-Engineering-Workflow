The kit's Lead launch passed `-- --model <model>` to `aew opencode`, which passed it on to the TUI. OpenCode 2.2.6's
TUI takes no model option in any position and refuses it ("Unrecognized flag: --model in command opencode"), so the
kit's real-model run could not start its Lead. The scripted dry run never saw this because the fake OpenCode accepted
any argument. `aew opencode -- --model` (or `-m`) now sets the Lead agent's model in the Lead's configuration and
refuses any TUI option 2.2.6 does not take, before anything starts. The fake TUI refuses what 2.2.6 refuses, from a
copy of 2.2.6's options recorded from the pinned binary (`tests/fixtures/opencode/tui-argv-2.2.6.json`). Which model
the TUI's first prompt runs on is still E212's measurement.
