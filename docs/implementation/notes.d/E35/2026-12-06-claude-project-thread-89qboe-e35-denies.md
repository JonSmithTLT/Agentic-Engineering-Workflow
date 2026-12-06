**Built (`claude/project-thread-89qboe-e35-denies`, into `feature/post-uat`): a worker run denies `execute` and
`browser` by name.** `projection.ALWAYS_DENIED` gains both, so every worker run's rules deny them after every allow,
beside the leading `*` deny, as the Lead's rules already state `browser`. Checked against the OpenCode 2.2.6 binary's
own strings (npm `@opencode/cli-linux-x64@2.2.6`, the pinned release): its browser tools carry `permission:"browser"`,
and its code-mode tool is named `execute`. No run was made: **unverified live.** The two projection goldens gain the
two rules; `tests/unit/test_lead_contained.py` checks the guarantee for each worker role, with and without web access
and skills.

**What remains** (unchanged otherwise): the "nothing else loaded" scenario on the model-visible request;
`tool_output` limits; `HarnessAdapter.capabilities()` and `LaunchContract`'s `skills`, `tools_allowed` and
`native_sandbox` with the label line; H-1's C1 compaction re-probe on 2.2.6; and H-2 and H-3. The seams, H-2 and H-3 are
frozen (SYS-50).
