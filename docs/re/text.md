# Text Engine, Encoding, Pointers, and Tables

All findings below are **verified** by disassembly of `SLPS_003.59`, exhaustive binary scanning, and live PCSX-Redux breakpoint traces (`work/recon/boot_probe/log.txt`).

## 1. The Four Text Rendering Systems (verified)

Meru Purana uses **four distinct mechanisms** to draw text. All four sit in `0x800A16D4`–`0x800A2660` (plus direct GPU sprite setup in UI modules):

### System A: BIOS Kanji Renderer (`0x800A16D4` -> `0x800A18A4` -> `0x800A1C6C` -> BIOS `B0:51`)
- **Verified** by disassembly and live breakpoint hits at frames 1109, 1567, 2069, 2195, 2381, 2567, 2783, 2938, 3124 (`work/recon/boot_probe/log.txt`).
- **Used for:** All dialogue boxes, scenario intros, tutorials, help text, character bios, item descriptions, save/load messages, chapter titles, ending narration, and `SERIF0..6.MDF` banter (~5,200+ EXE strings + 1,008 `SERIF` records).
- **Struct passed in `$a0`:**
  - `+0x00` (`u32`): `const char *text` (NUL-terminated Shift-JIS string; 2 bytes per glyph, no newline code — lines are padded to `cols` with fullwidth space `81 40`).
  - `+0x06` (`s16`): `cols` (typically `15` or `16` fullwidth chars = 240 or 256 px; `6` for the `グラーマは消滅しました` banner at `0x800D9708`).
  - `+0x08` (`s16`): `rows` (typically `3`, `2` for `0x800D9710`).
  - `+0x0A` (`s16`): `vram_x` (typically `320` = `0x140`, in 16-bit VRAM halfwords).
  - `+0x0C` (`s16`): `vram_y` (typically `208` = `0xD0`, in VRAM pixels).
- **How it draws:** For each `row` (`0..rows-1`) and `col` (`0..cols-1`), stops if `*ptr == 0`, calls `0x800A18A4(ptr, stack_buf)` which invokes `Krom2RawAdd` (`0x800FFF44`, BIOS `B0:51`) to fetch the 15×15 1bpp BIOS glyph, expands it to a 16×16 4bpp tile (4 halfwords × 16 rows = 128 bytes) with vertical gradient indices, and calls `LoadImage` (`0x8010084C`) to upload to `(vram_x + col*4, vram_y + row*16)`. Advances `ptr += 2`.
- **Only 4 callers in the entire EXE:**
  - `0x800C7530` (main dialogue/message window; display routine `0x800C75A0` counts 2-byte chars via `addiu $v1, $v1, 2` to cap sprite widths at `0xF0` = 240 px — patched in Phase 5 `asm/engine.asm` to skip `strlen/2` and always display full `0xF0` row sprites!)
  - `0x800D972C` (`グラーマは消滅しました` banner, `0x8012DB5C`, 6×2 = 96×32 px; Row 1 must start with 4 spaces = 16 px indent to clear the round Grama emblem)
  - `0x800DC828` (color-prefixed narration at `0x8001BED4`; reads 1-byte CLUT index at `*s1` and passes `s1 + 1` as text!)
  - `0x800F4204` (scenario/battle/pair-event dialogue window, `cols=16`, `rows=3`; display routine `0x800F4224` also counted 2-byte chars and capped sprite width at `0xF0` = 240 px — patched in Phase 5 `asm/engine.asm` to skip `strlen/2` and always display `0xF0`!)
- **Phase 5 English VWF engine (implemented & verified):** `asm/engine.asm` hooks `0x800A16D4` -> `0x800A18A4..0x800A1C97` (leaving CLUT uploader `0x800A182C..0x800A18A3` intact), rendering 1-byte 14px VWF ASCII (`0x20..0x7E`, `\n`, `0x1F` zero-width pad for 16-byte dynamic name copies, plus runtime Shift-JIS `0x8140` / `0x824F..0x829A` support for Event Library and Save-slot numbers/letters) into a stack 4bpp row buffer uploaded via 1 `LoadImage` per row. Font data (1,632 B) lives at `0x80061400..0x80061A5F`.
- **Two-letter codes (Phase 6, seen in the 37-scene tour):** the full English is 327 KB and the reclaimed `.rdata` pool is 319 KB, so bytes `0x83..0xFE` in System A pointer strings each draw two letters (table: 248 B at `0x80061A60`, `tbl/dte.txt`, encoder `tools/dte.py`, expanded in `sysa_vwf_render` with the second letter waiting in `$t9`). Strings with name slots, `%` formats, fixed 90-byte records, SERIF and Systems B/C stay plain ASCII. `python -X utf8 tools/dte.py` retrains the table after large text changes.

