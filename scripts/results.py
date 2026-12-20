"""Adapt native timings without deriving them from the reference transcript."""
import json
from alignment import align, markdown, validate
from models import MODELS, NATIVE, PYTHON, ROOT, WHISPER

ENGINES = ('whisper-turbo', 'apple-pt-br', 'parakeet-pt-br', 'tagarela-v2')
WHISPER_FLAGS = ['-l', 'pt', '-tp', '0', '-nf', '-t', '4', '-ojf']


def command(engine, audio, dest):
    if engine == 'whisper-turbo':
        return ['whisper-cli', '-m', WHISPER, '-f', audio, *WHISPER_FLAGS,
                '-of', dest.with_suffix('')]
    if engine == 'tagarela-v2':
        return [PYTHON, ROOT / 'scripts/tagarela.py', audio, dest]
    return [NATIVE, engine, MODELS, audio, dest]


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def words(tokens, expected, fallback=None):
    # Join subwords using their observed boundaries, never interpolate token times.
    result = []
    for text, start, end in tokens:
        text = text.replace('▁', ' ')
        if not text:
            continue
        if not result or text.startswith(' '):
            result.append(dict(text=text, start=start, end=end, level='palavra'))
        else:
            row = result[-1]
            row['text'] += text
            row['end'] = max(end, row['end'])
    result = [dict(w, text=w['text'].strip()) for w in result if w['text'].strip()]
    if ''.join(expected.split()) != ''.join(w['text'] for w in result):
        if fallback is None:
            raise ValueError('Texto e tempos incompatíveis. Conferir original.json')
        return [dict(text=expected.strip(), start=fallback[0], end=fallback[1], level='segmento')]
    return group_points(result, fallback)


def group_points(result, fallback=None):
    # A whole segment can be a point too. Reuse observed boundaries, never
    # interpolate a duration for missing timestamps.
    merged = []
    for word in result:
        if merged and merged[-1]['start'] == merged[-1]['end']:
            prev = merged.pop()
            word = dict(text=prev['text'] + ' ' + word['text'], level='grupo',
                        start=prev['start'], end=word['end'])
        merged.append(word)
    if merged and merged[-1]['end'] == merged[-1]['start']:
        if len(merged) == 1 and fallback:
            return [dict(text=merged[0]['text'], start=fallback[0], end=fallback[1], level='segmento')]
        if len(merged) > 1:
            last = merged.pop()
            merged[-1]['text'] += ' ' + last['text']
            merged[-1]['end'] = max(merged[-1]['end'], last['end'])
            merged[-1]['level'] = 'grupo'
    return merged


def normalize(engine, raw, duration):
    units = []
    if engine == 'whisper-turbo':
        for s in raw['transcription']:
            if not s['text'].strip():
                continue
            tokens = [(t['text'], t['offsets']['from'], t['offsets']['to'])
                      for t in s['tokens'] if t['id'] < 50257]
            units.extend(words(tokens, s['text'], (s['offsets']['from'], s['offsets']['to'])))
    elif engine == 'apple-pt-br':
        for s in raw:
            for t in s['spans']:
                if t['text'].strip():
                    units.append(dict(start=round(t['start'] * 1000), end=round(t['end'] * 1000),
                                      text=t['text'].strip(), level='intervalo-apple'))
    elif engine == 'parakeet-pt-br':
        tokens = [(t['token'], round(t['startTime'] * 1000), round(t['endTime'] * 1000))
                  for t in raw['tokenTimings']]
        units = words(tokens, raw['text'])
    elif engine == 'tagarela-v2':
        for s in raw:
            if not s['text'].strip():
                continue
            offset = s['start']
            tokens = [(t, round((offset + a) * 1000), round((offset + b) * 1000))
                      for t, a, b in zip(s['tokens'], s['timestamps'], s['end_timestamps'], strict=True)]
            units.extend(words(tokens, s['text'], (round(offset * 1000), round(s['end'] * 1000))))
    for row in units:
        row['end'] = min(row['end'], duration)
    units.sort(key=lambda u: u['start'])
    units = group_points(units)
    validate(units, duration, 'text')
    return units


def export(engine, folder, speakers, duration):
    units = normalize(engine, json.loads((folder / 'original.json').read_text()), duration)
    rows = align(units, speakers, duration)
    save(folder / 'transcricao.json', units)
    save(folder / 'diarizada.json', rows)
    (folder / 'diarizada.md').write_text(markdown(rows))
