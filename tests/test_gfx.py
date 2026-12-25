"""Graphics patch: only pixels inside the declared rects change; header, CLUT and size stay."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import gfx  # noqa: E402

ORIG = ROOT / "work/disc/tree"


@pytest.mark.skipif(not all((ORIG / n).exists() for n in gfx.SHA1), reason="no unpacked disc")
def test_patch_tree_stays_inside_rects(tmp_path):
    trees = [tmp_path / "a", tmp_path / "b"]
    for tree in trees:
        for name in gfx.SHA1:
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ORIG / name, tree / name)
        assert gfx.patch_tree(tree) == list(gfx.SHA1)
    for name in gfx.SHA1:
        old, new = (ORIG / name).read_bytes(), (trees[0] / name).read_bytes()
        assert new == (trees[1] / name).read_bytes(), f"{name}: not deterministic"
        assert len(new) == len(old), name
        a, b = gfx.Tim(old), gfx.Tim(new)
        assert (a.head, a.tail) == (b.head, b.tail), f"{name}: header or CLUT changed"
        allowed = {p for rect in gfx.RECTS[name] for p in a.pixels(rect)}
        changed = {(i % a.w, i // a.w) for i, (x, y) in enumerate(zip(a.idx, b.idx)) if x != y}
        assert changed and changed <= allowed, name
    with pytest.raises(AssertionError):
        gfx.patch_tree(trees[0])  # already patched: not the original files
