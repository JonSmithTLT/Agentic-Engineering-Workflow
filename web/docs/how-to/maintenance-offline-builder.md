# Dependency maintenance offline builder

This carrier supports the lock with React Router 7.18.7, TypeScript ESLint 8.74.0 and transitive cross-spawn 7.1.2. The [historical production baseline](../reference/f20-production-baseline.md) records the original packaging approval.

On 2026-12-12 the operator explicitly approved the new builder pin and the bundle rebuilt from validated source commit `497d3a69c782a772a215581a9f71eb8202132016`. This refresh changes the packaged production baseline because the approved rebuild replaces the shipped bundle with one that includes React Router 7.18.7.

Use the full image ID and checksummed export in the [provenance record](../reference/toolchain/maintenance-builder-provenance.json). The supported offline build platform is Linux/amd64 glibc, with Node 22.22.2 and npm 10.9.7. Preserved native package selectors are metadata checks, not runtime validation on other platforms.

```bash
sha256sum aew-web-maintenance-ad4bb4d5c69d.tar
docker load --input aew-web-maintenance-ad4bb4d5c69d.tar
docker image inspect sha256:f488d0b69b0a69472af5b82f45aa5dac8f28d380a97d7dbe2e6bf671d3dd2fab
SPT_FRONTEND_IMAGE=sha256:f488d0b69b0a69472af5b82f45aa5dac8f28d380a97d7dbe2e6bf671d3dd2fab bash web/scripts/offline-gate.sh
```

The gate installs with network access and lifecycle scripts disabled, then checks the dependency graph, contracts, generated types, documentation, types, lint, tests and production/demo/STG-02 builds. Acceptance evidence must use the [committed-source freeze procedure](verification.md), not an uncommitted tree or the carrier's staging baseline.

The carrier contains the package pair, registry cache, `frontend-npm-manifest.json` and `SHA256SUMS` under `/opt/spt-frontend`. Cache preparation fetched only the tarballs referenced by the lockfile from the npm registry and verified their integrity digests. The lock contains 439 package records, including six bundled dependencies covered by the parent archive's integrity. The 432 separately fetched tarballs cover the platform selectors recorded in the lock. Installation and image construction run offline.

The application pins its existing UTC timestamp grammar rather than inheriting changed ISO defaults. Preview exporters preserve the registered plain nullable-string JSON representation. The four complete artifact checks must still match every frozen byte and digest; this compatibility code does not regenerate or relax a contract.

To reproduce the [recipe](../../scripts/offline-builder-maintenance.Dockerfile), supply the staging context with the recorded package pair, cache, manifest and checksums. Verify the local `aew-web-builder-base:14e051132580` alias resolves to the recorded immutable base. Build with `--platform linux/amd64 --network none --pull=false`. The recipe checks its pinned lock hash after copying the context. Keep the historical base and exports available for older freezes.

For each refresh, commit the carrier inputs and freeze the production build from that clean commit. Name the exact validated source commit and lockfile SHA-256 in the provenance record and obtain the operator's explicit agreement to use that commit as the new packaged production baseline. Import the production files and `BUILD.json` together. Verify the served hashes and run authenticated live acceptance. Check freshness at the combined PR head before merging so the recorded frontend tree and API contract match the shipped bundle.
