#!/usr/bin/env python3
"""Generate oracle_vectors_tests.blood from Python's datetime module.

The Python code is an independent oracle for cron semantics: it uses
datetime.date/timedelta civil math, the same Vixie star rule, and a naive
day-stepping search. It does not share code or tables with lib.blood.

Run from anywhere:  python3 tools/gen_oracle_vectors.py
"""

import random
from datetime import date, timedelta
from pathlib import Path

EPOCH = date(1970, 1, 1)
MN = {'JAN': 1, 'FEB': 2, 'MAR': 3, 'APR': 4, 'MAY': 5, 'JUN': 6,
      'JUL': 7, 'AUG': 8, 'SEP': 9, 'OCT': 10, 'NOV': 11, 'DEC': 12}
DN = {'SUN': 0, 'MON': 1, 'TUE': 2, 'WED': 3, 'THU': 4, 'FRI': 5, 'SAT': 6}
MN_INV = {v: k for k, v in MN.items()}
DN_INV = {v: k for k, v in DN.items()}


def field_values(s, lo, hi, names):
    out = set()
    for item in s.split(','):
        step = 1
        if '/' in item:
            item, st = item.split('/')
            step = int(st)
        if item == '*':
            a, b = lo, hi
        elif '-' in item:
            x, y = item.split('-')
            a = int(names.get(x.upper(), x))
            b = int(names.get(y.upper(), y))
        else:
            v = int(names.get(item.upper(), item))
            a = b = v
        v = a
        while v <= b:
            out.add(v)
            v += step
    return out


