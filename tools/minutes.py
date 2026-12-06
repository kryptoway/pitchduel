#!/usr/bin/env python3
"""Zbiera MINUTY (i podstawowe statystyki) naszych zawodnikow z API-Football po zakonczonych meczach.
Uzycie: minutes.py prev.json out.json   (klucz w env API_FOOTBALL_KEY; MINUTES_LIMIT = dzienny limit zapytan, domyslnie 45)
Mecze bierzemy z danych dashboardu (DATA.fx, tylko rozegrane, z wynikiem). Tylko mecze z wczoraj i dzis (plan Free nie daje starszych dat).
Jedno zapytanie /fixtures/players daje oba zespoly; /fixtures?date= jest zapamietywane per dzien.
Wynik: {"m": {our_id: {"YYYY-MM-DD": {"min","st","sh","kp","r"}}}, "done": {match_key: fixture_id|"nf"}, "fx": {...}, "calls": {"d","n"}}
st = 1 gdy w wyjsciowej 11, sh = strzaly, kp = kluczowe podania, r = ocena API."""
import json, os, re, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lineups import api, team_code, same_team, name_match, ROOT, TZ

LIMIT = int(os.environ.get('MINUTES_LIMIT', '45'))
RESERVE = int(os.environ.get('MINUTES_RESERVE', '55'))  # tyle zostawiamy na sklady
AFTER = 150  # minut po starcie meczu, zanim pytamy


def load():
    s = open(os.path.join(ROOT, 'dashboard.html'), encoding='utf-8').read()
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', s, re.S).group(1))


def matches(D, now):
    """Unikalne rozegrane mecze klubow naszych zawodnikow: key -> {date, ko, home, away}"""
    clubs = {p['club'] for p in D['players']}
    out = {}
    for rk, fx in (D.get('fx') or {}).items():
        if rk.endswith('N'):
            continue  # mecze reprezentacji: pozniej (inne nazwy druzyn)
        for code, m in fx.items():
            if code not in clubs or not m.get('d'):  # bez wymogu wpisanego wyniku: wystarczy ze mecz sie skonczyl (AFTER)
                continue
            h, a = (code, m.get('o')) if m.get('h') == 1 else (m.get('o'), code)
            t = m.get('t') or '12:00'
            try:
                ko = dt.datetime.strptime(m['d'] + ' ' + t, '%Y-%m-%d %H:%M').replace(tzinfo=TZ)
            except ValueError:
                continue
            if ko + dt.timedelta(minutes=AFTER) > now:
                continue
            out[f"{m['d']}|{h}|{a}"] = {'date': m['d'], 'ko': ko, 'home': h, 'away': a}
    return out


