# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 4. Extract, not started. Identity build (`tools/build.py` -> `build/meru-purana_en.bin` + `.cue`) passes byte-identical check and smoke boot.
- **Done:**
  - Phase 0, setup: PCSX-Redux QA fork + SCPH-5500 BIOS, mkpsxiso, armips, xdelta3, hooks, `rom.sha1`.
  - Phase 1, research and recon: full verified RE notes in `docs/re/README.md` (`disc-and-memory.md`, `text.md`, `graphics.md`).
    - No earlier patch, romhacking tools, or PAR codes exist. No compression anywhere on disc (71 uncompressed TIMs, 7 uncompressed `SERIF0..6.MDF` files of 13,536 B = 144 × 94-byte records, monolithic `SLPS_003.59` at `0x80010000`–`0x80146000`).
    - Four verified text systems: (A) BIOS Kanji `Krom2RawAdd` box renderer `0x800A16D4` (4 callers; ~5,271 Shift-JIS pointer-table slots + inline tables + `SERIF0..6.MDF`), (B) `MAIN/FONT.TIM` Shift-JIS sprite string renderer `0x800A1D1C` (29 callers; `＠`=`0x8197` end, `↓`=`0x81AB` newline; 108 char names at `0x80126C80` stride 26, menus at `0x8012D904`), (C) `MAIN/FONT.TIM` raw `(u,v)` UV-coordinate label tables across `.rdata`/`.data` (20 items at `0x801263CC` via `0x800A24FC`, popup prompts at `0x8011D800`, turn logs at `0x8011E2EC`, results at `0x801280FC`, pause/manual/battle menus), and (D) direct 24×12 `MAIN/FONT.TIM` blits (`決定`, Row 13 battle commands, `武/知/魅` icons).
    - Verified live in PCSX-Redux (`work/recon/boot_probe`): `0x800A16D4` and `0x800A1D1C` hooks fire on boot, mode menu, character bios, and Scenario 1 opening.
    - Graphics survey of all 71 TIMs complete (`docs/re/graphics.md`): 9 TIMs carry Japanese (`IVN2/OPE8.TIM`, `IVN/ED12.TIM`, `IVN2/EV4.TIM`, `MAIN/OVER.TIM`, `MAIN/ICON.TIM`, `MAIN/FONT.TIM`, `MAIN/LO.TIM`, `IVN/ED11.TIM`, and margin note in `IVN/AIR0.TIM`); `MAIN/BAK.TIM` is already English (`MERU PURANA`).
    - EXE zero runs (`0x80143914`, `0x80144CBC`) are live PsyQ buffers (NOT free space); switching `.rdata` (`0x8001127C`–`0x80061BF1`, ~320 KB) to 1-byte English reclaims >100 KB of safe executable RAM inside `.rdata`.
  - Phase 2, debug tool: `python -X utf8 tools/debug/check_debug.py` passes (37/37 cold-boot scenes, 2/2 edited saves, 4/4 string viewer).
    - `tools/debug/warp.lua` + `tools/debug/scenes.tsv`: 37 cold-boot scenes (full-speed RAM/button-driven, no `--debugger` required) plus `save_fixture` helper and opt-in `GOD`/`FAST` cheats; covers boot/loading, all 6 title/setup screens (`L1+L2+R1+R2` cheat), Opening Movie/Credits (`OPE0..8.TIM`), Scenarios 1–6, Ura 1 & 6, No Scenario, Search Mode (`SERIF`), Attack setup, Pause + all 6 submenus (16 treasures unlocked, 527-book Event Library unlocked), Battle command/boss/results, Pair event, Conquest (`EV4.TIM`), Game Over (`OVER.TIM`), and Ending art + credits (`ED00..12.TIM`).
    - `tools/debug/string_viewer.lua`: hooks `0x800A16D4` under `--debugger`, renders arbitrary string lists or `STRINGS_FILE` slices from `work/states/item_menu.sstate` cleanly with `TEXT <addr>` logging for `textcover.py`.
    - `tools/debug/save.py` + `tools/debug/save_layout.md` + `tests/test_save_editor.py`: decodes/edits `BISLPS-00359PURANAD*` PS1 `.mcd` saves (recomputing Block 0 XORs); `work/saves/test_midgame.mcd` and `work/saves/test_stress.mcd` generated from real game-written `work/saves/base.mcd` and boot-verified via `scene_states.py --sav-cases`.
  - Phase 3, identity build: `python -X utf8 -m pytest -q tests/test_identity.py` passes (2/2) and `build/meru-purana_en.cue` passes `emu.py --smoke`.
    - `tools/build.py` checks `rom.sha1` via `tools/check_rom.py`, unpacks `rom/Meru Purana (Japan).cue` with `dumpsxiso -q -e pcm -x tree -s layout.xml` (relative paths), applies optional `patch_tree` hooks, repacks with `mkpsxiso`, asserts Track 01 stays at 2,597 sectors (so CDDA Tracks 02–21 LBAs never shift), extracts Track 01 (`6,108,144` B, SHA-1 `15008f84e8ba00f9ce0f6a87edae96397a69e2ee`, byte-identical to `rom/Meru Purana (Japan) (Track 01).bin`), and generates a 21-track `.cue` referencing `meru-purana_en.bin` + original Tracks 02–21.
    - `tests/test_identity.py` builds into `tmp_path`, verifies Track 01 byte-for-byte identity + CUE track resolution, and verifies a canary patch in `tree/SLPS_003.59` lands in the rebuilt `.bin` (confirming relative `-x`).
- **Next:** Phase 4 — Extract (`tbl/` tables, extractor for all 4 text systems in `SLPS_003.59` + `SERIF0..6.MDF` into `script/` JSON, `encode(decode())` roundtrip test, and full coverage check against the original disc).
- **Open bugs:** none.
- **Waiting on the user:**
  - Not blocking: open `tools/pcsx/pcsx-redux.exe` once and check that it takes keyboard input. An unattended agent can't prove it; pad input is proven headless.
