"""Width-gate check: export TEXT.tsv, check System A VWF pixel/row budgets, run boxes.py, verify System C
shot DrawOTag logs prove every uv_* group appears in its cited shot, and run engine tests.

    python -X utf8 tools/width_gate.py [--marker]
"""
from __future__ import annotations

import argparse
import json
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
UV_SCRIPT = ROOT / "script" / "11_ui_uv_labels.json"


def check_uv_shot_logs(boxes_tsv: Path = BOXES_TSV, root: Path = ROOT) -> list[str]:
    """Verify every uv_* row in boxes.tsv cites a shot whose companion .log recorded a label from that group."""
    uv_entries = json.loads((root / "script" / "11_ui_uv_labels.json").read_text(encoding="utf-8"))
    ids_by_group: dict[str, set[str]] = {}
    for e in uv_entries:
        if e.get("status") != "data":
            ids_by_group.setdefault(e["box"], set()).add(e["id"])

    errs: list[str] = []
    for n, raw in enumerate(boxes_tsv.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip("\r\n")
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 4:
            continue
        group, _wrap, _lim, shot = cols[:4]
        if not group.startswith("uv_"):
            continue
        # Drop-shadow overlay twins are blanked in English; check their companion primary group on the same shot.
        target_group = group[:-4] if group.endswith("_ovl") else group
        valid_ids = ids_by_group.get(target_group, set())
        log_path = (root / shot).with_suffix(".log")
        if not log_path.is_file():
            errs.append(f"{group}: missing companion DrawOTag log {log_path.relative_to(root).as_posix()}")
            continue
        matched = False
        for lline in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = lline.split()
            if len(parts) >= 3 and parts[0] == "UV_LABEL" and parts[1] == target_group and parts[2] in valid_ids:
                matched = True
                break
        if not matched:
            errs.append(
                f"{group}: cited shot {shot} log ({log_path.name}) contains no UV_LABEL from {target_group}"
            )
    return errs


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

    # 3. Verify every System C uv_* group's cited shot log actually recorded a label from that group
    uv_errs = check_uv_shot_logs(BOXES_TSV, ROOT)
    if uv_errs:
        for e in uv_errs[:30]:
            print(f"UV SHOT LOG: {e}")
        print(f"width_gate: {len(uv_errs)} UV shot-log errors")
        return 1
    print("width_gate: System C UV shot-log check ok (0 errors)")

    if args.no_tests:
        return 0

    # 4. Verify engine unit tests (ASM ranges, branch targets, romdiff, protected bytes, jp_left)
    r2 = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", "-q", "tests/test_engine.py"],
        cwd=ROOT,
    )
    return r2.returncode


if __name__ == "__main__":
    sys.exit(main())
