**Experimental persisted Python profile.** Run `aew init --map-symbols python-ast` at the top of a new
project. Init writes and pins the profile in `.aew/policy/execution.yaml`, then indexes tracked Python source and
stubs at the authoritative commit. On an existing project, adopt `maps.symbols: python-ast` with
`maps.reads: structural`, then have the Lead run `aew map generate`.

The index is derived data in `.aew/local/maps/semantic/python-ast.sqlite3`. A transaction publishes a sealed
snapshot of the commit and its path membership. Facts are reused by blob and extractor identity.
The build records elapsed time, paths covered, blobs parsed or reused, bytes read, and omitted inputs outside the
sealed facts. A failed initial build leaves project setup usable.

The Lead, worker bridge and CLI use the stored index for definition lookup and outlines. Workers read the
snapshot for their invocation base and use the Ticket's path scope. A Lead's dispatch builds the base's snapshot
(bounded, never failing the dispatch), and `aew map generate --commit <commit>` builds any other. A query at an
unindexed commit reports the missing snapshot and names that command as the Lead's step.
Cross-file resolution, C/C++ build configurations, background refresh, and retention of historical roots
remain work for the broader semantic map. Default-on requires measured task value under CAPR-B2.

The extractor key includes the interpreter's Python patch version, so a Python patch upgrade hides every stored
snapshot until the Lead runs `aew map generate` (or the next dispatch builds the base's snapshot).
