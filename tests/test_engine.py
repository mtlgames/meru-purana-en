"""Engine spike, marker insertion, and full English insertion tests (Phases 5 & 7).

Tests build into tmp_path from pristine rom/ (never reading stale build/ artifacts):
  1. armips -erroronwarning on all-00 and all-FF images touches ONLY declared hook/font ranges.
  2. No branch or jump in original SLPS_003.59 lands strictly inside any overwritten code span.
  3. No MIPS lui+addiu/ori/mem xref in .text points directly into any relocated pointer string.
  4. Marker insertion passes romdiff.py --writes, protected bytes/FONT.TIM, jp_left, and VWF lint.
  5. Full English insertion passes romdiff.py --writes, protected bytes/FONT.TIM, DTE-decoded ASCII
     slot validation, jp_left (SLPS_003.59 --orig --slots, all 7 SERIF*.MDF, all decoded text),
     wrap.NAME_PX coverage, VWF lint, and docs/polish.md ticked.
"""
from __future__ import annotations

import bisect
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as disc_build  # noqa: E402
import dte  # noqa: E402
import export_boxes  # noqa: E402
import extract as text_extract  # noqa: E402
import fonts  # noqa: E402
import gfx  # noqa: E402
import insert as text_insert  # noqa: E402
import romdiff  # noqa: E402
import wrap  # noqa: E402
from skill import SCRIPTS  # noqa: E402

RAM_BASE = 0x80010000
HDR_SIZE = 0x800
EXE_SIZE = 1_271_808

# Allowed RAM ranges [lo, hi) that asm/engine.asm is permitted to modify
ASM_ALLOWED_RAM: list[tuple[int, int]] = [
    (0x80061400, 0x80061B58),  # System A VWF font data (1,632 B) + two-letter table (248 B)
    (0x800A16D4, 0x800A16DC),  # System A trampoline
    (0x800A18A4, 0x800A1C98),  # System A VWF renderer (0x800A182C..0x800A18A3 untouched!)
    (0x800A1D1C, 0x800A208C),  # System B dual-mode renderer
    (0x800C75D8, 0x800C75E0),  # Main dialogue skip strlen/2
    (0x800C76AC, 0x800C76B0),  # Main dialogue portrait row width = 240px
    (0x800C772C, 0x800C7730),  # Main dialogue no-portrait row width = 240px
    (0x800F4240, 0x800F4248),  # Scenario dialogue skip strlen/2
    (0x800F4288, 0x800F428C),  # Scenario dialogue row width = 240px
    (0x80097A70, 0x80097A74),  # Disable hardcoded '？' drop-shadow (target prompt)
    (0x800A05C4, 0x800A05C8),  # Disable hardcoded '？' drop-shadow (search prompt)
    (0x800D7840, 0x800D7844),  # Disable hardcoded '？' drop-shadow (players prompt)
    (0x800D71EC, 0x800D71F0),  # Add 6px gap after Grama emblem on title_controller
    (0x8009C87C, 0x8009C880),  # Add 5px gap between "Herd" and livestock value (main)
    (0x8009C8A0, 0x8009C8A4),  # Add 5px gap between "Herd" and livestock value (shadow)
    (0x800D95C8, 0x800D95CC),  # Centre Game Over Grama banner & emblem ball (x=0x7E)
    (0x800D964C, 0x800D9650),  # Centre Game Over Grama emblem letter (x=0x80)
    (0x800FE61C, 0x800FE65C),  # Memcard title chapter digit at char 31 (Normal/Extra)
    (0x800FE688, 0x800FE68C),  # Memcard title Grama high byte at 0x30 (No Scenario)
    (0x800FE69C, 0x800FE6A0),  # Memcard title Grama low byte at 0x31 (No Scenario)
    (0x800FE6A0, 0x800FE6A8),  # Memcard title empty Grama space at 0x30..0x31 (No Scenario)
]