class Sched:
    def __init__(self, expr):
        mi, h, dom, mon, dw = expr.split()
        self.minutes = field_values(mi, 0, 59, {})
        self.hours = field_values(h, 0, 23, {})
        self.doms = field_values(dom, 1, 31, {})
        self.mons = field_values(mon, 1, 12, MN)
        self.dws = {d % 7 for d in field_values(dw, 0, 6, DN)}
        self.dom_star = dom.startswith('*')
        self.dow_star = dw.startswith('*')

    def day_ok(self, d):
        if d.month not in self.mons:
            return False
        dom_hit = d.day in self.doms
        dow = (d.weekday() + 1) % 7
        dow_hit = dow in self.dws
        if not self.dom_star and not self.dow_star:
            return dom_hit or dow_hit
        return dom_hit and dow_hit

    def matches_at(self, epoch):
        m = epoch // 60
        mid = m % 1440
        if mid % 60 not in self.minutes or mid // 60 not in self.hours:
            return False
        day = EPOCH + timedelta(days=m // 1440)
        return self.day_ok(day)

    def next_after(self, after):
        m = after // 60 + 1
        day = EPOCH + timedelta(days=m // 1440)
        mod = m % 1440
        for _ in range(146098):
            if self.day_ok(day):
                for mm in range(mod, 1440):
                    if (mm // 60) in self.hours and (mm % 60) in self.minutes:
                        return (day - EPOCH).days * 86400 + mm * 60
            day += timedelta(days=1)
            mod = 0
        return None

    def previous_before(self, before):
        m = (before - 1) // 60
        day = EPOCH + timedelta(days=m // 1440)
        mod = m % 1440
        for _ in range(146098):
            if self.day_ok(day):
                for mm in range(mod, -1, -1):
                    if (mm // 60) in self.hours and (mm % 60) in self.minutes:
                        return (day - EPOCH).days * 86400 + mm * 60
            day -= timedelta(days=1)
            mod = 1439
        return None


def rand_atom(lo, hi, inv, allow_name):
    v = random.randint(lo, hi)
    if allow_name and random.random() < 0.25 and v in inv:
        return inv[v]
    return str(v)


def rand_item(lo, hi, inv, allow_name):
    r = random.random()
    if r < 0.20:
        return '*'
    if r < 0.35:
        step = random.choice([1, 2, 3, 5, 7, 10, 13, 15, 30, 61])
        return f'*/{step}'
    if r < 0.55:
        return rand_atom(lo, hi, inv, allow_name)
    if r < 0.80:
        a = random.randint(lo, hi)
        b = random.randint(a, hi)
        if allow_name and random.random() < 0.4:
            base = f'{inv.get(a, str(a))}-{inv.get(b, str(b))}'
        else:
            base = f'{a}-{b}'
        if random.random() < 0.4:
            return f'{base}/{random.choice([1, 2, 3, 5, 7, 10])}'
        return base
    return f'{rand_atom(lo, hi, inv, allow_name)},{rand_atom(lo, hi, inv, allow_name)}'


def rand_field(lo, hi, inv, allow_name):
    if random.random() < 0.45:
        return ','.join(rand_item(lo, hi, inv, allow_name) for _ in range(random.randint(1, 3)))
    return rand_item(lo, hi, inv, allow_name)


def rand_expr():
    mi = rand_field(0, 59, {}, False)
    h = rand_field(0, 23, {}, False)
    dom = rand_field(1, 31, {}, False)
    mon = rand_field(1, 12, MN_INV, True)
    dw = rand_field(0, 7, DN_INV, True)
    if random.random() < 0.15:
        dw = dw.replace('SUN', 'sun')
    return f'{mi} {h} {dom} {mon} {dw}'


def ep(y, m, d, h=0, mi=0, sec=0):
    return (date(y, m, d) - EPOCH).days * 86400 + h * 3600 + mi * 60 + sec


# Fixed seed, curated edges first, then random expressions up to 43 total.
random.seed(20261226)
exprs = [
    '* * * * *',
    '0 0 31 2 *',
    '0 0 31 2 MON',
    '0 0 31 2 */2',
    '0 0 */15 * MON',
    '0 0 15 * MON',
    '0 0 29 2 *',
    '0 0 29 2 SUN',
    '0 0 1-31 * 1',
    '59 23 31 12 7',
    '0 0 * * 5-7',
    '5-7/2 * * * *',
    '*/61 * * * *',
    '0 0 * FEB-APR MON-FRI',
    '0,15,30,45 9-17 * JAN,JUL 1,3,5',
    '0 0 */10 * *',
    '0 0 1,11,21,31 * *',
    '0 0 * * 0-7',
    '0 0 * * 0-7/3',
    '30 2 * * SAT,SUN',
    '0 12 1 * 1',
    '0 12 * * 1',
    '0 12 * * 0',
]
seen = set(exprs)
while len(exprs) < 43:
    e = rand_expr()
    if e not in seen:
        seen.add(e)
        exprs.append(e)

scheds = [(e, Sched(e)) for e in exprs]

random.seed(777)
epochs = [random.randint(ep(1900, 1, 1), ep(2200, 1, 1)) for _ in range(200)]
epochs += [0, -1, 59, 60, 61, -60, -61, ep(1970, 1, 1), ep(2024, 2, 29),
           ep(2100, 3, 1), ep(2000, 2, 29, 23, 59, 59), ep(1900, 2, 28)]

out = [
    '/// Differential vectors from an independent Python datetime oracle.',
    '/// Generated by tools/gen_oracle_vectors.py; do not edit by hand.',
    'namespace cron',
    '',
    'test "differential matches_at against Python oracle" {',
]
for i, (e, s) in enumerate(scheds):
    name = f's{i}'
    out.append(f'    let {name}: Schedule = parse("{e}")?')
    out.append(f'    assert parse(std.text.show({name}))? == {name}')
    picks = random.sample(epochs, 8)
    hits = [t for t in [s.next_after(p) for p in picks[:2]] if t is not None]
    for t in picks[:4] + hits:
        want = 'true' if s.matches_at(t) else 'false'
        out.append(f'    assert {name}.matches_at({t}i64) == {want}')
out += ['}', '', 'test "differential next_after against Python oracle" {']
for i, (e, s) in enumerate(scheds):
    name = f'n{i}'
    out.append(f'    let {name}: Schedule = parse("{e}")?')
    for t in random.sample(epochs[:120], 4):
        got = s.next_after(t)
        want = 'Option.None' if got is None else f'Option.Some({got}i64)'
        out.append(f'    assert {name}.next_after({t}i64) == {want}')
out += ['}', '', 'test "differential previous_before against Python oracle" {']
for i, (e, s) in enumerate(scheds):
    name = f'p{i}'
    out.append(f'    let {name}: Schedule = parse("{e}")?')
    for t in random.sample(epochs[:120], 3):
        got = s.previous_before(t)
        want = 'Option.None' if got is None else f'Option.Some({got}i64)'
        out.append(f'    assert {name}.previous_before({t}i64) == {want}')
out += ['}', '']
target = Path(__file__).resolve().parent.parent / 'oracle_vectors_tests.blood'
target.write_text('\n'.join(out))
print('exprs', len(exprs), 'lines', len(out), '->', target)
