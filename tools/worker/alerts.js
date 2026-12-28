// PitchDuel Telegram alerts — module for the existing Cloudflare Worker (pitchduel-bot).
// Uses the worker's KV binding PD and secret TG_BOT_TOKEN. Optional env.PRO_API (Apps Script URL).
// Merged into the worker as one file (see worker.js).
// Wire-up:
//   fetch():     if (url.pathname === '/alerts') return handleAlerts(request, env);
//   /start code: if (text.startsWith('/start link_')) return linkStart(msg, env);
//   scheduled(): ctx.waitUntil(runAlerts(env));
const RAW='https://raw.githubusercontent.com/kryptoway/pitchduel/';
const CORS={'access-control-allow-origin':'*','access-control-allow-headers':'content-type','access-control-allow-methods':'POST,OPTIONS'};
const J=(o,s=200)=>new Response(JSON.stringify(o),{status:s,headers:{'content-type':'application/json',...CORS}});
const rnd=()=>[...crypto.getRandomValues(new Uint8Array(9))].map(b=>'abcdefghjkmnpqrstuvwxyz23456789'[b%31]).join('');
const key=n=>'al:u:'+String(n).toLowerCase();

async function verify(env,nick,pin){
  const api=env.PRO_API||'https://script.google.com/macros/s/AKfycbyP1tl_PjaoxJd0mftwOnMRn8HxS7R6k-gN9fq_cgnOd_20vTiIpb5j0uDAhPRgqHSU/exec';
  try{const r=await (await fetch(api,{method:'POST',body:JSON.stringify({action:'mytrophies',nick,pin})})).json();
    return r&&r.ok&&((+((r.wallet||{}).balance))>0)?r.nick||nick:null}catch(e){return null}}
async function load(env,nick){return JSON.parse(await env.PD.get(key(nick))||'null')}
const pub=u=>({linked:!!u.chat,s:u.s,hasSquad:(u.own||[]).length>0,hasFive:!!(u.my&&u.my.ids&&u.my.ids.some(Boolean))});

export async function handleAlerts(req,env){
  if(req.method==='OPTIONS')return new Response(null,{headers:CORS});
  let b;try{b=await req.json()}catch(e){return J({ok:false},400)}
  const nick=await verify(env,String(b.nick||''),String(b.pin||''));
  if(!nick)return J({ok:false,err:'auth'},401);
  let u=await load(env,nick)||{nick,chat:null,s:{sug:false,sq:false,my:false},own:[],pool:[],my:null,last:{}};
  if(b.a==='code'){const c=rnd();await env.PD.put('al:code:'+c,nick,{expirationTtl:900});return J({ok:true,link:'https://t.me/Pitchduel_bot?start=link_'+c})}
  if(b.a==='unlink'){u.chat=null;u.s={sug:false,sq:false,my:false};await env.PD.put(key(nick),JSON.stringify(u));return J({ok:true,...pub(u)})}
  if(b.a==='save'){
    const s=b.s||u.s;
    for(const k of['sug','sq','my']){const on=!!s[k];if(on&&!u.s[k])u.last[k]=null; u.s[k]=on}   // newly enabled -> baseline silently on next run
    if(Array.isArray(b.pool))u.pool=b.pool.slice(0,400).map(x=>({id:String(x.id),pos:String(x.pos),club:String(x.club),n:String(x.n||'').slice(0,40),o:x.o?1:0,h:Math.max(0,Math.min(1,+x.h||0))}));
    if(b.my&&Array.isArray(b.my.ids))u.my={round:String(b.my.round||''),ids:b.my.ids.slice(0,5).map(x=>x?String(x):null),cap:b.my.cap?String(b.my.cap):null};
    await env.PD.put(key(nick),JSON.stringify(u));await env.PD.put('al:idx:'+String(nick).toLowerCase(),'1');
  }
  return J({ok:true,...pub(u)});
}

