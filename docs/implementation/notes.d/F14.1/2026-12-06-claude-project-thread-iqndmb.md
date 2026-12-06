**A deterministic decomposition lint, warnings only.** `aew plan lint <Story|Epic>` used to refuse a parent; it now
reports a parent's decomposition, and refuses only `--revision` there. For every parent at or below the one named, it
warns of two open mutating Ticket children whose accepted plans' `affected_paths` can name a common path (the conflict
check's glob intersection) while no dependency edge, followed transitively, orders one after the other
(`LINT_SIBLING_OVERLAP_UNORDERED`). An edge to a Story or Epic waits on everything below it. An open mutating child
with no accepted plan, or one naming no affected paths, is reported as unknown (`LINT_SIBLING_OVERLAP_UNKNOWN`) when
it has an open mutating sibling, never as clear. Only children of the same parent are compared: Tickets under
different Stories of one Epic are not. Under an F8 requirements intake it also warns, from the coverage that F8's note
of this day describes, of requirements no Ticket's current trace names, stale ones included
(`LINT_REQUIREMENT_UNCOVERED`, on the objective only) and of open Tickets below with no trace (`LINT_CHILD_UNTRACED`)
or a stale one (`LINT_CHILD_TRACE_STALE`).

Everything here is a warning. Nothing runs it at plan acceptance, and it changes no gate or dispatch. This row's
structured `interactions[]` and its parallelism verdicts are not built: the lint is only the deterministic overlap
evidence that the row says the engine supplies. Whether any of these warnings should block, and at which class, is
the designer's.

**What remains.** This row's `interactions[]` and its parallelism verdicts; running the lint at parent plan
acceptance; comparing Tickets across different parents; and which of these warnings block, at which class.
