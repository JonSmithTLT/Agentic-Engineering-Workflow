# Dashboard 0.1.4 — independent C0 review packet

**Draft only.** Review the [OpenAPI document](../../docs/design/dashboard-api-v1-provisional.yaml) at SHA-256 `7e60ff0e291059564e562105764e9dbacee1c4ab6faa57ea692722bf48372b0f` against the [0.1.3 snapshot](../../tests/fixtures/dashboard/contract-0.1.3.yaml) and the [last acceptance](c0-review-main-line-0.1.3.md). The operator and Lead own selection and sequencing. Record the reviewed commit, exact digest, findings and disposition independently. No production pin or implementation approval is part of this draft.

## Decision requested

Review all five read groups together. Conversation discovery and detail require distinct paths, hence six GET operations, each with matching HEAD. The base is `/api/v1`. All new envelopes use `schema_version: 0.1.4`. Existing responses retain their original versions. Only optional capability keys and the open HarnessStatus annotation change on shared schemas. Keep unknown values visible. `unreadable` means an existing run record could not be read. It establishes neither activity nor termination.

| Owner | Path | GET envelope | Capability | Bound and coverage |
|---|---|---|---|---|
| E148 | `/runs/{id}/provider-routes` | RunProviderRoutesResponse | run_provider_routes | First 250 recorded runs for the invocation. Set `truncated` only for omitted runs. |
| E157 / SYS-40 | `/reports/{id}` | LeadReportResponse | lead_reports | One report. Title at most 120 characters on one line, title plus body at most 8,000 UTF-8 bytes. |
| E170 | `/records/{id}/body` | RecordBodyResponse | record_bodies | At most 65,536 UTF-8 bytes, with explicit prefix truncation. Optional positive `plan` selects a revision on that work unit. |
| Conversation | `/work/{id}/threads` | WorkThreadsResponse | conversations | Up to 250 summaries in unit invocation order. No text previews. Counts satisfy lead + worker = messages, or all three are null for failure. |
| Conversation | `/threads/{id}` | ConversationThreadResponse | conversations | Invocation identity. Append order, at most 200 messages of 4,000 characters each. Keep every fact in order, including repeated deliveries, recorded times and reply ids. |
| E102 / E110 | `/waiting` | WaitingResponse | waiting | Up to 250 ordered items plus a separate notifier and Lead block with up to 250 live run ids. Neither block is itself a waiting item. |

## Builder handoff

- Register only implemented routes in `RESPONSE_SCHEMAS`, `ENVELOPE_VERSION`, the server tables and the surface map. R1 through R4 precede R5. Both conversation routes share one capability, advertised only when both are ready. Missing capability means no request. Require authentication and project scope independently on every read. Before wiring, the contract paths are pending. No write, search, model, Settings or lifecycle route is added.
- Use one lock-free committed snapshot. Resolve ids through the owning reader. Never construct file paths from request strings. Scope validators by project, route, identity, query, authorization and returned facts. Check access and source availability before conditional reuse. In particular, a new message, a changed approval, an expired client or a stopped broker at the same revision must invalidate a previous result. A 304 retains source and generation times. HEAD has the GET status and validator without content.

### R1 through R3. Provider routes, reports and record bodies

- **R1** follows the [provider route proposal](../../docs/design/proposals/dashboard-run-provider-routes-v0.1.md) and `Projector.run_provider_routes`. Add `truncated` in the projection from the same invocation's length **before** `_bounded`. Test zero, 250 and 251 runs. Use `containment.network_facts` for the three labels, including old or absent labels and null for unrecognized values. No provider calls, proxy addresses or secrets.
- **R2** uses `reports.read_view` at the snapshot revision. The operator supplies an id from the terminal. There is no typed report index here. Never extract an id from activity prose. Keep the fixed unreviewed label and plain-text format. No future report, private session field, path or evidence claim.
- **R3** follows `HistoryCommands.record_body`'s ownership and integrity checks on the selected snapshot, including archived records, revision pins and the decision log. Preserve `source` from `evidence_source` for evidence, and `status`, `accepted` and `supersedes` from the pinned entry for plans. Render all bodies as untrusted data. For a decision without prose, select the verified `record` string as `decision_record`. Do not serialize `fields` or arbitrary metadata.
- Apply the same allowlist and [projections.scrub](../../src/aew/dashboard/projections.py) rule as `/evidence/{id}`. First check ownership, integrity and UTF-8 over the **whole** source. Select only public fields and scrub the full text with `aew.harness.contract.redact` before counting bytes. Mask verifier fields with `VERIFIER_MASK`. A redacted match alone permits the scrubbed text. Withhold a body if the allowlist cannot exclude protected data, the source fails verification or decoding, or an atomic body exceeds its budget. For R3 take the longest whole-code-point prefix within 65,536 UTF-8 bytes after scrubbing. If shortened, show `truncated=true` and the read-only remedy `aew record body <id>` or `aew record body <work-id> --plan <N>` for that exact revision. Display only. No offset or automatic execution.

