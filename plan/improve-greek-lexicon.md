# Plan: Improve the English Greek (New Testament) lexicon

Started 2026-12-02 on branch `feature-mcleanb-add-suggestions-support`. Status: draft, nothing run yet.

Lexicon: `tcResources/en/lexicons/ugl/v0_Door43-Catalog/contents.zip` (resource id `ugl`, but the
content is Dodson's lexicon, not the unfoldingWord Greek Lexicon; see "Source and DCS" below). This
plan covers one problem at a time; problem 1 is below. Later problems get their own sections.

## 1. What we have

- 5,408 entries, one file per Strong's number: `content/<n>.json` = `{"brief": ..., "long": ...}`,
  zipped as `contents.zip`. There is no `index.json` (the Hebrew `uhl` has one).
- Last changed 2019 (zipped in `88380d820`); it has not been updated from Door43 since.
- `brief`: average 18.5 characters, longest 75, none empty. Verbs are written in the first person
  ("I say, speak", "I cover up"); nouns usually with an article ("a priest").

### Who reads which field

| Field | Reader | Use |
|---|---|---|
| `long` | `tc-ui-toolkit` `WordLexiconDetails.js:234` | Lexicon popup in the checking tools |
| `brief` | `checking-tool-wrapper` `lib/utils/originalLanguageUtils.js:288-324` | Gloss of the Greek word in the AI suggestions prompt (tags stripped) |
| path only | `src/js/helpers/LexiconHelpers.js`, `actions/ResourcesActions.js` | Load entries; language hard-coded to `en` |

`brief` is not shown in translationCore's UI, so its main effect today is on AI suggestions.

### Source and DCS (checked 2026-12-02)

- **Source: Jeffrey Dodson's Greek-English lexicon (public domain).** Compared all 5,408 entries
  with `dodson.csv` from https://github.com/biblicalhumanities/Dodson-Greek-Lexicon (commit
  `74f7035`, 2018-01-11), by Strong's number: 5,408 of 5,408 `brief` match its short gloss exactly,
  and 5,406 `long` match its longer gloss. The other 2 are an encoding bug in our copy (below).
  Dodson has no other numbers, so the coverage is the same. Dodson's verbs are first person
  ("I say"), which explains the style of `brief`.
- **DCS copy: https://git.door43.org/test_org/en_ugl**, files in `ugl/v0/content/<n>.json`. Its
  5,408 files are byte-for-byte the same as our `contents.zip`. Its 10 commits (2021-08-25 to
  2021-09-14) only added the files, moved them into `v0/` and edited `manifest.yaml` and `README.md`.
  No entry has changed since. So the "upstream drift" risk is resolved: no drift.
- **Manifest on DCS:** `version: '0.1'`, `rights: 'CC BY-SA 4.0'`, and the README says "source ?".
  Dodson is public domain, so the manifest and README should name Dodson as the source. Whether to
  keep CC BY-SA for our changes is the author's call.
