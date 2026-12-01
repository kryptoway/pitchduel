#!/usr/bin/env python3
"""Wpisuje wyniki meczow do dashboard.html w jednym przebiegu i pilnuje spojnosci.
Uzycie:  python3 tools/add_results.py wyniki.json            (podglad, nic nie zapisuje)
         python3 tools/add_results.py wyniki.json --write    (zapis + refresh_pairs + check)
         opcja --ledger KATALOG  zapisuje ledger_matches.csv i ledger_points.csv (do Dysku)

Format wyniki.json:
{ "comp": "c137", "round": "1-4L",
  "matches": [
    {"home": "NFO", "away": "CHE", "score": "3:2",          # ZAWSZE gospodarz:gosc
     "points":  {"Gibbs-White": 166, "Aina": "DNP"},         # nazwa albo "Nazwisko@KLUB" albo id
     "goals":   {"Gibbs-White": 2},
     "assists": {"Burkardt@SGE": 1}}
  ]}
Zasady: wynik zapisujemy tak samo u obu klubow (gra sama odwraca dla gosci);
gole/asysty ladują w rozbiciu rundy (gi) i w sumie miesiecznej (g/a) - skrypt dolicza tylko roznice,
wiec ponowne uruchomienie z tymi samymi danymi nic nie zmienia. Zawodnik z golami musi miec punkty."""
import re, json, sys, os, csv, subprocess, unicodedata
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, 'dashboard.html')
dump = lambda o: json.dumps(o, separators=(',', ':'), ensure_ascii=False)
norm = lambda s: re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in unicodedata.normalize('NFKD', str(s).lower().replace('ø', 'o').replace('ł', 'l')) if not unicodedata.combining(c))).strip()

