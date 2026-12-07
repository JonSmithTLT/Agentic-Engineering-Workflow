**Closed by this branch (2026-12-06).** `knowledge.evidence.seal` stores a record body's line breaks as line feeds, a
carriage return that no line feed follows included, before it seals it: the body rule the frontmatter renderer already
applied to a carriage return and line feed pair. The seal is then made over exactly the text that the universal-newline
read in `knowledge.evidence.read` gives back, so the record verifies on every later read. Normalising, rather than
refusing such a body at `submit`, is what that existing rule implies, and it is what the read already did to the body:
only the seal disagreed. The seal read itself is unchanged, so a record sealed before this change with a lone carriage
return in its body still fails its seal and is still removed by hand. The test is
`test_an_evidence_body_with_a_lone_carriage_return_never_fails_its_own_seal` in
`tests/integration/test_record_body.py`, which submits such a body, ingests it and accepts the unit.
