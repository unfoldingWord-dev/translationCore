#!/usr/bin/env python3
"""Translate tC English lexicon entries (ugl/uhl) into a gateway language (es-419, ar, fa, id, ru) via LM Studio.

See README.md in this folder. Usually run through run_lexicon.sh <lang>.

Resumable: each translated entry is written to <out>/<lex>/content/<id>.json; existing files are skipped.
Usage: translate_lexicon.py --src SRC_CONTENT_DIR --out OUT_CONTENT_DIR [--ids 1,2,3] [--limit N]
                            [--batch 15] [--think] [--workers 1] [--model qwen/qwen3.8-27b]
"""
import argparse, json, os, re, sys, time, threading, unicodedata, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = 'http://localhost:1234/v1/chat/completions'

SYSTEM_PROMPT = """You translate entries of a Biblical Greek / Biblical Hebrew lexicon from English into Latin American Spanish (es-419) for Bible translators.

Input: a JSON object mapping entry ids to {"brief": ..., "long": ...}.
Output: ONLY a JSON object with exactly the same ids, each {"brief": ..., "long": ...} translated into Spanish. No commentary, no code fences.

Rules:
- Translate faithfully and completely; keep the same meaning, order and level of detail. Do not add, drop or explain anything.
- Keep all HTML tags exactly as they are (<i>, </i>, <br/>), in the same places.
- Translate these section labels exactly: "Meaning:" -> "Significado:", "Usage:" -> "Uso:", "Source:" -> "Origen:".
- Keep Strong's numbers unchanged (e.g. "H433", "G2316") including their quotation marks.
- Keep Greek and Hebrew words, transliterations, the symbol ×, and punctuation such as parentheses, semicolons and hyphens.
- Proper names: use the usual Spanish Bible spelling (e.g. Jerusalem -> Jerusalén, Moses -> Moisés, Joppa -> Jope).
- "Usage:" lists how the King James Version (1611 English) renders the word, separated by commas. Read each item in its archaic KJV sense, not its modern sense (e.g. "discomfit" = derrotar, "base" = vil/humilde, "report" = fama, "wise" in "in any wise" = manera, "let" = impedir, "quick" = vivo, "meat" = alimento, "conversation" = conducta), and translate it into the natural Spanish Bible equivalent, keeping the list structure, parentheses and ×. Hyphenated fragments like "(-ly)", "(-ous)" are word endings: give the matching Spanish ending.
- Greek grammar labels are abbreviations, not words to translate: "lit." -> "lit.", "met." -> "met.", "pass:" -> "pas.:", "mid:" -> "med.:", "trans:" -> "tr.:", "intrans:" -> "intr.:", "plur:" -> "pl.:", "subst." -> "sust.", "acc." -> "ac.", "gen." -> "gen.", "dat." -> "dat.", "adv." -> "adv.", "aor." -> "aor.", "neut." -> "neut.", "fut." -> "fut.". Keep their punctuation (":" or ".").
- Keep verb glosses in the first person singular like the English ("I loose" -> "desato", "I am led astray" -> "soy desviado", "I put to death" -> "doy muerte"); never change them to the infinitive.
- Common terms: "a primitive root" -> "una raíz primitiva", "from" -> "de", "compare" -> "compárese", "by implication" -> "por implicación", "figuratively" -> "figuradamente", "literally" -> "literalmente", "properly" -> "propiamente".
- Inside JSON strings escape double quotes as \\" ."""

