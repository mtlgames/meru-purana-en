# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 1. Research and recon, not started. No build yet (`tools/build.py` comes with phase 3).
- **Done:** Phase 0, setup: PCSX-Redux QA fork with the SCPH-5500 BIOS, mkpsxiso, armips and xdelta3 in `tools/`; pre-commit hook, `tools/check.py`, `rom.sha1`; `emu.py --selfcheck` passes on the original disc.
- **Next:** Recon. Starting points:
  - Game: メールプラーナ, Gust, 1996-06-21, SLPS-00359. One quick web search found no earlier English patch; look properly.
  - Unpack track 01 with `dumpsxiso` from `work/disc/` (gitignored; already done in this checkout: `work/disc/tree`, `layout.xml`). Executable `SLPS_003.59`; folders ANIME, HAIKEI, IVN, IVN2, MAIN, MUSIC, SERIF, TYPE. `SERIF` (Japanese for "dialogue") is the first place to look for the script: a guess from the name.
  - Boot (`tools/routes/boot.txt`): the guide メーシャ asks you to wait for the disc by frame 1200, then the mode menu (Continue / Start / No Scenario) from about frame 1800. Circle confirms.
- **Open bugs:** none.
- **Waiting on the user:**
  - Not blocking: open `tools/pcsx/pcsx-redux.exe` once and check that it takes keyboard input. An unattended agent can't prove it; pad input is proven headless.
