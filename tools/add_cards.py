#!/usr/bin/env python3
"""Wpisuje kartki do dashboard.html: DATA.cd["comp|runda"][id] = {"y": zolte, "r": czerwone}.
Uzycie: python3 tools/add_cards.py kartki.json [--write]
Format: {"comp":"c137","round":"4-7L","yellow":{"Olise@FCB":1},"red":{"Kimmich@FCB":1}}
Nazwa albo "Nazwisko@KLUB" albo id. Bez "clubs" zastepuje caly wpis rundy; z "clubs":["FCB","PAD"] zastepuje tylko wpisy zawodnikow tych klubow
(reszta rundy zostaje) - tak dziala panel admin.html. Bezpieczne przy ponownym uruchomieniu."""
import re, json, sys, os, unicodedata
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, 'dashboard.html')
dump = lambda o: json.dumps(o, separators=(',', ':'), ensure_ascii=False)
norm = lambda s: re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in unicodedata.normalize('NFKD', str(s).lower().replace('ø', 'o').replace('ł', 'l')) if not unicodedata.combining(c))).strip()
a = [x for x in sys.argv[1:] if not x.startswith('--')]
if len(a) != 1: sys.exit(__doc__)
inp = json.load(open(a[0], encoding='utf-8'))
s = open(H, encoding='utf-8').read()
m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', s, re.S)
d = json.loads(m.group(2)); assert dump(d) == m.group(2).strip(), 'nietypowy zapis danych'
key = f"{inp['comp']}|{inp['round']}"
if key not in d['fx']: sys.exit('BLAD: brak rundy ' + key)
def find(n):
    if str(n).isdigit(): c = [p for p in d['players'] if str(p['id']) == str(n)]
    else:
        nm, _, cl = str(n).partition('@')
        c = [p for p in d['players'] if norm(p['name']) == norm(nm) and (not cl or p['club'] == cl)]
    if len(c) != 1: sys.exit(f'BLAD: {n}: {len(c)} dopasowan')
    return c[0]
new = {}
for k, f in (('yellow', 'y'), ('red', 'r')):
    for n, v in (inp.get(k) or {}).items():
        p = find(n); new.setdefault(str(p['id']), {'y': 0, 'r': 0})[f] = int(v)
cd = d.setdefault('cd', {}); newc = {i: {k: v for k, v in x.items() if v} for i, x in new.items()}
if inp.get('clubs'):
    cl = {c.upper() for c in inp['clubs']}; ids = {str(p['id']) for p in d['players'] if p['club'] in cl}
    base = {i: x for i, x in (cd.get(key) or {}).items() if i not in ids}; base.update({i: x for i, x in newc.items() if x}); cd[key] = base
else: cd[key] = newc
print(key, 'zolte', sum(x.get('y', 0) for x in cd[key].values()), 'czerwone', sum(x.get('r', 0) for x in cd[key].values()), 'zawodnikow', len(cd[key]))
if '--write' in sys.argv:
    open(H, 'w', encoding='utf-8').write(s[:m.start(2)] + dump(d) + s[m.end(2):]); print('zapisano')
else: print('PODGLAD - dodaj --write')
