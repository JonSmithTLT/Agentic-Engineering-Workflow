# AEW web documentation

Start here for the frontend. These pages distinguish current guidance, design proposals, accepted contracts, and historical review evidence.

| Your task | Start here |
|---|---|
| Run or rebuild the frontend | [Local development](how-to/local-development.md), [PR94 builder](how-to/pr94-offline-builder.md), [historical builder](how-to/pinned-web-builder.md) |
| Check a live authenticated production server | [Live browser runner](how-to/authenticated-live-browser.md), [F20 handoff](reference/f20-live-browser-handoff.md) |
| Open a demo without service workers | [HTTP demo](how-to/http-demo.md) |
| Verify a change or freeze review evidence | [Verification](how-to/verification.md) |
| Review an investigation through the product | [Independent review](how-to/independent-review.md) |
| Understand current delivery and integration limits | [Status](reference/status.md), [features and boundaries](reference/features-and-boundaries.md) |
| Understand the implementation | [Architecture](concepts/architecture.md), [verification lessons](concepts/frontend-verification-lessons.md) |
| Plan future work | [Design index](design/README.md), [backend questions](reference/backend-questions/README.md) |
| Find a moved report or screenshot | [Archive](archive/README.md), [document catalog](reference/catalog.md) |
| Maintain these documents | [Documentation policy](how-to/documentation.md) |

The accepted API is **0.1.4**. Existing routes keep their 0.1.2 and 0.1.3 response envelopes. The six new visibility paths await backend implementation. Journal, Investigation, Evidence inspection and Execution **0.1.0** contracts are separate **PROVISIONAL** fixture interfaces. Frontend fixture acceptance never adopts a backend contract or establishes live integration.

## Governing documents and Engine integration

- [Frontend behavior contract](../UX-CONTRACT.md) and [design tokens](../DESIGN.md).
- [Accepted API artifact](../../docs/design/dashboard-api-v1-provisional.yaml) and [C0 acceptance](c0-approval.json).
- [Engine documentation map](../../docs/README.md) and [integration register F20](../../docs/implementation/future-work.md).
- [F20.5 approved build baseline](reference/f20-production-baseline.md) and [F20.6 live browser dependency](reference/f20-live-browser-handoff.md).
- [Current integration checklist](reference/integration-checklist.md), [original visual direction](archive/core/design-direction.md), and [builder provenance](reference/toolchain/builder-provenance.json).

The Engine and web documents have separate review cadences. The archive/catalog indexes retain C0, D0/D1 and W01–W06 evidence; the design index retains the future backlog, plans and adoption questions.

The C0 approval and versioned review documents intentionally stay at this root. The [independent 0.1.4 quick check](c0-review-main-line-0.1.4.md) covers the contract in the [review packet](c0-review-packet-0.1.4.md). Signed plans and canonical preview artifacts also retain their existing paths and bytes.

Untracked local handoffs are private working material, excluded from the catalog and publication.
