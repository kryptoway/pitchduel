#!/usr/bin/env python3
"""Przetwarza paczki z panelu admin.html: admin/inbox/*.json -> dashboard.html, pairs.json (ocena), log w admin/done/.
Paczka: {"id":"...","ops":[{"type":"round"|"results"|"cards", ...dane jak dla add_round.py / add_results.py / add_cards.py}]}
Kazdy etap to istniejace, przetestowane narzedzie; blad jednej operacji zatrzymuje paczke (poprzednie etapy zostaja)."""
import glob, json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = lambda n: os.path.join(ROOT, 'tools', n)
def run(args):
    r = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True); return r.returncode, (r.stdout + r.stderr).strip()
os.makedirs(os.path.join(ROOT, 'admin', 'done'), exist_ok=True)
for f in sorted(glob.glob(os.path.join(ROOT, 'admin', 'inbox', '*.json'))):
    name = os.path.splitext(os.path.basename(f))[0]; log = []; ok = True
    try:
        pk = json.load(open(f, encoding='utf-8')); ops = pk['ops']
    except Exception as e: ops = []; ok = False; log.append(f'zla paczka: {e}')
    for i, op in enumerate(ops):
        t = op.get('type'); tool = {'round': 'add_round.py', 'results': 'add_results.py', 'cards': 'add_cards.py'}.get(t)
        if not tool: ok = False; log.append(f'#{i+1}: nieznany typ {t!r}'); break
        body = {k: v for k, v in op.items() if k != 'type'}
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as tf: json.dump(body, tf, ensure_ascii=False)
        code, out = run([T(tool), tf.name, '--write']); os.unlink(tf.name)
        log.append(f'#{i+1} {t}: ' + out[-900:])
        if code: ok = False; break
    if ok:
        for a in (['grade.py', '--write'], ['refresh_pairs.py'], ['archive_month.py'], ['check.py']):
            code, out = run([T(a[0])] + a[1:]); log.append(f'{a[0]}: ' + out[-500:])
            if a[0] == 'check.py' and 'Uwag: 0' not in out: log.append('UWAGA: check.py zglasza uwagi'); 
    open(os.path.join(ROOT, 'admin', 'done', name + '.log'), 'w', encoding='utf-8').write(('OK' if ok else 'ERROR') + '\n' + '\n'.join(log) + '\n')
    os.remove(f); print(name, 'OK' if ok else 'ERROR')
