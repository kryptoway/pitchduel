"""Suggested Picks (best 5) for the current round, with locks.

Usage: picks.py dashboard.html odds.json lineups.json salaries.json minutes.json prev_picks.json out.json [now]
- Round = latest round in the dashboard data whose window is not over (fixtures in DATA.fx["<comp>|<round>"]).
- A player whose match has kicked off is locked: stays in (or out of) the five; a locked captain stays captain.
- Free slots are re-optimised every run (statuses, odds, line-ups, salaries).
Rules: GK, DEF, MID, FWD + WILD (any outfield), salary <= 100, max 2 per club, captain x1.5.
"""
import json, math, re, sys
from datetime import datetime, timedelta, timezone

CET = timezone(timedelta(hours=1))
CSV = {'GK': 40, 'DEF': 30, 'MID': 10, 'FWD': 0}
PEN = {'GK': 5, 'DEF': 5, 'MID': 3, 'FWD': 0}
LT0, LO0 = 1.45, 1.3
RB0 = 0.45 * 20 + 0.27 * 10
CS0 = math.exp(-1.3)
PSTART = {'yes': 1, 'likely': 0.9, '50-50': 0.55, 'unlikely': 0.2, 'no': 0}
SLOTS = ['GK', 'DEF', 'MID', 'FWD', 'WILD']
OUTS = ('injured', 'suspended', 'unavailable')


def ld(p, d=None):
    try:
        return json.load(open(p, encoding='utf8'))
    except Exception:
        return d


def ec(l):
    return l - 1 + math.exp(-l)


def po(k, l):
    return math.exp(-l) * l ** k / math.factorial(k)


_fit = {}


def fit(w, d):
    key = (round(w, 3), round(d, 3))
    if key in _fit:
        return _fit[key]

    def ev(a, b):
        A = [po(i, a) for i in range(11)]
        B = [po(j, b) for j in range(11)]
        W = sum(A[i] * B[j] for i in range(11) for j in range(11) if i > j)
        D = sum(A[i] * B[i] for i in range(11))
        return (W - w) ** 2 + (D - d) ** 2

    best, be = (1.4, 1.2), 9
    a = 0.2
    while a <= 4.6:
        b = 0.2
        while b <= 4.6:
            e = ev(a, b)
            if e < be:
                be, best = e, (a, b)
            b += 0.1
        a += 0.1
    a0, b0 = best
    for i in range(-5, 6):
        for j in range(-5, 6):
            a, b = a0 + i * 0.02, b0 + j * 0.02
            if a > 0.05 and b > 0.05:
                e = ev(a, b)
                if e < be:
                    be, best = e, (a, b)
    _fit[key] = best
    return best


def ko_dt(s):
    try:
        return datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=CET)
    except Exception:
        return None


def round_window(comp_name, rnd):
    m = re.match(r'(\d+)-(\d+)', rnd)
    mm = re.match(r'(\w+) (\d{4})', comp_name)
    if not m or not mm:
        return None
    mon = datetime.strptime(mm.group(1)[:3], '%b').month
    yr = int(mm.group(2))
    a, b = int(m.group(1)), int(m.group(2))
    end_m, end_y = mon, yr
    st_m, st_y = mon, yr
    if b < a:  # e.g. 30-3: starts previous month
        st_m, st_y = (mon - 1, yr) if mon > 1 else (12, yr - 1)
    start = datetime(st_y, st_m, a, tzinfo=CET)
    end = datetime(end_y, end_m, b, tzinfo=CET) + timedelta(days=1)
    return start, end


