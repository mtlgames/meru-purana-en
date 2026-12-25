"""Phase 4 extraction tests: byte-exact encode(decode()) roundtrip + exhaustive original-ROM coverage."""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as disc_build  # noqa: E402
import check_rom  # noqa: E402
import extract  # noqa: E402
from tbl import Table  # noqa: E402

SCRIPT_DIR = ROOT / "script"
TBL_DIR = ROOT / "tbl"
HEX_ESCAPE_RE = re.compile(r"\[[0-9A-Fa-f]{2}\]")
EXPECTED_FILES = (
    "01_battle_bio.json",
    "02_mode_setup.json",
    "03_manual_tips.json",
    "04_scenario_dlg.json",
    "05_battle_dlg.json",
    "06_season_chapters.json",
    "07_sys_items_save.json",
    "08_pair_events.json",
    "09_serif.json",
    "10_names_menus_sjis.json",
    "11_ui_uv_labels.json",
)


@pytest.fixture(scope="module")
def orig_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Unpack pristine rom/Meru Purana (Japan).cue into a temp dir once for the test module."""
    if not disc_build.ORIG_CUE.is_file() or not disc_build.ORIG_TRACK1.is_file():
        pytest.skip("original disc dump not present in rom/")
    check_rom.check()
    work = tmp_path_factory.mktemp("orig_disc")
    tree_dir, _ = disc_build.unpack_disc(disc_build.ORIG_CUE, work)
    return tree_dir


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return extract.load_tables(TBL_DIR)


@pytest.fixture(scope="module")
def loaded_scripts() -> dict[str, list[dict]]:
    docs: dict[str, list[dict]] = {}
    for fname in EXPECTED_FILES:
        path = SCRIPT_DIR / fname
        assert path.is_file(), f"missing extracted script file {path}"
        raw = path.read_bytes()
        assert b"\r\n" not in raw, f"{fname} must use LF line endings"
        docs[fname] = json.loads(raw.decode("utf-8"))
    return docs


def test_tables_load_cleanly() -> None:
    """All four .tbl files load through tools/tbl.py and pass basic encode/decode checks."""
    t_jp = Table.load(TBL_DIR / "jp.tbl")
    t_uv8 = Table.load(TBL_DIR / "font_uv8.tbl")
    t_uv16 = Table.load(TBL_DIR / "font_uv16.tbl")
    t_en = Table.load(TBL_DIR / "en.tbl")

    sample_sjis = "メールプラーナ\x00".encode("shift_jis")
    dec, used = t_jp.decode(sample_sjis)
    assert dec == "メールプラーナ{end}" and used == len(sample_sjis)
    assert t_jp.encode(dec) == sample_sjis

    sample_uv8 = bytes([0x00, 0x84, 0xD8, 0x3C, 0x0C, 0x84, 0x6C, 0x24])  # 取り消し
    dec8, used8 = t_uv8.decode(sample_uv8, length=8)
    assert dec8 == "取り消し" and used8 == 8 and t_uv8.encode(dec8) == sample_uv8

    sample_uv16 = struct.pack("<HHHHHHHH", 144, 48, 132, 24, 0, 0, 132, 24)  # はい　い
    dec16, used16 = t_uv16.decode(sample_uv16, length=16)
    assert dec16 == "はい　い" and used16 == 16 and t_uv16.encode(dec16) == sample_uv16

    sample_en = b"Meru Purana\x00"
    dec_en, used_en = t_en.decode(sample_en)
    assert dec_en == "Meru Purana{end}" and used_en == len(sample_en)
    assert t_en.encode(dec_en) == sample_en


def test_script_schema_and_unique_ids(loaded_scripts: dict[str, list[dict]]) -> None:
    """Every extracted script entry has unique id, required fields, and clean readable jp."""
    seen_ids: set[str] = set()
    total = 0
    required = {"id", "system", "table", "kind", "addr", "raw_len", "box", "speaker", "max", "jp", "en", "status", "notes"}
    for fname, entries in loaded_scripts.items():
        assert len(entries) > 0, f"{fname} is empty"
        for e in entries:
            total += 1
            missing = required - set(e.keys())
            assert not missing, f"{fname}:{e.get('id')} missing {missing}"
            assert e["id"] not in seen_ids, f"duplicate id {e['id']} in {fname}"
            seen_ids.add(e["id"])
            assert e["system"] in {"A", "B", "C"}
            assert e["table"] in {"jp", "font_uv8", "font_uv16"}
            assert not HEX_ESCAPE_RE.search(e["jp"]), f"{fname}:{e['id']} has raw hex escape in jp: {e['jp']!r}"
            if e["table"] == "jp":
                assert not HEX_ESCAPE_RE.search(e.get("tbl_jp", "")), (
                    f"{fname}:{e['id']} has unmapped Shift-JIS byte in tbl_jp: {e.get('tbl_jp')!r}"
                )
    assert total >= 6000


def test_roundtrip_every_extracted_entry(
    orig_tree: Path,
    tables: dict[str, Table],
    loaded_scripts: dict[str, list[dict]],
) -> None:
    """encode(decode()) must match original disc bytes byte-for-byte for every single entry."""
    exe = (orig_tree / "SLPS_003.59").read_bytes()
    serif_files = {f"SERIF{i}": (orig_tree / "SERIF" / f"SERIF{i}.MDF").read_bytes() for i in range(7)}

    # Also reconstruct SERIF0..6.MDF + RAM 0x8011FD64 completely from 09_serif.json
    rebuilt_serif = {name: bytearray(144 * 94) for name in (*serif_files, "RAM_8011FD64")}
    serif_filled = {name: set() for name in rebuilt_serif}

    # Verify live extraction matches committed script/*.json jp/metadata
    fresh = extract.extract_all(orig_tree, tables)
    assert set(fresh.keys()) == set(loaded_scripts.keys())
    for fname, entries in loaded_scripts.items():
        fresh_by_id = {e["id"]: e for e in fresh[fname]}
        assert len(entries) == len(fresh[fname]), f"{fname} entry count mismatch"
        for e in entries:
            fe = fresh_by_id[e["id"]]
            assert e["jp"] == fe["jp"], f"{fname}:{e['id']} jp differs from fresh extraction"
            assert e.get("tbl_jp") == fe.get("tbl_jp"), f"{fname}:{e['id']} tbl_jp differs"

    for fname, entries in loaded_scripts.items():
        for e in entries:
            enc = extract.encode_entry_jp(e, tables)
            assert len(enc) == e["raw_len"], f"{fname}:{e['id']} encoded {len(enc)} B != raw_len {e['raw_len']}"

            if e["kind"] == "serif" and "slots" in e:
                hdr = bytes.fromhex(e["hdr"])
                assert len(hdr) == 3
                full_rec = hdr + enc + b"\x00"
                assert len(full_rec) == 94
                for slot_tag in e["slots"]:
                    src_name, idx_s = slot_tag.split(":")
                    idx = int(idx_s)
                    if src_name == "RAM_8011FD64":
                        off = extract.ram_to_off(0x8011FD64 + idx * 94)
                        orig_rec = exe[off : off + 94]
                    else:
                        orig_rec = serif_files[src_name][idx * 94 : (idx + 1) * 94]
                    assert full_rec == orig_rec, f"{e['id']} ({slot_tag}) roundtrip mismatch"
                    rebuilt_serif[src_name][idx * 94 : (idx + 1) * 94] = full_rec
                    serif_filled[src_name].add(idx)
                continue

            addr = int(e["addr"], 16)
            off = extract.ram_to_off(addr)
            orig_bytes = exe[off : off + e["raw_len"]]
            assert enc == orig_bytes, f"{fname}:{e['id']} at {e['addr']} roundtrip mismatch"

            # Verify pointer slot, NUL terminator, and header metadata
            if "slot" in e:
                slot_addr = int(e["slot"], 16)
                slot_val = struct.unpack_from("<I", exe, extract.ram_to_off(slot_addr))[0]
                assert slot_val == addr, f"{fname}:{e['id']} slot {e['slot']} holds {slot_val:#x} != {addr:#x}"
            if e["table"] == "jp":
                assert exe[off + e["raw_len"]] == 0, f"{fname}:{e['id']} missing trailing NUL"
            if e["kind"] == "cutscene_clut":
                rec_off = extract.ram_to_off(int(e["rec_addr"], 16))
                assert exe[rec_off] == e["clut"] and rec_off + 1 == off
            elif e["kind"] == "lib_tpl":
                rec_off = extract.ram_to_off(int(e["rec_addr"], 16))
                assert struct.unpack_from("<H", exe, rec_off)[0] == e["prefix_u16"] and rec_off + 2 == off
            elif e["kind"] == "serif":
                rec_off = extract.ram_to_off(int(e["rec_addr"], 16))
                assert exe[rec_off : rec_off + 3] == bytes.fromhex(e["hdr"]) and rec_off + 3 == off
            elif e["kind"] == "uv16_len":
                rec_off = extract.ram_to_off(int(e["rec_addr"], 16))
                assert struct.unpack_from("<H", exe, rec_off)[0] == e["disp_len"] and rec_off + 2 == off
            elif e["kind"] == "uv8_len":
                rec_off = extract.ram_to_off(int(e["rec_addr"], 16))
                assert exe[rec_off] == e["disp_len"] and rec_off + 1 == off

    # Verify byte-for-byte reconstruction of all 7 SERIF*.MDF files and RAM 0x8011FD64
    for name, orig_blob in serif_files.items():
        assert len(serif_filled[name]) == 144
        assert bytes(rebuilt_serif[name]) == orig_blob, f"{name}.MDF full reconstruction mismatch"
    ram_serif = exe[extract.ram_to_off(0x8011FD64) : extract.ram_to_off(0x8011FD64) + 144 * 94]
    assert len(serif_filled["RAM_8011FD64"]) == 144
    assert bytes(rebuilt_serif["RAM_8011FD64"]) == ram_serif


def test_original_rom_coverage(
    orig_tree: Path,
    tables: dict[str, Table],
    loaded_scripts: dict[str, list[dict]],
) -> None:
    """Verify no Shift-JIS pointer slots, Shift-JIS text runs, or UV UI tables are missed in SLPS_003.59."""
    exe = (orig_tree / "SLPS_003.59").read_bytes()
    exe_ram_end = extract.RAM_BASE + len(exe) - extract.HDR_SIZE

    # 1. Every string pointer word in .data must be extracted
    extracted_slots: set[int] = set()
    covered = bytearray(len(exe))

    def mark_ram(lo: int, hi: int) -> None:
        o0, o1 = extract.ram_to_off(lo), extract.ram_to_off(hi)
        for idx in range(o0, o1):
            covered[idx] = 1

    # Mark SERIF0 RAM buffer (verified covered by test_roundtrip_every_extracted_entry)
    mark_ram(0x8011FD64, 0x8011FD64 + 144 * 94)

    for entries in loaded_scripts.values():
        for e in entries:
            if "slot" in e:
                extracted_slots.add(int(e["slot"], 16))
            if e["kind"] == "serif" and "slots" in e:
                continue
            addr = int(e["addr"], 16)
            end = addr + e["raw_len"]
            if e["table"] == "jp":
                end += 1  # NUL terminator
            mark_ram(addr, end)
            if "rec_addr" in e:
                mark_ram(int(e["rec_addr"], 16), addr)

    # Check every 4-aligned pointer word in .data targeting text ranges
    missed_slots = []
    for a in range(0x8011D660, exe_ram_end, 4):
        w = struct.unpack_from("<I", exe, extract.ram_to_off(a))[0]
        if (0x8001127C <= w < 0x80061BF4) or (0x80145B88 <= w < 0x80145C80):
            if a not in extracted_slots:
                missed_slots.append((hex(a), hex(w)))
    assert missed_slots == [], f"missed Shift-JIS pointer slots in .data: {missed_slots[:10]}"

    # 2. Scan ALL uncovered bytes in .rdata, .text, and .data for any Shift-JIS kana runs (>= 2 chars)
    #    or Shift-JIS fullwidth/punct runs (>= 4 chars) or kanji-only runs (>= 3 chars outside known binary LUTs)
    # Known verified non-text binary tables whose raw bytes accidentally collide with Shift-JIS byte ranges:
    KNOWN_BINARY_COLLISIONS = [
        (0x80010A48, 0x80010A68),  # sprite UV/pos table ref'd at 0x800953B8 / 0x80095410
        (0x80126074, 0x801263CC),  # MAIN/FONT.TIM Shift-JIS -> (u16 u, u16 v) lookup tables
        (0x80140800, 0x80142000),  # PsyQ libgte sin/cos / trig lookup tables (symmetric bytes e.g. 89f0..f089)
        (0x80145500, 0x80145980),  # PsyQ libspu/pad lookup tables
    ]
    for lo, hi in KNOWN_BINARY_COLLISIONS:
        mark_ram(lo, hi)

    def is_sjis_kana(b0: int, b1: int) -> bool:
        c = (b0 << 8) | b1
        return (0x829F <= c <= 0x82F1) or (0x8340 <= c <= 0x8396 and b1 != 0x7F)

    def is_sjis_kanji_or_kana(b0: int, b1: int) -> bool:
        if is_sjis_kana(b0, b1):
            return True
        c = (b0 << 8) | b1
        return (0x889F <= c <= 0x9FFC or 0xE040 <= c <= 0xEAA4) and 0x40 <= b1 <= 0xFC and b1 != 0x7F

    missed_sjis = []
    # Check .rdata and .data completely
    for sec_lo, sec_hi in [(0x80010000, 0x80062910), (0x8011D660, exe_ram_end)]:
        o0, o1 = extract.ram_to_off(sec_lo), extract.ram_to_off(sec_hi)
        i = o0
        while i + 1 < o1:
            if covered[i] or covered[i + 1]:
                i += 1
                continue
            if is_sjis_kanji_or_kana(exe[i], exe[i + 1]):
                s = i
                kana_cnt = 0
                while i + 1 < o1 and not covered[i] and not covered[i + 1] and is_sjis_kanji_or_kana(exe[i], exe[i + 1]):
                    if is_sjis_kana(exe[i], exe[i + 1]):
                        kana_cnt += 1
                    i += 2
                char_cnt = (i - s) // 2
                if (kana_cnt >= 2) or (char_cnt >= 3):
                    txt = exe[s:i].decode("shift_jis", "replace")
                    missed_sjis.append((hex(s - extract.HDR_SIZE + extract.RAM_BASE), char_cnt, txt))
            else:
                i += 1
    assert missed_sjis == [], f"uncovered Shift-JIS runs in .rdata/.data: {missed_sjis[:10]}"

    # 3. Scan ALL uncovered bytes in .rdata and .data for any UV-coordinate runs (4+ non-space kana/kanji glyphs)
    uv8_codes = {k for k, v in tables["font_uv8"].dec.items() if v not in "　、。，．・：…？！０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"}
    uv16_codes = {k for k, v in tables["font_uv16"].dec.items() if v not in "　、。，．・：…？！０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"}

    missed_uv = []
    for sec_lo, sec_hi in [(0x80010000, 0x80062910), (0x8011D660, exe_ram_end)]:
        o0, o1 = extract.ram_to_off(sec_lo), extract.ram_to_off(sec_hi)
        # u8 scan
        i = o0
        while i + 1 < o1:
            if covered[i] or covered[i + 1] or exe[i : i + 2] not in uv8_codes:
                i += 1
                continue
            s = i
            while i + 1 < o1 and not covered[i] and not covered[i + 1] and exe[i : i + 2] in uv8_codes:
                i += 2
            if (i - s) // 2 >= 4:
                txt, _ = tables["font_uv8"].decode(exe, s, length=i - s)
                missed_uv.append(("u8", hex(s - extract.HDR_SIZE + extract.RAM_BASE), txt))
        # u16 scan (both 2-byte phases)
        for phase in (0, 2):
            i = o0 + phase
            while i + 3 < o1:
                if any(covered[i : i + 4]) or exe[i : i + 4] not in uv16_codes:
                    i += 4
                    continue
                s = i
                while i + 3 < o1 and not any(covered[i : i + 4]) and exe[i : i + 4] in uv16_codes:
                    i += 4
                if (i - s) // 4 >= 4:
                    txt, _ = tables["font_uv16"].decode(exe, s, length=i - s)
                    missed_uv.append(("u16", hex(s - extract.HDR_SIZE + extract.RAM_BASE), txt))
    assert missed_uv == [], f"uncovered UV-table runs in .rdata/.data: {missed_uv[:10]}"


def test_write_scripts_never_clobbers_en(tmp_path: Path) -> None:
    """write_scripts refuses to overwrite without --force, and --update-jp preserves en."""
    sample = {"01_test.json": [{"id": "a", "jp": "テスト", "en": "", "status": "todo"}]}
    extract.write_scripts(sample, tmp_path)
    p = tmp_path / "01_test.json"

    # Simulate translator filling en
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc[0]["en"] = "Test"
    doc[0]["status"] = "done"
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    # Default call must refuse
    with pytest.raises(SystemExit):
        extract.write_scripts(sample, tmp_path)
    assert json.loads(p.read_text(encoding="utf-8"))[0]["en"] == "Test"

    # --update-jp preserves en
    updated = {"01_test.json": [{"id": "a", "jp": "テスト改", "en": "", "status": "todo"}]}
    extract.write_scripts(updated, tmp_path, update_jp=True)
    after = json.loads(p.read_text(encoding="utf-8"))
    assert after[0]["jp"] == "テスト改"
    assert after[0]["en"] == "Test"
    assert after[0]["status"] == "done"
