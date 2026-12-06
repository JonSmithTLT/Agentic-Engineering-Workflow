**Q3 is answered (the operator, 2026-11-30; design workspace record
`2026-11-30-operator-fresh-publish-pin-and-batched-publishing.md`, `4f6ac51`).** This row's Work, Source and When now
say so, and its decisions-due item is removed.

The operator chose option (a) of three ((b) a narrow carry-over for a byte-identical diff, an amendment; (c) carry
over any re-verified rebuild): "a, keep the fresh PIN for now. on teh condition that this is on a push/publish and not
every ticket or commit". The designer then explained that a PIN is only ever at publish, but that each code-changing
Ticket publishes on its own today, and that batching removes the per-Ticket PIN; the operator chose: "2, batched
publishing with one PIN."

What the record decides:
1. **A rebuilt candidate needs a fresh publish PIN.** AOI-07.c and I4-05 stand unchanged. `vertical-uat.md` §4 is
   amended in this row's pull request so that V1 compatible-move expects the second publish PIN within its budget,
   rather than counting it as a breach. "For now": the operator may revisit option (b) if the measured count of
   rebuild PINs warrants it.
2. **A PIN is only ever at publish,** never at a commit, a worker run, a review or a check.
3. **Batched publishing** under one `APPROVE_INTEGRATION` consent is its own row, E406, after V-01. V-01 publishes one
   Ticket per case and is unchanged by it.
4. **E403's principle, applied:** G3 binds what the confirmer showed, and AEW fills the digest and revision bindings
   from what it rendered (E403's note of this day).

**Cited, not implemented.** This note records the operator's ruling; it builds nothing. The amendment of
`vertical-uat.md` §4 is this row's pull request.
