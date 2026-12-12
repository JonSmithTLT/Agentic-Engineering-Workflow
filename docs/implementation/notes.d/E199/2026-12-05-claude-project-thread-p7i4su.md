The OpenCode 2.4.5 bump closes three more defaults, each set explicitly and each a field the capability probe now
requires, so a release that respells one fails closed. The top-level `automations` key is set off. From 2.4.0 it is on
by default, and it lets an agent schedule prompts, Code Mode scripts and shell commands that outlive its turn.
`experimental.video_generate` is set off: it is a background video tool, like `image_generate`. Both are in
`projection.CLOSED` and `CLOSED_EXPERIMENTAL`. Every OpenCode AEW starts also gets `OPENCODE_DISABLE_CLAUDE_CODE` and
`OPENCODE_DISABLE_CLAUDE_CODE_PROMPT` (`capabilities.CLAUDE_CODE_SWITCHES`). From 2.3.1 OpenCode reads `CLAUDE.md`
where a project has no `AGENTS.md`, and falls back to the user's `~/.claude/CLAUDE.md`. Measured on 2.4.5, the home
file reached the model request with the compatibility plugin off (2.2.6: it did not), and the switch stops it.
Containment already hides `~/.claude`, and the switch covers the uncontained runs. The verdicts are in
`tools/harness_qualify/verdicts/opencode.yaml` under `2.4.5`.
