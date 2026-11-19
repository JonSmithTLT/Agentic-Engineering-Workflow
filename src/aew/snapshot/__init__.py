"""Fingerprint the Git tree and workspace contents that evidence refers to.

``fingerprint`` combines the tracked tree, the changed and untracked paths
included by the snapshot rules and the repository's Git object format. It
supports reading a commit directly and calculating the tree for a workspace
without updating its real index. Read-only processes calculate object IDs
without writing those objects to the repository.

The engine compares fingerprints when deciding whether passing evidence
still applies. ADR-0002 describes the snapshot boundary.
"""
