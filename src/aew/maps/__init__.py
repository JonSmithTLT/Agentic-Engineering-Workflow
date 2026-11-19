"""Build and read derived maps for navigating a project.

``gitobjects`` exposes the tracked files at a commit to ``structural``, which
builds a map using a declared ruleset. ``canonical`` assigns deterministic
artifact identities. ``store`` writes the artifacts, registry and log under
``.aew/local/maps/`` on their own revision sequence. ``freshness`` checks
whether a map still describes the requested commit, and ``service`` serves
the map commands and refresh paths.

Map records supply navigation context. Workflow authority remains with the
engine. ADR-0015 describes the storage and registry.
"""
