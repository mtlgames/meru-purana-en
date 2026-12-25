# Graphics brief - Meru Purana (PlayStation)

Japanese drawn as graphics is redrawn in English by `tools/gfx.py`, from `gfx/*.tsv` (wording) and `fonts/` (open-licence
fonts). `tools/build.py` calls `gfx.patch_tree(tree)` on the unpacked disc; the images are never edited by hand.

## Rules
- All 7 files are uncompressed TIMs (`docs/re/graphics.md`): same file size, same CLUT block, same dimensions. Only pixel
  indices inside the declared rects change. Extracted originals: `work/disc/tree/<dir>/<file>.TIM`; never write there:
  `patch_tree()` gets the tree to patch, tests use a temp copy.
- Only fonts under `fonts/` with their licence file beside them (OFL, CC0, Apache; from github.com/google/fonts), listed in
  `docs/fonts.md`; never `C:/Windows/Fonts`. Pixel fonts only at their native size, no antialiasing on small text.
- Match the original's colour, outline or glow, position. Inpaint over artwork; don't leave a flat box on a picture.
- Spellings: `glossary.md`. Full words.
- Check each image zoomed against the original (`python -X utf8 tools/run_skill.py sheet.py EN.png --compare JP.png --zoom 3
  --out work/gfx/x.png`) and with `rectcover.py` (`python -X utf8 tools/run_skill.py rectcover.py --help`).

## What the game draws (from the code)
| File | Sprite rects (u,v,w,h) | Notes |
|---|---|---|
| `IVN2/OPE8.TIM` 4bpp 256x256 | credits: ten blocks, block i at u=(i//5)*128, v=(i%5)*36, 128x36 each; logo: 0,181,256,64 | one block on screen at a time, over moving sky, so text must stay inside its block. White ink on index 0 = transparent. Blocks 5 and 9 are empty |
| `IVN/ED12.TIM` 4bpp 256x256 | 0,0,128,256 then 128,0,128,240 scroll up as one column; 128,240,128,16 = "The End" | white ink, index 0 transparent |
| `IVN2/EV4.TIM` 8bpp 256x168 | whole image | gold-gradient banner under the picture |
| `MAIN/OVER.TIM` 8bpp 128x128 | whole image | small white word above the fallen character |
| `MAIN/ICON.TIM` 4bpp 256x256 | atlas | unknown which of its Japanese words are drawn |
| `MAIN/LO.TIM` 8bpp 216x56, `IVN/ED11.TIM` 4bpp 256x128 | whole image | Gust company logo in brush strokes |
| `IVN/AIR0.TIM` 8bpp 256x256 | atlas | tiny artist's note in an empty margin |

## Wording
- OPE8 blocks: 0 `Original Work` / `"Meru Purana"` / `Kanaigayama Shobo`. 1 `Reference Material` / `Nomad Travel Society` /
  `YEC.OB`. 2 `Music` / `Toshiharu Yamanishi`. 3 `Program` `Kenichi Takanashi` / `Assist` `Yuji Higuchi`. 4 `Image
  Cooperation` / `Masahiko Ichimaru` / `Masanori Sakurai` / `Yasuhiro Iiyama`. 6 `Production` / `Minako Kasuga`.
  7 keeps `(C)GUST CO.,LTD 1996` (already English: leave its pixels alone). 8 `Planning & Direction` / `Itaru Okazawa`.
  Logo: `MERU PURANA`, one line, as heavy and as big as the Japanese logo.
- ED12 left: `Production` / `Kenichi Takanashi` / `Toshiharu Yamanishi` / `Yuji Higuchi` / `Minako Kasuga` / `Itaru Okazawa` /
  `Tadanobu Inoue`; `Image Cooperation` / `Masahiko Ichimaru` / `Masanori Sakurai` / `Yasuhiro Iiyama` / `(Winds)`; `Theme
  Song` / `Meru Purana` / `Composed by` `Toshiharu Yamanishi`. Right (soundtrack, in order): `Vasanta`, `Grishma`, `Varsha`,
  `Hemanta`, `Sharad`, `Shishira`, `Battle Song`, `Army of the Overlord`, `Budding`, `Wandering People`, `Meru Purana`,
  `Force`, `Vritra`, `Memory of Time`, `Wings of Light`, `Weathering`, `Morning of Departure`, `One Seed`, `Sutra`,
  `(In track order)`. Last strip: `The End`.
- EV4 `Conquest!`. OVER `Ow ow ow...`. LO and ED11 `GUST`, brush-lettered like the original (LO keeps Mesha's portrait).
- ICON: `ロードショー` `ROAD SHOW`, `メールプラーナ` `MERU PURANA`, partial `ケン` cleared. AIR0: the note cleared to its margin.
