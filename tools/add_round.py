#!/usr/bin/env python3
"""Dodaje nowa runde (i opcjonalnie nowy miesiac) z terminarzem do dashboard.html.
Uzycie: python3 tools/add_round.py runda.json [--write]
Format: {"comp":"c137" | "new":{"id":"c138","name":"Jan 2027"}, "round":"7-11C",
         "matches":[{"home":"NAP","away":"CLB","date":"2026-12-08","time":"21:00"}]}   (godziny CET)
Runda trafia na koniec miesiaca; dla obu klubow powstaje wpis fx (h=1 gospodarz). Nie nadpisuje istniejacej rundy."""
import re, json, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, 'dashboard.html')
dump = lambda o: json.dumps(o, separators=(',', ':'), ensure_ascii=False)
a = [x for x in sys.argv[1:] if not x.startswith('--')]
if len(a) != 1: sys.exit(__doc__)
inp = json.load(open(a[0], encoding='utf-8'))
s = open(H, encoding='utf-8').read()
m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', s, re.S)
d = json.loads(m.group(2)); assert dump(d) == m.group(2).strip(), 'nietypowy zapis danych'
err = []
rn = str(inp.get('round', '')).strip()
if not re.fullmatch(r'[0-9A-Za-z\- ]{1,14}', rn): err.append(f'zla nazwa rundy: {rn!r}')
if inp.get('new'):
    nw = inp['new']
    if not re.fullmatch(r'c\d{3,6}', nw.get('id', '')) or any(c['id'] == nw['id'] for c in d['comps']): err.append(f"zle/zajete id miesiaca: {nw.get('id')}")
    if not nw.get('name'): err.append('brak nazwy miesiaca')
    comp = None
else:
    comp = next((c for c in d['comps'] if c['id'] == inp.get('comp')), None)
    if not comp: err.append(f"brak miesiaca {inp.get('comp')}")
cid = inp['new']['id'] if inp.get('new') else inp.get('comp')
key = f'{cid}|{rn}'
if key in d['fx'] or (comp and rn in comp['rounds']): err.append(f'runda {key} juz istnieje')
clubs = {p['club'] for p in d['players']} | {c for v in d['fx'].values() for c in v}
fx = {}
for mt in inp.get('matches') or []:
    h, aw = str(mt.get('home', '')).strip().upper(), str(mt.get('away', '')).strip().upper()
    dt, tm = mt.get('date', ''), mt.get('time', '')
    if not re.fullmatch(r'[A-Z0-9]{2,5}', h) or not re.fullmatch(r'[A-Z0-9]{2,5}', aw) or h == aw: err.append(f'zle kluby: {h}-{aw}'); continue
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', dt) or not re.fullmatch(r'\d\d:\d\d', tm): err.append(f'{h}-{aw}: zla data/godzina {dt} {tm}'); continue
    if h in fx or aw in fx: err.append(f'{h}-{aw}: klub juz ma mecz w tej rundzie'); continue
    fx[h] = {'o': aw, 'h': 1, 'd': dt, 't': tm}; fx[aw] = {'o': h, 'h': 0, 'd': dt, 't': tm}
if not fx and not err: err.append('brak meczow')
if err: print('BLEDY (nic nie zapisano):'); [print(' -', e) for e in err]; sys.exit(1)
unk = sorted(c for c in fx if c not in clubs)
if inp.get('new'): d['comps'].append({'id': cid, 'name': inp['new']['name'], 'rounds': [rn]}); [p.setdefault('pts', {}).setdefault(cid, [None]) for p in d['players']]
else: comp['rounds'].append(rn)
d['fx'][key] = fx
print(f'runda {key}: {len(fx)//2} meczow' + (f'; nowe kluby (bez zawodnikow): {", ".join(unk)}' if unk else ''))
if '--write' in sys.argv:
    open(H, 'w', encoding='utf-8').write(s[:m.start(2)] + dump(d) + s[m.end(2):]); print('zapisano')
else: print('PODGLAD - dodaj --write')
