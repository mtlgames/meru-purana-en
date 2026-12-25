# Translator brief - Meru Purana (PlayStation, 1996)

You translate part of the Japanese script of Meru Purana into English for a fan patch. It is a strategy game about
nomad bands (Gramas) on a mythic steppe: 108 characters who bicker, flirt, grieve and scheme in short spoken lines.
Work only on the batches named in your dispatch, one at a time in the order given, each to a passing check before the next. Do all translation yourself; do not dispatch subagents.
Read files over ~4 KB in parts (Read with offset/limit, ~60 lines at a time); a whole read of a big file comes back cut.

## Read first
1. `docs/style-reference.md` - character voices and approved example pairs. Match this voice; look up every speaker in your batch.
2. `build/terms_<batch>.txt` - binding glossary rows for this batch (rulings and style rules are at the top of `glossary.md`: read those too).
3. `docs/synopsis.md` - plot, routes, who is who and the late reveals. Read the premise, "Who is who" and the scenarios your batch touches. Don't give a reveal away early.

## Input: `work/tl/<batch>.tsv`
`id<TAB>speaker<TAB>form<TAB>limit<TAB>Japanese`
- form says which conversation a line belongs to (`event 12`, `scenario_3`, `battle`, `cutscene`) or the box. Lines are in story order;
  a new event number is a new, unrelated conversation. Consecutive lines by one speaker are one speech.
- ` / ` separates lines of one box: translate the box as one utterance. Japanese words may be cut by a box line end; that means nothing.
- limit: `120` = a soft character target for a 3-line box (about 42 characters a line). `90` = a HARD limit in characters:
  the game copies these lines through a small buffer. Each `{name}` counts as 16 there.
- speaker column holds a note instead of a name where nobody is named (`char_bio_misc` = character bios, then gameplay tips
  by the guide Mesha; `battle_start`, `reinforce`, `diplomacy_info`, `season_event` = short barks by a generic man or woman:
  the Japanese shows which; box `serif_15x3` = advice barks in a map menu, neutral speakers of varied age and sex).

## Output: `work/tl/<batch>.out.tsv`, written with your file-write tool (not a shell heredoc)
`id<TAB>English`, every input id once, same order. Plain ASCII: straight quotes, `...`, `--`. The build wraps the lines:
write one flowing paragraph. Write `\n` (backslash n) only where a break must fall (rare).

## Validate
Run `python -X utf8 tools/batches.py check <batch>` from the repo root and fix every reported id until it prints OK.
Dry-run a long line with `python -X utf8 tools/batches.py fit "text" --id ID`.

## Style
- Faithful: keep the information and order of ideas; adapt idiom, not meaning; add nothing, skip nothing. Adapt
  wordplay so the joke still lands (no translator notes).
- Natural spoken English, contractions, short sentences. Read each line aloud: if nobody would say it, rewrite it.
- Keep the speaker audible. JP register markers carry voice and must turn into English devices, not vanish:
  old men's じゃ/のう/わし ("eh?", "my boy", "back in my day"), rough men's ぜ/ねぇ/っス ("ain't", "ya", "dammit",
  clipped grammar), feminine かしら/わよ/のね ("I wonder...", "you know", "dear"), whines and drawls (〜ぅ/なぁ:
  "but Mooom", stretched words). A line any speaker could have said is a mistake.
- Work out dropped subjects from the conversation, the pair and the synopsis before writing "he", "she", "I" or "you".
  Use the sexes in the style reference.
- Use names and terms exactly as in the glossary. Never abbreviate to fit. If a line can't fit the limit without
  losing meaning, keep the meaning, shorten what surrounds it, and report it as `LONG: id`.
- Honorifics stay, hyphenated (-san, -sama, -dono, -chan, -kun). Family words used as address are translated (母さん "Mom").
- `{name}`, `{name0}`, `{name1}` = a character's name, `{name2}` and `{item}` = an item, written in by the game: copy
  each one exactly once; singular-safe grammar, no a/an right before it, and nothing glued to it but punctuation or 's.
- Leave out ♪ and ♥ (no glyph) and carry the mood in the words.
- The script is earthy: insults, innuendo and dated remarks stay as strong as the Japanese, no cruder.

## Consistency
Never edit `glossary.md`. For a recurring name or term not in it, pick a form, use it consistently, and report it.

## Report (reply with only this)
Files written and entry count; then any lines: `NEW TERM: jp -> en`, `UNSURE: id - note`, `LONG: id - note`.
