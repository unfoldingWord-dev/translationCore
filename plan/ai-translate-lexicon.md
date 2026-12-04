# Plan: AI-translate the original-language lexicons into gateway languages

Started 2026-12-01 on branch `feature-mcleanb-add-suggestions-support`. Status: es-419 and ru
running on plucky; Arabic done and checked on DentHolistic (2026-12-04); nothing packaged or shipped.

Goal: give gateway-language (GL) users the Greek and Hebrew lexicon popups in their own language.
First languages: Latin American Spanish (`es-419`), Arabic (`ar`) and Russian (`ru`). The AI
suggestions prompt keeps the English gloss (decided 2026-12-02; see
[improve-greek-lexicon.md](improve-greek-lexicon.md), open question 4).

## 1. What we have

| Lexicon | Source in tcResources | Entries | Content |
|---|---|---|---|
| Greek `ugl` | `en/lexicons/ugl/v0.3_Door43-Catalog/contents.zip` | 5,408 | Dodson's glosses: short `brief`, `long`; 63 entries also have `brief_modern` |
| Hebrew `uhl` | `en/lexicons/uhl/v0.1_Door43-Catalog/contents.zip` | 8,674 | Strong's-style `long` with `<i>Meaning:</i>`, `<i>Usage:</i>` (KJV renderings) and `<i>Source:</i>` |

- Each entry is `content/<n>.json`. The popup (`tc-ui-toolkit` `WordLexiconDetails.js`) shows `long`
  as HTML, so tags (`<i>`, `<br/>`) and Strong's references (`"H24"`) must survive translation.
- Greek verbs are first person ("I loose") and use grammar labels: `lit.`, `met.`, `pass:`,
  `mid:`, `trans:`, `intrans:`, `plur:`, `subst.`, `acc.`, `gen.`, etc. (about 540 uses).
- Hebrew `Usage:` lists how the KJV (1611) renders the word, so its words carry archaic senses
  ("discomfit", "quick", "meat", "conversation").
- No GL lexicon exists today. `tcResources/ar`, `ru` and `es-419` contain only `bibles`.

### How the app finds lexicons

- At startup `checkForNewLexicons(languageId)` runs for every language folder in tcResources and
  copies `<lang>/lexicons/...` to `~/translationCore/resources` when the newest version folder is
  missing there. So bundling `tcResources/<GL>/lexicons/{ugl,uhl}/<version>/contents.zip` is enough
  to install a GL lexicon; a new version needs a new folder name.
- `gatewayLanguageHelpers` checks that `<GL>/lexicons` exists (falling back to `en`). It only
  checks existence; check what changes once a GL has its own lexicon (Step 5).
- Popups read the lexicon through `getLexiconData`. Step 1 (below) makes it look in the GL first.

## 2. Steps

### Step 1. GL-first lexicon lookup in the popups (done, uncommitted)

- `checking-tool-wrapper` `src/helpers/lexiconHelpers.js` and wordAlignment
  `src/utils/lexiconHelpers.js`: `getLexiconData(lexiconId, entryId, languageId)` reads
  `<GL>/lexicons/<lexiconId>/<newest version>/content/<n>.json` and falls back to `en` per entry,
  so a partial translation still shows English for the missing entries.
  `getLexiconDataForLanguage(gl)` returns the 2-argument form that tc-ui-toolkit calls.
- Wired in `ScripturePaneWrapper.js` (wrapper), `ScripturePaneContainer.js`, `AlignmentGrid.js`
  and `Container.js` (wordAlignment), from the gateway language code in the store.
- Tests: 9 new wrapper tests pass (`__tests__/lexiconHelpers.test.js`). wordAlignment
  `AlignmentGrid` and `Container-MAP` failures are pre-existing (same with the changes stashed);
  `Container-Render` takes 2+ hours and was not compared.
- To do: copy the tests to wordAlignment, commit (wordAlignment on a feature branch off
  `develop`), build the wrapper `.tgz` and reinstall in tC.

### Step 2. Choose model and settings (done)

Model `qwen/qwen3.8-27b` in LM Studio, OpenAI-compatible API on `localhost:1234`.

