# Meru Purana — English Fan Translation

Unofficial English fan translation of **Meru Purana** (メールプラーナ; PlayStation, Gust, 1996, `SLPS-00359`). This
repository holds the source text, fonts, graphics redraws, and build tools that generate the `.xdelta` patch; it
contains no game data, and no pre-patched ROMs or disc images are distributed here.

| | |
|---|---|
| ![Title logo](docs/screenshots/title.png) | ![Scenario dialogue](docs/screenshots/dialogue.png) |
| ![Items menu](docs/screenshots/menu.png) | ![Battle command screen](docs/screenshots/battle.png) |

**Found a bug?** [Report it](../../issues/new/choose): untranslated text, typos, overflow, or crashes. Attaching a
memory card (`.mcd`) or screenshot with the menu path helps most.

## Translation status

| Part | Status |
|---|---|
| Dialogue / story (Normal Scenarios 1–6, Extra Scenarios 1–6, 527 Event Library conversations, map banter) | Translated (100% — 0 leftover Shift-JIS via `jp_left.py`) |
| Menus, items, battle commands, character bios, system messages, PS1 Memory Card save titles | Translated (100%) |
| Title logo, Gust splash/ending logos, Conquest banner, Game Over graphic, HUD/font sheets | Translated (all 9 surveyed graphics files redrawn/cleared) |
| Opening and ending staff credits + 19-track soundtrack list | Translated (100%) |

## Supported dump (Redump)

You need your own dump of the Japanese PlayStation disc (`SLPS-00359`, Redump 21-track BIN/CUE). Only **Track 01**
(the data track) is patched; Tracks 02–21 are Redbook CD audio and stay untouched.

- **File:** `Meru Purana (Japan) (Track 01).bin`
- **Size:** `6,108,144` bytes
- **CRC32:** `C1A4EE11`
- **MD5:** `b3e22bd9bfee00b0a8cea26de193a2a2`
- **SHA-1:** `15008f84e8ba00f9ce0f6a87edae96397a69e2ee`

### Patched Track 01 (v1.0)

- **Size:** `6,108,144` bytes
- **CRC32:** `C28A6DD8`
- **MD5:** `d9a5de2e22edf9b473d79c93e152b5cb`
- **SHA-1:** `019083e775bce7d137f4c375a121ae9169f68fae`

## How to patch and play

1. Apply `MeruPurana_EN_v1.0.xdelta` to a clean copy of `Meru Purana (Japan) (Track 01).bin` using **xdelta3** or
   **Delta Patcher**, producing your patched Track 01 `.bin`.
2. Keep your original `.cue` file and Tracks 02–21 `.bin` files in the same folder (or update the first `FILE` line of
   the `.cue` if you gave Track 01 a different filename).
3. **Cold boot:** always start the patched disc from a cold boot. Do not load emulator savestates created on the
   Japanese disc or an earlier patch version (they carry old executable code and VRAM). In-game PlayStation Memory Card
   saves (`.mcd`) carry over cleanly.
4. **Controls:** like the Japanese original, menus and dialogue confirm with **Circle** and cancel / open the map Pause
   Menu with **X**.

## Tested environment

- Tested in **PCSX-Redux** (QA fork `qa-2` with SCPH-5500 Japanese BIOS) across all 37 debug scenes, 108 paired EN/JP
  visual-QA sheets, full text coverage (`6,049/6,061` live strings shown, 12 blanked drop-shadow twins waived), stress
  saves, and turn-by-turn playtests of Normal Scenarios 1–6, Extra Scenarios 1 & 6, No Scenario, battles, menus,
  save/load, Pair Events, Conquest, Game Over, and Ending/Credits.

## Known issues

- None known.

## Building from source

Needs Python 3.12+ and your own 21-track BIN/CUE dump in `rom/`. Track 01 is verified against `rom.sha1` before every
build (`python -X utf8 tools/check_rom.py`).

```sh
python -X utf8 tools/build.py          # -> build/meru-purana_en.bin + build/meru-purana_en.cue
python -X utf8 tools/check.py          # lint, width gate, and full pytest suite
```

## What's here

| Path | What it is |
|---|---|
| `glossary.md` | Binding names, terms, and style rules. |
| `script/` | Extracted Japanese + English script JSONs (6,061 entries). |
| `asm/` | MIPS R3000 VWF, half-width sprite, layout, and Memory Card title hooks (`armips`). |
| `tools/` | Python build, insertion, graphics redraw, QA tour, and release scripts. |
| `tests/` | pytest suite (ROM-dependent tests skip when the dump is absent). |
| `docs/re/` | Reverse-engineering notes (`disc-and-memory.md`, `text.md`, `graphics.md`). |
| `docs/decisions.md`, `docs/status.md`, `docs/status.json` | Project rulings, current progress, and machine-readable phase checks. |
| `docs/fonts.md` | Fonts used and their licences. |
| `AGENTS.md` | Instructions for coding agents (`CLAUDE.md` points to it). |

## Support

If you enjoy this translation, you can support my work on Ko-fi:

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/minhnhattonthat)

## Credits and licence

- Original game: **Meru Purana** (c) Gust, 1996. This is an unofficial fan translation and is not affiliated with Gust.
  Do not share pre-patched ROMs or disc images.
- Fonts: custom pixel VWF and `6×12` fonts (MIT) plus open-licensed Google Fonts (`BitcountPropSingle`, `Micro5`,
  `Tiny5`, `Anton`, `PlayfairDisplay` under OFL 1.1; `PermanentMarker` under Apache 2.0 — see `docs/fonts.md`).
- Tools: PCSX-Redux, mkpsxiso, armips, xdelta3.
- Tools and English translation: MIT. The original Japanese text is Gust's and is included only so the translation can
  be checked against it.
- AI disclosure: this translation and tooling were made with extensive AI assistance (Claude by Anthropic and Gemini by
  Google). Corrections and pull requests are very welcome.
