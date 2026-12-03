#!/usr/bin/env python3
"""Pobiera SZACUNKI WYNIKU meczu (prawdopodobienstwa: wygrana / remis / porazka) z publicznego API Polymarket (Gamma, bez klucza)
i zapisuje odds.json.   Uzycie: odds.py prev.json out.json
Mecze bierzemy z status.json (pole next/m, tak jak w lineups.py). Dla kazdego meczu szukamy w aktywnych wydarzeniach pilkarskich
Polymarket wydarzenia o tych samych druzynach (+- ~1,5 doby od startu), czytamy ceny 3 rynkow (gospodarz / remis / goscie),
normalizujemy do 100% (usuwamy marze rynku). Po starcie meczu NIE aktualizujemy (ceny in-play to inna rzecz) - zostaje ostatni szacunek.
To nie sa porady ani zaklady - tylko prawdopodobienstwa implikowane przez rynek; w dashboardzie pokazujemy je z opisem zrodla."""
import gzip,json,os,re,sys,urllib.error,urllib.parse,urllib.request,datetime as dt
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import lineups as LN
norm,split_teams,parse_ko=LN.norm,LN.split_teams,LN.parse_ko
MINVOL=float(os.environ.get('ODDS_MINVOL','0'))   # opcjonalny prog wolumenu (USD); domyslnie 0 - przedmeczowe rynki maja male obroty, jakosc sprawdzamy spójnoscia cen
STOP={'fc','sc','ac','cf','sv','vfb','fk','afc','ssc','us','bsc','rc','ud','cd','as','the','de','1907','07','04','1899','1909','1900','1913'}
_AL=sorted(((norm(a),c) for c,al in LN.ALIAS.items() for a in al),key=lambda x:-len(x[0]))
def code_of(name):
    n=norm(name)
    if not n:return None
    for a,c in _AL:
        if re.search(r'(?<![a-z0-9])'+re.escape(a)+r'(?![a-z0-9])',n):return c
    return None
def toks(name):return {t for t in norm(name).split() if t not in STOP}
def same_team(a,b):
    if not a or not b:return False
    ca,cb=code_of(a),code_of(b)
    if ca or cb:return ca==cb
    sa,sb=toks(a),toks(b)
    return bool(sa and sb and (sa<=sb or sb<=sa))
ROOT=LN.ROOT
GAMMA='https://gamma-api.polymarket.com'
PAGES=int(os.environ.get('ODDS_PAGES','8'));PAGE=100
FOOT={'epl','lal','bun','fl1','sea','ucl','uel','uecl','dfb','cde','itc','fac','efl','cdr','mls','ere','por','tur'}  # kody sportow Polymarket (zapas, gdy brak tagu 'soccer')
BAD=re.compile(r'half|both|spread|total|over|under|exact|score|goal|corner|card|handicap|btts|1h|2h',re.I)
def get(path,**q):
    u=GAMMA+path+('?'+urllib.parse.urlencode(q) if q else '')
    h={'User-Agent':'Mozilla/5.0 (compatible; pitchduel-dashboard/1.0)','Accept':'application/json, text/plain, */*','Accept-Encoding':'gzip'}
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=30);raw=r.read()
        if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
        return json.loads(raw.decode('utf-8'))
    except urllib.error.HTTPError as e:
        body=''
        try:body=e.read().decode('utf-8','replace')[:300].replace('\n',' ')
        except Exception:pass
        raise RuntimeError(f'HTTP {e.code} {path} {q} -> {body}')
def jl(x):
    if isinstance(x,str):
        try:return json.loads(x)
        except Exception:return []
    return x or []
def soccer_tags(call):
    ids=[]
    try:
        t=call('/tags/slug/soccer');
        if t and t.get('id'):ids.append(str(t['id']))
    except Exception as e:print('tag soccer:',e)
    try:
        for sp in call('/sports') or []:
            if str(sp.get('sport','')).lower() in FOOT:
                for t in str(sp.get('tags','')).split(','):
                    t=t.strip()
                    if t and t not in ids and t!='1':ids.append(t)   # '1' = ogolny tag "Sports"
    except Exception as e:print('sports:',e)
    print('tagi:',len(ids),ids[:60])
    return ids[:60]
