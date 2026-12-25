"""Graphics patch & full disc leaf-diff tests: only pixels inside declared rects and intended disc leaves change."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as disc_build  # noqa: E402
import gfx  # noqa: E402
import insert as text_insert  # noqa: E402

EXPECTED_CHANGED_LEAVES = (
    {"SLPS_003.59", "MAIN/FONT.TIM"}
    | {f"SERIF/SERIF{i}.MDF" for i in range(7)}
    | set(gfx.SHA1)
)


@pytest.fixture(scope="module")
def orig_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not disc_build.ORIG_CUE.is_file() or not disc_build.ORIG_TRACK1.is_file():
        pytest.skip("original disc dump not present in rom/")
    work = tmp_path_factory.mktemp("orig_disc_gfx")
    tree, _ = disc_build.unpack_disc(disc_build.ORIG_CUE, work)
    return tree


def test_patch_tree_stays_inside_rects(orig_tree: Path, tmp_path: Path) -> None:
    trees = [tmp_path / "a", tmp_path / "b"]
    for tree in trees:
        for name in gfx.SHA1:
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(orig_tree / name, tree / name)
        assert gfx.patch_tree(tree) == list(gfx.SHA1)
    for name in gfx.SHA1:
        old, new = (orig_tree / name).read_bytes(), (trees[0] / name).read_bytes()
        assert new == (trees[1] / name).read_bytes(), f"{name}: not deterministic"
        assert len(new) == len(old), name
        a, b = gfx.Tim(old), gfx.Tim(new)
        assert (a.head, a.tail) == (b.head, b.tail), f"{name}: header or CLUT changed"
        allowed = {p for rect in gfx.RECTS[name] for p in a.pixels(rect)}
        changed = {(i % a.w, i // a.w) for i, (x, y) in enumerate(zip(a.idx, b.idx)) if x != y}
        assert changed and changed <= allowed, name
    with pytest.raises(AssertionError):
        gfx.patch_tree(trees[0])  # already patched: not the original files


def test_full_build_disc_leaf_diff(orig_tree: Path, tmp_path: Path) -> None:
    """Repacked English Track 01 has the exact same leaf set and only the 17 intended files changed."""
    out_dir = tmp_path / "out"

    def _patch(tree: Path) -> None:
        text_insert.insert_tree(tree, marker=False)
        gfx.patch_tree(tree)

    _, out_cue = disc_build.build(lang="en", out_dir=out_dir, identity=False, patch_tree=_patch)
    rebuilt_tree, _ = disc_build.unpack_disc(out_cue, tmp_path / "rebuilt_unpack")

    orig_leaves = {p.relative_to(orig_tree).as_posix(): p for p in orig_tree.rglob("*") if p.is_file()}
    new_leaves = {p.relative_to(rebuilt_tree).as_posix(): p for p in rebuilt_tree.rglob("*") if p.is_file()}
    assert set(new_leaves) == set(orig_leaves), "disc leaf set changed"

    changed = set()
    for rel, orig_p in orig_leaves.items():
        new_p = new_leaves[rel]
        if orig_p.read_bytes() != new_p.read_bytes():
            assert new_p.stat().st_size == orig_p.stat().st_size, f"{rel} size changed"
            changed.add(rel)
    assert changed == EXPECTED_CHANGED_LEAVES, f"unexpected changed leaves: {changed ^ EXPECTED_CHANGED_LEAVES}"
