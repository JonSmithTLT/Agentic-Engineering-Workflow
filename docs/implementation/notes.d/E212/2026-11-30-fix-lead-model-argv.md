**The Lead's model is now set in its configuration (2026-11-30).** Two parts of this row's text no longer hold:
- **Work:** it says 2.2.6's TUI takes `--model`. OpenCode 2.2.6's TUI takes no model option. `opencode --server <URL> --model <m> <dir>` exits 1 with `Unrecognized flag: --model in command opencode`, as do `-m` and `--model=` (`tests/fixtures/opencode/tui-argv-2.2.6.json`, recorded from the pinned binary).
- **Notes:** it says `lead_config` sets no `model`. `aew opencode -- --model <provider/model>` now writes the model into the Lead's generated configuration: the `aew-lead` agent's `model` and the top-level `model` (`projection.lead_config`, `lead.tui_args`). 2.2.6 resolves the Lead agent to that model (`opencode debug agents`).

With no `--model`, the configuration still names no model, so the fallback order this row describes still applies.

**Follow-ons from the review, fixed in the next Lead-launch pull request:**
- A contained Lead starts with a model whose provider no relay serves. Refuse an unrelayed provider, or a certificate provider's unpinned model, in the contained branch (`lead.py`), with a test.
- The harness probe checks the top-level `model` spelling but not the agent-level one, which is the key that sets the Lead's model. Write both keys through `projection.config_model`, and require both in `capabilities.REQUIRED_FIELDS`.
