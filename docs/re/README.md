# Reverse-engineering notes

One file per subsystem. Every finding is marked with its verification state:

- **verified** — proven by decoded known strings, disassembly, live PCSX-Redux breakpoint hit on the drawing path (`work/recon/boot_probe`), or exhaustive scan of the dump in `rom.sha1`.
- **guess** — inferred from byte patterns or nearby code; promote to verified before code depends on it.

Addresses are RAM addresses for `SLPS_003.59` from the dump in `rom.sha1` (`RAM = 0x80010000 + (file_offset - 0x800)`).

| File | Covers | State |
|---|---|---|
| [disc-and-memory.md](disc-and-memory.md) | Prior work, disc layout, PS-X EXE header, memory/BSS/stack/heap map, compression (none), file tables, free space, built-in cheats | verified |
| [text.md](text.md) | Shift-JIS encoding, 4 text renderers (`Krom2RawAdd` + `MAIN/FONT.TIM`), control codes, all pointer tables, inline tables, `SERIF*.MDF`, and UV-coded UI label tables | verified |
| [graphics.md](graphics.md) | Full 71-TIM graphics-text survey, VRAM layout, `MAIN/FONT.TIM` grid, `ANM`/EXE check | verified |
