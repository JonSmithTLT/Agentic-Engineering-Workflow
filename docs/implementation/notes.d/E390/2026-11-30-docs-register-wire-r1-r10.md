**The operator's answers of 2026-11-30 to the designer's V-01 wire design (R4, R5 and R7), as they bear on
`DECIDE_WORK_PROPOSAL`.**

**R4:** the G3 PIN on the confirmer is the operator's decision itself, and the Lead's chat question goes (E383's note
of this day, with the operator's words).

**R5: the Lead accepts Ticket plans; the operator accepts the overarching approach** (F8's note of this day, with the
operator's words). For this row, the record decides that the operator's approval is the objective and scope above a
Ticket (W01, W16), tiered by F8's class table, and that W02 is to be narrowed to scope change by an amendment the
designer drafts with F8's design. Until F8's cutover, today's behaviour stands, so step 5 is unchanged before it.

**R7: the G3 wire's owner list gains WIS, CNI and R01** (design workspace record
`2026-11-30-operator-g3-owner-list-amendment.md`, `f4e58ff`). The operator: "yes adopt it, batch the reinstall".
What the record decides:
1. The amendment's content is adopted: `ConsumeRequest.owner` (`g3/aew_g3/g3-wire.schema.json`) gains `WIS`, `CNI`
   and `R01`, and SET_STEERING_MODE's `ADC` label and the overlay bridge for it are retired. AEV is not added until it
   has a G3-protected action.
2. The designer prepares the amended pinned schema with no change beyond those three values and the bridge's
   retirement; any change beyond that comes back to the operator before it is pinned. The frozen A-26 and A-37 copies
   are not edited: the amendment is a new pinned version beside them. This row's decisions-due item holds the bytes.
3. The G3 reinstall is batched with #632 PR A3's G3 wire change: one reinstall per host, by the operator. If the two
   cannot land together, the operator is told before either reinstall is due.
4. It unblocks this row (WIS) and E383 (CNI) on the G3 side, and the bridge's retirement.

**Cited, not implemented.** This note records the operator's rulings; it builds nothing.
