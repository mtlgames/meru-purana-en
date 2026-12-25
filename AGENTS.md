# Meru Purana (PS1) English translation

Skill: translate-retro-game; `python tools/skill.py` prints its folder. Read its SKILL.md before ROM, text or QA work. `python -X utf8 tools/run_skill.py <script>.py ...` runs any of its scripts from any shell; never paste a `plugins/cache/<hash>` path.

## Commands (run from repo root)
- Build:    `python -X utf8 tools/build.py`  -> build/meru-purana_en.bin + .cue (checks the dump against `rom.sha1` first; written in phase 3)
- Check:    `python -X utf8 tools/check.py`  (tests + lint; the pre-commit hook runs this)
- Smoke:    `python -X utf8 tools/run_skill.py emu.py build/meru-purana_en.cue --out work/qa/smoke --route tools/routes/boot.txt --smoke`
- Warp:     `python -X utf8 tools/run_skill.py emu.py "rom/Meru Purana (Japan).cue" --out work/qa/warp --script tools/debug/warp.lua --var "SCENE='NAME'" --frames 3600 --sheet` (37 scenes in `tools/debug/scenes.tsv`; never ask the user to play to a scene)
- Debug:    `python -X utf8 tools/debug/check_debug.py` (regens 37 scenes, verifies edited saves via `tools/debug/save.py`, checks `tools/debug/string_viewer.lua`)
- Release:  `python -X utf8 tools/release.py --version X.Y` (patch + verify; written in phase 9; never publish without the user)
- Clean:    `python -X utf8 tools/clean.py` (published projects: lists rebuildable/downloadable files; `--yes` deletes)
- Fresh clone: `git config core.hooksPath tools/hooks`, then `run_skill.py fetch_emu.py` for each of `pcsx psx-bios mkpsxiso armips xdelta3`.

## Paths
- Original disc: `rom/Meru Purana (Japan).cue` + 21 tracks (gitignored). Track 01 is the only data track; its SHA-1 is in `rom.sha1`, checked by `tools/check_rom.py`. Tracks 02-21 are CD audio.
- Emulator: this repo's own PCSX-Redux QA fork in `tools/pcsx/` (release qa-2, https://github.com/mtlgames/pcsx-redux/releases/tag/qa-2; gitignored), BIOS `tools/bios/scph5500.bin`. Savestates: `work/states/`. Proof shots: `work/qa/shots/`; `docs/screenshots/` holds only the 4 project-page images.
- Text: `script/`. Tables: `tbl/`. Glossary: `glossary.md`. RE notes index: `docs/re/README.md`. Fonts and their licences: `docs/fonts.md`.

## Rulings
- Edit source files (.py .lua .asm .tbl .json) only with the file-edit tool; scripts here read and analyse, never `.replace()` and write back.
- Subagents: dispatch the agent types (translator, reviewer, visual-qa, playtester, graphics) shipped by the plugin as `translate-retro-game:<type>` (Claude Code), `.codex/agents/` (Codex) or `.opencode/agents/` (opencode), never general-purpose: their short tool list cuts each agent's start-up context from ~43k to ~9k tokens.
- The user's decisions, with the options and reasons: `docs/decisions.md`. Read it before asking the user anything; add each new ruling there the same session.
- Player bug reports: GitHub issues (`gh issue list --label bug`). Copy the attached save into `work/states/`, reproduce in the emulator, fix, commit with `Fixes #N`, and update `docs/status.md`.
- The game confirms with circle, so drive menus with `--mash-key circle`.

## Status
`docs/status.md`: done, next, open bugs. `docs/status.json`: each phase's check and whether it passed (rules inside); flip `passes` only after its check exits 0. Update both at the end of every session.
