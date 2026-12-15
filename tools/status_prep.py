#!/usr/bin/env python3
"""Daily status prep (GitHub Action, no AI credits).
Works out every player's next match for the next 10 days and which clubs the AI status check
must look at today, so the AI step only researches what can have changed.

Fixtures come from the dashboard (sport.fun rounds) first, then ESPN's public scoreboard for the
rest of the horizon (leagues and cups our clubs play in).

Usage: status_prep.py <out_work.json> [now_iso]
Output: {generated, horizon_days, check_hours, teams:[club codes to check], players:{id:{n,club,pos,
         next,m,comp,prev:{s,p,ret,c,src}, check:bool, why}}}
"""
import json, os, re, sys, urllib.request, datetime as dt
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lineups as LN

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = ZoneInfo('Europe/Warsaw')
HORIZON = 10          # days of fixtures we look at
CHECK_H = 48          # clubs playing within this many hours get a fresh AI check
REOPEN_D = 2          # players coming back from "nomatch"/"played"/"unclear" get checked if they play within this many days
RECHECK_H = 30        # a player checked less than this many hours ago is not checked again (one check per match)
ESPN_LEAGUES = {
    'eng.1': 'Premier League', 'esp.1': 'La Liga', 'ger.1': 'Bundesliga', 'ita.1': 'Serie A', 'fra.1': 'Ligue 1',
    'uefa.champions': 'Champions League', 'uefa.europa': 'Europa League', 'uefa.europa.conf': 'Conference League',
    'eng.fa': 'FA Cup', 'eng.league_cup': 'EFL Cup', 'esp.copa_del_rey': 'Copa del Rey',
    'ger.dfb_pokal': 'DFB-Pokal', 'ita.coppa_italia': 'Coppa Italia', 'fra.coupe_de_france': 'Coupe de France'}
COMP_FROM_FX = {'L': None}   # league rounds: competition is taken from the club's league below
LEAGUE_OF = {'Premier League': 'ARS BOU CHE CRY EVE IPS LEE LIV MCI MUN NEW NFO TOT', 'La Liga': 'ATH ATM BAR BET RMD',
             'Bundesliga': 'B04 BVB FCB SGE STU', 'Serie A': 'ACM COM INT JUV NAP ROM', 'Ligue 1': 'OM PSG'}
CLUB_LEAGUE = {c: lg for lg, cs in LEAGUE_OF.items() for c in cs.split()}   # ESPN results can refine it


def load_dash():
    s = open(os.path.join(ROOT, 'dashboard.html'), encoding='utf-8').read()
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', s, re.S).group(1))


def name_of(code, fallback):
    al = LN.ALIAS.get(code)
    return al[0].title() if al else fallback


def espn_fixtures(now, get=None):
    """club code -> list of (ko_local, home_name, away_name, comp)"""
    get = get or (lambda p: LN.espn(p))
    days = [(now + dt.timedelta(days=i)).astimezone(dt.timezone.utc).strftime('%Y%m%d') for i in range(HORIZON + 1)]
    out, seen = {}, set()
    for slug, comp in ESPN_LEAGUES.items():
      for day in days:
        try:
            sb = get(f'{slug}/scoreboard?dates={day}')
        except Exception as e:
            print('espn', slug, day, 'error:', str(e)[:80]); break
        for e in sb.get('events') or []:
            if e.get('id') in seen:
                continue
            seen.add(e.get('id'))
            try:
                c = e['competitions'][0]
                ko = dt.datetime.fromisoformat(e['date'].replace('Z', '+00:00')).astimezone(TZ)
                teams = {t['homeAway']: t['team']['displayName'] for t in c['competitors']}
                st = ((c.get('status') or {}).get('type') or {}).get('state')
            except Exception:
                continue
            if st == 'post':
                continue
            for side in ('home', 'away'):
                code = LN.team_code(teams.get(side))
                if code:
                    out.setdefault(code, []).append((ko, teams['home'], teams['away'], comp))
                    if slug in ('eng.1', 'esp.1', 'ger.1', 'ita.1', 'fra.1'):
                        CLUB_LEAGUE[code] = comp
    return out


def dash_fixtures(D, now):
    """club code -> list of (ko_local, home_name, away_name, comp) from sport.fun rounds in the dashboard"""
    out = {}
    for key, f in (D.get('fx') or {}).items():
        rnd = key.split('|')[-1]
        for club, m in f.items():
            if m.get('s'):
                continue
            try:
                ko = dt.datetime.strptime(m['d'] + ' ' + (m.get('t') or '12:00'), '%Y-%m-%d %H:%M').replace(tzinfo=TZ)
            except Exception:
                continue
            if ko <= now:
                continue
            h = m.get('h')
            me, opp = name_of(club, club), name_of(m.get('o'), m.get('o'))
            comp = 'Champions League' if rnd.endswith('C') else (CLUB_LEAGUE.get(club) if rnd.endswith('L') else None)
            out.setdefault(club, []).append((ko, me if h else opp, opp if h else me, comp))
    return out


