**The CI tools' GitHub reads are retried, bounded (2026-11-30).** The nightly `flake-queue` job reads the last seven
days of runs, checks and sighting indexes through `gh api`, each read once. On 2026-11-30 one GraphQL read of check-run
details answered HTTP 502 (run 46503343187), and the job failed ("gh: HTTP 502") although every test lane had passed.

Every `gh api` call in `tools/flake_register.py` goes through `_gh_read`, and so do the evidence tools in `tools/ci/`
that import it, so the fix is there, with the bound the evidence scanner's download uses (the 2026-11-26 note): a read
that fails transiently (a 5xx or 429 reply, a dropped connection, a closed keep-alive connection, an HTTP/2 GOAWAY, or
a timeout) is tried up to 3 times, 2 s and 4 s apart. Any other failure (a 401 or 404, a 403 secondary rate limit, a
GraphQL error in a 200 reply, a DNS failure) fails at once. So does any call not shown to only read: the classifier is
an allow-list, so a method other than GET, a field or body in any spelling, or a GraphQL document that names
`mutation`, comes from a file, or is sent with `--input` counts as a change and is never repeated. An error raised
after more than one attempt names the call, the attempts and the last error. The other three `gh api` readers in
`tools/ci` now use it too: `tier.live_labels` (which had its own one-retry loop for any failure), `pin_shortcut`'s
run reads and `verify_evidence.github_jobs`.

A read that times out every attempt takes `GH_READ_WORST_S` (141 s) instead of 45 s. The cancel-ready jobs of
`evidence-proof.yml` poll for 600 s, so their limit rose from 12 to 14 minutes, keeping the 75 s they had for setup
(a test holds it). `prove_cancel_evidence.poll` can end that much per read after its window; only reads that time out
every attempt come near it, and the job's 46-minute limit then ends the job instead of the poll's error. The cancel
cleanup's lookup child (12 s) now writes its "unresolved" observation before its reads, so a child killed while a read
is retried still leaves one. These are failed API reads before any test, so they stay out of the flake register, which
records tests and sessions (the 2026-11-11 note).

Tests: in `tests/unit/test_flake_register.py`, a 502, 429, closed connection or GOAWAY retried; every write spelling
never retried; the repository's read shapes classified as reads; a permanent failure on its first attempt; a
permanent failure after a retry, and a read that fails every attempt, named with the attempts. In
`tests/unit/test_cancel_evidence.py`, the killed lookup and the cancel-ready budget; in `tests/unit/test_ci_tools.py`,
the labels read.

**What remains**: E3 stays open, as it watches CI for load-sensitive timing, which is ongoing. Of this defect: the
nightly job's own `gh label`, `gh issue list` and `gh issue edit`/`create` steps and `pin_shortcut`'s
`gh run download` calls are single attempts still; the observed failure was a read inside the tool.
