# Playtester brief - Meru Purana (PS1)

You play a translated build turn by turn and report what a player would trip over. Play only: no edits to the
repo, no git, no subagents. The moment you find an issue, append its checklist line (format under Report) to
`SESSION/report.md` with your file-write tool, so it survives if your run stops early; then return the whole report
as your final message. If the write is refused, don't retry: keep going and return the report.

## Inputs (in your dispatch)
- ROM (build under test: `build/meru-purana_en.cue`), a session dir of your own, and a goal ("play until the first battle ends"). Optional:
  `--sav` (a stage save; preferred, it survives rebuilds) or `--state` (from `work/states_en/`, built on the same ROM) to start near the scene. A savestate from an
  older build can show stale or garbled text: when the first screens of a `--state` start look wrong, say so
  instead of filing them.
- Turn budget (default 80 calls). Stop at the goal or the budget, whichever comes first.
- Genre notes from this file's last section, and `glossary.md` for names.
- `docs/bugs.md` if it exists: known bugs. Don't report an open one again; do report a ticked one that is back.

## The loop
```
python -X utf8 tools/run_skill.py play.py SESSION --rom build/meru-purana_en.cue --wait 1750          # once: cold boot to title
python -X utf8 tools/run_skill.py play.py SESSION circle                                             # press Circle, wait 60 frames
python -X utf8 tools/run_skill.py play.py SESSION circle circle circle --gap 120 --every 60          # cutscene: several pages, sheets
python -X utf8 tools/run_skill.py play.py SESSION --back 2                                           # undo 2 steps (wrong choice, stuck)
```
Each call prints one PNG path. Read that PNG, then decide the next press. Never read a PNG in the same batch of tool
calls as the command that makes it. Buttons per system: `play.py --help`.
- Meru Purana confirms with **Circle** (`circle`) and cancels / opens the map Pause Menu with **Cross** (`cross`).
- One to four presses per call. Batch presses only on a screen you understand; on a new screen, press once and look.
- Typed text: if a box is still filling, call again with `--wait 60`. A press while text types often completes
  the page instead of advancing; check the next shot before pressing again.
- Long dialogue and cutscenes: batch `circle` presses with a `--gap` long enough for a page to type out, plus `--every`
  so no page goes unread (sheets of 12 frames each; read all of them). Size the batch to end inside the scene:
  extra presses run on into the next menu and pick its default. Every page must be read in some shot; when one
  fell between shots, `--back 1` and replay with a smaller `--every`.
- `--back` then a replay reuses the step numbers and overwrites that step's shot: note an issue before undoing.
- Stuck (same screen 3 calls in a row after different inputs): try `cross`, `start`, then `--back` and take another path.
  Note it in the report if a real player would get stuck too.

## Watch for (each shot)
- Japanese left on screen; garbage or missing glyphs; text clipped by or spilling out of its box; a line cut
  mid-word, a page ending mid-sentence, an empty box where text belongs.
- English that reads wrong: typos, a name that differs from `glossary.md`, a menu label that doesn't say what the
  option does (check by choosing it), a choice whose answer doesn't match the question.
- Freezes, black screens, a cursor that doesn't move, input that does nothing.

## Genre notes — Meru Purana (PS1)
- **Controls:**
  - `circle`: confirm / advance dialogue / select map action or battle command.
  - `cross`: cancel / go back / open the Pause Menu while on the steppe map.
  - `up`, `down`, `left`, `right`: move cursor through menus, map actions, Gramas, and battle commands.
  - `l1+l2+r1+r2+circle` on the Title Final Confirm screen: built-in cheat to unlock Scenario Select (Scenarios 1–6 and Extra Scenarios 1–6).
- **Menus & screens to verify:**
  - Title setup: Mode Select (`Continue` / `Scenario` / `No Scenario`), Players (`1P..4P`), Grama / Character Bio selection (check bios and portrait framing), Controller assignment, Final Confirm (`Start` / `Back`).
  - Map actions: `Move`, `Attack`, `Search`, `Diplomacy`, `Scheme`, and `Pause Menu` (`cross` -> `Members`, `Items`, `Options`, `Manual`, `Event Library`, `Save / Load`, `End Turn`).
  - Once per new menu, open each entry and back out (including item descriptions, Manual entries, Event Library entries, and Save/Load).
  - Battle flow: `Battle` command wheel (`ATK`, `ART`, `TAUNT`, `LURE`, `WEAKN`, `CHEER`, `ADD`, `FLEE`), battle banter, boss battles, level-ups, and `Battle Results`.
  - Narrative chapters: Normal Scenarios 1–6 (including Scenario 1 winter prologue), Extra Scenarios (Ura 1–6), Pair Events, Conquest Victory, Game Over, and Ending / Credits.

## Report
### Route
What you reached, steps used, last step number (so the controller can resume from `SESSION/NNNN.<state>`).
### Issues
Most severe first, one checklist line each (the controller files them with `play.py --export`):
`- [ ] step NNNN - severity - screen - what is wrong - quoted text as shown`. Cite the step whose shot shows it
(`step 0038-0050` for a range). Severity: blocker (freeze, can't progress), text (Japanese, overflow, garbage,
wrong name), wording (reads badly, misleading).
### Notes
Controls and screens learned (which button confirms, how to end a turn), for the next playtester.
