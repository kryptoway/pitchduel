#!/usr/bin/env python3
"""Sprawdza SKLADY przed meczem dla naszych zawodnikow i zapisuje lineups.json.
Uzycie: lineups.py prev.json out.json   (klucz w env API_FOOTBALL_KEY, opcjonalnie LINEUP_LIMIT)
Dla kazdego meczu z status.json (pole next/m) w oknie [start meczu - 70 min, start - 10 min] pytamy zrodla
co ~10 minut, az sklady beda opublikowane. Wynik per zawodnik: xi (wyjsciowa 11), bench (lawka), out (poza kadra meczowa).
Zrodla (kolejnosc = priorytet; pierwsze ktore zwroci sklad wygrywa): LINEUP_SOURCES=apif[,espn]  (domyslnie apif).
espn = publiczny, nieoficjalny JSON ESPN - eksperymentalny, wlaczaj dopiero po tescie w Actions."""
import json,os,re,sys,unicodedata,urllib.parse,urllib.request,datetime as dt
from zoneinfo import ZoneInfo
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));TZ=ZoneInfo('Europe/Warsaw')
LIMIT=int(os.environ.get('LINEUP_LIMIT','40'))   # dzienny bezpiecznik (limit planu Free: 100)
BEFORE=70;STOP=2;KEEP=185;EVERY=10             # minuty: pytamy od 70 do 10 min przed startem, co ok. 10 min
ESPN={'La Liga':'esp.1','Premier League':'eng.1','Bundesliga':'ger.1','Serie A':'ita.1','Ligue 1':'fra.1',
      'DFB-Pokal':'ger.dfb_pokal','Coppa Italia':'ita.coppa_italia','Champions League':'uefa.champions','UEFA Champions League':'uefa.champions'}
ALIAS={'ACM':['ac milan','milan'],'ARS':['arsenal'],'ATH':['athletic club','athletic bilbao'],
'ATM':['atletico madrid','atletico de madrid'],'B04':['bayer leverkusen','bayer 04 leverkusen'],
'BAR':['barcelona','fc barcelona'],'BET':['real betis','betis'],'BOU':['bournemouth','afc bournemouth'],
'BVB':['borussia dortmund','dortmund'],'CHE':['chelsea'],'COM':['como','como 1907'],
'CRY':['crystal palace'],'EVE':['everton'],'FCB':['bayern munich','bayern munchen','bayern'],
'INT':['inter','inter milan','internazionale'],'IPS':['ipswich','ipswich town'],'JUV':['juventus'],
'LEE':['leeds','leeds united'],'LIV':['liverpool'],'MCI':['manchester city'],
'MUN':['manchester united'],'NAP':['napoli','ssc napoli'],'NEW':['newcastle','newcastle united'],
'NFO':['nottingham forest'],'OM':['marseille','olympique marseille'],
'PSG':['paris saint germain','paris saint germain fc','psg'],'RMD':['real madrid'],'ROM':['as roma','roma'],
'SGE':['eintracht frankfurt'],'STU':['vfb stuttgart','stuttgart'],'TOT':['tottenham','tottenham hotspur']}
def norm(s):
    s=str(s or '').lower()
    for a,b in (('ø','o'),('æ','ae'),('ł','l'),('ß','ss'),('đ','d'),('ı','i')):s=s.replace(a,b)
    s=unicodedata.normalize('NFKD',s);s=''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+',' ',s).strip()
A2C={norm(a):c for c,al in ALIAS.items() for a in al}
def team_code(name):return A2C.get(norm(name))
def name_match(api,ours):
    a,o=norm(api).split(),norm(ours).split()
    if not a or not o:return False
    if a==o:return True
    if len(a)>len(o) and a[-len(o):]==o:return True       # "t alexander arnold" ~ "alexander arnold"
    if len(a)>=2 and len(o)>=2 and a[-1]==o[-1] and a[0][0]==o[0][0]:return True   # "l martinez" ~ "lautaro martinez"
    if len(a)==1 and a[0] in o:return True                 # "gabriel" ~ "gabriel magalhaes"
    if len(o)==1 and a[-1]==o[0]:return True               # "l diaz" ~ "diaz"
    return False
def load_players():
    s=open(os.path.join(ROOT,'dashboard.html'),encoding='utf-8').read()
    d=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',s,re.S).group(1))
    by={}
    for p in d['players']:by.setdefault(p['club'],[]).append(p)
    return by