### R4. Conversation list and detail

Follow [coordination_ops](../../src/aew/engine/coordination_ops.py) for registration, `reads_on`, invocation ownership, `unit_threads` order and `message_thread` seal selection, including archived pointers. Bind these checks to the snapshot. Bare `read_thread` can return an empty thread for a missing file. A missing file with a pinned seal is damage. An invocation with no thread and no seal has no list row and answers 404 on detail. A supported unit with no threads returns 200 and an empty list.

| Evidence | List row | Detail |
|---|---|---|
| Complete verified thread | `live` for active unsealed, `sealed` for a matching seal, otherwise `ended_unsealed` for an ended thread without a pointer | Same status, `truncated=false` |
| Only a torn final line, all complete lines verify | Retain that status, `truncated=true`, counts of verified messages | Same status and flag, verified prefix only. A sealed torn tail stays sealed |
| Chain break, invalid complete line, missing pinned bytes or mismatched seal | `integrity_failure` | 422, no text |
| Known thread temporarily unreadable, including a transient lock after bounded retries | `unavailable` | 503, no text |

The seal's `damaged` bit alone cannot distinguish these cases. Check the pinned seal and whole-file hash and length first. For `scan_thread` require the verified byte count to equal `thread.complete` (end of the last newline). A smaller count is damage even with a torn suffix. Only a remaining `thread.torn` suffix after complete verification qualifies as a torn tail. No repair. A failed row has null counts and null `truncated`. List-level `truncated` refers solely to omitted rows. If the unit cannot be enumerated reliably, return 503 instead of guessing the missing rows.

Use server attribution from `sender` and the corresponding `body` or worker `untrusted_text`. Preserve `in_reply_to`. For each `facts_of` entry in order emit one `{kind, at}`, even for identical deliveries. Use its own timestamp or explicit null when absent, including derived facts. Copy the complete `REPLIED_TO.by` reply-id array only for that kind. For `DELIVERED` include `via` only for recorded `wait`, `live` or `lead_result`. Never serialize run, transport, token, raw refs, private review content or raw fact records. Reject unsupported fact kinds or an over-budget atomic thread with 422. No seen, delivery or acknowledgement writes.

### R5. Waiting, notifier and Lead fields

Follow [A-44](../../docs/contracts/A-44/BOY-POSITION.md) BOY-02 through BOY-08.e and BOY-13, and [A-58](../../docs/contracts/A-58/CL-POSITION.md) CL-08, CL-X03 and CL-R04. The [attention owner](../../src/aew/engine/attention.py) classifies once. The server projects supplied facts. Homes are inert labels. Never connect to G3, preselect a request or infer authority.

