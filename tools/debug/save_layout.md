# Meru Purana (SLPS-00359) Memory Card Save Format

Verified by disassembling `0x800FE544` (Save), `0x800FEAC4` (Load), `0x800FF08C` (MC Read), and `0x800FF24C` (MC Write) in `SLPS_003.59`, and by inspecting game-written saves (`work/saves/base.mcd`).

## 1. PS1 Memory Card Structure (128 KB `.mcd`)
- **Block 0 (`0x0000`–`0x1FFF`)**:
  - Frame 0 (`0x0000`–`0x007F`): `'MC'` header (`4D 43 ...`), byte `0x7F` = XOR of bytes `0x00..0x7E`.
  - Frames 1–15 (`0x0080`–`0x07FF`): 15 × 128-byte directory entries (corresponding to Blocks 1–15).
    - `+0x00` (`u32`): allocation state (`0x51` = in-use single/first block).
    - `+0x04` (`u32`): file size (`0x2000` = 8,192 bytes, 1 block).
    - `+0x08` (`u16`): next block (`0xFFFF` = end).
    - `+0x0A` (`char[20]`): filename **`BISLPS-00359PURANAD<slot>`** (`slot = '0'`, `'1'`, `'2'`).
    - `+0x7F` (`u8`): **PS1 MC frame XOR** of bytes `0x00..0x7E`.
- **Save Block `N` (`N * 0x2000`, 8,192 bytes)**:
  - `+0x0000..+0x007F`: PS1 `'SC'` title frame (`53 43 13 01`, 64-byte Shift-JIS save title at `+0x04..+0x43`, 28 zero bytes, 32-byte 16-color icon CLUT at `+0x60..+0x7F`).
  - `+0x0080..+0x01FF`: 3 × 128-byte animated 16×16 4bpp icon frames.
  - `+0x0200..+0x12FF`: **`0x1100`-byte game save payload** (read/written directly to/from RAM `0x80151474`).
  - **Game-level checksum:** **None.** `0x800FF08C` seeks to `0x200` and reads `0x1100` bytes directly into `0x80151474`; `0x800FEAC4` copies the 5 RAM regions directly without any hash/checksum check.

## 2. Game Payload Layout (`+0x0000..+0x10FF`, relative to block `+0x0200`)

| Payload Offset | Size | RAM Address | Contents |
|---|---:|---|---|
| `+0x0000` | `0x12C` (300 B) | `0x80127D20` | Global game state |
| `+0x012C` | `0x548` (1,352 B) | `0x8014DDF0` | 26 Grāma / clan records × `0x34` (52) bytes |
| `+0x0674` | `0x438` (1,080 B) | `0x80152608` | 108 Character runtime records × `0x0A` (10) bytes |
| `+0x0AAC` | `0x20F` (527 B) | `0x8013D7C4` | 527 Event Library unlock flags (merged with `max` on save/load) |
| `+0x0CBC` | `0x406` (1,030 B) | `0x801542A0` | Extended scenario / map state |

### Global Game State (`+0x0000`, RAM `0x80127D20`)
- `+0x00` (`u16`): flags (`bit 0` = opening movie seen, `bit 1` = map initialized, `bit 2/4/5` = story event flags, `bit 7` = loaded from save; base value `0xFF83`)
- `+0x02` (`s16`): mode (`0` = No Scenario, `1` = Normal Scenario, `2` = Ura Scenario)
- `+0x04` (`s16`): scenario index (`0..5` Normal Scenarios 1–6, `6..11` Ura Scenarios 1–6)
- `+0x08` (`u32`): turn counter
- `+0x0C` (`s16`): scenario script PC (`0x80090620`)
- `+0x18` (`s16`): current active Grāma turn index (`0..7`)
- `+0x1A` (`s16`): active Grāma count (`1..8`)
- `+0x1C` (`s16[8]`): controller assignment per active slot (`0` = CPU, `1` = Pad 1)
- `+0x2C` (`s16[8]`): active Grāma IDs (`0..25`, `-1` = empty)

### Grāma / Clan Record (`+0x012C + id * 52`, RAM `0x8014DDF0 + id * 52`)
- `+0x00` (`u8`): clan color (`0..3`)
- `+0x01` (`u8`): clan owner/ID (`0..25`)
- `+0x02..+0x06` (`u8[5]`): 5 member character IDs (`0..107`, `0xFF` = empty slot)
- `+0x07..+0x15` (`u8[15]`): 5 × 3-byte member status/position/action tuples
- `+0x1B..+0x1D` (`u8[3]`): 3 prisoner/guest character IDs (`0xFF` = empty)
- `+0x1F` (`u8`): Fame (`名声`, e.g. `20`, max `99`)
- `+0x20` (`u8`): Livestock (`家畜`, e.g. `22`, max `99`)
- `+0x22..+0x23` (`u16`): Owned treasure bitmask (`bits 0..15` for the 16 equippable treasures; `+0x24..+0x28` are `0xFF` sentinel bytes — keep intact!)

### Character Runtime Record (`+0x0674 + char_id * 10`, RAM `0x80152608 + char_id * 10`)
- `+0x00` (`u16`): loyalty / trust (default `999` = `0x03E7`)
- `+0x02` (`u8`): Strength level-up bonus
- `+0x03` (`u8`): Intelligence level-up bonus
- `+0x04` (`u8`): Charm level-up bonus
- `+0x05` (`u8`): base vitality / HP factor (default `10`)
- `+0x06..+0x08` (`u8[3]`): equipped treasure IDs (`0xFF` = none)

### Event Library Flags (`+0x0AAC`, RAM `0x8013D7C4`, 527 bytes)
- One byte per event conversation (`0..526`): `0` = locked, `1` = condition hint visible (gold), `2` = event viewed (blue).