### System B: `MAIN/FONT.TIM` Shift-JIS Sprite String Renderer (`0x800A1D1C`) + Number Renderer (`0x800A208C`)
- **Verified** by disassembly (`0x800A1C98`–`0x800A235C`) and live breakpoint hits at frames 1568, 2195, 2381 (`work/recon/boot_probe/log.txt`).
- **29 callers** across menus/UI (`0x80094E44`..`0x8011AEA8`); every caller initializes **21 (`0x15`) `SPRT` slots** via `0x800A1C98`.
- **Phase 5 English hook (implemented & verified):** `asm/engine.asm` replaces `0x800A1D1C` with a dual-mode `6×12` half-width ASCII (`w=6, h=12`, 32×3 atlas at `x=0..191, y=36..71` in `MAIN/FONT.TIM`, `cols*2` half-width limit, hard-capped at 21 sprites, `0x1F` invisible pad) + Shift-JIS fallback renderer.
- **Note on drop-shadow overlay twins (verified in Phase 5):** All `_ovl` tables (`ctrl_label_18b_ovl`, `scen_label_10b_ovl`, `uv_prompt_8_ovl`, `uv_trade_prompt_7_ovl`, `uv_fame_up_6_ovl`, `uv_result_8_ovl`, plus `0x8011DA24..0x8011DC45` = 13 × 42 B popup twins and 3 hardcoded `u=0x60, v=0` sprites at `0x80097A70`, `0x800A05C4`, `0x800D7840`) existed solely to draw black `(x+1, y+1)` shadows for unshaded Row 0–2 punctuation/ASCII (`？`, `！`, `0-9`, `A-Z`). Phase 5 disables the 3 hardcoded `？` sprites in `asm/engine.asm` and blanks `0x8011DA24` in `tools/insert.py`.
- **Used for:** Title mode menu (`コンティニュー`, `スタート`, `ノーシナリオ`), controller labels (`：コントローラ１`), scenario labels (`シナリオ１..６`), party headers (`グラーマ`, `メンバー`, `カラー`), character names (`0x80126C80`, 108 names), etc.
- **Struct passed in `$a1`** (`$a0` = `SPRT` primitive array):
  - `+0x00` (`u32`): `const char *text`
  - `+0x04` (`s16`): `x`, `+0x06` (`s16`): `y`
  - `+0x08` (`s16`): `cols` (max chars per row), `+0x0A` (`s16`): `rows`
  - `+0x0C` (`s16`): `x_kerning` (added to `12` px step), `+0x0E` (`s16`): `y_spacing`
  - `+0x10..+0x12` (`u8[3]`): RGB tint, `+0x14` (`s16`): CLUT index (`0x80124032 + idx*2`), `+0x16` (`s16`, output): sprite count drawn.
- **Control codes in `0x800A1D1C`:**
  - `0x8197` (`＠`): early string terminator (note: `0x800A1D1C` stops at `cols * rows` OR `0x8197`; it does NOT check for `0x00`!).
  - `0x81AB` (`↓`): newline (resets `x`, advances `y += 12 + y_spacing`).
  - `0x8140` (`　`): space (advances `x` without emitting a `SPRT`).
  - `0x8383` workaround (`0x800A1DA4`): handles a Shift-JIS `0x835C` (`ソ`) compiler-escape quirk when followed by a non-table byte.
- **UV lookup tables in `.data`** (`uint16 u, uint16 v`, 4 bytes/entry, indexing `MAIN/FONT.TIM` 12×12 grid):
  - `0x80126074`: punctuation `0x8140`–`0x8149` (10 entries)
  - `0x8012609C`: fullwidth digits `0x824F`–`0x8258` (`０`–`９`, 10 entries; also used by `0x800A208C` number renderer)
  - `0x801260C4`: fullwidth uppercase `0x8260`–`0x8279` (`Ａ`–`Ｚ`, 26 entries)
  - `0x8012612C`: hiragana `0x829F`–`0x82F1` (83 entries)
  - `0x80126278`: katakana `0x8340`–`0x8396` (87 entries, last 2 unused)
  - `0x58($gp)` (`0x80145A78`): `ー` (`0x815B`) = `(84, 120)`