def api(path,**q):
    u='https://v3.football.api-sports.io'+path+('?'+urllib.parse.urlencode(q) if q else '')
    r=urllib.request.urlopen(urllib.request.Request(u,headers={'x-apisports-key':os.environ['API_FOOTBALL_KEY']}),timeout=30)
    return json.load(r)
def on_pitch(st,events):
    on=set(st['xi'])
    for e in sorted(events or [],key=lambda e:((e['time'].get('elapsed') or 0),(e['time'].get('extra') or 0))):
        pid=(e.get('player') or {}).get('id');t=e.get('type');d=e.get('detail') or ''
        if t=='subst':
            aid=(e.get('assist') or {}).get('id')
            if pid:on.discard(pid)
            if aid:on.add(aid)
        elif t=='Card' and d in('Red Card','Second Yellow card') and pid:on.discard(pid)
    return on
def espn(path):
    r=urllib.request.urlopen('https://site.api.espn.com/apis/site/v2/sports/soccer/'+path,timeout=30);return json.load(r)
def parse_ko(s):
    if not re.match(r'\d{4}-\d\d-\d\d \d\d:\d\d',s or ''):return None
    return dt.datetime.strptime(s[:16],'%Y-%m-%d %H:%M').replace(tzinfo=TZ)
def split_teams(m):
    p=re.split(r'\s+v(?:s)?\.?\s+',m or '',maxsplit=1)
    return (p[0].strip(),p[1].strip()) if len(p)==2 else (None,None)
def same_team(a,b):
    if not a or not b:return False
    ca,cb=team_code(a),team_code(b)
    if ca and cb:return ca==cb
    na,nb=norm(a),norm(b);return bool(na and nb and (na==nb or na in nb or nb in na))
def label_players(entries,club_players):
    """entries: {'xi':[names],'bench':[names]} dla jednej druzyny -> {our_id: 'xi'|'bench'|'out'} (niejednoznaczne pomijamy)"""
    res={}
    for p in club_players:
        hit=[('xi',n) for n in entries['xi'] if name_match(n,p['name'])]+[('bench',n) for n in entries['bench'] if name_match(n,p['name'])]
        if len(hit)==1:res[str(p['id'])]=hit[0][0]
        elif not hit:
            sur=norm(p['name']).split()[-1] if norm(p['name']) else ''
            allnames=[norm(n) for n in entries['xi']+entries['bench']]
            if len(entries['xi'])>=9 and len(entries['bench'])>=3 and not any(sur and sur in n for n in allnames):res[str(p['id'])]='out'   # 'out' tylko gdy pewne (brak nawet nazwiska)
    return res
def src_apif(match,by,state,call):
    """Zwraca (lineup|None, wywolania). lineup = {club_code: {'xi':[..],'bench':[..]}}"""
    ko=match['ko'];day=ko.astimezone(dt.timezone.utc).strftime('%Y-%m-%d');used=0
    fx=state.setdefault('fx',{})
    if match['fid'] is None:
        if day not in fx:fx[day]=[{'id':f['fixture']['id'],'h':f['teams']['home']['name'],'a':f['teams']['away']['name']} for f in (call('/fixtures',date=day).get('response') or [])];used+=1
        for f in fx[day]:
            if same_team(f['h'],match['h']) and same_team(f['a'],match['a']):
                match['fid']=str(f['id']);break
        if match['fid'] is None:return None,used
    r=call('/fixtures/lineups',fixture=match['fid']).get('response') or [];used+=1
    out={}
    for t in r:
        code=team_code(t['team']['name']) or ''
        if not code:continue
        out[code]={'xi':[x['player']['name'] for x in t.get('startXI') or []],'bench':[x['player']['name'] for x in t.get('substitutes') or []]}
    return (out if out and any(v['xi'] for v in out.values()) else None),used
def src_espn(match,by,state,call=None):
    slug=ESPN.get(match.get('comp') or '');
    if not slug:return None,0
    day=match['ko'].astimezone(dt.timezone.utc).strftime('%Y%m%d');used=0
    sb=espn(f'{slug}/scoreboard?dates={day}');used+=1;eid=None
    for e in sb.get('events') or []:
        names=[c['team']['displayName'] for c in e['competitions'][0]['competitors']]
        if any(same_team(n,match['h']) for n in names) and any(same_team(n,match['a']) for n in names):eid=e['id'];break
    if not eid:return None,used
    sm=espn(f'{slug}/summary?event={eid}');used+=1;out={}
    for t in sm.get('rosters') or []:
        code=team_code((t.get('team') or {}).get('displayName'))
        if not code:continue
        ro=t.get('roster') or []
        xi=[x['athlete']['displayName'] for x in ro if x.get('starter')];be=[x['athlete']['displayName'] for x in ro if not x.get('starter')]
        out[code]={'xi':xi,'bench':be}
    return (out if out and any(v['xi'] for v in out.values()) else None),used
