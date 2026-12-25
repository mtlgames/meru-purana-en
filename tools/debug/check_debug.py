"""Phase 2 done-when check: regenerate/verify all 37 scenes, boot-check edited saves, and verify string viewer.

A wrapper script so the disc path with spaces works identically across cmd, PowerShell, and bash.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "debug"))
from skill import SCRIPTS  # noqa: E402
import save as save_ed  # noqa: E402

ROM = ROOT / "rom" / "Meru Purana (Japan).cue"
WARP = ROOT / "tools" / "debug" / "warp.lua"
SCENES = ROOT / "tools" / "debug" / "scenes.tsv"
VIEWER = ROOT / "tools" / "debug" / "string_viewer.lua"
STATES = ROOT / "work" / "states"
SAVES = ROOT / "work" / "saves"
SAV_ROUTE = "1700 -;6 circle;120 -;6 circle;120 -;6 circle;450 -"
SAV_FLAG = "801FF888=04"


def run(cmd: list[str]) -> int:
    return subprocess.run(cmd, cwd=ROOT).returncode


def ensure_saves() -> None:
    SAVES.mkdir(parents=True, exist_ok=True)
    base = SAVES / "base.mcd"
    if not base.exists() or not save_ed.find_save_blocks(base.read_bytes()):
        out = ROOT / "work" / "qa" / "make_base_save"
        rc = run([
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
            str(ROM), "--out", str(out), "--script", str(WARP),
            "--var", "SCENE='save_fixture'", "--frames", "3600", "--smoke",
        ])
        if rc:
            sys.exit(rc)
        shutil.copy(out / "memcard1.mcd", base)
    save_ed.edit_save(
        base, SAVES / "test_midgame.mcd",
        mode=0, fame=77, livestock=88, items=0xFFFF, members=[0, 13, 27, 1, 2], library=2,
    )
    save_ed.edit_save(
        base, SAVES / "test_stress.mcd",
        mode=0, fame=99, livestock=99, items=0xFFFF, members=[0, 13, 27, 1, 2], max_stats=True, library=2,
    )


def check_viewer() -> None:
    out = ROOT / "work" / "qa" / "viewer_check"
    addrs = ["80015C68", "80019718", "8001CA6C", "80033118"]
    rc = run([
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
        str(ROM), "--out", str(out), "--debugger",
        "--state-in", str(STATES / "item_menu.sstate"),
        "--script", str(VIEWER),
        "--var", f"ADDRS='{','.join(addrs)}'",
        "--frames", "300", "--smoke",
    ])
    if rc:
        sys.exit(rc)
    log = (out / "log.txt").read_text(encoding="utf-8", errors="replace")
    for a in addrs:
        if f"TEXT {a}" not in log:
            sys.exit(f"string_viewer check: missing TEXT {a} in {out / 'log.txt'}")
    if "VIEW_DONE 4/4" not in log:
        sys.exit(f"string_viewer check: missing VIEW_DONE 4/4 in {out / 'log.txt'}")


def main() -> int:
    ensure_saves()
    rc = run([
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "scene_states.py"),
        "regen", str(SCENES),
        "--rom", str(ROM),
        "--warp", str(WARP),
        "--out", str(STATES),
        "--jobs", "4", "--resume",
        "--sav-cases", str(SAVES / "test_*.mcd"),
        "--sav-route", SAV_ROUTE,
        "--sav-flag", SAV_FLAG,
    ])
    if rc:
        return rc
    check_viewer()
    print("Phase 2 check ok: 37 scenes, 2 edited saves, string_viewer 4/4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
