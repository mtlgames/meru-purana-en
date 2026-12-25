"""Extract all text from Meru Purana (SLPS_003.59 + SERIF/SERIF0..6.MDF) into script/*.json.

    python -X utf8 tools/extract.py [--tree DIR] [--out script] [--force | --update-jp]

Covers all 4 text systems:
  - System A: BIOS Kanji (0x800A16D4) Shift-JIS pointer tables, direct/inline strings, SERIF0..6.MDF
  - System B: MAIN/FONT.TIM Shift-JIS sprite strings (0x800A1D1C) — names, items, menus, battle combos
  - System C: MAIN/FONT.TIM raw (u,v) UV-coordinate label tables (u8 and u16, plus length-prefixed popups/items)
  (System D direct immediate-coord blits in .text are handled in engine/graphics phases, not text tables.)

By default refuses to overwrite existing files in script/ so English translations are never clobbered.
Use --force to overwrite from scratch, or --update-jp to refresh jp/metadata while preserving existing en fields.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as disc_build  # noqa: E402
import check_rom  # noqa: E402
from tbl import Table  # noqa: E402

RAM_BASE = 0x80010000
HDR_SIZE = 0x800
DEFAULT_TREE = ROOT / "work/disc/tree"
DEFAULT_OUT = ROOT / "script"

# Readable overrides for non-canonical UV bytes (duplicate FONT.TIM glyphs + 3 original off-by-1 pixel typos)
UV8_READABLE_OVERRIDES: dict[bytes, str] = {
    bytes([180, 168]): "作",  # (180, 168) duplicate of (0, 144) used in 操作
    bytes([216, 228]): "消",  # duplicate of (12, 132)
    bytes([84, 132]): "手",   # (84, 132) duplicate of (48, 168) used in 相手
    bytes([96, 156]): "発",   # duplicate of (204, 120)
    bytes([228, 120]): "度",  # duplicate of (132, 168)
    bytes([144, 156]): "下",  # duplicate of (156, 144)
    bytes([240, 228]): "目",  # duplicate of (180, 216)
}
UV16_READABLE_OVERRIDES: dict[bytes, str] = {
    struct.pack("<HH", k[0], k[1]): v for k, v in UV8_READABLE_OVERRIDES.items()
} | {
    struct.pack("<HH", 205, 12): "Ｒ",  # 1-px typo of R (204, 12) in ＲＥＳＵＬＴ…
    struct.pack("<HH", 229, 12): "Ｔ",  # 1-px typo of T (228, 12) in ＮＥＸＴ：
    struct.pack("<HH", 229, 61): "る",  # 1-px typo of る (228, 60) in 送り込める作戦
}

# Verified UV-coordinate label blocks (System C) in SLPS_003.59.
# Each tuple: (block_name, fmt, start_ram, records)
#   fmt in {"uv8", "uv16"}
#   records: list of (chars_count, box_group, note)
UV_BLOCKS: list[tuple[str, str, int, list[tuple[int, str, str]]]] = [
    ("rdata_010a68", "uv8", 0x80010A68, [
        (8, "uv_prompt_8", "Party dispatch prompt (who goes?: 誰が行きますか？)"),
        (8, "uv_prompt_8_ovl", "Highlight overlay twin for 0x80010A68 (　　　　　　　？)"),
        (16, "uv_prompt_16", "Choose Gramani (clan leader) prompt (グラーマニーを　決めてください　)"),
        (8, "uv_prompt_8", "Battle dispatch prompt (who enters?: 誰がでますか？　)"),
        (8, "uv_prompt_8_ovl", "Highlight overlay twin for 0x80010AA8 (　　　　　　？　)"),
    ]),
    ("rdata_010ac8", "uv16", 0x80010AC8, [
        (4, "uv_label_4", "Target prompt (who is the opponent?)"),
        (7, "uv_label_7", "Deployable strategy prompt (送り込める作戦; orig る has 1px typo 229,61)"),
    ]),
    ("rdata_010b60", "uv16", 0x80010B60, [
        (3, "uv_yesno_3", "Yes choice"),
        (3, "uv_yesno_3", "No choice"),
    ]),
    ("rdata_010f60", "uv16", 0x80010F60, [
        (3, "uv_trade_hdr", "Trade header: Desired item (目当て)"),
        (3, "uv_trade_hdr", "Trade header: Appraisal (評価)"),
        (5, "uv_trade_cattle", "Trade cattle counter (家畜　　匹; 2 fullwidth blanks hold number)"),
        (6, "uv_diplomacy_6", "Diplomacy option: Form alliance (同盟をむすぶ)"),
    ]),
    ("rdata_010fa4", "uv8", 0x80010FA4, [
        (4, "uv_choice_4", "Yes choice (diplomacy/trade)"),
        (4, "uv_choice_4", "No choice (diplomacy/trade)"),
        (4, "uv_choice_4", "Capture choice (捕らえる)"),
        (7, "uv_trade_prompt_7", "Trade prompt: Will you give it up? (ゆずりますか？)"),
        (7, "uv_trade_prompt_7", "Trade prompt: Is this OK? (ＯＫしますか？)"),
        (7, "uv_trade_prompt_7_ovl", "Highlight overlay twin for 0x80010FBC (ゆずりますか？ -> 　　　　　　？)"),
        (7, "uv_trade_prompt_7_ovl", "Highlight overlay twin for 0x80010FCA (ＯＫしますか？ -> ＯＫ　　　　？)"),
    ]),
    ("rdata_010ff4", "uv16", 0x80010FF4, [
        (6, "uv_battle_opt_6", "Challenge by force (　力で勝負！)"),
        (6, "uv_next_6", "NEXT: label (orig Ｔ has 1px typo 229,12)"),
        (7, "uv_cattle_line_7", "Cattle count line 1 (gained): 家畜を　匹　　"),
        (7, "uv_cattle_line_7", "Cattle count line 2 (gained): 手に入れました"),
        (7, "uv_cattle_line_7", "Cattle count line 1 (lost): 家畜を　匹　　"),
        (7, "uv_cattle_line_7", "Cattle count line 2 (lost): 失いました　　"),
        (6, "uv_fame_up_6", "Fame +1 banner (名声１ＵＰ！)"),
        (6, "uv_fame_up_6_ovl", "Highlight overlay twin for 0x80011094 (　　１ＵＰ！)"),
    ]),
    ("rdata_01110c", "uv16", 0x8001110C, [
        (6, "uv_search_hdr_6", "Search Mode header (サーチモード)"),
        (6, "uv_search_hdr_6_ovl", "Blank/clear twin for 0x8001110C"),
        (7, "uv_search_prompt_7", "Search Mode prompt (どうしますか？)"),
        (5, "uv_search_opt_5", "Search Mode option: Spar (おてあわせ)"),
        (5, "uv_search_opt_5", "Search Mode option: Capture (捕らえる　)"),
        (5, "uv_search_opt_5", "Search Mode option: Farewell (さよなら　)"),
    ]),
    ("rdata_018660", "uv16", 0x80018660, [
        (3, "uv_battle_hud_3", "Battle HUD: Force ratio (戦力比)"),
        (3, "uv_battle_hud_3", "Battle HUD: Score (スコア)"),
    ]),
    ("rdata_018a3c", "uv16", 0x80018A3C, [
        (6, "uv_battle_opt_6", "Battle pause option: Battle Anim (バトルアニメ)"),
        (6, "uv_battle_opt_6", "Battle pause option: Cursor Speed (カーソル速度)"),
        (6, "uv_battle_opt_6", "Battle pause option: Manual (マニュアル　)"),
        (6, "uv_battle_opt_6", "Battle pause toggle: ON / OFF (ＯＮ・ＯＦＦ)"),
        (6, "uv_battle_opt_6", "Battle pause speed: Fast / Med / Slow (速・中・遅　)"),
    ]),
    ("rdata_0193d4", "uv16", 0x800193D4, [
        (3, "uv_players_3", "Setup: How many players? (何人？)"),
        (3, "uv_players_3", "Setup: 1 Player (　１人)"),
        (3, "uv_players_3", "Setup: 2 Players (　２人)"),
        (3, "uv_players_3", "Setup: 3 Players (　３人)"),
        (3, "uv_players_3", "Setup: 4 Players (　４人)"),
    ]),
    ("rdata_019430", "uv16", 0x80019430, [
        (4, "uv_manual_tab_4", "Manual category: Rules (ルール　)"),
        (4, "uv_manual_tab_4", "Manual category: Commands (コマンド)"),
        (4, "uv_manual_tab_4", "Manual category: Hints (ヒント　)"),
        (6, "uv_manual_item_6", "Manual topic: Controls (操作　　　　)"),
        (6, "uv_manual_item_6", "Manual topic: Turns (ターン　　　)"),
        (6, "uv_manual_item_6", "Manual topic: Command Select (コマンド選択)"),
        (6, "uv_manual_item_6", "Manual topic: Link (リンク　　　)"),
        (6, "uv_manual_item_6", "Manual topic: Commander (コマンダー　)"),
        (6, "uv_manual_item_6", "Manual topic: Speed (スピード　　)"),
        (6, "uv_manual_item_6", "Manual topic: Guard (ガード　　　)"),
        (6, "uv_manual_item_6", "Manual topic: Reinforcements (援軍攻撃　　)"),
        (6, "uv_manual_item_6", "Manual topic: Score (スコア　　　)"),
        (6, "uv_manual_item_6", "Manual topic: Level Up (レベルアップ)"),
    ]),
    ("rdata_034140", "uv8", 0x80034140, [
        (5, "uv_pause_5", "Pause menu: End Turn (ターン終了)"),
        (5, "uv_pause_5", "Pause menu: Members (メンバー　)"),
        (5, "uv_pause_5", "Pause menu: Items (アイテム　)"),
        (5, "uv_pause_5", "Pause menu: Other (その他　　)"),
        (5, "uv_pause_5", "Pause menu: Memory (メモリー　)"),
        (5, "uv_pause_5", "Pause menu: Quit Game (ゲーム終了)"),
        (6, "uv_other_6", "Other submenu: Cursor Speed (カーソル速度)"),
        (6, "uv_other_6", "Other submenu: Battle Anim (戦闘アニメ　)"),
        (6, "uv_other_6", "Other submenu: Switch Controls (操作切り替え)"),
        (6, "uv_other_6", "Other submenu: Manual (マニュアル　)"),
        (6, "uv_other_6", "Other submenu: Library (ライブラリ　)"),
    ]),
    ("rdata_0341b8", "uv16", 0x800341B8, [
        (5, "uv_member_5", "Member action: Recruit (仲間にする)"),
        (5, "uv_member_5", "Member action: Dismiss (はずす　　)"),
    ]),
    ("rdata_034204", "uv16", 0x80034204, [
        (6, "uv_options_6", "Options menu: Cursor Speed (カーソル速度)"),
        (6, "uv_options_6", "Options menu: Battle Anim (バトルアニメ)"),
        (6, "uv_options_6", "Options menu: Fast / Med / Slow (速・中・遅　)"),
        (6, "uv_options_6", "Options menu: ON / OFF (ＯＮ・ＯＦＦ)"),
    ]),
    ("rdata_062890", "uv8", 0x80062890, [
        (16, "uv_prompt_16", "Choose Gramani prompt (duplicate copy at tail of .rdata)"),
    ]),
    ("data_11dc48", "uv16", 0x8011DC48, [
        (8, "uv_arrival_8", "Event notice: ...has arrived (が来ました　　　)"),
        (8, "uv_arrival_8", "Event notice: ...has attacked (が攻めてきました)"),
        (8, "uv_arrival_8", "Event notice: ...is bringing along! (を連れています！)"),
    ]),
    ("data_11e2f0", "uv8", 0x8011E2F0, [
        (8, "uv_turnlog_8", "Turn log: failed (は失敗しました　)"),
        (8, "uv_turnlog_8", "Turn log: succeeded (は成功しました　)"),
        (8, "uv_turnlog_8", "Turn log: was obstructed by (に邪魔されました)"),
        (8, "uv_turnlog_8", "Turn log: was defeated (は敗北しました　)"),
        (8, "uv_turnlog_8", "Turn log: is victorious (の勝利です　　　)"),
        (8, "uv_turnlog_8", "Turn log: obtained (を手に入れました)"),
        (8, "uv_turnlog_8", "Turn log: lost (を失いました　　)"),
        (8, "uv_turnlog_8", "Turn log: was attacked by (におそわれました)"),
        (8, "uv_turnlog_8", "Turn log: lowered trust of (の信頼を下げた　)"),
        (8, "uv_turnlog_8", "Turn log: captured (を捕らえました　)"),
        (8, "uv_turnlog_8", "Turn log: was captured (は捕まりました　)"),
        (8, "uv_turnlog_8", "Turn log: Might level up (は武力レベル上昇)"),
        (8, "uv_turnlog_8", "Turn log: Intellect level up (は知力レベル上昇)"),
        (8, "uv_turnlog_8", "Turn log: Charm level up (は魅力レベル上昇)"),
        (8, "uv_turnlog_8", "Turn log: messenger came to (に使いが来ました)"),
        (8, "uv_turnlog_8", "Turn log: arrived (がきました　　　)"),
        (8, "uv_turnlog_8", "Turn log: discovered (を発見　　　　　)"),
        (8, "uv_turnlog_8", "Turn log: departed (は去りました　　)"),
        (8, "uv_turnlog_8", "Turn log: appeared (が登場　　　　　)"),
        (8, "uv_turnlog_8", "Turn log: from Grama of (のグラーマから　)"),
        (8, "uv_turnlog_8", "Turn log: stole enemy strategy line 1 (相手の作戦をとり)"),
        (8, "uv_turnlog_8", "Turn log: stole enemy strategy line 2 (ました　　　　　)"),
        (8, "uv_turnlog_8", "Turn log: found nothing line 1 (何もみつかりませ)"),
        (8, "uv_turnlog_8", "Turn log: found nothing line 2 (んでした　　　　)"),
        (8, "uv_turnlog_8", "Turn log: nearly captured line 1 (捕まりそうになり)"),
        (8, "uv_turnlog_8", "Turn log: nearly captured line 2 (ました　　　　　)"),
    ]),
    ("data_11e49c", "uv16", 0x8011E49C, [
        (8, "uv_eventlog_8", "Event log: Bandits appeared (盗族がでました　)"),
        (8, "uv_eventlog_8", "Event log: Cattle count (家畜を　匹　　　)"),
        (8, "uv_eventlog_8", "Event log: Obtained (手に入れました　)"),
        (8, "uv_eventlog_8", "Event log: Lost (失いました　　　)"),
        (8, "uv_eventlog_8", "Event log: Obtained item (を手に入れました)"),
        (8, "uv_eventlog_8", "Event log: Captured (を捕らえました　)"),
        (8, "uv_eventlog_8", "Event log: Lowered trust (の信頼を下げた　)"),
        (8, "uv_eventlog_8", "Event log: Stole enemy strategy line 1 (相手の作戦をとり)"),
        (8, "uv_eventlog_8", "Event log: Stole enemy strategy line 2 (ました　　　　　)"),
        (8, "uv_eventlog_8", "Event log: Victory (の勝利です　　　)"),
        (8, "uv_eventlog_8", "Event log: Defeat (の敗北です　　　)"),
        (8, "uv_eventlog_8", "Event log: Recruited (を仲間にしました)"),
        (8, "uv_eventlog_8", "Event log: Departed (は去りました　　)"),
    ]),
    ("data_1280f8", "uv16", 0x801280F8, [
        (8, "uv_result_8", "Battle result: ...is victorious! (　　の勝利です！)"),
        (8, "uv_result_8", "Battle result: Fame UP! (　名声　ＵＰ！　)"),
        (8, "uv_result_8", "Battle result: Gained cattle! (家畜　　匹入手！)"),
        (8, "uv_result_8", "Battle result: Prisoner (捕虜　　　　　　)"),
        (8, "uv_result_8", "Battle result: Obtained (　を入手しました)"),
        (8, "uv_result_8", "Battle result: Might +1 UP! (武力１ＵＰ！　　)"),
        (8, "uv_result_8", "Battle result: Intellect +1 UP! (知力１ＵＰ！　　)"),
        (8, "uv_result_8", "Battle result: Charm +1 UP! (魅力１ＵＰ！　　)"),
        (8, "uv_result_8", "Battle result header: RESULT... (orig Ｒ has 1px typo 205,12)"),
        (8, "uv_result_8", "Battle result: Grama... (　グラーマが　　)"),
        (8, "uv_result_8", "Battle result: ...was wiped out (なくなりました　)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x801280F8 (　　　　　　　！)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128118 (　　　　ＵＰ！　)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128138 (　　　　　　　！)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128158 (all spaces)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128178 (all spaces)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128198 (　　１ＵＰ！　　)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x801281B8 (　　１ＵＰ！　　)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x801281D8 (　　１ＵＰ！　　)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x801281F8 (ＲＥＳＵＬＴ…　)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128218 (all spaces)"),
        (8, "uv_result_8_ovl", "Highlight overlay twin for 0x80128238 (all spaces)"),
    ]),
    ("data_145a44", "uv8", 0x80145A44, [
        (4, "uv_cancel_4", "Cancel button (取り消し)"),
    ]),
]


def ram_to_off(addr: int) -> int:
    return addr - RAM_BASE + HDR_SIZE


def load_tables(tbl_dir: Path | None = None) -> dict[str, Table]:
    base = tbl_dir or (ROOT / "tbl")
    return {
        "jp": Table.load(base / "jp.tbl"),
        "font_uv8": Table.load(base / "font_uv8.tbl"),
        "font_uv16": Table.load(base / "font_uv16.tbl"),
    }


def decode_sjis_cstr(exe: bytes, addr: int, t_jp: Table) -> tuple[str, int]:
    """Decode NUL-terminated Shift-JIS string at RAM addr via Table. Returns (text_without_end, byte_len_without_nul)."""
    off = ram_to_off(addr)
    text, used = t_jp.decode(exe, off)
    assert text.endswith("{end}"), f"missing {{end}} at {addr:#x}: {text!r}"
    return text[:-5], used - 1


def decode_sjis_fixed(exe: bytes, addr: int, byte_len: int, t_jp: Table) -> tuple[str, str]:
    """Decode fixed-length Shift-JIS field of exact byte_len via Table. Returns (readable_jp, tbl_jp)."""
    off = ram_to_off(addr)
    tbl_jp, used = t_jp.decode(exe, off, length=byte_len)
    assert used == byte_len
    readable = tbl_jp.replace("{end}", "")
    return readable, tbl_jp


def decode_uv_field(raw: bytes, fmt: str, tables: dict[str, Table]) -> tuple[str, str]:
    """Decode UV bytes via tbl.py and return (readable_jp, tbl_jp)."""
    t = tables["font_uv8" if fmt == "uv8" else "font_uv16"]
    tbl_jp, used = t.decode(raw, 0, length=len(raw))
    assert used == len(raw)
    step = 2 if fmt == "uv8" else 4
    overrides = UV8_READABLE_OVERRIDES if fmt == "uv8" else UV16_READABLE_OVERRIDES
    readable_parts: list[str] = []
    for i in range(0, len(raw), step):
        chunk = raw[i : i + step]
        if chunk in overrides:
            readable_parts.append(overrides[chunk])
        else:
            s, u = t.decode(chunk, 0, length=step)
            assert u == step
            readable_parts.append(s)
    return "".join(readable_parts), tbl_jp


def encode_entry_jp(entry: dict, tables: dict[str, Table]) -> bytes:
    """Re-encode an extracted entry's original Japanese bytes using its Table (roundtrip helper)."""
    t = tables[entry["table"]]
    src = entry.get("tbl_jp", entry["jp"])
    return t.encode(src)


