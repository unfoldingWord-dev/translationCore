#!/usr/bin/env python3
"""Check lexicon translations against their English sources (see README.md in this folder).

Reports, per lexicon:
- entries missing from the output, and extra ones
- structural problems (same checks as the translator: HTML tags, Strong's numbers, ×, length ratio, fields)
- entries that look untranslated (identical to English, or mostly English words)
- labels Meaning/Usage/Source not converted to the target language
- ar/fa/ru: words mixing Latin and the target script, Latin words not in the English, (fa) Arabic ي/ك
Writes the flagged ids to <work>/verify_report[-<lang>].json. Usage: verify.py [--lang es-419|ar|fa|id|ru] [--partial]
"""
import json, os, re, sys
from translate_lexicon import load_entry, validate

TC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
# English sources (src/), translations (out/ for es-419, out-<lang>/ otherwise), backups and reports;
# gitignored. Override with the LEXICON_WORK environment variable.
WORK = os.environ.get('LEXICON_WORK') or os.path.join(TC, 'temp', 'es-419_lexicons')
LEXICONS = {'ugl': 'src/ugl/content', 'uhl': 'src/uhl/content'}
EN_WORDS = set('the of and to in is that for it with as was on be by this which or from an are his he they not who'.split())
ID_WORDS = set('yang dan di dari ke untuk dengan ini itu atau adalah dalam tidak oleh pada sebagai juga seorang suatu akan'.split())
ES_WORDS = set('el la de y que en los las un una por con para del al se su lo como es no o más sus le'.split())
LABELS = {
    'es-419': ('<i>Significado:</i>', '<i>Uso:</i>', '<i>Origen:</i>'),
    'ar': ('<i>المعنى:</i>', '<i>الاستعمال:</i>', '<i>الأصل:</i>'),
    'ru': ('<i>Значение:</i>', '<i>Употребление:</i>', '<i>Происхождение:</i>'),
    'fa': ('<i>معنی:</i>', '<i>کاربرد:</i>', '<i>منشأ:</i>'),
    'id': ('<i>Arti:</i>', '<i>Penggunaan:</i>', '<i>Asal:</i>'),
    'kn': ('<i>ಅರ್ಥ:</i>', '<i>ಬಳಕೆ:</i>', '<i>ಮೂಲ:</i>'),
}
EN_LABELS = ('<i>Meaning:</i>', '<i>Usage:</i>', '<i>Source:</i>')
SCRIPT = {'ar': r'[\u0600-\u06FF]', 'fa': r'[\u0600-\u06FF]', 'ru': r'[\u0400-\u04FF]', 'kn': r'[\u0C80-\u0CFF]'}


def mixed_words(text, lang):
    """words that mix Latin letters with the target script, e.g. "إمmanuel" (non-Latin-script languages)"""
    s = SCRIPT[lang]
    text = re.sub(r'<[^>]+>', ' ', text)
    L = 'A-Za-z\u00C0-\u024F'  # Latin, including accented letters ("ابیمélec")
    return re.findall(rf'\S*(?:{s}[{L}]|[{L}]{s})\S*', text)


def new_latin_words(text, src_text):
    """Latin words (2+ letters) in the output that are not in the English source, e.g. a garbled "jada" (non-Latin-script languages)"""
    src = src_text.lower()
    text = re.sub(r'<[^>]+>', ' ', text)
    return [w for w in re.findall(r'[A-Za-z]{2,}', text) if not re.fullmatch(r'[HG]\d+', w) and w.lower() not in src]


def latin_words(text):
    """all Latin words (2+ letters); English words copied from the source show up here (non-Latin-script languages)"""
    return [w for w in re.findall(r'[A-Za-z]{2,}', re.sub(r'<[^>]+>', ' ', text)) if not re.fullmatch(r'[HG]\d+', w)]


def out_root(lang):
    return os.path.join(WORK, 'out' if lang == 'es-419' else f'out-{lang}')


