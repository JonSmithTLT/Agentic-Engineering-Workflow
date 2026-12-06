**The classes and what each requires move back into the core (2026-12-06).** The guide's core now holds a block,
"Classes and what each requires here": each risk class in one line (a shortening of its definition, kept beside it in
`guide.CLASS_TEXT`), then the per-class gates rendered from the project's gates policy. The per-class gate lines moved
from the `gates` section, so the core is their only owner. `aew guide classes` keeps the full definitions, their examples, the Class 0 eligibility predicate and "Class 0 is still evidenced", and
its pointer also fires when a Ticket's class is raised (`aew work reclassify`). The `gates` section is gone: its per-class lines and
the checks not configured yet (shown only when some are unconfigured) are in the core's block, and its Class 0 paragraph is in `classes`.

**Why: the back-to-core rule.** The first real-model UAT run logged `aew guide classes` and `aew guide gates` read
together in both of its working Lead sessions (2 of 2), each time just before a Ticket was created. The old triggers
("you choose or change a Ticket's class", "you plan a Ticket or choose its class") fire on every draft, so the pointer
saved nothing in a run that drafts Tickets. The operator approved the move on 2026-12-06: "so yes if you also agree
adding those 2 into teh core makes sense then do so", and said the 2026-11-25 "harshly strip down" instruction "didnt
mean never when empirical eviddence comes in showing adding more to the core would benefit".

**Measured with the pool gate's own render** against main 6970e1de: the core grows 1,130 B, messaging on
(9,473 -> 10,603 B) and off (9,253 -> 10,383 B), and by the same 1,130 B with maps.reads off. The pool goes from
27,901 to 29,031 B on and from 27,677 to 28,807 B off. The growth is the pool record's `classes_and_gates_in_core`
allocation, taken from `operator_reserve` (8,669 -> 7,539 B); the 40,000 B cap is unchanged. The estimate was about
900 B; the per-class gate text is the policy's own and was not shortened.