### System C: `MAIN/FONT.TIM` UV-Coordinate Label Tables (verified)
A major discovery of Phase 1: **most UI menu labels, battle status banners, prompts, and item names are NOT stored as Shift-JIS** — they are stored as raw `(u, v)` pixel coordinates into the 12×12 grid of `MAIN/FONT.TIM` (`u, v ∈ {0, 12, 24, ..., 240}`), in three sub-formats:
1. **`[u8 len, (u8 u, u8 v) * 8]` (17 bytes/record)** — rendered by `0x800A24FC` / `0x800A25C8` (3 callers each):
   - `0x801263CC`–`0x8012651F`: **20 item names** (`紫炎玉の指輪` .. `むすめ`), matching the 20 Shift-JIS item names at `0x80127AB8`.
2. **`[u16 len, (u16 u, u16 v) * 10]` (42 bytes/record)** — confirmation/event popups:
   - `0x8011D800`–`0x8011DA21`: 13 popup prompts (`助けを呼びますか？`, `全員行動済みです`, `　決定？　`, `行くのをやめますか？`, `定員オーバーです`, `盗族がでました！`, `まもりてがでました！`, `家畜をもらった！`, `実行できません！`, `仲間にしますか？`, `仲間の信頼が変化`, `助けは呼べません！`, `失敗しました　　`).
3. **Fixed-length `(u8 u, u8 v)` and `(u16 u, u16 v)` arrays** in `.rdata` and `.data` (see Section 4 below for the complete list!).

### System D: Direct Hardcoded `MAIN/FONT.TIM` Sprite Blits (verified)
- Some UI buttons crop 12×12 or 24×12 multi-kanji rectangles directly out of `MAIN/FONT.TIM` via immediate coordinates in `.text`:
  - `0x80096CC0` and `0x800C4BCC`: immediate `u=24, v=132, w=24, h=12` -> **`決定`** (Confirm).
  - `0x800C4C18`: loop of 5 `24×12` sprites for battle commands from `MAIN/FONT.TIM` Row 13 (`v=156`: `攻撃`, `必殺`, `挑発`, `誘導`, `低下`, `応援`, `追加`, `退却` at `u = 36 + i*24`).
  - Stat icons `武` `(60,168)`, `知` `(72,168)`, `魅` `(84,168)` on character status windows (observed on live frame 2200 in `boot_probe/sheet.png`).
  - All 33 functions referencing `0x80124030` (`MAIN/FONT.TIM` tpage) are catalogued in Phase 1 recon (`work/scratch/recon8.py`) and will be audited completely in Phase 4/5.

---

## 2. Shift-JIS Pointer Tables in `SLPS_003.59` (verified)

All pointers are 32-bit little-endian PS1 RAM addresses (`0x80010000`–`0x80145FFF`), pointing to NUL-terminated Shift-JIS strings in `.rdata` (and a few short strings in `.data` `0x80145B88`–`0x80145C7F`).

| Table RAM Range | Stride | Ptr Offset | Slots | Unique Strings | Target Range | Description |
|---|---:|---:|---:|---:|---|---|
| `0x801235EC`–`0x80123C83` | 4 / 8 | +0 / +4 | 344 | 343 | `0x8001127C`–`0x80017E83` | 5 sub-tables: battle start (18 ptrs), diplomacy/info (60 pairs), reinforcements (30 ptrs), season events (18 pairs), character bios & tips (218 ptrs; `0x80015C68` verified live) |
| `0x8012D894`–`0x8012D903` | 4 | +0 | 28 | 28 | `0x80018AB4`–`0x800193AB` | Friendly-fire lines (18) + mode/setup/memcard prompts (10; `0x80019378` verified live) |
| `0x8012DB78`–`0x8012DDBF` | 4 | +0 | 146 | 146 | `0x80019718`–`0x8001BE7C` | Manual, gameplay tips, hints |
| `0x80130B44`–`0x801333EB` | 8 | +4 | 1,301 | 1,290 | `0x8001CA6C`–`0x8002F36F` (+`.data`) | Scenario dialogue `{ u32 speaker_id, char *text }` across 12 scripts (Normal 1–6, Ura 1–6) indexed by `0x801333EC`–`0x8013341B` |
| `0x8013346C`–`0x80133B6B` | 8 | +4 | 224 | 223 | `0x8002F4D8`–`0x800322BB` (+`.data`) | Battle/boss dialogue `{ u32 speaker_id, char *text }` |
| `0x80133D6C`–`0x80133DEB` | 4 | +0 | 32 | 32 | `0x80032498`–`0x800330B4` | Season narration intros (`ヴァサンタ（春）`, etc.) |
| `0x80134044`–`0x801340E7` | 4 | +0 | 41 | 41 | `0x80033490`–`0x80033DDD` | System/management menu help descriptions |
| `0x80134C58`–`0x8013AE97` | 8 | +4 | 3,142 | 3,098 | `0x800342A4`–`0x80061BF1` (+`.data`) | Character-pair event conversations `{ u32 speaker_id, char *text }` (2 zero slots at `0x80138128`–`0x80138137` skipped); indexed by 527 × 20-byte headers in `0x8013AE98`–`0x8013D7C3` |
| `0x80145B40`–`0x80145B57` | 4 | +0 | 6 | 6 | `0x80019550`–`0x800196BC` | Battle rules tutorial |
| `0x80145C08`–`0x80145C1F` | 4 | +0 | 6 | 6 | `0x80033118`–`0x8003336D` | Chapter title cards (`始まりの章` .. `メール・プラーナ 最終夜`) |
| **Total** | | | **5,270** | **5,213** | | |

