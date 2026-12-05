**This row waits for I-6's settings door (the operator, 2026-11-30; design workspace record
`2026-11-30-operator-e331-ships-e164-waits.md`, `984ac71`).** I-6's `ADOPT_MANIFEST_EDIT` supersedes the one-step
write-and-adopt paths (STG-14's F46.2 note), and the operator's direction of 2026-11-14 asks for one settings
mechanism. The operator:

> "yes, ship E331 now and E164 waits for I-6"

What the record decides for this row: `aew policy route` and `aew policy model allow` are delivered as typed settings
through I-6's settings door (#632 PR C3), not as one-step commands first. V4's strict case waits with it; it cannot
pass before the wire in any case. Until then, this row's Now-list placement (item 29) is held, and its When says so.
The Work cell's one-step shape is what I-6's design replaces; it is rewritten when that design names the typed
settings.

**Cited, not implemented.** This note records the operator's ruling; it builds nothing.
