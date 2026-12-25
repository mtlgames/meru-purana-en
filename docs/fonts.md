# Fonts

Every font or glyph sheet the build reads ends up inside the released patch, so its licence must allow that. One row
per file; a font with no known licence doesn't go into a release.

| File | Source (URL, version) | Licence | Redistributable in a patch | Used for | Changes made |
|---|---|---|---|---|---|
| `tools/fonts.py` (`_VWF_SPEC`) | Drawn for this project | MIT, same as repo | yes | System A dialogue VWF (`14px` tall, `3–8px` advance, 95 ASCII glyphs) | - |
| `tools/fonts.py` (`FONT_6X12`, `_MICRO_3X6`) | Drawn for this project | MIT, same as repo | yes | System B/C `6×12` shaded half-width font & System D direct-blit labels in `MAIN/FONT.TIM` | - |
