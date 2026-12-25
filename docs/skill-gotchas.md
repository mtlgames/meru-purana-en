# Skill gotchas

One line each: the skill file it belongs in, then the fact.

- SKILL.md (Step 0.3): the PCSX-Redux window can't be proven to take keyboard input by an unattended agent (it needs focus); `emu.py --selfcheck` proves pad input only.
- `setup.md` §Emulators: `emu.py --selfcheck` with its defaults (Start at frame 900) reports "input doesn't reach the game" on a disc that is still loading; look at a `--shot-every` sheet first, then pass `--frames` and `--mash-key` for a screen that takes that key.
- `platform-ps1.md` §Disc rebuild: on a multi-file dump, `dumpsxiso` run on track 01 alone warns "CDDA file ... is out of the iso file bounds" for each audio track but still writes a full-length WAV for it (510 MB here; the one checked was all zeros) and reports success; don't take those WAVs for the music. Run `dumpsxiso -e pcm` on the `.cue` instead so `mkpsxiso` sees real track lengths, then slice Track 01 (`TRACK 02 AUDIO INDEX 00` sectors × 2352) and write a `.cue` referencing the rebuilt Track 01 + original Tracks 02–N (keeps the build 6 MB and byte-identical to Track 01 for xdelta).
- `emulator-qa.md` §Debug tool: `scene_states.py regen` runs `emu.py` without `--debugger`, so PCSX-Redux `PCSX.addBreakpoint` callbacks do not fire in `warp.lua`; write `warp.lua` using RAM reads/writes and button presses (`PCSX.getMemPtr`, `L.on_frame`, `L.press`) and keep `--debugger` for `string_viewer.lua` or dedicated probes.
- `emulator-qa.md` §Contact sheets: `sheet.py` accepts positional image paths/globs, not a `--glob` option.
- `platform-ps1.md` §EXE and overlays: `armips` string equates require `-strequ NAME VALUE` (not `-equ`), and on Windows file paths must use forward slashes (`Path.as_posix()`) or backslashes fail parsing inside `.open`/`.incbin`.
- `emulator-qa.md` §Hooks: in PCSX-Redux Lua, register 30 (`$fp`) is exposed on `PCSX.getRegisters().GPR.n` as `s8`, not `fp` (`GPR.n.fp` raises a Lua struct member error).
- `emulator-qa.md` §emu.py: passing `--route-str` alongside a Lua script (`warp.lua`) overrides pad 1 and suppresses `L.press` inputs queued by the script; use post-warp `L.press` inside the Lua script instead of combining `--route-str` with `warp.lua`.
- `emulator-qa.md` §emu.py: `SHOT_EVERY` is a reserved driver global in `emu.py`, so custom Lua scripts must name their own cadence variable differently (e.g. `VIEW_SHOT_EVERY`).
- `emulator-qa.md` §Visual QA: for 320×240 games with 6×12 half-width pixel fonts, building contact sheets at `zoom=2, cols=1` (640 px wide -> 1280 px paired EN|JP in `vqa.py`) keeps paired images under Claude's downscale threshold and eliminates `"unreadable at sheet scale"` verdicts.
- `emulator-qa.md` §Visual QA: `qa_gate.py scope` prints its summary (`"0 scenes to re-tour"`) to `stderr`, not `stdout`, so wrappers checking its output must inspect `stdout + stderr`.
- `human-qa.md` §The Orca tab: the build list shows same-named cues from `build/` and `build/partial/`, so a session can start on an old partial build; delete partial builds before a session.
- `human-qa.md` §Start a session: on PS1, a `--hook` session (debugger) on a busy PC ran at about 21 fps, so a long black boot looks like a failed start; tell the user, or start without the hook.
