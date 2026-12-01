**The operator's answers of 2026-11-30 to the designer's V-01 wire design (R1, R9b and R9d).**

**R1:** `REATTACH_LEAD` (L03) stands adopted under A-25, with its 0.9 target; the operator's words are on E381's note
of this day.

**R9b: the seat-resume code stays only where G3 does not count** (design workspace record
`2026-11-30-operator-seat-resume-code-where-g3-does-not-count.md`, `22beae3`). The operator: "yes, keep the code only
where G3 doesnt count". What the record decides:
- Where G3 counts on the host (`aew.g3standing`), seat resume is `REATTACH_LEAD` with one PIN. A G3 failure or no
  answer holds the resume under G3-11; it never falls back to the typed code.
- Where G3 does not count (Windows, G3 not installed, or not qualified), the typed seat-resume code
  (`src/aew/engine/lead_ops.py`, `lead_resume`; the record cites it by an older line range) stays the resume path, and the operator sees the standing's reason and fix, as the steering
  raise does today.
- The vertical's counting: the code keeps counting under `pin_reentries` where it is used (Q5, 2026-11-26); a G3
  resume counts as the reopen step's PIN.

**R9d:** reattach takes the standing seat consent per unchanged setup from the operator's local channel, once its
amendment is adopted and built; until then it is one PIN, as adopted. The ruling and its conditions are on E381's
note of this day.

**Cited, not implemented.** This note records the operator's rulings; it builds nothing.
