"""Release-time verification helpers called by tools/release.py:

    python -X utf8 tools/release_checks.py --jp-left
    python -X utf8 tools/release_checks.py --debug-off

Unpacks the actual built disc image (build/meru-purana_en.cue) into a temp dir so every
check inspects the shipped image rather than an intermediate buffer.
"""
from __future__ import annotations

import argparse
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as disc_build  # noqa: E402
import dte  # noqa: E402
import insert as text_insert  # noqa: E402
import wrap  # noqa: E402
from skill import SCRIPTS  # noqa: E402

RAM_BASE = 0x80010000
HDR_SIZE = 0x800
EN_CUE = ROOT / "build" / "meru-purana_en.cue"
SLOTS_TXT = ROOT / "build" / "slots.txt"


def _ram_to_off(addr: int) -> int:
    return addr - RAM_BASE + HDR_SIZE


def check_jp_left() -> int:
    """Verify zero leftover Shift-JIS across SLPS_003.59 (slots + decoded text) and all 7 SERIF*.MDF."""
    jp_left = os.path.join(SCRIPTS, "jp_left.py")
    with tempfile.TemporaryDirectory(prefix="rel_jpleft_", dir=ROOT / "work") as td:
        orig_tree, _ = disc_build.unpack_disc(disc_build.ORIG_CUE, Path(td) / "orig")
        built_tree, _ = disc_build.unpack_disc(EN_CUE, Path(td) / "built")

        # 1. SLPS_003.59 pointer slots (--orig --slots --kanji-runs --min 2)
        r = subprocess.run([
            sys.executable, "-X", "utf8", jp_left,
            str(built_tree / "SLPS_003.59"),
            "--orig", str(orig_tree / "SLPS_003.59"),
            "--sjis", "--slots", str(SLOTS_TXT), "--kanji-runs", "--min", "2",
        ], cwd=ROOT)
        if r.returncode:
            return r.returncode

        # 2. All 7 SERIF0..6.MDF files (--sjis --kanji-runs --min 2)
        for i in range(7):
            mdf = built_tree / "SERIF" / f"SERIF{i}.MDF"
            r = subprocess.run([
                sys.executable, "-X", "utf8", jp_left,
                str(mdf), "--sjis", "--kanji-runs", "--min", "2",
            ], cwd=ROOT)
            if r.returncode:
                return r.returncode

        # 3. DTE-decoded EXE strings + fixed System A/B tables (--sjis --kanji-runs --min 2)
        new_exe = (built_tree / "SLPS_003.59").read_bytes()
        banks = text_insert.load_all_scripts()
        all_entries = [e for _, es in banks for e in es if e.get("status") != "data"]
        decoded_chunks: list[bytes] = []
        for e in all_entries:
            if e["system"] == "A" and e["kind"] == "ptr":
                slot_off = _ram_to_off(int(e["slot"], 16))
                target_ram = struct.unpack_from("<I", new_exe, slot_off)[0]
                t_off = _ram_to_off(target_ram)
                nul = new_exe.index(0, t_off)
                raw = new_exe[t_off:nul]
                decoded_chunks.append(raw if wrap.slots(e) else dte.decode(raw))
            elif e["system"] == "A" and e["kind"] in ("direct", "fixed", "cutscene_clut", "lib_tpl"):
                off = _ram_to_off(int(e["addr"], 16))
                raw = new_exe[off : off + e["raw_len"]]
                if e["box"] == "memcard_title":
                    txt = raw.decode("shift_jis")
                    if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", txt):
                        print(f"FAIL memcard_title JP left in {e['id']}: {txt!r}", file=sys.stderr)
                        return 1
                else:
                    decoded_chunks.append(raw)
            elif e["system"] == "B":
                off = _ram_to_off(int(e["addr"], 16))
                decoded_chunks.append(new_exe[off : off + e["raw_len"]])

        decoded_bin = Path(td) / "decoded_text.bin"
        decoded_bin.write_bytes(b"\x00".join(decoded_chunks))
        r = subprocess.run([
            sys.executable, "-X", "utf8", jp_left,
            str(decoded_bin), "--sjis", "--kanji-runs", "--min", "2",
        ], cwd=ROOT)
        if r.returncode:
            return r.returncode

    print("release jp_left ok: 0 leftover Shift-JIS across SLPS_003.59 slots, decoded EXE text, memcard titles, and SERIF0..6.MDF")
    return 0


