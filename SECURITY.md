# Security Policy

## Supported Versions

Plumb is currently in active pre-1.0 development. Security fixes are applied to the latest minor release on the `main` branch.

| Version | Supported |
| ------- | --------- |
| `0.1.x` (`main`) | :white_check_mark: Supported |
| `< 0.1.0` | :x: Unsupported |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues, discussions, or pull requests.**

Instead, report vulnerabilities privately through **GitHub Private Vulnerability Reporting** on this repository:

1. Navigate to the **Security** tab of `amoakoh22/Plumb`.
2. Select **Advisories** -> **Report a vulnerability**.
3. Include:
   - Affected component, version, or commit SHA.
   - Minimal reproduction steps or proof-of-concept (e.g., crafted `.ifc`, `.step`, `.urdf`, or `spec.json`).
   - Impact assessment and any suggested remediation.

### Response Targets

- **Acknowledgement:** Within 72 hours.
- **Initial Triage & Severity Assessment:** Within 7 business days.
- **Remediation & Coordinated Disclosure:** Target 30 days for High/Critical issues, coordinated with the reporter before public advisory publication.

## Threat Model & Hardening Principles

Because Plumb operates as an agentic CAD/BIM/robotics engineering system, we enforce defense-in-depth against common AI/CAD supply-chain and execution risks:

1. **Deterministic Parametric Code over Arbitrary RPC:** Core verification and geometry generation run via version-controlled, schema-validated Python scripts rather than unauthenticated GUI socket bridges (cf. CVE-2026-10688 in GUI MCP bridges).
2. **Strict Schema Validation (Stage A):** All `spec.json` inputs are validated against strict JSON Schemas (`additionalProperties: false`) before geometry generation.
3. **No Untrusted Deserialization or Dynamic `eval()`:** Verification engines parse `.ifc`, `.step`, `.stl`, and `.urdf` files through native C++/Python parsers (`IfcOpenShell`, `nanocct`/`build123d`, `trimesh`, `MuJoCo`) without `pickle` or arbitrary code execution.
4. **Least-Privilege CI/CD:** All GitHub Actions workflows declare minimal `permissions`, run CodeQL static analysis, OpenSSF Scorecard checks, Dependabot updates, and PR Dependency Review.
5. **Zero Committed Secrets:** Never commit API keys, tokens, or `.env` files.
