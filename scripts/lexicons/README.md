# Lexicon translation scripts

Machine-translate the English Greek (`ugl`) and Hebrew (`uhl`) lexicons into a gateway language,
check the result, and package it for translationCore and DCS. Background, decisions and per-language
results are in [plan/ai-translate-lexicon.md](../../plan/ai-translate-lexicon.md).

Languages set up so far: `es-419`, `ar`, `fa`, `id`, `kn`, `ru`. A new language needs an entry in `LANGS`
in `translate_lexicon.py` and `LABELS` (and, for a non-Latin script, `SCRIPT`) in `verify.py`.

## Work folder

The data lives in a gitignored work folder, `temp/es-419_lexicons/` by default (set
`LEXICON_WORK` to use another):

- `src/ugl/content/`, `src/uhl/content/`: the English entries, unzipped from
  `tcResources/en/lexicons/ugl/v0.3_Door43-Catalog/contents.zip` and
  `tcResources/en/lexicons/uhl/v0.1_Door43-Catalog/contents.zip`. Use `unzip`: Python's `zipfile`
  reports a bad CRC for the English Hebrew zip, although `unzip -t` finds no errors.
- `out/` (es-419) or `out-<lang>/`: the translations, one `<id>.json` per entry, plus
  `translate.log` (one line per batch: time, tokens, problems).
- `backup/<lang>-<lex>-v1/`: originals of entries changed after the run.
- `verify_report[-<lang>].json`: written by `verify.py`.

## Steps

1. **Translate** (LM Studio on `localhost:1234` with `qwen/qwen3.8-27b`, just-in-time loading on):

   ```
   scripts/lexicons/run_lexicon.sh <lang> >> temp/es-419_lexicons/run_<lang>.log 2>&1
   ```

   Greek then Hebrew, 5 entries per request, 8 at a time; about 2 h for Greek and 5-7 h for
   Hebrew. It is resumable: rerun it after an interruption. Each entry is checked against the
   English (fields, HTML tags, Strong's numbers, ×, Hebrew/Greek words, length) and retried up to 3
   times; the third attempt is kept even if it still fails, so always run step 2.
   If LM Studio stops answering (requests time out, nothing is written), eject the model in LM
   Studio; the run continues once it reloads. To do this automatically, start the watchdog next
   to the run:

   ```
   nohup scripts/lexicons/lmstudio_watchdog.sh <lang> >> temp/es-419_lexicons/watchdog_<lang>.log 2>&1 &
   ```

   Every 5 min it checks for new entries; after 20 min with none it unloads the model with `lms`
   and sends one small request to load it again. It exits when the run ends. `CHECK` and `STALL`
   (seconds) change the timings.

2. **Check:** `python3 scripts/lexicons/verify.py --lang <lang>`, then read the report. Problems
   found in earlier languages that the checks flag, or that are worth searching for:
   - Hebrew words changed (letters swapped for Arabic/Persian look-alikes): restore them from the
     English (the quoted Hebrew words, in order).
   - Names or words half in Latin letters, or left in English; for Latin-script languages, look for
     English words that also occur in the English entry.
   - `</i)` for `</i>` before a Usage list starting with "(".
   - Greek grammar labels (`pass:` read as the verb "to pass"), verb glosses (infinitives, English
     word order, an added pronoun), KJV senses in `Usage:` ("meat" = food, "quick" = alive,
     "prevent" = go before).
   Fix entries in `out-<lang>/` and keep the original in `backup/`.

3. **Package:** `python3 scripts/lexicons/package_lexicon.py --lang <lang> [--version v0.1]` writes
   `tcResources/<lang>/lexicons/{ugl,uhl}/<version>_Door43-Catalog/contents.zip` (plus `index.json`
   for Hebrew) and the DCS repo content in `temp/<lang>_ugl/` and `temp/<lang>_uhl/`.

4. **Publish:** add `manifest.yaml`, `README.md` and `.gitignore` to each repo (copy them from an
   existing language, e.g. https://git.door43.org/test_org/fa_ugl), commit, create the empty repo
   `test_org/<lang>_<lex>` on DCS and push. Commit the tcResources files in translationCore.