---

## 3. Inline / Fixed-Stride Shift-JIS Tables & Direct Code Refs (verified)

Strings NOT reached via the pointer tables above (reached by base `lui`/`addiu` + index * stride):

| RAM Range | Format / Stride | Count | Description & Notes |
|---|---|---:|---|
| `0x80018644`–`0x8001865F` | 3 NUL-term strings (base `0x80018644` from `0x800C6BFC`) | 3 | `グラーマ`, `メンバー`, `カラー　` (copied to stack for `0x800A1D1C`; verified live) |
| `0x80019018`–`0x80019073` | Single string ref'd from `0x800D2EEC` | 1 | `案内役のメーシャです。いまディスクを読んでるからちょっと待っててね。` (verified live) |
| `0x80019148`–`0x800193AB` | Code-ref'd strings (e.g. `0x80019270`, `0x800192C0`, `0x8001931C`, `0x80019378`) | ~12 | Setup/memory-card/mode prompts (verified live) |
| `0x8001BED4`–`0x8001C93F` | **Stride 92 (`0x5C`)**: `[u8 clut_idx, char text[90], u8 0]` (base `0x8001BED4` from `0x800DC24C`) | 29 | Color-prefixed story/opening/ending cutscene dialogue (`0x800DC828`); **keep byte 0 intact!** |
| `0x8002F370`–`0x8002F380` | Single string (`16` B + NUL, ref at `0x800E9B44`) | 1 | `キャスト　　　　` (ending cast roll header via System B `0x800A1D1C`) |
| `0x80033DEC`–`0x800340DB` | **Stride 94 (`0x5E`)**: `[u16 prefix, char text[90], u8 0, u8 0]` | 8 | Event-library condition templates (`Ｎｏ　　０...が...に出会うとおこるのよ。`) + book color legend (`0x80034080`) |
| `0x800341E0`–`0x80034200` | Fixed strings (`6` B + `6` B + `16` B, NUL-term) | 3 | `セーブ`, `ロード`, `なし　　　　　　` |
| `0x8011FD64`–`0x80123243` | **Stride 94**: 144 records (initial `SERIF` RAM buffer in `.data`) | 144 | Nearly identical to `SERIF0.MDF` (18-byte diff in rec 75); overwritten on CD load by `0x800A5E24`, still patch to match `SERIF0.MDF` |
| `0x80123244`–`0x801235EB` | 2 × stride 91 (`0x80123244`, ref `0x80065428`) + 8 × stride 94 SERIF-hdr (`0x801232FC`, ref `0x80064D70`) | 10 | Alliance, espionage, treasure-trade, and prisoner-exchange advice lines |
| `0x80126C80`–`0x80127777` | **Stride 26**: `[char name[16], u8 0, u8 stats[9]]` | 108 | **All 108 character names** (`アディティ` .. `メーシャ`), padded with `　` (`81 40`). Bytes 17–25 are live stats (Str, Int, Charm, Age, etc.) — **never overwrite bytes 17–25!** |
| `0x80127AB8`–`0x80127C1F` | **Stride 18**: `[char name[16], u8 0, u8 id_or_flag]` | 20 | **All 20 item names** (`紫炎玉の指輪` .. `むすめ`); byte 17 is a live struct byte — **never overwrite byte 17!** |
| `0x801283B8`–`0x801285FF` | Blank clear (`90` B) + 4 × `29` B + 5 × `43` B | 10 | 45-space clear buffer (`0x801283B8`, `data`) + 9 fullwidth English battle combo/bonus banners (`ＵＳＥ　ＣＯＭＭＡＮＤ` .. `ＳＰＥＣＩＡＬＦＩＮＩＳＨ！　ＰＴＳ`) |
| `0x8012D904`–`0x8012DB77` | Fixed-stride arrays (`15` B, `19` B, `11` B, `25` B) | 38 | Mode menu (`コンティニュー`, `スタート`, `ノーシナリオ`), controller labels (`：ＣＰＵ`..`：コントローラ２Ｄ`) + **drop-shadow/highlight overlay twin** (`0x8012DA05`–`0x8012DAD7` drawn at `x+1, y+1`!), `シナリオ１..６` + overlay twin, `グラーマは消滅しました` (`0x8012DB5C`) |
| `0x801340E8`–`0x80134971` | **Stride 91 (`0x5B`)**: 90-byte SJIS + NUL | 24 | 20 item descriptions (`紫炎玉の指輪...` .. `むすめ...`) + 4 save-slot info templates (`ノーシナリオ`, `普通のシナリオ`, `裏シナリオ`, `ここにはデータがありません。`) |
| `0x80134B28`–`0x80134C57` | `64` B + `65` B × 3 | 4 | `？？...？` placeholder (`data`) + 3 PS1 Memory Card save title templates (`メールプラーナ ノーシナリオ / 普通のシナリオ / 裏シナリオ`) — note PS1 BIOS memcard manager displays Shift-JIS! `asm/engine.asm` patches `0x800FE5E0` (load `0x800FEAC4` never reads the `SC` title back) so No Scenario writes 8 Gramas at `0x30..0x3F` (chars 24..31) and Normal/Extra write the chapter digit at `0x3E..0x3F` (char 31), keeping full glossary mode names. |
| `0x80145984`–`0x801459DC` | Single string (`88` B + NUL, ref at `0x8011BA30`, speaker `0x6B` = Mesha) | 1 | `♪♪♪　サウンドをお楽しみください　♪♪♪` (Sound Test / CD player message) |
| `0x80145B88`–`0x80145C7F` | Short strings in `.data` (all 14 pointed to by `t04`/`t05`/`t08`) | 14 | Shared short dialogue lines (`………`, `！！`, `……`, `？？`, `わぁ…`, `前に。`, `山羊。`, `あ！`, `ホモ？`, etc.) |

