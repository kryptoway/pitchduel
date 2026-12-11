#!/usr/bin/env python3
"""Pobiera salary zawodnikow (Picks, limit 100) z publicznego API SDF Data i zapisuje salaries.json.
Uzycie: salaries.py prev.json out.json
Mapowanie nasz id -> id zawodnika sport.fun (token na Base) jest w tools/fid_map.json.
Wynik: {"updated","src","s":{id:salary},"sp":{id:projekcja SDF}} – sp tylko do porownania z nasza projekcja.
Salary z tools/salary_override.json (sport.fun, biezacy turniej) ma pierwszenstwo do daty 'until'.
Jesli SDF nie odpowiada, zostaje poprzedni plik (changed=false)."""
import json,os,sys,urllib.request,datetime as dt
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL=os.environ.get('SALARY_URL','https://sdf-data.com/api/players')
def out(k,v):
    p=os.environ.get('GITHUB_OUTPUT')
    if p:open(p,'a').write(f'{k}={v}\n')
def main():
    prev_p,out_p=sys.argv[1],sys.argv[2]
    try:prev=json.load(open(prev_p))
    except Exception:prev={}
    fid=json.load(open(os.path.join(ROOT,'tools','fid_map.json')))
    try:
        r=urllib.request.urlopen(urllib.request.Request(URL,headers={'User-Agent':'PitchDuel-dashboard (+https://kryptoway.github.io/pitchduel/)','Accept':'application/json'}),timeout=40)
        d=json.load(r)
    except Exception as e:
        print('SDF fetch failed:',e);json.dump(prev,open(out_p,'w'));out('changed','false');return
    arr=d if isinstance(d,list) else [x for v in (d.values() if isinstance(d,dict) else []) for x in (v if isinstance(v,list) else [v])]
    flat=[]
    for x in arr:
        if isinstance(x,list):flat+=x
        elif isinstance(x,dict):flat.append(x)
    by={str(x.get('player_id')):x for x in flat if isinstance(x,dict) and x.get('player_id')}
    s,sp,l40,spr,rb,pr={},{},{},{},{},{}
    for our,f in fid.items():
        x=by.get(str(f))
        if not x:continue
        if x.get('salary_cost') is not None:s[our]=x['salary_cost']
        if x.get('projected_score') is not None:sp[our]=round(x['projected_score'])
        if x.get('avg_l40_club') is not None:l40[our]=x['avg_l40_club']
        if x.get('starter_probability') is not None:spr[our]=x['starter_probability']
        if x.get('current_price') is not None:pr[our]=x['current_price']
        if x.get('result_bonus_win') is not None:rb[our]=[x['result_bonus_win'],x.get('result_bonus_draw') or 0]
    if len(s)<20:
        print('too few salaries',len(s));json.dump(prev,open(out_p,'w'));out('changed','false');return
    src='SDF Data'
    try:
        ov=json.load(open(os.path.join(ROOT,'tools','salary_override.json')))
        if dt.datetime.now(dt.timezone.utc)<dt.datetime.fromisoformat(ov['until']):
            s.update({k:v for k,v in ov['s'].items()});src='sport.fun ('+ov.get('round','')+') + SDF Data'
    except FileNotFoundError:pass
    except Exception as e:print('override ignored:',e)
    res={'updated':dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),'src':src,'s':s,'sp':sp,'l40':l40,'spr':spr,'rb':rb,'pr':pr}
    changed=(prev.get('s')!=s or prev.get('sp')!=sp or prev.get('l40')!=l40 or prev.get('spr')!=spr or prev.get('rb')!=rb or prev.get('pr')!=pr)
    json.dump(res if changed else prev,open(out_p,'w'),separators=(',',':'))
    print('salaries',len(s),'changed',changed);out('changed','true' if changed else 'false')
if __name__=='__main__':main()
