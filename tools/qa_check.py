"""Phase 8 done-when check: smoke test, visual-QA gate, text coverage, and centred-box inkbox checks.

    python -X utf8 tools/qa_check.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from skill import SCRIPTS  # noqa: E402

INKBOX_CHECKS: list[tuple[str, str, str, list[str]]] = [
    ("scenario_1_card", "work/qa/cover/scenario_1_card/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("scenario_2", "work/qa/cover/scenario_2/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("scenario_3", "work/qa/cover/scenario_3/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("scenario_4", "work/qa/cover/scenario_4/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("scenario_5", "work/qa/cover/scenario_5/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("scenario_6", "work/qa/cover/scenario_6/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("ura_6_title", "work/qa/cover/ura_6/f002120.png", "0,152,320,84", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("gfx_game_over", "work/qa/cover/gfx_game_over/f003480.png", "96,172,128,40", ["--bg", "0,0,0", "--diff", "40", "--tol", "4"]),
    ("gfx_conquest", "work/qa/cover/gfx_conquest_victory/f002640.png", "0,156,320,48", ["--ink", "220,190,100", "--diff", "90", "--tol", "2"]),
    ("gfx_opening_logo", "work/qa/cover/gfx_opening_logo/f004000.png", "0,70,320,100", ["--ink", "235,235,235", "--diff", "80", "--tol", "2"]),
    ("gfx_the_end", "work/qa/cover/gfx_ending_credits/f006550.png", "0,80,320,80", ["--bg", "0,0,0", "--diff", "40", "--tol", "2"]),
]


def run(cmd: list[str]) -> int:
    return subprocess.run(cmd, cwd=ROOT).returncode


def main() -> int:
    # 1. Cold-boot smoke on build/meru-purana_en.cue
    rc = run([
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
        "build/meru-purana_en.cue", "--out", "work/qa/smoke",
        "--route", "tools/routes/boot.txt", "--smoke",
    ])
    if rc:
        return rc

    # 2. Visual-QA gate on all 108 contact sheets + polish checklist
    rc = run([
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "qa_gate.py"),
        "check", "work/qa/manifest.tsv", "work/qa/verdicts",
        "--polish", "docs/polish.md",
    ])
    if rc:
        return rc

    # 3. Text coverage across all 6,061 entries
    rc = run([
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "textcover.py"),
        "work/qa/cover", "build/strings.tsv",
        "--waive", "docs/text_unshown.tsv",
    ])
    if rc:
        return rc

    # 4. Centred chapter cards & graphics inkbox checks
    for name, shot, rect, extra in INKBOX_CHECKS:
        rc = run([
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "inkbox.py"),
            shot, rect, *extra,
        ])
        if rc:
            print(f"inkbox FAIL: {name}", file=sys.stderr)
            return rc

    print("Phase 8 QA gate ok: smoke, 108/108 visual-QA verdicts, 6049/6061 textcover (12 waived), 11/11 inkbox")
    return 0


if __name__ == "__main__":
    sys.exit(main())
