"""System A text layout, shared by insert.py (build), batches.py (lint) and export_boxes.py (width gate).

script/*.json keeps `en` as a paragraph; lay() breaks it into the box's lines at build time. A typed "\\n" (the two
characters) forces a break. view_jp() is the Japanese as translators see it: the names the game writes into a line
shown as {name}, row padding as " / ".
"""
from __future__ import annotations

import re

import fonts

BOX = {b: (240, 3) for b in ("dialogue_15x3", "dialogue_16x3", "dialogue_cutscene", "chapter_card", "item_desc", "serif_15x3")}
NAME_PX = 88  # widest name or item the game can write in ("Aquamarine Cuff" is 86 px)
ORPHAN_PX = 40
PLACE = re.compile(r"\{[a-z0-9]+\}")

# Byte offsets at which 0x800F7ED0..0x800F8584 writes 16-byte names straight into these pointer-table strings
FIXED_SLOTS = {
    "t07_80134054": {"name": 0x0C},
    "t07_80134058": {"name": 0x00},
    "t07_80134064": {"name": 0x08},
    "t07_80134084": {"item": 0x06, "name": 0x2C},
    "t07_80134088": {"item": 0x00, "name": 0x22},
}


def pair_slot(entry: dict) -> str | None:
    """t01 diplomacy lines carry the name's char offset beside the pointer (slot-4); 0xFFFF = no name."""
    if entry.get("subtable") != "diplomacy_info" or entry.get("pair_val", 0xFFFF) == 0xFFFF:
        return None
    return "item" if entry["id"] in ("t01_80123638", "t01_80123660") else "name"


def slots(entry: dict) -> dict[str, int]:
    """{placeholder: char offset in the Japanese} for every name the game writes into this line."""
    if entry["id"] in FIXED_SLOTS:
        return {k: v // 2 for k, v in FIXED_SLOTS[entry["id"]].items()}
    if name := pair_slot(entry):
        return {name: entry["pair_val"]}
    if entry.get("kind") == "serif":
        return {f"name{i}": b for i, b in enumerate(bytes.fromhex(entry["hdr"])) if b != 0xFF}
    return {}


def view_jp(entry: dict) -> str:
    jp = entry["jp"]
    if entry["system"] != "A":
        return jp.rstrip("　")
    if p := entry.get("prefix_u16", 0) // 2:  # Event Library template: number, first and second character's name
        return f"{jp[:2]}{{no}}{jp[5]}{{c1}}{jp[14:p]}{{c2}}{jp[p + 8:]}".rstrip("　")
    if entry["box"] in ("save_slot_tpl", "memcard_title"):
        return jp.strip("　")
    for name, at in sorted(slots(entry).items(), key=lambda kv: -kv[1]):
        jp = f"{jp[:at]}{{{name}}}{jp[at + 8:]}"
    return re.sub("　{2,}", " / ", jp.strip("　")).strip(" /")


def px(line: str) -> int:
    return fonts.vwf_line_px(PLACE.sub("", line)) + NAME_PX * len(PLACE.findall(line))


def _greedy(words: list[str], limit: int) -> list[str]:
    out = [words[0]]
    for w in words[1:]:
        if px(f"{out[-1]} {w}") <= limit:
            out[-1] += f" {w}"
        else:
            out.append(w)
    return out


def wrap(text: str, limit: int) -> list[str]:
    out = []
    for para in text.replace("\\n", "\n").split("\n"):
        words = para.split()
        if not words:
            out.append("")
            continue
        got = _greedy(words, limit)
        n, narrow = len(got), limit
        while len(got) > 1 and (px(got[-1]) < ORPHAN_PX or len(got[-1].split()) == 1) and narrow > limit // 2:  # no one-word last line
            narrow -= 4
            again = _greedy(words, narrow)
            if len(again) != n:
                break
            got = again
        out += got
    return out


def centred(entry: dict) -> bool:
    return entry["box"] == "chapter_card" or entry["id"].startswith("t06_") or entry["id"] == "dir_80145984"


def lay(entry: dict, text: str) -> str:
    """The English with this box's line breaks (and centring spaces) in place; other boxes come back unchanged."""
    if entry["system"] != "A" or entry["box"] not in BOX or entry.get("kind") == "lib_tpl":
        return text
    limit = BOX[entry["box"]][0]
    lines = wrap(text, limit)
    if centred(entry):
        # The 240px dialogue sprite sits at x=32..272 (centre x=152), 8px left of screen centre (x=160).
        # Pad against 256px (screen centre x=160), clamped to fit inside the 240px sprite.
        sp = fonts.vwf_line_px(" ")
        lines = [
            " " * max(0, min((limit - px(l)) // sp, round((256 - px(l)) / 2 / sp))) + l if l else l
            for l in lines
        ]
    return "\n".join(lines)


def max_bytes(entry: dict) -> int | None:
    """Hard byte budget: fixed records, and t01 lines, which the game copies through 91-byte buffers."""
    if entry["system"] != "A":
        return None
    if entry["id"].startswith("t01_"):
        return 90
    return None if entry["kind"] == "ptr" else entry["raw_len"]


def size(text: str) -> int:
    """Encoded bytes, each name being a 16-byte slot at an even offset."""
    n = 0
    for tok in re.split(r"(\{[a-z0-9]+\})", text):
        n += (n & 1) + 16 if PLACE.fullmatch(tok) else len(tok)
    return n


def problems(entry: dict, text: str) -> list[str]:
    if entry["system"] != "A" or entry["box"] not in BOX or entry.get("kind") == "lib_tpl":
        return []
    laid = lay(entry, text)
    lines, (limit, rows) = laid.split("\n"), BOX[entry["box"]]
    out = [f"{len(lines)} lines, the box holds {rows}"] if len(lines) > rows else []
    out += [f"{px(l)} px line, limit {limit}: {l!r}" for l in lines if px(l) > limit]
    if (cap := max_bytes(entry)) and size(laid) > cap:
        out.append(f"{size(laid)} characters, limit {cap} (a name counts as 16)")
    at = 0
    for tok in re.split(r"(\{[a-z0-9]+\})", laid) if entry["id"] in FIXED_SLOTS else []:
        if PLACE.fullmatch(tok):
            want = FIXED_SLOTS[entry["id"]].get(tok[1:-1], -1)
            if at > want:
                out.append(f"{at - want} characters too many before {tok}")
            at = max(at, want) + 16
        else:
            at += len(tok)
    return out


if __name__ == "__main__":
    e = {"id": "x", "system": "A", "box": "dialogue_16x3", "kind": "ptr", "jp": "はい。　　　　行く"}
    assert view_jp(e) == "はい。 / 行く"
    assert lay(e, "Yes.\\nLet us go.") == "Yes.\nLet us go."
    assert all(px(l) <= 240 for l in lay(e, "word " * 30).split("\n")) and problems(e, "word " * 60)
    f = {"id": "t07_80134054", "system": "A", "box": "dialogue_15x3", "kind": "ptr", "jp": "グラーマから　　　　　　　　　をはずします。"}
    assert view_jp(f) == "グラーマから{name}　をはずします。"
    assert problems(f, "Remove from it {name}?") and not problems(f, "Remove {name}?")
    print("ok")