def latin_ratio(text, lang):
    """share of letters that are Latin rather than the target script (ar/ru only)"""
    text = re.sub(r'<[^>]+>|"[HG]\d+"', ' ', text)
    latin, target = len(re.findall(r'[A-Za-z]', text)), len(re.findall(SCRIPT[lang], text))
    return latin / max(1, latin + target)


def words(text):
    return re.findall(r'[a-záéíóúñü]+', re.sub(r'<[^>]+>', ' ', text.lower()))


def check(lex, lang, partial):
    src_dir, out_dir = os.path.join(WORK, LEXICONS[lex]), os.path.join(out_root(lang), lex, 'content')
    src_ids = {f[:-5] for f in os.listdir(src_dir) if f.endswith('.json')}
    out_ids = {f[:-5] for f in os.listdir(out_dir) if f.endswith('.json')} if os.path.isdir(out_dir) else set()
    report = {'source': len(src_ids), 'translated': len(out_ids),
              'missing': [] if partial else sorted(src_ids - out_ids, key=int),
              'extra': sorted(out_ids - src_ids), 'structure': {}, 'same_as_english': [], 'mostly_english': [],
              'labels': [], 'mixed_script': {}, 'new_latin': {}, 'latin': {}, 'arabic_letters': []}
    for i in sorted(out_ids & src_ids, key=int):
        src = load_entry(os.path.join(src_dir, i + '.json'))  # brief_modern replaces brief, as when translating
        out = json.load(open(os.path.join(out_dir, i + '.json')))
        probs = validate(src, out)
        if set(out) != set(src):
            probs.append(f'fields {sorted(out)}')
        if probs:
            report['structure'][i] = probs
        if out.get('long') == src.get('long') and len(src.get('long', '')) > 15:
            report['same_as_english'].append(i)
        text = out.get('long', '') + ' ' + out.get('brief', '')
        if lang in ('es-419', 'id'):  # Latin-script languages: compare common English and target-language words
            w = words(text)
            en, es = sum(x in EN_WORDS for x in w), sum(x in (ES_WORDS if lang == 'es-419' else ID_WORDS) for x in w)
            english = en >= 3 and en > es
        else:
            english = latin_ratio(text, lang) > 0.3
            src_text = src.get('long', '') + ' ' + src.get('brief', '')
            for key, found in (('mixed_script', mixed_words(text, lang)), ('new_latin', new_latin_words(text, src_text)),
                               ('latin', latin_words(text))):
                if found:
                    report[key][i] = found
            if lang == 'fa' and re.search('[يك]', text):
                report['arabic_letters'].append(i)
        if english:
            report['mostly_english'].append(i)
        for en_label, label in zip(EN_LABELS, LABELS[lang]):
            if en_label in src.get('long', '') and label not in out.get('long', ''):
                report['labels'].append(i)
                break
    return report


def main():
    partial = '--partial' in sys.argv
    lang = sys.argv[sys.argv.index('--lang') + 1] if '--lang' in sys.argv else 'es-419'
    full = {lex: check(lex, lang, partial) for lex in LEXICONS}
    for lex, r in full.items():
        print(f"{lang} {lex}: {r['translated']}/{r['source']} translated; missing {len(r['missing'])}, extra {len(r['extra'])}, "
              f"structure {len(r['structure'])}, same-as-English {len(r['same_as_english'])}, "
              f"mostly-English {len(r['mostly_english'])}, labels {len(r['labels'])}"
              + ('' if lang in ('es-419', 'id') else f", mixed-script {len(r['mixed_script'])}, new-Latin {len(r['new_latin'])}, "
                 f"any-Latin {len(r['latin'])}" + (f", Arabic ي/ك {len(r['arabic_letters'])}" if lang == 'fa' else '')))
    json.dump(full, open(os.path.join(WORK, 'verify_report.json' if lang == 'es-419' else f'verify_report-{lang}.json'), 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
