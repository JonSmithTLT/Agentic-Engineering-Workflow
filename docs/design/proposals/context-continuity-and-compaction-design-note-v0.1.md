# AEW Context Continuity and Compaction Cross-Cutting Design Note v0.1

**Date:** 2026-10-09  
**Status:** Designer proposal for Opus review — not yet governing  
**Scope:** Context compaction, continuation, resumability, role continuity, and interaction with F9/R8/R2-B/T9/Knowledge/Evidence  
**In this repository (ingested 2026-11-30):** a designer proposal, not governing. This is the note later records cite as C1, the context-continuity design: the [M6a and Codex decisions](../decisions-2026-10-10-m6a-conflicts-and-codex.md) (D4; its §3 says C1 has no register row), the [M4-H instrument and Claude Code decisions](../decisions-2026-10-10-m4h-instrument-and-claude-code.md) (D6), the frozen [cross-feature integration design v0.5](../cross-feature-integration-design-v0.5.md) (§18, field-log #13) and the E35 note of 2026-10-25. The last two cite a designer ruling on C1 (dated 2026-10-10 in v0.5) that, as the E35 note and D4 describe it, refines this note for bounded OpenCode workers (`compaction.auto=false`, an AEW-owned context budget and a controlled relaunch); the ruling's own text is not in this repository. Its work is tracked by the existing owners its §18 names (requirements ledger: this document is CCN). The text below is unchanged  
**Purpose:** Close the cross-cutting gap exposed by F9-A1: AEW already requires artifact-driven continuation after compaction, but several newer features now depend on a more explicit operational contract.

## 1. Why this note exists

F9-A1 exposed a broader issue than messaging:

> If a long-lived Lead or worker session compacts, what exactly must survive, what may be forgotten, and what does AEW reconstruct?

AEW already has the governing architectural principle:

- durable AEW state lives outside the transcript;
- `resume` must reconstruct from artifacts after session loss, compaction, model change, or operator interruption;
- harness-native compaction is an implementation detail;
- harness/model summaries are not authoritative state.

That principle is sound.

What is currently missing is a **cross-cutting operational contract** ensuring newer features all behave consistently under compaction.

Without that, F9, R8, R2-B, Evidence, Knowledge, review independence, capability projection, and Lead attention may each grow slightly different assumptions about what survives context loss.

This note proposes one shared contract rather than separate per-feature fixes.

## 2. Governing design intent

The proposed rule is:

> **Anything required for correct continuation after compaction must either already exist as durable AEW state or be deliberately classified as disposable working context. Nothing important may survive only because the harness happened to remember it.**

Compaction is a **context event**, not a workflow-state transition.

A harness may preserve conversational convenience through its own summary/compaction mechanism, but AEW must not rely on that summary for identity, authority, workflow state, Ticket/revision state, Evidence, accepted plan state, review/verification findings, capability grants, coordination history required for correct continuation, or current acceptance obligations.

AEW must be able to continue correctly even if the harness-generated compacted summary is incomplete or wrong.

## 3. Proposed cross-cutting invariant set

### C1. Compaction is not an AEW workflow transition

In-place harness compaction does not itself change:

```text
Lead generation
invocation identity
role
Ticket
Ticket revision
workspace
capability grant
risk/class
required gates
workflow state
authority
```

The same admitted invocation remains active unless another lifecycle rule changes it.

### C2. Harness summaries are non-authoritative

A model-generated or harness-generated compaction summary is conversational assistance only.

AEW must never infer:

```text
"harness summary says X"
    -> therefore X is durable AEW fact
```

### C3. Durable AEW state is the continuity substrate

Correct continuation is reconstructed from existing authoritative/durable sources, including as applicable:

```text
Ticket + current revision
accepted plan / plan slice
workflow state
workspace / source identity
Evidence / check receipts
open findings / blockers
coordination records
current role/profile/capabilities
accepted decisions / governing constraints
handoff note
attention / event cursor
```

### C4. Continuation is role-shaped

The continuation context must be assembled according to the same role/context policy that governs initial context.

Compaction must not weaken role isolation, reviewer/verifier independence, prohibited context classes, visibility scope, or capability boundaries.

### C5. Current state wins over remembered state

Continuation must revalidate current bindings.

If the Ticket revision, capability grant, accepted plan, workspace snapshot, finding set, or policy changed since the model last saw them, the continuation context must use the current governing state.

Old transcript memory cannot override current AEW state.

### C6. Important transient results must enter their normal durable path

If a result matters after compaction, it must be admitted through the normal AEW mechanism.

Examples:

```text
test result -> check receipt / Evidence
finding -> finding / Evidence / Knowledge as appropriate
coordination message -> F9 record
accepted decision -> decision record
progress needed after interruption -> handoff / derived progress
```

If a result remains only in the transcript and is never admitted, AEW may legitimately forget it after compaction.

### C7. Compaction summaries do not auto-enter Knowledge

Harness or model compaction summaries are not Knowledge candidates merely because they preserve prior conversation.

Normal Knowledge admission rules still apply.

### C8. Harness-native hooks are optional optimization

If a supported harness exposes a trustworthy pre/post-compaction hook, AEW may use it to improve continuity ergonomics.

The hook may trigger injection of AEW-owned continuation context.

The hook is not the continuity mechanism itself.

AEW must remain correct when the hook does not exist, changes across harness versions, compaction is not directly observable, or the session is lost and must be relaunched.

## 4. Distinguish three continuity cases

### 4.1 In-place compaction

```text
same AEW invocation
same harness session
same workspace
same authority
context compacted
```

Expected behavior:

```text
compaction occurs
    -> AEW reconstructs bounded continuation context
    -> current bindings are revalidated
    -> role-appropriate continuation/delta is injected
    -> invocation continues
```

Invocation identity does not change merely because context was compacted.

### 4.2 Session loss / relaunch

Use normal artifact-driven continuation/relaunch semantics.

The new runtime session must receive current canonical state, relevant handoff, unresolved findings/messages, current Ticket/revision binding, and current role/capability projection.

Do not pretend a new runtime session is literally the same conversational state merely because it inherited a summary.

### 4.3 Model change

If the underlying model changes while work continues, treat it as continuation from durable AEW state.

Do not rely on provider-specific conversational memory compatibility.

## 5. Shared continuation assembler

R8, R2-B, resume, and compaction should not grow separate state-reconstruction implementations.

Prefer one underlying deterministic continuation/context assembly path with different triggers and render policies:

```text
canonical AEW state
        |
        v
role/profile serving policy
        |
        v
bounded context assembler
        |
        +--> initial context
        +--> long-run recitation
        +--> post-compaction continuation
        +--> session relaunch
        +--> operator resume
        +--> model-change continuation
```

The exact component name is implementation-local.

This does **not** imply a new standalone "Context Compiler" service.

## 6. Role-specific continuation

### Implementer

Include only bounded current identity, objective/criteria, accepted plan slice, progress, changed paths, recorded checks, open findings/blockers, relevant unresolved F9 messages, important refs, and next expected action.

### Lead

Favor delta-oriented state: active Tickets/invocations, decisions required, new findings/replies, blockers, health changes, important checks/failures, changes since last observed cursor, and newly runnable work.

### Reviewer / verifier

Preserve independence policy. Continuation may include the review objective, allowed canonical Ticket state, diff/source snapshot, required checks/Evidence, relevant open findings, and remaining acceptance criteria.

It must not rehydrate implementer private scratch, hidden reasoning, prohibited historical prose, or any context class excluded by the reviewer/verifier request binding.

## 7. F9 interaction

F9 messages must survive compaction independently of transcript memory.

Continuation should use a bounded coordination position/cursor, e.g.:

```text
INV-017
last_coordination_seen = MSG-100

MSG-101 recorded and delivered

compaction occurs

continuation:
  relevant coordination after MSG-100
      MSG-101
```

Important race case:

```text
message recorded
    -> compaction occurs before live delivery completes
    -> message must still be delivered exactly once / idempotently
```

F9 acceptance tests should include compaction explicitly.

## 8. R2-B interaction

Recitation and post-compaction continuation should share the same deterministic assembly substrate.

Different trigger:

```text
long weak-model run -> recitation
harness compaction -> continuation injection
```

Same principle:

> AEW reconstructs what it can know deterministically; the model is not responsible for maintaining a second state system.

The bounded worker-authored handoff note remains useful for facts/hypotheses AEW cannot derive, but remains a claim, not authority.

## 9. R8 interaction

R8 should define not only "what context starts this role?" but also "what is the minimum bounded context required to safely continue this role after context loss?"

The same serving-policy table should apply:

```text
mandatory
opportunistic
on-demand
prohibited
```

Continuation must preserve context budgets, orientation profile, independence filters, freshness/coverage labels, current revision/source binding, and expansion refs.

## 10. Evidence and checks

If a result matters after context loss, AEW must have recorded it through the normal receipt/Evidence path.

If the output existed only in model transcript and was never admitted, AEW must not manufacture a durable fact from remembered prose after compaction.

## 11. Knowledge

Knowledge/history remains retrieval support, not continuity authority.

Rules:

- no automatic admission of harness compaction summaries;
- no special trust for a model's compacted memory;
- current source/contracts/accepted records outrank historical recollection;
- continuation may expose qualified Knowledge/history tools just as normal context does;
- automatic Knowledge injection remains governed separately.

## 12. Capability / skill interaction

After compaction, AEW should re-present or revalidate the currently authorized capability surface.

The model must not assume:

```text
"I had tool X earlier"
    -> therefore tool X is still authorized
```

Curated role skills/instructions should be restored from the current AEW profile/card, not trusted from transcript memory.

## 13. Delta / cursor interaction

Lead and worker continuity should use cursors where existing projections support them.

Examples:

```text
Lead observed_through event 500
    -> compaction
    -> baseline + changes since 500
```

```text
worker coordination through MSG-100
    -> compaction
    -> relevant messages after MSG-100
```

Do not replay the full project or full coordination history when a bounded delta is sufficient.

## 14. Continuation provenance

Add bounded provenance sufficient to diagnose context-related failures.

Suggested concept:

```text
ContextAssembly {
    assembly_id
    invocation
    trigger
    ticket
    ticket_revision
    role
    profile
    source/workspace binding
    state_revision / observed_through
    coordination_through?
    policy revision
    generated_at
}
```

Possible triggers:

```text
initial
recitation
harness_compaction
session_relaunch
operator_resume
model_change
```

This is not workflow authority.

A simple monotonic `context_epoch` may be useful for presentation/debugging, but the exact schema is implementation-local.

## 15. Harness qualification

T9 should qualify compaction-related behavior per supported harness/pin:

```text
context window / advertised limit
reserved continuation headroom
tool-output limits
automatic compaction behavior
pre/post compact hooks
whether compaction is observable
whether hook behavior is stable at the pinned version
```

AEW may use native hooks when qualified. AEW must not require them for correctness.

## 16. Conformance tests

At minimum test compaction for Lead, Implementer, Investigator, Reviewer, and Verifier.

High-value seams:

1. **F9 message continuity** — Lead sends, worker receives, worker compacts, continuation restores relevant message, worker replies, Lead receives linked reply.
2. **Message/compaction race** — message recorded, compaction before live delivery, eventual exactly-once/idempotent delivery.
3. **Lead reply continuity** — worker replies, Lead compacts, continuation contains unresolved reply/decision.
4. **Ticket revision freshness** — worker had r2, Ticket becomes r3, continuation binds r3; stale r2 acceptance cannot silently continue.
5. **Capability revocation** — capability revoked before compaction; continuation does not restore it from old transcript.
6. **Review independence** — reviewer compacts; independence filter remains intact.
7. **Evidence persistence** — admitted receipt survives; unadmitted transcript output is not promoted into Evidence.
8. **Session relaunch** — new harness session reconstructs from AEW state without hidden dependence on the prior transcript.

## 17. Proposed architecture decision

Recommend a small cross-cutting contract/register item rather than a new major subsystem.

Working name:

> **C1 — Context Continuity / Compaction Contract**

Proposed rules:

1. Compaction is not workflow state.
2. Harness/model summaries are non-authoritative.
3. Durable AEW state survives independently.
4. Continuation is deterministically reassembled by role/profile.
5. Current authority/profile/Ticket revision are revalidated.
6. Role independence and visibility filters survive continuation.
7. Unadmitted transient state may be forgotten.
8. Knowledge does not auto-admit compaction summaries.
9. Messages/findings/checks use their existing durable paths.
10. Continuation receives bounded provenance / assembly identity.
11. Harness-native compaction hooks are optional qualified optimizations.
12. Every supported harness must pass context-continuity conformance tests.

No new state authority is introduced.

No new model-memory system is introduced.

No requirement is added for AEW to preserve hidden reasoning.

## 18. Relationship to existing work

This proposal should compose with existing owners:

```text
AEW core / resume
    artifact-driven continuation principle

R8 / ContextPacks
    role/profile serving policy and bounded assembly

R2-B
    platform-owned recitation + bounded handoff

F9-A1
    durable coordination and reply state

E2 / F9 / F20 / M5
    delta-first Lead attention and cursors

Evidence / checks
    durable admitted results

Knowledge
    historical retrieval, not continuity authority

T9
    harness-specific compaction capability and qualification

F19
    compaction/continuation conformance and outcome measurement
```

If an existing owner already covers a required implementation detail, use that owner.

Do not create parallel mechanisms merely to satisfy C1.

## 19. Questions for Opus

Please review this as a cross-cutting architecture proposal, not as a request to build another subsystem.

### Q1. Is a governing cross-cutting contract actually needed?

Could the existing artifact-driven continuation requirement plus implementation-local rules cover this safely, or do newer F9/R8/R2-B semantics now justify freezing explicit compaction invariants?

### Q2. Is the shared continuation assembler ownership correct?

Recommended: existing context-pack / continuation machinery, not a new service.

If that overlaps an already-frozen owner more precisely, identify it.

### Q3. Is any required durable state missing?

Specifically inspect whether correct post-compaction continuation requires state not already owned by Ticket/revision, plan, Evidence/check receipts, findings, F9 messages, handoff, capability/profile state, workspace/source binding, or event/attention cursor.

Do not add state merely for convenience.

### Q4. Does a context assembly ID / context epoch earn its cost?

Recommended: bounded provenance/telemetry only.

Reject it if existing run/invocation/event identities can reproduce the same diagnostic value.

### Q5. Are there additional dangerous compaction seams?

Especially inspect publication/custodian state, F18 attachment/generation changes, F4 revision transitions, reviewer independence, active rework, stale Evidence admissibility, capability changes, Knowledge request binding, and multi-worker supervision.

### Q6. Where should implementation/conformance work land?

Classify each required change as:

```text
existing owner — no change
implementation-local refinement
conformance test only
register refinement
editorial contract clarification
true governing amendment
```

Escalate only real design gaps.

## 20. Desired outcome

The goal is not to make compaction complicated.

The desired property is:

> **A model may forget its transcript without AEW forgetting the work.**

And:

> **The model should resume with the smallest current, role-correct, authority-correct context AEW can deterministically reconstruct.**

If the harness compacts perfectly, AEW benefits.

If the harness compacts badly, AEW still works.

If the session dies entirely, AEW still works.

That is the continuity boundary this proposal is trying to make explicit.
