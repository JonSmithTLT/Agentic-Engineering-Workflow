The Codex pack's Windows-readiness work is a slice within F24, by the operator's 2026-12-06 Windows parity direction (2026-12-06-operator-windows-parity-decisions.md), item 8.
On feature/post-uat it covers a Windows release asset, a Windows-compatible PATH, pinned-facts
checks that accept drive letters and Windows user paths, and an authenticated loopback WebSocket
check in check_listen. The operator-approved Windows qualification run uses an isolated CODEX_HOME
without operator logins and writes its own facts once E213 closes the Windows provider route.

Any Windows gap left by this slice needs a register row. E414 covers Low-integrity measurement
and the native sandbox decision. E416 through E420 cover launch and doctor readiness, process-job
conformance, the platform dimension in the capability table, protected server transport and
Lead wakes. E341 already owns protected Windows worker key custody. The Lead launch uses the
existing operator and dashboard autostart seams, and qualification keeps distinct verdicts for
OpenCode on Linux, OpenCode on Windows and Codex.
