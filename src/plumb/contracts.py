"""Core formal specification and verification report contracts for Plumb."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import jsonschema

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMAS_DIR = REPO_ROOT / "schemas"


@dataclass(frozen=True)
class CheckResult:
    """Result of a single deterministic verification check."""

    name: str
    passed: bool
    measured: Any
    expected: Any
    tolerance: str = "exact"
    detail: str = ""


@dataclass
class VerificationReport:
    """Structured output of a Stage C deterministic verification run."""

    domain: str
    spec_path: str
    artifact_path: str
    checks: list[CheckResult] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def error_count(self) -> int:
        return sum(1 for c in self.checks if not c.passed)

    @property
    def passed(self) -> bool:
        return len(self.checks) > 0 and self.error_count == 0

    def add(
        self,
        name: str,
        passed: bool,
        measured: Any,
        expected: Any,
        tolerance: str = "exact",
        detail: str = "",
    ) -> None:
        self.checks.append(
            CheckResult(
                name=name,
                passed=bool(passed),
                measured=measured,
                expected=expected,
                tolerance=tolerance,
                detail=detail,
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "spec_path": self.spec_path,
            "artifact_path": self.artifact_path,
            "passed": self.passed,
            "error_count": self.error_count,
            "total_checks": len(self.checks),
            "metadata": self.metadata,
            "checks": [asdict(c) for c in self.checks],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def format_summary(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        lines = [
            f"=== PLUMB VERIFICATION REPORT [{status}] ===",
            f"Domain:   {self.domain}",
            f"Spec:     {self.spec_path}",
            f"Artifact: {self.artifact_path}",
            f"Checks:   {len(self.checks) - self.error_count}/{len(self.checks)} passed ({self.error_count} errors)",
            "-" * 72,
        ]
        for check in self.checks:
            mark = "PASS" if check.passed else "FAIL"
            line = (
                f"[{mark}] {check.name}: measured={check.measured} | "
                f"expected={check.expected} (tol={check.tolerance})"
            )
            if check.detail:
                line += f" -- {check.detail}"
            lines.append(line)
        lines.append("-" * 72)
        return "\n".join(lines)


def load_and_validate_spec(spec_path: str | Path, schema_filename: str) -> dict[str, Any]:
    """Load a Stage A spec.json file and strictly validate it against its JSON Schema."""
    spec_file = Path(spec_path)
    schema_file = SCHEMAS_DIR / schema_filename
    if not spec_file.exists():
        raise FileNotFoundError(f"Specification file not found: {spec_file}")
    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_file}")

    with spec_file.open("r", encoding="utf-8") as f:
        spec = json.load(f)
    with schema_file.open("r", encoding="utf-8") as f:
        schema = json.load(f)

    jsonschema.validate(instance=spec, schema=schema)
    return spec