---

## 4. `MAIN/FONT.TIM` UV-Coordinate UI Label Tables (verified)

All UI labels encoded directly as `(u, v)` coordinates into `MAIN/FONT.TIM` (`12×12` grid):

| RAM Range | Format | Sample Decoded Strings |
|---|---|---|
| `0x80010A68`–`0x80010AC7` | `u8 (u,v)` | `誰が行きますか？` (+ overlay), `グラーマニーを　決めてください　` (Gramani = clan leader), `誰がでますか？　` (+ overlay) |
| `0x80010AC8`–`0x80010AF3` | `u16 (u,v)` | `相手は？`, `送り込める作戦` (orig `る` has 1-px typo `u=229, v=61`) |
| `0x80010B60`–`0x80010B77` | `u16 (u,v)` | `はい　`, `いいえ` |
| `0x80010F60`–`0x80011193` | `u16 (u,v)` + `u8 (u,v)` | `目当て`, `評価`, `家畜　　匹`, `同盟をむすぶ`, `はい`, `いいえ`, `捕らえる`, `ゆずりますか？`, `ＯＫしますか？` (+ overlay twins), `力で勝負！`, `ＮＥＸＴ：` (orig `Ｔ` has 1-px typo `u=229`), `家畜を　匹　　手に入れました/失いました`, `名声１ＵＰ！` (+ overlay), `サーチモード`, `どうしますか？`, `おてあわせ`, `捕らえる`, `さよなら` |
| `0x80018660`–`0x80018677` | `u16 (u,v)` | `戦力比`, `スコア` |
| `0x80018A3C`–`0x80018AB3` | `u16 (u,v)` | `バトルアニメ`, `カーソル速度`, `マニュアル`, `ＯＮ・ＯＦＦ`, `速・中・遅` |
| `0x800193D4`–`0x8001940F` | `u16 (u,v)` | `何人？`, `１人`, `２人`, `３人`, `４人` |
| `0x80019430`–`0x8001954F` | `u16 (u,v)` | Manual tabs: `ルール`, `コマンド`, `ヒント`, `操作`, `ターン`, `コマンド選択`, `リンク`, `コマンダー`, `スピード`, `ガード`, `援軍攻撃`, `スコア`, `レベルアップ` |
| `0x80034140`–`0x800341DF` | `u8 (u,v)` + `u16 (u,v)` | Pause/system menu: `ターン終了`, `メンバー`, `アイテム`, `その他`, `メモリー`, `ゲーム終了`, `カーソル速度`, `戦闘アニメ`, `操作切り替え`, `マニュアル`, `ライブラリ`; `仲間にする`, `はずす` |
| `0x80034204`–`0x80034263` | `u16 (u,v)` | `カーソル速度`, `バトルアニメ`, `速・中・遅`, `ＯＮ・ＯＦＦ` |
| `0x80062890`–`0x800628AF` | `u8 (u,v)` | `グラーマニーを　決めてください　` |
| `0x8011D800`–`0x8011DA21` | `[u16 len, u16(u,v)*10]` (stride 42) | 13 popup prompts (`助けを呼びますか？` .. `失敗しました`) |
| `0x8011DC44`–`0x8011DCA3` | `u16 (u,v)` | `が来ました`, `が攻めてきました`, `を連れています！` |
| `0x8011E2EC`–`0x8011E493` | `u8 (u,v)` | ~25 turn-log/action result lines (`は失敗しました`, `は成功しました`, `に邪魔されました`, `は敗北しました`, `の勝利です`, `を手に入れました`, `を失いました`, `におそわれました`, `の信頼を下げた`, `を捕らえました`, `は捕まりました`, `は武力/知力/魅力レベル上昇`, `に使いが来ました`, `がきました`, `を発見`, `は去りました`, `が登場`, `のグラーマから`, `相手の作戦をとりました`, `何もみつかりませんでした`, `捕まりそうになりました`) |
| `0x8011E49C`–`0x8011E63B` | `u16 (u,v)` | Event/battle result lines (`盗族がでました`, `家畜を　匹`, `手に入れました`, `失いました`, `を捕らえました`, `の信頼を下げた`, `相手の作戦をとりました`, `の勝利です`, `の敗北です`, `を仲間にしました`, `は去りました`) |
| `0x801263CC`–`0x8012651F` | `[u8 len, u8(u,v)*8]` (stride 17) | 20 item names (`紫炎玉の指輪` .. `むすめ`) |
| `0x801280F8`–`0x801283B7` | `u16 (u,v)` | Battle result screen (`の勝利です！`, `名声　ＵＰ！`, `家畜　　匹入手！`, `捕虜`, `を入手しました`, `武力/知力/魅力１ＵＰ！`, `ＲＥＳＵＬＴ…` [orig `Ｒ` has 1-px typo `u=205`; col 7 row 0 is `…`], `グラーマが　　なくなりました`) + 11 overlay twins |
| `0x80145A44`–`0x80145A4F` | `u8 (u,v)` | `取り消し` (Cancel) |

