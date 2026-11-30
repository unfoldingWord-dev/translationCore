/**
 * Checks the AI models in ~/translationCore/models against the `.gguf` files published in a GitHub release,
 * and downloads the ones that are missing or different (see AppMenu → "Check for model updates").
 *
 * A local model is out of date when its SHA-256 differs from the digest GitHub reports for the release asset
 * (or, if the release doesn't give a digest, when its size differs). Hashing a model takes a few seconds per GB,
 * so the hashes are cached in `.model-digests.json` in the models folder and reused while a file's size and
 * modification time haven't changed.
 *
 * Downloads go to `<name>.download` (which llama-server doesn't list), are checked against the release digest,
 * and only then replace the model, so a failed or cancelled download never leaves a broken model behind.
 *
 * GitHub limits release assets to 2 GiB, so a larger model can be published in parts made with `split`, e.g.
 * `big.gguf.part-aa`, `big.gguf.part-ab`, ... (`split -b 1900m big.gguf big.gguf.part-`). The parts are listed as
 * one model, `big.gguf`, and downloaded one after another into one file. GitHub gives a digest for each part but
 * not for the whole file, so an installed model is checked by hashing it in the same pieces as the parts.
 */
const crypto = require('crypto');
const fs = require('fs');
const http = require('http');
const https = require('https');
const path = require('path');

// the repo whose releases hold the models. The newest published release with a `v*-llms` title (e.g.
// 'v0.9.0-llms - uw LLM Models - Beta') is used - publish a new one to send new models to users.
const MODELS_REPO = Object.freeze({
  owner: 'unfoldingWord',
  repo: 'checking-tool-wrapper',
});
// a word in the release title starting with `v` and ending with `-llms`
const MODELS_RELEASE_TITLE = /(^|\s)v\S*-llms(?=\s|$)/i;
// a part of a split model: `<model>.gguf.part-aa` (or `<model>.part-aa`), with `split`'s letter or number suffixes
const MODEL_PART = /^(.+?)\.part-([a-z]+|[0-9]+)$/i;
// models offered in addition to the release's (hard-coded for now). The URL is pinned to a commit so the file
// can't change under the SHA-256. A release model with the same name takes precedence.
const EXTRA_MODELS = Object.freeze([
  Object.freeze({
    // LM Studio's `qwen/qwen3-4b-2507` - https://huggingface.co/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF
    name: 'Qwen3-4B-Instruct-2507-Q4_K_M.gguf',
    size: 2497280448,
    sha256: '8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc',
    url: 'https://huggingface.co/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF/resolve/'
      + '4edb920b6f14e3b9284d4502a6485103d72cde05/Qwen3-4B-Instruct-2507-Q4_K_M.gguf',
    updatedAt: '2025-08-06T15:39:11.000Z',
  }),
]);
const DIGEST_CACHE_FILE = '.model-digests.json';
const DOWNLOAD_SUFFIX = '.download';
const USER_AGENT = 'translationCore';
const MAX_REDIRECTS = 5;
const REQUEST_TIMEOUT_MS = 30 * 1000; // with no data received
const PROGRESS_INTERVAL_MS = 250;

/**
 * @param {{owner: string, repo: string}} repo
 * @return {string} GitHub API URL listing the repo's releases (newest first)
 */
function getReleasesApiUrl(repo = MODELS_REPO) {
  return `https://api.github.com/repos/${repo.owner}/${repo.repo}/releases?per_page=100`;
}

/**
 * Starts a GET request, following redirects (GitHub release downloads redirect to a storage host).
 * @param {string} url
 * @param {object} [options]
 * @param {object} [options.headers]
 * @param {object} [options.signal] - `{ cancelled: boolean, onCancel: function }` from createCancelToken()
 * @param {number} [redirects=0]
 * @return {Promise<http.IncomingMessage>} a response with status 200
 */