| Waiting field | Source and transformation |
|---|---|
| `items`, `truncated` | Use `attention.ordered` over the participating owners' items. Take the first 250 and flag omissions. Count with `attention.counted`, excluding FYI, the Lead block and the notifier block. Partial or unknown coverage precludes a bare total. |
| `sources.<name>.outcome` | Use the source's own outcome. Join `view.sources[name=g3_approvals]` as `approvals` across this host's projects. For the other sources report the individual reader's success, explicit lack of support, uncertainty or failure. Never infer availability from row count. |
| `sources.<name>.read_at`, `coverage` | Observation time of that read in UTC, including a failed attempt or support check. Use the approved scope wording from `Source.line` or a fixed scope label. Exclude appended errors and paths. Give a coverage line even when empty. |
| `items[].id`, `key` | `item.id` and opaque occurrence `item.key`. Never shorten, parse for navigation or substitute a stable work id. For an unreadable approval whose fallback identity includes a filename, expose only a stable opaque digest of the owner's occurrence identity, namespaced by source, for the public key and related ids. No filename or path-derived display text. |
| `tier`, `lane`, `where` | Copy `item.tier`, `item.lane` and `item.where` including null. Preserve `attention._WHERE`. In particular `g3_approval.not_found` is owner FYI at `g3_request`. No second classification by severity or text. |
| `what`, `who`, `state` | Use only `item.title`, `item.who` and `item.state` respectively, with BOY-07 fixed words and validated owner tokens. Preserve the starter-role claim label and unknown `?`. Never use `summary`, `reasons`, subject title, arbitrary actor strings or watcher diagnostics. |
| `since`, `expires_at` | `item.since` and `item.expires_at` as UTC or null. For approvals use `started_at` and expiry, for steering the request's `at`. Never substitute observation time. |
| `subject.kind`, `subject.id` | Copy the public fields of `item.subject` only. Use the opaque fallback above for an unreadable approval. Omit the subject's prose. |
| `source.class`, `source.name`, `source.origin` | `item.source` is the class. Map `work.*` and `contradiction` to `control/committed`, `run.observed` to `runs/host`, `g3_approval.*` to `approvals/host`, `notifier.failed` to `notifier/host`, and the steering reader to `steering/committed`. |
| `source.record` | Use the work id, contradiction item id, observed run id from control, approval's opaque subject id, `AT-notifier` or steering request id, respectively. Check `VisibilityId`. The raw `item.record` is a descriptive locator and can include a host path. Never copy it, strip its directory or use a basename. |
| `last_answered_at` | Join the same approval observation by ref and parse `g3_answered_at` with the record reader. Null for missing, invalid or inapplicable. Never extract it from the UNKNOWN sentence or use `read_at`. |
| `narrative` | Absent for owner and steering rows. Only explicitly attributed, bounded and scrubbed agent detail may use this optional field. |
| `notifier.state`, `fix` | Use confirmed endpoint and delivery health with BOY-12 fixed guidance. Read time lives only in `sources.notifier.read_at`. `notify.summary` can be absent or unreadable and `attention` can mean a failed watcher pass. Neither establishes endpoint absence or a failed delivery. Use `unknown` without evidence. Only a confirmed failed latest delivery (`consecutive_failures > 0`) raises `AT-notifier`. A pass-only failure degrades coverage. Never copy `pass_error`, source names from its list, `last_failure.detail` or error text. |

BOY-08.e uses current-generation open `steering.requests` only. Project `SQ-n` as the occurrence and logical record, with fixed words for its kind and validated mode. An exact registered protected confirmation has `g3_request`, another confirmation `lead_terminal`, and a raise `operator_endpoint`. Never copy `rationale` or `action_ref`. Where an owner projection is missing, use `unsupported`. If a source cannot safely supply a required identity, timestamp or bounded field, mark that source unavailable and explain incomplete coverage.

#### Lead block