export async function linkStart(msg,env){          // msg = telegram message, text '/start link_<code>'
  const c=(msg.text||'').split('link_')[1]||'';const nick=await env.PD.get('al:code:'+c);
  const R=t=>({method:'sendMessage',chat_id:msg.chat.id,text:t});
  if(!nick)return R('This link expired. Open Pro Tools → Alerts and tap "Connect Telegram" again.');
  const u=await load(env,nick)||{nick,s:{sug:false,sq:false,my:false},own:[],pool:[],my:null,last:{}};
  u.chat=msg.chat.id;await env.PD.put(key(nick),JSON.stringify(u));await env.PD.put('al:idx:'+String(nick).toLowerCase(),'1');await env.PD.delete('al:code:'+c);
  return R('✅ Connected as '+nick+'. Pick your alerts in Pro Tools → Alerts.')}

async function tg(env,chat,text){return fetch('https://api.telegram.org/bot'+env.TG_BOT_TOKEN+'/sendMessage',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({chat_id:chat,text,disable_web_page_preview:true})})}
const jget=async p=>{try{const r=await fetch(RAW+p+'?t='+Date.now());return r.ok?await r.json():null}catch(e){return null}};

// ---- pure logic (also unit-tested) ----
export const sigFive=(five,cap)=>five&&five.length?[...five].map(String).sort().join(',')+'|'+String(cap||''):'';
export function bestOwn(pr,pool){
  const hasH=pool.some(x=>x.o&&x.h>0);
  const P=pool.filter(x=>x.o&&pr[x.id]&&typeof pr[x.id].v==='number'&&(!hasH||x.h>=0.015)).map(x=>({id:x.id,pos:x.pos,club:x.club,v:pr[x.id].v,sal:pr[x.id].sal||0,h:hasH?Math.min(x.h,0.1):0}));
  const by=p=>P.filter(x=>x.pos===p).sort((a,b)=>b.v-a.v).slice(0,8);const G=by('GK'),D=by('DEF'),M=by('MID'),F=by('FWD');
  if(!G.length||!D.length||!M.length||!F.length)return null;
  const out=P.filter(x=>x.pos!=='GK').sort((a,b)=>b.v-a.v).slice(0,14);const cand=[];
  for(const g of G)for(const d of D)for(const m of M)for(const f of F)for(const w of out){const t=[g,d,m,f,w];if(new Set(t.map(x=>x.id)).size<5)continue;
    if(t.reduce((a,x)=>a+x.sal,0)>100)continue;const cl={};let bad=0;t.forEach(x=>{cl[x.club]=(cl[x.club]||0)+1;if(cl[x.club]>2)bad=1});if(bad)continue;
    const cv=Math.max(...t.map(x=>x.v)),tot=t.reduce((a,x)=>a+x.v,0)+.5*cv,conv=Math.min(.3,t.reduce((a,x)=>a+x.h,0));cand.push({t,tot,conv,cap:t.find(x=>x.v===cv).id})}
  if(!cand.length)return null;const mx=Math.max(...cand.map(c=>c.tot));const best=cand.filter(c=>c.tot>=mx*.98).sort((a,b)=>(b.conv-a.conv)||(b.tot-a.tot))[0];
  return {ids:best.t.map(x=>x.id),cap:best.cap}}
const SLP=['GK','DEF','MID','FWD','WILD'];
export function suggestSwap(ids,badId,pr,pool,lu,st,now){
  const i=ids.indexOf(badId),slot=SLP[i],cur=ids.filter(x=>x&&x!==badId),by=id=>pool.find(x=>x.id===id)||{};
  const sal=cur.reduce((a,id)=>a+((pr[id]||{}).sal||0),0);
  const ok=x=>{const e=pr[x.id];if(!e||typeof e.v!=='number'||cur.includes(x.id)||x.id===badId)return false;
    if(slot==='WILD'?x.pos==='GK':x.pos!==slot)return false;
    if(e.ko&&Date.parse(e.ko.replace(' ','T')+':00+01:00')<=now)return false;
    const l=luOf(x.id,lu,pr);if(l==='bench'||l==='out')return false;
    const s=((st.players||{})[x.id]||{}).s;if(['injured','suspended','unavailable'].includes(s))return false;
    if(sal+(e.sal||0)>100)return false;
    if(cur.filter(id=>by(id).club===x.club).length>=2)return false;return true};
  const c=pool.filter(ok).sort((a,b)=>(b.o-a.o)||(pr[b.id].v-pr[a.id].v));
  const mine=c.filter(x=>x.o).sort((a,b)=>pr[b.id].v-pr[a.id].v)[0],any=c.sort((a,b)=>pr[b.id].v-pr[a.id].v)[0];
  return {mine:mine||null,any:any||null}}