SOURCES={'apif':src_apif,'espn':src_espn}
def run(prev,now,call=api,sources=None):
    sources=sources or [s for s in os.environ.get('LINEUP_SOURCES','apif').split(',') if s in SOURCES]
    try:st=json.load(open(os.path.join(ROOT,'status.json')))['players']
    except Exception:st={}
    by=load_players()
    out={'matches':{},'players':{},'calls':prev.get('calls') or {},'fx':prev.get('fx') or {}}
    day=now.astimezone(dt.timezone.utc).strftime('%Y-%m-%d')
    if out['calls'].get('d')!=day:out['calls']={'d':day,'n':0};out['fx']={}
    # mecze z status.json
    games={}
    for pid,v in st.items():
        ko=parse_ko(v.get('next'));h,a=split_teams(v.get('m'))
        if not ko or not h:continue
        k=f"{v['next'][:16]}|{norm(h)}|{norm(a)}"
        g=games.setdefault(k,{'ko':ko,'h':h,'a':a,'comp':v.get('comp'),'ids':[]});g['ids'].append(pid)
    pm=prev.get('matches') or {};pp=prev.get('players') or {}
    for k,g in games.items():
        old=pm.get(k) or {};g['fid']=old.get('fid');m={'m':f"{g['h']} v {g['a']}",'ko':g['ko'].strftime('%Y-%m-%d %H:%M'),'fid':g['fid'],'found':bool(old.get('found')),'last':old.get('last')}
        start=g['ko']-dt.timedelta(minutes=BEFORE);end=g['ko']-dt.timedelta(minutes=STOP)
        if old.get('found'):                       # zachowaj wynik, dopoki mecz trwa
            m.update({k2:old[k2] for k2 in('src','at') if k2 in old});out['matches'][k]=m
            for pid,x in pp.items():
                if x.get('k')==k:out['players'][pid]=x
            continue
        if not(start<=now<=end):
            if now<g['ko']+dt.timedelta(minutes=KEEP) and old:out['matches'][k]=m
            continue
        last=dt.datetime.fromisoformat(old['last']) if old.get('last') else None
        gap=EVERY*2 if (old.get('miss') or 0)>=2 else EVERY   # mecz 2x nieznany w API: rzadziej (oszczedza limit)
        if last and (now-last).total_seconds()<gap*60-90:out['matches'][k]=m;continue
        m['last']=now.isoformat(timespec='seconds')
        lineup=None;src=None
        for s in sources:
            if s=='apif' and out['calls']['n']>=LIMIT:continue   # limit API: przechodzimy do zapasowego zrodla
            def c(*a,**kw):
                return call(*a,**kw)
            try:lineup,used=SOURCES[s](g,by,out,c)
            except Exception as e:print('zrodlo',s,'blad:',e);lineup,used=None,1
            out['calls']['n']+=used if s=='apif' else 0
            if lineup:src=s;break
        m['fid']=g['fid']
        if not g['fid'] and 'apif' in sources and out['calls']['n']<LIMIT:m['miss']=(old.get('miss') or 0)+1
        if lineup:
            m['found']=True;m['src']=src;m['at']=now.astimezone(TZ).strftime('%H:%M')
            for code,ent in lineup.items():
                for pid,lab in label_players(ent,[p for p in by.get(code,[]) if str(p['id']) in g['ids']]).items():
                    out['players'][pid]={'l':lab,'k':k}
        out['matches'][k]=m
    return out
def main():
    prev={}
    try:prev=json.load(open(sys.argv[1]))
    except Exception:pass
    now=dt.datetime.now(dt.timezone.utc)
    res=run(prev,now);res['updated']=now.strftime('%Y-%m-%dT%H:%M:%SZ')
    key=lambda d:json.dumps({k:d.get(k) for k in('matches','players')},sort_keys=True)
    changed=key(res)!=key(prev)
    json.dump(res,open(sys.argv[2],'w'),separators=(',',':'),ensure_ascii=False)
    print('mecze:',len(res['matches']),'| ze skladem:',sum(1 for m in res['matches'].values() if m.get('found')),'| zawodnicy:',len(res['players']),'| wywolania dzis:',res['calls']['n'])
    go=os.environ.get('GITHUB_OUTPUT')
    if go:open(go,'a').write('changed=%s\n'%('true' if changed else 'false'))
if __name__=='__main__':main()