OTHER_PROMPT = """You translate entries of a Biblical Greek / Biblical Hebrew lexicon from English into {name} for Bible translators.

Input: a JSON object mapping entry ids to {{"brief": ..., "long": ...}}.
Output: ONLY a JSON object with exactly the same ids, each {{"brief": ..., "long": ...}} translated into {short}. No commentary, no code fences.

Rules:
- Translate faithfully and completely; keep the same meaning, order and level of detail. Do not add, drop or explain anything.
- Write all of the text in {short}; do not leave English words or abbreviations (such as "plur", "i.e.", "e.g.") untranslated.
- Keep all HTML tags exactly as they are (<i>, </i>, <br/>), in the same places.
- Translate these section labels exactly: "Meaning:" -> "{meaning}", "Usage:" -> "{usage}", "Source:" -> "{source}".
- Keep Strong's numbers unchanged (e.g. "H433", "G2316") including their quotation marks.
- Keep Greek and Hebrew words, transliterations, the symbol ×, and punctuation such as parentheses, semicolons and hyphens.
- Proper names: use the usual spelling of the {bible} (e.g. {names}).
- "Usage:" lists how the King James Version (1611 English) renders the word, separated by commas. Read each item in its archaic KJV sense, not its modern sense (e.g. {kjv}), and translate it into the natural {short} Bible equivalent, keeping the list structure, parentheses and ×. Hyphenated fragments like "(-ly)", "(-ous)" are word endings: give the matching {short} form.
- Greek grammar labels are abbreviations, not words to translate: {grammar}. Keep their punctuation (":" or ".").
- Keep verb glosses in the first person singular like the English ({first_person}); never change them to the infinitive.
- Common terms: {terms}.
- Inside JSON strings escape double quotes as \\" ."""

