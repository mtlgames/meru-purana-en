"""Insert translated (or marker) text, VWF engine hooks, and patched MAIN/FONT.TIM into unpacked disc tree.

    python -X utf8 tools/insert.py --tree work/disc/tree [--marker] [--qa ID=TEXT ...]

Logs every byte written to SLPS_003.59 into writes_path (for tools/romdiff.py) and every written
pointer slot into slots_path (for jp_left.py --slots).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import dte  # noqa: E402
import fonts  # noqa: E402
import wrap  # noqa: E402
from tbl import Table  # noqa: E402

RAM_BASE = 0x80010000
HDR_SIZE = 0x800
VWF_RESERVE_START = 0x80061400  # Tail of .rdata reserved for VWF font data (1,632 B)
SCRIPT_DIR = ROOT / "script"
ASM_PATH = ROOT / "asm" / "engine.asm"

# ASCII -> fullwidth Shift-JIS for PS1 BIOS Memory Card Manager titles (3 entries)
_FW_SPECIAL: dict[str, bytes] = {
    " ": b"\x81\x40",
    "!": b"\x81\x49",
    "?": b"\x81\x48",
    ":": b"\x81\x46",
    ".": b"\x81\x44",
    ",": b"\x81\x43",
    "-": b"\x81\x7C",
    "/": b"\x81\x5E",
    "(": b"\x81\x69",
    ")": b"\x81\x6A",
    "[": b"\x81\x6D",
    "]": b"\x81\x6E",
    "'": b"\x81\x66",
    "&": b"\x81\x95",
    "+": b"\x81\x7B",
    "_": b"\x81\x51",
}


# Original 4-byte instructions at every fixed ASM hook site (verified on SLPS_003.59).
# Asserted before armips runs so a wrong disc revision fails at build time rather than in game.
ASM_HOOK_ORIG: dict[int, bytes] = {
    0x800A16D4: bytes.fromhex("30ffbd27"),
    0x800A18A4: bytes.fromhex("e8ffbd27"),
    0x800A1D1C: bytes.fromhex("21580000"),
    0x800C75D8: bytes.fromhex("00006290"),
    0x800C76AC: bytes.fromhex("03004014"),
    0x800C772C: bytes.fromhex("03004014"),
    0x800F4240: bytes.fromhex("00006290"),
    0x800F4288: bytes.fromhex("03004014"),
    0x80097A70: bytes.fromhex("60000234"),
    0x800A05C4: bytes.fromhex("60000234"),
    0x800D7840: bytes.fromhex("60000234"),
    0x800D71EC: bytes.fromhex("2000e225"),
    0x8009C87C: bytes.fromhex("40002226"),
    0x8009C8A0: bytes.fromhex("41002226"),
    0x800D95C8: bytes.fromhex("70001334"),
    0x800D964C: bytes.fromhex("72000234"),
    0x800FE61C: bytes.fromhex("2400a2a0"),
    0x800FE624: bytes.fromhex("247d4294"),
    0x800FE688: bytes.fromhex("2c0069a0"),
    0x800FE69C: bytes.fromhex("2d0062a0"),
    0x800FE6A0: bytes.fromhex("2c0068a0"),
    0x800FE6A4: bytes.fromhex("2d0067a0"),
}


def ram_to_off(addr: int) -> int:
    return addr - RAM_BASE + HDR_SIZE


def find_armips() -> Path:
    base = ROOT / "tools" / "armips"
    names = ("armips.exe", "armips") if os.name == "nt" else ("armips", "armips.exe")
    if base.is_dir():
        for cand in sorted(base.rglob("*")):
            if cand.is_file() and cand.name.lower() in names:
                return cand
    found = shutil.which("armips")
    if found:
        return Path(found)
    sys.exit("missing armips: run `python -X utf8 tools/run_skill.py fetch_emu.py armips`")


def encode_fw_sjis(text: str, max_bytes: int) -> bytes:
    """Encode ASCII string as fullwidth Shift-JIS (for PS1 BIOS memory card titles)."""
    out = bytearray()
    for ch in text:
        if "0" <= ch <= "9":
            out.extend((0x82, 0x4F + ord(ch) - ord("0")))
        elif "A" <= ch <= "Z":
            out.extend((0x82, 0x60 + ord(ch) - ord("A")))
        elif "a" <= ch <= "z":
            out.extend((0x82, 0x81 + ord(ch) - ord("a")))
        elif ch in _FW_SPECIAL:
            out.extend(_FW_SPECIAL[ch])
        else:
            out.extend(b"\x81\x40")
    if len(out) > max_bytes:
        out = out[: (max_bytes // 2) * 2]
    while len(out) < max_bytes:
        out.extend(b"\x81\x40")
    return bytes(out[:max_bytes])


def _encode_memcard_title(text: str, eid: str, max_bytes: int) -> bytes:
    """Format a 64-byte (32 fullwidth-char) PS1 BIOS memory card title around patched 0x800FE5E0 writes.

    Patched 0x800FE5E0 writes into each 65-byte template at runtime:
      - No Scenario (mc_80134b94): bytes 0x30..0x3F (chars 24..31): 8 fullwidth Grama letters or spaces
      - Normal & Extra (mc_80134bd5/c16): bytes 0x3E..0x3F (char 31): fullwidth chapter digit '1'..'6'
    """
    if eid == "mc_80134b94":
        if len(text) > 23:
            raise ValueError(f"{eid}: memcard_title {len(text)} chars > 23: {text!r}")
        padded = text.ljust(24) + " " * 8
    else:
        if not text.endswith(" Ch.") or len(text) > 31:
            raise ValueError(f"{eid}: expected '... Ch.' (<=31 chars), got {text!r}")
        base = text[:-4]
        if len(base) > 27:
            raise ValueError(f"{eid}: memcard_title prefix {len(base)} chars > 27: {text!r}")
        padded = base.ljust(27) + " Ch. "
    assert len(padded) == 32
    return encode_fw_sjis(padded, max_bytes)


def encode_ascii(text: str) -> bytes:
    """Encode printable ASCII + newline as 1-byte English."""
    text = text.replace("\\n", "\n")
    out = bytearray()
    for ch in text:
        code = ord(ch)
        if ch == "\n":
            out.append(0x0A)
        elif 0x20 <= code <= 0x7E:
            out.append(code)
        else:
            raise ValueError(f"unencodable char {ch!r} (U+{code:04X}) in {text!r}")
    return bytes(out)


def load_all_scripts(script_dir: Path = SCRIPT_DIR) -> list[tuple[str, list[dict]]]:
    files = sorted(script_dir.glob("*.json"))
    if not files:
        sys.exit(f"no script/*.json files in {script_dir}")
    return [(p.name, json.loads(p.read_text(encoding="utf-8"))) for p in files]


# ---------------------------------------------------------------------------
# Marker text generation (Phase 5 engine spike & box width measurement)
# ---------------------------------------------------------------------------
_SAMPLE_WORDS = "The quick brown fox jumps over the lazy dog. 0123456789!"


def _wrap_vwf_lines(text: str, max_px: int, max_rows: int) -> str:
    """Greedy-wrap marker text into <= max_rows lines of <= max_px pixels."""
    words = text.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        if fonts.vwf_line_px(cand) <= max_px:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_rows:
                    return "\n".join(lines)
            # If single word exceeds max_px, hard-trim it
            while w and fonts.vwf_line_px(w) > max_px:
                w = w[:-1]
            cur = w
    if cur and len(lines) < max_rows:
        lines.append(cur)
    return "\n".join(lines[:max_rows])


def _fit_ascii_bytes(text: str, max_bytes: int) -> str:
    """Trim multi-line text so its encoded UTF-8/ASCII length fits in max_bytes."""
    while len(text.encode("ascii")) > max_bytes:
        text = text[:-1]
    return text.rstrip()


def make_marker_text(entry: dict, c_index: int = 0) -> str:
    """Generate a deterministic, width-calibrated marker string showing the entry's ID."""
    eid = entry["id"]
    sys_ = entry["system"]
    kind = entry["kind"]
    box = entry["box"]

    if sys_ == "A":
        if kind == "fixed" and box == "memcard_title":
            return f"MERU PURANA {eid[-4:].upper()}"[:32]
        if kind == "lib_tpl":
            if entry.get("prefix_u16", 0) == 0:
                return f"[{eid}] Book color legend\nRed/Blue/Gold events."
            return "{no}{c1}\nmeets {c2} [" + eid[-4:] + "]"
        if box == "save_slot_tpl":
            if eid == "desc_80134915":
                return f"[{eid}] No save data here."
            tag = {"desc_80134804": "NoScen", "desc_8013485f": "Normal", "desc_801348ba": "Ura"}[eid]
            return f"M:{tag}"  # handled specially in save_slot_tpl builder
        if box == "banner_6x2":
            return "    Grama\nFell!"  # 4 leading spaces (16px) clear Grama emblem; <= 96px x 2 rows
        if kind == "serif":
            hdr = bytes.fromhex(entry["hdr"])
            slots = [i for i, b in enumerate(hdr) if b != 0xFF]
            short_id = eid.replace("serif_", "s").replace("adv_", "a")
            if not slots:
                s = _wrap_vwf_lines(f"[{short_id}] The quick brown fox jumps over the lazy dog.", 240, 3)
                return _fit_ascii_bytes(s, 89)
            ph = "\n& ".join(f"{{name{i}}}" for i in slots)
            # Reserve 16B per name + 1B alignment pad each
            budget = 89 - len(slots) * 17
            prefix = f"[{short_id}] "
            body = f"{prefix}{ph}\nready!" if len(slots) <= 2 else f"{prefix}\n{ph}"
            if len(body) - sum(len(f"{{name{i}}}") for i in slots) > budget:
                body = f"[{short_id[-4:]}]\n{ph}"
            return body
        if kind == "cutscene_clut":
            s = _wrap_vwf_lines(f"[{eid}] The quick brown fox jumps over the lazy dog.", 240, 3)
            return _fit_ascii_bytes(s, 89)
        if kind in ("direct", "fixed"):
            s = _wrap_vwf_lines(f"[{eid}] The quick brown fox jumps over the lazy dog.", 240, 3)
            return _fit_ascii_bytes(s, entry["raw_len"])
        # Pointer-table dialogue (5,270 slots): compact enough to fit comfortably in 308 KB .rdata
        max_px = 240
        s = _wrap_vwf_lines(f"[{eid}] Quick brown fox jumps over the lazy dog.", max_px, 3)
        return s

    if sys_ == "B":
        raw_len = entry["raw_len"]
        if box.endswith("_ovl"):
            # Overlay twins exist only for drop-shadow on unshaded JP punctuation/ASCII; keep blank in EN
            return " " * raw_len
        if kind == "char_name":
            idx = entry["char_id"]
            return f"C{idx:03d} NameTest"[:raw_len]
        if kind == "item_name":
            idx = entry["item_id"]
            return f"I{idx:02d} ItemTest"[:raw_len]
        if box == "battle_combo_28b":
            return f"COMBO {eid[-4:].upper()}"[:21]
        if box == "battle_combo_42b":
            return f"BONUS {eid[-4:].upper()}  PTS"[:21]
        # Menus, headers, modes, ctrl, scen
        short = eid.split("_")[-1][-4:].upper()
        tag = f"{box[:3].upper()}{short}"
        if len(tag) < raw_len:
            tag = (tag + " " + "ABCDEFGHIJKLMNOP")[:raw_len]
        return tag[:raw_len]

    if sys_ == "C":
        # Compact System C markers using a tiny character set (C, 0-9, M, -, space)
        # so all 170 markers stay well under 274 unique digraphs!
        chars = entry["chars"]
        cap = chars * 2
        if box.endswith("_ovl"):
            return " " * cap
        if kind == "uv8_len":
            idx = entry["item_id"]
            return f"I{idx:02d} ITEM"[:cap]
        # Preserve leading cursor-indent space where original JP starts with fullwidth '　' (e.g. uv_players_3 1P..4P)
        jp = entry["jp"]
        if box == "uv_players_3" and jp.startswith("　"):
            return f"  {c_index % 10}P"[:cap]
        if "　" in jp and box in ("uv_trade_cattle", "uv_cattle_line_7", "uv_result_8", "uv_eventlog_8"):
            # Keep exact blank cells where original had fullwidth spaces
            cells_out = []
            tag = f"C{c_index:03d}"
            ti = 0
            for ch in jp:
                if ch == "　":
                    cells_out.append("  ")
                else:
                    if ti < len(tag):
                        cells_out.append(tag[ti : ti + 2].ljust(2))
                        ti += 2
                    else:
                        cells_out.append("MM")
            return "".join(cells_out)[:cap]
        base = f"C{c_index:03d}"
        if cap >= 6:
            base = f"{base} " + "M" * (cap - len(base) - 1)
        return base[:cap]

    raise ValueError(f"unknown system {sys_!r} for {eid}")