function openUrl(url, { headers = {}, signal } = {}, redirects = 0) {
  return new Promise((resolve, reject) => {
    const parsed = new URL(url);
    const client = parsed.protocol === 'http:' ? http : https;
    const req = client.get(parsed.href, { headers: { 'User-Agent': USER_AGENT, ...headers } }, (res) => {
      const { statusCode, headers: resHeaders } = res;

      if ([301, 302, 303, 307, 308].includes(statusCode) && resHeaders.location) {
        res.resume();

        if (redirects >= MAX_REDIRECTS) {
          reject(new Error(`Too many redirects getting ${url}`));
          return;
        }
        // only the first request goes to GitHub - don't send its headers on to the storage host
        resolve(openUrl(new URL(resHeaders.location, url).href, { signal }, redirects + 1));
        return;
      }

      if (statusCode !== 200) {
        res.resume();
        reject(new Error(`HTTP ${statusCode} getting ${url}`));
        return;
      }
      resolve(res);
    });

    req.setTimeout(REQUEST_TIMEOUT_MS, () => req.destroy(new Error(`Timed out getting ${url}`)));
    req.on('error', reject);

    if (signal) {
      signal.onCancel(() => req.destroy(new Error('cancelled')));
    }
  });
}

/**
 * @param {string} url
 * @param {object} [headers]
 * @return {Promise<object>} the parsed JSON body
 */
