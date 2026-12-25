# Disc Layout, EXE Map, and Free Space

Game: **Meru Purana (メールプラーナ)**, Gust Co., Ltd., 1996-06-21, `SLPS-00359`.

## 1. Prior Work (verified)
- Web searches (English and Japanese, including romhacking.net, psxdatacenter, JP walkthrough/cheat wikis) confirmed **no earlier English patch, foreign-language patch, public romhacking tools, or PAR/GameShark codes** exist for `SLPS-00359`.
- Two built-in official cheat inputs exist (useful head start for Phase 2):
  - **Scenario Select (Scenarios 1–6 + Ura Scenario):** Hold `L1 + L2 + R1 + R2` when confirming `スタート` (Start) on the mode menu.
  - **Command Shift:** On the startup menu, press `L1 + L2 + R1 + R2 + Cross + Down` simultaneously (plays opening voice; Start in the Samiti screen shifts commands left).

## 2. Disc & File Layout (verified)
- 21 tracks total: Track 01 = Mode 2 data track (checked by `rom.sha1`), Tracks 02–21 = Red Book CD audio (`PUDA01.DA`–`PUDA20.DA`).
- Unpacked via `dumpsxiso` into `work/disc/tree` with `work/disc/layout.xml` (relative paths):
  - `SYSTEM.CNF` (70 B): `BOOT = cdrom:SLPS_003.59;1`, `TCB = 4`, `EVENT = 10`, `STACK = 801FFF00`.
  - `SLPS_003.59` (1,271,808 B = `0x136800`, payload `0x136000`): monolithic PS-X EXE. No overlays.
  - `HAIKEI/`: 14 `.TIM` files (`JIME0..6.TIM`, `SORA0..6.TIM`), 16,928 B each (ground/sky textures).
  - `IVN/`: 20 `.TIM` files (`AIR0`, `BURI`, `BURI1`, `ED00..12`, `EDX0..3`).
  - `IVN2/`: 19 `.TIM` files (`EV0..5`, `HEN`, `IV1`, `MEM0..1`, `OPE0..8`).
  - `MAIN/`: 10 `.TIM` files (`BAK`, `FONT`, `ICON`, `KAO0..2`, `LO`, `MAHO0..1`, `OVER`).
  - `TYPE/`: 8 `.TIM` files (`TYPE0..7.TIM`), 33,312 B each (character battle sprites).
  - `SERIF/`: 7 `.MDF` files (`SERIF0..6.MDF`), each **13,536 B (`0x34E0`)** — uncompressed Shift-JIS seasonal/scenario banter dialogue (144 fixed 94-byte records each).
  - `ANIME/`: 10 `.ANM` files (`AIR`, `ARUKU`, `BURI`, `GAMP`, `HEN`, `HIRAKU`, `HOU0`, `TATU`, `TOJIRU`, `UTU`), header `21 03 01 40` / `21 03 00 40` — sprite animation frame descriptors (no text, no embedded TIMs).
  - `MUSIC/`: `PURANA.SEQ` (1,122 B), `PURANA.VB` (511,296 B), `PURANA.VH` (11,808 B) — PsyQ SPU sound data (no text).

## 3. Compression (verified)
- **None.** All 71 `.TIM` files start with standard uncompressed TIM magic `10 00 00 00`. All 7 `SERIF*.MDF` files and all strings in `SLPS_003.59` are uncompressed Shift-JIS (or raw UV tables). No LZ/RLE archive exists on the disc.

## 4. PS-X EXE Header & Memory Map (verified)
Verified by header inspection and disassembling `PC0 = 0x800FFE3C` (`SN_ENTRY_POINT`):

| Field | Value | Notes |
|---|---|---|
| Load address (`t_addr`) | `0x80010000` | File offset `0x000800` (`RAM = 0x80010000 + file_off - 0x800`) |
| Payload size (`t_size`) | `0x00136000` | Ends at `0x80146000` (file offset `0x136800`) |
| Entry point (`PC0`) | `0x800FFE3C` | PsyQ CRT startup; calls `main()` at `0x80062910` |
| `$gp` | `0x80145A20` | Set at `0x800FFEBC` (`lui 0x8014; addiu 0x5A20`) |
| BSS (`_fbss`..`_end`) | `0x80145C98`..`0x8015500C` | Zeroed in startup loop at `0x800FFE3C..0x800FFE5C` (`0xF374` = 62,324 B) |
| `_stacksize` (`0x80145A20`) | `0x00090000` | 576 KB stack (`0x80170000`..`0x80200000`; functions allocate up to `0xA880` on stack) |
| Heap (`InitHeap` at `0x800FFFE4`) | `0x80155010`..`0x80170000` | ~110 KB; `malloc` (`0x80100044`) has only 1 caller (`0x800A26F0`, screen buffer) |

