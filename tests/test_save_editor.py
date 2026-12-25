"""Unit tests for tools/debug/save.py (PS1 memory card save editor)."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "debug"))
import save as save_ed


def _make_synthetic_card() -> bytearray:
    card = bytearray(save_ed.MCD_SIZE)
    card[0:2] = b"MC"
    # Directory frame 1 (block 1)
    d1 = save_ed.FRAME_SIZE
    struct.pack_into("<IIH", card, d1, 0x51, 0x2000, 0xFFFF)
    name = b"BISLPS-00359PURANAD0"
    card[d1 + 0x0A : d1 + 0x0A + len(name)] = name
    # Block 1 SC header + minimal payload
    b1 = save_ed.BLOCK_SIZE
    card[b1 : b1 + 4] = b"SC\x13\x01"
    p = b1 + save_ed.PAYLOAD_OFFSET
    struct.pack_into("<Hhh", card, p + save_ed.OFF_GLOBAL, 0xFF83, 0, 0)
    struct.pack_into("<h", card, p + save_ed.OFF_GLOBAL + 0x2C, 0)
    g0 = p + save_ed.OFF_GRAMAS
    card[g0 + 2 : g0 + 7] = bytes([0, 13, 27, 0xFF, 0xFF])
    card[g0 + 0x1F] = 20
    card[g0 + 0x20] = 22
    save_ed.fix_mc_xors(card)
    return card


def test_edit_save_roundtrip_and_xors(tmp_path):
    src = tmp_path / "base.mcd"
    dst = tmp_path / "edited.mcd"
    src.write_bytes(_make_synthetic_card())
    assert save_ed.verify_mc_xors(src.read_bytes())

    info = save_ed.edit_save(
        src,
        dst,
        mode=1,
        scenario=2,
        turn=12,
        fame=99,
        livestock=99,
        items=0xFFFF,
        members=[0, 13, 27, 1, 2],
        max_stats=True,
        library=2,
    )
    out = dst.read_bytes()
    assert len(out) == save_ed.MCD_SIZE
    assert save_ed.verify_mc_xors(out)
    assert info["mode"] == 1
    assert info["scenario"] == 2
    assert info["turn"] == 12
    assert info["p1_fame"] == 99
    assert info["p1_livestock"] == 99
    assert info["p1_items"] == 0xFFFF
    assert info["p1_members"] == [0, 13, 27, 1, 2]
    assert info["library_unlocked"] == 527