def check_debug_off() -> int:
    """Verify no debug hooks, marker strings, or stale QA scope remain in the release build."""
    with tempfile.TemporaryDirectory(prefix="rel_dbgoff_", dir=ROOT / "work") as td:
        orig_tree, _ = disc_build.unpack_disc(disc_build.ORIG_CUE, Path(td) / "orig")
        built_tree, _ = disc_build.unpack_disc(EN_CUE, Path(td) / "built")
        new_exe = (built_tree / "SLPS_003.59").read_bytes()

        # 1. Reject marker strings or debug-harness strings compiled into SLPS_003.59
        for needle in (b"[t01_", b"[s01_", b"quick brown fox", b"SCENE_OK", b"warp.lua", b"string_viewer"):
            if needle in new_exe:
                print(f"FAIL debug_off: found forbidden marker/debug bytes {needle!r} in SLPS_003.59", file=sys.stderr)
                return 1

        # 2. Verify only the 17 intended disc files differ from original (no extra debug files on disc)
        orig_files = {p.relative_to(orig_tree).as_posix() for p in orig_tree.rglob("*") if p.is_file()}
        built_files = {p.relative_to(built_tree).as_posix() for p in built_tree.rglob("*") if p.is_file()}
        if orig_files != built_files:
            print(f"FAIL debug_off: disc file set changed: {orig_files ^ built_files}", file=sys.stderr)
            return 1
        changed = {
            rel for rel in orig_files
            if (orig_tree / rel).read_bytes() != (built_tree / rel).read_bytes()
        }
        expected = {
            "SLPS_003.59",
            "MAIN/FONT.TIM",
            *(f"SERIF/SERIF{i}.MDF" for i in range(7)),
            "IVN2/OPE8.TIM", "IVN/ED12.TIM", "IVN2/EV4.TIM", "MAIN/OVER.TIM",
            "MAIN/ICON.TIM", "MAIN/LO.TIM", "IVN/ED11.TIM", "IVN/AIR0.TIM",
        }
        if changed != expected:
            print(f"FAIL debug_off: unexpected changed disc files: {changed ^ expected}", file=sys.stderr)
            return 1

    # 3. Verify qa_gate.py scope lists 0 scenes to re-tour on the built image
    r = subprocess.run(
        [sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "qa_gate.py"), "scope", "work/qa/manifest.tsv"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or "0 scenes to re-tour" not in (r.stdout + r.stderr):
        print(f"FAIL debug_off: qa_gate.py scope is not clean:\n{r.stdout}\n{r.stderr}", file=sys.stderr)
        return 1

    # 4. Verify docs/bugs.md has no unticked playtest issues
    bugs = ROOT / "docs" / "bugs.md"
    if not bugs.is_file():
        print("FAIL debug_off: missing docs/bugs.md (agent playtest report required)", file=sys.stderr)
        return 1
    unticked = re.findall(r"(?m)^\s*[-*]\s*\[ \].*$", bugs.read_text(encoding="utf-8"))
    if unticked:
        print(f"FAIL debug_off: {len(unticked)} unticked issue(s) in docs/bugs.md: {unticked[0]}", file=sys.stderr)
        return 1

    print("release debug_off ok: no marker/debug code, 17/17 expected disc files, 0 scoped scenes, 0 open bugs")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--jp-left", action="store_true")
    g.add_argument("--debug-off", action="store_true")
    a = ap.parse_args(argv)
    return check_jp_left() if a.jp_left else check_debug_off()


if __name__ == "__main__":
    sys.exit(main())
