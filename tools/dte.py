"""Two-letter codes for System A pointer strings: byte 0x83+i draws both letters of PAIRS[i] (asm/engine.asm).

English needs ~1.05x the bytes of the Japanese in .rdata; this takes ~35% off. The table is trained once and kept in
tbl/dte.txt, so a build is reproducible: `python -X utf8 tools/dte.py` retrains it from script/ after big text changes.
"""
from __future__ import annotations

from collections import Counter
from functools import cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "tbl" / "dte.txt"
FIRST, COUNT = 0x83, 124  # 0x83..0xFE; 0x81/0x82 stay Shift-JIS leads for digits the game writes at runtime


@cache
def _load() -> list[bytes]:
    pairs = [line.encode("ascii") for line in PATH.read_text(encoding="ascii").split("\n") if line]
    assert len(pairs) == COUNT == len(set(pairs)) and all(len(p) == 2 for p in pairs), "bad tbl/dte.txt"
    return pairs


def table() -> bytes:
    """The 248 bytes the renderer indexes."""
    return b"".join(_load())


def encode(texts: list[bytes]) -> list[bytes]:
    """Shortest encoding of each plain-ASCII string. A string with a printf % is left alone."""
    code = {p: bytes([FIRST + i]) for i, p in enumerate(_load())}
    out = []
    for s in texts:
        if b"%" in s or any(b >= 0x7F for b in s):
            out.append(s)
            continue
        cost, step = [0] * (len(s) + 1), [1] * (len(s) + 1)
        for i in range(len(s) - 1, -1, -1):
            cost[i] = cost[i + 1] + 1
            if s[i:i + 2] in code and cost[i + 2] < cost[i + 1]:
                cost[i], step[i] = cost[i + 2] + 1, 2
        i, enc = 0, bytearray()
        while i < len(s):
            enc += code[s[i:i + 2]] if step[i] == 2 else s[i:i + 1]
            i += step[i]
        out.append(bytes(enc))
    return out


def decode(s: bytes) -> bytes:
    pairs = _load()
    return b"".join(pairs[b - FIRST] if FIRST <= b < FIRST + COUNT else bytes([b]) for b in s)


def train(texts: list[bytes]) -> list[bytes]:
    """Greedy: take the most frequent pair, cut it out of the text, count again."""
    runs = [r for s in texts for r in s.split(b"\n") if b"%" not in s]
    pairs: list[bytes] = []
    while len(pairs) < COUNT:
        n: Counter[bytes] = Counter()
        for r in runs:
            n.update(r[i:i + 2] for i in range(len(r) - 1))
        best = min(n, key=lambda p: (-n[p], p))
        pairs.append(best)
        runs = [x for r in runs for x in r.split(best) if len(x) > 1]
    return pairs


if __name__ == "__main__":
    import insert

    texts = [insert.encode_ascii(e["en"]) for _, es in insert.load_all_scripts() for e in es
             if e["system"] == "A" and e["kind"] == "ptr" and e.get("en") and "{" not in e["en"]]
    PATH.write_text("\n".join(p.decode("ascii") for p in train(texts)) + "\n", encoding="ascii", newline="\n")
    _load.cache_clear()
    done = encode(texts)
    assert [decode(d) for d in done] == texts
    print(f"{sum(map(len, texts)):,} -> {sum(map(len, done)):,} bytes")
