**The operator's answers of 2026-11-30 to the designer's V-01 wire design (R1 and R9d).**

**R1: `ATTACH_LEAD` and `REATTACH_LEAD` stand adopted under A-25** (design workspace record
`2026-11-30-operator-attach-reattach-adopted.md`, `8feef97`). Asked whether builders may treat L02 and L03 as already
approved designs, each one G3 PIN, the operator answered: "right this is fine and approived i just hope i dont get
approver fatigue with addiung too many g3 approvals." Both stand adopted with their 0.9 targets, so this row and E382
build on adopted rows. The 2026-11-07 record's "stay `PROPOSED_ADDITION`" was the designer's wording, meaning not
built then. The shape of each action is still the designer's, on this row's decisions-due item.

**The operator's concern about approval fatigue is carried forward.** The record has the designer weigh every new G3
step against it and report the PIN count per V-01 path whenever one is added or removed. Batched publishing (E406) and
the standing seat consent (below) are the levers the records name against it.

**R9d: a standing seat consent per unchanged setup** (design workspace record
`2026-11-30-operator-standing-seat-consent.md`, `033f3a9`). The operator: "yes, standing seat consent per unchanged
setup". What the record decides:
- `ATTACH_LEAD` and `REATTACH_LEAD` take a standing consent per unchanged setup, the tuple (project, host, harness,
  model, profile binding). One G3 PIN establishes it; after that an attach or reattach with the same tuple asks
  nothing, if it originates from the operator's own local channel.
- A fresh PIN is needed on any change to the tuple, for `HANDOVER_LEAD` or `TAKEOVER_LEAD`, after a trust revocation
  (ADC-02.l) or the operator's withdrawal of the consent, and for any attach or reattach requested from anywhere else
  (the dashboard, another device, an automated or scheduled start, the auto-runner).
- Only the seat class changes; judgments, widening and protective actions stay as decided or adopted.
- It loosens A-25's and G3's per-act consent for L02 and L03, so it is an amendment: the designer drafts it on A-56's
  pattern (a standing consent, a re-ask on change, an inherited record, withdrawal), adopted by its bytes, with
  anything beyond the record's content going back to the operator first. **Until it is adopted and built, attach and
  reattach are one PIN each, as adopted.**

**Cited, not implemented.** This note records the operator's rulings; it builds nothing.
