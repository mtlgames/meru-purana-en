# Meru Purana (PS1) — English Fan Translation v{VERSION}

Unofficial English fan translation of **Meru Purana** (メールプラーナ; PlayStation, Gust, 1996, `SLPS-00359`).
This archive contains only the `.xdelta` patch and this README; no game data or pre-patched disc images are included.

## Translation status

| Part | Status |
|---|---|
| Dialogue / story (Normal Scenarios 1–6, Extra Scenarios 1–6, 527 Event Library conversations, map banter) | Translated (100% — 0 leftover Shift-JIS) |
| Menus, items, battle commands, character bios, system messages, PS1 Memory Card save titles | Translated (100%) |
| Title logo, Gust splash/ending logos, Conquest banner, Game Over graphic, HUD/font sheets | Translated (all 9 surveyed graphics files) |
| Opening and ending staff credits + 19-track soundtrack list | Translated (100%) |

## Supported disc dump (Redump)

Apply the patch to **Track 01** (`Meru Purana (Japan) (Track 01).bin`) of the 21-track Japanese Redump BIN/CUE dump
(`SLPS-00359`). Keep your original `.cue` and Tracks 02–21 (CD audio) untouched.

- **Original Track 01:** {BASE}
- **Patched Track 01 (v{VERSION}):** {PATCHED}
- **Original Track 01 MD5:** `b3e22bd9bfee00b0a8cea26de193a2a2`

## How to patch and play

1. Apply `MeruPurana_EN_v{VERSION}.xdelta` to a clean `Meru Purana (Japan) (Track 01).bin` using **xdelta3** or
   **Delta Patcher**.
2. Keep the patched Track 01 `.bin` alongside your original `.cue` and Tracks 02–21 `.bin` audio tracks (if you rename
   Track 01, update the first `FILE` entry in the `.cue` to match).
3. **Cold boot:** always start the patched game from a cold boot. Never load savestates taken on the Japanese disc or
   an older version of the patch, as savestates preserve old code and VRAM. Standard PlayStation Memory Card saves
   (`.mcd`) work normally across versions.
4. **Controls:** Circle confirms and advances dialogue; X cancels and opens the Pause Menu on the map.

## Tested environment

- Tested in **PCSX-Redux** (QA fork `qa-2` with SCPH-5500 Japanese BIOS) across full visual-QA tours, stress saves,
  text coverage verification, and turn-by-turn playtests of all scenarios, battles, menus, save/load, and endings.

## Known issues

- None known.

## Credits and licence

- Original game: **Meru Purana** (c) Gust, 1996. Unofficial fan translation; not affiliated with Gust. Do not share
  pre-patched ROMs or disc images.
- Fonts: project MIT pixel fonts plus OFL 1.1 (`BitcountPropSingle`, `Micro5`, `Tiny5`, `Anton`, `PlayfairDisplay`) and
  Apache 2.0 (`PermanentMarker`) fonts; full licences are in the source repository (`docs/fonts.md`).
- Tools: PCSX-Redux, mkpsxiso, armips, xdelta3.
- Translation and build tools: MIT licence.
- AI disclosure: made with extensive AI assistance (Claude by Anthropic and Gemini by Google). Bug reports and
  corrections are welcome on the project's GitHub issue tracker.
