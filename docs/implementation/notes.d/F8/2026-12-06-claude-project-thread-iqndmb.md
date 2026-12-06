**Requirement coverage, read from the traces.** `aew requirements show <W>` now includes `coverage` for the
objective of `<W>`: each current requirement's status and the Tickets behind it, read from those Tickets' own traces,
finished and archived Tickets included. A requirement is `verified` when a DONE Ticket with a current trace has an
accepted passing verification claim for it, `delivered` when a DONE Ticket with a current trace names it without one
(a non-mutating Ticket, for example), `in_progress` when an open Ticket's current trace names it, `stale` when only
traces that are no longer current name it, and `unserviced` otherwise. CANCELLED Tickets never count, and titles and
labels play no part. Its `unserviced` list holds the `stale` and `unserviced` requirements. A trace is current
or not as a whole, as dispatch reads it, so changing one requirement's text makes every requirement on that Ticket's
trace `stale` there; a finished Ticket cannot be traced again, so a new Ticket carries them back. It also lists the
open Tickets with no trace and those whose trace is stale.

This is the "serviced" test of the operator's ruling of 2026-11-30 on Tickets (its rule 4), as a read only: it changes
no gate, dispatch, Lead text or cancel. Today's Lead cancel is unchanged, as that ruling's rule 5 requires.

**What remains.** The set-aside that would use it, the decomposition lint over a parent's children, and the
per-requirement close-out above.
