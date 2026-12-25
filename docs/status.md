# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 2. Debug tool, not started. No build yet (`tools/build.py` comes with phase 3).
- **Done:**
  - Phase 0, setup: PCSX-Redux QA fork + SCPH-5500 BIOS, mkpsxiso, armips, xdelta3, hooks, `rom.sha1`.
  - Phase 1, research and recon: full verified RE notes in `docs/re/README.md` (`disc-and-memory.md`, `text.md`, `graphics.md`).
    - No earlier patch, romhacking tools, or PAR codes exist. No compression anywhere on disc (71 uncompressed TIMs, 7 uncompressed `SERIF0..6.MDF` files of 13,536 B = 144 × 94-byte records, monolithic `SLPS_003.59` at `0x80010000`–`0x80146000`).
    - Four verified text systems: (A) BIOS Kanji `Krom2RawAdd` box renderer `0x800A16D4` (4 callers; ~5,271 Shift-JIS pointer-table slots + inline tables + `SERIF0..6.MDF`), (B) `MAIN/FONT.TIM` Shift-JIS sprite string renderer `0x800A1D1C` (29 callers; `＠`=`0x8197` end, `↓`=`0x81AB` newline; 108 char names at `0x80126C80` stride 26, menus at `0x8012D904`), (C) `MAIN/FONT.TIM` raw `(u,v)` UV-coordinate label tables across `.rdata`/`.data` (20 items at `0x801263CC` via `0x800A24FC`, popup prompts at `0x8011D800`, turn logs at `0x8011E2EC`, results at `0x801280FC`, pause/manual/battle menus), and (D) direct 24×12 `MAIN/FONT.TIM` blits (`決定`, Row 13 battle commands, `武/知/魅` icons).
    - Verified live in PCSX-Redux (`work/recon/boot_probe`): `0x800A16D4` and `0x800A1D1C` hooks fire on boot, mode menu, character bios, and Scenario 1 opening.
    - Graphics survey of all 71 TIMs complete (`docs/re/graphics.md`): 9 TIMs carry Japanese (`IVN2/OPE8.TIM`, `IVN/ED12.TIM`, `IVN2/EV4.TIM`, `MAIN/OVER.TIM`, `MAIN/ICON.TIM`, `MAIN/FONT.TIM`, `MAIN/LO.TIM`, `IVN/ED11.TIM`, and margin note in `IVN/AIR0.TIM`); `MAIN/BAK.TIM` is already English (`MERU PURANA`).
    - EXE zero runs (`0x80143914`, `0x80144CBC`) are live PsyQ buffers (NOT free space); switching `.rdata` (`0x8001127C`–`0x80061BF1`, ~320 KB) to 1-byte English reclaims >100 KB of safe executable RAM inside `.rdata`.
- **Next:** Phase 2 — Debug tool (`tools/debug/warp.lua`, `tools/debug/scenes.tsv`, string viewer for `0x800A16D4`/`0x800A1D1C`, save editor `tools/debug/save.py`).
  - Starting points for Phase 2:
    - Built-in cheat: hold `L1+L2+R1+R2` when confirming `スタート` on the mode menu to unlock Scenarios 1–6 + Ura Scenario.
    - `main()` is at `0x80062910`; BSS is `0x80145C98`–`0x8015500C`; `$gp = 0x80145A20`.
    - Event/conversation table at `0x8013AE98`–`0x8013DF00` (20-byte headers -> `0x80134C58` lines); `SERIF` loader at `0x800A5E24`; BIOS kanji renderer at `0x800A16D4` (ideal hook site for the string viewer!).
- **Open bugs:** none.
- **Waiting on the user:**
  - Not blocking: open `tools/pcsx/pcsx-redux.exe` once and check that it takes keyboard input. An unattended agent can't prove it; pad input is proven headless.