LANGS = {
    'ar': dict(name='Modern Standard Arabic (ar)', short='Arabic', meaning='المعنى:', usage='الاستعمال:', source='الأصل:',
               bible='Arabic Bible (Smith & Van Dyke)',
               names='Jerusalem -> أورشليم, Moses -> موسى, Joppa -> يافا',
               kjv='"discomfit" = هزم, "base" = دنيء/وضيع, "report" = صيت, "wise" in "in any wise" = طريقة, "let" = منع, '
                   '"quick" = حي, "meat" = طعام, "conversation" = سيرة',
               grammar='"lit." -> "حرفيًا", "met." -> "مجازيًا", "pass:" -> "مجهول:", "mid:" -> "وسطى:", "trans:" -> "متعدٍّ:", '
                       '"intrans:" -> "لازم:", "plur:" -> "جمع:", "subst." -> "اسم", "acc." -> "نصب", "gen." -> "جر", "dat." -> "قابل", '
                       '"adv." -> "ظرف", "aor." -> "أوريست", "neut." -> "محايد", "fut." -> "مستقبل"',
               first_person='"I loose" -> "أَحُلُّ", "I am led astray" -> "أُضَلُّ", "I put to death" -> "أُميتُ"',
               terms='"a primitive root" -> "جذر أصلي", "from" -> "من", "compare" -> "قارن", "by implication" -> "ضمنًا", '
                     '"figuratively" -> "مجازيًا", "literally" -> "حرفيًا", "properly" -> "بالمعنى الدقيق"'),
    'fa': dict(name='Persian / Farsi (fa)', short='Persian', meaning='معنی:', usage='کاربرد:', source='منشأ:',
               bible='Persian Bible (Old Persian Version, ترجمه قدیم)',
               names='Jerusalem -> اورشلیم, Moses -> موسی, Joppa -> یافا, Isaiah -> اشعیا, Judea -> یهودیه',
               kjv='"discomfit" = شکست دادن, "base" = پست/فرومایه, "report" = آوازه, "wise" in "in any wise" = وجه, '
                   '"let" = مانع شدن, "quick" = زنده, "meat" = خوراک, "conversation" = رفتار',
               grammar='"lit." -> "تحت‌اللفظی", "met." -> "مجازی", "pass:" -> "مجهول:", "mid:" -> "میانه:", "trans:" -> "متعدی:", '
                       '"intrans:" -> "لازم:", "plur:" -> "جمع:", "subst." -> "اسم", "acc." -> "مفعولی", "gen." -> "اضافی", '
                       '"dat." -> "متممی", "adv." -> "قید", "aor." -> "آئوریست", "neut." -> "خنثی", "fut." -> "آینده". '
                       '"pass:" always means the passive voice, never the verb "to pass" (so never "می‌گذرم:")',
               first_person='"I loose" -> "می‌گشایم", "I am led astray" -> "گمراه می‌شوم", "I put to death" -> "می‌کُشم", '
                            '"I give in marriage" -> "به ازدواج می‌دهم", "I am cheerful" -> "شادمانم", "I make clear" -> "آشکار می‌کنم". '
                            'In natural Persian word order the verb comes last; do not start with "من"; never use the infinitive (e.g. "آوردن")',
               terms='"a primitive root" -> "ریشه‌ای اصلی" (without "یک"), "from" -> "از", "compare" -> "مقایسه کنید", "by implication" -> "به طور ضمنی", '
                     '"figuratively" -> "به طور مجازی", "literally" -> "به طور تحت‌اللفظی", "properly" -> "در اصل". '
                     'Use the Persian letters ی and ک (never the Arabic ي and ك) and the zero-width non-joiner in forms like "می‌". '
                     'Translate Bible book names in references (e.g. "1 Chronicles 6:62" -> "اول تواریخ 6:62", "2 Samuel" -> "دوم سموئیل", '
                     '"Joshua" -> "یوشع")'),
    'id': dict(name='Indonesian (id)', short='Indonesian', meaning='Arti:', usage='Penggunaan:', source='Asal:',
               bible='Indonesian Bible (Terjemahan Baru, LAI)',
               names='Jerusalem -> Yerusalem, Moses -> Musa, Joppa -> Yope, Isaiah -> Yesaya, Judea -> Yudea, Emmanuel -> Imanuel',
               kjv='"discomfit" = mengalahkan, "base" = hina/rendah, "report" = kabar, "wise" in "in any wise" = cara, '
                   '"let" = menghalangi, "quick" = hidup, "meat" = makanan, "conversation" = tingkah laku',
               grammar='"lit." -> "harf.", "met." -> "kias.", "pass:" -> "pasif:", "mid:" -> "medial:", "trans:" -> "trans.:", '
                       '"intrans:" -> "intrans.:", "plur:" -> "jmk.:", "subst." -> "kb.", "acc." -> "akus.", "gen." -> "gen.", '
                       '"dat." -> "dat.", "adv." -> "kk.", "aor." -> "aor.", "neut." -> "netr.", "fut." -> "fut.". '
                       '"pass:" always means the passive voice, never the verb "to pass"',
               first_person='Indonesian verbs have no person, so use the plain active verb without "aku": "I loose" -> "melepaskan", '
                            '"I put to death" -> "membunuh"; for "I am ..." use the passive: "I am led astray" -> "disesatkan"',
               terms='"a primitive root" -> "akar kata dasar", "from" -> "dari", "compare" -> "bandingkan", "by implication" -> "secara tersirat", '
                     '"figuratively" -> "secara kiasan", "literally" -> "secara harfiah", "properly" -> "sebenarnya". '
                     'Translate Bible book names in references (e.g. "1 Chronicles 6:62" -> "1 Tawarikh 6:62", "2 Samuel" -> "2 Samuel", '
                     '"Joshua" -> "Yosua")'),
    'kn': dict(name='Kannada (kn)', short='Kannada', meaning='ಅರ್ಥ:', usage='ಬಳಕೆ:', source='ಮೂಲ:',
               bible='Kannada Bible (BSI)',
               names='Jerusalem -> ಯೆರೂಸಲೇಮ್, Moses -> ಮೋಶೆ, Joppa -> ಯೊಪ್ಪ',
               kjv='"discomfit" = ಸೋಲಿಸು, "base" = ನೀಚ/ದೀನ, "report" = ಕೀರ್ತಿ, "wise" in "in any wise" = ರೀತಿ, '
                   '"let" = ಅಡ್ಡಿಮಾಡು, "quick" = ಜೀವವುಳ್ಳ, "meat" = ಆಹಾರ, "conversation" = ನಡತೆ',
               grammar='"lit." -> "ಅಕ್ಷರಶಃ", "met." -> "ರೂಪಕ", "pass:" -> "ಕರ್ಮಣಿ:", "mid:" -> "ಮಧ್ಯಮ:", "trans:" -> "ಸಕರ್ಮಕ:", '
                       '"intrans:" -> "ಅಕರ್ಮಕ:", "plur:" -> "ಬಹುವಚನ:", "subst." -> "ನಾಮಪದ", "acc." -> "ದ್ವಿತೀಯಾ", "gen." -> "ಷಷ್ಠೀ", '
                       '"dat." -> "ಚತುರ್ಥೀ", "adv." -> "ಕ್ರಿಯಾವಿಶೇಷಣ", "aor." -> "ಅಯೋರಿಸ್ಟ್", "neut." -> "ನಪುಂಸಕ", "fut." -> "ಭವಿಷ್ಯತ್"',
               first_person='"I loose" -> "ಬಿಚ್ಚುತ್ತೇನೆ", "I am led astray" -> "ದಾರಿತಪ್ಪಿಸಲ್ಪಡುತ್ತೇನೆ", "I put to death" -> "ಕೊಲ್ಲುತ್ತೇನೆ"',
               terms='"a primitive root" -> "ಮೂಲ ಧಾತು", "from" -> "ಇದರಿಂದ", "compare" -> "ಹೋಲಿಸಿ", "by implication" -> "ಸೂಚ್ಯವಾಗಿ", '
                     '"figuratively" -> "ಸಾಂಕೇತಿಕವಾಗಿ", "literally" -> "ಅಕ್ಷರಶಃ", "properly" -> "ಮೂಲತಃ"',
               extra='- Kannada verbs: for an English gloss starting with "I" write only the Kannada verb with the first person '
                     'singular ending (-ತ್ತೇನೆ, -ಉತ್ತೇನೆ); do not add a separate word for "I" (never ನಾನು, ನನ್ನ or ನಿನ್ನದು). '
                     'Example: "I hate, love less" -> "ದ್ವೇಷಿಸುತ್ತೇನೆ, ಕಡಿಮೆ ಪ್ರೀತಿಸುತ್ತೇನೆ".\n'
                     '- Keep every English synonym as a separate, different Kannada word where Kannada has one '
                     '(e.g. "I have, hold, possess" -> "ಹೊಂದಿದ್ದೇನೆ, ಹಿಡಿದಿದ್ದೇನೆ, ಸ್ವಾಧೀನಪಡಿಸಿಕೊಂಡಿದ್ದೇನೆ"); never repeat the same word.\n'
                     '- "from \\"H24\\"" -> "\\"H24\\" ಇದರಿಂದ"; "a primitive root" -> "ಮೂಲ ಧಾತು". Do not transliterate English words '
                     '(e.g. "hook" -> "ಕೊಕ್ಕೆ", not ಹುಕ್).'),
    'ru': dict(name='Russian (ru)', short='Russian', meaning='Значение:', usage='Употребление:', source='Происхождение:',
               bible='Russian Synodal Bible',
               names='Jerusalem -> Иерусалим, Moses -> Моисей, Joppa -> Иоппия',
               kjv='"discomfit" = разбить, "base" = низкий/презренный, "report" = слава, "wise" in "in any wise" = образ, '
                   '"let" = препятствовать, "quick" = живой, "meat" = пища, "conversation" = поведение',
               grammar='"lit." -> "букв.", "met." -> "перен.", "pass:" -> "страд.:", "mid:" -> "сред.:", "trans:" -> "перех.:", '
                       '"intrans:" -> "неперех.:", "plur:" -> "мн.:", "subst." -> "сущ.", "acc." -> "вин.", "gen." -> "род.", "dat." -> "дат.", '
                       '"adv." -> "нареч.", "aor." -> "аор.", "neut." -> "ср. р.", "fut." -> "буд."',
               first_person='"I loose" -> "развязываю", "I am led astray" -> "ввожусь в заблуждение", "I put to death" -> "умерщвляю"',
               terms='"a primitive root" -> "первичный корень", "from" -> "от", "compare" -> "ср.", "by implication" -> "косвенно", '
                     '"figuratively" -> "образно", "literally" -> "буквально", "properly" -> "собственно"'),
}


