"""Fingerprint the Git tree and workspace contents that evidence refers to.

``fingerprint`` computes the Git tree id of the workspace's relevant inputs
(tracked files, untracked files not ignored, declared ignored inputs, minus
``.aew/`` and exclusions) in a temporary index, hashing it in the repository's
object format where it must not be stored. It also reads HEAD's tree and the
paths that differ between trees. Read-only processes calculate object IDs
without writing those objects to the repository.

The engine compares fingerprints when deciding whether passing evidence
still applies. ADR-0002 describes the snapshot boundary.
"""
