**The classes and what each requires move back into the core (2026-12-06).** The guide's core now holds a block,
"Classes and what each requires here": each risk class in one line (a shortening of its definition, kept beside it in
`guide.CLASS_TEXT`), then the per-class gates rendered from the project's gates policy. The per-class gate lines moved
from the `gates` section, so the core is their only owner. `aew guide classes` keeps the full definitions, their
examples and the Class 0 eligibility predicate; `aew guide gates` keeps "Class 0 is still evidenced" and the checks
not configured yet. Their pointers now name only that: classes "when a Ticket may be Class 0, or a Class 0 Ticket is
refused"; gates "when a gate blocks a Ticket".

**Why: the back-to-core rule.** The first real-model UAT run logged `aew guide classes` and `aew guide gates` read
together in both of its working Lead sessions (2 of 2), each time just before a Ticket was created. The old triggers
("you choose or change a Ticket's class", "you plan a Ticket or choose its class") fire on every draft, so the pointer
saved nothing in a run that drafts Tickets. The operator approved the move on 2026-12-06: "so yes if you also agree
adding those 2 into teh core makes sense then do so", and said the 2026-11-25 "harshly strip down" instruction "didnt
mean never when empirical eviddence comes in showing adding more to the core would benefit".

**Measured with the pool gate's own render** against main 6970e1de: the core grows 1,082 B, messaging on
(9,473 -> 10,555 B) and off (9,253 -> 10,335 B), and by the same 1,082 B with maps.reads off. The pool goes from
27,901 to 28,983 B on and from 27,677 to 28,759 B off. The growth is the pool record's `classes_and_gates_in_core`
allocation, taken from `operator_reserve` (8,669 -> 7,587 B); the 40,000 B cap is unchanged. The estimate was about
900 B; the per-class gate text is the policy's own and was not shortened.
