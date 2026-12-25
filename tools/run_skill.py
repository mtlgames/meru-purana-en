"""Run a skill script with these args (`run_skill.py emu.py ROM --out DIR ...`), so no shell has to expand its path."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skill import SCRIPTS

if len(sys.argv) < 2:
    sys.exit(__doc__)
sys.exit(subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, sys.argv[1]), *sys.argv[2:]]).returncode)
