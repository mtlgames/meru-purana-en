# Bugs

Tick `- [x] (fixed in <build>)` once re-checked from the cited state.

## 2026-12-25 playtest - meru-purana_en.cue sha1 317602ed0ba7
Evidence: `work/playtest/pt_battle-bugs/NNNN.png|.sheetK.png|.<state>`, presses in `log.tsv`.

- [x] (fixed in 4a59d9a604a90956398887a7dfcfc60e482e0b68) step 0002 - text - battle (`pt_battle`) - Dynamic hit/trick count digit overlaps first letter of `HIT` and `TRICK` (`2RICK`, `3IT`) because `combo_80128528` and `combo_80128553` used only 1 half-width leading space (6 px) where the original JP used a fullwidth space (12 px) for the 12 px digit - `2RICK / LINKED! / 2PTS` and `3IT / COMBO! / 3PTS`. Fixed all 5 `battle_combo_42b` entries (`combo_80128528`..`combo_801285d4`) to use 3 leading spaces before `HIT`/`TRICK` and 5 leading spaces before `PTS`, and verified live in `work/playtest/pt_battle_verify` (`2 HIT / COMBO! / 2 PTS` and `2 TRICK / LINKED! / 2 PTS`).

### Playtest coverage summary (2026-12-25)
- `pt_ch1_cold` (steps 0000–0008): cold boot -> Title -> 1P -> Party Bios -> Controller -> Confirm -> Scenario 1 Winter Prologue -> Opening Movie/Logo/Credits -> Scenario 1 Card (`Vasanta (Spring)`).
- `pt_ch2`, `pt_ch3`, `pt_ch4`, `pt_ch5`, `pt_ch6` (steps 0000–0002 each): Normal Scenarios 2–6 chapter cards and opening dialogues.
- `pt_ura1`, `pt_ura6` (steps 0000–0002 each): Extra Scenarios 1 & 6 chapter cards and opening dialogues.
- `pt_nosce` (steps 0000–0003): No Scenario map -> Pause Menu -> Members -> Items -> Other (`Cursor Speed`, `Animations`, `Controllers`, `Manual`).
- `pt_continue` (steps 0000–0004): cold boot `--sav work/saves/stress_widest.mcd` -> Continue -> Items (descriptions) -> Event Library -> Memory -> Save (verified English PS1 BIOS title `Meru Purana No Scenario AGHIJKLM`).
- `pt_battle` / `pt_battle_verify` (steps 0000–0005): live turn-by-turn battle commands, combos, and counters.
- `pt_pair`, `pt_conquest`, `pt_gameover`, `pt_ending` (steps 0000–0002): Pair Event, Conquest Victory, Game Over, and Ending / Credits / The End.