def main():
    a = sys.argv[1:]
    html, odds, lns, sal, mins, prev = (open(a[0], encoding='utf8').read(), ld(a[1], {}), ld(a[2], {}), ld(a[3], {}), ld(a[4], {}), ld(a[5], {}))
    out_p = a[6]
    now = datetime.fromisoformat(a[7]).astimezone(CET) if len(a) > 7 else datetime.now(CET)
    MIN = (mins or {}).get('m', {})
    D = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1))
    S = (sal or {}).get('s', {})

    # ---- current round: last round (in data order) whose window has not ended
    rid = fx = win = None
    for c in D['comps']:
        for r in c['rounds']:
            k = c['id'] + '|' + r
            w = round_window(c['name'], r)
            f = D.get('fx', {}).get(k)
            if not w or not f:
                continue
            # a round is over when every match has a result or its last kick-off was over 3 h ago
            # (round names overlap at the edges, e.g. 7-11 and 11-15: the date window alone is not enough)
            kos = []
            for m in f.values():
                try:
                    kos.append(datetime.strptime(m['d'] + ' ' + (m.get('t') or '12:00'), '%Y-%m-%d %H:%M').replace(tzinfo=CET))
                except Exception:
                    pass
            done = all(m.get('s') for m in f.values()) or (kos and max(kos) + timedelta(hours=3) < now)
            if w[1] > now and not done:
                rid, fx, win = k, f, w
                break
        if rid:
            break
    if not rid:
        print('no open round');
        json.dump(prev or {}, open(out_p, 'w'))
        return

    st = (D.get('status') or {}).get('players', {})
    OP, OM = (odds or {}).get('players', {}), (odds or {}).get('matches', {})
    LP, LM = (lns or {}).get('players', {}), (lns or {}).get('matches', {})

    def nums(p):
        v = []
        for c in D['comps']:
            v += [x for x in (p.get('pts', {}).get(c['id']) or []) if isinstance(x, (int, float)) and not isinstance(x, bool)]
        return v

    def tot(p, key):
        return sum(v for v in (p.get(key) or {}).values() if isinstance(v, (int, float)))

    players = {str(p['id']): p for p in D['players']}
    nt = rid.endswith('N')  # national-team round: team = nationality
    team = lambda p: (p.get('nat') if nt else p.get('club')) or '?'
    info = {}
    for pid, p in players.items():
        m = fx.get(team(p))
        if not m or not m.get('d'):
            continue
        ko = ko_dt(m['d'] + ' ' + (m.get('t') or '12:00'))
        if not ko:
            continue
        info[pid] = {'ko': ko, 'opp': m.get('o'), 'h': m.get('h'), 'kos': m['d'] + ' ' + (m.get('t') or '')}

    def proj(pid):
        p, f = players[pid], info.get(pid)
        if not f or pid not in S:
            return None
        n = nums(p)
        if len(n) < 3:
            return None
        last = n[-10:]
        stt = [x for x in last if x >= 25]
        base = sum(stt if len(stt) >= 3 else last) / len(stt if len(stt) >= 3 else last)
        sf, why = 0.85, []
        t = st.get(pid)
        if t and t.get('next') and t['next'] != '-' and ko_dt(t['next']) and abs((ko_dt(t['next']) - f['ko']).total_seconds()) > 6 * 3600:
            t = None  # status about another match
        l = LP.get(pid)
        if l:
            lm = LM.get(l.get('k'), {})
            if not lm.get('ko') or not ko_dt(lm['ko']) or abs((ko_dt(lm['ko']) - f['ko']).total_seconds()) > 3 * 3600:
                l = None
        if l:
            sf = {'xi': 1, 'bench': 0.2}.get(l.get('l'), 0)
            why.append({'xi': 'in starting XI', 'bench': 'on the bench'}.get(l.get('l'), 'not in squad'))
        elif t and t.get('s') in OUTS:
            sf = 0
            why.append(t['s'])
        elif t and t.get('p') in PSTART:
            sf = PSTART[t['p']]
            if sf < 0.9:
                why.append(t['p'] + ' to play')
        dr = dc = dg = dx = 0
        o = OP.get(pid)
        if o:
            om = OM.get(o.get('k'), {})
            if not om.get('ko') or not ko_dt(om['ko']) or abs((ko_dt(om['ko']) - f['ko']).total_seconds()) > 3 * 3600:
                o = None
        if o:
            w, d, lo_ = o['w'] / 100, o['d'] / 100, o['l'] / 100
            home = f['h']
            lh, la = fit(lo_ if home == 0 else w, d)
            lt, lop = (la, lh) if home == 0 else (lh, la)
            pos = p['pos']
            dr = (w * 20 + d * 10) - RB0
            dc = (math.exp(-lop) - CS0) * CSV.get(pos, 0)
            dx = -(ec(lop) - ec(LO0)) * PEN.get(pos, 0)
            c = (tot(p, 'g') + tot(p, 'a')) / len(n)
            dg = c * 25 * (lt / LT0 - 1)
        v = max(0, base + dr + dc + dg + dx) * sf
        return {'v': round(v, 1), 'sal': S[pid], 'why': why, 'win': o['w'] if o else None}


    # ================= model v2: form (long base + EWMA) x expected minutes =================
    L40, SPR, RB = (sal or {}).get('l40', {}), (sal or {}).get('spr', {}), (sal or {}).get('rb', {})
    MU = {'GK': 90, 'DEF': 86, 'MID': 78, 'FWD': 74}

    def hist(p):
        """[(date, score)] in chronological order (date from fixtures of that round)."""
        out = []
        for c in D['comps']:
            arr = p.get('pts', {}).get(c['id']) or []
            for i, x in enumerate(arr):
                if not isinstance(x, (int, float)) or isinstance(x, bool) or i >= len(c['rounds']):
                    continue
                rk = c['id'] + '|' + c['rounds'][i]
                tm = p.get('nat') if rk.endswith('N') else p.get('club')
                d = ((D.get('fx', {}).get(rk) or {}).get(tm) or {}).get('d')
                out.append((d, x))
        return out

    def skill(pid):
        p = players[pid]
        hs = hist(p)
        if len(hs) < 3:
            return None
        md = MIN.get(pid, {})
        mu_obs = [md[d]['min'] for d, _ in hs if d in md and md[d].get('st') and md[d]['min'] >= 45]
        mu = sum(mu_obs) / len(mu_obs) if len(mu_obs) >= 3 else MU.get(p['pos'], 80)
        form_w = form_s = 0.0
        known = 0
        for k, (d, x) in enumerate(reversed(hs[-15:])):
            w = math.exp(-0.13 * k)
            m = md.get(d) if d else None
            if m is not None:
                if m['min'] < 45:
                    continue  # short cameo: no information about a full game
                x = x * min(1.4, max(0.85, mu / m['min']))  # scale to a typical start
                known += 1
            elif x < 15:
                w *= 0.3  # probably a cameo (no minutes data for that day)
            form_w += w
            form_s += w * x
        form = form_s / form_w if form_w else None
        base = L40.get(pid)
        if base is None:
            v = [x for _, x in hs[-40:]]
            base = sum(v) / len(v)
        sk = base if form is None else 0.65 * base + 0.35 * form
        return {'sk': sk, 'n': len(hs), 'mu': mu, 'known': known}

    SK = {pid: x for pid in info if (x := skill(pid))}
    posmean = {}
    for pos in MU:
        v = [SK[i]['sk'] for i in SK if players[i]['pos'] == pos]
        posmean[pos] = sum(v) / len(v) if v else 80

    def startrate(pid):
        md = MIN.get(pid, {})
        r = [m for d, m in sorted(md.items())[-8:]]
        if len(r) >= 3:
            return sum(1 for m in r if m.get('st')) / len(r), r
        return None, r

    last_ko = max((f['ko'] for f in info.values()), default=now)

    def proj2(pid):
        p, f, x = players[pid], info.get(pid), SK.get(pid)
        if not f or not x or pid not in S:
            return None
        pos = p['pos']
        K = 6
        sk = x['n'] / (x['n'] + K) * x['sk'] + K / (x['n'] + K) * posmean[pos]
        why = []
        t = st.get(pid)
        if t and t.get('next') and t['next'] != '-' and ko_dt(t['next']) and abs((ko_dt(t['next']) - f['ko']).total_seconds()) > 6 * 3600:
            t = None
        l = LP.get(pid)
        if l:
            lm = LM.get(l.get('k'), {})
            if not lm.get('ko') or not ko_dt(lm['ko']) or abs((ko_dt(lm['ko']) - f['ko']).total_seconds()) > 3 * 3600:
                l = None
        mu = x['mu']
        if l:
            lab = l.get('l')
            p_start, p_sub = (1.0, 0) if lab == 'xi' else (0.0, 0.55 if lab == 'bench' else 0)
            why.append({'xi': 'in starting XI', 'bench': 'on the bench'}.get(lab, 'not in squad'))
        else:
            health = 0 if (t and t.get('s') in OUTS) else PSTART.get((t or {}).get('p'), 0.85)
            rate, _ = startrate(pid)
            sdf = SPR.get(pid)
            if rate is not None:  # our own start history (not status-aware) x health from status
                p_start = health * rate
            elif sdf not in (None, 0):  # SDF starter probability already includes injuries/rotation
                p_start = min(health, sdf) if health < 0.6 else sdf
            else:
                p_start = health * 0.85
            p_start = max(0.0, min(1.0, p_start))
            p_sub = 0.5 if health > 0 else 0
            if health == 0:
                why.append(t['s'])
            elif p_start < 0.7:
                why.append(f'{round(p_start*100)}% to start')
            # late, uncertain player: fewer replacements left if he drops out -> extra penalty
            if 0.3 < p_start < 0.8 and f['ko'] >= last_ko - timedelta(hours=3):
                p_start *= p_start
        x_min = p_start * mu + (1 - p_start) * p_sub * 18
        # sport.fun: result bonus full from 45 min, half for 15-44 min; clean sheet needs 45+ min
        p45 = p_start * (0.98 if pos == 'GK' else 0.93) + (1 - p_start) * p_sub * 0.04
        p15 = p_start * (0.02 if pos == 'GK' else 0.06) + (1 - p_start) * p_sub * 0.55
        p_res = p45 + 0.5 * p15
        RBW, RBD = RB.get(pid, [20, 10])
        dr = dc = dg = dx = 0
        o = OP.get(pid)
        if o:
            om = OM.get(o.get('k'), {})
            if not om.get('ko') or not ko_dt(om['ko']) or abs((ko_dt(om['ko']) - f['ko']).total_seconds()) > 3 * 3600:
                o = None
        if o:
            w, d, lo_ = o['w'] / 100, o['d'] / 100, o['l'] / 100
            home = f['h']
            lh, la = fit(lo_ if home == 0 else w, d)
            lt, lop = (la, lh) if home == 0 else (lh, la)
            dr = (w * RBW + d * RBD) - (0.45 * RBW + 0.27 * RBD)  # competition-specific result bonus vs a normal fixture
            dc = (math.exp(-lop) - CS0) * CSV.get(pos, 0)
            dx = -(ec(lop) - ec(LO0)) * PEN.get(pos, 0)
            n = [s_ for _, s_ in hist(p)]
            c = (60 * tot(p, 'g') + 30 * tot(p, 'a')) / max(1, len(n))  # goal 60, assist 30
            dg = c * (lt / LT0 - 1)
        ha = 1.04 if f['h'] == 1 else 0.96 if f['h'] == 0 else 1
        scale = x_min / mu if mu else 0
        v = max(0, sk * ha * scale + dg * scale + p_res * dr + p45 * (dx + dc))
        return {'v': round(v, 1), 'sal': S[pid], 'why': why, 'win': o['w'] if o else None, 'xmin': round(x_min), 'known': x['known']}

    P1 = {pid: x for pid in info if (x := proj(pid))}
    P = {pid: x for pid in info if (x := proj2(pid))}  # v2 drives the picks; v1 kept for comparison
    locked = lambda pid: info.get(pid) and info[pid]['ko'] <= now

    # ---- previous picks of the same round
    keep = []  # (pid, slot, v) locked members
    pcap = None
    if prev and prev.get('round') == rid:
        for e in prev.get('five', []):
            if locked(e['id']):
                keep.append((e['id'], e['slot'], e['v']))
        if prev.get('cap') and locked(prev['cap']):
            pcap = prev['cap']
    keep_ids = {k[0] for k in keep}
    used_slots = {k[1] for k in keep}
    free_slots = [s for s in SLOTS if s not in used_slots]
    sal_used = sum(S.get(k[0], 0) for k in keep)
    clubs = {}
    for k in keep:
        c = team(players[k[0]])
        clubs[c] = clubs.get(c, 0) + 1

    cand = [pid for pid, x in P.items() if not locked(pid) and x['v'] > 0 and pid not in keep_ids]

    def pool(slot):
        if slot == 'WILD':
            L = [c for c in cand if players[c]['pos'] != 'GK']
            return sorted(L, key=lambda c: -P[c]['v'])[:40]
        return sorted([c for c in cand if players[c]['pos'] == slot], key=lambda c: -P[c]['v'])[:12]

    pools = [pool(s) for s in free_slots]
    best = [None, -1]
    keep_v = [k[2] for k in keep]

    def rec(i, chosen, sal_, cl):
        if i == len(free_slots):
            vals = keep_v + [P[c]['v'] for c in chosen]
            if pcap:
                capv = next(k[2] for k in keep if k[0] == pcap)
            else:
                capv = max([P[c]['v'] for c in chosen] or [0])
            t = sum(vals) + 0.5 * capv
            if t > best[1]:
                best[0], best[1] = list(chosen), t
            return
        for c in pools[i]:
            if c in chosen:
                continue
            s2 = sal_ + P[c]['sal']
            if s2 > 100:
                continue
            cc = team(players[c])
            if cl.get(cc, 0) >= 2:
                continue
            # upper bound prune
            rest = sum((P[pools[j][0]]['v'] if pools[j] else 0) for j in range(i + 1, len(free_slots)))
            if best[0] is not None and sum(keep_v) + sum(P[x]['v'] for x in chosen) + P[c]['v'] + rest + 0.5 * max(keep_v + [P[c]['v'], rest]) < best[1]:
                continue
            cl[cc] = cl.get(cc, 0) + 1
            chosen.append(c)
            rec(i + 1, chosen, s2, cl)
            chosen.pop()
            cl[cc] -= 1

    rec(0, [], sal_used, dict(clubs))
    if best[0] is None:
        print('no valid five')
        json.dump(prev or {}, open(out_p, 'w'))
        return

    five = [{'id': k[0], 'slot': k[1], 'v': k[2], 'locked': True} for k in keep]
    for s, c in zip(free_slots, best[0]):
        five.append({'id': c, 'slot': s, 'v': P[c]['v'], 'locked': False})
    five.sort(key=lambda e: SLOTS.index(e['slot']))
    for e in five:
        f = info[e['id']]
        e.update({'sal': S.get(e['id']), 'team': team(players[e['id']]), 'nt': nt, 'opp': f['opp'], 'h': f['h'], 'ko': f['kos'],
                  'win': (P.get(e['id']) or {}).get('win'), 'why': (P.get(e['id']) or {}).get('why', [])})
    cap = pcap or max([e for e in five if not e['locked']], key=lambda e: e['v'])['id']
    total = round(sum(e['v'] for e in five) + 0.5 * next(e['v'] for e in five if e['id'] == cap), 1)

    # ---- alternative full fives (rows 2-5): next best lineups from players not used yet (unlocked only)
    def solve(cands):
        pl = [sorted([c for c in cands if players[c]['pos'] == sl], key=lambda c: -P[c]['v'])[:10] for sl in SLOTS[:4]]
        pl.append(sorted([c for c in cands if players[c]['pos'] != 'GK'], key=lambda c: -P[c]['v'])[:30])
        bb = [None, -1]
        def r2(i, ch, sal_, cl):
            if i == 5:
                vals = [P[c]['v'] for c in ch]
                t = sum(vals) + 0.5 * max(vals)
                if t > bb[1]:
                    bb[0], bb[1] = list(ch), t
                return
            for c in pl[i]:
                if c in ch or sal_ + P[c]['sal'] > 100:
                    continue
                cc = team(players[c])
                if cl.get(cc, 0) >= 2:
                    continue
                rest = sum((pl[j][0] and P[pl[j][0]]['v']) if pl[j] else 0 for j in range(i + 1, 5))
                if bb[0] is not None and sum(P[x]['v'] for x in ch) + P[c]['v'] + rest + 0.5 * max([P[x]['v'] for x in ch] + [P[c]['v'], rest]) < bb[1]:
                    continue
                cl[cc] = cl.get(cc, 0) + 1; ch.append(c)
                r2(i + 1, ch, sal_ + P[c]['sal'], cl)
                ch.pop(); cl[cc] -= 1
        r2(0, [], 0, {})
        return bb
    alts, taken = [], {e['id'] for e in five}
    for _ in range(4):
        cs = [c for c in cand if c not in taken]
        bb = solve(cs)
        if not bb[0]:
            break
        row = []
        for sl, c in zip(SLOTS, bb[0]):
            f = info[c]
            row.append({'id': c, 'slot': sl, 'v': P[c]['v'], 'sal': S.get(c), 'opp': f['opp'], 'h': f['h'], 'ko': f['kos']})
            taken.add(c)
        acap = max(row, key=lambda e: e['v'])['id']
        alts.append({'five': row, 'cap': acap, 'tot': round(bb[1], 1), 'sal': sum(e['sal'] or 0 for e in row)})

    # ---- change log
    log = list(prev.get('log', [])) if prev and prev.get('round') == rid else []
    stamp = now.strftime('%d %b %H:%M')
    name = lambda pid: players[pid]['name']
    old = {e['id'] for e in prev.get('five', [])} if prev and prev.get('round') == rid else set()
    new = {e['id'] for e in five}
    if not old:
        log.append({'t': stamp, 'msg': 'First picks for this round'})
    else:
        outs, ins = sorted(old - new), sorted(new - old)
        for o in outs:
            x = P.get(o)
            reason = ', '.join(x['why']) if x and x['why'] else 'better option found'
            log.append({'t': stamp, 'msg': f'{name(o)} out ({reason})'})
        for i_ in ins:
            log.append({'t': stamp, 'msg': f'{name(i_)} in'})
        if prev.get('cap') != cap:
            log.append({'t': stamp, 'msg': f'Captain: {name(cap)}'})
    # ---- prediction archive for model evaluation: last value before each player's kick-off (ours + SDF)
    SP = (sal or {}).get('sp', {})
    pred = {k: dict(v) for k, v in prev.get('pred', {}).items()} if prev and prev.get('round') == rid else {}
    for pid in info:
        if locked(pid):
            if pid in pred:  # prediction frozen at kick-off; only fill in display fields
                pred[pid].update({'opp': info[pid]['opp'], 'h': info[pid]['h'], 'sal': S.get(pid)})
            continue
        x = P.get(pid)
        pred[pid] = {'v': x['v'] if x else 0, 'v1': (P1.get(pid) or {}).get('v', 0), 'sp': SP.get(pid), 'xmin': (x or {}).get('xmin'), 'ko': info[pid]['kos'], 'opp': info[pid]['opp'], 'h': info[pid]['h'], 'sal': S.get(pid)}
    res = {'round': rid, 'rname': rid.split('|')[1], 'from': win[0].strftime('%Y-%m-%d'), 'to': (win[1] - timedelta(days=1)).strftime('%Y-%m-%d'),
           'updated': now.strftime('%Y-%m-%d %H:%M'), 'five': five, 'cap': cap, 'tot': total,
           'fn': {e['id']: name(e['id']) for e in five}, 'sal': sum(e['sal'] or 0 for e in five), 'log': log[-30:], 'pred': pred, 'alts': alts, 'model': 'v2', 'mdays': len({d for m in MIN.values() for d in m})}
    changed = json.dumps({k: res[k] for k in ('round', 'five', 'cap', 'pred', 'alts')}, sort_keys=True) != json.dumps({k: (prev or {}).get(k) for k in ('round', 'five', 'cap', 'pred', 'alts')}, sort_keys=True)
    json.dump(res, open(out_p, 'w'), ensure_ascii=False)
    print('round', rid, 'five', [(name(e['id']), e['slot'], e['v'], e['locked']) for e in five], 'cap', name(cap), 'tot', total, 'changed', changed)
    import os
    if os.environ.get('GITHUB_OUTPUT'):
        open(os.environ['GITHUB_OUTPUT'], 'a').write(f"changed={'true' if changed else 'false'}\n")


if __name__ == '__main__':
    main()
