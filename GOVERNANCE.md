# Project Governance

## Overview

**Plumb** is an open-source project under the Apache License 2.0 dedicated to spec-driven, formally verified parametric CAD/BIM and robotics engineering.

## Roles

- **Maintainers (`@amoakoh22` and designated core maintainers):** Hold merge rights to `main`, manage releases, triage security advisories, maintain CI/CD and repository protections, and approve Architecture Decision Records (ADRs).
- **Contributors:** Anyone submitting issues, pull requests, benchmarks, adversarial eval cases, or documentation improvements.

## Technical Decision-Making

1. **Routine Changes:** Reviewed and merged via Pull Request once all automated CI checks (`ruff`, `pytest`, `plumb eval`, CodeQL, Dependency Review) pass with 0 errors.
2. **Architectural Changes:** Documented as an Architecture Decision Record in `docs/adr/` and tracked in [`LEDGER.md`](LEDGER.md) before major implementation begins.
3. **Verification Gate Changes:** Any change relaxing a tolerance or disabling a check requires explicit justification and matching adversarial eval coverage proving no regression in defect recall.

## Release & Versioning Policy

Plumb follows [Semantic Versioning 2.0.0](https://semver.org/):
- `0.x.y`: Active development; minor versions introduce new domains/verifiers, patch versions deliver bug/security fixes.
- `1.0.0+`: Stable Stage A JSON Schemas and CLI contracts.

## Security Governance

Security reports are handled privately under [`SECURITY.md`](SECURITY.md). Public issue trackers and `LEDGER.md` never disclose unpatched vulnerability details.
