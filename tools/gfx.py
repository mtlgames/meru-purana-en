"""Redraw the Japanese drawn as graphics (docs/graphics-brief.md).

python -X utf8 tools/gfx.py --tree TREE [--png OUTDIR]
"""
import argparse
import csv
import hashlib
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TSV = ROOT / "gfx/credits.tsv"
FONTS = ROOT / "fonts"

SHA1 = {
    "IVN2/OPE8.TIM": "678fc5ad1d191aad34a7184881ae69abd07819d7",
    "IVN/ED12.TIM": "2809b47ad0f31d8932b540da671e2a39996cd210",
    "IVN2/EV4.TIM": "0b5a87f980c91aeb95263b9a13672fdf0fc2cc63",
    "MAIN/OVER.TIM": "6627088f32f4cb36a9765ab623bd7f391225175e",
    "MAIN/ICON.TIM": "cf4b4b9f6502d6d7f23927d8e141212d09c0c0e9",
    "MAIN/LO.TIM": "d7eea72a9a2c18b61a107868ff62c707059f1fcf",
    "IVN/ED11.TIM": "a32bd202f3e9af7d727e97781f90fb90fd1bb601",
    "IVN/AIR0.TIM": "d4455315e23e446ee175afb25daa3add2c48e3c7",
}


