# Decisions

The user's rulings on scope, style and trade-offs, newest last. Read before asking the user anything; if a later
decision replaces one, mark the old one "replaced by D<n>" instead of deleting it. Binding term spellings live in
`glossary.md`; this file holds the why.

D1-D3 and D5-D8 are the owner's standing answers for one-shot runs, given in the run's prompt. D4 is the skill's default.

| # | Date | Question | Options offered | Decision and reason |
|---|---|---|---|---|
| D1 | 2026-12-25 | Honorifics and name order | keep (-san), drop; JP or Western order | Keep honorifics; Western order (given name first). |
| D2 | 2026-12-25 | Romanization source for names | official art, earlier patch, Hepburn | Official English names where they exist, else an earlier fan patch, else Hepburn without macrons. |
| D3 | 2026-12-25 | Credits | stay Japanese, translate | English. |
| D4 | 2026-12-25 | Abbreviations | engine work first (default), abbreviate | Engine work first; abbreviate only as a flagged last resort. |
| D5 | 2026-12-25 | Graphics text left in Japanese | none (default), list | Translate all of it (titles, menus, banners, cards); keep the original Japanese logo only if it has no official English version. |
| D6 | 2026-12-25 | Specs and plans | need approval, pre-approved | Pre-approved: go through every checkpoint without asking. |
| D7 | 2026-12-25 | Existing saves or savestates | - | None provided; build the debug tool as usual. |
| D8 | 2026-12-25 | Review agent | agent[:model[:effort]] | `claude:claude-opus-5-6:high`, through the skill's `review_agent.py`. |
