#!/usr/bin/env python3
"""Archiwum danych do pozniejszej analizy (dopisywane, nigdy nadpisywane).
  history.py odds    odds.json    odds-history.jsonl
  history.py lineups lineups.json lineups-history.jsonl
odds:    wiersz {t,k,m,ko,w,d,l,vol,src} gdy zmienily sie szanse meczu (+ pierwszy odczyt). Ostatni wiersz przed ko = closing line.
lineups: jeden wiersz na mecz {t,k,m,ko,fid,src,xi:[[id,imie]],bench:[[id,imie]]} przy pierwszym znalezieniu skladu.
Wyniki meczow i punkty zawodnikow zostaja w dashboard.html (laczyc po k = 'data godz|klub')."""
import sys,os,json,re
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rows(path):
    out=[]
    if os.path.exists(path):
        for l in open(path,encoding='utf-8'):
            l=l.strip()
            if l:
                try:out.append(json.loads(l))
                except Exception:pass
    return out
def names():
    s=open(os.path.join(ROOT,'dashboard.html'),encoding='utf-8').read()
    d=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',s,re.S).group(1))
    return {str(p['id']):p.get('name') or p.get('n') or '' for p in d['players']}
def add_odds(cur,old):
    last={}
    for r in old:last[r['k']]=r
    new=[]
    t=cur.get('updated') or ''
    for k,m in (cur.get('matches') or {}).items():
        l=last.get(k)
        if l and (l['w'],l['d'],l['l'])==(m['w'],m['d'],m['l']):continue
        new.append({'t':t,'k':k,'m':m.get('m'),'ko':m.get('ko'),'w':m['w'],'d':m['d'],'l':m['l'],'vol':m.get('vol'),'src':'polymarket'})
    return new
def add_lineups(cur,old):
    done={r['k'] for r in old}
    nm=names();new=[]
    for k,m in (cur.get('matches') or {}).items():
        if not m.get('found') or k in done:continue
        xi=[];bn=[]
        for pid,v in (cur.get('players') or {}).items():
            if v.get('k')!=k:continue
            (xi if v.get('l')=='xi' else bn if v.get('l')=='bench' else []).append([pid,nm.get(pid,'')])
        new.append({'t':m.get('last'),'k':k,'m':m.get('m'),'ko':m.get('ko'),'fid':m.get('fid'),'src':m.get('src'),'xi':xi,'bench':bn})
    return new
def main():
    kind,src,dst=sys.argv[1:4]
    cur=json.load(open(src,encoding='utf-8'))
    old=rows(dst)
    new={'odds':add_odds,'lineups':add_lineups}[kind](cur,old)
    if new:
        with open(dst,'a',encoding='utf-8') as f:
            for r in new:f.write(json.dumps(r,separators=(',',':'),ensure_ascii=False)+'\n')
    print(kind,'nowe wiersze:',len(new),'| razem:',len(old)+len(new))
    go=os.environ.get('GITHUB_OUTPUT')
    if go:open(go,'a').write('hchanged=%s\n'%('true' if new else 'false'))
if __name__=='__main__':main()
