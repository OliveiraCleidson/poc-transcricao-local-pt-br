"""Intervalos semiabertos em milissegundos, relativos ao início da gravação."""
from collections import defaultdict


def validate(rows, duration, field):
    if not rows:
        raise ValueError(f'Nenhum resultado para {field}')
    last = 0
    for row in rows:
        start, end = row['start'], row['end']
        if not (last <= start < end <= duration) or not row[field].strip():
            raise ValueError(f'Intervalo inválido de {field}: {start}–{end} ms')
        last = start


def align(units, turns, duration):
    validate(turns, duration, 'speaker')
    validate(units, duration, 'text')
    result = []
    first = 0
    for i, unit in enumerate(units):
        a, b = unit['start'], unit['end']
        while first < len(turns) and turns[first]['end'] <= a:
            first += 1
        coverage = defaultdict(int)
        until = {}
        simultaneous = False
        for j in range(first, len(turns)):
            turn = turns[j]
            if turn['start'] >= b:
                break
            start, end = max(a, turn['start']), min(b, turn['end'])
            if end <= start:
                continue
            who = turn['speaker']
            simultaneous |= any(k != who and t > start for k, t in until.items())
            coverage[who] += max(0, end - max(start, until.get(who, 0)))
            until[who] = max(end, until.get(who, 0))
        ranked = sorted(coverage, key=lambda k: (-coverage[k], k))
        speaker = ranked[0] if ranked else 'sem atribuição'
        if simultaneous or (len(ranked) > 1 and coverage[ranked[0]] == coverage[ranked[1]]):
            speaker = 'ambíguo'
        result.append(dict(unit, unit=i, speaker=speaker, coverage_ms=dict(coverage),
                           overlap=simultaneous, multiple=len(ranked) > 1))
    return result


def stamp(ms):
    minutes, rest = divmod(ms, 60000)
    return f'{minutes//60:02}:{minutes%60:02}:{rest//1000:02}.{rest%1000:03}'


def markdown(rows):
    groups = []
    for row in rows:
        who = row['speaker']
        if row['multiple'] and who != 'ambíguo':
            who += ' (mudança de locutor)'
        if (groups and groups[-1][0] == who and row['start'] - groups[-1][2] < 1500
                and not row['multiple']):
            groups[-1][2] = max(row['end'], groups[-1][2])
            groups[-1][3].append(row['text'])
        else:
            groups.append([who, row['start'], row['end'], [row['text']]])
    return '\n\n'.join(f'[{stamp(a)} – {stamp(b)}] **{who}** — {" ".join(parts)}'
                         for who, a, b, parts in groups) + '\n'


def turns(raw, duration):
    names = {}
    rows = []
    for t in sorted(raw, key=lambda t: (t['start'], t['end'], t['speaker'])):
        name = names.setdefault(t['speaker'], f'Participante {len(names) + 1:02}')
        rows.append(dict(start=round(t['start'] * 1000), end=min(duration, round(t['end'] * 1000)),
                         speaker=name, original=t['speaker']))
    validate(rows, duration, 'speaker')
    return rows