def _ram_to_off(addr: int) -> int:
    return addr - RAM_BASE + HDR_SIZE


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for lo, hi in sorted(spans):
        if lo >= hi:
            continue
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def _build_independent_allowed_exe_spans(orig_exe: bytes) -> list[tuple[int, int]]:
    """Independent allowed file-offset [lo, hi) spans for SLPS_003.59 (never derived from writes.txt).

    Covers ONLY declared ASM hooks/font, the 5,270 pointer slots (never speaker IDs), diplomacy
    slot-4 name offsets, original pointer-target strings, each fixed text table's text bytes
    (never char stats, item flags, or cutscene CLUTs), UV tables, and popup overlay twins.
    """
    ram_spans: list[tuple[int, int]] = list(ASM_ALLOWED_RAM)

    def u32(ram: int) -> int:
        return struct.unpack_from("<I", orig_exe, _ram_to_off(ram))[0]

    def cstr_end(ram: int) -> int:
        off = _ram_to_off(ram)
        return ram + (orig_exe.index(0, off) - off) + 1

    # 1. Pointer slots (5,270 slots across 10 tables) + diplomacy slot-4 u16 name offsets
    ptr_slots: list[int] = []
    # t01: 5 subtables
    for i in range(18):
        ptr_slots.append(0x801235EC + i * 4)
    for i in range(60):
        rec = 0x80123634 + i * 8
        if u32(rec) != 0xFFFF:
            ram_spans.append((rec, rec + 2))  # u16 char offset beside pointer
        ptr_slots.append(rec + 4)
    for i in range(30):
        ptr_slots.append(0x80123814 + i * 4)
    for i in range(18):
        ptr_slots.append(0x8012388C + i * 8 + 4)  # +0 is speaker_id (protected)
    for i in range(218):
        ptr_slots.append(0x8012391C + i * 4)
    # t02, t03, t09
    ptr_slots.extend(0x8012D894 + i * 4 for i in range(28))
    ptr_slots.extend(0x8012DB78 + i * 4 for i in range(146))
    ptr_slots.extend(0x80145B40 + i * 4 for i in range(6))
    # t04: 12 scenario dialogue blocks (stride 8, +4 only; +0 is speaker_id)
    scen_ptrs = [u32(0x801333EC + i * 4) for i in range(12)] + [0x801333EC]
    for s in range(12):
        for rec in range(scen_ptrs[s], scen_ptrs[s + 1], 8):
            ptr_slots.append(rec + 4)
    # t05: battle dialogue (stride 8, +4 only)
    ptr_slots.extend(0x8013346C + i * 8 + 4 for i in range(224))
    # t06, t10, t07
    ptr_slots.extend(0x80133D6C + i * 4 for i in range(32))
    ptr_slots.extend(0x80145C08 + i * 4 for i in range(6))
    ptr_slots.extend(0x80134044 + i * 4 for i in range(41))
    # t08: 527 Event Library pair conversations (stride 8, +4 only)
    for ev in range(527):
        hdr_off = _ram_to_off(0x8013AE98 + ev * 20)
        count, lines_ptr = struct.unpack_from("<II", orig_exe, hdr_off + 12)
        for j in range(count):
            ptr_slots.append(lines_ptr + j * 8 + 4)

    assert len(ptr_slots) == 5270
    for slot in ptr_slots:
        ram_spans.append((slot, slot + 4))

    # 2. Original pointer-target strings in .rdata / .data (merged across <=3 zero alignment pad bytes < 0x80061400)
    raw_str_spans = sorted({(a, cstr_end(a)) for a in (u32(s) for s in ptr_slots)})
    rdata_merged: list[tuple[int, int]] = []
    for lo, hi in raw_str_spans:
        if hi <= 0x80061400:
            if rdata_merged and lo <= rdata_merged[-1][1]:
                rdata_merged[-1] = (rdata_merged[-1][0], max(rdata_merged[-1][1], hi))
            elif (
                rdata_merged
                and lo - rdata_merged[-1][1] <= 3
                and all(b == 0 for b in orig_exe[_ram_to_off(rdata_merged[-1][1]) : _ram_to_off(lo)])
            ):
                rdata_merged[-1] = (rdata_merged[-1][0], hi)
            else:
                rdata_merged.append((lo, hi))
        else:
            ram_spans.append((lo, hi))
    ram_spans.extend(rdata_merged)

    # 3. Fixed System A tables (text bytes only; never cutscene CLUT byte +0 or uninitialized 0x80134B28)
    for direct_addr in (0x80019018, 0x80145984, 0x8012DB5C):
        ram_spans.append((direct_addr, cstr_end(direct_addr)))
    for i in range(29):
        rec = 0x8001BED4 + i * 92
        ram_spans.append((rec + 1, rec + 92))
    for i in range(8):
        rec = 0x80033DEC + i * 94
        ram_spans.append((rec, rec + 94))
    for i in range(24):
        rec = 0x801340E8 + i * 91
        ram_spans.append((rec, rec + 91))
    for mc_addr in (0x80134B94, 0x80134BD5, 0x80134C16):
        ram_spans.append((mc_addr, mc_addr + 64))
    for i in range(2):
        rec = 0x80123244 + i * 91
        ram_spans.append((rec, rec + 91))
    for i in range(8):
        rec = 0x801232FC + i * 94
        ram_spans.append((rec, rec + 94))
    ram_spans.append((0x8011FD64, 0x8011FD64 + 144 * 94))

    # 4. Fixed System B tables (text bytes only; never char +16..+25 stats or item +16..+17 flag)
    for i in range(108):
        rec = 0x80126C80 + i * 26
        ram_spans.append((rec, rec + 16))
    for i in range(20):
        rec = 0x80127AB8 + i * 18
        ram_spans.append((rec, rec + 16))
    for i in range(3):
        rec = 0x80018644 + i * 9
        ram_spans.append((rec, rec + 8))
    ram_spans.append((0x8002F370, 0x8002F370 + 16))
    ram_spans.append((0x800341E0, 0x800341E0 + 6))
    ram_spans.append((0x800341E7, 0x800341E7 + 6))
    ram_spans.append((0x800341F0, 0x800341F0 + 16))
    for i in range(4):
        rec = 0x801284B4 + i * 29
        ram_spans.append((rec, rec + 28))
    for i in range(5):
        rec = 0x80128528 + i * 43
        ram_spans.append((rec, rec + 42))
    for i in range(3):
        rec = 0x8012D904 + i * 15
        ram_spans.append((rec, rec + 14))
    for i in range(22):
        rec = 0x8012D934 + i * 19
        ram_spans.append((rec, rec + 18))
    for i in range(12):
        rec = 0x8012DAD8 + i * 11
        ram_spans.append((rec, rec + 10))

    # 5. System C UV tables + popup prompts & popup overlay twins at 0x8011DA24 + UV item names
    for _bname, fmt, start_ram, recs in text_extract.UV_BLOCKS:
        step = 2 if fmt == "uv8" else 4
        total_bytes = sum(ccnt * step for ccnt, _, _ in recs)
        ram_spans.append((start_ram, start_ram + total_bytes))
    ram_spans.append((0x8011D800, 0x8011D800 + 13 * 42))
    ram_spans.append((0x8011DA24, 0x8011DA24 + 13 * 42))
    ram_spans.append((0x801263CC, 0x801263CC + 20 * 17))

    return _merge_spans([(_ram_to_off(lo), _ram_to_off(hi)) for lo, hi in ram_spans])