| Experiment (2026-12-01 to 12-03) | Result |
|---|---|
| `/no_think` in the prompt, `chat_template_kwargs` | Ignored: the model still thought; one test ran over 10 min |
| `reasoning_effort: "none"` | Turns thinking off (`reasoning_tokens: 0`) |
| Thinking on, 5-entry batch, `max_tokens` 8000 | Empty content 3 times (likely ran out of tokens while reasoning); 1 entry took 128 s. About 9x slower |
| Thinking off, 15 Hebrew entries in one batch | 212 s, 2,188 output tokens, all valid |
| Thinking off, batches of 5 | ~110-130 s per Hebrew batch (about 6 tokens/s) |
| 4 parallel workers | 20 Greek entries in 110 s; LM Studio serves about 4 requests at once |
| 8 parallel workers | 40 Greek entries in 142 s (~3.6 s/entry); used for the full runs |

Decision: thinking off, batches of 5, 8 workers, temperature 0.2. Quality without thinking was good
in the trials, and thinking would make the job take weeks.

### Step 3. Prompt (done; revised 2026-12-03)

Script: `temp/es-419_lexicons/translate_lexicon.py` (`--lang es-419|ar|ru`). The system prompt is
the same for every batch (so LM Studio can reuse its prompt cache); entries go in the user message
as JSON `{id: {brief, long}}`, and the reply must be the same JSON. Rules:

- Translate faithfully; keep HTML tags, Strong's numbers, ×, Greek/Hebrew words and punctuation.
- Fixed translations for the `Meaning:`/`Usage:`/`Source:` labels and for common terms ("a primitive
  root", "by implication", "figuratively"…), per language.
- Proper names in the usual GL Bible spelling (generic Spanish Bible spelling for es-419, Smith & Van Dyke for
  Arabic, Synodal for Russian), with examples.
- **KJV sense rule:** read each `Usage:` item in its 1611 sense, with examples ("discomfit" =
  derrotar, "quick" = vivo, "meat" = alimento, "conversation" = conducta). Added after the first
  trial translated these in their modern sense.
- **brief_modern:** when an English entry has `brief_modern`, it is translated as `brief`
  (`load_entry`), so the archaic English isn't carried over. `brief_modern` isn't in the output.
- Added 2026-12-03 after checking the es-419 Greek (Step 4):
  - Greek grammar labels are abbreviations with a fixed form per language (es `pas.:`, `med.:`,
    `tr.:`, `pl.:`; ru `страд.:`, `сред.:`, `перех.:`, `мн.:`; ar `مجهول:`, `وسطى:`, `متعدٍّ:`, `جمع:`).
  - Keep verb glosses in the first person ("I loose" -> "desato"), never the infinitive.
  - ar/ru only: don't leave English words or abbreviations (e.g. "plur", "i.e.") untranslated.

Each reply is checked per entry: same tags, same Strong's numbers, same × count, both fields
present, length ratio 0.6-2.2. Failed entries are retried (3 attempts); on the last attempt an
entry with only soft problems (e.g. length) is kept.

### Step 4. Run and verify each language (in progress)

Work folder `temp/es-419_lexicons/` (gitignored):
`src/` (English sources from tcResources), `out/` (es-419), `out-ar/`, `out-ru/`,
`run_queue.sh` (es-419 -> ar -> ru, Greek then Hebrew; resumable), `run_after_es.sh` (es-419 ->
ru -> ar; stopped), `run_ar.sh` (Arabic only; stopped), `run_es_ru.sh` (es-419 -> ru; running since
2026-12-03 13:58), `run_queue.log`, `run_after_es.log`, `run_ar.log`, `run_es_ru.log`,
`out*/<lex>/translate.log` (per batch: time, tokens, problems), `verify.py`.

`verify.py --lang <lang>` checks: every entry present, no extras, the structure checks above,
entries identical to English, entries that are mostly English (es-419: English vs Spanish common
words; ar/ru: more than 30% Latin letters), and untranslated section labels. Then read a sample by
hand, including KJV `Usage:` items and grammar labels.

| Language | Greek | Hebrew | Notes |
|---|---|---|---|
| es-419 | 5,408/5,408, verified | 3,820/8,674, running | ETA about 8:30 pm EST 2026-12-03 |
| ru | 0 (5 trial Hebrew entries) | queued | about 17-18 h after es-419 |
| ar | 5,408/5,408, verified | 8,674/8,674, verified | done 2026-12-04 02:07 on DentHolistic; see Arabic check below |

Speeds: about 3.6 s per Greek entry and 5 s per Hebrew entry with 8 workers, so each language takes
about 5.5 h (Greek) + 12 h (Hebrew). Arabic may be slower (more tokens per word).

**es-419 Greek check (2026-12-03):**
- First pass: no missing entries, no tag/Strong's/× problems. Flags were mostly false positives:
  Spanish verbs are shorter (length ratio < 0.6), "abominable, detestable" is the same in both
  languages, and "a"/"he" are Spanish words too (removed "a" from the English word list).
- Real problems found by counting patterns, not by the flags:
  - Grammar labels translated as words or inconsistently: `pass:` became "pasivo", "pas:",
    "pas.", and in 24 of 87 entries the wrong words "paso", "pasar" or "pasado"; `trans:` and
    `plur:` were often left in English.
  - 167 of 1,824 first-person glosses became infinitives ("I put to death" -> "matar").
- Fix: added the two prompt rules (Step 3) and retranslated the 575 affected entries into `fix/`,
  compared, then copied them into `out/` (old versions in `backup/es-419-ugl-v1/`). Result:
  infinitives 167 -> 19; `pass:` as `pas.` in 77 of 82 (the other "paso" hits are the ordinary word,
  e.g. "me abro paso").
- Known leftovers to review: 19 infinitive glosses (e.g. 198, 350, 1833), 3855 "pasar, partir,
  pasar" ("pass away" should be e.g. "desaparecer"), 472 transitive sense weaker than before,
  851 "Quito" capitalized (should be "quito"), 609 "castró" past tense (should be "castro").

**Arabic and Russian trial (2026-12-03):** 5 Hebrew entries each (3, 100, 1254, 7307, 8034), all
valid; labels and Bible terms right (רוּחַ -> ريح … روح / ветер … дух), × and word endings kept.
Russian gave "× сторона" twice (for "× quarter" and "× side").

**Arabic run and check (2026-12-03/04, DentHolistic):** `temp/` is gitignored, so the work folder
was copied from plucky with rsync; only `out-ar/` is live there (es-419 and ru stay on plucky).
Started 14:29 after the 4B fine-tune finished; Greek took 4 h, Hebrew 7.6 h (about 3.2 s/entry).
All 63 `brief_modern` entries were translated from `brief_modern`. `verify.py --lang ar` now
reports no missing entries and no tag, Strong's or label problems. Its "mostly English" test (30%
Latin letters) missed most real errors, so these extra checks were run by hand: words mixing
Latin and Arabic letters, Latin words not in the English source, the Greek grammar labels, and
first-person glosses. All fixes were made by hand (retranslating repeated the same errors);
originals are in `backup/ar-ugl-v1/` (26) and `backup/ar-uhl-v1/` (49).
- Fixed (native review needed):
  - About 37 names half in Latin letters or left in English ("إمmanuel", "كaleb", "jada"),
    rewritten in Smith & Van Dyke spelling (عمانوئيل, كالب, ياداع, أهوليبامة, بعشا, فرمشتا…).
  - Judea rendered as Judah (يهوذا) in 6 Greek entries -> اليهودية.
  - "Arabia" left in English (13 entries): العربية in Greek (NT usage, Gal 1:17), بلاد العرب in
    Hebrew (OT usage, Isa 21:13). Unify if the reviewer prefers.
  - Bible book names in Hebrew references (Chronicles, Samuel, Joshua) and Usage words Chesed,
    Mazzoroth left in English.
  - 5 Hebrew entries with `</i)` for `</i>` (model typo before a "(").
  - `pass:` read as the verb "pass" (أمرّ, مرّ, انقضاء) in 7 Greek entries (620, 2046, 2137, 3911,
    4064, 5275, 5594) -> مجهول:; 2664 `intrans:` garbled (لَا زِمٌّ) and "cause to refrain" as أُسَبِّتُ.
  - Not first person: 1740 مجّدتُ -> أُمجّد, 560 يائس -> أيأس, 606 garbled, 5275 past tense.
  - Wrong senses: Hebrew 5827 "help" as نصر, 8273 "mirage" as الوهم, 4294 "chastising" as للتعذيب,
    2011 "Hinnom" as "Ben-Hinnom", 1292 Barachel, 1485 Gur-Baal; Greek 4253 "in front of", 66 "fierce".
  - KJV senses: 2416 "quick" as سريع -> حيّ, 6923 "prevent" as يمنع -> يسبق.
