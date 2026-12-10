---
paths:
  - "scripts/*llama-server*"
---

**Bundled llama-server (build):** `build-macos|linux|win` run `prebuild → fetch-llama-server → electronite-build-* → add-llama-server`.
- `scripts/fetch-llama-server.js` (`npm run fetch-llama-server`, `-- --all`, `-- --targets=…`, `-- --force`) downloads the pinned llama.cpp release (`llamaCppTag` in `package.json`) into `vendor/llama-server/<platform>-<arch>/`. It verifies checksums against `scripts/llama-server-checksums.json` (refresh with `-- --update-checksums` after bumping the tag) and keeps only the server, its libraries and licenses.
- Builds per platform:
  - Windows x64, Windows arm64, Linux x64 and Linux arm64 use the Vulkan builds, trimmed to baseline CPU variants (Windows arm64 has a single `ggml-cpu.dll`). On Windows, the script adds the MSVC runtime DLLs for each target's arch: from System32 when it matches the build machine, otherwise from Visual Studio's `VC/Redist/MSVC/<version>/<arch>` (found with `vswhere`). So the x64 CI runner needs the VS arm64 build tools. `add-llama-server.js` fails if any DLL's arch doesn't match the target.
  - macOS uses the upstream arm64 (Metal) and x64 builds. The universal app bundles both, and the manager picks one at runtime.
- `scripts/add-llama-server.js` copies them into each packaged app in `dist/` after packaging: `Contents/Resources/llama-server/` on Mac, `resources/llama-server/` elsewhere. Copying after packaging means the universal-app merge never sees them. It then smoke-tests `llama-server --version` for the binaries the machine can run (`--no-smoke-test` or `LLAMA_SERVER_SKIP_SMOKE_TEST=1` to skip).
- The upstream Linux builds need glibc 2.34+, `libssl3` and `libgomp1` (Ubuntu 22.04+, Debian 12+). The deb recommends those plus `libvulkan1` and `mesa-vulkan-drivers`. The CI container (Debian buster) can't run them, so on Linux the smoke test only warns when a system library is missing or too old. Re-run `npm run update-attributions` after bumping llama.cpp. See `plan/embed-llama-server.md` for decisions and status.