async function getJson(url, headers = {}) {
  const res = await openUrl(url, { headers: { Accept: 'application/vnd.github+json', ...headers } });
  const chunks = [];

  for await (const chunk of res) {
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

/**
 * @param {string} digest - e.g. 'sha256:abc...'
 * @return {string|null} the lower-case hex SHA-256, or null if it isn't a SHA-256 digest
 */
function parseSha256Digest(digest) {
  const match = /^sha256:([0-9a-f]{64})$/i.exec(digest || '');
  return match ? match[1].toLowerCase() : null;
}

/**
 * Picks the models release: the most recently published (not draft) release with a `v*-llms` title.
 * @param {Array<object>} releases - from the GitHub releases API
 * @return {object|null}
 */
function findModelsRelease(releases) {
  const time = release => Date.parse(release.published_at || release.created_at) || 0;

  return (releases || [])
    .filter(release => !release.draft && MODELS_RELEASE_TITLE.test(release.name || ''))
    .sort((a, b) => time(b) - time(a))[0] || null;
}

/**
 * @param {string} suffix - a `split` suffix: letters ('aa', 'ab', ...) or digits ('00', '01', ...)
 * @return {number} its position in the sequence
 */
function partSuffixIndex(suffix) {
  if (/^[0-9]+$/.test(suffix)) {
    return parseInt(suffix, 10);
  }
  return suffix.toLowerCase().split('').reduce((index, letter) => index * 26 + letter.charCodeAt(0) - 97, 0);
}

/**
 * Combines the parts of split models (`<model>.gguf.part-aa`, ...) in a release's assets into one model each.
 * A model whose parts aren't a complete sequence (e.g. `part-aa` and `part-ac`) is left out.
 * @param {Array<object>} assets - from the GitHub releases API
 * @return {Array<{name: string, size: number, sha256: null, url: null, updatedAt: string,
 *   parts: Array<{name: string, size: number, sha256: string|null, url: string}>}>}
 */
function getSplitModels(assets) {
  const groups = new Map();

  for (const asset of assets) {
    const match = MODEL_PART.exec(asset.name || '');

    if (match) {
      const base = match[1];
      const name = /\.gguf$/i.test(base) ? base : `${base}.gguf`;

      if (!groups.has(name)) {
        groups.set(name, []);
      }
      groups.get(name).push({ asset, suffix: match[2] });
    }
  }

  const models = [];

  for (const [name, parts] of groups) {
    parts.sort((a, b) => a.suffix.length - b.suffix.length || partSuffixIndex(a.suffix) - partSuffixIndex(b.suffix));

    const first = parts[0].suffix;
    const numeric = /^[0-9]+$/.test(first);
    const start = partSuffixIndex(first);
    const complete = (numeric ? start <= 1 : start === 0) && parts.every(({ suffix }, i) =>
      suffix.length === first.length && /^[0-9]+$/.test(suffix) === numeric && partSuffixIndex(suffix) === start + i);

    if (!complete) {
      console.warn(`modelUpdater: skipping ${name}, its parts are incomplete: ${parts.map(p => p.asset.name).join(', ')}`);
      continue;
    }

    models.push({
      name,
      size: parts.reduce((total, { asset }) => total + asset.size, 0),
      sha256: null, // only the parts have digests
      url: null,
      updatedAt: parts.map(({ asset }) => asset.updated_at || '').sort().pop(),
      parts: parts.map(({ asset }) => ({
        name: asset.name,
        size: asset.size,
        sha256: parseSha256Digest(asset.digest),
        url: asset.browser_download_url,
      })),
    });
  }
  return models;
}

/**
 * Lists the `.gguf` files in the models release (see findModelsRelease()), including models split into parts
 * (see getSplitModels()). A whole `.gguf` takes precedence over parts with the same model name.
 * @param {object} [options]
 * @param {string} [options.releasesUrl] - GitHub API URL listing the releases (default: MODELS_REPO)
 * @return {Promise<{tag: string, name: string, models: Array<{name: string, size: number, sha256: string|null,
 *   url: string|null, updatedAt: string, parts?: Array<{name: string, size: number, sha256: string|null,
 *   url: string}>}>}>} a split model has `parts` instead of a `url` and `sha256`
 */
async function getReleaseModels({ releasesUrl = getReleasesApiUrl() } = {}) {
  const release = findModelsRelease(await getJson(releasesUrl));

  if (!release) {
    throw new Error(`No release with a "v*-llms" title found at ${releasesUrl}`);
  }

  const assets = release.assets || [];
  const wholeModels = assets
    .filter(asset => /\.gguf$/i.test(asset.name))
    .map(asset => ({
      name: asset.name,
      size: asset.size,
      sha256: parseSha256Digest(asset.digest),
      url: asset.browser_download_url,
      updatedAt: asset.updated_at,
    }));
  const wholeNames = new Set(wholeModels.map(model => model.name));
  const models = [
    ...wholeModels,
    ...getSplitModels(assets).filter(model => !wholeNames.has(model.name)),
  ].sort((a, b) => a.name.localeCompare(b.name));

  return {
    tag: release.tag_name, name: release.name, models,
  };
}

/**
 * @param {string} modelsDir
 * @return {object} cached digests: { [fileName]: { size, mtimeMs, sha256 } }
 */
function readDigestCache(modelsDir) {
  try {
    return JSON.parse(fs.readFileSync(path.join(modelsDir, DIGEST_CACHE_FILE), 'utf8')) || {};
  } catch (e) {
    return {};
  }
}

/**
 * @param {string} modelsDir
 * @param {object} cache
 */
function writeDigestCache(modelsDir, cache) {
  try {
    fs.writeFileSync(path.join(modelsDir, DIGEST_CACHE_FILE), JSON.stringify(cache, null, 2));
  } catch (e) {
    console.warn(`modelUpdater: couldn't save the model digests: ${e.message}`);
  }
}

/**
 * Hashes the data in pieces of the given sizes, as well as all of it. Feed it with update(), then call digest().
 * @param {number[]} [partSizes] - sizes of the pieces to hash separately (the parts of a split model)
 * @return {{update: function(Buffer), digest: function(): {sha256: string, partSha256s: string[]}}}
 */
function createPartsHash(partSizes = []) {
  const whole = crypto.createHash('sha256');
  const partSha256s = [];
  let partIndex = 0;
  let partHash = partSizes.length ? crypto.createHash('sha256') : null;
  let partRemaining = partSizes[0];

  return {
    update(chunk) {
      whole.update(chunk);
      let offset = 0;

      while (partHash && offset < chunk.length) {
        const length = Math.min(partRemaining, chunk.length - offset);

        partHash.update(chunk.subarray(offset, offset + length));
        offset += length;
        partRemaining -= length;

        if (partRemaining <= 0) {
          partSha256s.push(partHash.digest('hex'));
          partIndex++;
          partHash = partIndex < partSizes.length ? crypto.createHash('sha256') : null;
          partRemaining = partSizes[partIndex];
        }
      }
    },
    digest() {
      return { sha256: whole.digest('hex'), partSha256s };
    },
  };
}

/**
 * @param {string} filePath
 * @param {number[]} [partSizes] - also hash the file in pieces of these sizes (see createPartsHash())
 * @return {Promise<{sha256: string, partSha256s: string[]}>} hex SHA-256 of the file (and of each piece)
 */
async function hashFileParts(filePath, partSizes) {
  const hash = createPartsHash(partSizes);

  for await (const chunk of fs.createReadStream(filePath)) {
    hash.update(chunk);
  }
  return hash.digest();
}

/**
 * @param {string} filePath
 * @return {Promise<string>} hex SHA-256 of the file
 */
async function hashFile(filePath) {
  return (await hashFileParts(filePath)).sha256;
}

/**
 * @param {Array<{size: number}>} [parts]
 * @return {number[]} the parts' sizes (empty for a model that isn't split)
 */
function getPartSizes(parts) {
  return (parts || []).map(part => part.size);
}

/**
 * Gets the SHA-256 of a model (and of the pieces matching a split model's parts), from the cache if the file
 * hasn't changed since it was hashed.
 * @param {string} modelsDir
 * @param {string} name - file name in modelsDir
 * @param {fs.Stats} stats
 * @param {object} cache - updated in place
 * @param {number[]} [partSizes] - the sizes of the model's parts, if it's split
 * @return {Promise<{sha256: string, partSha256s: string[]}>}
 */
async function getLocalHashes(modelsDir, name, stats, cache, partSizes = []) {
  const cached = cache[name];
  const sameParts = (sizes = []) => sizes.length === partSizes.length && sizes.every((size, i) => size === partSizes[i]);

  if (cached && cached.size === stats.size && cached.mtimeMs === stats.mtimeMs && cached.sha256
    && (!partSizes.length || (sameParts(cached.partSizes) && Array.isArray(cached.partSha256s)))) {
    return { sha256: cached.sha256, partSha256s: partSizes.length ? cached.partSha256s : [] };
  }

  const hashes = await hashFileParts(path.join(modelsDir, name), partSizes);

  cache[name] = {
    size: stats.size, mtimeMs: stats.mtimeMs, sha256: hashes.sha256,
    ...(partSizes.length ? { partSizes, partSha256s: hashes.partSha256s } : {}),
  };
  return hashes;
}

/**
 * @param {object} model - from getReleaseModels()
 * @param {{sha256: string, partSha256s: string[]}} hashes - of the local file
 * @return {boolean} false if a known digest of the model (or of one of its parts) doesn't match
 */
function hashesMatch(model, hashes) {
  if (model.sha256 && hashes.sha256 !== model.sha256) {
    return false;
  }
  return (model.parts || []).every((part, i) => !part.sha256 || hashes.partSha256s[i] === part.sha256);
}

/**
 * @param {object} model
 * @return {boolean} true if the model, or any of its parts, has a SHA-256 to compare with
 */
function hasDigest(model) {
  return !!model.sha256 || (model.parts || []).some(part => !!part.sha256);
}

/**
 * Compares the models in the release (plus EXTRA_MODELS) with the ones in the models folder.
 * @param {object} options
 * @param {string} options.modelsDir
 * @param {string} [options.releasesUrl]
 * @param {Array<object>} [options.extraModels=EXTRA_MODELS] - other models to offer (name, size, sha256, url,
 *   updatedAt)
 * @return {Promise<{release: {tag: string, name: string}, updates: Array<object>, upToDate: Array<object>}>}
 *   `updates` are the release models that are missing (`status: 'missing'`) or different (`status: 'changed'`),
 *   each with `local: { size, modified }` when installed. `upToDate` are the ones that match.
 */
async function checkForModelUpdates({
  modelsDir, releasesUrl, extraModels = EXTRA_MODELS,
}) {
  const release = await getReleaseModels({ releasesUrl });
  const releaseNames = new Set(release.models.map(model => model.name));
  const models = [
    ...release.models,
    ...extraModels.filter(model => !releaseNames.has(model.name)),
  ];
  const cache = readDigestCache(modelsDir);
  const updates = [];
  const upToDate = [];

  for (const model of models) {
    let stats = null;

    try {
      stats = fs.statSync(path.join(modelsDir, model.name));
    } catch (e) {
      // not installed
    }

    if (!stats || !stats.isFile()) {
      updates.push({
        ...model, status: 'missing', local: null,
      });
      continue;
    }

    const local = { size: stats.size, modified: stats.mtime.toISOString() };
    let same = stats.size === model.size;

    if (same && hasDigest(model)) {
      // hash one large file at a time
      // eslint-disable-next-line no-await-in-loop
      const hashes = await getLocalHashes(modelsDir, model.name, stats, cache, getPartSizes(model.parts));
      same = hashesMatch(model, hashes);
    }

    (same ? upToDate : updates).push({
      ...model, status: same ? 'current' : 'changed', local,
    });
  }

  writeDigestCache(modelsDir, cache);
  return {
    release: { tag: release.tag, name: release.name }, updates, upToDate,
  };
}

/**
 * @return {{cancelled: boolean, cancel: function, onCancel: function}} lets a caller cancel downloads
 */
function createCancelToken() {
  const listeners = new Set();
  const token = {
    cancelled: false,
    cancel() {
      token.cancelled = true;
      listeners.forEach(listener => listener());
      listeners.clear();
    },
    onCancel(listener) {
      if (token.cancelled) {
        listener();
      } else {
        listeners.add(listener);
      }
    },
  };
  return token;
}

/**
 * Downloads a URL and appends it to an open write stream (which is left open).
 * @param {string} url
 * @param {string} label - what's being downloaded, for errors
 * @param {fs.WriteStream} out
 * @param {object} signal - from createCancelToken()
 * @param {function} onChunk - called with each chunk received
 * @return {Promise<void>} resolves once the response has been fully written to `out`
 */
async function appendUrl(url, label, out, signal, onChunk) {
  const res = await openUrl(url, { signal });

  await new Promise((resolve, reject) => {
    signal.onCancel(() => {
      res.destroy();
      reject(new Error('cancelled'));
    });
    res.on('error', reject);
    res.on('aborted', () => reject(new Error(`Download of ${label} was interrupted`)));
    out.on('error', reject);
    res.on('data', (chunk) => {
      onChunk(chunk);

      if (!out.write(chunk)) {
        res.pause();
        out.once('drain', () => res.resume());
      }
    });
    res.on('end', resolve);
  });
}

/**
 * Downloads one model to `<name>.download`, checking its size and SHA-256 against the release. A split model's
 * parts are downloaded in order into the one file, and each is checked as it finishes.
 * @param {object} model - from getReleaseModels()
 * @param {string} tempPath
 * @param {object} signal - from createCancelToken()
 * @param {function} onBytes - called with the bytes received so far
 * @return {Promise<{sha256: string, partSha256s: string[]}>} the downloaded file's SHA-256 (and its parts')
 */
async function downloadToTemp(model, tempPath, signal, onBytes) {
  const parts = model.parts && model.parts.length ? model.parts : null;
  const sources = parts || [{
    name: model.name, size: model.size, sha256: model.sha256, url: model.url,
  }];
  const hash = createPartsHash(getPartSizes(parts));
  const out = fs.createWriteStream(tempPath);
  const total = { received: 0 };

  try {
    for (const source of sources) {
      const partHash = crypto.createHash('sha256');
      let partReceived = 0;

      // eslint-disable-next-line no-await-in-loop
      await appendUrl(source.url, source.name, out, signal, (chunk) => {
        hash.update(chunk);
        partHash.update(chunk);
        partReceived += chunk.length;
        total.received += chunk.length;
        onBytes(total.received);
      });

      if (parts) {
        if (partReceived !== source.size) {
          throw new Error(`Download of ${source.name} is incomplete (${partReceived} of ${source.size} bytes)`);
        }

        if (source.sha256 && partHash.digest('hex') !== source.sha256) {
          throw new Error(`Download of ${source.name} is corrupt (SHA-256 doesn't match the release)`);
        }
      }
    }

    await new Promise((resolve, reject) => {
      out.on('error', reject);
      out.end(resolve);
    });
  } finally {
    out.destroy();
  }

  if (total.received !== model.size) {
    throw new Error(`Download of ${model.name} is incomplete (${total.received} of ${model.size} bytes)`);
  }

  const hashes = hash.digest();

  if (model.sha256 && hashes.sha256 !== model.sha256) {
    throw new Error(`Download of ${model.name} is corrupt (SHA-256 doesn't match the release)`);
  }
  return hashes;
}

/**
 * Downloads models from the release into the models folder, one at a time.
 * @param {Array<object>} models - from checkForModelUpdates() (needs name, size, and sha256 and url or parts)
 * @param {object} options
 * @param {string} options.modelsDir
 * @param {object} [options.signal] - from createCancelToken()
 * @param {function} [options.onProgress] - called with { name, index, count, received, total }
 * @param {function} [options.beforeReplace] - awaited before a model already in the folder is replaced (e.g.
 *   to stop llama-server so the file isn't in use)
 * @return {Promise<{downloaded: string[], errors: Array<{name: string, message: string}>, cancelled: boolean}>}
 */
async function downloadModels(models, {
  modelsDir, signal = createCancelToken(), onProgress = () => {}, beforeReplace,
}) {
  fs.mkdirSync(modelsDir, { recursive: true });
  const cache = readDigestCache(modelsDir);
  const downloaded = [];
  const errors = [];

  for (let index = 0; index < models.length && !signal.cancelled; index++) {
    const model = models[index];
    const name = path.basename(model.name); // never write outside modelsDir
    const finalPath = path.join(modelsDir, name);
    const tempPath = finalPath + DOWNLOAD_SUFFIX;
    let lastProgress = 0;

    const report = (received, force = false) => {
      const now = Date.now();

      if (force || now - lastProgress >= PROGRESS_INTERVAL_MS) {
        lastProgress = now;
        onProgress({
          name, index, count: models.length, received, total: model.size,
        });
      }
    };

    try {
      report(0, true);
      // download one model at a time
      // eslint-disable-next-line no-await-in-loop
      const hashes = await downloadToTemp(model, tempPath, signal, report);
      report(model.size, true);

      if (fs.existsSync(finalPath) && beforeReplace) {
        await beforeReplace(name); // eslint-disable-line no-await-in-loop
      }
      fs.renameSync(tempPath, finalPath);

      const stats = fs.statSync(finalPath);

      const partSizes = getPartSizes(model.parts);

      cache[name] = {
        size: stats.size, mtimeMs: stats.mtimeMs, sha256: hashes.sha256,
        ...(partSizes.length ? { partSizes, partSha256s: hashes.partSha256s } : {}),
      };
      writeDigestCache(modelsDir, cache);
      downloaded.push(name);
    } catch (e) {
      try {
        fs.rmSync(tempPath, { force: true });
      } catch (rmError) {
        console.warn(`modelUpdater: couldn't remove ${tempPath}: ${rmError.message}`);
      }

      if (!signal.cancelled) {
        console.error(`modelUpdater: failed to download ${name}:`, e);
        errors.push({ name, message: e.message });
      }
    }
  }

  return {
    downloaded, errors, cancelled: signal.cancelled,
  };
}

module.exports = {
  MODELS_REPO,
  EXTRA_MODELS,
  findModelsRelease,
  getReleasesApiUrl,
  getReleaseModels,
  getSplitModels,
  checkForModelUpdates,
  createCancelToken,
  downloadModels,
  hashFile,
  parseSha256Digest,
};
