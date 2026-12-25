"""Phase 3 identity build tests: unpack -> repack with no edits must match original Track 01 byte-for-byte."""
from __future__ import annotations

import filecmp
import hashlib
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as disc_build  # noqa: E402

ORIG_BIN = disc_build.ORIG_TRACK1
ORIG_CUE = disc_build.ORIG_CUE
_CUE_FILE_RE = re.compile(r'^\s*FILE\s+"([^"]+)"\s+BINARY\s*$')


@pytest.mark.skipif(not ORIG_BIN.exists() or not ORIG_CUE.exists(), reason="no dump in rom/")
def test_identity_build_byte_identical(tmp_path):
    """Unpack and repack Track 01 with zero edits into a temp dir; compare byte-for-byte to original."""
    out_bin, out_cue = disc_build.build(lang="en", out_dir=tmp_path, identity=True)

    assert out_bin.is_file()
    assert out_cue.is_file()
    assert out_bin.stat().st_size == ORIG_BIN.stat().st_size
    assert filecmp.cmp(out_bin, ORIG_BIN, shallow=False), "rebuilt Track 01 differs from original"

    with out_bin.open("rb") as f1, ORIG_BIN.open("rb") as f2:
        assert hashlib.file_digest(f1, "sha1").hexdigest() == hashlib.file_digest(f2, "sha1").hexdigest()

    cue_refs = []
    for line in out_cue.read_text(encoding="utf-8").splitlines():
        m = _CUE_FILE_RE.match(line)
        if m:
            cue_refs.append(m.group(1))
    assert len(cue_refs) == 21
    assert cue_refs[0] == out_bin.name
    for ref in cue_refs:
        assert (out_cue.parent / ref).is_file(), f"CUE reference does not resolve: {ref}"


@pytest.mark.skipif(not ORIG_BIN.exists() or not ORIG_CUE.exists(), reason="no dump in rom/")
def test_patch_hook_reaches_rebuilt_bin(tmp_path):
    """Verify layout.xml packs the patched tree (relative -x), not a stale pristine copy."""
    canary = b"MERU_PURANA_PACK_CANARY!"

    def inject_canary(tree_dir: Path) -> None:
        exe = tree_dir / "SLPS_003.59"
        data = bytearray(exe.read_bytes())
        # Overwrite a verified unused ASCII debug string inside .rdata (preserving exact file size).
        # PS-X EXE header at offset 0x0010 is always 'Sony Computer Entertainment Inc.'
        needle = b"Sony Computer Entertainment Inc."
        pos = data.find(needle)
        assert pos != -1
        data[pos : pos + len(canary)] = canary
        exe.write_bytes(bytes(data))

    out_bin, _ = disc_build.build(lang="en", out_dir=tmp_path, identity=False, patch_tree=inject_canary)
    rebuilt = out_bin.read_bytes()
    assert canary in rebuilt, "patched file in tree/ did not land in rebuilt Track 01 .bin"
    assert len(rebuilt) == ORIG_BIN.stat().st_size
    assert canary not in ORIG_BIN.read_bytes(), "original Track 01 was modified"