def fetch_events(call,tags):
    seen={};tried=[];cur=None
    for tg in tags:
        got=0
        for mode in ('events','keyset'):
            try:
                for pg in range(PAGES):
                    if mode=='events':ev=call('/events',tag_id=tg,active='true',closed='false',limit=PAGE,offset=pg*PAGE)
                    else:
                        q={'tag_id':tg,'active':'true','closed':'false','limit':PAGE}
                        if cur:q['after_cursor']=cur
                        r=call('/events/keyset',**q);ev=r.get('events') if isinstance(r,dict) else r;cur=(r or {}).get('next_cursor') if isinstance(r,dict) else None
                    if not isinstance(ev,list) or not ev:break
                    got+=len(ev)
                    for e in ev:seen[e.get('id') or e.get('slug')]=e
                    if mode=='events' and len(ev)<PAGE:break
                    if mode=='keyset' and not cur:break
                break
            except Exception as e:
                tried.append(str(e)[:260])
                cur=None
                if got:break
        print('tag',tg,'->',got,'wydarzen')
    for t in tried[:3]:print('blad:',t)
    return list(seen.values())
def ev_teams(e):
    t=e.get('title') or ''
    p=re.split(r'\s+(?:vs\.?|v|-)\s+',t,maxsplit=1)
    return (p[0].strip(),p[1].strip()) if len(p)==2 else (None,None)
def ev_time(e):
    for k in('gameStartTime','startTime','startDate','endDate'):
        v=e.get(k) or next((m.get(k) for m in e.get('markets') or [] if m.get(k)),None)
        if v:
            try:
                t=dt.datetime.fromisoformat(str(v).strip().replace('Z','+00:00').replace(' ','T'))
                return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
            except Exception:pass
    return None
def yes_price(m):
    outs=[str(o).lower() for o in jl(m.get('outcomes'))];pr=jl(m.get('outcomePrices'))
    try:
        i=outs.index('yes') if 'yes' in outs else 0
        v=float(pr[i]);return v if 0<=v<=1 else None
    except Exception:return None
def read_event(e,h,a):
    """-> (ph,pd,pa,volume) albo None. h,a = nazwy druzyn wg NASZEGO terminarza."""
    th,ta=ev_teams(e);flip=None
    if th and ta:
        if same_team(th,h) and same_team(ta,a):flip=False
        elif same_team(th,a) and same_team(ta,h):flip=True
    if flip is None:return None
    got={};vol=0.0
    for m in e.get('markets') or []:
        txt=' '.join(str(m.get(k) or '') for k in('groupItemTitle','question','sportsMarketType'))
        smt=str(m.get('sportsMarketType') or '').lower()
        if smt and smt!='moneyline':continue
        if BAD.search(m.get('groupItemTitle') or '') or BAD.search(m.get('question') or ''):continue
        p=yes_price(m)
        if p is None:continue
        q=(m.get('groupItemTitle') or m.get('question') or '')
        if re.search(r'draw|tie',q,re.I):role='d'
        elif same_team(re.sub(r'^will\s+|\s+(win|end|beat).*$','',q,flags=re.I),h):role='h'
        elif same_team(re.sub(r'^will\s+|\s+(win|end|beat).*$','',q,flags=re.I),a):role='a'
        else:continue
        got[role]=p;
        try:vol+=float(m.get('volumeNum') or m.get('volume') or 0)
        except Exception:pass
    if set(got)!={'h','d','a'}:return None
    s=sum(got.values())
    if s<0.93 or s>1.12:return None           # ceny 3 wynikow musza sumowac sie do ok. 100% (inaczej rynek nieplynny/niespojny)
    if vol<MINVOL:return None                  # zbyt cienki rynek = niewiarygodna cena
    return got['h']/s,got['d']/s,got['a']/s,vol
def pct(ph,pd,pa):
    x=[ph*100,pd*100,pa*100];f=[int(v) for v in x];r=100-sum(f)
    for i in sorted(range(3),key=lambda i:-(x[i]-f[i]))[:r]:f[i]+=1
    return f
