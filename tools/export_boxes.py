"""Export all non-data script entries to TEXT.tsv for scripts/boxes.py and check System A VWF pixel widths.

    python -X utf8 tools/export_boxes.py [--out work/qa/boxes_text.tsv] [--marker] [--check-vwf]

Each output row: id<TAB>group<TAB>jp<TAB>en (newlines escaped as \\n).
System A groups use wrap=px in docs/boxes.tsv (checked in pixels here against measured budgets).
System B & C groups use wrap=none/stored in docs/boxes.tsv (checked in 6px half-width cells by boxes.py).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fonts  # noqa: E402
import insert as text_insert  # noqa: E402

SCRIPT_DIR = ROOT / "script"
DEFAULT_OUT = ROOT / "work" / "qa" / "boxes_text.tsv"

# Measured System A VWF budgets: (max_px_per_line, max_rows)
# Verified against cold-boot marker/torture screenshots in docs/boxes.tsv.
SYSA_LIMITS: dict[str, tuple[int, int]] = {
    "dialogue_15x3": (240, 3),
    "dialogue_16x3": (240, 3),
    "dialogue_cutscene": (240, 3),
    "chapter_card": (240, 3),
    "item_desc": (240, 3),
    "save_slot_tpl": (240, 3),
    "serif_15x3": (240, 3),
    "banner_6x2": (96, 2),
}


def _widest_name(banks: list[tuple[str, list[dict]]]) -> str:
    """The widest character or item name the game can write into a line."""
    names = [e.get("en", "") for _, es in banks for e in es if e["kind"] in ("char_name", "item_name")]
    return max(names, key=fonts.vwf_line_px)


def _expand_for_measure(text: str, name: str) -> str:
    return text_insert.wrap.PLACE.sub(name, text.replace("{no}", "No. 527: "))


def export_tsv(out_path: Path, *, marker: bool = False, script_dir: Path = SCRIPT_DIR) -> tuple[int, list[str]]:
    """Write TEXT.tsv and return (row_count, vwf_errors)."""
    banks = text_insert.load_all_scripts(script_dir)
    rows: list[str] = []
    vwf_errs: list[str] = []
    widest = _widest_name(banks)
    c_idx = 0

    for _, entries in banks:
        for e in entries:
            if e.get("status") == "data":
                continue
            eid = e["id"]
            group = e["box"]
            jp = e["jp"].replace("\t", " ").replace("\r", "").replace("\n", "\\n")
            if e["system"] == "C":
                c_idx += 1
            en_raw = text_insert.make_marker_text(e, c_idx) if marker else text_insert.wrap.lay(e, e.get("en", ""))
            en_esc = en_raw.replace("\t", " ").replace("\r", "").replace("\n", "\\n")
            rows.append(f"{eid}\t{group}\t{jp}\t{en_esc}")

            if e["system"] == "A" and group in SYSA_LIMITS and en_raw:
                max_px, max_rows = SYSA_LIMITS[group]
                expanded = _expand_for_measure(en_raw.replace("\\n", "\n"), widest)
                lines = expanded.split("\n")
                if len(lines) > max_rows:
                    vwf_errs.append(f"{eid} ({group}): {len(lines)} rows > {max_rows}")
                for li, line in enumerate(lines, 1):
                    px = fonts.vwf_line_px(line)
                    if px > max_px:
                        vwf_errs.append(f"{eid} ({group}) L{li}: {px}px > {max_px}px ({line!r})")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    return len(rows), vwf_errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--marker", action="store_true", help="measure generated marker text instead of script en")
    ap.add_argument("--check-vwf", action="store_true", help="fail on System A VWF pixel/row overflows")
    args = ap.parse_args(argv)

    count, errs = export_tsv(args.out, marker=args.marker)
    print(f"exported {count} entries to {args.out}")
    if args.check_vwf:
        for e in errs[:30]:
            print(f"VWF OVERFLOW: {e}")
        print(f"vwf check: {len(errs)} problems")
        if errs:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
