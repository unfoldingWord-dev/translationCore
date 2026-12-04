---
paths:
  - "scripts/attributions/**"
  - "src/js/components/home/license/**"
---

**License attributions (About → Licenses screen):** `src/js/components/home/license/attributionData.json` is generated. Don't edit it by hand. Edit `scripts/attributions/attributionHelpers.js` and run `npm run update-attributions`.
- `staticPackages`: things not found in npm dependencies: Electron (version read from the installed `electronite`), llama.cpp (version from `llamaCppTag` in `package.json`), the LLVM OpenMP runtime (Windows `libomp.dll`), the vendored CSS libraries, and the sources of the bundled lexicons (Open Scriptures Hebrew Lexicon, CC BY 4.0, which asks for credit to the Open Scriptures Hebrew Bible Project; Dodson Greek-English Lexicon, public domain).
- `staticFonts`: every bundled font. Versions are from the font files' name tables. Add an entry whenever a font is added to `src/fonts/`.
- npm packages are collected automatically from `package.json` dependencies, from `src/tC_apps/*/package.json`, and from the dependencies of our own packages. Our own packages (in `ignorePackages`, or with a `unfoldingWord`, `unfoldingWord-dev` or `translationCoreApps` GitHub repository) aren't listed themselves. Build/test-only packages are skipped (`buildOnlyPackages`, `@types/*`). Use `packageRename` for forks.
- Re-run `npm run update-attributions` after adding or upgrading dependencies, fonts, vendored CSS or bundled binaries. `src/__tests__/Licenses.test.js` checks that the rendered screen matches.
