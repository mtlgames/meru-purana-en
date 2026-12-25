# Fonts

Every font or glyph sheet the build reads ends up inside the released patch, so its licence must allow that. One row
per file; a font with no known licence doesn't go into a release.

| File | Source (URL, version) | Licence | Redistributable in a patch | Used for | Changes made |
|---|---|---|---|---|---|
| `tools/fonts.py` (`_VWF_SPEC`) | Drawn for this project | MIT, same as repo | yes | System A dialogue VWF (`14px` tall, `3–8px` advance, 95 ASCII glyphs) | - |
| `tools/fonts.py` (`FONT_6X12`, `_MICRO_3X6`) | Drawn for this project | MIT, same as repo | yes | System B/C `6×12` shaded half-width font & System D direct-blit labels in `MAIN/FONT.TIM` | - |
| `fonts/BitcountPropSingle.ttf` | github.com/google/fonts `ofl/bitcountpropsingle`, main, 2026-12-25 | OFL 1.1 (`BitcountPropSingle-OFL.txt`) | yes | Graphics: staff credits (`OPE8`, `ED12`) at 10px, "The End" at 20px | File renamed, axis list dropped from the name |
| `fonts/Micro5-Regular.ttf` | github.com/google/fonts `ofl/micro5`, main, 2026-12-25 | OFL 1.1 (`Micro5-OFL.txt`) | yes | Graphics: `ICON` "ROAD SHOW" at 11px | - |
| `fonts/Tiny5.ttf` | github.com/google/fonts `ofl/tiny5`, main, 2026-12-25 | OFL 1.1 (`Tiny5-OFL.txt`) | yes | Graphics: `OVER` at 8px, `ICON` logo (glyphs widened 1.5x) | File renamed, axis list dropped from the name |
| `fonts/Anton-Regular.ttf` | github.com/google/fonts `ofl/anton`, main, 2026-12-25 | OFL 1.1 (`Anton-OFL.txt`) | yes | Graphics: `OPE8` title logo | - |
| `fonts/PlayfairDisplay.ttf` | github.com/google/fonts `ofl/playfairdisplay`, main, 2026-12-25 | OFL 1.1 (`PlayfairDisplay-OFL.txt`) | yes | Graphics: `EV4` banner, weight 800 | File renamed, axis list dropped from the name |
| `fonts/PermanentMarker-Regular.ttf` | github.com/google/fonts `apache/permanentmarker`, main, 2026-12-25 | Apache 2.0 (`PermanentMarker-LICENSE.txt`) | yes | Graphics: brush "GUST" (`LO`, `ED11`) | - |