def block(i):
    return (i // 5 * 128, i % 5 * 36, 128, 36)


# (x, y, w, h): the only pixels that may change.
RECTS = {
    # blocks 5 and 9 are empty, block 7 is the English (C) line
    "IVN2/OPE8.TIM": [block(i) for i in (0, 1, 2, 3, 4, 6, 8)] + [(0, 181, 256, 64)],
    "IVN/ED12.TIM": [(0, 0, 128, 256), (128, 0, 128, 240), (128, 240, 128, 16)],
    "IVN2/EV4.TIM": [(0, 128, 256, 40)],
    "MAIN/OVER.TIM": [(22, 81, 48, 11)],
    "MAIN/ICON.TIM": [(216, 88, 40, 8), (128, 112, 80, 14), (232, 219, 24, 9)],
    "MAIN/LO.TIM": [(0, 0, 172, 56)],  # x >= 172 is the portrait
    "IVN/ED11.TIM": [(0, 0, 256, 128)],
    "IVN/AIR0.TIM": [(2, 84, 52, 18)],
}

# style: (font file, size, variation axes)
STYLES = {
    "credit": ("BitcountPropSingle.ttf", 10, None),
    "end": ("BitcountPropSingle.ttf", 20, None),  # exact 2x
    "micro": ("Micro5-Regular.ttf", 11, None),
    "small": ("Tiny5.ttf", 8, None),  # rounder O than Micro5
    "block": ("Tiny5.ttf", 8, None),  # heavy lettering: each glyph 1.5x wide, stretched to h
    "logo": ("Anton-Regular.ttf", 200, None),
    "banner": ("PlayfairDisplay.ttf", 200, [800]),
    "brush": ("PermanentMarker-Regular.ttf", 200, None),
}
PIXEL = {"credit", "end", "micro", "small"}  # drawn 1:1; the others are fitted to their box


class Tim:
    """4bpp/8bpp TIM as one palette index per pixel; header and CLUT bytes are kept verbatim."""

    def __init__(self, data):
        magic, flags, clut_len, _, _, colours, _ = struct.unpack_from("<IIIHHHH", data, 0)
        assert magic == 0x10 and flags in (8, 9), "expected a 4bpp or 8bpp TIM with a CLUT"
        self.four = flags == 8
        clut = struct.unpack_from(f"<{colours}H", data, 20)  # first palette
        self.rgb = [tuple((c >> s & 31) * 255 // 31 for s in (0, 5, 10)) for c in clut]
        self.clear = [c == 0 for c in clut]
        off = 8 + clut_len
        _, _, _, words, self.h = struct.unpack_from("<IHHHH", data, off)
        self.head = data[: off + 12]
        pix = data[off + 12 : off + 12 + words * 2 * self.h]
        self.tail = data[off + 12 + len(pix) :]
        self.w = words * (4 if self.four else 2)
        self.idx = bytearray(v for b in pix for v in (b & 15, b >> 4)) if self.four else bytearray(pix)

    def data(self):
        i = self.idx
        pix = bytes(a | b << 4 for a, b in zip(i[::2], i[1::2])) if self.four else bytes(i)
        return self.head + pix + self.tail

    def pixels(self, rect):
        x, y, w, h = rect
        return [(i, j) for j in range(y, y + h) for i in range(x, x + w)]

    def nearest(self, rgb, choices):
        return min(choices, key=lambda c: (sum((a - b) ** 2 for a, b in zip(self.rgb[c], rgb)), c))

    def png(self):
        im = Image.new("RGBA", (self.w, self.h))
        im.putdata([(*self.rgb[i], 0 if self.clear[i] else 255) for i in self.idx])
        return im


def font(style):
    name, size, axes = STYLES[style]
    f = ImageFont.truetype(str(FONTS / name), size, layout_engine=ImageFont.Layout.BASIC)
    if axes:
        f.set_variation_by_axes(axes)
    return f


def mask(style, text, x, y, w, h):
    """1-bit ink as a set of (x, y). Pixel styles: y is the cap line, w > 0 centres. block: h tall, centred in w.
    Others: fill the box."""
    f = font(style)
    if style == "block":
        glyphs, pen = set(), 0
        for char in text:
            if char == " ":
                pen += 3
                continue
            ink = mask("small", char, 0, 0, 0, 0)
            x0 = min(i for i, _ in ink)
            wide = (3 * (max(i for i, _ in ink) - x0 + 1) + 1) // 2
            glyphs |= {(pen + i, j) for i in range(wide) for j in range(h) if (x0 + i * 2 // 3, j * 5 // h) in ink}
            pen += wide + 1
        return {(x + (w - pen + 1) // 2 + i, y + j) for i, j in glyphs}
    left, top, right, bottom = f.getbbox(text)
    im = Image.new("L", (right - left + 8, bottom - min(top, 0) + 8))
    d = ImageDraw.Draw(im)
    if style in PIXEL:
        d.fontmode = "1"
        d.text((0, 0), text, font=f, fill=255)
        ink = im.getbbox()
        if w:
            x += (w - (ink[2] - ink[0])) // 2 - ink[0]
        y -= f.getbbox("H", mode="1")[1]
    else:
        d.text((-left, -min(top, 0)), text, font=f, fill=255)
        im = im.crop(im.getbbox()).resize((w, h), Image.Resampling.BOX)
    return {(x + i, y + j) for j in range(im.height) for i in range(im.width) if im.getpixel((i, j)) >= 128}


def shade(tim, original, ink):
    """Gild `ink` with the original lettering's own colours, light top-left to dark bottom-right, darker rim."""
    def rim(shape, i, j):
        return any(p not in shape for p in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)))

    luma = lambda c: (sum(a * b for a, b in zip(tim.rgb[c], (3, 6, 1))), c)
    ramps = [sorted((c for p, c in original.items() if rim(original, *p) == edge), key=luma, reverse=True)
             for edge in (False, True)]
    xs, ys = [p[0] for p in ink], [p[1] for p in ink]
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    for i, j in ink:
        ramp = ramps[rim(ink, i, j)]
        t = 0.6 * (j - y0) / h + 0.4 * (i - x0) / w
        # skip the extreme 4% at each end: stray highlights and shadows
        tim.idx[j * tim.w + i] = ramp[int((0.04 + 0.92 * t) * len(ramp))]


def inpaint(tim, rect):
    """Remove the near-white lettering over artwork by growing the surrounding colours into it."""
    todo = {p for p in tim.pixels(rect) if min(tim.rgb[tim.idx[p[1] * tim.w + p[0]]]) > 200}
    choices = sorted({v for v in tim.idx if min(tim.rgb[v]) <= 200 and not tim.clear[v]})
    while todo:
        done = {}
        for i, j in sorted(todo):
            near = [tim.rgb[tim.idx[b * tim.w + a]] for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1)
                    if (a, b) not in todo]
            if near:
                done[i, j] = tim.nearest([sum(c) / len(near) for c in zip(*near)], choices)
        for (i, j), v in done.items():
            tim.idx[j * tim.w + i] = v
        todo -= done.keys()


def redraw(name, tim, rows):
    before = bytes(tim.idx)
    if name == "MAIN/OVER.TIM":
        inpaint(tim, RECTS[name][0])
    else:
        for rect in RECTS[name]:
            for i, j in tim.pixels(rect):
                tim.idx[j * tim.w + i] = 0  # transparent in all of these
    white = 1
    if name == "MAIN/OVER.TIM":
        white = tim.nearest((255, 255, 255), range(256))
    for row in rows:
        text, style = row["text"], row["style"]
        x, y, w, h = (int(row[k] or 0) for k in "xywh")
        ink = mask(style, text, x, y, w, h)
        inside = [r for r in RECTS[name] if r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]]
        assert inside and ink <= set(tim.pixels(inside[0])), f"{name}: {text!r} does not fit its rect"
        if name in ("IVN2/EV4.TIM", "MAIN/LO.TIM"):
            original = {p: before[p[1] * tim.w + p[0]] for p in tim.pixels(RECTS[name][0])
                        if not tim.clear[before[p[1] * tim.w + p[0]]]}
            shade(tim, original, ink)
        else:
            for i, j in ink:
                tim.idx[j * tim.w + i] = white


def patch_tree(tree):
    """Patch the eight TIMs of an unpacked disc tree in place; returns their relative paths."""
    with open(TSV, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))
    assert {r["file"] for r in rows} <= SHA1.keys(), "unknown file in credits.tsv"
    out = {}
    for name, sha1 in SHA1.items():
        data = (Path(tree) / name).read_bytes()
        assert hashlib.sha1(data).hexdigest() == sha1, f"{name} is not the original file"
        tim = Tim(data)
        redraw(name, tim, [r for r in rows if r["file"] == name])
        out[name] = tim.data()
        assert len(out[name]) == len(data)
    for name, data in out.items():
        (Path(tree) / name).write_bytes(data)
    return list(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--png", type=Path)
    args = ap.parse_args()
    for name in patch_tree(args.tree):
        print(name)
        if args.png:
            args.png.mkdir(parents=True, exist_ok=True)
            Tim((args.tree / name).read_bytes()).png().save(args.png / f"{Path(name).stem}.png")


if __name__ == "__main__":
    main()
