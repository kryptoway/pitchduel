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
    if not n or 'espanyol' in n:return None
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
PAGES=int(os.environ.get('ODDS_PAGES','15'));PAGE=100
FOOT={'epl','lal','bun','fl1','sea','ucl','uel','uecl','dfb','cde','itc','fac','efl','cdr','mls','ere','por','tur'}  # kody sportow Polymarket (zapas, gdy brak tagu 'soccer')
BAD=re.compile(r'\b(?:half|both|spreads?|totals?|over|under|exact|scores?|goals?|corners?|cards?|handicap|btts|1h|2h)\b|o/u',re.I)  # cale slowa: 'Sunderland' zawiera 'under', 'Hannover' - 'over'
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
def slug_day(e):
    m=re.search(r'(\d{4}-\d{2}-\d{2})(?:-[a-z0-9]+)?$',str(e.get('slug') or ''))
    try:return dt.date.fromisoformat(m.group(1)) if m else None
    except Exception:return None
def time_ok(e,ko):
    """mecz pasuje czasowo: czas wydarzenia w +-36h albo data w slugu +-1 dzien (startDate bywa data utworzenia rynku)."""
    et=ev_time(e);u=ko.astimezone(dt.timezone.utc)
    if et and abs((et-u).total_seconds())<=36*3600:return True
    sd=slug_day(e)
    return bool(sd and abs((sd-u.date()).days)<=1)
def search_events(call,club,opp):
    """zapas: wyszukiwarka Polymarket dla meczu, ktorego nie bylo w listach tagow."""
    out=[]
    names=(LN.ALIAS.get(club) or [club])[:1]+(LN.ALIAS.get(opp) or [])[:1]
    for q in {' '.join(names),names[0]}:
        try:r=call('/public-search',q=q,limit_per_type=20,events_status='active')
        except Exception as e:print('szukaj',q,':',str(e)[:120]);continue
        for e in (r.get('events') if isinstance(r,dict) else None) or []:
            if not e.get('markets') and e.get('slug'):
                try:e=call('/events/slug/'+e['slug'])
                except Exception:continue
            out.append(e)
    return out
def read_event(e,club):
    """-> (p_klubu,p_remis,p_rywala,volume) albo None. club = kod naszego klubu (np. 'FCB')."""
    th,ta=ev_teams(e)
    if not th or not ta:return None
    if code_of(th)==club:other=ta
    elif code_of(ta)==club:other=th
    else:return None
    got={};vol=0.0
    for m in e.get('markets') or []:
        smt=str(m.get('sportsMarketType') or '').lower()
        if smt and smt!='moneyline':continue
        if BAD.search(m.get('groupItemTitle') or '') or BAD.search(m.get('question') or ''):continue
        p=yes_price(m)
        if p is None:continue
        q=(m.get('groupItemTitle') or m.get('question') or '')
        subj=re.sub(r'^will\s+|\s+(win|end|beat).*$','',q,flags=re.I)
        if re.search(r'draw|tie',q,re.I):role='d'
        elif code_of(subj)==club:role='c'
        elif same_team(subj,other):role='o'
        else:continue
        got[role]=p
        try:vol+=float(m.get('volumeNum') or m.get('volume') or 0)
        except Exception:pass
    if set(got)!={'c','d','o'}:return None
    s=sum(got.values())
    if s<0.93 or s>1.12:return None           # ceny 3 wynikow musza sumowac sie do ok. 100%
    if vol<MINVOL:return None
    return got['c']/s,got['d']/s,got['o']/s,vol
def pct(ph,pd,pa):
    x=[ph*100,pd*100,pa*100];f=[int(v) for v in x];r=100-sum(f)
    for i in sorted(range(3),key=lambda i:-(x[i]-f[i]))[:r]:f[i]+=1
    return f
def load_fixtures():
    """-> (players_by_club, {club:[(ko,opp_code,home)]}) z dashboard.html - tylko mecze bez wyniku."""
    t=open(os.path.join(ROOT,'dashboard.html'),encoding='utf-8').read()
    d=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',t,re.S).group(1))
    fx={}
    for k,v in d['fx'].items():
        for club,m in v.items():
            if m.get('s') or not m.get('d') or not m.get('t'):continue
            try:ko=dt.datetime.strptime(m['d']+' '+m['t'],'%Y-%m-%d %H:%M').replace(tzinfo=LN.TZ)
            except Exception:continue
            fx.setdefault(club,[]).append((ko,m.get('o'),m.get('h')))
    by={}
    for p in d['players']:by.setdefault(p['club'],[]).append(p)
    return by,{c:sorted(v) for c,v in fx.items()}
def run(prev,now,call=get):
    by,fx=load_fixtures()
    pm=prev.get('matches') or {}
    nxt={}
    for club in by:
        up=[g for g in fx.get(club,[]) if g[0]>now-dt.timedelta(minutes=185) and g[0]<now+dt.timedelta(days=8)]
        if up:nxt[club]=up[0]
    events=[];err=None
    if any(g[0]>now for g in nxt.values()):
        try:events=fetch_events(call,soccer_tags(call))
        except Exception as e:err=str(e);print('blad API:',e)
    out={'matches':{},'players':{},'events':len(events)}
    for club,(ko,opp,home) in sorted(nxt.items()):
        k=f"{ko.strftime('%Y-%m-%d %H:%M')}|{club}"
        frozen=ko<=now;res=None;slug=None;title=None
        if not frozen:
            for src in (events,None):
                if src is None:
                    if not events:break
                    src=search_events(call,club,opp)
                for e in src:
                    if not time_ok(e,ko):continue
                    res=read_event(e,club)
                    if res:slug=e.get('slug');title=e.get('title');break
                if res:break
        if res:
            w,d,l=pct(*res[:3]);m={'m':title,'ko':ko.strftime('%Y-%m-%d %H:%M'),'w':w,'d':d,'l':l,'vol':int(res[3]),'slug':slug,'at':now.astimezone(LN.TZ).strftime('%d %b %H:%M')}
        elif pm.get(k) and any(code_of(t)==club for t in re.split(r'\s+vs\.?\s+',pm[k].get('m') or '')):m=dict(pm[k])
        else:
            if not frozen:print('brak:',club,'vs',opp,ko.strftime('%m-%d %H:%M'))
            continue
        out['matches'][k]=m
        for p in by[club]:out['players'][str(p['id'])]={'k':k,'w':m['w'],'d':m['d'],'l':m['l']}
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
