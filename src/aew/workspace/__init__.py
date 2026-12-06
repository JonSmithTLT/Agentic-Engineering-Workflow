"""Manage Git worktrees used for implementation, observation and integration.

``git`` runs Git commands with explicit environments. ``worktrees`` manages
the paths and lifecycle of the worktrees that the engine allocates to work.
``integration`` commits a gated workspace, builds a candidate on the current
authoritative commit, updates the ref only if it still points to the expected
commit and synchronizes the authoritative checkout. Synchronization checks
all affected paths before writing and refuses to overwrite unrelated edits.

The engine selects candidates, validates evidence and grants the authority to
publish. ADR-0004 describes the integration workflow.
"""
