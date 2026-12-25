"""Phase 0 check: the skill's doctor.py plus a smoke boot of the original disc. A script, because the disc's name has
spaces and its quoting doesn't survive cmd, PowerShell and bash alike."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skill import SCRIPTS

SMOKE = ('python -X utf8 tools/run_skill.py emu.py "rom/Meru Purana (Japan).cue" --out work/qa/setup-smoke '
         "--route tools/routes/boot.txt --smoke")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.exit(subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "doctor.py"), ".", "--guard",
                         "--smoke", SMOKE], cwd=ROOT).returncode)
