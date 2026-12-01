"""Build and read derived maps for navigating a project.

``gitobjects.TrackedTree`` is the generator's only way to read a commit.
``structural`` builds a map from that tree using a declared ruleset.
``canonical`` assigns deterministic artifact identities. ``store`` writes
the artifacts, registry and log under
``.aew/local/maps/`` on their own revision sequence. ``freshness`` checks
whether a map still describes the requested commit without writing records
back. ``service`` serves the map commands and refresh paths.

Map records supply navigation context. Workflow authority remains with the
engine. ADR-0015 describes the storage and registry.
"""

# The evidence class of every map V-01 serves (A-14 P01-37; register E293). It follows the path that produced and
# stored the map, never what the map says of itself: maps are written by agent-reachable code into agent-reachable
# ``.aew/local/maps/``, with no protected producer or ingress, so every map is this class, whatever its digest,
# generator name or freshness says. A reader adds it; the artifact never carries it (a self-label is a claim), and
# selecting a map never changes it (the Lead's selection is local, not a shared qualified one: P01-38).
EVIDENCE_CLASS = "AGENT_REACHABLE_DERIVED"