def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    write = '--write' in sys.argv
    led = sys.argv[sys.argv.index('--ledger') + 1] if '--ledger' in sys.argv else None
    if led and led in a: a.remove(led)
    if len(a) != 1: sys.exit(__doc__)
    inp = json.load(open(a[0], encoding='utf-8'))
    s = open(H, encoding='utf-8').read()
    m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', s, re.S)
    raw = m.group(2); d = json.loads(raw)
    assert dump(d) == raw.strip(), 'dashboard.html: nietypowy zapis danych'
    cid = inp.get('comp') or d['comps'][-1]['id']
    comp = next((c for c in d['comps'] if c['id'] == cid), None)
    if not comp or inp['round'] not in comp['rounds']: sys.exit(f"BLAD: brak rundy {cid}|{inp['round']}")
    ri = comp['rounds'].index(inp['round']); key = f"{cid}|{inp['round']}"
    fx = d['fx'].get(key) or sys.exit(f'BLAD: brak terminarza {key}')
    P = d['players']; err = []
    def find(ref, club):
        if isinstance(ref, int) or str(ref).isdigit(): c = [p for p in P if p['id'] == int(ref)]
        else:
            nm, _, cl = str(ref).partition('@')
            c = [p for p in P if norm(p['name']) == norm(nm) and (not cl or p['club'] == cl.strip().upper())]
            if not c: c = [p for p in P if norm(nm) in norm(p['name']) and (not cl or p['club'] == cl.strip().upper())]
        c = [p for p in c if p['club'] in club]
        if len(c) != 1: err.append(f"zawodnik '{ref}' w meczu {sorted(club)}: znaleziono {len(c)} (uzyj Nazwisko@KLUB)"); return None
        return c[0]
    changes = []; newgi = {}
    for mt in inp['matches']:
        h, aw, sc = mt['home'].upper(), mt['away'].upper(), mt['score']
        if not re.fullmatch(r'\d+:\d+', sc): err.append(f'{h}-{aw}: zly wynik {sc}'); continue
        fh, fa = fx.get(h), fx.get(aw)
        if not fh or not fa: err.append(f'{h}-{aw}: klub bez meczu w rundzie {key}'); continue
        if fh['o'] != aw or fa['o'] != h: err.append(f'{h}-{aw}: rywale w terminarzu to {fh["o"]}/{fa["o"]}'); continue
        if fh['h'] != 1 or fa['h'] != 0: err.append(f'{h}-{aw}: gospodarz w terminarzu jest odwrotnie (h/a). Sprawdz kolejnosc.'); continue
        changes.append(f'{h} {sc} {aw}')
        if fh.get('s') and fh['s'] != sc: print(f'UWAGA: {h}-{aw} mial wynik {fh["s"]}, zmieniam na {sc}')
        fh['s'] = fa['s'] = sc
        club = {h, aw}; hs, as_ = map(int, sc.split(':'))
        got = {}
        for ref, v in (mt.get('points') or {}).items():
            p = find(ref, club)
            if p:
                arr = p['pts'].setdefault(cid, []); arr.extend([None] * (ri + 1 - len(arr))); arr[ri] = v
                if not (v == 'DNP' or isinstance(v, (int, float))): err.append(f'{p["name"]}: zle punkty {v}')
        for kind in ('goals', 'assists'):
            for ref, n in (mt.get(kind) or {}).items():
                p = find(ref, club)
                if not p: continue
                v = p['pts'][cid][ri] if ri < len(p['pts'].get(cid, [])) else None
                if v in (None, 'DNP'): err.append(f'{p["name"]}: {kind} bez punktow w tym meczu (podaj tez punkty)')
                newgi.setdefault(p['id'], {'g': 0, 'a': 0})['g' if kind == 'goals' else 'a'] += n
        tg = sum(x['g'] for pid, x in newgi.items() if any(p['id'] == pid and p['club'] in club for p in P))
        if tg > hs + as_ + 2: err.append(f'{h}-{aw}: {tg} goli zawodnikow przy wyniku {sc}')
    if err: print('BLEDY (nic nie zapisano):'); [print(' -', e) for e in err]; sys.exit(1)
    # gole/asysty: przelicz roznice wzgledem rozbicia rundy i dolicz do sum miesiecznych
    gi = d.setdefault('gi', {}).setdefault(key, {}); byid = {p['id']: p for p in P}
    touched = {p['id'] for mt in inp['matches'] for p in P if p['club'] in (mt['home'].upper(), mt['away'].upper())}
    for pid in touched:
        old = gi.get(str(pid), {}); new = newgi.get(pid, {'g': 0, 'a': 0})
        for f, tot in (('g', 'g'), ('a', 'a')):
            dl = new[f] - old.get(f, 0)
            if dl:
                p = byid[pid]; p.setdefault(tot, {}); p[tot][cid] = max(0, p[tot].get(cid, 0) + dl)
                if p[tot][cid] == 0: p[tot].pop(cid)
        if new['g'] or new['a']: gi[str(pid)] = {'g': new['g'], 'a': new['a']}
        else: gi.pop(str(pid), None)
    print(f'{len(changes)} meczow:', '; '.join(changes)); print(f'gole/asysty w rundzie: {sum(1 for x in gi.values())} zawodnikow')
    if not write: print('PODGLAD - dodaj --write, zeby zapisac'); return
    open(H, 'w', encoding='utf-8').write(s[:m.start(2)] + dump(d) + s[m.end(2):])
    for t in ('refresh_pairs.py', 'archive_month.py'): subprocess.run([sys.executable, os.path.join(ROOT, 'tools', t)], cwd=ROOT)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'check.py')], cwd=ROOT, capture_output=True, text=True); print(r.stdout[-600:])
    if led:
        os.makedirs(led, exist_ok=True)
        with open(os.path.join(led, 'ledger_matches.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['comp', 'round', 'date', 'time', 'home', 'away', 'score_home_away'])
            for c in d['comps']:
                for r_ in c['rounds']:
                    for cl, v in d['fx'].get(f"{c['id']}|{r_}", {}).items():
                        if v['h'] == 1: w.writerow([c['name'], r_, v.get('d'), v.get('t'), cl, v['o'], v.get('s') or ''])
        with open(os.path.join(led, 'ledger_points.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['comp', 'round', 'player_id', 'player', 'club', 'pos', 'points', 'goals', 'assists'])
            for c in d['comps']:
                for i, r_ in enumerate(c['rounds']):
                    g = d['gi'].get(f"{c['id']}|{r_}", {})
                    for p in P:
                        arr = p['pts'].get(c['id'], []); v = arr[i] if i < len(arr) else None
                        if v is not None: w.writerow([c['name'], r_, p['id'], p['name'], p['club'], p['pos'], v, g.get(str(p['id']), {}).get('g', 0), g.get(str(p['id']), {}).get('a', 0)])
        print('ksiega zapisana w', led, '(wgraj na Dysk)')
main()