- **Not the same as `unfoldingWord/en_ugl`** (https://git.door43.org/unfoldingWord/en_ugl). That's the unfoldingWord® Greek Lexicon, an active,
  separate project (last commit 2026-11-25, many editor forks): Markdown entries in
  `content/G<nnnnn>/01.md`, based on Abbott-Smith (1922), 6,304 entries. It has no `brief`/`long`
  JSON. It's a possible later source for better glosses, but is out of scope here.
- **Encoding bug:** entries 3366 and 3383 have `neitherâ\x80¦nor` (a UTF-8 ellipsis decoded twice)
  in `long`, where Dodson has `neither...nor`. Fix these two in a separate commit (Step 0).

### What the Dodson source changes in this plan

1. **The premise is weaker.** Problem 1 assumed `brief` is in King James English. Dodson is a modern
   public-domain glossary, not a KJV-era work. That fits the scan: most briefs are plain English,
   and about 107 matched the dated-word regex. Expect a few hundred changes, not a rewrite. This
   supports Decision 2 ("change only what's dated") and the pilot gate. The pilot may show the job
   is small enough to do by hand.
2. **No active upstream.** The Dodson repo has one commit (`74f7035`, 2018-01-11, "Normalized to
   NFKC") and nothing since. Our edits are a permanent fork, so `test_org/en_ugl` on DCS becomes
   the source of truth and should be edited first (open question 5). Offering fixes back to
   `biblicalhumanities` is optional.
3. **License is not a blocker.** Dodson is public domain, so we can change it freely. The DCS
   manifest's `CC BY-SA 4.0` is our choice, not inherited. The README and manifest should name
   Dodson as the source.
4. **We have a clean reference copy.** `dodson.csv` is the original for the Step 5 check that
   `brief` and `long` are unchanged, and gives the right text for entries 3366 and 3383.
5. **Existing modern glosses are an alternative to model rewrites.** `brief` is a short gloss keyed
   by Strong's number, so an openly licensed modern gloss list could replace or check it, maybe
   more reliably than a model. Candidates:
   - `unfoldingWord/en_ugl` glosses. Many of its 6,304 entries are only partly filled in (the one
     opened, G26040, is `Needs2ndReview` with an empty definition).
   - STEPBible's brief Greek lexicon (TBESG). **Not checked:** that it exists, is keyed by Strong's,
     has modern glosses and an open license is from memory.

   Step 0.5 compares them before any script is written. Even if the model does the rewrites, these
   could serve as a check on its output.
6. **No part-of-speech data.** The Dodson README mentions parts of speech, but neither
   `dodson.csv` (columns: Strong's, GK, Greek word, brief, longer) nor `dodson.xml` has them. The
   "keep 'I' on verbs" check still has to infer verbs from the "I …" form.

Unchanged: who reads which field, the `brief_modern` approach, the model choice, the pilot gate and
the new version folder.

## 2. Problem 1: `brief` uses dated English

**Claim to check.** `brief` is said to be in King James English.

**What the data shows (2026-12-02, scan of all 5,408 briefs).**
- Most briefs are already plain modern English: "a temple, shrine", "I join closely", "thought,
  intention, purpose".
- Some use dated or KJV-sense words: "cleave to", "usury", "alms-giving, charity", "a spear-man",
  "I am acted upon, suffer" (suffer = undergo; elsewhere KJV "suffer" = allow), "quick" (= alive),
  "let" (= hinder), "meat" (= food), "prevent" (= go before).
- A regex for typical KJV words matched about 107 entries, many of them false hits ("rest",
  "priest"). It can't catch dated *senses* of ordinary words, so the real count is unknown.
  Estimate (inference): a few hundred entries need a change; most will stay as they are.

**Goal.** Add a field `brief_modern` to every entry: the `brief` in plain modern English with the
same meaning. Keep `brief` and `long` unchanged.

```json
{"brief": "I join closely, cleave to", "brief_modern": "I join closely, cling to", "long": "..."}
```

### Decisions (proposed; confirm before Step 3)

1. **`brief_modern` only where it differs from `brief`** (changed 2026-12-02 by the author; first
   proposed as a copy on every entry). A missing `brief_modern` means `brief` is already modern.
   Readers use `brief_modern || brief`, as checking-tool-wrapper `84b8d1c` does.
2. **Same style as `brief`:** keep the first-person verb form ("I ..."), articles, the
   comma-separated list of senses and their order. Change only words that are dated or whose
   modern sense differs. Don't add, drop or explain senses.
3. **Model:** `qwen/qwen3.8-27b` on LM Studio, **thinking off** (`reasoning_effort: "none"`).
   Evidence from the es-419 trial (2026-12-01): `/no_think` and `chat_template_kwargs` don't stop
   its thinking; `reasoning_effort: "none"` does. Thinking was about 9x slower for a slight gain.
   The pilot (Step 2) re-checks this for this task.
4. **New version folder** so installed copies update: write `v0.1_Door43-Catalog` (same layout).
   `ResourcesHelpers.copyMissingSubfolders` copies a lexicon to the user's resources only when the
   latest bundled version folder is missing there, so changing `v0` in place would not reach
   existing users. Remove `v0_Door43-Catalog` from `tcResources` once `v0.1` is checked.

### Steps

**Step 0. Quick fixes on DCS (separate commit).** In `test_org/en_ugl`, on a branch pushed with the
`d43` remote:
- Name Dodson as the source in `README.md` (replace "source ?") and `manifest.yaml`, with the link
  to https://github.com/biblicalhumanities/Dodson-Greek-Lexicon.
- Fix `long` in entries 3366 and 3383 to `neither...nor`, as in Dodson.
- Then rebuild the bundled `contents.zip` from DCS. This needs a version bump to reach installed
  copies (see Decision 4), so it may be better to ship with Step 5.

**Step 0.5. Compare existing modern glosses (gate).** Take about 50 briefs: dated ones from the
regex hits plus a few normal ones. Look up each in `unfoldingWord/en_ugl` and STEPBible's TBESG
(check first that TBESG exists, is keyed by Strong's and what its license is). Record for each
source: coverage, whether its gloss is modern and accurate, and the license. Decide:
- **Use existing glosses** for `brief_modern`, with the model only for gaps, or
- **Use the model** as planned in Steps 1-4, and use a source with good coverage as a check, or
- **Do it by hand** if the dated entries are few enough.

**Step 1. Script.** `scripts/lexicons/modernizeBriefs.js` (Node, like the other scripts):
- Reads entries straight from `contents.zip`; writes each result to a work folder, one file per
  entry, and skips entries already done, so an interrupted run resumes.
- Sends batches (about 40 briefs) as JSON `{id: brief}` with a fixed system prompt (kept identical so
  LM Studio reuses its prompt cache). The prompt gives the rules from Decision 2 and a list of dated
  words with their meanings, and asks for `{id: brief_modern}` back.
- Checks each answer: same ids; non-empty; number of comma-separated senses unchanged; length
  within 0.5x-2x; first-person "I" kept on verbs. A failed entry is retried alone, up to 3 tries,
  then left for review.
- Options: `--ids`, `--limit`, `--batch`, `--workers`, `--think`, `--model`, `--base-url`.
- Writes a review CSV: id, `brief`, `brief_modern`, changed (yes/no), first part of `long`.

**Step 2. Pilot (gate).** Run about 150 entries: the ~107 regex hits plus a random 50.
- Measure time per batch with thinking off, and on for 20 entries.
- **The author reviews the CSV.** Gate: changed entries are right and unchanged entries really
  needed no change. If not, adjust the prompt and repeat. Stop and decide if the quality isn't
  there.

**Step 3. Full run.** All 5,408 entries, thinking off unless the pilot says otherwise.
- Time estimate (inference, to be replaced by the pilot's numbers): about 5,400 x ~10 output
  tokens plus JSON overhead, about 100k tokens, at the ~10 tokens/s measured on 2026-12-01: about
  3 hours with one worker, less with 3 parallel workers.

**Step 4. Review.** Look over every changed entry in the CSV (expected: a few hundred), plus a
random 100 unchanged ones. Fix by hand in the work folder and record each fix.

**Step 5. Package.** Build `tcResources/en/lexicons/ugl/v0.1_Door43-Catalog/contents.zip` with the
same `content/<n>.json` layout. Check:
- `npm run update-resources` still passes `validateLexicons()`.
- On first start, translationCore copies `v0.1` into `~/translationCore/resources/en/lexicons/ugl/`.
- `brief` and `long` are byte-for-byte unchanged in every entry (a script compares v0 and v0.1).

**Step 6. Use it (separate change in `checking-tool-wrapper`).** In `originalLanguageUtils.js`,
use `entry.brief_modern || entry.brief` as the gloss. Measure with the suggestions evaluation suite
before and after (paired comparison); adopt only if it doesn't lower accuracy.

### Risks

- **Over-modernizing:** the model rewrites briefs that were fine, or narrows a sense. Mitigated by
  "change only what's dated", the sense-count check, and review of every change.
- **Theological terms:** words like "justify", "propitiation", "grace" are standard, not dated.
  The prompt says to keep standard theological vocabulary.
- **Upstream drift:** resolved 2026-12-02. `test_org/en_ugl` is identical to our copy (see "Source
  and DCS").
- **Version name:** the DCS manifest already says `version: '0.1'` for the unchanged content, so the
  `v0.1` in Decision 4 would clash with it. Pick the next version (e.g. `0.2`) and change the manifest
  to match.
- **Other readers:** anything that reads the lexicon with a strict schema would see a new field.
  None found in this repo, tc-ui-toolkit or checking-tool-wrapper (searched 2026-12-02).

### Open questions

1. Should `brief_modern` go on every entry (Decision 1) or only on changed ones?
2. Version name `v0.1_Door43-Catalog`, and remove `v0` after?
3. After the Greek lexicon, do the same for the Hebrew `uhl` (8,674 entries, whose `brief` comes
   from Strong's)?
4. Should the es-419 translation (started 2026-12-01, not run) wait for this and translate from
   `brief_modern` instead of `brief`?
   - **Decided 2026-12-02 (author):** even with a GL lexicon (e.g. es-419), the AI suggestions prompt
     keeps the English gloss (`en` lexicon, `brief_modern || brief`), because English is well
     supported by the models. Only the lexicon popups (checking-tool-wrapper and wordAlignment
     `getLexiconData`, both hard-coded to `en` today) would switch to the GL, falling back to `en`
     for each entry. No change needed in `originalLanguageUtils.js`, which already reads `en` only.
5. Should the changes go to `test_org/en_ugl` first (on a branch, pushed with the `d43` remote), with
   the bundled zip built from there? That would keep DCS as the source of truth. (Recommended now
   that the upstream Dodson repo is known to be inactive.)
6. Should our fixes be offered back to `biblicalhumanities/Dodson-Greek-Lexicon`?

## Results

- **Step 0 (2026-12-02):** commit `3771c63` on branch `dodson-source-and-fixes` of
  `test_org/en_ugl`. README and manifest (`creator`, `description`, `modified`) name Dodson; entries
  3366 and 3383 fixed and now match `dodson.csv`. No version bump. The bundled `contents.zip` is not
  rebuilt yet; that waits for Step 5 and the version decision.
- **Step 0 pushed; Hebrew credit (2026-12-02):** `dodson-source-and-fixes` (`3771c63`) pushed to
  `test_org/en_ugl`. Also `credit-open-scriptures` (`effbdfa`) pushed to `test_org/en_uhl`: README and
  manifest credit the Open Scriptures Hebrew Bible Project (CC BY 4.0). PRs not opened yet.
- **Step 0.5 (2026-12-02): compare with existing glosses.**
  - Sources:
    - TBESG from https://github.com/STEPBible/STEPBible-Data (commit `5de0a47`, 2026-11-02),
      `Lexicons/TBESG - …CC BY.txt`. License CC BY 4.0: credit Tyndale House and STEPBible.org and
      link to STEPBible.github.io/STEPBible-Data. Per row: extended Strong's, Greek, part of speech
      (`G:V`, `G:N-M`, …), a one-word Tyndale gloss, and an Abbott-Smith definition.
    - `unfoldingWord/en_ugl` (shallow clone, last commit 2026-11-25), `#### Glosses:` lines per sense.
  - **Coverage of our 5,408 entries:** TBESG has a gloss for all 5,408. UGL has a file for 5,364
    and glosses for 5,301.
  - **Dated-word regex** (about 60 dated words, `\w+eth` and similar) matched **89** briefs. Sample:
    40 of those plus 10 random others (seed 42). By Claude's reading (not yet reviewed by the
    author):
    - About 24 of the 40 really need a change: e.g. smite, begotten, hither/thither/yonder, tarry,
      wherefore, whence, raiment, alms, abide, behold, "suffer long", travail, "let" (= lease).
    - About 16 were false hits or fine as they are: "Elisabeth" and "Seth" (matched `\w+eth`),
      "suffer" meaning undergo, "let go", "let down", "reckon", "quick, swift".
    - None of the 10 random others needed a change. That sample is too small to rule out dated
      senses outside the regex.
    - Estimate (inference): about 50-60 of the 89 hits need a change, plus an unknown smaller number
      the regex misses. That's far below the "few hundred" first estimated.
  - **TBESG gloss:** modern, but one sense only and in infinitive form ("to remain" for Dodson's "I
    tarry, continue, stay"). Sometimes too narrow ("for" for 1355 "wherefore"; "slinger" for 1187).
    Can't replace `brief` without breaking Decision 2 (keep the senses). Useful as a check, and its
    part of speech identifies verbs (Decision 6 gap).
  - **UGL glosses:** several senses, mostly modern, but they keep some of the same dated words
    ("raiment", "begotten", "thither", "usury", "smite", "slay"). Not a ready replacement either.
  - **Decision (proposed, for the author to confirm):** don't write the model script (Steps 1-3).
    Edit the dated briefs by hand, about 90 entries, using the review CSV, which shows Dodson, TBESG
    and UGL side by side. If the model is used at all, only to draft suggestions for those rows.
    Steps 4-6 stay.
  - Files (in gitignored `temp/lexicon-compare/`): `compare.py` (needs the clones in the session
    scratchpad), `sample-50.csv` (the sample above), `dated-hits-89.csv` (all 89 hits, the review
    list).
- **Suggestions for review (2026-12-02):** `temp/lexicon-compare/review-89.csv`, built from
  `suggestions.py`. 63 changed, 26 kept (each with a reason). Flagged for the author: theological
  terms (313, 1080, 1084, 3439), sense count changed (2396, 2400, 3304, 4674), name spelling (1665),
  and 5110 "usury" (kept). The `decision` column is for the author's accept, edit or reject.
- **Review done (2026-12-02):** the author accepted all 89 rows as suggested, flagged ones included.
- **Applied (2026-12-02):** commit `0abc160` on branch `add-brief-modern` of `test_org/en_ugl` (based
  on `dodson-source-and-fixes`), not pushed yet. All 5,408 entries now have `brief_modern` (key order
  `brief`, `brief_modern`, `long`; same JSON formatting; each file +1 line). 63 differ from `brief`.
  Checked: `brief` and `long` match `dodson.csv` in all 5,408. Manifest `version` and
  `source.version` are now `0.2`, and the README describes the fields. Next: build
  `tcResources/en/lexicons/ugl/v0.2_Door43-Catalog/contents.zip` (decide whether to remove `v0`).
- **Merged on DCS (2026-12-02):** en_ugl PRs #4 (Dodson source) and #5 (`brief_modern`), master
  `f84fec2`; en_uhl PR #4 (Open Scriptures credit).
- **Step 5 packaged (2026-12-02):** built `tcResources/en/lexicons/ugl/v0.2_Door43-Catalog/contents.zip`
  from en_ugl master `f84fec2` (`ugl/v0/content`): a `content/` folder entry plus 5,408
  `content/<n>.json`, 1,015,845 bytes. Removed `v0_Door43-Catalog` (`git rm`). Checks:
  - Extracted with `adm-zip`, the extractor `extractZippedResourceContent` uses: identical to DCS
    master (`diff -r`), 63 entries with `brief_modern` != `brief`.
  - `getLatestVersionsAndOwners` (what `validateLexicons` uses) finds `v0.2_Door43-Catalog` for ugl
    and `v0.1_Door43-Catalog` for uhl.
  - `LexiconHelpers`, `ResourcesHelpers` and `MigrationActions` tests: 40 passed, 19 snapshots passed.
  - In the app (2026-12-02, dev build): the startup log shows "Copied en lexicon from static lexicons
    to user resources path." and the unzip of `…/ugl/v0.2_Door43-Catalog/contents.zip`. The user copy
    has 5,408 entries (63 with `brief_modern` != `brief`); `v0` is still there beside it. A temporary
    "TEST" in `long` of 4347 in the user's `v0.2` copy showed in the lexicon popup, so the popup
    reads `v0.2`. The edit was reverted. Not committed yet.
- **`brief_modern` only where it differs (2026-12-02):** the author decided an identical copy isn't
  needed. Commit `007c1f1` on branch `drop-unchanged-brief-modern` of `test_org/en_ugl` (from master
  `f84fec2`), not pushed yet: removed the field from 5,345 entries, kept it in the 63 that differ;
  README updated. Checked against master: `brief` and `long` unchanged in all 5,408, the 63
  `brief_modern` values unchanged, key order and JSON formatting kept (one line removed per file).
  Then, at the author's request, version bumped to `0.3` (commit `214ce3e`: manifest `version` and
  `source.version`, README) so installed copies update. Next: push and PR on DCS, then build
  `tcResources/en/lexicons/ugl/v0.3_Door43-Catalog/contents.zip` from the merged master and remove
  `v0.2_Door43-Catalog`.
- **v0.3 merged and packaged (2026-12-02):** en_ugl PR #6 merged, master `badcac0`. Built
  `tcResources/en/lexicons/ugl/v0.3_Door43-Catalog/contents.zip` from `ugl/v0/content` at that
  commit, in the v0.2 layout (a `content/` folder entry, then 5,408 `content/<n>.json` in numeric
  order, deflated), 967,308 bytes. Removed `v0.2_Door43-Catalog` (`git rm`). Checks:
  - Extracted with `adm-zip`: identical to en_ugl master `badcac0` (`diff -r`); 5,408 entries, 63
    with `brief_modern`.
  - `resourcesHelpers.getLatestVersionsAndOwners` finds `v0.3_Door43-Catalog` for ugl and
    `v0.1_Door43-Catalog` for uhl.
  - `LexiconHelpers`, `ResourcesHelpers`, `ResourcesHelpers2`, `ResourceHelpers`,
    `ResourceHelpers-updateResources` and `MigrationActions` tests under Node 16.14.2 (`craco test`):
    95 passed, 27 snapshots passed.
  - Not yet checked in the app: on next start, the log should show `v0.3` copied to
    `~/translationCore/resources/en/lexicons/ugl/`.
