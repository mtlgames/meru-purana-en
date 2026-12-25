"""One-command check (the pre-commit hook and Phase 7 gate run it): stops at the first failing step.

Runs:
  1. tools/batches.py lint       (control codes, glossary, honorifics, encodability, widths, 0 untranslated JP)
  2. tools/width_gate.py --no-tests  (System A VWF pixel/row budgets + boxes.py against docs/boxes.tsv)
  3. pytest -q tests             (rom.sha1, identity build, extract roundtrip+coverage, engine ASM/xrefs/romdiff/
                                  protected bytes/jp_left on marker & full English, graphics rects & disc leaf diff,
                                  docs/polish.md ticked, save editor)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = (
    ["tools/batches.py", "lint"],
    ["tools/width_gate.py", "--no-tests"],
    ["-m", "pytest", "-q", "tests"],
)
for step in STEPS:
    r = subprocess.run([sys.executable, "-X", "utf8", *step], cwd=ROOT)
    if r.returncode:
        sys.exit(r.returncode)
