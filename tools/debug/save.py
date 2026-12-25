"""PS1 Memory Card save editor for Meru Purana (SLPS-00359).

Starts from a real game-written .mcd card (e.g. work/saves/base.mcd), edits fields inside
the BISLPS-00359PURANAD<slot> block (global state, scenario/mode, clan fame/livestock/items/members,
character stats, Event Library unlocks), and recomputes all PS1 Memory Card Block 0 frame XORs.

Usage:
    python -X utf8 tools/debug/save.py info work/saves/base.mcd
    python -X utf8 tools/debug/save.py edit work/saves/base.mcd work/saves/test_stress.mcd \\
        --fame 99 --livestock 99 --items all --members 0,13,27,1,2 --max-stats --library 2
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

MCD_SIZE = 128 * 1024
BLOCK_SIZE = 0x2000
FRAME_SIZE = 0x80
PAYLOAD_OFFSET = 0x200
PAYLOAD_SIZE = 0x1100

OFF_GLOBAL = 0x0000
OFF_GRAMAS = 0x012C
GRAMA_STRIDE = 52
GRAMA_COUNT = 26
OFF_CHARS = 0x0674
CHAR_STRIDE = 10
CHAR_COUNT = 108
OFF_LIBRARY = 0x0AAC
LIBRARY_COUNT = 527


def fix_mc_xors(card: bytearray) -> None:
    """Recompute byte 0x7F XOR checksum for frames 0..15 in PS1 Memory Card Block 0."""
    for frame in range(16):
        base = frame * FRAME_SIZE
        xor = 0
        for b in card[base : base + FRAME_SIZE - 1]:
            xor ^= b
        card[base + FRAME_SIZE - 1] = xor


def verify_mc_xors(card: bytes | bytearray) -> bool:
    for frame in range(16):
        base = frame * FRAME_SIZE
        xor = 0
        for b in card[base : base + FRAME_SIZE - 1]:
            xor ^= b
        if xor != card[base + FRAME_SIZE - 1]:
            return False
    return True


def find_save_blocks(card: bytes | bytearray) -> list[tuple[int, str]]:
    """Return list of (block_index 1..15, filename) for Meru Purana saves on the card."""
    found: list[tuple[int, str]] = []
    for blk in range(1, 16):
        dir_off = blk * FRAME_SIZE
        state = struct.unpack_from("<I", card, dir_off)[0]
        if state == 0x51:
            name = card[dir_off + 0x0A : dir_off + 0x0A + 20].split(b"\x00", 1)[0].decode("ascii", "replace")
            if name.startswith("BISLPS-00359PURANAD"):
                found.append((blk, name))
    return found


def payload_slice(card: bytearray, block: int) -> int:
    return block * BLOCK_SIZE + PAYLOAD_OFFSET


def read_info(card: bytes | bytearray, block: int) -> dict:
    blk_off = block * BLOCK_SIZE
    title = card[blk_off + 4 : blk_off + 68].split(b"\x00", 1)[0].decode("cp932", "replace")
    p = blk_off + PAYLOAD_OFFSET
    flags, mode, scen = struct.unpack_from("<Hhh", card, p + OFF_GLOBAL)
    turn, = struct.unpack_from("<I", card, p + OFF_GLOBAL + 0x08)
    pc, = struct.unpack_from("<h", card, p + OFF_GLOBAL + 0x0C)
    cur_g, cnt_g = struct.unpack_from("<hh", card, p + OFF_GLOBAL + 0x18)
    ctrls = list(struct.unpack_from("<8h", card, p + OFF_GLOBAL + 0x1C))
    gramas = list(struct.unpack_from("<8h", card, p + OFF_GLOBAL + 0x2C))
    g0_off = p + OFF_GRAMAS + (gramas[0] if gramas[0] >= 0 else 0) * GRAMA_STRIDE
    members = list(card[g0_off + 2 : g0_off + 7])
    fame = card[g0_off + 0x1F]
    livestock = card[g0_off + 0x20]
    items, = struct.unpack_from("<H", card, g0_off + 0x22)
    lib_seen = sum(1 for b in card[p + OFF_LIBRARY : p + OFF_LIBRARY + LIBRARY_COUNT] if b > 0)
    return {
        "block": block,
        "title": title,
        "flags": flags,
        "mode": mode,
        "scenario": scen,
        "turn": turn,
        "pc": pc,
        "cur_grama": cur_g,
        "grama_count": cnt_g,
        "controllers": ctrls,
        "grama_ids": gramas,
        "p1_members": members,
        "p1_fame": fame,
        "p1_livestock": livestock,
        "p1_items": items,
        "library_unlocked": lib_seen,
    }


def edit_save(
    src_path: str | Path,
    dst_path: str | Path,
    *,
    slot_block: int | None = None,
    mode: int | None = None,
    scenario: int | None = None,
    turn: int | None = None,
    pc: int | None = None,
    flags: int | None = None,
    fame: int | None = None,
    livestock: int | None = None,
    items: int | None = None,
    members: list[int] | None = None,
    max_stats: bool = False,
    library: int | None = None,
) -> dict:
    raw = Path(src_path).read_bytes()
    if len(raw) != MCD_SIZE:
        raise ValueError(f"{src_path}: expected {MCD_SIZE}-byte PS1 .mcd, got {len(raw)}")
    card = bytearray(raw)
    blocks = find_save_blocks(card)
    if not blocks:
        raise ValueError(f"{src_path}: no BISLPS-00359PURANAD* save found")
    blk = slot_block if slot_block is not None else blocks[0][0]
    p = payload_slice(card, blk)

    if flags is not None:
        struct.pack_into("<H", card, p + OFF_GLOBAL + 0x00, flags & 0xFFFF)
    if mode is not None:
        struct.pack_into("<h", card, p + OFF_GLOBAL + 0x02, mode)
    if scenario is not None:
        struct.pack_into("<h", card, p + OFF_GLOBAL + 0x04, scenario)
    if turn is not None:
        struct.pack_into("<I", card, p + OFF_GLOBAL + 0x08, turn)
    if pc is not None:
        struct.pack_into("<h", card, p + OFF_GLOBAL + 0x0C, pc)

    g0_id = struct.unpack_from("<h", card, p + OFF_GLOBAL + 0x2C)[0]
    if g0_id < 0 or g0_id >= GRAMA_COUNT:
        g0_id = 0
    g0 = p + OFF_GRAMAS + g0_id * GRAMA_STRIDE

    if fame is not None:
        card[g0 + 0x1F] = max(0, min(255, fame))
    if livestock is not None:
        card[g0 + 0x20] = max(0, min(255, livestock))
    if items is not None:
        struct.pack_into("<H", card, g0 + 0x22, items & 0xFFFF)
    if members is not None:
        if len(members) > 5:
            raise ValueError("members: at most 5 character IDs")
        padded = list(members) + [0xFF] * (5 - len(members))
        for i, cid in enumerate(padded):
            card[g0 + 2 + i] = cid & 0xFF
    if max_stats:
        for i in range(5):
            cid = card[g0 + 2 + i]
            if cid < CHAR_COUNT:
                c_off = p + OFF_CHARS + cid * CHAR_STRIDE
                struct.pack_into("<H", card, c_off + 0, 999)
                card[c_off + 2] = 9   # Str bonus
                card[c_off + 3] = 9   # Int bonus
                card[c_off + 4] = 9   # Chm bonus
                card[c_off + 5] = 20  # Base vitality
    if library is not None:
        val = max(0, min(2, library))
        for i in range(LIBRARY_COUNT):
            card[p + OFF_LIBRARY + i] = val

    fix_mc_xors(card)
    out = Path(dst_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(card)
    return read_info(card, blk)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info", help="Print fields of every Meru Purana save on a .mcd card")
    p_info.add_argument("mcd")

    p_edit = sub.add_parser("edit", help="Copy a base .mcd and edit fields")
    p_edit.add_argument("src", help="Game-written base .mcd")
    p_edit.add_argument("dst", help="Output .mcd")
    p_edit.add_argument("--block", type=int, default=None, help="MC block 1..15 (default: first Meru Purana save)")
    p_edit.add_argument("--mode", type=int, choices=[0, 1, 2], help="0=No Scenario, 1=Normal, 2=Ura")
    p_edit.add_argument("--scenario", type=int, help="Scenario index 0..11")
    p_edit.add_argument("--turn", type=int, help="Turn counter")
    p_edit.add_argument("--pc", type=int, help="Scenario script PC")
    p_edit.add_argument("--flags", type=lambda s: int(s, 0), help="Global flags u16 (e.g. 0xFF83)")
    p_edit.add_argument("--fame", type=int, help="Player 1 fame (0..255)")
    p_edit.add_argument("--livestock", type=int, help="Player 1 livestock (0..255)")
    p_edit.add_argument("--items", help="Hex bitmask (e.g. 0xFFFFF) or 'all'")
    p_edit.add_argument("--members", help="Comma-separated character IDs (up to 5, e.g. 0,13,27,1,2)")
    p_edit.add_argument("--max-stats", action="store_true", help="Max stats for all Player 1 party members")
    p_edit.add_argument("--library", type=int, choices=[0, 1, 2], help="Set all 527 Event Library flags")

    a = ap.parse_args(argv)
    if a.cmd == "info":
        raw = Path(a.mcd).read_bytes()
        print(f"card: {a.mcd} ({len(raw)} B, xor_ok={verify_mc_xors(raw)})")
        for blk, name in find_save_blocks(raw):
            info = read_info(raw, blk)
            print(f"  block {blk}: {name} | title={info['title']!r}")
            print(f"    flags=0x{info['flags']:04X} mode={info['mode']} scenario={info['scenario']} turn={info['turn']} pc={info['pc']}")
            print(f"    p1: fame={info['p1_fame']} livestock={info['p1_livestock']} items=0x{info['p1_items']:05X} members={info['p1_members']} lib={info['library_unlocked']}/527")
        return 0

    items_val = None
    if a.items is not None:
        items_val = 0xFFFF if a.items.lower() == "all" else int(a.items, 0)
    members_val = None
    if a.members is not None:
        members_val = [int(x.strip(), 0) for x in a.members.split(",") if x.strip()]

    info = edit_save(
        a.src,
        a.dst,
        slot_block=a.block,
        mode=a.mode,
        scenario=a.scenario,
        turn=a.turn,
        pc=a.pc,
        flags=a.flags,
        fame=a.fame,
        livestock=a.livestock,
        items=items_val,
        members=members_val,
        max_stats=a.max_stats,
        library=a.library,
    )
    print(f"wrote {a.dst} (block {info['block']}): mode={info['mode']} scen={info['scenario']} "
          f"fame={info['p1_fame']} livestock={info['p1_livestock']} items=0x{info['p1_items']:05X} "
          f"members={info['p1_members']} lib={info['library_unlocked']}/527")
    return 0


if __name__ == "__main__":
    sys.exit(main())