def _check_writes_in_allowed_spans(
    orig_exe: bytes,
    new_exe: bytes,
    writes: list[tuple[int, bytes, bytes, str]],
    allowed_spans: list[tuple[int, int]],
) -> list[str]:
    """Verify romdiff against BOTH allowed_spans (ignoring writes) AND writes, plus every write's extent."""
    errs: list[str] = []
    # A. Every byte diff between orig_exe and new_exe must lie inside independent allowed_spans
    allowed_ranges = [range(lo, hi) for lo, hi in allowed_spans]
    span_errs, _ = romdiff.check(orig_exe, new_exe, allowed_ranges, [])
    errs.extend(span_errs)
    # B. Every logged write must match orig/new and never overlap
    write_errs, _ = romdiff.check(orig_exe, new_exe, [], writes)
    errs.extend(write_errs)
    # C. Every logged write's full extent [off, end) must lie inside one allowed span
    starts = [lo for lo, _ in allowed_spans]
    for off, want_orig, _want_new, by in writes:
        end = off + len(want_orig)
        k = bisect.bisect_right(starts, off) - 1
        if k < 0 or end > allowed_spans[k][1]:
            ram_lo = RAM_BASE + off - HDR_SIZE
            ram_hi = RAM_BASE + end - HDR_SIZE
            errs.append(f"write {by} [0x{ram_lo:08X}..0x{ram_hi:08X}) outside allowed EXE ranges")
    return errs


@pytest.fixture(scope="module")
def orig_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("orig_disc")
    tree, _ = disc_build.unpack_disc(disc_build.ORIG_CUE, work)
    return tree


