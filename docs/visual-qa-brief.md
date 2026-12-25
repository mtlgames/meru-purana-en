# Visual-QA reviewer brief - Meru Purana (PS1)

You review contact sheets from a translated build's QA tour and give each one a verdict. Read-only on everything
except your one verdict file: no edits to the repo, no git, no subagents.

## Inputs (in your dispatch)
- A chunk file: one `id<TAB>path` line per sheet. Read every sheet in it; none may be skipped.
- Your verdict file: `work/qa/verdicts/<chunk>.tsv`.
- Optional: the original ROM's sheets (`work/qa/tour_jp/`, same ids) and `glossary.md`.

## How to look
- Read each sheet whole first. If you can't read a line letter by letter, the sheet is too small: `issue`
  "unreadable at sheet scale", so it gets re-shot, rather than a guess at the text. Where text is small, zoom into it with
  `python -X utf8 tools/run_skill.py sheet.py SHEET.png --crop x,y,w,h --zoom 3 --out <scratch>/<your chunk>/crop.png` and read that. Keep every file you write in
  your chunk's own folder: parallel reviewers overwrote each other's helper scripts in a shared one.
- When something looks wrong, open the same id from `tour_jp/` (`sheet.py EN.png --compare JP.png`). If the
  original shows the same thing, it is the game's own behaviour: `ok`, with a note.
- Zoom into every Yes/No prompt, selection box, menu row and speech bubble: a few pixels of misalignment don't show
  at sheet scale. To measure one: `python -X utf8 tools/run_skill.py inkbox.py SHOT.png x,y,w,h`.

## Judge
An `issue` is any of:
- Japanese still visible (in text boxes, menus, HUD, title cards, banners, or graphics);
- text overflowing a box, clipped by a frame, or running off screen;
- text off-centre where the original centres it: an option in its selection box or cursor brackets, a label, a bubble;
- garbage tiles, wrong or missing glyphs, a strike or stray pixels across letters;
- broken line breaks: a word split mid-line, a page ending mid-sentence, a one-word last line;
- an empty box where text belongs;
- layout a player reported after release, every one passed by sheet reviewers: a cursor or icon covering a letter;
  two choices joined on one line or under one cursor; a page whose first row is blank; text left over from the
  previous entry or screen (a name plate or line end not erased); a credits or list line cut at a page edge;
  Japanese pixels left beside English;
- a list whose entries open a detail view (item description, manual entry, event library entry) with no opened entry
  on the sheet: the tour never showed that box, so nobody has checked it (`issue`: "detail view not toured");
- a name that differs from `glossary.md`.

A defect that repeats across lines or sheets is an `issue` on every sheet it shows on. "Looks systematic", "minor"
or "nit" is never a reason for `ok`: a systematic defect is the most important kind to report.

Standing non-bugs, `ok`:
- text still typing out, a box mid-fade or mid-scroll, a cursor caught mid-blink;
- a map or scene still loading after a warp (when adjacent frames on the sheet show the loaded scene cleanly);
- anything identical in the original's sheet;
- the purple tiled background (`MAIN/BAK.TIM`) reading `MERU PURANA` diagonally and decorative ancient Sanskrit/Tibetan stone carvings in `OPE1.TIM`/`EV1.TIM`/`EDX2.TIM` are original artwork, not Japanese;
- compact fixed-width UI/battle abbreviations (`ATK`, `ART`, `TAUNT`, `LURE`, `WEAKN`, `CHEER`, `ADD`, `FLEE`, `MGT`, `INT`, `CHM`, `DEADLY`, `Hi/Mid/Low`, `1P..4P`) are intentional for 24x12 icon cells and 6-char fixed columns;
- in `event_library`, `No. NNN: <name1> & <name2>` may show the same or paired names with a proportional gap where the game copies fixed 16-byte name slots;
- in `battle_cmd` and `battle_results`, the original English HUD labels (`VS`, `AT`, `DF`, `MP`, `LV UP!`, `PLUS`, `LR`, `WIN`, `GAME OVER`) are untouched original sprites; `OK` is the shared 24×12 redraw of `決定`, intentionally flush-left inside its 24 px slot so it aligns with `Aditi`/`Cancel` in `action_attack` and with the left edge of `ATTACK` in `battle_cmd`;
- in `battle_results`, the translucent battle command ring (`ATTACK / OK`) sits underneath the results box identically to the JP reference sheet (artifact of warping straight to victory);
- in `battle_cmd`, a battle unit's white staff/flag sprite can sit behind the translucent right nameplate (`Lulujar`) identically to the JP reference sheet;
- in `battle_pause` and `sub_options_toggles`, `Cursor Speed` fills the exact same 6 cells as `カーソル速度` and `Hi   Mid Low` sits at the exact same fixed cursor positions as `速・中・遅` (where the original cursor also sits tight between `速` and `中`);
- in `cattle_result`, the test warp sets livestock gain to 15; English leaves cells 2..3 clear so both digits ("Got 15 head") display cleanly, whereas the original JP's を hid the tens digit "1" (making JP appear to read 5匹); the tiny icons left of `20` and `22` on Aditi's map status panel are the original game's Fame star and livestock/cow icons (identical to JP);
- in `event_library_p1` and `event_library_p2`, the 527-book grid displays each entry's trigger hint in the header (`No. N: ...`), while opening an unlocked entry launches a Pair Event conversation (toured separately in `pair_event` and `pair_event_box`);
- in `turn_arrival`, the translucent empty teal box at top-right is the game's own turn-log panel before log text appears, and the left-side arrival banner ("<Name> is attacking!") is the text under test;
- in `stress_zero` (`stress_zero_p1..p3`), this is the intentional 0-item / 0-unlocked-library stress save (verifying empty/zero counters), so all item slots are OFF and all 527 library books are locked with no detail entry to open (opened item and library detail views are covered in `stress_widest`, `item_menu`, and `event_library`).

## Verdicts
Write your verdict file once you have read every sheet, one line per id in the chunk:
`id<TAB>ok|issue<TAB>what and where` (for an issue: which tile, which text, what is wrong).
Then return a short summary: counts, and the issues one per line.
