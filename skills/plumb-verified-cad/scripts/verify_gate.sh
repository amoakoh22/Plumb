#!/usr/bin/env bash
set -euo pipefail

echo "[1/6] Running ruff linter..."
uv run ruff check .

echo "[2/6] Running PoC 1 (Architecture IFC4 Room Module)..."
uv run python pocs/arch_room_module/generate.py
uv run python pocs/arch_room_module/verify.py
uv run python -m ifcopenshell.validate --rules pocs/arch_room_module/outputs/room_module.ifc

echo "[3/6] Running PoC 2 (Robotics NEMA-17 Mounting Bracket)..."
uv run python pocs/robotics_nema17_bracket/generate.py
uv run python pocs/robotics_nema17_bracket/verify.py

echo "[4/6] Running Stage D Online Reference Benchmarks..."
uv run python benchmarks/run_benchmarks.py

echo "[5/6] Running 10-Case Agent Verification & Adversarial Eval Suite..."
uv run plumb eval

echo "[6/6] Running pytest regression suite..."
uv run pytest

echo "ALL PLUMB VERIFICATION GATES PASSED (0 ERRORS)."