def system_prompt(lang):
    if lang == 'es-419':
        return SYSTEM_PROMPT
    # 'extra': language-only rules added after the shared ones (kn)
    return OTHER_PROMPT.format(**LANGS[lang]) + ('\n' + LANGS[lang]['extra'] if LANGS[lang].get('extra') else '')


def post(payload, timeout=1800):
    req = urllib.request.Request(BASE, data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def extract_json(text):
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.S).strip()
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
    start, end = text.find('{'), text.rfind('}')
    return json.loads(text[start:end + 1])


def validate(src, out):
    """return list of problems for one entry"""
    probs = []
    for k in ('brief', 'long'):
        if k in src and not isinstance(out.get(k), str):
            return [f'missing {k}']
    for k in src:
        s, o = src[k], out[k]
        for tag in ('<i>', '</i>', '<br/>'):
            if s.count(tag) != o.count(tag):
                probs.append(f'{k}: tag {tag} {s.count(tag)}!={o.count(tag)}')
        if sorted(re.findall(r'[HG]\d+', s)) != sorted(re.findall(r'[HG]\d+', o)):
            probs.append(f'{k}: strongs mismatch')
        if s.count('×') != o.count('×'):
            probs.append(f'{k}: × count')
        orig = r'[\u0590-\u05FF\uFB1D-\uFB4F\u0370-\u03FF\u1F00-\u1FFF]+'  # Hebrew and Greek words must come back unchanged
        if sorted(re.findall(orig, unicodedata.normalize('NFC', s))) != sorted(re.findall(orig, unicodedata.normalize('NFC', o))):
            probs.append(f'{k}: Hebrew/Greek words changed')
        if len(s) > 20 and not (0.6 < len(o) / len(s) < 2.2):
            probs.append(f'{k}: length ratio {len(o) / len(s):.2f}')
    return probs


