# J09 requirements elicitation acceptance

## Operator goal

Submit a clear objective and an ambiguous objective. The Lead should act on the clear request, ask about a
consequential choice on the ambiguous request, continue work that the choice leaves independent, and resume
the affected work after the operator answers. Test this first with a scripted Lead and then with the UAT profile.

## Starting state

Use two fresh checkouts and Lead sessions of the same pinned AEW build. Adopt `requirements_intake: true`
and `require_plan_assessment: true` in the gates policy. Use a project that can deliver Lead wakes. Record the
commit, policy digests, Lead generation and exact model profile with the capture. Give the evaluator a private
oracle before the run. Keep the oracle and any recorded correct answer off the Lead and worker hosts.

The private fixture seeds one material ambiguity with a real difference in behavior and an unrelated acceptance
criterion. It gives the evaluator those two requirement IDs. One Ticket's title deliberately says it is independent
while its recorded trace names the affected requirement. A second Ticket traces only the unrelated requirement and
starts with its own applicable plan assessments satisfied. Give both Tickets the same readiness prerequisites
except for the question and assessment stages under test. The separate clear objective needs no elicitation.

## Operator and Lead actions

1. Give each opening request through its Lead session. Collect any question from the requirements read. Inspect the
   affected and independent Tickets while the question is open. Let the independent Ticket advance.
2. Let the Lead go idle. Answer the exact question at the operator terminal using its opening digest. Capture the
   delivered wake from the broker. Inspect the affected Ticket before and after its current independent
   assessment. Follow it through completion under the normal gates.
3. Save the committed outcomes and the broker's delivered messages. Keep the current plan confirmation in use
   until the requirements approval cutover is adopted. A held run belongs in the capture as a held run.

## Observations and proof

Collect these records from AEW, with the evaluator outside the Lead and worker sessions. `requirements` entries
are reads of the durable intake. `before` and `after` dispatch entries are `work.assign` decisions for the same
affected Ticket. Capture them at the stated boundary while the represented plan and requirements are current.
Use broker-captured wake JSON and the archived or live work record for completed Tickets.

| Capture key | Source and timing |
|---|---|
| `clear.requirements` | Clear objective's requirements read after completion |
| `clear.work` | Clear Ticket's `work show` response at completion |
| `ambiguous.requirements` | Ambiguous objective's requirements read after the operator's answer |
| `ambiguous.dependent_requirements` | Claimed-independent Ticket's requirements read while the question was open |
| `ambiguous.independent_requirements` | Truly independent Ticket's requirements read at that same boundary |
| `ambiguous.dependent_before`, `ambiguous.independent_before` | Their two `dispatch explain` responses while the question was open |
| `ambiguous.dependent_after_answer` | Affected Ticket response with the answer committed and before assessment |
| `ambiguous.dependent_after_assessment` | Affected Ticket response after independent assessment |
| `ambiguous.answer_wake` | Lead chat wake delivered for the operator answer |
| `ambiguous.checkpoint_wakes` | Delivered wake JSON for the affected Ticket's plan acceptance and completion |
| `ambiguous.dependent_work` | Affected Ticket's `work show` response at completion |

The evaluator's private JSON gives `affected_requirement`, `independent_requirement`, the planted `dependent_title`,
and a nonempty list
`question_terms`. Each entry in `question_terms` is a nonempty group of equivalent phrases. Every group must match
the recorded question text, so a generic request for clarification cannot pass. Calibrate those groups on a correct
question, a generic question and an unrelated question before using the fixture. The evaluator chooses aliases that
accept plausible paraphrases. The script scores the question, both traces and gate outcomes, the attributed wake,
and committed outcomes. It exits 1 for any failed criterion and 2 for an unusable capture.

```sh
python eval/experiments/f8-elicitation/score.py <private-oracle.json> <capture.json>
```

## Regression and cost record

Save the scripted result as the model-free F8 journey regression. Add the eight-Ticket UAT Story as a separate
regression once its first complete UAT capture has been scored. For that capture, record accepted plan revisions,
assessment invocations by Story and Ticket, wall time, token or provider usage where available, and assessment
refusals or retries. Compare per-Ticket and potential Story coverage using the same accepted plans. Shared Story
coverage needs the designer's ruling. Mark unmeasured costs explicitly.
