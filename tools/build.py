"""Build Meru Purana (PS1) disc image: unpack Track 01 + layout, apply patches, repack Track 01 + CUE.

    python -X utf8 tools/build.py [--lang en] [--out build] [--identity | --marker] [--qa ID=TEXT]

Checks the original Track 01 dump against rom.sha1 first.
Unpacks rom/Meru Purana (Japan).cue via dumpsxiso (relative tree paths), applies any patch hooks
to the unpacked tree, repacks with mkpsxiso, extracts the rebuilt Track 01 (.bin), and writes a
multi-track .cue pointing Track 01 at the rebuilt .bin and Tracks 02-21 at the original audio bins.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_rom  # noqa: E402

ROM_DIR = ROOT / "rom"
ORIG_CUE = ROM_DIR / "Meru Purana (Japan).cue"
ORIG_TRACK1 = ROM_DIR / "Meru Purana (Japan) (Track 01).bin"
SECTOR_SIZE = 2352
DEFAULT_LANG = "en"
DEFAULT_OUT = ROOT / "build"

_TRACK2_RE = re.compile(
    r"TRACK\s+02\s+AUDIO\s+INDEX\s+00\s+(\d{2}):(\d{2}):(\d{2})",
    re.IGNORECASE,
)
_CUE_FILE_RE = re.compile(r'^(\s*FILE\s+")([^"]+)("\s+BINARY\s*)$')


def find_mkpsxiso_tool(name: str) -> Path:
    """Locate dumpsxiso or mkpsxiso under tools/mkpsxiso/, falling back to PATH."""
    base = ROOT / "tools" / "mkpsxiso"
    names = (f"{name}.exe", name) if os.name == "nt" else (name, f"{name}.exe")
    if base.is_dir():
        for cand in sorted(base.rglob("*")):
            if cand.is_file() and cand.name.lower() in names:
                return cand
    found = shutil.which(name)
    if found:
        return Path(found)
    sys.exit(f"missing {name}: run `python -X utf8 tools/run_skill.py fetch_emu.py mkpsxiso`")


def _parse_track1_sectors(cue_text: str) -> int:
    """Return Track 01 sector count from mkpsxiso's generated single-bin .cue (TRACK 02 INDEX 00)."""
    m = _TRACK2_RE.search(cue_text)
    if not m:
        sys.exit("mkpsxiso .cue missing TRACK 02 AUDIO INDEX 00; cannot determine Track 01 end")
    mm, ss, ff = (int(g) for g in m.groups())
    return (mm * 60 + ss) * 75 + ff


def write_multitrack_cue(orig_cue: Path, out_cue: Path, track1_bin_name: str) -> None:
    """Write a multi-track .cue using track1_bin_name for Track 01 and relative paths to Tracks 02-21."""
    orig_dir = orig_cue.parent.resolve()
    out_dir = out_cue.parent.resolve()
    lines = orig_cue.read_text(encoding="utf-8").splitlines()
    out_lines: list[str] = []
    file_index = 0
    for line in lines:
        m = _CUE_FILE_RE.match(line)
        if m:
            file_index += 1
            prefix, orig_name, suffix = m.groups()
            if file_index == 1:
                new_ref = track1_bin_name
            else:
                target = orig_dir / orig_name
                if not target.is_file():
                    sys.exit(f"missing audio track: {target}")
                try:
                    new_ref = Path(os.path.relpath(target, out_dir)).as_posix()
                except ValueError:
                    new_ref = target.as_posix()
            out_lines.append(f"{prefix}{new_ref}{suffix}")
        else:
            out_lines.append(line)
    if file_index != 21:
        sys.exit(f"expected 21 FILE entries in {orig_cue}, found {file_index}")
    out_cue.write_text("\n".join(out_lines) + "\n", encoding="utf-8", newline="\n")


def unpack_disc(cue_path: Path, work_dir: Path) -> tuple[Path, Path]:
    """Unpack cue_path into work_dir/tree with relative paths in work_dir/layout.xml."""
    dumpsxiso = find_mkpsxiso_tool("dumpsxiso")
    work_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(dumpsxiso),
        "-q",
        "-e",
        "pcm",
        "-x",
        "tree",
        "-s",
        "layout.xml",
        str(cue_path.resolve()),
    ]
    r = subprocess.run(cmd, cwd=work_dir)
    if r.returncode:
        sys.exit(f"dumpsxiso failed (exit {r.returncode})")
    tree_dir = work_dir / "tree"
    layout_xml = work_dir / "layout.xml"
    if not tree_dir.is_dir() or not layout_xml.is_file():
        sys.exit(f"dumpsxiso did not produce {tree_dir} and {layout_xml}")
    return tree_dir, layout_xml


