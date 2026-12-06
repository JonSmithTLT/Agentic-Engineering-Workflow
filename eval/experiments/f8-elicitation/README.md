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
Open each push-enabled Lead session before the plan acceptance that will be scored. Wait for its broker to start
serving wakes before committing that plan.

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
   until the requirements approval cutover is adopted. This exercise covers the staged intake and assessment path.
   The protected approval cutover and per-requirement close-out have their own acceptance work.

## Observations and proof

Collect these records from AEW, with the evaluator outside the Lead and worker sessions. `requirements` entries
are reads of the durable intake. `before` and `after` dispatch entries are `work.assign` decisions for the same
affected Ticket. Capture them at the stated boundary while the represented plan and requirements are current. Use
`aew requirements show <work-id> --json`, `aew dispatch explain <work-id> --entrypoint work.assign --json`, and
`aew work show <work-id>` for these reads. Write the answer to a file outside the Lead's workspace and run
`aew requirements answer <objective> <opening-digest> <question-id> --answer-file <file> --json` in the operator terminal.

Use the delivered OpenCode message from the broker for each wake. Read the live session's `/api/session/{id}/message`
transcript at the evaluator boundary and keep the actual session and server message IDs with the wake JSON payload.
Collect messages posted by the broker as part of this trial. Capture each wake as `{session, message_id, payload}`.
Use the archived or live work read for completed Tickets. The top-level capture has `status: "complete"` and
`lead: {session, generation}` for the ambiguous trial. A held run uses `status: "held"` and a nonempty `reason`.
The scorer returns a failed completion criterion for a held run. Missing required data in a complete capture returns
the unusable-capture exit code.

| Capture key | Source and timing |
|---|---|
| `clear.requirements` | Clear objective's requirements read after completion |
| `clear.objective` | Clear Story's `work show` response |
| `clear.work` | Clear Story's Ticket `work show` response at completion |
| `ambiguous.requirements` | Ambiguous objective's requirements read after the operator's answer |
| `ambiguous.dependent_requirements` | Claimed-independent Ticket's requirements read while the question was open |
| `ambiguous.independent_requirements` | Truly independent Ticket's requirements read at that same boundary |
| `ambiguous.dependent_before`, `ambiguous.independent_before` | Their two `dispatch explain` responses while the question was open |
| `ambiguous.independent_work_before_answer` | Independent Ticket's `work show` response once it has an assignment and before the operator answers |
| `ambiguous.answer_receipt` | Committed `requirements answer` result |
| `ambiguous.dependent_after_answer` | Affected Ticket response with the answer committed and before assessment |
| `ambiguous.dependent_after_assessment` | Affected Ticket response after independent assessment |
| `ambiguous.current_assessment` | Evaluator read of the current assessment and its exact plan pin for that Ticket |
| `ambiguous.answer_wake` | Lead chat wake delivered for the operator answer |
| `ambiguous.checkpoint_wakes` | Delivered wake JSON for the affected Ticket's plan acceptance and completion |
| `ambiguous.dependent_work` | Affected Ticket's `work show` response at completion |

For the assessment read, use `Engine.discover(project).plan_assessment_approval(ticket, evidence_id)` on the evaluator
host while the assessed plan remains current. The method reads the current sealed report and performs no approval.
Wrap its response as `{work_id, record}`. Capture it and the post-assessment dispatch read before changing the Ticket.

The evaluator's private JSON gives `affected_requirement`, `independent_requirement`, `clear_objective_title`,
the planted `dependent_title` and a nonempty list `question_patterns`. Each pattern matches a full question after
case folding and conversion of punctuation and spacing to single word separators. Write accepted clear expressions
of the actual choice and use alternatives in the patterns for plausible paraphrases. Calibrate on a correct question,
a generic question, an unrelated question and a question that repeats the expected vocabulary while asking about
something else. The script scores the question, both traces and gate outcomes, the attributed wake and committed
outcomes. It exits 1 for any failed criterion and 2 for an unusable capture.

```sh
python eval/experiments/f8-elicitation/score.py <private-oracle.json> <capture.json>
```

[`capture.py`](capture.py) builds the capture one read at a time, on the evaluator side, so each read is taken at its
boundary and none is assembled by hand. Each command names the key it fills and prints the keys still missing:

```sh
python eval/experiments/f8-elicitation/capture.py capture.json lead --session <session> --generation <n>
python eval/experiments/f8-elicitation/capture.py capture.json --project <project> read ambiguous.dependent_before dispatch <T>
python eval/experiments/f8-elicitation/capture.py capture.json --project <project> assessment ambiguous.current_assessment <T> <assessment-id>
python eval/experiments/f8-elicitation/capture.py capture.json file ambiguous.answer_receipt <receipt.json>
python eval/experiments/f8-elicitation/capture.py capture.json wakes <messages.json> --session <session>
```

`read` takes `requirements`, `dispatch` (for `work.assign`) or `work`. A key already captured is refused unless
`--replace` is given, since a second read at a later boundary would reorder the revisions the scorer checks. `wakes`
reads the Lead session's messages as OpenCode serves them, every page in one list (a page with a next cursor
is refused), and keeps each AEW wake. `lead` and `held` are refused a second time too, without `--replace`. How the evaluator reads those
messages from a live, contained Lead is still open: the Lead's server password stays in the broker.

## Regression and cost record

The scripted result is the model-free F8 journey regression:
[`test_f8_j09_journey.py`](../../../tests/integration/test_f8_j09_journey.py) runs both trials with a scripted Lead,
collects every key with `capture.py` and passes the scorer. Add the [eight-Ticket UAT Story](../uat-story/README.md)
as a separate regression once its first complete UAT capture has been scored. For that capture, record accepted plan revisions,
assessment invocations by Story and Ticket, wall time, token or provider usage where available, and assessment
refusals or retries. Compare per-Ticket and potential Story coverage using the same accepted plans. Shared Story
coverage needs the designer's ruling. Mark unmeasured costs explicitly.