---

## 5. `SERIF/SERIF0..6.MDF` Format (verified)
- 7 files, one per scenario/season (`SERIF0.MDF`–`SERIF6.MDF`).
- Exact file size: **13,536 bytes (`0x34E0`) = 144 fixed records × 94 bytes** (1,008 records total, 362 unique across the 7 files).
- **Record layout (94 bytes):**
  - `byte[0..2]`: **3 dynamic-name insertion offsets** (in fullwidth character units, i.e., `byte_offset = 3 + col * 2`, where `0xFF` = unused). Verified on `SERIF0.MDF` rec 0: `byte[0] = 0x16 (22)` points directly to the start of the 8-fullwidth-space placeholder (`　　　　　　　　`) in `オオカミ狩りも飽きたな。冬に死んだ分の家畜は　　　　　　　　に貢いでもらうか。力づくで。　`.
  - `byte[3..92]`: **90 bytes** of Shift-JIS text (45 fullwidth chars = 3 lines × 15 cols, padded with `81 40`). Zero non-Shift-JIS control bytes inside the 90-byte body across all 1,008 records.
  - `byte[93]`: `0x00` NUL terminator (note: `SERIF2.MDF` rec 11 has 2 trailing `0x00` bytes at body offsets `88..89`, preserved via `{end}{end}` in `tbl_jp` for byte-exact roundtrip).
- Loaded into RAM `0x8011FD64` by `0x800A5E24` (hardcoded `0x34E0`-byte copy). In Phase 5, verify how the dynamic-name inserter uses `byte[0..2]` so 1-byte English offsets align cleanly!
