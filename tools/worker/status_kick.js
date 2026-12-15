// Part of the Cloudflare worker pitchduel-bot: starts the GitHub "Status prep" workflow every morning
// (09:30 and 10:45 Warsaw), because GitHub's own schedule often skips runs.
// Wire-up in scheduled():  try { await statusPrepKick(env); } catch (e) {}
// Uses the existing secret GH_TOKEN (Actions: Read and write) and the KV binding PD (2 writes a day).
async function statusPrepKick(env) {
  if (!env.GH_TOKEN || !env.PD) return;
  const p = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Warsaw', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date());
  const day = p.slice(0, 10), hm = p.slice(11, 16);
  const slot = hm >= '10:45' && hm < '11:20' ? 'b' : hm >= '09:30' && hm < '10:45' ? 'a' : null;
  if (!slot) return;
  const k = 'sp:' + day + ':' + slot;
  if (await env.PD.get(k)) return;
  await env.PD.put(k, '1', { expirationTtl: 172800 });
  await fetch('https://api.github.com/repos/kryptoway/pitchduel/actions/workflows/status-prep.yml/dispatches', {
    method: 'POST', body: JSON.stringify({ ref: 'main' }),
    headers: { authorization: 'Bearer ' + env.GH_TOKEN, accept: 'application/vnd.github+json', 'user-agent': 'pitchduel-bot', 'content-type': 'application/json' }
  });
}