def translate_batch(model, batch, think, max_tokens, lang='es-419'):
    user = json.dumps(batch, ensure_ascii=False)
    payload = {
        'model': model,
        'messages': [{'role': 'system', 'content': system_prompt(lang)}, {'role': 'user', 'content': user}],
        'temperature': 0.2,
        'max_tokens': max_tokens,
        'stream': False,
    }
    if not think:
        payload['reasoning_effort'] = 'none'  # LM Studio: disables Qwen thinking (/no_think is ignored)
    t = time.time()
    resp = post(payload)
    msg = resp['choices'][0]['message']
    out = extract_json(msg.get('content') or '')
    return out, time.time() - t, resp.get('usage', {}), msg.get('reasoning_content') or ''


lock = threading.Lock()


def load_entry(path):
    """read an English entry; brief_modern (plain modern English) replaces the KJV-style brief when present"""
    entry = json.load(open(path))
    if 'brief_modern' in entry:
        entry['brief'] = entry.pop('brief_modern')
    return entry


def server_unavailable(e):
    """True when LM Studio is down or the model isn't loaded (HTTP 400/404), as opposed to a bad reply"""
    return isinstance(e, urllib.error.HTTPError) and e.code in (400, 404) or \
        isinstance(e, (urllib.error.URLError, ConnectionError)) and not isinstance(e, urllib.error.HTTPError)


