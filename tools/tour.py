"""Phase 8 QA tour, stress-save, graphics-proof, and text-coverage runner for Meru Purana (PS1).

Produces crisp zoom=2, cols=1 sheets (640 px wide -> 1280 px paired EN|JP in vqa.py, so vision
models never downscale 6x12 half-width pixel strokes) and paginated sub-sheets when a scene has
more than 3 unique tiles.

Usage:
    python -X utf8 tools/tour.py                     # EN QA tour -> work/qa/tour/ + work/qa/cover/
    python -X utf8 tools/tour.py --jp                # JP reference tour -> work/qa/tour_jp/
    python -X utf8 tools/tour.py --only NAME ...     # Re-tour specific scenes
    python -X utf8 tools/tour.py --states            # Regenerate EN savestates in work/states_en/
    python -X utf8 tools/tour.py --coverage          # System A/B/C/memcard text-coverage sweeps
    python -X utf8 tools/tour.py --coverage --uv-only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "debug"))
from skill import SCRIPTS  # noqa: E402

sys.path.append(SCRIPTS)
import build as disc_build  # noqa: E402
import pool  # noqa: E402
import save as save_ed  # noqa: E402

EN_ROM = ROOT / "build" / "meru-purana_en.cue"
EN_BIN = ROOT / "build" / "meru-purana_en.bin"
JP_ROM = ROOT / "rom" / "Meru Purana (Japan).cue"
WARP = ROOT / "tools" / "debug" / "warp.lua"
COVER_HOOK = ROOT / "tools" / "debug" / "cover_hook.lua"
STRING_VIEWER = ROOT / "tools" / "debug" / "string_viewer.lua"
SYSB_VIEWER = ROOT / "tools" / "debug" / "sysb_viewer.lua"
UV_SWEEP = ROOT / "tools" / "debug" / "uv_sweep.lua"
UV_META = ROOT / "work" / "qa" / "uv_meta.tsv"
STRINGS_TSV = ROOT / "build" / "strings.tsv"
SAVES_DIR = ROOT / "work" / "saves"
STATES_EN = ROOT / "work" / "states_en"


@dataclass
class SceneSpec:
    name: str
    warp_scene: str | None  # None for --sav-driven stress scenes
    frames: int
    shots: str = ""  # explicit comma-separated frame numbers
    route: str = ""  # ONLY for warp_scene=None (never mix with warp.lua L.press!)
    mash: int = 0
    sav: str = ""  # filename under work/saves/
    post_dir: str = ""  # optional warp.lua POST_DIR (step after landing on menu)
    post_start: int = 0
    post_count: int = 2
    post_gap: int = 65
    sweep_mode: str = ""  # optional uv_sweep.lua SWEEP_MODE (e.g. battle_pause)
    box_crop: str = ""  # optional x,y,w,h for zoomed dialogue text-box crop sheet (zoom=2, cols=1)
    zoom_crop: str = ""  # optional x,y,w,h for extra high-zoom graphics proof sheet
    zoom_factor: int = 3
    tiles_per_sheet: int = 2  # max full-frame zoom=2 tiles stacked vertically (640x960 -> 1280x960 EN|JP)
    max_tiles: int = 12


# Complete Phase 8 scene list:
#   1. All 9 graphics-text rows in docs/re/graphics.md (cold-boot + zoomed proofs)
#   2. All 37 scenes in tools/debug/scenes.tsv (title, scenarios, map, pause, submenus, battles, endings)
#   3. All 16 extra Phase 7 System C UI screens + battle_pause
#   4. 3 stress saves (widest 5 names + max numbers/items/library, scenario mode, 0-count edge case)
SCENES: list[SceneSpec] = [
    # --- Group 1: Boot & Graphics-Text Proofs ---
    SceneSpec(
        "gfx_boot_logo", "boot_logo", 1040,
        shots="970,1010", zoom_crop="40,56,240,96", zoom_factor=3,
    ),
    SceneSpec(
        "gfx_disc_loading", "disc_loading", 1220,
        shots="1180", box_crop="0,12,320,76",
    ),
    SceneSpec(
        "gfx_opening_logo", "opening_logo", 4100,
        shots="3700,4000", zoom_crop="24,60,272,120", zoom_factor=2,
    ),
    SceneSpec(
        "gfx_opening_credits", "opening_credits", 5200,
        shots="2250,2550,2850,3150,3450,4150,4600,5050", tiles_per_sheet=2,
    ),
    SceneSpec(
        "gfx_conquest_victory", "conquest_victory", 2680,
        shots="2580,2640", zoom_crop="24,120,272,88", zoom_factor=3,
    ),
    SceneSpec(
        "gfx_game_over", "game_over", 3520,
        shots="3360,3480", zoom_crop="48,48,224,148", zoom_factor=3,
    ),
    SceneSpec(
        "gfx_ending_art", "ending_art", 3700,
        shots="2700,3300,3650", tiles_per_sheet=2,
    ),
    SceneSpec(
        "gfx_ending_credits", "ending_credits", 6600,
        shots="4000,4450,4900,5350,5800,6250,6550", tiles_per_sheet=2,
    ),

    # --- Group 2: Title & Setup Flow ---
    SceneSpec("title_mode", "title_mode", 1780, shots="1760"),
    SceneSpec("title_players", "title_players", 1880, shots="1860"),
    SceneSpec(
        "title_party", "title_party", 2200,
        shots="1920,2010,2100", post_dir="right", post_start=1940, post_count=2, post_gap=75,
        box_crop="0,12,320,76",
    ),
    SceneSpec("title_controller", "title_controller", 2060, shots="2040"),
    SceneSpec("title_confirm", "title_confirm", 2100, shots="2090"),
    SceneSpec("title_scenario", "title_scenario", 2220, shots="2200"),

    # --- Group 3: Scenarios & Dialogue (full-frame + zoomed dialogue text-box crops) ---
    SceneSpec(
        "scenario_1_prologue", "scenario_1_prologue", 2500,
        shots="1960,2100,2240,2380", mash=95, box_crop="0,40,320,76",
    ),
    SceneSpec(
        "scenario_1_card", "scenario_1_card", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "scenario_2", "scenario_2", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "scenario_3", "scenario_3", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "scenario_4", "scenario_4", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "scenario_5", "scenario_5", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "scenario_6", "scenario_6", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "ura_1", "ura_1", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "ura_6", "ura_6", 2650,
        shots="2120,2320,2520", mash=110, box_crop="0,150,320,84",
    ),
    SceneSpec(
        "pair_event", "pair_event", 3600,
        shots="3240,3340,3440,3540", post_dir="circle", post_start=3260, post_count=3, post_gap=95,
        box_crop="0,12,320,76",
    ),
    SceneSpec(
        "map_search", "map_search", 2420,
        shots="2220,2380", box_crop="0,12,320,76",
    ),

    # --- Group 4: Map, Pause, Submenus, Battles & System C UI ---
    SceneSpec("no_scenario_map", "no_scenario_map", 2180, shots="2160"),
    SceneSpec("action_attack", "action_attack", 2380, shots="2360"),
    SceneSpec("pause_menu", "pause_menu", 2240, shots="2220"),
    SceneSpec("member_list", "member_list", 2400, shots="2380"),
    SceneSpec(
        "item_menu", "item_menu", 2640,
        shots="2410,2500,2590", post_dir="right", post_start=2430, post_count=2, post_gap=75,
        box_crop="0,12,320,76",
    ),
    SceneSpec("options_menu", "options_menu", 2420, shots="2400"),
    SceneSpec("sub_options_toggles", "sub_options_toggles", 2500, shots="2480"),
    SceneSpec(
        "manual_screen", "manual_screen", 2950,
        shots="2760,2870", post_dir="down", post_start=2790, post_count=1, post_gap=60,
        box_crop="0,12,320,76",
    ),
    SceneSpec(
        "sub_manual_tabs", "sub_manual_tabs", 2740,
        shots="2520,2700", post_dir="circle", post_start=2540, post_count=2, post_gap=60,
    ),
    SceneSpec(
        "sub_manual_items", "sub_manual_items", 2740,
        shots="2620,2700", post_dir="circle", post_start=2640, post_count=1, post_gap=60,
    ),
    SceneSpec(
        "event_library", "event_library", 2760,
        shots="2560,2650,2730", post_dir="right", post_start=2580, post_count=2, post_gap=70,
        box_crop="0,12,320,76",
    ),
    SceneSpec("save_load_menu", "save_load_menu", 2480, shots="2460"),
    SceneSpec("member_action", "member_action", 2500, shots="2480"),
    SceneSpec("trade_item", "trade_item", 2400, shots="2380"),
    SceneSpec("target_select", "target_select", 2240, shots="2220"),
    SceneSpec("diplomacy_trade", "diplomacy_trade", 2340, shots="2320"),
    SceneSpec("scheme_select", "scheme_select", 2370, shots="2350"),
    SceneSpec("gramani_select", "gramani_select", 3220, shots="3200"),
    SceneSpec("turn_log", "turn_log", 3220, shots="2900,3180", mash=50),
    SceneSpec("event_log", "event_log", 3060, shots="2800,3020", mash=60),
    SceneSpec("turn_arrival", "turn_arrival", 2520, shots="2500"),
    SceneSpec("trade_confirm", "trade_confirm", 2170, shots="2150"),
    SceneSpec("search_encounter", "search_encounter", 2170, shots="2150"),
    SceneSpec("cattle_result", "cattle_result", 2170, shots="2150"),
    SceneSpec("fame_up", "fame_up", 2170, shots="2150"),
    SceneSpec("next_challenge", "next_challenge", 2170, shots="2150"),
    SceneSpec("battle_cmd", "battle_cmd", 2340, shots="2300"),
    SceneSpec("battle_pause", "battle_cmd", 2320, shots="2300", sweep_mode="battle_pause"),
    SceneSpec("battle_boss", "battle_boss", 2420, shots="2380"),
    SceneSpec("battle_results", "battle_results", 3360, shots="3310"),

    # --- Group 5: Stress Saves (cold-boot with --sav, paginated zoom=2 cols=1) ---
    SceneSpec(
        "stress_widest", None, 3800,
        sav="stress_widest.mcd",
        route=(
            "1700 -;6 circle;130 -;6 circle;120 -;6 circle;380 -"
            ";6 cross;70 -;6 down;25 -;6 circle;120 -"
            ";6 cross;70 -;6 down;25 -;6 circle;120 -"
            ";6 cross;70 -;6 down;25 -;6 circle;70 -"
            ";6 down;20 -;6 down;20 -;6 down;20 -;6 down;20 -;6 circle;120 -"
            ";6 cross;70 -;6 cross;70 -;6 down;25 -;6 circle;80 -;6 down;25 -;6 circle;140 -"
        ),
        shots="1845,2520,2750,3180",
        tiles_per_sheet=2,
    ),
    SceneSpec(
        "stress_scenario", None, 3150,
        sav="stress_scenario.mcd",
        route=(
            "1700 -;6 circle;130 -;6 circle;120 -;6 circle;420 -"
            ";6 cross;70 -;6 down;25 -;6 circle;120 -"
            ";6 cross;70 -;6 down;25 -;6 circle;120 -"
        ),
        shots="1845,2550,2780",
        tiles_per_sheet=2,
    ),
    SceneSpec(
        "stress_zero", None, 3500,
        sav="stress_zero.mcd",
        route=(
            "1700 -;6 circle;130 -;6 circle;120 -;6 circle;380 -"
            ";6 cross;70 -;6 down;25 -;6 circle;120 -"
            ";6 cross;70 -;6 down;25 -;6 circle;120 -"
            ";6 cross;70 -;6 down;25 -;6 circle;70 -"
            ";6 down;20 -;6 down;20 -;6 down;20 -;6 down;20 -;6 circle;120 -"
        ),
        shots="1845,2520,2750,3180",
        tiles_per_sheet=2,
    ),
]
SCENE_MAP = {s.name: s for s in SCENES}


def ensure_uv_meta() -> None:
    entries = json.loads((ROOT / "script" / "11_ui_uv_labels.json").read_text(encoding="utf-8"))
    rows = []
    for e in entries:
        if e.get("status") == "data" or e["box"].endswith("_ovl"):
            continue
        rows.append(f"{e['id']}\t{e['box']}\t{e['kind']}\t{e['addr']}\t{e['chars']}")
    UV_META.parent.mkdir(parents=True, exist_ok=True)
    UV_META.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")


def ensure_stress_saves() -> None:
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    base = SAVES_DIR / "base.mcd"
    if not base.exists() or not save_ed.find_save_blocks(base.read_bytes()):
        out = ROOT / "work" / "qa" / "make_base_save"
        rc = subprocess.run([
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
            str(EN_ROM), "--out", str(out), "--script", str(WARP),
            "--var", "SCENE='save_fixture'", "--frames", "3600", "--smoke",
        ], cwd=ROOT).returncode
        if rc:
            sys.exit(rc)
        shutil.copy2(out / "memcard1.mcd", base)

    save_ed.edit_save(
        base, SAVES_DIR / "stress_widest.mcd",
        mode=0, fame=99, livestock=99, items=0xFFFF,
        members=[15, 67, 37, 42, 64], max_stats=True, library=2,
    )
    save_ed.edit_save(
        base, SAVES_DIR / "stress_scenario.mcd",
        mode=1, scenario=5, turn=99, fame=99, livestock=99, items=0xFFFF,
        members=[15, 67, 37, 42, 64], max_stats=True, library=2,
    )
    save_ed.edit_save(
        base, SAVES_DIR / "stress_zero.mcd",
        mode=0, fame=0, livestock=0, items=0,
        members=[0], max_stats=False, library=0,
    )


def _dedupe_frames(pngs: list[Path], max_tiles: int) -> list[Path]:
    """Drop tiny black display-off frames (<40x40) and consecutive byte-identical frames."""
    kept: list[Path] = []
    last_hash: str | None = None
    for p in pngs:
        try:
            with Image.open(p) as im:
                if im.width < 40 or im.height < 40:
                    continue
                h = hashlib.sha1(im.tobytes()).hexdigest()
        except Exception:
            continue
        if h == last_hash:
            continue
        last_hash = h
        kept.append(p)
    if len(kept) > max_tiles:
        idxs = [round(i * (len(kept) - 1) / (max_tiles - 1)) for i in range(max_tiles)]
        kept = [kept[i] for i in dict.fromkeys(idxs)]
    return kept


def _build_sheet(frames: list[Path], out_png: Path, *, cols: int, crop: str = "", zoom: int = 2) -> int:
    if not frames:
        return 1
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "sheet.py"),
        *(str(p) for p in frames),
        "--out", str(out_png),
        "--cols", str(cols),
        "--div", "1",
    ]
    if crop:
        cmd.extend(["--crop", crop])
    if zoom > 1:
        cmd.extend(["--zoom", str(zoom)])
    return subprocess.run(cmd, cwd=ROOT, capture_output=True).returncode


def _file_sha1(p: Path) -> str:
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha1").hexdigest()


def run_tour(
    *,
    rom: Path,
    out_sheets: Path,
    out_runs: Path,
    only: list[str],
    jobs: int,
    with_cover: bool,
    force: bool,
) -> int:
    ensure_uv_meta()
    ensure_stress_saves()
    out_sheets.mkdir(parents=True, exist_ok=True)
    out_runs.mkdir(parents=True, exist_ok=True)
    if with_cover and STRINGS_TSV.is_file():
        shutil.copy2(STRINGS_TSV, out_runs / "strings.tsv")

    rom_hash = _file_sha1(EN_BIN if rom == EN_ROM else ROOT / "rom" / "Meru Purana (Japan) (Track 01).bin")
    script_hash = _file_sha1(WARP)[:12] + "_" + _file_sha1(Path(__file__))[:12]
    selected = [SCENE_MAP[n] for n in only] if only else list(SCENES)

    def key_for(name: str) -> str:
        s = SCENE_MAP[name]
        sig = f"{rom_hash}:{script_hash}:{with_cover}:{s}"
        return hashlib.sha1(sig.encode()).hexdigest()

    def marker_for(name: str) -> Path:
        return out_runs / name / "done.key"

    def run_one(name: str) -> int:
        s = SCENE_MAP[name]
        run_dir = out_runs / name
        if run_dir.exists():
            shutil.rmtree(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)

        # Clean old sheets for this scene before writing new ones
        for old in out_sheets.glob(f"{s.name}.png"):
            old.unlink()
        for old in out_sheets.glob(f"{s.name}_p*.png"):
            old.unlink()
        for old in out_sheets.glob(f"{s.name}_box.png"):
            old.unlink()
        for old in out_sheets.glob(f"{s.name}_zoom.png"):
            old.unlink()

        cmd = [
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
            str(rom), "--out", str(run_dir),
            "--frames", str(s.frames),
        ]
        if with_cover or s.sweep_mode:
            cmd.append("--debugger")
        if s.warp_scene:
            cmd.extend(["--script", str(WARP), "--var", f"SCENE='{s.warp_scene}'"])
        if s.post_dir:
            cmd.extend([
                "--var", f"POST_DIR='{s.post_dir}'",
                "--var", f"POST_START={s.post_start}",
                "--var", f"POST_COUNT={s.post_count}",
                "--var", f"POST_GAP={s.post_gap}",
            ])
        if s.sweep_mode:
            cmd.extend(["--script", str(UV_SWEEP), "--var", f"SWEEP_MODE='{s.sweep_mode}'"])
        if with_cover:
            cmd.extend([
                "--script", str(COVER_HOOK),
                "--var", f"UV_META_FILE='{UV_META.relative_to(ROOT).as_posix()}'",
            ])
        if s.sav:
            cmd.extend(["--sav", str(SAVES_DIR / s.sav)])
        if s.route:
            cmd.extend(["--route-str", s.route])
        if s.mash:
            cmd.extend(["--mash", str(s.mash), "--mash-key", "circle"])
        if s.shots:
            cmd.extend(["--shots", s.shots])

        rc = pool.run_cmd(cmd, run_dir / "emu_stdout.log", timeout=180)
        if rc != 0:
            return rc

        raw_pngs = sorted(run_dir.glob("f*.png"))
        if not raw_pngs:
            final_png = run_dir / "final.png"
            if final_png.is_file():
                raw_pngs = [final_png]
        frames = _dedupe_frames(raw_pngs, s.max_tiles)
        if not frames:
            return 2

        # Crisp zoom=2, cols=1 sheets (640 px wide -> 1280 px paired EN|JP, zero vision downscaling!)
        if len(frames) <= s.tiles_per_sheet:
            if _build_sheet(frames, out_sheets / f"{s.name}.png", cols=1, zoom=2) != 0:
                return 3
        else:
            for pi, idx in enumerate(range(0, len(frames), s.tiles_per_sheet), 1):
                chunk = frames[idx : idx + s.tiles_per_sheet]
                if _build_sheet(chunk, out_sheets / f"{s.name}_p{pi}.png", cols=1, zoom=2) != 0:
                    return 3

        # Optional zoomed dialogue text-box crop sheet (640x152 per tile, up to 5 tiles -> 1280x760 EN|JP)
        if s.box_crop:
            if _build_sheet(
                frames, out_sheets / f"{s.name}_box.png",
                cols=1, crop=s.box_crop, zoom=2,
            ) != 0:
                return 4

        # Optional high-zoom graphics proof sheet (single sharpest final tile)
        if s.zoom_crop:
            if _build_sheet(
                [frames[-1]], out_sheets / f"{s.name}_zoom.png",
                cols=1, crop=s.zoom_crop, zoom=s.zoom_factor,
            ) != 0:
                return 5
        return 0

    results = pool.run_pool(
        [s.name for s in selected],
        run_one,
        workers=jobs,
        key=None if force else key_for,
        marker=None if force else marker_for,
        cost=lambda n: SCENE_MAP[n].frames,
    )
    bad = [k for k, v in results.items() if v.startswith("FAIL")]
    ok = sum(1 for v in results.values() if v == "ok")
    skip = sum(1 for v in results.values() if v == "skipped")
    print(f"tour ({rom.name}): {ok} ok, {skip} skipped, {len(bad)} failed")
    for b in bad:
        print(f"  FAIL {b}: {results[b]}")
    return 1 if bad else 0


def regen_en_states(jobs: int) -> int:
    STATES_EN.mkdir(parents=True, exist_ok=True)
    rc = subprocess.run([
        sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "scene_states.py"),
        "regen", str(ROOT / "tools" / "debug" / "scenes.tsv"),
        "--rom", str(EN_ROM),
        "--warp", str(WARP),
        "--out", str(STATES_EN),
        "--jobs", str(jobs), "--resume",
    ], cwd=ROOT).returncode
    if rc:
        return rc
    print("EN savestates regenerated in work/states_en/")
    return 0


def run_coverage_sweep(jobs: int, *, uv_only: bool = False) -> int:
    cover_dir = ROOT / "work" / "qa" / "cover"
    cover_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(STRINGS_TSV, cover_dir / "strings.tsv")

    if not uv_only and (
        not (STATES_EN / "item_menu.sstate").is_file()
        or not (STATES_EN / "member_list.sstate").is_file()
    ):
        rc = regen_en_states(jobs)
        if rc:
            return rc

    serif_dir = ROOT / "work" / "qa" / "built_serif"
    if not uv_only:
        if serif_dir.exists():
            shutil.rmtree(serif_dir)
        with tempfile.TemporaryDirectory(prefix="serif_unpack_", dir=ROOT / "work") as td:
            tree, _ = disc_build.unpack_disc(EN_ROM, Path(td))
            shutil.copytree(tree / "SERIF", serif_dir)

    all_entries = []
    for p in sorted((ROOT / "script").glob("*.json")):
        for e in json.loads(p.read_text(encoding="utf-8")):
            if e.get("status") != "data":
                all_entries.append(e)
    sys_by_id = {e["id"]: (e["system"], e["box"]) for e in all_entries}

    sysa_rows: list[str] = []
    sysb_rows: list[str] = []
    for line in STRINGS_TSV.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        eid, hx = line.split("\t")[:2]
        sys_tag, box = sys_by_id[eid]
        if sys_tag == "A" and box != "memcard_title":
            sysa_rows.append(f"{eid}\t{hx}")
        elif sys_tag == "B":
            sysb_rows.append(f"{eid}\t{hx}")

    sysa_tsv = ROOT / "work" / "qa" / "sysa_strings.tsv"
    sysb_tsv = ROOT / "work" / "qa" / "sysb_strings.tsv"
    sysa_tsv.write_text("# id\thex_addr\n" + "\n".join(sysa_rows) + "\n", encoding="utf-8", newline="\n")
    sysb_tsv.write_text("# id\thex_addr\n" + "\n".join(sysb_rows) + "\n", encoding="utf-8", newline="\n")

    block_size = 600
    jobs_spec: list[tuple[str, list[str], int]] = []
    for idx in range(0, len(sysa_rows), block_size):
        bname = f"viewer_sysa_{idx // block_size:02d}"
        lo = idx + 1
        hi = min(len(sysa_rows), idx + block_size)
        count = hi - lo + 1
        frames = count * 14 + 400
        out = cover_dir / bname
        cmd = [
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
            str(EN_ROM), "--out", str(out), "--debugger",
            "--state-in", str(STATES_EN / "item_menu.sstate"),
            "--script", str(STRING_VIEWER),
            "--var", f"STRINGS_FILE='{sysa_tsv.relative_to(ROOT).as_posix()}'",
            "--var", f"SERIF_DIR='{serif_dir.relative_to(ROOT).as_posix()}'",
            "--var", f"START={lo}",
            "--var", f"STOP={hi}",
            "--var", "STEP_FRAMES=8",
            "--var", "VIEW_SHOT_EVERY=0",
            "--var", "EN_BUILD=1",
            "--frames", str(frames),
        ]
        jobs_spec.append((bname, cmd, frames))

    jobs_spec.append((
        "viewer_sysb",
        [
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
            str(EN_ROM), "--out", str(cover_dir / "viewer_sysb"), "--debugger",
            "--state-in", str(STATES_EN / "member_list.sstate"),
            "--script", str(SYSB_VIEWER),
            "--var", f"STRINGS_FILE='{sysb_tsv.relative_to(ROOT).as_posix()}'",
            "--frames", "1200",
        ],
        1200,
    ))

    ensure_stress_saves()
    for m_idx, sav_name in ((0, "stress_widest.mcd"), (1, "stress_scenario.mcd")):
        bname = f"memcard_mode_{m_idx}"
        jobs_spec.append((
            bname,
            [
                sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
                str(EN_ROM), "--out", str(cover_dir / bname), "--debugger",
                "--sav", str(SAVES_DIR / sav_name),
                "--script", str(COVER_HOOK),
                "--route-str",
                "1700 -;6 circle;130 -;6 circle;120 -;6 circle;380 -"
                ";6 cross;70 -;6 down;20 -;6 down;20 -;6 down;20 -;6 down;20 -;6 circle;80 -"
                ";6 circle;120 -;6 circle;120 -;6 circle;120 -;6 circle;80 -",
                "--frames", "3600",
            ],
            3600,
        ))
    ura_sav = SAVES_DIR / "stress_ura.mcd"
    save_ed.edit_save(
        SAVES_DIR / "base.mcd", ura_sav,
        mode=2, scenario=6, turn=1, fame=10, livestock=10, items=0, members=[0], library=0,
    )
    jobs_spec.append((
        "memcard_mode_2",
        [
            sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
            str(EN_ROM), "--out", str(cover_dir / "memcard_mode_2"), "--debugger",
            "--sav", str(ura_sav),
            "--script", str(COVER_HOOK),
            "--route-str",
            "1700 -;6 circle;130 -;6 circle;120 -;6 circle;380 -"
            ";6 cross;70 -;6 down;20 -;6 down;20 -;6 down;20 -;6 down;20 -;6 circle;80 -"
            ";6 circle;120 -;6 circle;120 -;6 circle;120 -;6 circle;80 -",
            "--frames", "3600",
        ],
        3600,
    ))

    ensure_uv_meta()
    uv_sweeps = [
        ("uv_sweep_items", "diplomacy_trade", "items", 2600, []),
        ("uv_sweep_popups", "title_confirm", "popups", 2280, []),
        ("uv_sweep_trade_prompt", "trade_confirm", "trade_prompt", 2200, []),
        ("uv_sweep_cattle", "cattle_result", "cattle", 2240, []),
        ("uv_sweep_prompt8", "action_attack", "prompt8", 2360, []),
        ("uv_sweep_arrival1", "turn_arrival", "arrival1", 2560, []),
        ("uv_sweep_arrival2", "turn_arrival", "arrival2", 2560, []),
        ("uv_sweep_eventlog", "event_log", "eventlog", 3300, ["--mash", "60", "--mash-key", "circle"]),
        ("uv_sweep_turnlog", "no_scenario_map", "turnlog", 2380, []),
        ("uv_sweep_results", "battle_results", "results", 3350, []),
        ("uv_sweep_battle_pause", "battle_cmd", "battle_pause", 2320, []),
        ("uv_sweep_options_all", "options_menu", "options_all", 2620, []),
        ("uv_sweep_manual_all", "sub_manual_tabs", "manual_all", 2820, []),
    ]
    for bname, scene, smode, fr, extra in uv_sweeps:
        jobs_spec.append((
            bname,
            [
                sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "emu.py"),
                str(EN_ROM), "--out", str(cover_dir / bname), "--debugger",
                "--script", str(WARP),
                "--script", str(UV_SWEEP),
                "--script", str(COVER_HOOK),
                "--var", f"SCENE='{scene}'",
                "--var", f"SWEEP_MODE='{smode}'",
                "--var", f"UV_META_FILE='{UV_META.relative_to(ROOT).as_posix()}'",
                "--var", "UV_FAST=1",
                "--frames", str(fr),
                *extra,
            ],
            fr,
        ))

    spec_map = {n: (cmd, fr) for n, cmd, fr in jobs_spec}
    if uv_only:
        jobs_spec = [j for j in jobs_spec if j[0].startswith("uv_sweep_")]

    def run_job(name: str) -> int:
        cmd, _ = spec_map[name]
        out = cover_dir / name
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True, exist_ok=True)
        return pool.run_cmd(cmd, out / "emu_stdout.log", timeout=240)

    results = pool.run_pool(
        [n for n, _, _ in jobs_spec],
        run_job,
        workers=jobs,
        cost=lambda n: spec_map[n][1],
    )
    bad = [k for k, v in results.items() if v.startswith("FAIL")]
    print(f"coverage sweep: {len(results) - len(bad)}/{len(results)} ok, {len(bad)} failed")
    for b in bad:
        print(f"  FAIL {b}: {results[b]}")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jp", action="store_true", help="run JP reference tour into work/qa/tour_jp/")
    ap.add_argument("--only", nargs="*", default=[], help="run only these scene names")
    ap.add_argument("--jobs", type=int, default=6, help="parallel emulators (default 6)")
    ap.add_argument("--force", action="store_true", help="ignore skip markers and re-run all selected scenes")
    ap.add_argument("--states", action="store_true", help="regenerate EN savestates in work/states_en/")
    ap.add_argument("--coverage", action="store_true", help="run System A/B/C/memcard coverage sweeps into work/qa/cover/")
    ap.add_argument("--uv-only", action="store_true", help="with --coverage, run only System C uv_sweep jobs")
    args = ap.parse_args(argv)

    if args.states:
        return regen_en_states(args.jobs)
    if args.coverage:
        return run_coverage_sweep(args.jobs, uv_only=args.uv_only)

    if args.jp:
        return run_tour(
            rom=JP_ROM,
            out_sheets=ROOT / "work" / "qa" / "tour_jp",
            out_runs=ROOT / "work" / "qa" / "tour_jp_runs",
            only=args.only,
            jobs=args.jobs,
            with_cover=False,
            force=args.force,
        )
    return run_tour(
        rom=EN_ROM,
        out_sheets=ROOT / "work" / "qa" / "tour",
        out_runs=ROOT / "work" / "qa" / "cover",
        only=args.only,
        jobs=args.jobs,
        with_cover=True,
        force=args.force,
    )


if __name__ == "__main__":
    sys.exit(main())
