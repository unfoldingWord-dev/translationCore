#!/usr/bin/env python3
"""Package a translated lexicon for translationCore and DCS (see README.md in this folder).

Usage: package_lexicon.py --lang ar [--version v0.1]
- tcResources/<lang>/lexicons/{ugl,uhl}/<version>_Door43-Catalog/contents.zip: compact JSON, a stored
  `content/` folder entry (mode 40755) first, then content/<n>.json (mode 100644) in numeric order.
  Hebrew also gets the English index.json beside the zip (id -> Hebrew word, the same in every language).
- translationCore/temp/<lang>_<lex>/<lex>/v0/content/<n>.json: the same entries as 2-space-indented JSON for
  the DCS repo (plus uhl/v0/index.json). manifest.yaml, README.md and .gitignore are written separately.
"""
import argparse, json, os, shutil, time, zipfile

TC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
# English sources (src/), translations (out/ for es-419, out-<lang>/ otherwise), backups and reports;
# gitignored. Override with the LEXICON_WORK environment variable.
WORK = os.environ.get('LEXICON_WORK') or os.path.join(TC, 'temp', 'es-419_lexicons')


def entries(lang, lex):
    d = os.path.join(WORK, 'out' if lang == 'es-419' else f'out-{lang}', lex, 'content')
    ids = sorted((f[:-5] for f in os.listdir(d) if f.endswith('.json')), key=int)
    return [(i, json.load(open(os.path.join(d, f'{i}.json')))) for i in ids]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lang', required=True)
    ap.add_argument('--version', default='v0.1')
    args = ap.parse_args()
    for lex in ['ugl', 'uhl']:
        items = entries(args.lang, lex)
        src_n = len(os.listdir(os.path.join(WORK, 'src', lex, 'content')))
        assert len(items) == src_n, f'{lex}: {len(items)} entries, English has {src_n}'
        for i, e in items:
            assert set(e) == {'brief', 'long'}, (lex, i, list(e))
        out_dir = os.path.join(TC, 'tcResources', args.lang, 'lexicons', lex, f'{args.version}_Door43-Catalog')
        os.makedirs(out_dir, exist_ok=True)
        zpath = os.path.join(out_dir, 'contents.zip')
        now = time.localtime()[:6]
        with zipfile.ZipFile(zpath, 'w') as z:
            folder = zipfile.ZipInfo('content/', date_time=(1980, 1, 1, 0, 0, 0))
            folder.external_attr = (0o40755 << 16) | 0x10
            folder.create_system = 3
            z.writestr(folder, b'', compress_type=zipfile.ZIP_STORED)
            for i, e in items:
                info = zipfile.ZipInfo(f'content/{i}.json', date_time=now)
                info.external_attr = 0o100644 << 16
                info.create_system = 3
                data = json.dumps({'brief': e['brief'], 'long': e['long']}, ensure_ascii=False, separators=(',', ':'))
                z.writestr(info, data.encode('utf-8'), compress_type=zipfile.ZIP_DEFLATED)
        repo_content = os.path.join(TC, 'temp', f'{args.lang}_{lex}', lex, 'v0', 'content')
        if os.path.isdir(repo_content):
            shutil.rmtree(repo_content)
        os.makedirs(repo_content)
        for i, e in items:
            with open(os.path.join(repo_content, f'{i}.json'), 'w', encoding='utf-8') as f:
                json.dump({'brief': e['brief'], 'long': e['long']}, f, ensure_ascii=False, indent=2)
                f.write('\n')
        if lex == 'uhl':
            en_index = os.path.join(TC, 'tcResources', 'en', 'lexicons', 'uhl', 'v0.1_Door43-Catalog', 'index.json')
            shutil.copy(en_index, os.path.join(out_dir, 'index.json'))
            shutil.copy(en_index, os.path.join(repo_content, '..', 'index.json'))
        print(f'{args.lang} {lex}: {len(items)} entries -> {zpath} ({os.path.getsize(zpath):,} bytes), {repo_content}')


if __name__ == '__main__':
    main()
