# Graphics Text Survey

Exhaustive visual + OCR (`ocr_jp.py`) + 4bpp index-map sweep of **all 71 `.TIM` files** on the disc (`work/recon/sheets/tim_sheet_00..05.png` and `tim_4bpp_index.png`), plus embedded-TIM checks on `SLPS_003.59` (0 hits) and all 10 `ANIME/*.ANM` files (0 hits). All findings below are **verified**.

## 1. TIM Files Containing Japanese Text (In-Scope Survey)

| File | Format / Size | VRAM Pos / CLUTs | Japanese Elements | Plan / Ruling (D3, D5) | Status |
|---|---|---|---|---|---|
| `IVN2/OPE8.TIM` | 4bpp 256×256 | `(896,0)`, 16 CLUTs `(16,496)` | Opening credits (`原作「メールプラーナ」金井ヶ山書房`, `資料提供 遊牧民の旅研究会 YEC.OB`, `制作進行 春日美奈子`, `音楽 山西利治`, `プログラム 高梨健一`, `アシスト 樋口裕司`, `企画・監督 岡澤 格`, `画像協力 市丸雅彦 櫻井政則 飯山恭弘`) + large title logo **`メールプラーナ`** | Translate all credits to English (D3). Title logo: redraw as English `MERU PURANA` (official English spelling is already in `MAIN/BAK.TIM`, so per D5 translate logo too; verify in Phase 2/6) | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `IVN/ED12.TIM` | 4bpp 256×256 | `(448,256)`, 16 CLUTs `(16,496)` | Ending credits (`制作`, staff names, `画像協力`, `（ウィンズ）`, `テーマ曲 メール・プラーナ 作曲 山西利治`), full 19-track soundtrack list (`ヴァサンタ`..`スートラ`, `（トラック順）`), and `おわり` ("The End") | Translate all to English (D3, D5) | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `IVN2/EV4.TIM` | 8bpp 256×168 | `(512,0)`, 1 CLUT `(0,486)` | Conquest victory graphic with gold gradient banner **`征服！`** ("Conquest!") | Redraw `征服！` in English (D5) | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `MAIN/OVER.TIM` | 8bpp 128×128 | `(448,128)`, 1 CLUT `(0,484)` | Game Over background with **`イテテ`** ("Ouch!" / "Ow...") drawn above fallen character | Redraw `イテテ` in English (D5) | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `MAIN/ICON.TIM` | 4bpp 256×256 | `(320,0)`, 16 CLUTs `(16,496)` | Main HUD/UI icon atlas containing **`ロードショー`**, **`メールプラーナ`**, and partial **`ケン`** at bottom-right (alongside English `VS`, `GAME OVER`, `LV UP!`, `PLUS`, `LR`, `AT`, `DF`, `MP`, `OK`, `GUST`, `0-9 A-Z ()`) | Check in Phase 2/5 which of `ロードショー` / `メールプラーナ` / `ケン` are rendered on screen; redraw all visible JP elements in English (D5) | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `MAIN/FONT.TIM` | 4bpp 256×256 | `(384,0)`, 16 CLUTs `(16,496)` | 12×12 sprite font sheet (21×21 grid): punct, `0-9`, `A-Z`, 3 icons, hiragana, katakana, and ~100 UI/battle/item kanji (used by `0x800A1D1C`, `0x800A24FC`, UV tables, and direct 24×12 blits like `決定`, `攻撃`..`退却`) | Engine font/UI work in Phase 5–6 (add crisp narrow/VWF English glyphs and/or replace direct-blit 24×12 battle/confirm/stat labels) | redrawn in English (`tools/fonts.py`, patched by `tools/insert.py`) |
| `MAIN/LO.TIM` | 8bpp 216×56 | `(512,0)`, 1 CLUT `(0,486)` | Boot splash gold calligraphy **`ガスト`** (Gust company logo) + Mesha portrait (verified live on frame 1000 of `boot_probe/sheet.png`) | Company logo — check in Phase 6 whether to redraw as `GUST` or keep original Gust calligraphy logo (note `MAIN/ICON.TIM` already has English `GUST` logo) | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `IVN/ED11.TIM` | 4bpp 256×128 | `(960,384)`, 16 CLUTs `(16,496)` | Ending white calligraphy **`ガスト`** (Gust company logo) | Same ruling as `MAIN/LO.TIM` | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |
| `IVN/AIR0.TIM` | 8bpp 256×256 | `(384,384)`, 1 CLUT `(0,490)` | Tiny artist annotation **`バイク前`** in empty margin below a sprite | Likely unrendered margin note (guess); verify sprite UVs in Phase 2/6 and clear or translate if ever displayed | redrawn in English (`tools/gfx.py`, `gfx/credits.tsv`) |