- Accepted: 9 length-ratio flags (Arabic is shorter); 6626 × count (English source writes "x").
- Not checked yet:
  - A wider sample of archaic KJV words: a spot check of 9 found 2 wrong, so expect more.
  - Place names beyond Judea and Arabia.
  - The other Greek abbreviations (`lit.`, `met.`, `subst.`, `acc.`, `gen.`, `dat.`).
  - Right-to-left display in the popup (Step 5).
- Before checking ru: add the mixed-script and Latin-word checks to `verify.py`.

**Incident (2026-12-03, about 9:30 am):** LM Studio unloaded `qwen3.8-27b` (other `uw-tw-qwen3-*`
models were loaded). Every request got HTTP 400 "model not found"; the script gave up on each batch
after 3 tries, so the rest of es-419 Hebrew and all of ar/ru "finished" in seconds with nothing
written, and the run printed "ALL DONE". Nothing written was lost. Fixes:
- LM Studio: just-in-time model loading turned on (author), so a request loads the model.
- Script: on HTTP 400/404 or a connection error it waits for the model (checking every minute, up
  to 2 hours) without using up an attempt; at the end it exits with an error if any entry is
  missing, and `run_queue.sh` stops there instead of reporting success.
- Watchers wait on a process id: `pgrep -f <text>` also matched the watching shell's own command.

### Step 5. Package and test in the app (to do)

1. Fix or accept the leftovers from Step 4 for each language (author review).
2. Zip each as `tcResources/<lang>/lexicons/{ugl,uhl}/<version>_Door43-Catalog/contents.zip`, in
   the same layout as English (`content/` folder entry, then the files in numeric order).
   Version: match the English source (`v0.3` Greek, `v0.1` Hebrew) or start at `v0.1` (open
   question 2).
3. Install the Step 1 build, set the GL to es-419 and check the popups in translationWords,
   translationNotes and wordAlignment: Spanish where translated, English otherwise.
4. Check that GL selection and the AI suggestions prompt (English gloss) are unchanged with a GL
   lexicon present.
5. Repeat for ar (check right-to-left display of the HTML in the popup) and ru.

## 3. Risks

- **Machine translation of a reference work.** Fluent output can still be wrong, especially for
  archaic KJV senses and Greek grammar. The automatic checks only catch structural problems; a
  native speaker should review a sample before shipping (open question 1).
- **Long unattended runs.** About 2.5 days of machine time for three languages (es-419 started 2026-12-02). LM Studio must stay
  up with the model available; another job on the same server slows the run.
- **Prompt changed mid-project.** es-419 Hebrew is being translated with the prompt from before the
  2026-12-03 rules; those rules target Greek entries, so this shouldn't matter, but check.
- **Arabic in the popup.** The HTML is mixed right-to-left and left-to-right (Strong's numbers,
  Hebrew/Greek words); it may display badly.

## 4. Open questions

1. Who reviews each language, and how big a sample is enough to ship?
2. Version and source of truth: put the GL lexicons on DCS (e.g. `test_org/es-419_ugl`) like
   English, or ship only in tcResources? What version number?
3. License/attribution: Dodson is public domain; the Hebrew lexicon is CC BY 4.0 (Open Scriptures).
   The translations need the same attribution, and the About -> Licenses screen may need entries.
4. Should the scripts move from `temp/` (gitignored) into the repo, e.g. `scripts/lexicons/`?
5. More languages later: which GLs, and is a smaller/faster model good enough?

## Results

- 2026-12-01: trials on 15 Hebrew entries (thinking off/on, KJV rule); chose thinking off.
- 2026-12-02: Step 1 code done (uncommitted); decided popups use the GL lexicon, AI prompt keeps
  English.
- 2026-12-03: es-419 Greek done (5,408), checked and 575 entries retranslated with the revised
  prompt; es-419 Hebrew resumed after the model-unload incident. Arabic briefly put on hold, then
  re-queued after Russian; after a short mix-up Arabic is paused (14 Greek entries done) and the order
  is es-419 -> ru (author). Later the same day Arabic was moved to DentHolistic and started after
  the 4B fine-tune there finished.
- 2026-12-04: Arabic done (Greek + Hebrew), checked, and about 75 entries fixed by hand.