The [wake reader](../../src/aew/harness/wake_queue.py) and [broker liveness reader](../../src/aew/harness/broker_liveness.py) have different jobs. [#725](https://github.com/JonSmithTLT/Agentic-Engineering-Workflow/pull/725) is **pending at this draft's base**. It supplies the route decision, including `posts_here: false`. Do not assume the status object already has a `route` field. The existing beat also lacks an explicit in-flight wait flag.

| `lead` field | Owner and transformation |
|---|---|
| `read_at` | UTC observation time of the block. Retain it on 304. |
| `route`, `posts_here` | Adopted `push_wake` off wins (`off`, false). Otherwise the route owner's `wakes_post_here` decision gives `wake`, true or `no_wake`, false. Before that fact is available use `unknown`, null. Queue presence, a missing queue and broker health say nothing about route support. |
| `broker` | Read the current generation's liveness record independently. A matching fresh record with no adverse `judge` verdict means running. Closed or crashed means stopped. Stale, missing, wrong-generation or unreadable means unknown without stronger evidence. Use unsupported if no reader. Never infer liveness from `broker_posting`. |
| `live_runs`, `truncated` | First 250 `wake_queue.live_runs(state)` entries' `run` ids from committed control, in owner order. Flag omitted entries. Never substitute `watching`. |
| `wait_in_flight` | Explicit current-generation BOY-09.a wait observation only. Null and unsupported until provided, null on failed observation. A no-wake route explains the wait mechanism without asserting a wait is underway. |
| `outstanding.id`, `phase`, `reasons` | On a wake route copy `status.outstanding.id` and `phase` and preserve registered `why` names in `WAKE_GUIDE` order. No prompt, path or raw payload. Keep a held wake even if the broker stopped. |
| `outstanding.uncertain_until` | Use the status reader's `uncertain_until` for posting (`posting_at` or wake `at` plus `UNCERTAIN_HOLD_S`), otherwise null. Convert epoch seconds as below. |
| `last_posted`, `last_delivered` | Map each receipt's own `id` and `at` independently. `destination` is null unless an owner supplies a safe display label. Never copy, shorten or derive it from `session`. Receipt `why`, `last_failure` and `dropped` are omitted by design under CL-08. Delivery establishes no action. |
| `sources.control`, `broker`, `wake`, `beat` | One `outcome`, `read_at` and fixed `coverage` per corresponding observation above. Record unsupported scope for disabled or unimplemented reads, unknown for indeterminate facts, unavailable for failed reads. Do not imply zero from null. |

Convert finite epoch seconds, including fractions, to UTC RFC 3339 with trailing `Z` using a timezone-aware conversion. Refuse invalid or out-of-range times for that source. On `off`, `no_wake` or `unknown` skip the queue and return null for outstanding and both receipts, even when a previous route left records. For `no_wake` say that no wakes post here and the Lead waits with `harness_wait`. On a supported wake route, distinguish an empty queue from unreadable storage.

### Reader refusals

Apply authentication, project scope and capability checks first. Map typed reason and verified cause before the reader's exception class. GET uses the shared Error envelope with fixed public wording. HEAD returns the same status without content. Never forward the reader's message or details.

| Reader condition | HTTP and public code |
|---|---|
| Bad id syntax, malformed, repeated or out-of-range parameter | 400 `INVALID_REQUEST` |
| Missing or expired session | 401 `SESSION_REQUIRED` or `SESSION_EXPIRED` |
| Capability unavailable, reads disabled or prohibited disclosure | 403 `CAPABILITY_UNAVAILABLE` |
| Pending path (including `/waiting`), unknown or custody invocation, absent work or thread without a pinned seal | 404 `NOT_FOUND` |
| `unknown_record`, `unknown_revision`, `no_body`, `report_not_found` including future reports | 404 `NOT_FOUND`. Never identify credential ids or substitute another revision |
| `report_pending_apply` even though raised as `IntegrityError`, transient sharing or read failure, exhausted retry or reliable enumeration impossible | 503 `SOURCE_UNAVAILABLE` |
| `report_unreadable` or `unreadable` | 503 `SOURCE_UNAVAILABLE` for a transient I/O cause. For invalid published bytes or permanently missing pinned material use 422 `BODY_UNAVAILABLE` |
| `report_id_mismatch`, `not_text`, `listed_twice`, `pinned_elsewhere`, `not_sealed`, `not_this_units`, `not_pinned`, `before_log`, other confirmed pin or integrity failure, atomic text or fact budget exceeded | 422 `BODY_UNAVAILABLE` |
| `seal_altered`, `thread_altered`, `chain`, `line_type` or invalid thread/seal data | Detail 422 `BODY_UNAVAILABLE`. On a reliable list use the R4 row mapping |
| A safe partial waiting view remains possible | 200 with explicit source outcomes. Otherwise 503 `SOURCE_UNAVAILABLE`. Neither waiting nor provider routes has a body-oriented 422 |
| Unexpected projection fault | 500 `PROJECTION_FAILED` |

### Vocabulary and limit decisions

- For this wire version the A-44 tiers, lanes, homes and origins, source outcome categories, lead route and broker categories, wake phases, provider labels, report format/label, record forms, evidence origins, thread verification states, message authors and fact kinds/channels are **closed**. These are normalized presentation categories. An unknown owner state cannot establish a positive fact. New wire alternatives here need a compatibility review and, once served, 0.2.0.
- The fixed `sources` keys and `source.name` values agree. Reserve `questions`, `observations`, `wis` and `missions` now for BOY-08, BOY-09 and BOY-03.a. Until built, each has `unsupported` coverage and no rows. The Lead block's four source keys are final for this version. A genuinely new source after adoption requires a new incompatible version.
- `HarnessStatus` and notifier health use open strings with `x-known-values`. Show unfamiliar values with an explicit warning. Source classes, subject, message and record kinds, plan status and wake reason tokens are open to validated owner strings. Never interpret an unknown label as authority.
- Each bounded field and `plan` parameter carries `x-bound-source`. Owner limits come from `aew.engine.reports`, `aew.coordination.layout` and `aew.dashboard.projections`. Dashboard budgets identify local choices, including the 250-thread lookup budget and the per-message fact budget. Check byte caps separately from schema character counts. Test the exact limit, one over and multibyte boundaries.

### Version allocation for adoption

**0.1.4 is the visibility renewal.** The two configuration reads move together to **proposed 0.1.5**, contingent on adoption of this draft. Neither configuration route nor Save is part of this review. The original 0.1.4 wording in the F46.1 approval is historical. This decision supersedes that version allocation only.

At adoption coordinate the following changes with the main-line configuration owner. Keep historical quotations and 0.1.3 fixtures intact.

| Owner record | Coordinated renumbering |
|---|---|
| [Configuration change note](../../docs/design/proposals/dashboard-configuration-read-v0.1.md) | Update the heading, ownership, D1, §§3–4, test expectations and Appendix A `info.version`, capability text and both envelope consts to 0.1.5. W2 must preserve all 0.1.4 routes and compare against the accepted snapshot. |
| [Ledger](../../docs/design/requirements-ledger.yaml) | Record the supersession of DCR-01 and update DCR-02, DCR-05, DCR-06, DCR-09 and DCR-20 together. |
| [Contract reader](../../src/aew/dashboard/contract.py) and tests | Correct the `base_review` docstring example. Update the proposed version in `test_dashboard_config_note.py` and `test_dashboard_config_note_shapes.py` with the note. Recheck compatibility, note modes and real projection shapes before F1c. |

## Review probes and open decisions

1. Compare the 22 existing paths with the previous pinned contract using `aew.dashboard.contract.compatibility`. Check every component with JSON Schema 2020-12, resolve references, require bodyless HEAD and 304, and reject additional properties. Verify the vocabulary in both the YAML and [frontend](../src/api/vocabulary.ts).
2. For each read test signed-out/expired, unavailable, missing, malformed, repeated parameter, transient lock and corrupt data states. Use the shared Error body and register the proposed 422 BODY_UNAVAILABLE and 503 SOURCE_UNAVAILABLE codes before serving. Expired or refused reads discard protected content. No stack text, filenames or source material in errors.
3. Exercise HTML, remote image syntax, Markdown, script tags, bidi and terminal controls, invalid UTF-8, multibyte boundaries, over-limit collections and extra fields. Use JSON escaping and render only isolated text nodes with controls visibly escaped. No content-triggered network request. Check full-source redaction before shortening text. Check the UTF-8 limits in the projection as well as the schema's character bounds.
4. Require negative controls for removing each bound or disclosure guard, answering 500 on expected absence, ignoring the seal, leaking owner narrative, reusing an old wake off-route, and treating a failed source as empty. Check zero mutations and no delivery or read receipts. These are obligations for the route and UI builds.
5. Confirm the proposed names, capability keys, limits, refusal codes and partial-result behavior. Probe every approval class against the owner's home table, including the G3 404. Check torn tails separately from chain breaks, repeated deliveries and reply ids, and each refusal above.

## Adoption boundary

The canonical file is intentionally pending. Preserve [C0 history](c0-approval.json) and the [runtime version pin](../src/api/contract-version.json) at 0.1.3 until independent review. The draft alone must fail the acceptance digest gate. For adoption, bind the final bytes to the review, regenerate types, update strict runtime validation and fixtures, and recheck compatibility, production exclusion and the packaged bundle. The current additive generator selects only 0.1.3 and needs support for the new constraints before client integration. Neither a successful schema check nor an operator-visible capability grants authority to act.