## 2. TIM Files Confirmed Free of Japanese Text (62 of 71, verified)
- `HAIKEI/JIME0..6.TIM`, `HAIKEI/SORA0..6.TIM` (14 files): ground & sky textures.
- `TYPE/TYPE0..7.TIM` (8 files): character animation sprites.
- `MAIN/BAK.TIM` (1 file): tiled purple background — **already English (`MERU PURANA`)**!
- `MAIN/KAO0..2.TIM` (3 files): 108 character portraits (only tiny English `OFF` tags in margin of `KAO1`).
- `MAIN/MAHO0..1.TIM` (2 files): battle/magic effect sprites.
- `IVN/BURI.TIM`, `BURI1.TIM`, `ED00..10.TIM`, `EDX0..3.TIM` (17 files): event/ending art & sprites (`EDX2.TIM` has decorative ancient Sanskrit/Tibetan stone carving, not Japanese).
- `IVN2/EV0..3.TIM`, `EV5.TIM`, `HEN.TIM`, `IV1.TIM`, `MEM0..1.TIM`, `OPE0..7.TIM` (17 files): event/opening art & sprites (`EV1.TIM` & `OPE1.TIM` have decorative ancient stone relief script, not Japanese).

## 3. Non-TIM Assets Confirmed Free of Graphics Text (verified)
- `ANIME/*.ANM` (10 files): sprite frame/coordinate animation tables (`21 03 01 40` / `21 03 00 40`); 0 embedded TIMs.
- `SLPS_003.59`: 0 embedded TIMs.
- `MUSIC/*` (3 files): SPU soundbank/sequence data.

## 4. `MAIN/FONT.TIM` 21×21 Grid Map (verified)
Cell size `12×12` px (`u = col * 12`, `v = row * 12`, `0..240`).
- Row 0 (`v=0`): `　、。，．・：；？！０１２３４５６７８９`
- Row 1 (`v=12`): `ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵ`
- Row 2 (`v=24`): `ＶＷＸＹＺ[牛][魔][髑]ぁあぃいぅうぇえぉおかがき`
- Row 3 (`v=36`): `ぎくぐけげこごさざしじすずせぜそぞただちぢ`
- Row 4 (`v=48`): `っつづてでとどなにぬねのはばぱひびぴふぶぷ`
- Row 5 (`v=60`): `へべぺほぼぽまみむめもゃやゅゆょよらりるれ`
- Row 6 (`v=72`): `ろ人わ同盟をんァアィイゥウェエォオカガキギ`
- Row 7 (`v=84`): `クグケゲコゴサザシジスズセゼソゾタダチヂッ`
- Row 8 (`v=96`): `ツヅテデトドナニヌネノハバパヒビピフブプヘ`
- Row 9 (`v=108`): `ベペホボポマミムメモャヤュユョヨラリルレロ`
- Row 10 (`v=120`): `登ワ変化ヲンヴー使盗仲間賊実軍去逃発見度場`
- Row 11 (`v=132`): `取消決定誰行相手成功失負終了提供能続楽何選`
- Row 12 (`v=144`): `作戦助勝利上昇呼力比時敗北下降全員動済送込`
- Row 13 (`v=156`): `他連来攻撃必殺挑発誘導低下応援追加退却名声`
- Row 14 (`v=168`): `家畜匹入手武知魅捕虜速度中遅操作択邪魔信頼`
- Rows 15–20 (`v=180..240`): Cols `0..13` hold a black curved dialogue-corner graphic (`0..159, 184..247`); Cols `14..20` hold 42 item/UI kanji (`紫炎玉指輪飾板 / 藍腕孔雀貝鎧矢 / 枝記憶石伝承虹 / 色目王族金貨月 / 長日翠属消滅目 / 当評価闘切替乱`).
