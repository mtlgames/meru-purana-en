# Meru Purana English translation

Unofficial English fan translation of **Meru Purana** (メールプラーナ; PlayStation, Gust, 1996, SLPS-00359): the source
text and tools that build the patch.

**Work in progress:** there is no patch to play yet. Finished patches will appear under [Releases](../../releases). This
repository holds no game data you can play; you need your own dump of the Japanese game.

**Found a bug?** [Report it](../../issues/new/choose): untranslated text, typos, overflow, crashes. Attaching a savestate
helps most.

## Translation status

| Part | Status |
|---|---|
| Dialogue / story | Not started |
| Menus, items, skills, system messages | Not started |
| Title screen, logos, graphics with text | Not started |
| Credits | Not started |

## What's here

| Path | What it is |
|---|---|
| `glossary.md` | Binding names, terms and style rules. |
| `tools/` | Python build chain. |
| `tests/` | pytest suite (ROM-dependent tests skip when the ROM is absent). |
| `docs/re/` | Reverse-engineering notes. |
| `docs/decisions.md`, `docs/status.md`, `docs/status.json` | Rulings with their reasons; current progress and open bugs; each phase's check and whether it passed. |
| `docs/fonts.md` | Fonts used and their licences. |
| `AGENTS.md` | Instructions for coding agents (`CLAUDE.md` points to it). |
| `.codex/agents/`, `.opencode/agents/` | Subagent types (translator, reviewer, visual QA, playtester, graphics) for Codex and opencode; Claude Code gets them from the plugin. |

## Your dump

Needs Python 3.12+ and your own dump of the Japanese game, as a .cue with 21 tracks. Copy all of it to `rom/`. Track 01,
the data track (`Meru Purana (Japan) (Track 01).bin`), must be 6,108,144 bytes with SHA-1
`15008f84e8ba00f9ce0f6a87edae96397a69e2ee`; `python -X utf8 tools/check_rom.py` checks it.

## Support

If you enjoy this translation, you can support my work on Ko-fi:

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/minhnhattonthat)

## Licence

Tools and English translation: MIT. The original Japanese text is Gust's and is included only so the translation can be
checked against it. Meru Purana is (c) Gust; this project is not affiliated with them. Do not share patched ROMs.

The translation was made with extensive AI assistance (Claude by Anthropic). Corrections are very welcome.
