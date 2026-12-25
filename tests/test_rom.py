import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tools"))
import check_rom

BIN = ROOT / "rom" / "Meru Purana (Japan) (Track 01).bin"


@pytest.mark.skipif(not BIN.exists(), reason="no dump in rom/")
def test_dump_matches_listing():
    check_rom.check()


def test_wrong_dump_is_refused(tmp_path):
    listing = tmp_path / "rom.sha1"
    listing.write_text(f"{'0' * 40}  AGENTS.md\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        check_rom.check(listing)
