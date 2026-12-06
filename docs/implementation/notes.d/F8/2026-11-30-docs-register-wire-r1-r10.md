**The operator's answers of 2026-11-30 to the designer's V-01 wire design (R5, R6 and R10).**

**R5: the Lead accepts Ticket plans; the operator accepts the overarching approach** (design workspace record
`2026-11-30-operator-lead-accepts-ticket-plans.md`, `c2fac4a`). The operator's three statements disagreed: 2026-11-08
(the plan is reported and the operator can object), 2026-11-26 (accepting a Ticket's plan is the operator's decision,
built as #618's `aew operator confirm plan`), and their F8 draft of 2026-11-30 (the operator approves requirements and
the Lead accepts plans). The operator:

> "a, the lead accepts plans per 11-08. my idea was accepting the overarching appraoch which is basically the requiremtns in plan form. not each individual tickets plan"

What the record decides:
1. The Lead accepts each Ticket's plan (11-08 stands). The plan is reported to the operator, who may object. F8's
   independent plan assessment, which records the assessor's minimum justified class, is the check before dependent
   dispatch.
2. The operator accepts the overarching approach: the objective and scope above a Ticket (W01, W16), tiered by F8's
   class table, and not each Ticket's plan.
3. The 2026-11-26 ruling and #618's `aew operator confirm plan` retire at F8's cutover, not before. Until then, today's
   behaviour stands (E350's note of this day).
4. **Owed, for the operator's adoption:** an amendment of the classification (W02) and I5-PROFILE that narrows W02 to
   scope change and takes Ticket-plan acceptance out of it. The designer drafts it with F8's design. The record decides
   the direction and changes no adopted text.
5. V-01: after the cutover, V1's step 5 is the approach approval at its class's tier; for Class 0 to 1 that is a "done
   when" line with no PIN, and the oracle takes step 5's protection from the Ticket's class. Before the cutover, step 5
   is unchanged.

**R6: the operator's requests become records AEW can trace work to** (design workspace record
`2026-11-30-operator-recorded-instructions.md`, `abe9b26`). The operator:

> "c, capture with the command as fallback. so basiucally this is making my requiremnts in chat records aaew can link tasks too? then i can in the dashboard ort the lead can also say yup this is TEH EXACT thing teh operator asked for explixcitly andf the requiremnt this is fulfilling"

What the record decides:
1. Capture: AEW records the operator's own chat turns as instruction records, from the operator's turn itself and
   never from the Lead's account, each with an id. Fallback: an operator command (for example `aew ask "<request>"`)
   records a request wherever capture is unavailable.
2. Before it is built, the capture is verified to exist: that AEW can tell the operator's turn apart from the Lead's on
   the chat server it hosts (A-58).
3. Order: it is F8's first piece, before E391.
4. The purpose: a trace from the operator's exact words, through the requirement they became, to the Tickets and
   evidence that fulfil it, shown on the dashboard and by the Lead. *The designer's reading, not the operator's words:*
   the record holds the operator's words verbatim; turning them into requirements is the Lead's, approved by the
   operator as the overarching approach (R5), so a trace shows both.
5. No PIN and no approval is added.

**R10: the Lead creates and removes Tickets freely while the requirement stays serviced** (design workspace record
`2026-11-30-operator-lead-manages-tickets-requirements-stay-serviced.md`, `f78a3b6`). Today the Lead can cancel any
Ticket (`work cancel` and `work transition` are in `LEAD_REACHABLE`, `src/aew/harness/lead_broker.py:146-149`); on the wire, cancelling
or replacing a Ticket is W03 `CANCEL_OR_REPLACE_TICKET` (`PROTECTED_G3`, WIS), the operator's PIN-protected judgment.
The operator observed:

> "almost the only time ive seena  lead cancle a ticket is ebcause of a bug in aew. sooo im unsure of removing that lever"

To the designer's option (d), the operator answered:

> "yup i agree with d. a lead should be able to creatre anbd delete ticketrs hwoever it wants as longs as the underlying requiremnt is still ebing servicerd"

What the record decides (its principle: Tickets are the Lead's means; the requirement is what is protected):
1. A Lead change that leaves every traced requirement serviced, by some open Ticket or by delivered evidence, is the
   Lead's and needs no PIN: removing its own Ticket, or replacing a Ticket with others that carry the same
   requirements.
2. A Ticket whose removal would leave a traced requirement unserviced is set aside, not cancelled: immediately and
   reversibly, with a required reason, shown as a checkpoint and on the dashboard beside the requirement. The Lead
   brings it back, or the operator makes it a real cancel with W03's PIN. Dropping a requirement is always the
   operator's act.
3. A set-aside whose reason is an AEW defect records its evidence as a bug signal, so AEW counts how often it strands
   its own Tickets.
4. "Serviced" is read from this row's requirement trace, never from the Lead's own labelling.
5. Until the trace and W03 are built, today's Lead cancel is unchanged; no PR removes it.

W03 has no register row of its own. Whether W03's text needs an amendment to name the set-aside and the requirement
test is checked when its design is drafted, and anything that loosens W03 goes back to the operator.

**Cited, not implemented.** This note records the operator's rulings; it builds nothing.
