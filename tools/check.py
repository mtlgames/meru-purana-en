"""One-command check (the pre-commit hook runs it): stops at the first failing step and exits with its code.

Add steps as phases bring them (extraction roundtrip, batches.py check, lint)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = (
    ["-m", "pytest", "-q", "tests"],
)
for step in STEPS:
    r = subprocess.run([sys.executable, "-X", "utf8", *step], cwd=ROOT)
    if r.returncode:
        sys.exit(r.returncode)
