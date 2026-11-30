# F19 feature-cell delivery plan

**Status.** Proposed implementation and evaluation briefs as of 2026-11-30. The operator authorized feature cells
in the order recorded on November 26. The Q7 workflow comparison and its slices remain frozen. The shared walker and
paired report have landed. The next deliverables are the model-free role-run arm and the first cell, subject to the
decisions below. [Operator ruling](../implementation/notes.d/F19/2026-11-26-docs-f19-refinement-decisions.md) ·
[Shared walker delivery](../implementation/notes.d/F19/2026-11-27-refactor-f19-shared-walker.md)

## What the repository already proves

| Observation | Evidence |
|---|---|
| REPORT-1 has three scripted pack variants and a calibrated evaluator. Its fixed worker and zero budget establish delivery and scoring only. | [Rehearsal](../../eval/experiments/context-pack-rehearsal/README.md) |
| The common walker handles schedule order, retries and the attempt ledger. The existing runner checks preregistered inputs and arm configuration before registration. | [Walker](../../eval/aew_eval/walk.py) · [Runner](../../eval/aew_eval/runner.py) · [Ledger](../../eval/aew_eval/ledger.py) |
| The held-out ruling keeps private material and the scoring oracle off the model-controlled arm host. The current split releases scripted arms only, and the local runner refuses held-out model cells even with deferred scoring. | [Held-out ruling](../design/decisions-2026-10-06-f19-held-out-corpus-isolation.md) · [Release policy](../../eval/aew_eval/campaign.py) · [Arm host](../../eval/aew_eval/armhost.py) · [Runner](../../eval/aew_eval/runner.py) |
| E368's core plus pointers shipped through the production launch path. Its published byte measurements describe the new delivery. Worker outcomes still need a comparison. | [E368 delivery and measurements](../implementation/notes.d/E368/2026-11-28-feat-e368-worker-packs-core-pointers.md) |

## Decisions before the arm and paid cells

- **Designer D-1 and D-2.** Recommend a separate role-run arm that launches one AEW worker using the product's
  own invocation, containment, custody bridge and evidence submission. Use adopted product switches where they
  express the treatment. Use two pinned product builds for E368. Keep the existing adapter-level pack variants
  available for model-free delivery qualification. A scored pack pilot that expects submitted AEW evidence needs
  a designer-approved way to deliver its three variants through custody. If none is adopted, report the scripted
  rehearsal as the pilot's delivery evidence and seek a ruling before scheduling the paid pilot or moving on.
- **Designer D-3.** Name the admissible meter and its cap semantics for feature cells. If only harness usage is
  approved, record its provenance and completeness, label it as a lower bound and charge the cap when unknown.
  The shared walker reserves each block's attempt caps. The raw arm can overshoot between polls, so show that
  the chosen meter and stopping guard bound the remaining exposure before charging against the hard total.
  [Existing spend rules](../../eval/aew_eval/spend.py) · [Walker budget](../../eval/aew_eval/walk.py)
- **Designer D-6 and D-7.** Decide the threshold and outcome format and whether any public fixture with a
  private oracle can support a decision. Recommend REPORT-1 for pilot evidence and privately staged cases on a
  separate arm host for deciding evidence. Freeze the primary outcome, allowable regressions, exclusions, pair
  rules and retry treatment before collecting scores. Preserve the remaining D-4, D-5 and D-8 decisions for the
  cells that depend on them. [Designer questions](f19-refinement-proposal-2026-11-26.md#the-designers)
- **Operator O-6 and O-7.** Select and re-qualify the provider, exact model and effort on the target OpenCode
  runtime. Confirm that E368's shipped rewrite is the treatment to measure. To build the contrast, verify that the
  pre-merge first parent `d58c6ee060ce85c83ab30291863cc6fbdc916054` and the merged commit
  `50863324614c1d342ff9d7e21e24209c0ffc9b33` both support the same held worker profile and trial conditions. If other
  launch differences affect the outcome, report them and qualify the result as a comparison of the whole E368 change.

## Implementation briefs

### Role-run arm and model-free qualification

After D-1 and D-2, implement the role-run adapter through F19's existing arm and runner interfaces. Bind each attempt
to the exact product build, fixture digest, accepted plan, role card and skill versions, harness and model profile,
execution policy, and wall-clock limit. Before registering, refuse unresolved pins, unavailable custody or containment,
and missing credentials. Stage one released fixture in a fresh work directory. Use the normal worker launch and
record the delivered contract and evidence hashes, sanitized terminal result, relevant usage and final source tree.
Leave setup and cleanup outside the model's permissions. Reuse the existing attempt and recovery machinery.

Prove delivery with a fake OpenCode worker using the actual typed evidence submission. Plant a bad pin, a missing
credential, a failed launch, a timeout and an interrupted attempt. Check that preflight refusals create no attempt,
that registered failures close or reconcile exactly once, and that a following case uses a fresh workspace. Use the
arm-host boundary for held-out trials. That route is blocked today. Before any such trial, obtain designer and
operator clearance for a feature-cell release path, show accepted isolation preflight and prove model-arm delivery
through it. Keep the frozen Q7 slices outside that change. No private oracle, another case, score records or
evaluator credentials belong in the arm payload. [Arm interface](../../eval/aew_eval/arms.py) ·
[Raw arm precedent](../../eval/aew_eval/raw.py)

### Pack pilot and E368 deciding cell

The first brief is REPORT-1 with three conditions and five repetitions. Match the task, source tree, accepted plan,
role, skills, tooling and model across conditions. Use the calibrated public case to verify that a result can be
exported and scored and that evidence submission works in every proposed arm. Keep delivery qualification distinct
from any claim about worker performance.

The research proposed REPORT-1 and three lower-bound cases. All four are public, and the lower-bound lane was used
previously to qualify models. Treat them as pilot material unless D-7 explicitly accepts a case on evidence. For the
E368 deciding cell, qualify fresh eligible fixtures and private oracles, plus the held-out release route above,
before freezing the schedule. Compare the two pinned builds and pair attempts by case and repetition. Use the
preregistered seed, retain all registered outcomes, and state any unmatched pairs. Record verified completion,
constraint preservation and additional sources cited in the submitted artifact and verified independently. Actual
tool reads remain unmeasured without a separately qualified session reader. Report trust failures and refusals
separately. Compare bytes and usage as secondary outcomes. Before release, freeze the fixture digests and calibrate
the private source checks and expected outputs against known-good and known-bad controls.
Report scores on any public pilot cases separately. [Cell design and quantities](f19-refinement-proposal-2026-11-26.md#44-fixtures-and-spend) ·
[Lower-bound history](../../eval/experiments/lower-bound-qualification/README.md)

| Cell | Attempts | Reserved at $0.50 per attempt | Sequential time budget at 20 minutes each |
|---|---:|---:|---:|
| Pack pilot | 15 | $7.50 | 5 hours |
| E368 | 24 | $12.00 | 8 hours |

Check the reconciled cumulative ledger before each batch. Count retries toward the shared feature-cell envelope of
132 attempts and a $75 hard total, with review at $37.50 and an additional $10 allocation for the skill cell. Stop
at the first isolation failure, broken pin, unmeasurable spending bound or exhausted allowance. Paid profile
requalification and the pinned campaign wait for the operator's approval and availability, in addition to the
designer decisions above. The subsequent order is skills, recovery, maps, then verifier.
