**The flake register's GitHub reads are retried, bounded (2026-11-30).** The nightly `flake-queue` job reads the last
seven days of runs, checks and sighting indexes through `gh api`, each read once. On 2026-11-30 one GraphQL read of
check-run details answered HTTP 502 (run 46503343187), and the job failed ("gh: HTTP 502") although every test lane had
passed.

Every `gh api` call in `tools/flake_register.py` goes through `_gh_read`, and so do the evidence tools in `tools/ci/`
that import it, so the fix is there, with the bound the evidence scanner's download uses (the 2026-11-26 note): a read
that fails transiently, a 5xx or 429 reply, a dropped connection or a timeout, is tried up to 3 times, 2 s and 4 s
apart. Any other failure (a 401 or 404, or a GraphQL error in a 200 reply) fails at once, as does any call that changes
something (an explicit non-GET method, or fields with no method, which gh sends as a POST; a GraphQL mutation), so a
write is never repeated. A read that fails every attempt raises an error naming the call, the attempts and the last
error. Tests: `test_a_read_answered_with_a_502_is_retried_and_returns_the_next_answer`,
`test_a_permanent_failure_or_a_failed_write_fails_on_the_first_attempt` and
`test_a_read_that_fails_every_attempt_names_the_call_the_attempts_and_the_last_error`
(`tests/unit/test_flake_register.py`). This is a failed API read before any test, so it stays out of the flake register,
which records tests and sessions (the 2026-11-11 note).

**What remains**: E3 stays open, as it watches CI for load-sensitive timing, which is ongoing. Of this defect: the
job's own `gh label`, `gh issue list` and `gh issue edit`/`create` steps in `.github/workflows/nightly.yml` are single
attempts still; they were not changed, as the observed failure was a read inside the tool.
