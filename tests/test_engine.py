"""Engine spike & marker insertion tests (Phase 5).

Tests build into tmp_path from pristine rom/ (never reading stale build/ artifacts):
  1. armips -erroronwarning on all-00 and all-FF images touches ONLY declared hook/font ranges.
  2. No branch or jump in original SLPS_003.59 lands strictly inside any overwritten code span.
  3. Marker insertion passes romdiff.py --writes, preserves all non-text struct bytes & FONT.TIM
     protected regions (corner graphic, digits 0-9, icons), leaves 0 SJIS runs behind --slots,
     and passes VWF pixel/row width lint.
"""
from __future__ import annotations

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
import fonts  # noqa: E402
import insert as text_insert  # noqa: E402
import romdiff  # noqa: E402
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
]


def _ram_to_off(addr: int) -> int:
    return addr - RAM_BASE + HDR_SIZE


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

    # 1. romdiff.py --writes check
    writes = romdiff.load_writes(str(writes_path))
    errs, ok = romdiff.check(orig_exe, new_exe, [], writes)
    assert not errs, "romdiff errors:\n" + "\n".join(errs[:20])
    assert ok > 0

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