def _entry(
    *,
    eid: str,
    system: str,
    table: str,
    kind: str,
    addr: str,
    raw_len: int,
    box: str,
    jp: str,
    tbl_jp: str | None = None,
    speaker: str = "",
    max_val: int = 0,
    slot: str | None = None,
    slots: list[str] | None = None,
    status: str = "todo",
    notes: str = "",
    extra: dict | None = None,
) -> dict:
    d: dict = {
        "id": eid,
        "system": system,
        "table": table,
        "kind": kind,
        "addr": addr,
    }
    if slot is not None:
        d["slot"] = slot
    if slots is not None:
        d["slots"] = slots
    d["raw_len"] = raw_len
    d["box"] = box
    d["speaker"] = speaker
    d["max"] = max_val
    d["jp"] = jp
    if tbl_jp is not None and tbl_jp != jp:
        d["tbl_jp"] = tbl_jp
    d["en"] = ""
    d["status"] = status
    d["notes"] = notes
    if extra:
        d.update(extra)
    return d


def _read_u32(exe: bytes, addr: int) -> int:
    return struct.unpack_from("<I", exe, ram_to_off(addr))[0]


def _read_u16(exe: bytes, addr: int) -> int:
    return struct.unpack_from("<H", exe, ram_to_off(addr))[0]