def run(prev,now,call=get):
    try:st=json.load(open(os.path.join(ROOT,'status.json')))['players']
    except Exception:st={}
    games={}
    for pid,v in st.items():
        ko=parse_ko(v.get('next'));h,a=split_teams(v.get('m'))
        if not ko or not h:continue
        k=f"{v['next'][:16]}|{norm(h)}|{norm(a)}"
        g=games.setdefault(k,{'ko':ko,'h':h,'a':a,'ids':[]});g['ids'].append(pid)
    pm=prev.get('matches') or {}
    live=[k for k,g in games.items() if g['ko']>now-dt.timedelta(hours=1) and g['ko']<now+dt.timedelta(days=8)]
    events=[];err=None
    if any(g['ko']>now for k,g in games.items() if k in live):
        try:events=fetch_events(call,soccer_tags(call))
        except Exception as e:err=str(e);print('blad API:',e)
    out={'matches':{},'players':{},'events':len(events)}
    by=LN.load_players()
    for k in live:
        g=games[k];old=pm.get(k);frozen=g['ko']<=now
        res=None
        if not frozen:
            for e in events:
                et=ev_time(e)
                if et and abs((et-g['ko'].astimezone(dt.timezone.utc)).total_seconds())>36*3600:continue
                res=read_event(e,g['h'],g['a'])
                if res:slug=e.get('slug');break
        if res:
            h,d,a=pct(*res[:3]);m={'m':f"{g['h']} v {g['a']}",'ko':g['ko'].strftime('%Y-%m-%d %H:%M'),'h':h,'d':d,'a':a,'vol':int(res[3]),'slug':slug,'at':now.astimezone(LN.TZ).strftime('%d %b %H:%M')}
        elif old and (old.get('vol') or 0)>=MINVOL:m=dict(old)
        else:
            if not frozen:
                c=[(e.get('title') or '')[:70] for e in events if any(same_team(x,g['h']) or same_team(x,g['a']) for x in ev_teams(e) if x)][:4]
                print('brak:',f"{g['h']} v {g['a']}",'| kandydaci:',c)
                for e in events:
                    th,ta=ev_teams(e)
                    if th and ta and ((same_team(th,g['h']) and same_team(ta,g['a'])) or (same_team(th,g['a']) and same_team(ta,g['h']))) and ' - ' not in (e.get('title') or ''):
                        ms=[(str(m.get('groupItemTitle'))[:22],m.get('sportsMarketType'),m.get('outcomePrices'),m.get('volumeNum')) for m in (e.get('markets') or [])[:4]]
                        print('  diag:',e.get('title'),'| t=',ev_time(e),'| ko=',g['ko'].astimezone(dt.timezone.utc).strftime('%m-%d %H:%M'),'| keys=',{k:e.get(k) for k in('gameStartTime','startTime','startDate','endDate')},'| mk=',ms)
            continue
        out['matches'][k]=m
        for pid in g['ids']:
            club=next((p['club'] for cl,ps in by.items() for p in ps if str(p['id'])==str(pid)),None)
            if not club:continue
            home=code_of(g['h'])==club;away=code_of(g['a'])==club
            if home==away:continue
            w,l=(m['h'],m['a']) if home else (m['a'],m['h'])
            out['players'][str(pid)]={'k':k,'w':w,'d':m['d'],'l':l}
    return out
def main():
    prev={}
    try:prev=json.load(open(sys.argv[1]))
    except Exception:pass
    now=dt.datetime.now(dt.timezone.utc)
    res=run(prev,now);res['updated']=now.strftime('%Y-%m-%dT%H:%M:%SZ')
    key=lambda d:json.dumps({'m':{k:{x:y for x,y in v.items() if x!='at'} for k,v in (d.get('matches') or {}).items()},'p':d.get('players')},sort_keys=True)
    changed=key(res)!=key(prev)
    json.dump(res,open(sys.argv[2],'w'),separators=(',',':'),ensure_ascii=False)
    print('wydarzenia Polymarket:',res['events'],'| mecze z szacunkiem:',len(res['matches']),'| zawodnicy:',len(res['players']))
    go=os.environ.get('GITHUB_OUTPUT')
    if go:open(go,'a').write('changed=%s\n'%('true' if changed else 'false'))
if __name__=='__main__':main()