### EXE Sections (verified)
| RAM Range | File Offset Range | Size | Contents |
|---|---|---|---|
| `0x80010000`–`0x8006290F` | `0x000800`–`0x05310F` | 338,192 B | `.rdata`: switch jump tables, UV-coded UI tables, debug strings, and ~5,200+ Shift-JIS strings |
| `0x80062910`–`0x8011D65F` | `0x053110`–`0x10DE5F` | 765,264 B | `.text`: MIPS R3000 game code + PsyQ SDK (last `jr $ra` at `0x8011D654`) |
| `0x8011D660`–`0x80145FFF` | `0x10DE60`–`0x1367FF` | 166,304 B | `.data`: UV-coded UI tables, `SERIF` runtime buffer (`0x8011FD64`), file tables, character/item tables, pointer tables, PsyQ data |

### File Tables in `.data` (verified)
- **TIM table:** `0x80123C84`..`0x8012583F`, 71 entries × `0x64` bytes (`TYPE0..7`, `MAIN/*`, `HAIKEI/*`, `IVN/*`, `IVN2/*`). Each entry holds the CD filename string (`+0x00`), runtime `tpage` (`+0x28`), and `clut` array (`+0x2A..`).
  - `MAIN/FONT.TIM`: entry 9 at `0x80124008`, `tpage` at `0x80124030`, `clut[0..15]` at `0x80124032`.
  - `MAIN/ICON.TIM`: entry 10 at `0x8012406C`, `tpage` at `0x80124094`, `clut` at `0x80124096`.
- **Music table:** `0x80125840` (`\MUSIC\PURANA.VH`), `0x80125880` (`\MUSIC\PURANA.VB`).
- **SERIF table:** `0x801258C0`..`0x80125A63`, 7 entries × `0x3C` bytes (`\SERIF\SERIF0..6.MDF`). Loaded by `0x800A5E24`, which reads `0x34E0` (13,536) bytes via a stack buffer and copies them into static RAM buffer `0x8011FD64`..`0x80123243`.
- **ANIME table:** `0x80125A64`..`0x80125CE3`, 10 entries × `0x40` bytes (`\ANIME\*.ANM`).

## 5. Free Space Analysis (verified)
- **WARNING — Zero runs inside `.data` are NOT free space:**
  - `0x80143914`–`0x8014497C` (4,200 B): live PsyQ SPU/sound state referenced by `0x8010A164`–`0x8010A6C0`.
  - `0x80144CBC`–`0x801450D4` (1,048 B): live PsyQ CD/system state referenced by `0x80115640`–`0x80117554`.
- **Verified safe free space for Phase 5+ code hooks, bitmap font, and repointed strings:**
  - **Reclaimed `.rdata` string pool (`0x8001127C`–`0x80061BF1`, ~320 KB):** Original Japanese Shift-JIS uses 2 bytes per glyph (plus heavy fullwidth space `81 40` padding for line breaks). Switching the BIOS kanji renderer (`0x800A16D4`) to 1-byte ASCII/VWF shrinks the ~312 KB of `.rdata` dialogue strings by roughly 40–55% (reclaiming >100 KB of contiguous, already-loaded, executable RAM inside the EXE without changing EXE size, BSS, stack, or heap). All pointer-table entries and code `lui`/`addiu` refs will be rewritten cleanly to the packed English strings, leaving a contiguous tail block inside `.rdata` for our MIPS ASM hooks and 8×16/VWF font data.
  - Note: `.rdata` also contains non-text data (jump tables, UV tables, debug strings) in narrow gaps (`0x80010000`–`0x8001127B`, `0x80017E84`–`0x80018AB3`, `0x800193AC`–`0x8001954F`, `0x8001C944`–`0x8001CA6B`, `0x800340DC`–`0x800342A3`, `0x80061BF4`–`0x8006290F`); never overwrite those non-text ranges.