def _load_char_names(exe: bytes, t_jp: Table) -> list[str]:
    names: list[str] = []
    for i in range(108):
        a = 0x80126C80 + i * 26
        jp, _ = decode_sjis_fixed(exe, a, 16, t_jp)
        names.append(jp.rstrip("　"))
    return names


# The ending dialogue (0x8013346C) numbers its speakers by another list. {its id: character id}, worked out from who
# addresses whom by name in the lines themselves; Ravana (12) by elimination. Ids not here are character ids.
ENDING_SPEAKERS = {2: 3, 6: 5, 7: 6, 8: 7, 12: 8, 13: 9, 18: 15, 19: 16, 20: 17, 24: 28, 25: 29, 26: 90, 30: 91, 31: 104}


def _speaker_name(spk_id: int, char_names: list[str]) -> str:
    if 0 <= spk_id < len(char_names):
        return char_names[spk_id]
    if spk_id == 0xFFFF:
        return ""
    return f"spk_{spk_id:#x}"


def extract_all(tree_dir: Path, tables: dict[str, Table] | None = None) -> dict[str, list[dict]]:
    """Extract every text bank from an unpacked disc tree. Returns {filename: [entries]}."""
    tbls = tables or load_tables()
    t_jp = tbls["jp"]
    exe = (tree_dir / "SLPS_003.59").read_bytes()
    char_names = _load_char_names(exe, t_jp)

    out: dict[str, list[dict]] = {}

    # ---- 01_battle_bio.json: 0x801235EC..0x80123C83 (5 sub-tables, 344 slots) ----
    e01: list[dict] = []
    subtables_01 = [
        ("battle_start", 0x801235EC, 18, 4, 0, "dialogue_15x3", "Battle declaration line"),
        ("diplomacy_info", 0x80123634, 60, 8, 4, "dialogue_15x3", "Diplomacy / Grama info pair"),
        ("reinforce", 0x80123814, 30, 4, 0, "dialogue_15x3", "Reinforcement / alliance line"),
        ("season_event", 0x8012388C, 18, 8, 4, "dialogue_15x3", "Seasonal event dialogue pair"),
        ("char_bio_misc", 0x8012391C, 218, 4, 0, "dialogue_15x3", "Character bio / event / battle tip"),
    ]
    for subname, base, count, stride, poff, box, desc in subtables_01:
        for i in range(count):
            rec_addr = base + i * stride
            slot_addr = rec_addr + poff
            ptr = _read_u32(exe, slot_addr)
            jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
            spk = ""
            extra = {"subtable": subname}
            if stride == 8:
                val = _read_u32(exe, rec_addr)
                extra["pair_val"] = val
                if subname == "season_event":
                    spk = _speaker_name(val, char_names)
            e01.append(_entry(
                eid=f"t01_{slot_addr:08x}",
                system="A", table="jp", kind="ptr",
                addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
                raw_len=raw_len, box=box, speaker=spk, max_val=90,
                jp=jp, notes=f"{desc} [{i}]", extra=extra,
            ))
    out["01_battle_bio.json"] = e01

    # ---- 02_mode_setup.json: 0x8012D894..0x8012D903 (28 ptrs) + Mesha loading + Sound Test ----
    e02: list[dict] = []
    for i in range(28):
        slot_addr = 0x8012D894 + i * 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        spk = "メーシャ" if i >= 18 else ""
        note = "Friendly-fire ally complaint" if i < 18 else "Title / setup / memory card prompt"
        e02.append(_entry(
            eid=f"t02_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="dialogue_15x3", speaker=spk, max_val=90,
            jp=jp, notes=f"{note} [{i}]",
        ))
    # Direct code-ref: 0x80019018 (Mesha disc-loading, ref at 0x800D2EEC)
    jp, raw_len = decode_sjis_cstr(exe, 0x80019018, t_jp)
    e02.append(_entry(
        eid="dir_80019018",
        system="A", table="jp", kind="direct",
        addr="0x80019018", raw_len=raw_len, box="dialogue_15x3", speaker="メーシャ", max_val=90,
        jp=jp, notes="Disc loading message (direct ref at 0x800D2EEC)",
        extra={"code_refs": ["0x800D2EEC"]},
    ))
    # Direct code-ref: 0x80145984 (Sound Test message, ref at 0x8011BA30)
    jp, raw_len = decode_sjis_cstr(exe, 0x80145984, t_jp)
    e02.append(_entry(
        eid="dir_80145984",
        system="A", table="jp", kind="direct",
        addr="0x80145984", raw_len=raw_len, box="dialogue_15x3", speaker="メーシャ", max_val=raw_len,
        jp=jp, notes="Sound test / CD player message (direct ref at 0x8011BA30; speaker 0x6B = Mesha)",
        extra={"code_refs": ["0x8011BA30"]},
    ))
    out["02_mode_setup.json"] = e02

    # ---- 03_manual_tips.json: 0x8012DB78..0x8012DDBF (146) + 0x80145B40..0x80145B57 (6) ----
    e03: list[dict] = []
    for i in range(146):
        slot_addr = 0x8012DB78 + i * 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        e03.append(_entry(
            eid=f"t03_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="dialogue_15x3", speaker="メーシャ", max_val=90,
            jp=jp, notes=f"Manual / gameplay tips [{i}]",
        ))
    for i in range(6):
        slot_addr = 0x80145B40 + i * 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        e03.append(_entry(
            eid=f"t09_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="dialogue_15x3", speaker="メーシャ", max_val=90,
            jp=jp, notes=f"Battle rules tutorial [{i}]",
        ))
    out["03_manual_tips.json"] = e03

    # ---- 04_scenario_dlg.json: 0x80130B44..0x801333EB (12 scenarios, 1,301 lines) ----
    e04: list[dict] = []
    scen_ptrs = [_read_u32(exe, 0x801333EC + i * 4) for i in range(12)] + [0x801333EC]
    scen_names = [f"scenario_{i}" for i in range(1, 7)] + [f"ura_{i}" for i in range(1, 7)]
    for s_idx in range(12):
        lo, hi = scen_ptrs[s_idx], scen_ptrs[s_idx + 1]
        sname = scen_names[s_idx]
        count = (hi - lo) // 8
        for i in range(count):
            rec = lo + i * 8
            spk_id = _read_u32(exe, rec)
            slot_addr = rec + 4
            ptr = _read_u32(exe, slot_addr)
            jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
            e04.append(_entry(
                eid=f"t04_{slot_addr:08x}",
                system="A", table="jp", kind="ptr",
                addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
                raw_len=raw_len, box="dialogue_16x3",
                speaker=_speaker_name(spk_id, char_names), max_val=96,
                jp=jp, notes=f"{sname} line {i + 1}/{count}",
                extra={"scene": sname, "speaker_id": spk_id},
            ))
    out["04_scenario_dlg.json"] = e04

    # ---- 05_battle_dlg.json: 0x8013346C..0x80133B6B (224 lines) ----
    e05: list[dict] = []
    for i in range(224):
        rec = 0x8013346C + i * 8
        spk_id = _read_u32(exe, rec)
        slot_addr = rec + 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        e05.append(_entry(
            eid=f"t05_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="dialogue_16x3",
            speaker=_speaker_name(ENDING_SPEAKERS.get(spk_id, spk_id), char_names), max_val=96,
            jp=jp, notes=f"Battle / boss dialogue [{i}]",
            extra={"speaker_id": spk_id},
        ))
    out["05_battle_dlg.json"] = e05

    # ---- 06_season_chapters.json: 32 season intros + 6 chapter cards + 29 color-prefixed cutscenes ----
    e06: list[dict] = []
    for i in range(32):
        slot_addr = 0x80133D6C + i * 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        e06.append(_entry(
            eid=f"t06_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="dialogue_15x3", speaker="", max_val=90,
            jp=jp, notes=f"Season narration intro [{i}]",
        ))
    for i in range(6):
        slot_addr = 0x80145C08 + i * 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        e06.append(_entry(
            eid=f"t10_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="chapter_card", speaker="", max_val=96,
            jp=jp, notes=f"Chapter {i + 1} title card",
        ))
    for i in range(29):
        rec = 0x8001BED4 + i * 92
        clut = exe[ram_to_off(rec)]
        assert exe[ram_to_off(rec + 91)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec + 1, 90, t_jp)
        e06.append(_entry(
            eid=f"cut_{rec:08x}",
            system="A", table="jp", kind="cutscene_clut",
            addr=f"0x{rec + 1:08X}", raw_len=90, box="dialogue_cutscene",
            speaker="", max_val=90, jp=jp, tbl_jp=tbl_jp,
            notes=f"Color-prefixed cutscene [{i}] (rec 0x{rec:08X}, clut=0x{clut:02X}; preserve byte 0!)",
            extra={"rec_addr": f"0x{rec:08X}", "clut": clut},
        ))
    out["06_season_chapters.json"] = e06

    # ---- 07_sys_items_save.json: 41 sys help + 8 library templates + 24 item/save + 4 memcard + 10 advice + banner + blank ----
    e07: list[dict] = []
    for i in range(41):
        slot_addr = 0x80134044 + i * 4
        ptr = _read_u32(exe, slot_addr)
        jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
        e07.append(_entry(
            eid=f"t07_{slot_addr:08x}",
            system="A", table="jp", kind="ptr",
            addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
            raw_len=raw_len, box="dialogue_15x3", speaker="メーシャ", max_val=90,
            jp=jp, notes=f"System / management menu help [{i}]",
        ))
    for i in range(8):
        rec = 0x80033DEC + i * 94
        pre_u16 = _read_u16(exe, rec)
        assert exe[ram_to_off(rec + 92)] == 0 and exe[ram_to_off(rec + 93)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec + 2, 90, t_jp)
        note = (f"Event Library condition template [{i}] (u16 prefix=0x{pre_u16:04X}; dynamic No/names inserted)"
                if i < 7 else "Event Library book color legend (u16 prefix=0x0000)")
        e07.append(_entry(
            eid=f"lib_{rec:08x}",
            system="A", table="jp", kind="lib_tpl",
            addr=f"0x{rec + 2:08X}", raw_len=90, box="dialogue_15x3",
            speaker="メーシャ", max_val=90, jp=jp, tbl_jp=tbl_jp,
            notes=note, extra={"rec_addr": f"0x{rec:08X}", "prefix_u16": pre_u16},
        ))
    for i in range(24):
        rec = 0x801340E8 + i * 91
        assert exe[ram_to_off(rec + 90)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 90, t_jp)
        note = f"Item description [{i}]" if i < 20 else f"Save-slot info template [{i - 20}] (dynamic numbers/party)"
        box = "item_desc" if i < 20 else "save_slot_tpl"
        e07.append(_entry(
            eid=f"desc_{rec:08x}",
            system="A", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=90, box=box,
            speaker="", max_val=90, jp=jp, tbl_jp=tbl_jp, notes=note,
        ))
    for idx, (rec, desc) in enumerate([
        (0x80134B28, "Placeholder question marks (64B) for uninitialized save slot"),
        (0x80134B94, "PS1 Memory Card BIOS title template: No Scenario (BIOS renders Shift-JIS!)"),
        (0x80134BD5, "PS1 Memory Card BIOS title template: Normal Scenario (BIOS renders Shift-JIS!)"),
        (0x80134C16, "PS1 Memory Card BIOS title template: Ura Scenario (BIOS renders Shift-JIS!)"),
    ]):
        assert exe[ram_to_off(rec + 64)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 64, t_jp)
        e07.append(_entry(
            eid=f"mc_{rec:08x}",
            system="A", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=64, box="memcard_title",
            speaker="", max_val=64, jp=jp, tbl_jp=tbl_jp,
            status="data" if idx == 0 else "todo",
            notes=desc,
        ))
    # 10 diplomacy/advice records right after SERIF0 RAM buffer (0x80123244..0x801235EB)
    for i in range(2):
        rec = 0x80123244 + i * 91
        assert exe[ram_to_off(rec + 90)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 90, t_jp)
        e07.append(_entry(
            eid=f"adv_{rec:08x}",
            system="A", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=90, box="dialogue_15x3",
            speaker="", max_val=90, jp=jp, tbl_jp=tbl_jp,
            notes=f"Alliance advice message [{i}] (stride 91, ref at 0x80065428)",
        ))
    for i in range(8):
        rec = 0x801232FC + i * 94
        hdr = exe[ram_to_off(rec) : ram_to_off(rec) + 3]
        assert exe[ram_to_off(rec + 93)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec + 3, 90, t_jp)
        e07.append(_entry(
            eid=f"adv_{rec:08x}",
            system="A", table="jp", kind="serif",
            addr=f"0x{rec + 3:08X}", raw_len=90, box="dialogue_15x3",
            speaker="", max_val=90, jp=jp, tbl_jp=tbl_jp,
            notes=f"Diplomacy / trade / prisoner advice [{i}] (stride 94, hdr={hdr.hex().upper()}, ref at 0x80064D70)",
            extra={"rec_addr": f"0x{rec:08X}", "hdr": hdr.hex().upper()},
        ))
    # Grama-destroyed banner (0x8012DB5C, 6x2 via 0x800D972C)
    jp, raw_len = decode_sjis_cstr(exe, 0x8012DB5C, t_jp)
    e07.append(_entry(
        eid="dir_8012db5c",
        system="A", table="jp", kind="direct",
        addr="0x8012DB5C", raw_len=raw_len, box="banner_6x2",
        speaker="", max_val=raw_len, jp=jp,
        notes="Grama destroyed banner (6x2 BIOS kanji at 0x800D972C)",
        extra={"code_refs": ["0x800D96FC"]},
    ))
    # Blank 45-space clear buffer (0x801283B8, ref at 0x800C74B8) — marked data so never translated
    jp, raw_len = decode_sjis_cstr(exe, 0x801283B8, t_jp)
    e07.append(_entry(
        eid="data_801283b8",
        system="A", table="jp", kind="direct",
        addr="0x801283B8", raw_len=raw_len, box="blank_clear",
        speaker="", max_val=raw_len, jp=jp, status="data",
        notes="45 fullwidth spaces used to clear dialogue box VRAM (ref at 0x800C74B8); keep blank",
    ))
    out["07_sys_items_save.json"] = e07

    # ---- 08_pair_events.json: 527 Event Library pair conversations (3,142 lines) ----
    e08: list[dict] = []
    for ev_idx in range(527):
        hdr_addr = 0x8013AE98 + ev_idx * 20
        c1, c2, cond, _u1, _u2, _u3, count, lines_ptr = struct.unpack_from("<HHHHHHII", exe, ram_to_off(hdr_addr))
        pair_label = f"{_speaker_name(c1, char_names)} & {_speaker_name(c2, char_names)}"
        for line_idx in range(count):
            rec = lines_ptr + line_idx * 8
            spk_id = _read_u32(exe, rec)
            slot_addr = rec + 4
            ptr = _read_u32(exe, slot_addr)
            jp, raw_len = decode_sjis_cstr(exe, ptr, t_jp)
            e08.append(_entry(
                eid=f"t08_{slot_addr:08x}",
                system="A", table="jp", kind="ptr",
                addr=f"0x{ptr:08X}", slot=f"0x{slot_addr:08X}",
                raw_len=raw_len, box="dialogue_16x3",
                speaker=_speaker_name(spk_id, char_names), max_val=96,
                jp=jp,
                notes=f"Event #{ev_idx + 1:03d} ({pair_label}, cond={cond}) line {line_idx + 1}/{count}",
                extra={"event_id": ev_idx + 1, "pair": [c1, c2], "cond": cond, "speaker_id": spk_id},
            ))
    out["08_pair_events.json"] = e08

    # ---- 09_serif.json: SERIF0..6.MDF (7 x 144) + RAM 0x8011FD64 (144), deduped by exact (hdr, body) ----
    serif_seen: dict[tuple[bytes, bytes], dict] = {}
    serif_list: list[dict] = []
    sources: list[tuple[str, bytes]] = []
    for s_idx in range(7):
        sources.append((f"SERIF{s_idx}", (tree_dir / "SERIF" / f"SERIF{s_idx}.MDF").read_bytes()))
    sources.append(("RAM_8011FD64", exe[ram_to_off(0x8011FD64) : ram_to_off(0x8011FD64) + 144 * 94]))

    for src_name, blob in sources:
        assert len(blob) == 144 * 94
        for r in range(144):
            rec = blob[r * 94 : (r + 1) * 94]
            hdr = rec[:3]
            body = rec[3:93]
            assert rec[93] == 0
            slot_tag = f"{src_name}:{r:03d}"
            key = (hdr, body)
            if key in serif_seen:
                serif_seen[key]["slots"].append(slot_tag)
                continue
            tbl_jp, used = t_jp.decode(body, 0, length=90)
            assert used == 90
            jp = tbl_jp.replace("{end}", "")
            eid = (f"serif_ram_{r:03d}" if src_name == "RAM_8011FD64"
                   else f"serif_{src_name[-1]}_{r:03d}")
            addr = (f"0x{0x8011FD64 + r * 94 + 3:08X}" if src_name == "RAM_8011FD64"
                    else f"{src_name}.MDF+0x{r * 94 + 3:04X}")
            ins_offs = [b for b in hdr if b != 0xFF]
            note = (f"SERIF banter (hdr={hdr.hex().upper()}, dynamic name cols={ins_offs})"
                    if ins_offs else f"SERIF banter (hdr={hdr.hex().upper()})")
            entry = _entry(
                eid=eid, system="A", table="jp", kind="serif",
                addr=addr, slots=[slot_tag], raw_len=90, box="serif_15x3",
                speaker="", max_val=90, jp=jp, tbl_jp=tbl_jp, notes=note,
                extra={"hdr": hdr.hex().upper()},
            )
            serif_seen[key] = entry
            serif_list.append(entry)
    out["09_serif.json"] = serif_list

    # ---- 10_names_menus_sjis.json: System B (0x800A1D1C Shift-JIS sprite strings) ----
    e10: list[dict] = []
    # 108 character names (0x80126C80, stride 26: 16B SJIS + NUL + 9B stats)
    for i in range(108):
        rec = 0x80126C80 + i * 26
        assert exe[ram_to_off(rec + 16)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 16, t_jp)
        e10.append(_entry(
            eid=f"char_{i:03d}", system="B", table="jp", kind="char_name",
            addr=f"0x{rec:08X}", raw_len=16, box="char_name_16b",
            speaker="", max_val=16, jp=jp, tbl_jp=tbl_jp,
            notes=f"Character #{i:03d} name (stride 26; preserve bytes +17..+25 stats!)",
            extra={"char_id": i},
        ))
    # 20 item names (0x80127AB8, stride 18: 16B SJIS + NUL + 1B flag)
    for i in range(20):
        rec = 0x80127AB8 + i * 18
        assert exe[ram_to_off(rec + 16)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 16, t_jp)
        e10.append(_entry(
            eid=f"item_sjis_{i:02d}", system="B", table="jp", kind="item_name",
            addr=f"0x{rec:08X}", raw_len=16, box="item_name_16b",
            speaker="", max_val=16, jp=jp, tbl_jp=tbl_jp,
            notes=f"Item #{i:02d} Shift-JIS name (stride 18; preserve byte +17 flag!)",
            extra={"item_id": i},
        ))
    # Party headers (0x80018644: 3 strings, stride 9 = 8B + NUL)
    for i, note in enumerate(["Party header: Grama", "Party header: Member", "Party header: Color"]):
        rec = 0x80018644 + i * 9
        assert exe[ram_to_off(rec + 8)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 8, t_jp)
        e10.append(_entry(
            eid=f"hdr_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=8, box="party_hdr_8b",
            speaker="", max_val=8, jp=jp, tbl_jp=tbl_jp, notes=note,
        ))
    # Cast header (0x8002F370, 16B + NUL, ref at 0x800E9B44)
    jp, tbl_jp = decode_sjis_fixed(exe, 0x8002F370, 16, t_jp)
    assert exe[ram_to_off(0x8002F380)] == 0
    e10.append(_entry(
        eid="cast_8002f370", system="B", table="jp", kind="fixed",
        addr="0x8002F370", raw_len=16, box="cast_hdr_16b",
        speaker="", max_val=16, jp=jp, tbl_jp=tbl_jp,
        notes="Ending cast roll header (キャスト; ref at 0x800E9B44)",
    ))
    # Save / Load / None (0x800341E0, 0x800341E7, 0x800341F0)
    for rec, ln, box, note in [
        (0x800341E0, 6, "mem_btn_6b", "Memory menu: Save (セーブ)"),
        (0x800341E7, 6, "mem_btn_6b", "Memory menu: Load (ロード)"),
        (0x800341F0, 16, "none_16b", "Empty item/slot label: None (なし)"),
    ]:
        assert exe[ram_to_off(rec + ln)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, ln, t_jp)
        e10.append(_entry(
            eid=f"sysb_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=ln, box=box,
            speaker="", max_val=ln, jp=jp, tbl_jp=tbl_jp, notes=note,
        ))
    # Battle combo / effect banners (0x801284B4: 4 x 29B, 0x80128528: 5 x 43B)
    for i in range(4):
        rec = 0x801284B4 + i * 29
        assert exe[ram_to_off(rec + 28)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 28, t_jp)
        e10.append(_entry(
            eid=f"combo_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=28, box="battle_combo_28b",
            speaker="", max_val=28, jp=jp, tbl_jp=tbl_jp,
            notes=f"Battle effect banner [{i}] (fullwidth English; keep or convert cleanly)",
        ))
    for i in range(5):
        rec = 0x80128528 + i * 43
        assert exe[ram_to_off(rec + 42)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 42, t_jp)
        e10.append(_entry(
            eid=f"combo_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=42, box="battle_combo_42b",
            speaker="", max_val=42, jp=jp, tbl_jp=tbl_jp,
            notes=f"Battle bonus PTS banner [{i}] (fullwidth English; dynamic numbers in blanks)",
        ))
    # Title mode menu (0x8012D904, 3 x 15B)
    for i, label in enumerate(["Continue", "Start", "No Scenario"]):
        rec = 0x8012D904 + i * 15
        assert exe[ram_to_off(rec + 14)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 14, t_jp)
        e10.append(_entry(
            eid=f"mode_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=14, box="title_mode_14b",
            speaker="", max_val=14, jp=jp, tbl_jp=tbl_jp,
            notes=f"Title mode menu [{i}]: {label}",
        ))
    # Controller labels (0x8012D934, 11 x 19B) + highlight overlay twin (0x8012DA05, 11 x 19B)
    for i in range(22):
        rec = 0x8012D934 + i * 19
        assert exe[ram_to_off(rec + 18)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 18, t_jp)
        is_ovl = i >= 11
        e10.append(_entry(
            eid=f"ctrl_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=18,
            box="ctrl_label_18b_ovl" if is_ovl else "ctrl_label_18b",
            speaker="", max_val=18, jp=jp, tbl_jp=tbl_jp,
            notes=(f"Controller label overlay twin [{i - 11}] (drawn over 0x{0x8012D934 + (i - 11)*19:08X})"
                   if is_ovl else f"Controller label [{i}]"),
        ))
    # Scenario labels (0x8012DAD8, 6 x 11B) + highlight overlay twin (0x8012DB1A, 6 x 11B)
    for i in range(12):
        rec = 0x8012DAD8 + i * 11
        assert exe[ram_to_off(rec + 10)] == 0
        jp, tbl_jp = decode_sjis_fixed(exe, rec, 10, t_jp)
        is_ovl = i >= 6
        e10.append(_entry(
            eid=f"scen_{rec:08x}", system="B", table="jp", kind="fixed",
            addr=f"0x{rec:08X}", raw_len=10,
            box="scen_label_10b_ovl" if is_ovl else "scen_label_10b",
            speaker="", max_val=10, jp=jp, tbl_jp=tbl_jp,
            notes=(f"Scenario label overlay twin [{i - 6}] (drawn over 0x{0x8012DAD8 + (i - 6)*11:08X})"
                   if is_ovl else f"Scenario select label [{i + 1}]"),
        ))
    out["10_names_menus_sjis.json"] = e10

    # ---- 11_ui_uv_labels.json: System C (MAIN/FONT.TIM UV-coordinate UI label tables) ----
    e11: list[dict] = []
    # Fixed-stride UV blocks
    for bname, fmt, start_ram, recs in UV_BLOCKS:
        step = 2 if fmt == "uv8" else 4
        tname = "font_uv8" if fmt == "uv8" else "font_uv16"
        pos = start_ram
        for idx, (ccnt, box, note) in enumerate(recs):
            blen = ccnt * step
            raw = exe[ram_to_off(pos) : ram_to_off(pos) + blen]
            jp, tbl_jp = decode_uv_field(raw, fmt, tbls)
            is_blank = not jp.replace("　", "")
            e11.append(_entry(
                eid=f"uv_{pos:08x}",
                system="C", table=tname, kind=fmt,
                addr=f"0x{pos:08X}", raw_len=blen, box=box,
                speaker="", max_val=ccnt, jp=jp, tbl_jp=tbl_jp,
                status="data" if is_blank else "todo",
                notes=f"{bname}[{idx}]: {note}",
                extra={"block": bname, "chars": ccnt},
            ))
            pos += blen

    # 13 length-prefixed u16 popups at 0x8011D800 (stride 42: u16 len + 10 * u16(u,v))
    for i in range(13):
        rec = 0x8011D800 + i * 42
        ln = _read_u16(exe, rec)
        raw = exe[ram_to_off(rec + 2) : ram_to_off(rec + 42)]
        jp, tbl_jp = decode_uv_field(raw, "uv16", tbls)
        e11.append(_entry(
            eid=f"uv_popup_{rec:08x}",
            system="C", table="font_uv16", kind="uv16_len",
            addr=f"0x{rec + 2:08X}", raw_len=40, box="uv_popup_10",
            speaker="", max_val=10, jp=jp, tbl_jp=tbl_jp,
            notes=f"Popup prompt [{i}] (u16 len={ln}, 10 UV cells max)",
            extra={"rec_addr": f"0x{rec:08X}", "disp_len": ln, "chars": 10},
        ))

    # 20 length-prefixed u8 item names at 0x801263CC (stride 17: u8 len + 8 * u8(u,v))
    for i in range(20):
        rec = 0x801263CC + i * 17
        ln = exe[ram_to_off(rec)]
        raw = exe[ram_to_off(rec + 1) : ram_to_off(rec + 17)]
        jp, tbl_jp = decode_uv_field(raw, "uv8", tbls)
        e11.append(_entry(
            eid=f"uv_item_{i:02d}",
            system="C", table="font_uv8", kind="uv8_len",
            addr=f"0x{rec + 1:08X}", raw_len=16, box="uv_item_8",
            speaker="", max_val=8, jp=jp, tbl_jp=tbl_jp,
            notes=f"Item #{i:02d} UV name (u8 len={ln}, 8 UV cells max; matches item_sjis_{i:02d})",
            extra={"rec_addr": f"0x{rec:08X}", "disp_len": ln, "chars": 8, "item_id": i},
        ))
    out["11_ui_uv_labels.json"] = e11

    return out