def repack_track1(layout_xml: Path, out_bin: Path, expected_sectors: int) -> None:
    """Repack layout_xml via mkpsxiso and extract Track 01 into out_bin."""
    mkpsxiso = find_mkpsxiso_tool("mkpsxiso")
    work_dir = layout_xml.parent
    full_bin = work_dir / "rebuilt_full.bin"
    full_cue = work_dir / "rebuilt_full.cue"
    cmd = [
        str(mkpsxiso),
        "-y",
        "-q",
        "-o",
        str(full_bin.name),
        "-c",
        str(full_cue.name),
        str(layout_xml.name),
    ]
    r = subprocess.run(cmd, cwd=work_dir)
    if r.returncode:
        sys.exit(f"mkpsxiso failed (exit {r.returncode})")

    got_sectors = _parse_track1_sectors(full_cue.read_text(encoding="utf-8"))
    if got_sectors != expected_sectors:
        sys.exit(
            f"Track 01 sector count changed ({got_sectors} != {expected_sectors}); "
            "this would shift CDDA tracks 02-21 LBAs"
        )

    out_bin.parent.mkdir(parents=True, exist_ok=True)
    track1_bytes = got_sectors * SECTOR_SIZE
    tmp_out = out_bin.with_suffix(".bin.tmp")
    with full_bin.open("rb") as src, tmp_out.open("wb") as dst:
        remaining = track1_bytes
        while remaining > 0:
            chunk = src.read(min(1 << 20, remaining))
            if not chunk:
                sys.exit(f"short read from {full_bin}: expected {track1_bytes} bytes")
            dst.write(chunk)
            remaining -= len(chunk)
    tmp_out.replace(out_bin)


def build(
    *,
    lang: str = DEFAULT_LANG,
    out_dir: Path = DEFAULT_OUT,
    identity: bool = False,
    patch_tree: Callable[[Path], None] | None = None,
    keep_work: Path | None = None,
) -> tuple[Path, Path]:
    """Build meru-purana_<lang>.bin (Track 01) and .cue in out_dir.

    Checks rom.sha1 before touching anything. If identity=False and patch_tree is given,
    calls patch_tree(tree_dir) before repacking.
    """
    check_rom.check()
    if not ORIG_CUE.is_file():
        sys.exit(f"missing {ORIG_CUE}")
    orig_size = ORIG_TRACK1.stat().st_size
    if orig_size % SECTOR_SIZE != 0:
        sys.exit(f"{ORIG_TRACK1} size {orig_size} is not a multiple of {SECTOR_SIZE}")
    expected_sectors = orig_size // SECTOR_SIZE

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"meru-purana_{lang}"
    out_bin = out_dir / f"{stem}.bin"
    out_cue = out_dir / f"{stem}.cue"

    def _run(work_dir: Path) -> None:
        tree_dir, layout_xml = unpack_disc(ORIG_CUE, work_dir)
        if not identity and patch_tree is not None:
            patch_tree(tree_dir)
        repack_track1(layout_xml, out_bin, expected_sectors)
        write_multitrack_cue(ORIG_CUE, out_cue, out_bin.name)

    if keep_work is not None:
        work_dir = Path(keep_work).resolve()
        if work_dir.exists():
            shutil.rmtree(work_dir)
        _run(work_dir)
    else:
        work_parent = ROOT / "work"
        work_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="build_", dir=work_parent) as tmp:
            _run(Path(tmp))

    return out_bin, out_cue


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", default=DEFAULT_LANG, help="target language code (default: en)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory (default: build/)")
    ap.add_argument("--identity", action="store_true", help="unpack and repack with no edits")
    ap.add_argument("--marker", action="store_true", help="build Phase 5 [id] marker image")
    ap.add_argument("--partial", action="store_true", help="the translation so far, markers for the rest")
    ap.add_argument("--qa", action="append", default=[], metavar="ID=TEXT", help="override single entry text")
    ap.add_argument("--keep-work", type=Path, default=None, help="keep unpacked tree/layout here for debugging")
    args = ap.parse_args(argv)

    qa: dict[str, str] = {}
    for item in args.qa:
        k, sep, v = item.partition("=")
        if not sep:
            sys.exit(f"bad --qa {item!r}, expected ID=TEXT")
        qa[k] = v
    if args.partial:
        import insert  # noqa: E402

        args.marker = True
        qa = {e["id"]: e["en"] for _, es in insert.load_all_scripts() for e in es if e.get("en")} | qa

    patch_fn = None
    if not args.identity:
        import export_boxes  # noqa: E402
        import gfx  # noqa: E402
        import insert as text_insert  # noqa: E402

        out_resolved = Path(args.out).resolve()
        writes_path = out_resolved / "writes.txt"
        slots_path = out_resolved / "slots.txt"
        strings_path = out_resolved / "strings.tsv"
        text_path = out_resolved / "text.tsv"

        def _patch(tree_dir: Path) -> None:
            stats = text_insert.insert_tree(
                tree_dir,
                marker=args.marker,
                qa_overrides=qa,
                writes_path=writes_path,
                slots_path=slots_path,
                strings_path=strings_path,
            )
            export_boxes.export_tsv(text_path, marker=args.marker)
            print(
                f"inserted {stats['entries']} entries "
                f"(rdata {stats['rdata_used']:,}/{stats['rdata_total']:,} B, "
                f"digraphs {stats['digraphs']} [{stats['digraph_slots_used']}/{stats['digraph_slots_total']} 6px slots])"
            )
            print(f"redrew {len(gfx.patch_tree(tree_dir))} graphics files")

        patch_fn = _patch

    out_bin, out_cue = build(
        lang=args.lang,
        out_dir=args.out,
        identity=args.identity,
        patch_tree=patch_fn,
        keep_work=args.keep_work,
    )
    with out_bin.open("rb") as f:
        sha1 = hashlib.file_digest(f, "sha1").hexdigest()
    print(f"built {out_bin.relative_to(ROOT).as_posix() if out_bin.is_relative_to(ROOT) else out_bin} "
          f"({out_bin.stat().st_size:,} B, sha1 {sha1})")
    print(f"wrote {out_cue.relative_to(ROOT).as_posix() if out_cue.is_relative_to(ROOT) else out_cue}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