# ---------------------------------------------------------------------------
# Write logger (every byte written to SLPS_003.59 goes through put())
# ---------------------------------------------------------------------------
class WriteLog:
    def __init__(self, orig: bytes, buf: bytearray) -> None:
        self.orig = orig
        self.buf = buf
        self.entries: list[tuple[int, bytes, bytes, str]] = []

    def put(self, off: int, data: bytes, writer: str) -> None:
        if not data:
            return
        end = off + len(data)
        assert 0 <= off and end <= len(self.buf), f"{writer}: out of bounds 0x{off:X}..0x{end:X}"
        orig_slice = self.orig[off:end]
        self.buf[off:end] = data
        self.entries.append((off, orig_slice, data, writer))

    def put_ram(self, ram_addr: int, data: bytes, writer: str) -> None:
        self.put(ram_to_off(ram_addr), data, writer)

    def write_file(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            f"{off:X} {o.hex()} {n.hex()} {w}"
            for off, o, n, w in self.entries
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _build_rdata_free_intervals(orig_exe: bytes, ptr_entries: list[dict]) -> list[tuple[int, int]]:
    """Compute exact merged [ram_lo, ram_hi) intervals from original extracted .rdata ptr strings.

    Strictly stays below VWF_RESERVE_START (0x80061400) and merges across <=3 bytes ONLY when
    the gap bytes are all 0x00 alignment padding.
    """
    raw_spans: list[tuple[int, int]] = []
    seen: set[int] = set()
    for e in ptr_entries:
        a = int(e["addr"], 16)
        if a in seen or a >= VWF_RESERVE_START:
            continue
        seen.add(a)
        end = a + e["raw_len"] + 1  # include NUL terminator
        if end > VWF_RESERVE_START:
            continue  # never touch VWF font reserve
        raw_spans.append((a, end))
    raw_spans.sort()
    merged: list[tuple[int, int]] = []
    for lo, hi in raw_spans:
        if not merged:
            merged.append((lo, hi))
            continue
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        elif lo - prev_hi <= 3 and all(b == 0 for b in orig_exe[ram_to_off(prev_hi) : ram_to_off(lo)]):
            merged[-1] = (prev_lo, hi)
        else:
            merged.append((lo, hi))
    return merged


def _encode_slotted(e: dict, text: str) -> tuple[bytes, dict[str, int]]:
    """Encode a pointer-table string whose {name}/{item} the game overwrites with 16 bytes; 0x1F pads are invisible.

    wrap.FIXED_SLOTS lines get their names at the offsets hardcoded in the game; others at the next even offset,
    returned as {placeholder: offset}."""
    fixed = wrap.FIXED_SLOTS.get(e["id"], {})
    body, at = bytearray(), {}
    for tok in re.split(r"(\{[a-z0-9]+\})", text):
        if not wrap.PLACE.fullmatch(tok):
            body.extend(encode_ascii(tok))
            continue
        name = tok[1:-1]
        want = fixed.get(name, len(body) + (len(body) & 1))
        if want < len(body) or name not in wrap.slots(e):
            raise ValueError(f"{e['id']}: {tok} can't sit at offset {want} in {text!r}")
        body.extend(b"\x1f" * (want - len(body)))
        at[name] = want
        body.extend(b"\x1f" * 16)
    if set(at) != set(wrap.slots(e)):
        raise ValueError(f"{e['id']}: needs {sorted(wrap.slots(e))}, has {sorted(at)}: {text!r}")
    return bytes(body), at


def _encode_serif_record(text: str, orig_hdr: bytes, eid: str) -> tuple[bytes, bytes]:
    """Encode a 94-byte SERIF record body (90 B) + updated 3-byte hdr.

    Supports {name0}, {name1}, {name2} placeholders aligned to even byte offsets using 0x1F pad.
    """
    text = text.replace("\\n", "\n")
    tokens = re.split(r"(\{name[0-2]\})", text)
    new_hdr = bytearray(b"\xff\xff\xff")
    body = bytearray()
    for tok in tokens:
        if not tok:
            continue
        m = re.fullmatch(r"\{name([0-2])\}", tok)
        if m:
            slot = int(m.group(1))
            if len(body) & 1:
                body.append(0x1F)  # align dynamic name offset to even byte (hdr[slot]*2)
            pos = len(body)
            if pos // 2 > 44 or pos + 16 > 90:
                raise ValueError(f"{eid}: {{name{slot}}} at offset {pos} overflows 90-byte SERIF body")
            new_hdr[slot] = pos // 2
            body.extend(b"\x1f" * 16)  # 16-byte slot overwritten at runtime by char name copy
        else:
            body.extend(encode_ascii(tok))
    if len(body) > 90:
        raise ValueError(f"{eid}: SERIF body {len(body)} B > 90 B: {text!r}")
    body.extend(b"\x00" * (90 - len(body)))
    return bytes(new_hdr), bytes(body)


def _encode_lib_tpl(text: str, eid: str, orig_prefix: int) -> tuple[int, bytes]:
    """Encode an Event Library condition template (u16 prefix + 90-byte body).

    Runtime 0x800F8908 writes:
      - bytes 4..9   : 3 fullwidth SJIS digits (event number)
      - bytes 12..27 : 16-byte Character 1 name
      - bytes prefix..prefix+15 : 16-byte Character 2 name
    """
    if orig_prefix == 0:
        raw = encode_ascii(text)
        if len(raw) > 90:
            raise ValueError(f"{eid}: lib legend {len(raw)} B > 90 B")
        return 0, raw + b"\x00" * (90 - len(raw))

    text = text.replace("\\n", "\n")
    # Expect {no}, {c1}, {c2}; place fixed header "No.       : " (12 B) + 16 B c1 = 28 B
    if "{c1}" in text and "{c2}" in text:
        after_c1 = text.split("{c1}", 1)[1]
        mid, tail = after_c1.split("{c2}", 1)
    else:
        mid, tail = "\nmeets ", "."

    body = bytearray()
    body.extend(b"No. ")          # 0..3
    body.extend(b"\x1f\x1f\x1f\x1f  ")  # 4..9 (runtime writes 1-3 SJIS digits right-aligned; 0x1F hides unused leading digits)
    body.extend(b": ")            # 10..11
    body.extend(b"\x1f" * 16)  # 12..27 (runtime 16B char 1 name)
    body.extend(encode_ascii(mid))
    c2_off = len(body)
    body.extend(b"\x1f" * 16)  # c2_off..c2_off+15 (runtime 16B char 2 name)
    body.extend(encode_ascii(tail))
    if len(body) > 90:
        raise ValueError(f"{eid}: lib_tpl body {len(body)} B > 90 B")
    body.extend(b"\x00" * (90 - len(body)))
    return c2_off, bytes(body)


def _encode_save_slot_tpl(text: str, eid: str) -> bytes:
    """Encode save-slot info template (90 B) preserving runtime SJIS offsets (18, 44, 74)."""
    if eid == "desc_80134915":  # Empty slot message (no runtime writes)
        raw = encode_ascii(text)
        if len(raw) > 90:
            raise ValueError(f"{eid}: save empty msg {len(raw)} B > 90 B")
        return raw + b"\x00" * (90 - len(raw))

    # Runtime 0x800F8C94 writes:
    #   offset 18..19 (0x12..0x13): scenario digit (Normal/Ura only)
    #   offset 44..45 (0x2C..0x2D): player count digit
    #   offset 74..89 (0x4A..0x59): 8 Grama letters (A..H or space)
    lines = text.replace("\\n", "\n").split("\n")
    l1 = encode_ascii(lines[0]) if len(lines) > 0 else b"Scenario "
    l2 = encode_ascii(lines[1]) if len(lines) > 1 else b"Players: "
    l3 = encode_ascii(lines[2]) if len(lines) > 2 else b"Gramas: "
    if l3.endswith(b":"):
        l3 = l3 + b" "  # keep space before runtime Grama letters at offset 74
    if len(l1) > 18 or len(l2) > 23 or len(l3) > 27:
        raise ValueError(f"{eid}: save_slot_tpl line too long ({len(l1)}, {len(l2)}, {len(l3)})")
    body = bytearray()
    body.extend(l1.ljust(18, b"\x1f"))  # 0..17
    body.extend(b"  ")                  # 18..19 (runtime scen #)
    body.append(0x0A)                   # 20 ('\n')
    body.extend(l2.ljust(23, b"\x1f"))  # 21..43
    body.extend(b"  ")                  # 44..45 (runtime player count)
    body.append(0x0A)                   # 46 ('\n')
    body.extend(l3.ljust(27, b"\x1f"))  # 47..73
    body.extend(b" " * 16)              # 74..89 (runtime 8 Gramas)
    assert len(body) == 90
    return bytes(body)


def insert_tree(
    tree_dir: Path,
    *,
    marker: bool = False,
    qa_overrides: dict[str, str] | None = None,
    script_dir: Path = SCRIPT_DIR,
    writes_path: Path | None = None,
    slots_path: Path | None = None,
    strings_path: Path | None = None,
) -> dict[str, int]:
    """Patch SLPS_003.59, SERIF/SERIF0..6.MDF, and MAIN/FONT.TIM inside tree_dir.

    Returns summary counts dict.
    """
    qa = qa_overrides or {}
    exe_path = tree_dir / "SLPS_003.59"
    font_path = tree_dir / "MAIN" / "FONT.TIM"
    orig_exe = exe_path.read_bytes()
    exe_buf = bytearray(orig_exe)
    wlog = WriteLog(orig_exe, exe_buf)

    all_banks = load_all_scripts(script_dir)
    all_entries: list[dict] = [e for _, entries in all_banks for e in entries]

    # Resolve target text per entry
    resolved: dict[str, str] = {}
    written_ids: set[str] = set()
    c_counter = 0
    for e in all_entries:
        if e.get("status") == "data":
            continue
        eid = e["id"]
        if e["system"] == "C":
            c_counter += 1
        if eid in qa:
            resolved[eid] = wrap.lay(e, qa[eid])
        elif marker:
            resolved[eid] = make_marker_text(e, c_counter)
        else:
            en = e.get("en", "")
            if e["box"].endswith("_ovl"):  # drop-shadow twins of unshaded JP punctuation: blank in English
                resolved[eid] = " "
            elif en or not e["jp"]:
                resolved[eid] = wrap.lay(e, en)
            else:
                raise ValueError(
                    f"entry {eid} has empty 'en' (run with --marker for marker build)"
                )

    # ------------------------------------------------------------------
    # 1. System A pointer-table strings -> packed into reclaimed .rdata
    # ------------------------------------------------------------------
    ptr_entries = [e for e in all_entries if e["system"] == "A" and e["kind"] == "ptr" and e.get("status") != "data"]
    free_intervals = _build_rdata_free_intervals(orig_exe, ptr_entries)
    total_pool = sum(hi - lo for lo, hi in free_intervals)

    # Pack deduplicated encoded English strings into the merged .rdata intervals
    # Build each interval's full replacement buffer so WriteLog logs 1 clean write per interval
    interval_bufs: list[tuple[int, int, bytearray]] = [
        (lo, hi, bytearray(hi - lo)) for lo, hi in free_intervals
    ]
    interval_cursors: list[int] = [0] * len(interval_bufs)
    dedup_addr: dict[bytes, int] = {}
    slot_lines: list[str] = []
    string_rows: list[tuple[str, int]] = []

    def alloc_string(blob: bytes) -> int:
        if blob in dedup_addr:
            return dedup_addr[blob]
        need = len(blob)
        for idx, (lo, hi, buf) in enumerate(interval_bufs):
            cur = interval_cursors[idx]
            if cur + need <= len(buf):
                buf[cur : cur + need] = blob
                interval_cursors[idx] = cur + need
                addr = lo + cur
                dedup_addr[blob] = addr
                return addr
        used = sum(interval_cursors)
        raise MemoryError(
            f".rdata string pool full ({used:,}/{total_pool:,} B used; failed to allocate {need} B)"
        )

    for e in ptr_entries:
        eid = e["id"]
        orig_addr = int(e["addr"], 16)
        slot_addr = int(e["slot"], 16)
        slot_off = ram_to_off(slot_addr)
        got_orig = struct.unpack_from("<I", orig_exe, slot_off)[0]
        if got_orig != orig_addr:
            raise AssertionError(
                f"{eid}: slot 0x{slot_addr:08X} holds 0x{got_orig:08X}, expected 0x{orig_addr:08X}"
            )
        if wrap.slots(e) and (eid in qa or not marker):
            body, at = _encode_slotted(e, resolved[eid])
            if name := wrap.pair_slot(e):  # name's char offset, one halfword-aligned word before the pointer
                wlog.put_ram(slot_addr - 4, struct.pack("<H", at[name] // 2), f"nameat:{eid}")
        else:
            body = encode_ascii(resolved[eid])
        if not marker and (cap := wrap.max_bytes(e)) and len(body) > cap:
            raise ValueError(f"{eid}: {len(body)} B > {cap} B")
        if not wrap.slots(e):  # the game writes names into slotted strings at fixed offsets
            body = dte.encode([body])[0]
        blob = body + b"\x00"
        new_addr = alloc_string(blob)
        wlog.put_ram(slot_addr, struct.pack("<I", new_addr), f"ptr:{eid}")
        slot_lines.append(f"{slot_off:X} {ram_to_off(new_addr):X}")
        string_rows.append((eid, new_addr))
        written_ids.add(eid)

    # Commit all reclaimed .rdata intervals (vacated bytes stay cleanly zeroed!)
    for idx, (lo, hi, buf) in enumerate(interval_bufs):
        wlog.put_ram(lo, bytes(buf), f"rdata_pool_{idx}")

    # Zero vacated original pointer-string bytes outside the active allocator pools
    # (the straddling tail around VWF_RESERVE_START 0x80061400..0x80061BF1, plus the 14 short .data strings)
    covered = set()
    for lo, hi, _ in interval_bufs:
        covered.update(range(lo, hi))
    extra_vacated: list[tuple[int, int]] = []
    seen_vac: set[int] = set()
    for e in ptr_entries:
        a = int(e["addr"], 16)
        if a in seen_vac:
            continue
        seen_vac.add(a)
        end = a + e["raw_len"] + 1
        # Split around the font and two-letter table (0x80061400..0x80061B58, written by armips)
        for p in range(a, end):
            if p not in covered and not (VWF_RESERVE_START <= p < VWF_RESERVE_START + 0x660 + 248):
                if extra_vacated and p == extra_vacated[-1][1]:
                    extra_vacated[-1] = (extra_vacated[-1][0], p + 1)
                else:
                    extra_vacated.append((p, p + 1))
    # Sort and merge extra_vacated spans cleanly
    if extra_vacated:
        extra_vacated.sort()
        merged_vac: list[tuple[int, int]] = [extra_vacated[0]]
        for lo, hi in extra_vacated[1:]:
            if lo <= merged_vac[-1][1]:
                merged_vac[-1] = (merged_vac[-1][0], max(merged_vac[-1][1], hi))
            else:
                merged_vac.append((lo, hi))
        for idx, (lo, hi) in enumerate(merged_vac):
            wlog.put_ram(lo, b"\x00" * (hi - lo), f"vacated_zero_{idx}")

    pool_used = sum(interval_cursors)

    # ------------------------------------------------------------------
    # 2. System A direct, cutscene_clut, lib_tpl, fixed, memcard_title
    # ------------------------------------------------------------------
    for e in all_entries:
        if e.get("status") == "data" or e["system"] != "A" or e["kind"] in ("ptr", "serif"):
            continue
        eid = e["id"]
        kind = e["kind"]
        box = e["box"]
        addr = int(e["addr"], 16)
        raw_len = e["raw_len"]
        text = resolved[eid]

        if kind == "direct":
            blob = encode_ascii(text)
            if len(blob) > raw_len:
                raise ValueError(f"{eid}: direct string {len(blob)} B > {raw_len} B")
            padded = blob + b"\x00" * (raw_len + 1 - len(blob))
            wlog.put_ram(addr, padded, f"direct:{eid}")
            string_rows.append((eid, addr))
        elif kind == "cutscene_clut":
            rec_addr = int(e["rec_addr"], 16)
            assert orig_exe[ram_to_off(rec_addr)] == e["clut"]
            blob = encode_ascii(text)
            if len(blob) > 90:
                raise ValueError(f"{eid}: cutscene {len(blob)} B > 90 B")
            wlog.put_ram(rec_addr + 1, blob + b"\x00" * (91 - len(blob)), f"cut:{eid}")
            string_rows.append((eid, rec_addr + 1))
        elif kind == "lib_tpl":
            rec_addr = int(e["rec_addr"], 16)
            prefix, body = _encode_lib_tpl(text, eid, e["prefix_u16"])
            wlog.put_ram(rec_addr, struct.pack("<H", prefix) + body + b"\x00\x00", f"lib:{eid}")
            string_rows.append((eid, rec_addr + 2))
        elif kind == "fixed" and box == "memcard_title":
            fw = encode_fw_sjis(text, raw_len) if marker else _encode_memcard_title(text, eid, raw_len)
            wlog.put_ram(addr, fw, f"mc:{eid}")
            string_rows.append((eid, addr))
        elif kind == "fixed" and box == "save_slot_tpl":
            body = _encode_save_slot_tpl(text, eid)
            wlog.put_ram(addr, body + b"\x00", f"save:{eid}")
            string_rows.append((eid, addr))
        elif kind == "fixed":
            blob = encode_ascii(text)
            if len(blob) > raw_len:
                raise ValueError(f"{eid}: fixed string {len(blob)} B > {raw_len} B")
            wlog.put_ram(addr, blob + b"\x00" * (raw_len + 1 - len(blob)), f"fixed:{eid}")
            string_rows.append((eid, addr))
        else:
            raise ValueError(f"unhandled System A kind {kind!r} on {eid}")
        written_ids.add(eid)

    # ------------------------------------------------------------------
    # 3. System A SERIF (SERIF0..6.MDF + RAM 0x8011FD64 + 8 advice recs)
    # ------------------------------------------------------------------
    serif_files: dict[str, bytearray] = {
        f"SERIF{i}": bytearray((tree_dir / "SERIF" / f"SERIF{i}.MDF").read_bytes())
        for i in range(7)
    }
    ram_serif = bytearray(orig_exe[ram_to_off(0x8011FD64) : ram_to_off(0x8011FD64) + 144 * 94])

    for e in all_entries:
        if e.get("status") == "data" or e["system"] != "A" or e["kind"] != "serif":
            continue
        eid = e["id"]
        orig_hdr = bytes.fromhex(e["hdr"])
        new_hdr, body = _encode_serif_record(resolved[eid], orig_hdr, eid)
        rec_bytes = new_hdr + body + b"\x00"
        assert len(rec_bytes) == 94

        if "slots" in e:
            serif_addr = None
            for slot_tag in e["slots"]:
                src, idx_s = slot_tag.split(":")
                idx = int(idx_s)
                if src == "RAM_8011FD64":
                    ram_serif[idx * 94 : (idx + 1) * 94] = rec_bytes
                    serif_addr = 0x8011FD64 + idx * 94 + 3
                else:
                    serif_files[src][idx * 94 : (idx + 1) * 94] = rec_bytes
                    if serif_addr is None:
                        file_idx = int(src[5:])
                        serif_addr = 0x90000000 | (file_idx << 16) | (idx * 94 + 3)
            assert serif_addr is not None
            string_rows.append((eid, serif_addr))
        else:
            rec_addr = int(e["rec_addr"], 16)
            wlog.put_ram(rec_addr, rec_bytes, f"adv:{eid}")
            string_rows.append((eid, rec_addr + 3))
        written_ids.add(eid)

    wlog.put_ram(0x8011FD64, bytes(ram_serif), "serif_ram_8011fd64")
    for sname, sbuf in serif_files.items():
        (tree_dir / "SERIF" / f"{sname}.MDF").write_bytes(sbuf)

    # ------------------------------------------------------------------
    # 4. System B (10_names_menus_sjis.json)
    # ------------------------------------------------------------------
    for e in all_entries:
        if e.get("status") == "data" or e["system"] != "B":
            continue
        eid = e["id"]
        kind = e["kind"]
        addr = int(e["addr"], 16)
        raw_len = e["raw_len"]
        blob = encode_ascii(resolved[eid])
        if len(blob) > raw_len:
            raise ValueError(f"{eid}: System B {len(blob)} B > {raw_len} B: {resolved[eid]!r}")
        nonsp = sum(1 for b in blob if b not in (0x20, 0x0A))
        if nonsp > 21:
            raise ValueError(f"{eid}: System B {nonsp} non-space chars > 21 SPRT cap: {resolved[eid]!r}")
        if kind in ("char_name", "item_name"):
            # Pad with 0x1F invisible pad so 16-byte SERIF/EventLibrary copies never NUL-terminate!
            # Never touch byte +16 (NUL) or +17..+25 (stats/flags)!
            padded = blob + b"\x1f" * (raw_len - len(blob))
            wlog.put_ram(addr, padded, f"sysb:{eid}")
        else:
            padded = blob + b"\x00" * (raw_len - len(blob))
            wlog.put_ram(addr, padded, f"sysb:{eid}")
        string_rows.append((eid, addr))
        written_ids.add(eid)

    # ------------------------------------------------------------------
    # 5. System C (11_ui_uv_labels.json) -> dynamic digraphs in MAIN/FONT.TIM
    # ------------------------------------------------------------------
    sys_c_entries = [e for e in all_entries if e["system"] == "C" and e.get("status") != "data"]
    all_digraphs: list[str] = []
    sys_c_pairs: dict[str, tuple[list[str], int]] = {}
    for e in sys_c_entries:
        eid = e["id"]
        chars = e["chars"]
        cap = chars * 2
        text = resolved[eid]
        # Validate printable ASCII only
        encode_ascii(text)
        if len(text) > cap:
            raise ValueError(f"{eid}: System C {len(text)} chars > {cap} ({chars} cells): {text!r}")
        padded_s = text.ljust(cap)
        pairs = [padded_s[i : i + 2] for i in range(0, cap, 2)]
        disp_cells = max(1, (len(text.rstrip()) + 1) // 2) if text.rstrip() else 1
        disp_cells = min(chars, disp_cells)
        sys_c_pairs[eid] = (pairs, disp_cells)
        all_digraphs.extend(pairs)

    orig_font = font_path.read_bytes()
    patched_font, dg_map = fonts.patch_font_tim(orig_font, all_digraphs)
    _, dg_glyphs, dg_free = fonts.pack_digraphs([d for d in dict.fromkeys(all_digraphs) if d != "  "])
    font_path.write_bytes(patched_font)

    for e in sys_c_entries:
        eid = e["id"]
        kind = e["kind"]
        addr = int(e["addr"], 16)
        pairs, disp_cells = sys_c_pairs[eid]
        if kind in ("uv8", "uv8_len"):
            raw = bytearray()
            for dg in pairs:
                u, v = dg_map[dg]
                raw.extend((u, v))
            if kind == "uv8_len":
                rec_addr = int(e["rec_addr"], 16)
                wlog.put_ram(rec_addr, bytes([disp_cells]) + bytes(raw), f"uv8l:{eid}")
            else:
                wlog.put_ram(addr, bytes(raw), f"uv8:{eid}")
        elif kind == "uv16":
            raw = bytearray()
            for dg in pairs:
                u, v = dg_map[dg]
                raw.extend(struct.pack("<HH", u, v))
            wlog.put_ram(addr, bytes(raw), f"uv16:{eid}")
        elif kind == "uv16_len":
            raw = bytearray()
            for dg in pairs:
                u, v = dg_map[dg]
                raw.extend(struct.pack("<HH", u, v))
            rec_addr = int(e["rec_addr"], 16)
            wlog.put_ram(rec_addr, struct.pack("<H", disp_cells) + bytes(raw), f"uv16l:{eid}")
            # Also blank the matching sparse '？'/'！' drop-shadow twin at 0x8011DA24 (+0x224)
            ovl_addr = rec_addr + 0x224
            wlog.put_ram(ovl_addr, struct.pack("<H", disp_cells) + b"\x00" * 40, f"uv16l_ovl:{eid}")
        else:
            raise ValueError(f"unhandled System C kind {kind!r} on {eid}")
        string_rows.append((eid, addr))
        written_ids.add(eid)

    if written_ids != set(resolved):
        missing = sorted(set(resolved) - written_ids)
        raise AssertionError(f"insert skipped {len(missing)} entries: {missing[:10]}")

    # Assert original instruction bytes at every fixed ASM hook site before assembling
    for hook_ram, want_orig in ASM_HOOK_ORIG.items():
        got_orig = orig_exe[ram_to_off(hook_ram) : ram_to_off(hook_ram) + len(want_orig)]
        if got_orig != want_orig:
            raise AssertionError(
                f"hook site 0x{hook_ram:08X} holds {got_orig.hex()}, expected {want_orig.hex()} (wrong revision?)"
            )

    # Write intermediate EXE before assembling ASM hooks
    exe_path.write_bytes(exe_buf)

    # ------------------------------------------------------------------
    # 6. Assemble asm/engine.asm with armips -erroronwarning & log ASM diff
    # ------------------------------------------------------------------
    pre_asm = bytes(exe_buf)
    armips = find_armips()
    with tempfile.TemporaryDirectory(prefix="armips_", dir=ROOT / "work") as tmp:
        vwf_bin = Path(tmp) / "vwf_font.bin"
        vwf_bin.write_bytes(fonts.build_vwf_bin() + dte.table())
        cmd = [
            str(armips),
            ASM_PATH.as_posix(),
            "-erroronwarning",
            "-strequ", "EXE_PATH", exe_path.as_posix(),
            "-strequ", "VWF_BIN", vwf_bin.as_posix(),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"armips failed (exit {r.returncode}):\n{r.stdout}\n{r.stderr}")

    post_asm = exe_path.read_bytes()
    # Record every contiguous span modified by armips in WriteLog
    i = 0
    n = len(post_asm)
    while i < n:
        if post_asm[i] != pre_asm[i]:
            j = i + 1
            while j < n and post_asm[j] != pre_asm[j]:
                j += 1
            wlog.entries.append((i, orig_exe[i:j], post_asm[i:j], f"asm:0x{RAM_BASE + i - HDR_SIZE:08X}"))
            i = j
        else:
            i += 1

    if writes_path is not None:
        wlog.write_file(writes_path)
    if slots_path is not None:
        slots_path.parent.mkdir(parents=True, exist_ok=True)
        slots_path.write_text("\n".join(slot_lines) + "\n", encoding="utf-8", newline="\n")
    if strings_path is not None:
        strings_path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# id\thex_addr"] + [f"{eid}\t{addr:08X}" for eid, addr in string_rows]
        strings_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    return {
        "entries": len(resolved),
        "ptr_slots": len(ptr_entries),
        "rdata_used": pool_used,
        "rdata_total": total_pool,
        "digraphs": len(dg_map) - 1,
        "digraph_max": len(fonts.FREE_DIGRAPH_CELLS),
        "digraph_slots_used": len(dg_glyphs),
        "digraph_slots_total": len(dg_glyphs) + dg_free,
        "digraph_slots_free": dg_free,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tree", type=Path, required=True, help="unpacked disc tree directory")
    ap.add_argument("--marker", action="store_true", help="generate [id] marker text for all entries")
    ap.add_argument("--qa", action="append", default=[], metavar="ID=TEXT", help="override single entry text")
    ap.add_argument("--writes", type=Path, default=None, help="write SLPS_003.59 write log here")
    ap.add_argument("--slots", type=Path, default=None, help="write SLPS_003.59 ptr slots here")
    args = ap.parse_args(argv)

    qa: dict[str, str] = {}
    for item in args.qa:
        k, sep, v = item.partition("=")
        if not sep:
            sys.exit(f"bad --qa {item!r}, expected ID=TEXT")
        qa[k] = v

    stats = insert_tree(
        args.tree,
        marker=args.marker,
        qa_overrides=qa,
        writes_path=args.writes,
        slots_path=args.slots,
    )
    print(
        f"inserted {stats['entries']} entries "
        f"(rdata {stats['rdata_used']:,}/{stats['rdata_total']:,} B, "
        f"digraphs {stats['digraphs']} [{stats['digraph_slots_used']}/{stats['digraph_slots_total']} 6px slots])"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
