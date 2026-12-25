# Skill gotchas

One line each: the skill file it belongs in, then the fact.

- SKILL.md (Step 0.3): the PCSX-Redux window can't be proven to take keyboard input by an unattended agent (it needs focus); `emu.py --selfcheck` proves pad input only.
- `setup.md` §Emulators: `emu.py --selfcheck` with its defaults (Start at frame 900) reports "input doesn't reach the game" on a disc that is still loading; look at a `--shot-every` sheet first, then pass `--frames` and `--mash-key` for a screen that takes that key.
- `platform-ps1.md` §Disc rebuild: on a multi-file dump, `dumpsxiso` run on track 01 alone warns "CDDA file ... is out of the iso file bounds" for each audio track but still writes a full-length WAV for it (510 MB here; the one checked was all zeros) and reports success; don't take those WAVs for the music. Run `dumpsxiso -e pcm` on the `.cue` instead so `mkpsxiso` sees real track lengths, then slice Track 01 (`TRACK 02 AUDIO INDEX 00` sectors × 2352) and write a `.cue` referencing the rebuilt Track 01 + original Tracks 02–N (keeps the build 6 MB and byte-identical to Track 01 for xdelta).
- `emulator-qa.md` §Debug tool: `scene_states.py regen` runs `emu.py` without `--debugger`, so PCSX-Redux `PCSX.addBreakpoint` callbacks do not fire in `warp.lua`; write `warp.lua` using RAM reads/writes and button presses (`PCSX.getMemPtr`, `L.on_frame`, `L.press`) and keep `--debugger` for `string_viewer.lua` or dedicated probes.
- `emulator-qa.md` §Contact sheets: `sheet.py` accepts positional image paths/globs, not a `--glob` option.
- `platform-ps1.md` §EXE and overlays: `armips` string equates require `-strequ NAME VALUE` (not `-equ`), and on Windows file paths must use forward slashes (`Path.as_posix()`) or backslashes fail parsing inside `.open`/`.incbin`.
