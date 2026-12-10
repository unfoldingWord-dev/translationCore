# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

translationCore is an Electron-based desktop app for Bible translation checking. It provides an extensible platform for systematically checking translations against original language sources. The app integrates checking tools (translationWords, translationNotes, wordAlignment) as git submodules in `src/tC_apps/`.

## Setup

```bash
npm i --legacy-peer-deps
npm run load-apps       # Initialize submodule checking tools
npm start               # Runs React dev server + Electron concurrently
```

Node >=16.14.0 <16.15 and npm >=7.18.1 are required (enforced via engine-strict).

## Common Commands

Run a single test file (plain `npx jest` fails because it doesn't transform the source):
```bash
npm run test-one -- --watchAll=false src/__tests__/path/to/test.test.js
```

After a Mac build, create the DMG:
```bash
./node_modules/.bin/gulp release-macos-universal --out=artifacts/universal/tCore-macos-universal.dmg
```

## Architecture

**AI API bridge** (`window.AiAPIs`, the bundled llama-server and model updates): the code is in `electronite/`. Notes are in `.claude/rules/ai-bridge.md`.

**Checking tools** (`src/tC_apps/`) are independent git submodules:
- `translationWords` — Word-level checking against translation word lists
- `translationNotes` — Verse-level notes checking
- `wordAlignment` — Source/target language word alignment tool

Tools communicate with the host app via a defined API documented in `API.md`.

**Build pipeline:**
1. `craco.config.js` overrides the Create React App webpack config. It copies `tcResources`, `src/tC_apps`, `src/locale`, the preload scripts (`preloadSplash.js`, `preloadAiApi.js`) and other assets into `build/`. A new preload or other file that the main process loads at runtime must be added there. Run with Node 16: Node 20 fails with `ERR_OSSL_EVP_UNSUPPORTED`.
2. `electronite/webpack.config.js` bundles the main process into `build/main.js` (target: electron-main). Modules it `require`s are bundled, but files it loads by path (preloads) are not.
3. `electronite-packager` packages the combined output per platform.

**Resources:** `tcResources/` holds Bible resources per language (en, el-x-koine, hbo, hi, and other gateway languages). `npm run minimal-resources` loads just en + original languages; `npm run update-resources` refreshes all.
- Lexicons (`tcResources/en/lexicons/ugl` and `uhl`) are kept on DCS. To push changes, add the repo as a remote (`git remote add d43 https://<username>@git.door43.org/test_org/en_ugl.git`), commit, then `git push -u d43 <branch_name>`.
  - Greek: https://git.door43.org/test_org/en_ugl. Its content is Jeffrey Dodson's public-domain Greek-English lexicon (https://github.com/biblicalhumanities/Dodson-Greek-Lexicon, `dodson.csv`): `brief` and `long` are its short and longer glosses (all 5,408 entries match, checked 2026-12-02).
  - Hebrew: https://git.door43.org/test_org/en_uhl. Its source is https://github.com/unfoldingWord-dev/HebrewLexicon, which came from https://github.com/openscriptures/HebrewLexicon.

**Localization:** edit only `src/locale/English-en_US.json`, then copy new keys to the other languages with the steps in `.claude/rules/locales.md`.

**Fonts:** Font files are in `src/fonts/` (complex-script fonts in `src/fonts/complexScript/`). They are loaded by `@font-face` rules in `src/css/styles.css` and in `public/previewStyles-*.css` (one stylesheet per print-preview font). `src/js/common/complexScriptFonts.js` maps the complex-script fonts. `styles.css` also imports vendored CSS from `src/css/` (Bootstrap 3.3.6 with Glyphicons Halflings, hint.css). `font-awesome.min.css` is not imported and its fonts aren't in the repo.

**License attributions:** `src/js/components/home/license/attributionData.json` is generated, so don't edit it by hand. Run `npm run update-attributions` after adding or upgrading dependencies, fonts, vendored CSS or bundled binaries. Notes are in `.claude/rules/licenses.md`.

**Bundled llama-server (build):** after bumping `llamaCppTag` in `package.json`, run `npm run fetch-llama-server -- --update-checksums` and `npm run update-attributions`. Notes are in `.claude/rules/llama-server-build.md`.

## Code Conventions

- Prefer async/await over Promise chains
- `.usfm` and `.txt` files preserve trailing whitespace

## Branch & PR Workflow

Branch naming: `feature-GITHUB_USERNAME-ISSUE_NUMBER` or `feature-GITHUB_USERNAME-SHORT_DESCRIPTION` off `develop`.

PRs target `develop`. Before submitting: merge `develop` locally, test thoroughly.

CI runs on push to `master`, `develop`, `release-*`, `sandbox-*` branches and on all PRs.

## Dependency Modules from unfoldingWord

These are regular `dependencies` in `package.json`. When behavior depends on one of them, read the installed code in `node_modules/<pkg>`, which matches the installed version. Don't assume the GitHub default branch matches. These modules are under our control and may need changes to implement features or fix bugs.

During feature work, `checking-tool-wrapper` and `tc-ui-toolkit` are often pinned to local `.tgz` builds (e.g. `/Users/.../checking-tool-wrapper-7.4.12-beta.N.tgz`). Recent commits bump both together. Reinstall with `npm i --legacy-peer-deps` after changing them.

Packages: `checking-tool-wrapper`, `tc-ui-toolkit`, `tc-source-content-updater`, `usfm-js`, `word-aligner`, `tc-electron-env`, `tsv-groupdata-parser`, `string-punctuation-tokenizer`, `bible-reference-range`, `tc-tool`, `tc-strings`, `wordmap`, `wordmap-lexer`.
