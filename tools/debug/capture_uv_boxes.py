"""Cold-boot capture of all System C UV-label proof shots + live DrawOTag logs for width_gate.py.

    python -X utf8 tools/debug/capture_uv_boxes.py [--rom build/meru-purana_en.cue] [--only NAME ...]

Writes work/qa/shots/boxes/<name>.png and <name>.log for every System C UI screen, verifying
via DrawOTag (0x80100B88) live 12x12 GPU SPRT inspection that every expected uv_* group appears
on the exact captured frame.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from skill import SCRIPTS  # noqa: E402

ROM = ROOT / "build" / "meru-purana_en.cue"
WARP = ROOT / "tools" / "debug" / "warp.lua"
UV_LOG = ROOT / "tools" / "debug" / "uv_log.lua"
META_TSV = ROOT / "work" / "qa" / "uv_meta.tsv"
BOX_SHOTS = ROOT / "work" / "qa" / "shots" / "boxes"

# (shot_name, warp_scene, frames, extra_emu_args, expected_groups)
CAPTURES: list[tuple[str, str, int, list[str], list[str]]] = [
    ("title_players", "title_players", 1850, [], ["uv_players_3"]),
    ("title_confirm", "title_confirm", 2080, [], ["uv_yesno_3", "uv_popup_10"]),
    ("pause_menu", "pause_menu", 2200, [], ["uv_pause_5"]),
    ("options_menu", "options_menu", 2400, [], ["uv_other_6"]),
    ("sub_options_toggles", "sub_options_toggles", 2480, [], ["uv_options_6"]),
    ("member_action", "member_action", 2480, [], ["uv_member_5"]),
    ("trade_item", "trade_item", 2380, [], ["uv_item_8", "uv_trade_hdr", "uv_trade_cattle"]),
    ("sub_manual_tabs", "sub_manual_tabs", 2520, [], ["uv_manual_tab_4"]),
    ("sub_manual_items", "sub_manual_items", 2620, [], ["uv_manual_item_6"]),
    ("action_attack", "action_attack", 2350, [], ["uv_battle_hud_3", "uv_prompt_8", "uv_cancel_4"]),
    ("map_search", "map_search", 2200, [], ["uv_search_hdr_6"]),
    ("battle_results", "battle_results", 3300, [], ["uv_result_8"]),
    ("target_select", "target_select", 2220, [], ["uv_label_4"]),
    ("diplomacy_trade", "diplomacy_trade", 2320, [], ["uv_trade_hdr", "uv_trade_cattle", "uv_diplomacy_6"]),
    ("scheme_select", "scheme_select", 2350, [], ["uv_label_7"]),
    ("gramani_select", "gramani_select", 3200, [], ["uv_prompt_16"]),
    ("turn_log", "turn_log", 3200, ["--mash", "50", "--mash-key", "circle"], ["uv_turnlog_8"]),
    ("event_log", "event_log", 3030, ["--mash", "60", "--mash-key", "circle"], ["uv_eventlog_8"]),
    ("turn_arrival", "turn_arrival", 2570, ["--mash", "50", "--mash-key", "circle"], ["uv_arrival_8"]),
    ("trade_confirm", "trade_confirm", 2150, [], ["uv_choice_4", "uv_trade_prompt_7"]),
    ("search_encounter", "search_encounter", 2150, [], ["uv_search_prompt_7", "uv_search_opt_5"]),
    ("cattle_result", "cattle_result", 2150, [], ["uv_cattle_line_7"]),
    ("fame_up", "fame_up", 2150, [], ["uv_fame_up_6"]),
    ("next_challenge", "next_challenge", 2150, [], ["uv_next_6", "uv_battle_opt_6"]),
]


def write_uv_meta() -> None:
    entries = json.loads((ROOT / "script" / "11_ui_uv_labels.json").read_text(encoding="utf-8"))
    rows = []
    for e in entries:
        if e.get("status") == "data" or e["box"].endswith("_ovl"):
            continue
        rows.append(f"{e['id']}\t{e['box']}\t{e['kind']}\t{e['addr']}\t{e['chars']}")
    META_TSV.parent.mkdir(parents=True, exist_ok=True)
    META_TSV.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")


def run_one(rom: Path, item: tuple[str, str, int, list[str], list[str]]) -> tuple[str, list[str], list[str]]:
    name, scene, frames, extra, want = item
    out = ROOT / "work" / "qa" / "uv_cap" / name
    if out.exists():
        shutil.rmtree(out)
    cmd = [
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
        str(rom), "--out", str(out), "--debugger",
        "--script", str(WARP), "--script", str(UV_LOG),
        "--var", f"SCENE='{scene}'",
        "--var", f"UV_META_FILE='{META_TSV.relative_to(ROOT).as_posix()}'",
        "--frames", str(frames), "--smoke",
        *extra,
    ]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return name, want, [f"emu failed ({r.returncode}): {r.stderr.strip() or r.stdout.strip()}"]
    log_txt = (out / "log.txt").read_text(encoding="utf-8", errors="replace")
    found = set()
    for line in log_txt.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "UV_LABEL":
            found.add(parts[1])
    missing = [g for g in want if g not in found]
    BOX_SHOTS.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out / "final.png", BOX_SHOTS / f"{name}.png")
    shutil.copy2(out / "log.txt", BOX_SHOTS / f"{name}.log")
    return name, sorted(found), missing


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rom", type=Path, default=ROM)
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args(argv)

    write_uv_meta()
    todo = [c for c in CAPTURES if not args.only or c[0] in args.only]
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for name, found, missing in ex.map(lambda c: run_one(args.rom, c), todo):
            status = "OK" if not missing else f"MISSING {missing}"
            print(f"{name:22s}: {status}  (seen: {', '.join(found) or 'none'})")
            if missing:
                bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
