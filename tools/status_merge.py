#!/usr/bin/env python3
"""Merge the AI status check (only the players it looked at) into the full status of all players.

Usage: status_merge.py <work.json> <delta.json> [repo_dir] [--write]
delta.json: {"updated":"YYYY-MM-DDTHH:MM+01:00","window":"short text",
             "players":{"<dashboard id>":{"s":..,"p":..,"ret":..,"c":..,"src":..}}}
Players not in the delta keep their previous status; next/m/comp always come from work.json.
Exit 0 = ok (written with --write), 1 = validation failed (nothing written).
"""
import json, re, sys, os

S = {'fit', 'injured', 'suspended', 'rest', 'bench', 'unavailable', 'unclear', 'played', 'nomatch'}
P = {'yes', 'likely', '50-50', 'unlikely', 'no'}
BAD = {'injured', 'suspended', 'unavailable'}
GUARD = 25


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    write = '--write' in sys.argv
    work, delta = json.load(open(args[0], encoding='utf-8')), json.load(open(args[1], encoding='utf-8'))
    repo = args[2] if len(args) > 2 else '.'
    dpath = os.path.join(repo, 'dashboard.html')
    dash = open(dpath, encoding='utf-8').read()
    m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', dash, re.S)
    D = json.loads(m.group(2))
    old = (D.get('status') or {}).get('players') or {}
    ids = {str(p['id']) for p in D['players']}
    err, out, flips = [], {}, []
    dp = delta.get('players') or {}
    for k in dp:
        if k not in ids: err.append(f'delta id {k} is not a dashboard player')
        elif not work['players'].get(k, {}).get('check'): print(f'note: {k} was not on the check list (accepted)')
    for pid in sorted(ids, key=int):
        w = work['players'].get(pid)
        if not w: err.append(f'{pid} missing in work.json'); continue
        prev = old.get(pid) or {}
        if pid in dp:
            e = {k: dp[pid].get(k) for k in ('s', 'p', 'ret', 'c', 'src')}
            e['chk'] = delta.get('updated')
            if e['s'] not in S or e['p'] not in P: err.append(f'{w["n"]}: bad s/p {e["s"]}/{e["p"]}')
            for k in ('ret', 'c', 'src'):
                if not e.get(k): err.append(f'{w["n"]}: missing {k}')
            if prev.get('s') in BAD and e['s'] == 'fit': flips.append(w['n'])
        else:
            e = {k: prev.get(k) for k in ('s', 'p', 'ret', 'c', 'src', 'chk')}
            if not e.get('s'): e.update(s='unclear', p='50-50', ret='-', c='not checked yet', src='-')
        if w['next'] == '-' and not work.get('espn_ok', True) and prev.get('next') not in (None, '-'):
            w = dict(w, next=prev['next'], m=prev.get('m', '-'), comp=prev.get('comp', '-'))   # fixture source down: keep what we had
        if w['next'] == '-':
            if e['s'] not in BAD:
                e.update(s='nomatch', p='no', ret='-', c='no match in the next 10 days', src='-')
            e.update(next='-')
        else:
            if e['s'] in ('nomatch', 'played') and pid not in dp:
                e.update(s='unclear', p='50-50', ret='-', c='not checked yet for the next match', src='-')
            e.update(next=w['next'], m=w['m'], comp=w['comp'])
        out[pid] = {k: v for k, v in e.items() if v not in (None, '')}
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d[+-]\d\d:\d\d', str(delta.get('updated', ''))): err.append('bad updated')
    if len(flips) > GUARD: err.append(f'{len(flips)} players changed from injured/suspended/unavailable to fit (guard {GUARD}): manual check needed')
    if err:
        print('VALIDATION FAILED'); print('\n'.join(err[:40])); sys.exit(1)
    ch = [(work['players'][k]['n'], (old.get(k) or {}).get('s'), v['s']) for k, v in out.items()
          if (old.get(k) or {}).get('s') != v['s'] or (old.get(k) or {}).get('p') != v.get('p')]
    new = {'updated': delta['updated'], 'window': delta.get('window', ''), 'players': out}
    print(f'OK: {len(out)} players, {len(dp)} checked now, {len(ch)} status changes')
    for c in ch[:60]: print(' ', c)
    if write:
        D['status'] = new
        raw = json.dumps(D, separators=(',', ':'), ensure_ascii=False)
        open(dpath, 'w', encoding='utf-8').write(dash[:m.start(2)] + raw + dash[m.end(2):])
        open(os.path.join(repo, 'status.json'), 'w', encoding='utf-8').write(json.dumps(new, separators=(',', ':'), ensure_ascii=False))
        print('written')


if __name__ == '__main__':
    main()