def run(prev, now, call=api):
    D = load()
    by = {}
    for p in D['players']:
        by.setdefault(p['club'], []).append(p)
    st = {'m': prev.get('m') or {}, 'done': prev.get('done') or {}, 'fx': prev.get('fx') or {}, 'calls': prev.get('calls') or {}}
    today = now.astimezone(dt.timezone.utc).strftime('%Y-%m-%d')
    if st['calls'].get('d') != today:
        st['calls'] = {'d': today, 'n': 0}
    clubs = set(by)
    # wspolny dzienny limit API (100) dzielimy ze skladami: /status nie liczy sie do limitu
    budget = LIMIT - st['calls']['n']
    try:
        acc = (call('/status').get('response') or {}).get('requests') or {}
        left = int(acc.get('limit_day', 100)) - int(acc.get('current', 0))
        budget = min(budget, left - RESERVE)
    except Exception as e:
        print('status API niedostepny:', e)
    stop = st['calls']['n'] + max(0, budget)
    # plan Free API-Football: /fixtures?date= dziala tylko dla wczoraj/dzis/jutro, wiec historii nie uzupelnimy
    oldest = (now - dt.timedelta(days=1)).strftime('%Y-%m-%d')
    st['done'] = {k: v for k, v in st['done'].items() if v != 'nf' or k[:10] >= oldest}
    todo = sorted((k for k in matches(D, now) if k not in st['done'] and k[:10] >= oldest), reverse=True)
    for k in todo:
        if st['calls']['n'] >= stop:
            break
        date, h, a = k.split('|')
        day = dt.datetime.strptime(date, '%Y-%m-%d')
        fid = None
        for d in (date, (day + dt.timedelta(days=1)).strftime('%Y-%m-%d')):  # mecz wieczorny moze byc juz kolejnym dniem w UTC
            if d not in st['fx']:
                if st['calls']['n'] >= stop:
                    break
                r = call('/fixtures', date=d, timezone='Europe/Warsaw').get('response') or []
                st['calls']['n'] += 1
                st['fx'][d] = [{'id': f['fixture']['id'], 'h': f['teams']['home']['name'], 'a': f['teams']['away']['name'],
                                'hc': team_code(f['teams']['home']['name']), 'ac': team_code(f['teams']['away']['name'])} for f in r]
            for f in st['fx'].get(d, []):
                # nasz klub gra raz dziennie: wystarczy trafic go po wlasciwej stronie (rywal moze byc spoza listy aliasow)
                if (h in clubs and f.get('hc') == h) or (a in clubs and f.get('ac') == a):
                    fid = f['id'];break
            if fid:
                break
        if not fid:
            nxt = (day + dt.timedelta(days=1)).strftime('%Y-%m-%d')
            if st['fx'].get(date) and nxt in st['fx']:  # pusta lista dnia = brak dostepu, nie 'nie znaleziono'
                st['done'][k] = 'nf'
            continue
        if st['calls']['n'] >= stop:
            break
        r = call('/fixtures/players', fixture=fid).get('response') or []
        st['calls']['n'] += 1
        for t in r:
            code = team_code(t['team']['name']) or (h if same_team(t['team']['name'], h) else a if same_team(t['team']['name'], a) else None)
            for p in by.get(code, []):
                hit = [x for x in t.get('players') or [] if name_match(x['player']['name'], p['name']) or name_match(x['player']['name'], p.get('full') or '')]
                if len(hit) != 1:
                    continue
                s = (hit[0].get('statistics') or [{}])[0]
                g = s.get('games') or {}
                st['m'].setdefault(str(p['id']), {}).setdefault(date, {}).update({
                    'min': g.get('minutes') or 0, 'st': 0 if g.get('substitute') else 1 if (g.get('minutes') or 0) > 0 else 0,
                    'sh': (s.get('shots') or {}).get('total') or 0, 'kp': (s.get('passes') or {}).get('key') or 0,
                    'r': float(g['rating']) if g.get('rating') else None})
        st['done'][k] = fid
    # porzadki: pamiec dni starszych niz 3 dni nie jest potrzebna
    keep = (now - dt.timedelta(days=3)).strftime('%Y-%m-%d')
    st['fx'] = {d: v for d, v in st['fx'].items() if d >= keep or any(kk.startswith(d) and kk not in st['done'] for kk in todo)}
    return st, len(todo)


def main():
    prev = {}
    try:
        prev = json.load(open(sys.argv[1]))
    except Exception:
        pass
    res, left = run(prev, dt.datetime.now(TZ))
    json.dump(res, open(sys.argv[2], 'w'), ensure_ascii=False, separators=(',', ':'))
    changed = json.dumps([res['m'], res['done']], sort_keys=True) != json.dumps([prev.get('m') or {}, prev.get('done') or {}], sort_keys=True)
    print('mecze do pobrania (przed ta runda):', left, '| zrobione:', len(res['done']), '| zawodnicy z minutami:', len(res['m']), '| zapytania dzis:', res['calls']['n'])
    if os.environ.get('GITHUB_OUTPUT'):
        open(os.environ['GITHUB_OUTPUT'], 'a').write(f"changed={'true' if changed else 'false'}\n")


if __name__ == '__main__':
    main()
