/* PitchDuel: one login chip in the top bar, shared by all pages (game, dashboard, about).
   Reads the saved login ("Remember me" -> localStorage, otherwise this tab's sessionStorage).
   Desktop: chip at the right end of the page bar. Phone: small line under the bar. */
(function () {
  var KEY = 'sdfbattle', BK = 'pd_bal', API = 'https://script.google.com/macros/s/AKfycbyP1tl_PjaoxJd0mftwOnMRn8HxS7R6k-gN9fq_cgnOd_20vTiIpb5j0uDAhPRgqHSU/exec';
  var STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="pduA" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFE68A"/><stop offset=".55" stop-color="#E7B422"/><stop offset="1" stop-color="#B98308"/></linearGradient><linearGradient id="pduB" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFF4B8"/><stop offset="1" stop-color="#F2C230"/></linearGradient></defs><path d="M12 2.2l2.9 6.2 6.7.8-5 4.6 1.4 6.7L12 17l-6 3.5 1.4-6.7-5-4.6 6.7-.8z" fill="url(#pduA)" stroke="#8A5F06" stroke-width=".9" stroke-linejoin="round"/><path d="M12 2.2l2.9 6.2 6.7.8-5 4.6 1.4 6.7L12 17l-6 3.5 1.4-6.7-5-4.6 6.7-.8z" transform="translate(12 12.1) scale(.56) translate(-12 -12.1)" fill="url(#pduB)" stroke="#D69E0A" stroke-width="1.1" stroke-linejoin="round"/><path d="M12 4.6l1.5 3.3-1.5.9-1.5-.9z" fill="#fff" opacity=".55"/></svg>';
  var busy = false;
  function fetchBal(u) {
    if (busy) return; busy = true;
    fetch(API, { method: 'POST', body: JSON.stringify({ action: 'mytrophies', nick: u.n, pin: u.p }) }).then(function (r) { return r.json(); }).then(function (r) {
      busy = false; if (!r || !r.ok) return;
      var b = +((r.wallet || {}).balance) || 0;
      try { localStorage.setItem(BK, JSON.stringify({ n: u.n, b: b, t: Date.now() })); } catch (e) {}
      var el = document.querySelector('#pdu .pdb'); if (el) el.textContent = b;
    }).catch(function () { busy = false; });
  }
  function bal(u) {
    try { var c = JSON.parse(localStorage.getItem(BK) || 'null'); if (c && c.n === u.n) { if (new Date(c.t).toDateString() !== new Date().toDateString()) fetchBal(u); return c.b; } } catch (e) {}
    fetchBal(u); return null;
  }
  function read() {
    try { var u = JSON.parse(localStorage.getItem(KEY) || 'null') || JSON.parse(sessionStorage.getItem(KEY) || 'null'); return u && u.n && u.p ? u : null; } catch (e) { return null; }
  }
  function clear() { try { localStorage.removeItem(KEY); sessionStorage.removeItem(KEY); localStorage.removeItem(BK); } catch (e) {} }
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var css = '.pdu{margin-left:auto;align-self:center;display:flex;align-items:center;gap:8px;font:600 14px/1 Inter,system-ui,sans-serif;white-space:nowrap;position:relative}' +
    '.pdu .pdc{display:flex;align-items:center;gap:8px;padding:6px 12px 6px 6px;border-radius:999px;background:rgba(255,255,255,.07);border:1px solid rgba(232,193,90,.45);color:#F3E7C2;cursor:pointer;text-decoration:none;font:inherit;border-bottom-width:1px!important}' +
    '.pdu .pdc:hover{background:rgba(232,193,90,.14)}' +
    '.pdu .pds{display:flex;align-items:center;gap:4px;padding:3px 9px 3px 5px;border-radius:999px;background:rgba(0,0,0,.28);color:#FFE68A;font:800 14px/1 Inter,system-ui,sans-serif}.pdu .pds svg{width:20px;height:20px;filter:drop-shadow(0 0 4px rgba(242,194,48,.55))}' +
    '.pdu .pdd{width:7px;height:7px;border-radius:50%;background:#3DDC84;box-shadow:0 0 6px #3DDC84}' +
    '.pdu .pdn{max-width:140px;overflow:hidden;text-overflow:ellipsis}' +
    '.pdu .pdm{position:absolute;right:0;top:calc(100% + 6px);min-width:170px;background:#173626;border:1px solid rgba(232,193,90,.45);border-radius:12px;padding:6px;box-shadow:0 10px 24px #0008;z-index:50;display:none}' +
    '.pdu.open .pdm{display:block}' +
    '.pdu .pdm a,.pdu .pdm button{display:block;width:100%;text-align:left;padding:9px 10px;border-radius:8px;background:none;border:0!important;color:#E8EFE9!important;font:600 14px/1.2 Inter,system-ui,sans-serif!important;text-decoration:none;cursor:pointer}' +
    '.pdu .pdm a:hover,.pdu .pdm button:hover{background:rgba(255,255,255,.08)}' +
    '.pdu .pdm small{display:block;padding:6px 10px 4px;color:#9FB3A6;font:500 12px/1.2 Inter,system-ui,sans-serif}' +
    '.pdu .pdl{padding:7px 14px;border-radius:999px;background:linear-gradient(135deg,#F4D27A,#C9962E);color:#1A2E22!important;text-decoration:none;font:700 14px/1 Inter,system-ui,sans-serif!important;border:0!important}' +
    '@media(max-width:640px){.pdu-row{display:flex;justify-content:center;margin:2px 0 10px}.pdu{margin:0;font-size:13px}.pdu .pdm{right:50%;transform:translateX(50%)}.pdu .pdc{padding:4px 12px 4px 4px}.pdu .pds{font-size:13px;padding:3px 8px 3px 4px}.pdu .pds svg{width:18px;height:18px}.pdu .pdl{padding:6px 16px;font-size:13px!important}}';
  function game() { return /(^|\/)(index\.html)?$/.test(location.pathname); }
  function render() {
    var nav = document.querySelector('.hdr .brand');
    if (!nav) return;
    if (!document.getElementById('pdu-css')) { var st = document.createElement('style'); st.id = 'pdu-css'; st.textContent = css; document.head.appendChild(st); }
    var old = document.getElementById('pdu'); if (old) old.remove();
    var oldRow = document.getElementById('pdu-row'); if (oldRow) oldRow.remove();
    var u = read(), el = document.createElement('div');
    el.id = 'pdu'; el.className = 'pdu';
    if (u) {
      el.innerHTML = '<button type="button" class="pdc" aria-haspopup="true" aria-label="Logged in as ' + esc(u.n) + '"><span class="pds" title="Duel Stars in your wallet">' + STAR + '<b class="pdb">' + (function (b) { return b == null ? '…' : b; })(bal(u)) + '</b></span><span class="pdn">' + esc(u.n) + '</span><span class="pdd" title="Logged in"></span></button>' +
        '<div class="pdm" role="menu"><small>Logged in as <b>' + esc(u.n) + '</b></small>' +
        '<a href="./#trophies" role="menuitem">My trophy cabinet</a><a href="./" role="menuitem">My duels</a>' +
        (game() ? '<button type="button" class="pdx" role="menuitem"></button>' : '') +
        '<button type="button" class="pdo" role="menuitem">Log out</button></div>';
      var xb = el.querySelector('.pdx');
      function xl() { if (!xb) return; var x = window.pdGameX ? window.pdGameX() : null; xb.textContent = x ? 'X handle: @' + x : 'X handle: add'; }
      if (xb) { xl(); xb.onclick = function () { el.classList.remove('open'); if (window.pdGameXEdit) window.pdGameXEdit(); }; }
      el.querySelector('.pdc').onclick = function (e) { e.stopPropagation(); xl(); el.classList.toggle('open'); };
      el.querySelector('.pdo').onclick = function () {
        clear();
        if (window.pdGameLogout) window.pdGameLogout(); else location.reload();
        render();
      };
      document.addEventListener('click', function () { el.classList.remove('open'); });
    } else {
      el.innerHTML = game() ? '' : '<a class="pdl" href="./">Log in</a>';
      if (!el.innerHTML) return;
    }
    if (window.matchMedia('(max-width:640px)').matches) {
      var row = document.createElement('div'); row.id = 'pdu-row'; row.className = 'pdu-row'; row.appendChild(el);
      nav.parentNode.insertBefore(row, nav.nextSibling);
    } else nav.appendChild(el);
  }
  window.pdUser = { refresh: render, read: read };
  var mq = window.matchMedia('(max-width:640px)');
  if (mq.addEventListener) mq.addEventListener('change', render);
  window.addEventListener('storage', function (e) { if (e.key === KEY) render(); });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', render); else render();
})();