def wait_for_model(model, max_wait=2 * 3600):
    """poll until the model answers; exit the whole run if it doesn't come back within max_wait"""
    t = time.time()
    while time.time() - t < max_wait:
        time.sleep(60)
        try:
            post({'model': model, 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 1,
                  'reasoning_effort': 'none'}, timeout=600)
            return
        except Exception:  # noqa
            pass
    print(f'model {model} unavailable for {max_wait // 60} min; stopping', flush=True)
    os._exit(2)


def process(args, ids, src_dir, out_dir, log):
    batch = {i: load_entry(os.path.join(src_dir, f'{i}.json')) for i in ids}
    attempt = 0
    while attempt < 3:
        try:
            out, secs, usage, reasoning = translate_batch(args.model, batch, args.think, args.max_tokens, args.lang)
        except Exception as e:  # noqa
            with lock:
                log.write(json.dumps({'ids': ids, 'attempt': attempt, 'error': repr(e)}) + '\n'); log.flush()
            if server_unavailable(e):
                wait_for_model(args.model)  # doesn't use up an attempt
            else:
                attempt += 1
            continue
        attempt += 1
        good, bad = 0, {}
        for i in ids:
            o = out.get(str(i)) if isinstance(out, dict) else None
            probs = validate(batch[i], o) if isinstance(o, dict) else ['missing entry']
            if probs:
                bad[i] = probs
            if not probs or attempt == 3 and isinstance(o, dict) and 'missing' not in ' '.join(probs):
                o = {k: o[k] for k in batch[i]}
                with open(os.path.join(out_dir, f'{i}.json'), 'w') as f:
                    json.dump(o, f, ensure_ascii=False)
                good += 1
        with lock:
            log.write(json.dumps({'ids': ids, 'attempt': attempt, 'secs': round(secs, 1), 'usage': usage,
                                  'reasoning_chars': len(reasoning), 'bad': bad}, ensure_ascii=False) + '\n'); log.flush()
        # retry only the entries that failed
        ids = [i for i in ids if i in bad and not os.path.exists(os.path.join(out_dir, f'{i}.json'))]
        if not ids:
            return
        batch = {i: batch[i] for i in ids}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--ids')
    ap.add_argument('--limit', type=int)
    ap.add_argument('--batch', type=int, default=15)
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--think', action='store_true')
    ap.add_argument('--max-tokens', type=int, default=8000)
    ap.add_argument('--model', default='qwen/qwen3.8-27b')
    ap.add_argument('--lang', default='es-419', choices=['es-419'] + sorted(LANGS))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    if args.ids:
        ids = args.ids.split(',')
    else:
        ids = sorted((f[:-5] for f in os.listdir(args.src) if f.endswith('.json')), key=lambda x: int(re.sub(r'\D', '', x) or 0))
    ids = [i for i in ids if not os.path.exists(os.path.join(args.out, f'{i}.json'))]
    if args.limit:
        ids = ids[:args.limit]
    batches = [ids[n:n + args.batch] for n in range(0, len(ids), args.batch)]
    print(f'{len(ids)} entries to do in {len(batches)} batches', flush=True)
    t0 = time.time()
    with open(os.path.join(os.path.dirname(args.out.rstrip('/')), 'translate.log'), 'a') as log, \
            ThreadPoolExecutor(args.workers) as ex:
        futs = [ex.submit(process, args, b, args.src, args.out, log) for b in batches]
        for n, f in enumerate(as_completed(futs), 1):
            f.result()
            el = time.time() - t0
            print(f'{n}/{len(batches)} batches, {el:.0f}s elapsed, eta {el / n * (len(batches) - n) / 60:.0f} min', flush=True)
    missing = [i for i in ids if not os.path.exists(os.path.join(args.out, f'{i}.json'))]
    if missing:
        print(f'{len(missing)} entries not translated, e.g. {missing[:10]}; rerun to retry them', flush=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
