#!/usr/bin/env python3
"""parse_ev.py EV.txt COMP ROUND OUT.json  - zamienia zdarzenia ze sport.fun na JSON dla add_results.py (gracze spoza dashboardu pomijani)"""
import re,json,sys,unicodedata
norm=lambda s:re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFKD',s.lower().replace('ø','o').replace('ł','l')) if not unicodedata.combining(c))).strip()
evf,cid,rnd,outf=sys.argv[1:5]
h=open(''+__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))),'dashboard.html')+'').read()
d=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',h,re.S).group(1))
P=d['players']; comp=[c for c in d['comps'] if c['id']==cid][0]; ri=comp['rounds'].index(rnd)
byclub={}
for p in P:
    pts=p['pts'].get(cid)
    if pts and len(pts)>ri and pts[ri] is not None: byclub.setdefault(p['club'],[]).append(p)
def find(club,name):
    n=norm(re.sub(r'^[A-ZÁ-Ž]\. ','',name))
    c=[p for p in byclub.get(club,[]) if norm(p['name'])==n or norm(p['name']).split()[-1]==n.split()[-1] or n.endswith(norm(p['name'])) or norm(p['name']).endswith(n)]
    if len(c)>1: c=[p for p in c if norm(p['name'])==n] or c
    return c
out=[];unres=set();amb=[]
for line in open(evf):
    m=re.match(r'(\w+) (\d+) - (\d+) (\w+) => ?(.*)',line.strip())
    if not m: continue
    H,hs,as_,A,ev=m.groups(); g={};a={}
    for e in filter(None,ev.split(' ; ')):
        mm=re.match(r'([ha]) \d+′ (.+?)(?: \((.+)\))?$',e); side,sc,asst=mm.groups(); club=H if side=='h' else A
        if asst=='Penalty': asst=None
        for nm,dic in ((sc,g),(asst,a)):
            if not nm: continue
            c=find(club,nm)
            if len(c)==1: dic[str(c[0]['id'])]=dic.get(str(c[0]['id']),0)+1
            elif len(c)>1: amb.append((club,nm,[x['name'] for x in c]))
            else: unres.add((club,nm))
    out.append({"home":H,"away":A,"score":f"{hs}:{as_}","goals":g,"assists":a})
json.dump({"comp":cid,"round":rnd,"matches":out},open(outf,'w'),ensure_ascii=False)
print('AMB',amb)
