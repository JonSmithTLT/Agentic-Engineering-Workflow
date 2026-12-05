OpenCode 2.4.4 adds two managed policy actions, `experimental.tool.auto` and `experimental.permission.save`, which
`tools/harness_qualify` lists as adoptable on 2.4.5. Their verdict in the 2.4.5 bump is hold, like the 2.2.6 policy
actions: a policy is only ever an extra layer, and adopting one needs Codex to declare it too. `experimental.policies`
is still served beside the top-level `policies` on 2.4.5, and both enums list `provider.use`, so the Lead's provider
deny is unchanged.
