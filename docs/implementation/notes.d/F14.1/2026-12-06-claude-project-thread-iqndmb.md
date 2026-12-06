**A deterministic decomposition lint, warnings only.** `aew plan lint <Story|Epic>` used to refuse a parent; it now
reports a parent's decomposition, and refuses only `--revision` there. For every parent at or below the one named, it
warns of two open mutating Ticket children whose accepted plans' `affected_paths` overlap while no dependency edge,
followed transitively, orders one after the other (`LINT_SIBLING_OVERLAP_UNORDERED`). An edge to a Story or Epic
waits on everything below it. Under an F8 requirements intake it also warns, from the coverage that F8's note of this
day describes, of requirements no Ticket's trace names (`LINT_REQUIREMENT_UNCOVERED`, on the objective only) and of
open Tickets below with no trace (`LINT_CHILD_UNTRACED`) or a stale one (`LINT_CHILD_TRACE_STALE`).

Everything here is a warning. Nothing runs it at plan acceptance, and it changes no gate or dispatch. This row's
structured `interactions[]` and its parallelism verdicts are not built: the lint is only the deterministic overlap
evidence that the row says the engine supplies. Whether any of these warnings should block, and at which class, is
the designer's.
