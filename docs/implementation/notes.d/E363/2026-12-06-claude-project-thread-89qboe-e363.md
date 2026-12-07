**Built on first use, not at import** (2026-12-06, on `feature/post-uat`): the four reference modules that built
their analysis at import (`tests/integration/test_reference_layout.py`, `_concurrency`, `_control_keys`, `_writers`)
now build it in module-local cached functions on first use, so collecting them, as a `-k` or another file's run does,
parses nothing. The register's YAML has one `once` owner, `tests/helpers/register_data.py`, read by
`tests/unit/test_register.py` and `tests/unit/test_docs_merge.py`; every use that changes the data already takes a
`copy.deepcopy` first. Collection time per module (`pytest --collect-only`, before and after): `_layout` 10.16 s to
0.59 s, `_control_keys` 9.23 s to 0.61 s, `_writers` 9.59 s to 0.57 s, `_concurrency` 8.85 s to 0.60 s,
`test_register` 1.11 s to 0.64 s, `test_docs_merge` 1.01 s to 0.52 s.

**What remains** (2026-12-06): the integration, regression and acceptance lanes' modules measured after their tests
in serial; the nightly `reference` run is the first to measure them all. The snapshotted planned-Ticket state is E42's.