def write_scripts(
    extracted: dict[str, list[dict]],
    out_dir: Path,
    *,
    force: bool = False,
    update_jp: bool = False,
) -> None:
    """Write extracted JSON files into out_dir, never clobbering existing English without --force."""
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = [out_dir / name for name in extracted if (out_dir / name).exists()]
    if existing and not force and not update_jp:
        names = ", ".join(p.name for p in existing[:5])
        sys.exit(
            f"refusing to overwrite {len(existing)} existing script file(s) ({names}); "
            "pass --update-jp to refresh jp while keeping en, or --force to overwrite"
        )

    for fname, entries in extracted.items():
        path = out_dir / fname
        if update_jp and path.exists():
            old_list = json.loads(path.read_text(encoding="utf-8"))
            old_by_id = {e["id"]: e for e in old_list}
            for e in entries:
                if e["id"] in old_by_id:
                    old = old_by_id[e["id"]]
                    if old.get("en"):
                        e["en"] = old["en"]
                    if old.get("status") and old["status"] != "todo":
                        e["status"] = old["status"]
        path.write_text(
            json.dumps(entries, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE, help="unpacked disc tree (default: work/disc/tree)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output script directory (default: script/)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="overwrite existing script files (clobbers en)")
    mode.add_argument("--update-jp", action="store_true", help="refresh jp/metadata while preserving existing en")
    args = ap.parse_args(argv)

    check_rom.check()
    tree_dir = args.tree
    if not (tree_dir / "SLPS_003.59").is_file():
        with tempfile.TemporaryDirectory(prefix="extract_", dir=ROOT / "work") as tmp:
            unpacked_tree, _ = disc_build.unpack_disc(disc_build.ORIG_CUE, Path(tmp))
            extracted = extract_all(unpacked_tree)
            write_scripts(extracted, args.out, force=args.force, update_jp=args.update_jp)
    else:
        extracted = extract_all(tree_dir)
        write_scripts(extracted, args.out, force=args.force, update_jp=args.update_jp)

    total = sum(len(v) for v in extracted.values())
    print(f"extracted {total} entries across {len(extracted)} files into {args.out}")
    for fname, entries in extracted.items():
        print(f"  {fname:28s}: {len(entries):4d} entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