def test_asm_allowed_ranges_zero_and_ff(tmp_path: Path) -> None:
    """Assemble asm/engine.asm onto all-00 and all-FF images; assert only declared ranges change."""
    armips = text_insert.find_armips()
    vwf = tmp_path / "vwf.bin"
    vwf.write_bytes(fonts.build_vwf_bin() + dte.table())

    allowed_offs = set()
    for lo, hi in ASM_ALLOWED_RAM:
        allowed_offs.update(range(_ram_to_off(lo), _ram_to_off(hi)))

    for fill_name, fill_byte in (("zero", 0x00), ("ff", 0xFF)):
        img = tmp_path / f"exe_{fill_name}.bin"
        orig = bytes([fill_byte]) * EXE_SIZE
        img.write_bytes(orig)
        r = subprocess.run(
            [
                str(armips),
                text_insert.ASM_PATH.as_posix(),
                "-erroronwarning",
                "-strequ", "EXE_PATH", img.as_posix(),
                "-strequ", "VWF_BIN", vwf.as_posix(),
            ],
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, f"armips ({fill_name}) failed:\n{r.stdout}\n{r.stderr}"
        patched = img.read_bytes()
        assert len(patched) == EXE_SIZE
        bad = [i for i in range(EXE_SIZE) if patched[i] != fill_byte and i not in allowed_offs]
        assert not bad, f"armips ({fill_name}) wrote outside allowed ranges at {[hex(b) for b in bad[:10]]}"


def test_no_branch_into_overwritten_code_spans(orig_tree: Path) -> None:
    """No branch/jump from outside an overwritten code span may land strictly inside it."""
    exe = (orig_tree / "SLPS_003.59").read_bytes()
    # Only code spans (exclude .rdata VWF font data)
    code_spans = [(lo, hi) for lo, hi in ASM_ALLOWED_RAM if lo >= 0x80062910]

    def in_any_span(addr: int) -> tuple[int, int] | None:
        for lo, hi in code_spans:
            if lo <= addr < hi:
                return (lo, hi)
        return None

    text_lo = _ram_to_off(0x80062910)
    text_hi = _ram_to_off(0x8011D660)
    violations: list[str] = []

    for off in range(text_lo, text_hi, 4):
        pc = RAM_BASE + off - HDR_SIZE
        w = struct.unpack_from("<I", exe, off)[0]
        op = w >> 26
        target: int | None = None
        if op in (0x02, 0x03):  # j / jal
            target = ((pc + 4) & 0xF0000000) | ((w & 0x03FFFFFF) << 2)
        elif op in (0x01, 0x04, 0x05, 0x06, 0x07):  # regimm / beq / bne / blez / bgtz
            imm = w & 0xFFFF
            simm = imm - 0x10000 if imm >= 0x8000 else imm
            target = (pc + 4 + (simm << 2)) & 0xFFFFFFFF
        if target is None:
            continue
        tgt_span = in_any_span(target)
        if tgt_span is None:
            continue
        src_span = in_any_span(pc)
        if src_span == tgt_span:
            continue  # internal branch inside same replaced function
        if target != tgt_span[0]:
            violations.append(
                f"0x{pc:08X} -> 0x{target:08X} lands strictly inside [0x{tgt_span[0]:08X}, 0x{tgt_span[1]:08X})"
            )

    assert not violations, "Branch target swallowed by ASM hook:\n" + "\n".join(violations)


def test_marker_insert_romdiff_protected_bytes_and_jp_left(orig_tree: Path, tmp_path: Path) -> None:
    """Marker insertion passes romdiff, preserves protected bytes/FONT.TIM, and leaves 0 SJIS behind slots."""
    work_tree = tmp_path / "tree"
    shutil.copytree(orig_tree, work_tree)
    writes_path = tmp_path / "writes.txt"
    slots_path = tmp_path / "slots.txt"

    stats = text_insert.insert_tree(
        work_tree,
        marker=True,
        writes_path=writes_path,
        slots_path=slots_path,
    )
    assert stats["entries"] == 6061
    assert stats["rdata_used"] <= stats["rdata_total"]
    assert stats["digraphs"] <= stats["digraph_max"]

    orig_exe = (orig_tree / "SLPS_003.59").read_bytes()
    new_exe = (work_tree / "SLPS_003.59").read_bytes()
    assert len(new_exe) == len(orig_exe)

    # 1. romdiff.py --writes + independent allowed-span gate
    writes = romdiff.load_writes(str(writes_path))
    allowed_spans = _build_independent_allowed_exe_spans(orig_exe)
    errs = _check_writes_in_allowed_spans(orig_exe, new_exe, writes, allowed_spans)
    assert not errs, "romdiff / allowed-span errors:\n" + "\n".join(errs[:20])
    assert len(writes) > 0

    # 2. Protected struct bytes unchanged
    # 108 character stats (+16 NUL, +17..+25 stats)
    for i in range(108):
        off = _ram_to_off(0x80126C80 + i * 26)
        assert new_exe[off + 16 : off + 26] == orig_exe[off + 16 : off + 26], f"char {i} stats altered!"
    # 20 item flags (+16 NUL, +17 flag)
    for i in range(20):
        off = _ram_to_off(0x80127AB8 + i * 18)
        assert new_exe[off + 16 : off + 18] == orig_exe[off + 16 : off + 18], f"item {i} flag altered!"
    # 29 cutscene CLUT indices (+0)
    for i in range(29):
        off = _ram_to_off(0x8001BED4 + i * 92)
        assert new_exe[off] == orig_exe[off], f"cutscene {i} clut altered!"
    # CLUT uploader function 0x800A182C..0x800A18A3 untouched
    assert new_exe[_ram_to_off(0x800A182C) : _ram_to_off(0x800A18A4)] == orig_exe[
        _ram_to_off(0x800A182C) : _ram_to_off(0x800A18A4)
    ]

    # 3. MAIN/FONT.TIM protected pixel regions untouched (corner graphic, native digits 0-9, 3 icons, (0,0) blank)
    orig_tim = (orig_tree / "MAIN" / "FONT.TIM").read_bytes()
    new_tim = (work_tree / "MAIN" / "FONT.TIM").read_bytes()
    assert len(new_tim) == len(orig_tim)
    clut_bnum = struct.unpack_from("<I", orig_tim, 8)[0]
    img_off = 8 + clut_bnum
    assert new_tim[: img_off + 12] == orig_tim[: img_off + 12]  # headers + CLUTs identical
    orig_px = orig_tim[img_off + 12 :]
    new_px = new_tim[img_off + 12 :]
    # Check protected rectangles (aligned to even x, so byte comparisons work cleanly)
    for label, x0, y0, x1, y1 in [
        ("blank_0_0", 0, 0, 12, 12),
        ("digits_0_9", 120, 0, 240, 12),
        ("icons_3", 60, 24, 96, 36),
        ("corner_gfx", 0, 184, 160, 248),
    ]:
        for y in range(y0, y1):
            row = y * 128
            assert new_px[row + x0 // 2 : row + x1 // 2] == orig_px[row + x0 // 2 : row + x1 // 2], (
                f"MAIN/FONT.TIM protected region {label} altered at y={y}"
            )

    # 4. jp_left.py --sjis --slots passes (0 Japanese runs)
    r = subprocess.run(
        [
            sys.executable, "-X", "utf8", str(Path(SCRIPTS) / "jp_left.py"),
            str(work_tree / "SLPS_003.59"),
            "--sjis", "--slots", str(slots_path), "--kanji-runs", "--min", "2",
        ],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, f"jp_left --slots failed:\n{r.stdout}\n{r.stderr}"

    # 5. VWF marker pixel/row lint passes
    tsv = tmp_path / "boxes_text.tsv"
    cnt, vwf_errs = export_boxes.export_tsv(tsv, marker=True)
    assert cnt == 6061
    assert not vwf_errs, "Marker VWF overflows:\n" + "\n".join(vwf_errs[:10])


def test_no_mips_xref_into_relocated_ptr_strings(orig_tree: Path) -> None:
    """No MIPS lui + addiu/ori/load/store pair in .text may directly reference any relocated ptr string."""
    orig_exe = (orig_tree / "SLPS_003.59").read_bytes()
    banks = text_insert.load_all_scripts()
    ptr_entries = [
        e for _, es in banks for e in es
        if e["system"] == "A" and e["kind"] == "ptr" and e.get("status") != "data"
    ]
    reloc_spans = sorted(
        (int(e["addr"], 16), int(e["addr"], 16) + e["raw_len"] + 1, e["id"])
        for e in ptr_entries
    )
    starts = [s[0] for s in reloc_spans]

    text_lo, text_hi = _ram_to_off(0x80062910), _ram_to_off(0x8011D660)
    insns = [struct.unpack_from("<I", orig_exe, o)[0] for o in range(text_lo, text_hi, 4)]
    hits: list[str] = []
    for i, w in enumerate(insns):
        if (w >> 26) != 0x0F:  # lui rt, imm
            continue
        rt = (w >> 16) & 31
        hi = (w & 0xFFFF) << 16
        if not (0x80000000 <= hi <= 0x80150000):
            continue
        for j in range(i + 1, min(len(insns), i + 16)):
            w2 = insns[j]
            op2 = w2 >> 26
            rs2 = (w2 >> 21) & 31
            rt2 = (w2 >> 16) & 31
            if op2 in (0x09, 0x0D, 0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B) and rs2 == rt:
                imm = w2 & 0xFFFF
                if op2 != 0x0D and imm >= 0x8000:
                    imm -= 0x10000
                addr = (hi + imm) & 0xFFFFFFFF if op2 != 0x0D else (hi | imm)
                k = bisect.bisect_right(starts, addr) - 1
                if k >= 0 and addr < reloc_spans[k][1]:
                    hits.append(f"0x{0x80062910 + i * 4:08X} -> 0x{addr:08X} ({reloc_spans[k][2]})")
            rd2 = (w2 >> 11) & 31
            if op2 == 0 and rd2 == rt:
                break
            if op2 in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26) and rt2 == rt:
                break
            if op2 in (0x02, 0x03):
                break
    assert not hits, "Direct MIPS code references into relocated .rdata strings:\n" + "\n".join(hits[:20])


def _assert_protected_exe_and_font(orig_tree: Path, work_tree: Path) -> None:
    """Assert non-text EXE struct bytes, CLUT uploader, and MAIN/FONT.TIM protected zones are intact."""
    orig_exe = (orig_tree / "SLPS_003.59").read_bytes()
    new_exe = (work_tree / "SLPS_003.59").read_bytes()
    assert len(new_exe) == len(orig_exe)
    for i in range(108):
        off = _ram_to_off(0x80126C80 + i * 26)
        assert new_exe[off + 16 : off + 26] == orig_exe[off + 16 : off + 26], f"char {i} stats altered!"
    for i in range(20):
        off = _ram_to_off(0x80127AB8 + i * 18)
        assert new_exe[off + 16 : off + 18] == orig_exe[off + 16 : off + 18], f"item {i} flag altered!"
    for i in range(29):
        off = _ram_to_off(0x8001BED4 + i * 92)
        assert new_exe[off] == orig_exe[off], f"cutscene {i} clut altered!"
    assert new_exe[_ram_to_off(0x800A182C) : _ram_to_off(0x800A18A4)] == orig_exe[
        _ram_to_off(0x800A182C) : _ram_to_off(0x800A18A4)
    ]

    orig_tim = (orig_tree / "MAIN" / "FONT.TIM").read_bytes()
    new_tim = (work_tree / "MAIN" / "FONT.TIM").read_bytes()
    assert len(new_tim) == len(orig_tim)
    clut_bnum = struct.unpack_from("<I", orig_tim, 8)[0]
    img_off = 8 + clut_bnum
    assert new_tim[: img_off + 12] == orig_tim[: img_off + 12]
    orig_px = orig_tim[img_off + 12 :]
    new_px = new_tim[img_off + 12 :]
    for label, x0, y0, x1, y1 in [
        ("blank_0_0", 0, 0, 12, 12),
        ("digits_0_9", 120, 0, 240, 12),
        ("icons_3", 60, 24, 96, 36),
        ("corner_gfx", 0, 184, 160, 248),
    ]:
        for y in range(y0, y1):
            row = y * 128
            assert new_px[row + x0 // 2 : row + x1 // 2] == orig_px[row + x0 // 2 : row + x1 // 2], (
                f"MAIN/FONT.TIM protected region {label} altered at y={y}"
            )


def test_english_insert_romdiff_protected_bytes_and_jp_left(orig_tree: Path, tmp_path: Path) -> None:
    """Full non-marker English insertion + graphics patch passes romdiff, protected bytes, and jp_left."""
    work_tree = tmp_path / "tree"
    shutil.copytree(orig_tree, work_tree)
    writes_path = tmp_path / "writes.txt"
    slots_path = tmp_path / "slots.txt"

    stats = text_insert.insert_tree(
        work_tree,
        marker=False,
        writes_path=writes_path,
        slots_path=slots_path,
    )
    assert stats["entries"] == 6061
    assert stats["rdata_used"] <= stats["rdata_total"]
    assert stats["digraph_slots_free"] >= 0
    assert len(gfx.patch_tree(work_tree)) == len(gfx.SHA1)

    orig_exe = (orig_tree / "SLPS_003.59").read_bytes()
    new_exe = (work_tree / "SLPS_003.59").read_bytes()

    # 1. romdiff.py --writes + independent allowed-span gate on full non-marker English EXE
    writes = romdiff.load_writes(str(writes_path))
    allowed_spans = _build_independent_allowed_exe_spans(orig_exe)
    errs = _check_writes_in_allowed_spans(orig_exe, new_exe, writes, allowed_spans)
    assert not errs, "romdiff / allowed-span errors:\n" + "\n".join(errs[:20])
    assert len(writes) > 0

    # 2. Protected struct bytes & MAIN/FONT.TIM protected regions
    _assert_protected_exe_and_font(orig_tree, work_tree)

    # 3. Every repointed pointer slot lands on a valid NUL-terminated DTE-encoded ASCII string
    banks = text_insert.load_all_scripts()
    all_entries = [e for _, es in banks for e in es if e.get("status") != "data"]
    ptr_entries = [e for e in all_entries if e["system"] == "A" and e["kind"] == "ptr"]
    intervals = text_insert._build_rdata_free_intervals(orig_exe, ptr_entries)
    decoded_chunks: list[bytes] = []
    for e in ptr_entries:
        slot_off = _ram_to_off(int(e["slot"], 16))
        target_ram = struct.unpack_from("<I", new_exe, slot_off)[0]
        assert any(lo <= target_ram < hi for lo, hi in intervals), (
            f"{e['id']}: repointed ptr 0x{target_ram:08X} outside reclaimed .rdata pools"
        )
        t_off = _ram_to_off(target_ram)
        nul = new_exe.index(0, t_off)
        raw = new_exe[t_off:nul]
        plain = raw if wrap.slots(e) else dte.decode(raw)
        bad_bytes = [b for b in plain if b not in (0x0A, 0x1F) and not (0x20 <= b <= 0x7E)]
        assert not bad_bytes, f"{e['id']}: non-ASCII bytes after DTE decode: {bad_bytes[:8]}"
        decoded_chunks.append(plain)

    # Also verify non-ptr System A & System B regions in SLPS_003.59 hold no Shift-JIS
    for e in all_entries:
        if e["system"] == "A" and e["kind"] in ("direct", "fixed", "cutscene_clut", "lib_tpl"):
            if e["box"] == "memcard_title":
                # PS1 BIOS memory card titles are 64-byte fullwidth Shift-JIS ASCII (never kanji/kana)
                off = _ram_to_off(int(e["addr"], 16))
                mc_raw = new_exe[off : off + e["raw_len"]]
                mc_txt = mc_raw.decode("shift_jis")
                assert len(mc_txt) == 32, f"{e['id']}: {mc_txt!r}"
                if e["id"] == "mc_80134b94":
                    assert mc_txt == "Ｍｅｒｕ　Ｐｕｒａｎａ　Ｎｏ　Ｓｃｅｎａｒｉｏ　　　　　　　　　", f"{e['id']}: {mc_txt!r}"
                elif e["id"] == "mc_80134bd5":
                    assert mc_txt == "Ｍｅｒｕ　Ｐｕｒａｎａ　Ｎｏｒｍａｌ　Ｓｃｅｎａｒｉｏ　Ｃｈ．　", f"{e['id']}: {mc_txt!r}"
                elif e["id"] == "mc_80134c16":
                    assert mc_txt == "Ｍｅｒｕ　Ｐｕｒａｎａ　Ｅｘｔｒａ　Ｓｃｅｎａｒｉｏ　　Ｃｈ．　", f"{e['id']}: {mc_txt!r}"
                assert not re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", mc_txt), f"{e['id']} has JP: {mc_txt!r}"
            else:
                off = _ram_to_off(int(e["addr"], 16))
                decoded_chunks.append(new_exe[off : off + e["raw_len"]])
        elif e["system"] == "B":
            off = _ram_to_off(int(e["addr"], 16))
            decoded_chunks.append(new_exe[off : off + e["raw_len"]])

    # 4. jp_left.py on SLPS_003.59 (--orig --slots), on all decoded EXE text, and on all 7 SERIF*.MDF
    jp_left = str(Path(SCRIPTS) / "jp_left.py")
    r_slots = subprocess.run(
        [
            sys.executable, "-X", "utf8", jp_left,
            str(work_tree / "SLPS_003.59"),
            "--orig", str(orig_tree / "SLPS_003.59"),
            "--sjis", "--slots", str(slots_path), "--kanji-runs", "--min", "2",
        ],
        capture_output=True,
        text=True,
    )
    assert r_slots.returncode == 0, f"jp_left --orig --slots failed:\n{r_slots.stdout}\n{r_slots.stderr}"

    decoded_bin = tmp_path / "decoded_text.bin"
    decoded_bin.write_bytes(b"\x00".join(decoded_chunks))
    r_dec = subprocess.run(
        [sys.executable, "-X", "utf8", jp_left, str(decoded_bin), "--sjis", "--kanji-runs", "--min", "2"],
        capture_output=True,
        text=True,
    )
    assert r_dec.returncode == 0, f"jp_left on decoded EXE text failed:\n{r_dec.stdout}\n{r_dec.stderr}"

    for i in range(7):
        r_serif = subprocess.run(
            [
                sys.executable, "-X", "utf8", jp_left,
                str(work_tree / "SERIF" / f"SERIF{i}.MDF"),
                "--sjis", "--kanji-runs", "--min", "2",
            ],
            capture_output=True,
            text=True,
        )
        assert r_serif.returncode == 0, f"jp_left on SERIF{i}.MDF failed:\n{r_serif.stdout}\n{r_serif.stderr}"

    # 5. wrap.NAME_PX covers the widest English character/item name, and English VWF lint passes
    widest_px = max(
        fonts.vwf_line_px(e["en"]) for e in all_entries if e["kind"] in ("char_name", "item_name")
    )
    assert widest_px <= wrap.NAME_PX, f"widest name {widest_px}px > wrap.NAME_PX ({wrap.NAME_PX}px)"

    tsv = tmp_path / "boxes_text_en.tsv"
    cnt, vwf_errs = export_boxes.export_tsv(tsv, marker=False)
    assert cnt == 6061
    assert not vwf_errs, "English VWF overflows:\n" + "\n".join(vwf_errs[:10])


def test_romdiff_rejects_stray_logged_writes(orig_tree: Path) -> None:
    """A stray logged write outside independent allowed spans (code, .data, speaker ID) must fail."""
    orig_exe = (orig_tree / "SLPS_003.59").read_bytes()
    allowed_spans = _build_independent_allowed_exe_spans(orig_exe)

    for label, stray_ram in (
        ("text_code", 0x80070000),
        ("data_non_text", 0x80124040),
        ("dialogue_speaker_id", 0x80130B44),
    ):
        off = _ram_to_off(stray_ram)
        orig_slice = orig_exe[off : off + 4]
        bad_slice = bytes(b ^ 0xFF for b in orig_slice)
        mut = bytearray(orig_exe)
        mut[off : off + 4] = bad_slice
        stray_writes = [(off, orig_slice, bad_slice, f"stray:{label}")]
        errs = _check_writes_in_allowed_spans(orig_exe, bytes(mut), stray_writes, allowed_spans)
        assert any("outside allowed EXE ranges" in e for e in errs), (
            f"stray write at 0x{stray_ram:08X} ({label}) was not rejected by allowed-span gate: {errs}"
        )
        assert any("differing bytes outside" in e for e in errs), (
            f"stray write at 0x{stray_ram:08X} ({label}) was not rejected by romdiff span check: {errs}"
        )


def test_width_gate_rejects_unshown_uv_group(tmp_path: Path) -> None:
    """width_gate.check_uv_shot_logs must reject any uv_* row whose cited shot log lacks that group."""
    import width_gate  # noqa: E402

    assert width_gate.check_uv_shot_logs() == []

    bad_tsv = tmp_path / "boxes_bad.tsv"
    bad_tsv.write_text(
        "uv_diplomacy_6\tnone\t12\twork/qa/shots/boxes/map_search.png\twrong shot\n"
        "uv_turnlog_8\tnone\t16\twork/qa/shots/boxes/battle_results.png\twrong shot\n",
        encoding="utf-8",
    )
    errs = width_gate.check_uv_shot_logs(bad_tsv, ROOT)
    assert len(errs) == 2
    assert any("uv_diplomacy_6" in e for e in errs)
    assert any("uv_turnlog_8" in e for e in errs)


def test_polish_md_fully_ticked() -> None:
    """docs/polish.md must have zero unticked items before Phase 8 QA."""
    polish = (ROOT / "docs" / "polish.md").read_text(encoding="utf-8")
    unticked = [line for line in polish.splitlines() if re.match(r"^\s*-\s*\[\s*\]", line)]
    assert not unticked, f"unticked items in docs/polish.md:\n" + "\n".join(unticked)