def run(D, now, espn_get=None):
    fx = dash_fixtures(D, now)
    dfx = {k: list(v) for k, v in fx.items()}
    have_round = any(x for v in dfx.values() for x in v)   # a future sport.fun round is in the dashboard
    try:
        ef = espn_fixtures(now, espn_get)
    except Exception as e:
        print('espn failed:', e); ef = {}
    espn_ok = sum(len(v) for v in ef.values()) > 0
    for club, L in ef.items():
        have = {x[0].strftime('%Y-%m-%d') for x in fx.get(club, [])}
        for x in L:
            if x[0].strftime('%Y-%m-%d') not in have:
                fx.setdefault(club, []).append(x)
            else:   # same day: keep dashboard time, take ESPN names/competition (more precise)
                fx[club] = [(y[0], x[1], x[2], x[3] or y[3]) if y[0].strftime('%Y-%m-%d') == x[0].strftime('%Y-%m-%d') else y for y in fx[club]]
    st = ((D.get('status') or {}).get('players')) or {}
    players, teams = {}, set()
    end = now + dt.timedelta(days=HORIZON)
    for p in D['players']:
        pid, club = str(p['id']), p['club']
        # sport.fun only scores tournament matches (the rounds in the dashboard): those come first,
        # cup games from ESPN only count when no tournament match is known for the club
        tour = sorted([x for x in dfx.get(club, []) if now < x[0] <= end], key=lambda x: x[0])
        nxt = tour or sorted([x for x in fx.get(club, []) if now < x[0] <= end], key=lambda x: x[0])
        prev = {k: v for k, v in (st.get(pid) or {}).items() if k in ('s', 'p', 'ret', 'c', 'src', 'next')}
        e = {'n': f"{p['name']}|{club}", 'club': club, 'pos': p['pos'], 'prev': prev}
        why = ''
        if nxt:
            ko, h, a, comp = nxt[0]
            e.update(next=ko.strftime('%Y-%m-%d %H:%M'), m=f'{h} v {a}', comp=comp or CLUB_LEAGUE.get(club) or '-')
            hrs = (ko - now).total_seconds() / 3600
            chk = (st.get(pid) or {}).get('chk')
            fresh = False
            try:
                fresh = bool(chk) and (now - dt.datetime.fromisoformat(chk)).total_seconds() < RECHECK_H * 3600
            except Exception:
                pass
            if have_round and not tour:
                pass        # club has no match in the current sport.fun round: no AI check (saves credits)
            elif fresh:
                pass        # already checked for this match in the last RECHECK_H hours
            elif hrs <= CHECK_H:
                why = f'plays in {round(hrs)} h'
            elif prev.get('s') in (None, 'nomatch', 'played', 'unclear') and hrs <= REOPEN_D * 24:
                why = 'back from no match / unclear'
        elif prev.get('next') not in (None, '-') and prev['next'] > now.strftime('%Y-%m-%d %H:%M') and prev['next'] <= end.strftime('%Y-%m-%d %H:%M'):
            # no fixture source knew it (e.g. ESPN down): keep the match the last status run found
            ps = st.get(pid) or {}
            e.update(next=prev['next'], m=ps.get('m', '-'), comp=ps.get('comp', '-'), fx='prev')
            hrs = (dt.datetime.strptime(prev['next'], '%Y-%m-%d %H:%M').replace(tzinfo=TZ) - now).total_seconds() / 3600
            if hrs <= CHECK_H and not have_round:
                why = f'plays in {round(hrs)} h'
        else:
            e.update(next='-', m='-', comp='-')
        e['check'] = bool(why)
        if why:
            e['why'] = why; teams.add(club)
        players[pid] = e
    return {'generated': now.isoformat(timespec='minutes'), 'espn_ok': espn_ok, 'horizon_days': HORIZON, 'check_hours': CHECK_H,
            'teams': sorted(teams), 'n_check': sum(1 for x in players.values() if x['check']), 'players': players}


def main():
    out = sys.argv[1]
    now = dt.datetime.fromisoformat(sys.argv[2]).astimezone(TZ) if len(sys.argv) > 2 else dt.datetime.now(TZ)
    w = run(load_dash(), now)
    json.dump(w, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    nofx = [x['n'] for x in w['players'].values() if x['next'] == '-']
    print(f"work: {w['n_check']} players / {len(w['teams'])} clubs to check: {', '.join(w['teams'])}")
    print('no match in horizon:', len(nofx))


if __name__ == '__main__':
    main()