const nm=(id,pr,pool)=>((pool.find(x=>x.id===id)||{}).n)||('#'+id);
const fmtFive=(ids,cap,pr,pool)=>ids.map(id=>(id===cap?'© ':'• ')+nm(id,pr,pool)+(pr[id]?' ('+pr[id].v+')':'')).join('\n');
// sklad liczy sie tylko dla NAJBLIZSZEGO meczu zawodnika (klucz meczu musi zaczynac sie od jego ko), inaczej stary sklad z poprzedniej kolejki
const luOf=(id,lu,pr)=>{const e=((lu||{}).players||{})[id],ko=((pr||{})[id]||{}).ko;return e&&ko&&String(e.k||'').startsWith(ko)?e.l:undefined};
const started=(id,pr,now)=>{const e=(pr||{})[id];return !!(e&&e.ko&&Date.parse(e.ko.replace(' ','T')+':00+01:00')<=now)};
export function myState(ids,lu,st,pr,now){return Object.fromEntries(ids.filter(Boolean).filter(id=>!started(id,pr,now)).map(id=>[id,luOf(id,lu,pr)||'—']).map(([id,l])=>[id,l+'|'+((st.players||{})[id]||{}).s]))}

export async function runAlerts(env){
  const pk=await jget('picks-data/picks.json');if(!pk||!pk.five)return;
  const lu=await jget('lineups-data/lineups.json')||{players:{}},st=await jget('main/status.json')||{players:{}};
  const pr=pk.pred||{};let cur=null;
  const list=await env.PD.list({prefix:'al:idx:'});
  for(const k of list.keys){
    const u=await load(env,k.name.slice(7));if(!u||!u.chat)continue;let dirty=false;const out=[];
    if(u.s.sug){const sg=pk.round+'#'+sigFive(pk.five.map(x=>x.id),pk.cap);
      if(u.last.sug==null){u.last.sug=sg;dirty=true}else if(u.last.sug!==sg){u.last.sug=sg;dirty=true;
        out.push('🎯 Suggested picks changed ('+pk.rname+')\n'+fmtFive(pk.five.map(x=>x.id),pk.cap,pr,Object.entries(pk.fn||{}).map(([id,n])=>({id,n})))+'\nProjected '+pk.tot)}}
    if(u.s.sq){const b=bestOwn(pr,u.pool||[]);const sg=b?pk.round+'#'+sigFive(b.ids,b.cap):'none';
      if(u.last.sq==null){u.last.sq=sg;dirty=true}else if(u.last.sq!==sg){u.last.sq=sg;dirty=true;if(b)out.push('★ Best five from your squad changed\n'+fmtFive(b.ids,b.cap,pr,u.pool))}}
    if(u.s.my&&u.my&&u.my.round===pk.round&&u.my.ids.some(Boolean)){const cs=myState(u.my.ids,lu,st,pr,Date.now());
      if(u.last.my==null){u.last.my=cs;dirty=true}else{const ch=[];for(const id in cs)if(cs[id]!==u.last.my[id]){const[l,s]=cs[id].split('|');
          const bad=l==='bench'||l==='out'||['injured','suspended','unavailable'].includes(s);
          let line='• '+nm(id,pr,u.pool)+': '+({xi:'✅ starting XI',bench:'⚠️ on the bench',out:'❌ not in the match squad','—':'no lineup yet'}[l]||l)+(s&&s!=='undefined'&&s!=='fit'?' · status '+s:'');
          if(bad){const w=suggestSwap(u.my.ids,id,pr,u.pool,lu,st,Date.now()),f=x=>nm(x.id,pr,u.pool)+' ('+pr[x.id].v+')';
            if(w.mine)line+='\n   ➜ swap for '+f(w.mine)+' from your squad';
            if(w.any&&(!w.mine||w.any.id!==w.mine.id))line+='\n   ➜ best alternative: '+f(w.any)}
          ch.push(line)}
        u.last.my=cs;dirty=true;if(ch.length)out.push('🧩 Your own five — update\n'+ch.join('\n'))}}
    for(const t of out)await tg(env,u.chat,t);
    if(dirty)await env.PD.put(key(u.nick),JSON.stringify(u));
  }
}
