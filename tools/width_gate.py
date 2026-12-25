"""Phase 5 width-gate check: export TEXT.tsv, check System A VWF pixel/row budgets, run boxes.py, and run engine tests.

    python -X utf8 tools/width_gate.py [--marker]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import export_boxes  # noqa: E402
from skill import SCRIPTS  # noqa: E402

BOXES_TSV = ROOT / "docs" / "boxes.tsv"
TEXT_TSV = ROOT / "work" / "qa" / "boxes_text.tsv"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--marker", action="store_true", help="check marker text (Phase 5); omit to check script en")
    ap.add_argument("--no-tests", action="store_true", help="skip pytest tests/test_engine.py")
    args = ap.parse_args(argv)

    # 1. Export TEXT.tsv and verify System A VWF pixel & row budgets
    cnt, vwf_errs = export_boxes.export_tsv(TEXT_TSV, marker=args.marker)
    print(f"width_gate: exported {cnt} entries -> {TEXT_TSV.relative_to(ROOT).as_posix()}")
    if vwf_errs:
        for e in vwf_errs[:30]:
            print(f"VWF OVERFLOW: {e}")
        print(f"width_gate: {len(vwf_errs)} VWF errors")
        return 1
    print("width_gate: System A VWF pixel/row check ok (0 errors)")

    # 2. Run skill's boxes.py against docs/boxes.tsv
    r = subprocess.run(
        [
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "boxes.py"),
            str(TEXT_TSV), str(BOXES_TSV), "--root", str(ROOT),
        ],
        cwd=ROOT,
    )
    if r.returncode:
        return r.returncode

    if args.no_tests:
        return 0

    # 3. Verify engine unit tests (ASM ranges, branch targets, romdiff, protected bytes, jp_left)
    r2 = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", "-q", "tests/test_engine.py"],
        cwd=ROOT,
    )
    return r2.returncode


if __name__ == "__main__":
    sys.exit(main())
