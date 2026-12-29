/* POTEC Sales → RA Document Request Platform (Cloudflare Pages version)
 * Pages: #/dashboard  #/list?view=Open  #/req/R26-0001  #/settings/users
 * Data comes from /api/* (Cloudflare Pages Function → Google Apps Script → Google Sheets).
 */
'use strict';

// ═════════════════════════════ constants
const STATUS = { submitted: 'Requested', in_progress: 'In Progress', closed: 'Closed', on_hold: 'On Hold', cancelled: 'Cancelled' };
// statuses used before 2026-12-28 are shown as the nearest simple status
const LEGACY_STATUS = { reviewing: 'in_progress', info_needed: 'in_progress', waiting_external: 'in_progress', delivered: 'closed' };
const STATUS_COLOR = {
  submitted: ['#FDECEA', '#C62828'] /* red */, in_progress: ['#E3F5EA', '#1E7B4A'] /* green */, closed: ['#EEF0F2', '#6B7280'] /* grey */,
  on_hold: ['#FFF6D1', '#A16B00'] /* yellow */, cancelled: ['#F1EAFB', '#6D3FC0'] /* purple */,
};
const OPEN_STATUSES = ['submitted', 'in_progress', 'on_hold'];
const NEEDS_PLANNED = ['in_progress'];
const PRIORITIES = ['High', 'Medium', 'Low'];
const PRIORITY_COLOR = { High: ['#FDE7E1', '#C0352B'], Medium: ['#FFF1DC', '#B7701B'], Low: ['#E3F5EA', '#1E7F4A'] };
const REG_STATUSES = ['Registered', 'In Progress', 'Expired', 'Withdrawn'];
const REG_COLS = ['model', 'country_code', 'authority', 'reg_no', 'status', 'reg_date', 'expiry_date', 'notes'];
const PALETTE = ['#182678', '#3699FE', '#2BAE66', '#7B61C9', '#9DB0E0', '#D94F8A', '#3BB5B0', '#5C6B7A', '#6880C0'];
const CARD_TITLES = { New: 'New Requests', Open: 'Open Requests', Overdue: 'Overdue Requests', 'Closed this month': 'Closed This Month' };
const LIST_VIEWS = ['Open', 'New', 'Overdue', 'Due within 7 days', 'Closed this month', 'Closed', 'All',
  ...Object.values(STATUS).map(v => 'Status: ' + v)];
const PAGE_SIZE = 50;
const SAMPLE_REGS = [
  ['PRK-8000', 'US', 'FDA', 'Registered'], ['PRK-8000', 'JP', 'PMDA', 'Registered'], ['PRK-8000', 'BR', 'ANVISA', 'Registered'],
  ['PRK-8000', 'MX', 'COFEPRIS', 'Registered'], ['PRK-8000', 'IN', 'CDSCO', 'In Progress'], ['PRK-8000', 'SA', 'SFDA', 'Registered'],
  ['PRK-7000', 'US', 'FDA', 'Registered'], ['PRK-7000', 'VN', 'DMEC', 'Registered'], ['PRK-7000', 'TH', 'Thai FDA', 'Registered'],
  ['PRK-7000', 'TR', 'TITCK', 'Registered'], ['PRK-7000', 'RU', 'Roszdravnadzor', 'Withdrawn'], ['AKR 500', 'CN', 'NMPA', 'Registered'],
  ['AKR 500', 'ID', 'Kemenkes', 'Registered'], ['AKR 500', 'AE', 'MOHAP', 'Registered'], ['AKR 500', 'AU', 'TGA', 'In Progress'],
  ['PDR-9000', 'JP', 'PMDA', 'In Progress'], ['PDR-9000', 'CO', 'INVIMA', 'Registered'],
];

// ═════════════════════════════ state
const S = { me: null, data: null, loadedAt: 0, flash: null, regsDraft: null, usersDraft: null };
const $app = document.getElementById('app');

// ═════════════════════════════ helpers
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const todayKST = () => new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
const addDays = (d, n) => new Date(Date.parse(d + 'T00:00:00Z') + n * 86400e3).toISOString().slice(0, 10);
const countryLabel = c => c ? `${COUNTRIES[c] || c} (${c})` : '';
const split = v => String(v || '').split('|').map(x => x.trim()).filter(Boolean);
const isRA = () => S.me && (S.me.role === 'ra' || S.me.role === 'admin');
const priorityOf = r => r.priority || 'Medium';
const isOverdue = r => OPEN_STATUSES.includes(r.status) && r.planned_date && r.planned_date < todayKST();
const badge = st => { const [bg, fg] = STATUS_COLOR[st] || ['#EEE', '#333']; return `<span class="badge" style="background:${bg};color:${fg}">${esc(STATUS[st] || st)}</span>`; };
const pbadge = p => { const [bg, fg] = PRIORITY_COLOR[p] || ['#EEE', '#333']; return `<span class="badge" style="background:${bg};color:${fg}">${esc(p)}</span>`; };
const hero = (t, sub) => `<div class="hero"><h1>${esc(t)}</h1>${sub ? `<p>${esc(sub)}</p>` : ''}</div>`;
const formUrl = () => (S.data && S.data.form_url) || '';
const settings = () => (S.data && S.data.settings) || {};

function showLoading(on) { document.getElementById('loading').hidden = !on; }
let toastTimer;
function toast(msg, err) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 3500);
}
function modal(title, html, buttons = [{ label: 'OK', primary: true }]) {
  const m = document.getElementById('modal');
  m.innerHTML = `<div class="box"><h3>${esc(title)}</h3>${html}<div class="row" style="justify-content:flex-end;margin-top:16px">${
    buttons.map((b, i) => `<button class="btn ${b.primary ? 'primary' : ''}" data-i="${i}">${esc(b.label)}</button>`).join('')}</div></div>`;
  m.hidden = false;
  m.querySelectorAll('button[data-i]').forEach(btn => btn.onclick = () => { m.hidden = true; const f = buttons[+btn.dataset.i].onClick; if (f) f(); });
  m.onclick = e => { if (e.target === m) m.hidden = true; };
}

async function api(path, opts = {}) {
  const r = await fetch('/api/' + path, {
    method: opts.body ? 'POST' : (opts.method || 'GET'),
    headers: opts.body ? { 'Content-Type': 'application/json' } : {},
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    credentials: 'same-origin',
  });
  let d = {};
  try { d = await r.json(); } catch (e) { /* empty */ }
  if (r.status === 401 && !['login', 'me', 'users'].includes(path)) { S.me = null; render(); throw new Error('Please sign in again.'); }
  if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
  return d;
}
async function loadData(fresh) {
  showLoading(true);
  try {
    S.data = await api('data' + (fresh ? '?fresh=1' : ''));
    S.loadedAt = Date.now();
  } finally { showLoading(false); }
}
/** Run a write action, then reload data and re-render. */
async function act(body, okMsg) {
  showLoading(true);
  try {
    await api('action', { body });
    S.data = await api('data?fresh=1'); S.loadedAt = Date.now();
    if (okMsg) S.flash = okMsg;
    return true;
  } catch (e) {
    toast(e.message, true); return false;
  } finally { showLoading(false); }
}

// ═════════════════════════════ data shaping
function requests() {
  return (S.data ? S.data.requests : []).filter(r => r.req_no).map(r => ({
    ...r, models: split(r.models), documents: split(r.documents), status: LEGACY_STATUS[r.status] || r.status || 'submitted',
  })).sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
}
const getReq = no => requests().find(r => r.req_no === no);
/** Date the request was set to Closed (from history; falls back to last update). */
function closedDate(r) {
  if (r.status !== 'closed') return '';
  const ev = eventsOf(r.req_no).filter(e => e.kind === 'status' && /→ (Closed|Delivered)/.test(e.body)).pop();
  return String(ev ? ev.created_at : (r.delivered_date || r.updated_at || r.created_at || '')).slice(0, 10);
}
const eventsOf = no => (S.data ? S.data.history : []).filter(e => e.req_no === no).sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));

// ═════════════════════════════ router
function parseHash() {
  const h = location.hash.replace(/^#\/?/, '') || 'dashboard';
  const [path, qs] = h.split('?');
  return { parts: path.split('/').map(decodeURIComponent), q: new URLSearchParams(qs || '') };
}
const go = h => { if (location.hash === h) render(); else location.hash = h; };
window.addEventListener('hashchange', () => { render(); window.scrollTo(0, 0); });
window.addEventListener('message', e => {
  if (e.data && e.data.potecMapHeight) { const f = document.querySelector('iframe.map'); if (f) f.style.height = (e.data.potecMapHeight + 4) + 'px'; }
  if (e.data && 'potecMapZoom' in e.data) {
    const f = document.querySelector('iframe.map'), on = !!e.data.potecMapZoom;
    if (f) f.classList.toggle('zoomed', on);
    document.body.style.overflow = on ? 'hidden' : '';
    let bd = document.getElementById('mapBackdrop');
    if (on && !bd) {
      bd = document.createElement('div'); bd.id = 'mapBackdrop'; bd.className = 'map-backdrop';
      bd.onclick = () => { if (f) f.contentWindow.postMessage({potecMapClose: true}, '*'); };
      document.body.appendChild(bd);
    }
    if (!on && bd) bd.remove();
  }
});

async function render() {
  if (!S.me) return renderLogin();
  if (!S.data || Date.now() - S.loadedAt > 60000) {
    try { await loadData(); } catch (e) { $app.innerHTML = `<div class="login"><div class="alert err">${esc(e.message)}</div><button class="btn" onclick="location.reload()">Retry</button></div>`; return; }
  }
  const { parts, q } = parseHash();
  let page = parts[0];
  if (page === 'settings' && !isRA()) { page = 'dashboard'; history.replaceState(null, '', '#/dashboard'); raOnly(); }
  if (page !== 'settings' || (parts[1] || 'users') !== 'users') S.usersDraft = null;
  if (page !== 'settings' || parts[1] !== 'registrations') S.regsDraft = null;
  const navOn = page === 'req' ? 'list' : page;
  const body = page === 'list' ? pageList(q) : page === 'req' ? pageDetail(parts[1]) : page === 'settings' ? pageSettings(parts[1] || 'users') : pageDashboard();
  $app.innerHTML = `<div class="shell">${sidebar(navOn)}<main class="main${page === 'req' ? ' detail' : ''}">${S.flash ? `<div class="alert ok">${esc(S.flash)}</div>` : ''}${body}</main></div>
    ${formUrl() ? `<a class="fab" href="${esc(formUrl())}" target="_blank" rel="noopener" title="New Request – 새 서류 요청 (Google Form)">+</a>` : ''}`;
  S.flash = null;
  bind(page, parts, q);
}

function sidebar(on) {
  const item = (key, label) => `<a href="#/${key}" class="${on === key ? 'on' : ''}" data-nav="${key}">${label}</a>`;
  return `<aside class="sidebar">
    <button class="logo-card" id="logoHome" title="Dashboard"><img src="/potec_logo.png" alt="POTEC"></button>
    <div class="platform-name">DOCUMENT REQUEST PLATFORM</div>
    <nav class="nav">${item('dashboard', 'Dashboard')}${item('list', 'Request List')}${item('settings', 'Settings')}</nav>
    <button class="side-btn" id="signOut">Sign out</button>
    <div class="side-user">${esc(S.me.name)} · ${isRA() ? 'RA' : 'Sales'}</div>
  </aside>`;
}
function raOnly() {
  modal('RA only', '<p>🔒 <b>Settings is available to RA only.</b></p><p class="muted">설정 화면은 RA 계정에서만 열 수 있습니다. 변경이 필요하면 RA에 요청해 주세요.</p>');
}
const newReqBtn = (cls = 'btn primary') => formUrl()
  ? `<a class="${cls}" href="${esc(formUrl())}" target="_blank" rel="noopener" title="Google Form 이 새 탭으로 열립니다">＋ New Request</a>`
  : `<button class="${cls}" disabled title="Google Form is not connected">＋ New Request</button>`;

// ═════════════════════════════ login
async function renderLogin() {
  $app.innerHTML = `<div class="login"><div class="logo"><img src="/potec_logo.png" alt="POTEC"></div>
    ${hero('Document Request Platform', 'Sales → RA overseas registration document requests')}
    <div class="card"><div class="field"><label class="f">Name</label><select class="input" id="lgName"><option>Loading…</option></select></div>
    <div class="field"><label class="f">Team password</label><input class="input" type="password" id="lgPw"></div>
    <button class="btn primary wide" id="lgBtn">Sign in</button><div id="lgErr"></div></div></div>`;
  const sel = document.getElementById('lgName');
  try {
    const { users } = await api('users');
    users.sort((a, b) => (a.role + a.name).localeCompare(b.role + b.name));
    sel.innerHTML = users.map(u => `<option value="${esc(u.name)}">${esc(u.name)} · ${u.role === 'sales' ? 'Sales' : 'RA'}${u.team && u.role === 'sales' ? ' (' + esc(u.team) + ')' : ''}</option>`).join('');
  } catch (e) { document.getElementById('lgErr').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; }
  const submit = async () => {
    showLoading(true);
    try {
      S.me = await api('login', { body: { name: sel.value, password: document.getElementById('lgPw').value } });
      S.data = null; render();
    } catch (e) { document.getElementById('lgErr').innerHTML = `<div class="alert err">${esc(e.message)}</div>`; }
    finally { showLoading(false); }
  };
  document.getElementById('lgBtn').onclick = submit;
  document.getElementById('lgPw').onkeydown = e => { if (e.key === 'Enter') submit(); };
}

// ═════════════════════════════ dashboard
function pageDashboard() {
  const rows = requests(), t = todayKST(), m1 = t.slice(0, 8) + '01';
  const n = {
    New: rows.filter(r => r.status === 'submitted').length,
    Open: rows.filter(r => OPEN_STATUSES.includes(r.status)).length,
    Overdue: rows.filter(isOverdue).length,
    Done: rows.filter(r => r.status === 'closed' && closedDate(r) >= m1).length,
  };
  const kpi = (num, label, cls, view) => `<a class="kpi ${cls}" href="#/list?card=1&view=${encodeURIComponent(view)}"><span class="go">View →</span><div class="num">${num}</div><div class="lbl">${label}</div></a>`;
  const regs = S.data.registrations || [];
  return hero('Dashboard', 'Welcome RA & Sales Document Request Platform') +
    `<div class="row"><span class="muted">숫자 카드를 누르면 해당 요청만 목록에서 볼 수 있습니다.</span><span class="spacer"></span>
      <a class="btn" href="#/list?view=All">📋 All Requests</a>${newReqBtn()}</div>
    <div class="kpis">${kpi(n.New, 'New Requests', 'soon', 'New')}${kpi(n.Open, 'Open Requests', '', 'Open')}
      ${kpi(n.Overdue, 'Overdue Requests', n.Overdue ? 'alert' : '', 'Overdue')}${kpi(n.Done, 'Closed This Month', 'ok', 'Closed this month')}</div>
    <div class="card">${regs.filter(r => r.model).length ? '<iframe class="map" id="mapFrame" title="Global Registration"></iframe>' :
      `<div class="card-title">Global Registration</div><div class="alert info">아직 등록 현황 데이터가 없습니다. RA가 Settings → Registrations 에서 모델별 등록 국가를 입력하거나 CSV로 올리면 여기에 세계지도로 표시됩니다.</div>
       ${isRA() ? '<button class="btn" id="loadSample">Load sample data (demo)</button>' : ''}`}</div>`;
}
let TOPO = null;
async function mountMap() {
  const f = document.getElementById('mapFrame');
  if (!f) return;
  if (!TOPO) TOPO = await (await fetch('/vendor/countries-110m.json')).json();
  const regs = (S.data.registrations || []).filter(r => r.model && COUNTRY_GEO[r.country_code]);
  const models = [...new Set(regs.map(r => r.model))].sort();
  const colors = Object.fromEntries(models.map((m, i) => [m, PALETTE[i % PALETTE.length]]));
  window.POTEC_MAP = {
    TOPO, MODEL_COLORS: colors, SAMPLE: regs.some(r => r.notes === 'SAMPLE'),
    REGS: regs.map(r => {
      const [num, lon, lat] = COUNTRY_GEO[r.country_code];
      return { model: r.model, cc: r.country_code, num, name: COUNTRIES[r.country_code] || r.country_code, lon, lat,
        authority: r.authority || '', reg_no: r.reg_no || '', status: r.status || 'Registered', reg_date: r.reg_date || '', expiry: r.expiry_date || '', notes: r.notes || '' };
    }),
  };
  f.src = '/map.html';
}

// ═════════════════════════════ request list
function filterRequests(q) {
  const view = q.get('view') || 'Open', country = q.get('country') || '', prio = q.get('prio') || '';
  const term = (q.get('q') || '').toLowerCase(), mine = q.get('mine') === '1';
  const t = todayKST(), m1 = t.slice(0, 8) + '01', in7 = addDays(t, 7);
  return requests().filter(r => {
    if (view === 'Open' && !OPEN_STATUSES.includes(r.status)) return false;
    if (view === 'New' && r.status !== 'submitted') return false;
    if (view === 'Overdue' && !isOverdue(r)) return false;
    if (view === 'Due within 7 days' && !(OPEN_STATUSES.includes(r.status) && r.planned_date && r.planned_date >= t && r.planned_date <= in7)) return false;
    if (view === 'Closed this month' && !(r.status === 'closed' && closedDate(r) >= m1)) return false;
    if (view === 'Closed' && r.status !== 'closed') return false;
    if (view.startsWith('Status: ') && STATUS[r.status] !== view.slice(8)) return false;
    if (country && r.country_code !== country) return false;
    if (prio && priorityOf(r) !== prio) return false;
    if (q.get('model') && !r.models.includes(q.get('model'))) return false;
    if (q.get('requester') && r.requester !== q.get('requester')) return false;
    if (mine && (isRA() ? r.assignee : r.requester) !== S.me.name) return false;
    if (term) {
      const hay = [r.req_no, r.dealer, countryLabel(r.country_code), r.documents.join(' '), r.models.join(' '), r.requester, r.assignee, r.details].join(' ').toLowerCase();
      if (!hay.includes(term)) return false;
    }
    return true;
  });
}
function pageList(q) {
  const view = q.get('view') || 'Open';
  const rows = filterRequests(q);
  const used = [...new Set(requests().map(r => r.country_code))].sort((a, b) => countryLabel(a).localeCompare(countryLabel(b)));
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE)), pg = Math.min(pages, Math.max(1, +q.get('page') || 1));
  const chunk = rows.slice((pg - 1) * PAGE_SIZE, pg * PAGE_SIZE);
  const opt = (v, cur, label) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(label ?? v)}</option>`;
  const head = ['Request No.', 'Requested', 'Country', 'Model(s)', 'Documents', 'Priority', 'Requester', 'RA Owner', 'Planned', 'Status'];
  const card = q.get('card') === '1';
  let filtersHtml;
  if (card) {
    // opened from a dashboard card: search first, the rest under "Advanced Search"
    const base = filterRequests(new URLSearchParams({ view }));
    const uniq = a => [...new Set(a.filter(Boolean))].sort((x, y) => String(x).localeCompare(String(y)));
    const cs = uniq(base.map(r => r.country_code)).sort((a, b) => countryLabel(a).localeCompare(countryLabel(b)));
    const ms = uniq(base.flatMap(r => r.models)), rs = uniq(base.map(r => r.requester));
    const advOn = q.get('adv') === '1' || ['country', 'model', 'prio', 'requester'].some(k => q.get(k));
    const sel = (id, label, key, all, list, lab) => `<div><label class="f">${label}</label><select class="input" id="${id}">${opt('', q.get(key) || '', all)}${list.map(v => opt(v, q.get(key) || '', lab ? lab(v) : v)).join('')}</select></div>`;
    filtersHtml = `
    <div class="searchrow"><input class="input" id="fQ" value="${esc(q.get('q') || '')}" placeholder="Search: request no., model, dealer, document, owner">
      <button class="btn small linkish" id="fAdv">${advOn ? '▾' : '▸'} Advanced Search</button></div>
    ${advOn ? `<div class="filters adv">
      ${sel('fCountry', 'Country', 'country', 'All countries', cs, countryLabel)}
      ${sel('fModel', 'Model', 'model', 'All models', ms)}
      ${sel('fPrio', 'Priority', 'prio', 'All', PRIORITIES)}
      ${sel('fReq', 'Requester', 'requester', 'All requesters', rs)}
    </div>` : ''}`;
  } else {
    filtersHtml = `<div class="filters">
      <div><label class="f">View</label><select class="input" id="fView">${LIST_VIEWS.map(v => opt(v, view)).join('')}</select></div>
      <div><label class="f">Country</label><select class="input" id="fCountry">${opt('', q.get('country') || '', 'All countries')}${used.map(c => opt(c, q.get('country') || '', countryLabel(c))).join('')}</select></div>
      <div><label class="f">Priority</label><select class="input" id="fPrio">${opt('', q.get('prio') || '', 'All')}${PRIORITIES.map(p => opt(p, q.get('prio') || '')).join('')}</select></div>
      <div><label class="f">Search</label><input class="input" id="fQ" value="${esc(q.get('q') || '')}" placeholder="Request no., model, dealer, document, owner"></div>
    </div>
    <label class="row" style="margin:6px 0 12px;font-size:13.5px"><input type="checkbox" id="fMine" ${q.get('mine') === '1' ? 'checked' : ''}> ${isRA() ? 'Only my assignments' : 'Only my requests'}</label>`;
  }
  const title = card ? (CARD_TITLES[view] || view) : 'All Document Requests';
  return hero('Request List', 'Click anywhere on a row to open the request details.') +
    `<div class="row"><div class="card-title" style="margin:0">${esc(title)}</div>${card ? '<a class="muted alllink" href="#/list?view=All">View all requests →</a>' : ''}<span class="spacer"></span>${newReqBtn()}</div>
    ${filtersHtml}
    <div class="muted" style="margin:10px 0 8px">${rows.length} request(s)</div>
    ${rows.length ? `<div class="ltable"><div class="lgrid lhead">${head.map(h => `<div>${h}</div>`).join('')}</div>${chunk.map(r => `
      <a class="lgrid lrow" href="#/req/${encodeURIComponent(r.req_no)}">
        <div class="rno">${esc(r.req_no)}${isOverdue(r) ? ' ⚠️' : ''}</div><div>${esc(String(r.created_at).slice(0, 10))}</div>
        <div title="${esc(countryLabel(r.country_code))}">${esc(countryLabel(r.country_code))}</div>
        <div title="${esc(r.models.join(', '))}">${esc(r.models.join(', '))}</div>
        <div title="${esc(r.documents.join(', '))}">${esc(r.documents.join(', '))}</div>
        <div>${pbadge(priorityOf(r))}</div><div>${esc(r.requester)}</div><div>${esc(r.assignee || '—')}</div>
        <div>${esc(r.planned_date || '—')}</div><div>${badge(r.status)}</div></a>`).join('')}</div>
      ${pages > 1 ? `<div class="pager"><button class="btn small" id="pgPrev" ${pg <= 1 ? 'disabled' : ''}>‹ Prev</button><span class="muted">Page ${pg} / ${pages}</span><button class="btn small" id="pgNext" ${pg >= pages ? 'disabled' : ''}>Next ›</button></div>` : ''}`
    : '<div class="alert info">No requests match the filters.</div>'}
    <div style="margin-top:14px"><button class="btn" id="csv">Export to Excel (CSV)</button></div>`;
}
function exportCSV(rows) {
  const cols = [['Request No.', r => r.req_no], ['Requested', r => String(r.created_at).slice(0, 10)], ['Country', r => countryLabel(r.country_code)],
    ['Dealer', r => r.dealer], ['Model(s)', r => r.models.join(', ')], ['Documents', r => r.documents.join(', ')], ['Format', r => r.doc_format],
    ['Priority', priorityOf], ['Requester', r => r.requester], ['RA Owner', r => r.assignee], ['Planned Delivery', r => r.planned_date],
    ['Status', r => STATUS[r.status]], ['Overdue', r => isOverdue(r) ? 'Y' : ''], ['Closed On', r => r.status === 'closed' ? closedDate(r) : ''], ['Folder Path', r => r.folder_path]];
  downloadCSV([cols.map(c => c[0]), ...rows.map(r => cols.map(c => c[1](r) ?? ''))], `POTEC_doc_requests_${todayKST()}.csv`);
}
function downloadCSV(table, name) {
  const csv = '\ufeff' + table.map(row => row.map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(',')).join('\r\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// ═════════════════════════════ request detail
function pageDetail(no) {
  const all = requests();
  if (!all.length) return hero('Request Detail') + '<div class="alert info">No requests yet.</div>';
  const r = getReq(no) || all[0];
  const st = settings(), subs = st.sub_folders || ['01_요청자료', '02_작업본', '03_전달본'];
  const final = r.folder_path ? r.folder_path + '\\' + subs[subs.length - 1] : '';
  const kv = [['Requester', `${r.requester} · ${String(r.created_at).slice(0, 16)}${r.requester_email ? ' · ' + r.requester_email : ''}`],
    ['Dealer / Agent', r.dealer || '-'], ['Model(s)', r.models.join(', ')], ['Purpose', r.purpose || '-'], ['Documents', r.documents.join(', ')],
    r.letter_content ? ['Letter / Declaration', r.letter_content] : null,
    ['Format', (r.doc_format || '-') + (r.copies ? ' · ' + r.copies : '')], ['Priority', null, pbadge(priorityOf(r))],
    ...(settings().ask_legalization ? [['Notarization / Apostille', r.legalization || '-']] : []), ['Details', r.details || '-'],
    ['Reference link', null, r.ref_link ? `<a href="${esc(r.ref_link)}" target="_blank" rel="noopener">${esc(r.ref_link)}</a>` : '-'],
    ['Source', r.source === 'form' ? 'Google Form' : (r.source || '-')]].filter(Boolean);
  const evs = eventsOf(r.req_no);
  const mine = r.requester === S.me.name;
  return hero(`${r.req_no} · ${countryLabel(r.country_code)}`, `${r.models.join(', ')} · requested by ${r.requester} on ${String(r.created_at).slice(0, 10)}`) +
    `<div class="field" style="max-width:640px"><label class="f">Switch request</label><select class="input" id="dSwitch">${all.map(x =>
      `<option value="${esc(x.req_no)}" ${x.req_no === r.req_no ? 'selected' : ''}>${esc(x.req_no)} · ${esc(countryLabel(x.country_code))} · ${esc(x.models.join(', '))} · ${esc(STATUS[x.status])}</option>`).join('')}</select></div>
    <div class="grid2"><div>
      <div class="card"><div class="card-title sec">Request</div><div class="kv">${kv.map(([k, v, h]) => `<div class="k">${esc(k)}</div><div class="v">${h ?? esc(v)}</div>`).join('')}</div></div>
      <div class="card"><div class="card-title sec">History &amp; Comments</div><div class="hist">${evs.map(e => e.kind === 'comment'
        ? `<div class="cm"><div class="who">💬 ${esc(String(e.created_at).slice(0, 16))} · ${esc(e.author)}</div>${esc(e.body)}</div>`
        : `<div class="ev">• ${esc(String(e.created_at).slice(0, 16))} · ${esc(e.author)} — ${esc(e.body)}</div>`).join('') || '<div class="muted">No history yet.</div>'}</div>
        <textarea class="input" id="cBody" placeholder="Questions, answers, progress notes"></textarea>
        <div class="row" style="margin-top:8px"><button class="btn primary" id="cPost">Post comment</button></div></div>
    </div><div>
      <div class="card"><div class="card-title sec">Progress</div>
        <p><b>Status</b>&nbsp;&nbsp;${badge(r.status)}</p><p><b>RA owner</b>: ${esc(r.assignee || 'Unassigned')}</p>
        <p><b>Planned delivery</b>: ${r.planned_date ? (isOverdue(r) ? `<span class="red">${esc(r.planned_date)} (overdue)</span>` : esc(r.planned_date)) : 'TBD'}</p>
        <p><b>Closed on</b>: ${esc(closedDate(r) || '-')}</p></div>
      <div class="card"><div class="card-title sec">Server Folder</div>
        <div class="muted" style="margin-bottom:6px">경로를 누르면 복사됩니다. 그다음 <b>Win+R → Ctrl+V → Enter</b> 로 폴더가 바로 열립니다.</div>
        <button class="code folderlink" data-copy="${esc(r.folder_path || '')}" title="Click to copy, then Win+R → Ctrl+V → Enter"><span>📁 ${esc(r.folder_path || '-')}</span><span class="cp">Copy</span></button>
        <div class="muted" style="margin:10px 0 6px">Final documents (${esc(subs[subs.length - 1])})</div>
        <button class="code folderlink" data-copy="${esc(final)}" title="Click to copy, then Win+R → Ctrl+V → Enter"><span>📁 ${esc(final || '-')}</span><span class="cp">Copy</span></button>
        <div class="muted" style="margin-top:8px">Sub-folders: ${esc(subs.join(', '))}</div>
        <div class="muted" style="margin-top:4px">이 요청을 공유하려면 브라우저 주소창의 주소를 그대로 복사하면 됩니다.</div></div>
      ${isRA() ? raPanel(r) : mine ? salesPanel(r) : ''}
    </div></div>`;
}
function raPanel(r) {
  const ras = (S.data.users || []).filter(u => u.active && (u.role === 'ra' || u.role === 'admin')).map(u => u.name);
  if (r.assignee && !ras.includes(r.assignee)) ras.push(r.assignee);
  return `<div class="card"><div class="card-title sec">RA Actions</div>
    ${r.assignee ? '' : '<button class="btn wide" id="raAssign" style="margin-bottom:12px">Assign to me</button>'}
    <div class="field"><label class="f">Status</label><select class="input" id="raStatus">${Object.entries(STATUS).map(([k, v]) => `<option value="${k}" ${k === r.status ? 'selected' : ''}>${v}</option>`).join('')}</select></div>
    <div class="field"><label class="f">RA owner</label><select class="input" id="raOwner"><option value="">Unassigned</option>${ras.map(n => `<option ${n === r.assignee ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></div>
    <div class="field"><label class="f">Planned delivery date</label><input class="input" type="date" id="raPlanned" value="${esc(r.planned_date || '')}">
      <div class="muted" style="margin-top:4px">In Progress 로 바꿀 때는 필수입니다.</div></div>
    <div class="field"><label class="f">Folder path (edit if needed)</label><input class="input" id="raFolder" value="${esc(r.folder_path || '')}"></div>
    <div id="raErr"></div><button class="btn primary wide" id="raSave">Save</button></div>`;
}
function salesPanel(r) {
  const canCancel = OPEN_STATUSES.includes(r.status);
  if (!canCancel) return '';
  return `<div class="card"><div class="card-title sec">Requester Actions</div>
    ${canCancel ? '<div class="field"><label class="f">Reason for cancellation</label><input class="input" id="sReason"></div><button class="btn wide danger" id="sCancel">Cancel request</button>' : ''}</div>`;
}

// ═════════════════════════════ settings
function pageSettings(tab) {
  const tabs = [['users', 'Users'], ['registrations', 'Registrations'], ['lists', 'Lists'], ['folder', 'Server Folder & E-mail']];
  const st = settings();
  let body = '';
  if (tab === 'users') {
    S.usersDraft = S.usersDraft || (S.data.users || []).map(u => ({ ...u }));
    body = `<p class="muted">행을 추가·수정한 뒤 저장하세요. Role: sales / ra / admin. 퇴사자는 Active 체크를 해제하세요. 사용자 이메일은 RA만 볼 수 있습니다.</p>
      <div class="scroll"><table class="etable"><thead><tr><th>Name</th><th>Team</th><th>E-mail</th><th>Role</th><th>Active</th><th class="x"></th></tr></thead><tbody>${
      S.usersDraft.map((u, i) => `<tr data-i="${i}"><td><input data-k="name" value="${esc(u.name)}"></td><td><input data-k="team" value="${esc(u.team)}"></td>
        <td><input data-k="email" value="${esc(u.email)}"></td><td><select data-k="role">${['sales', 'ra', 'admin'].map(r => `<option ${r === (u.role || 'sales') ? 'selected' : ''}>${r}</option>`).join('')}</select></td>
        <td style="text-align:center"><input type="checkbox" data-k="active" ${u.active !== false ? 'checked' : ''} style="width:auto"></td><td class="x"><button class="btn small danger" data-del="${i}">✕</button></td></tr>`).join('')}</tbody></table></div>
      <div class="row" style="margin-top:10px"><button class="btn" id="uAdd">＋ Add row</button><span class="spacer"></span><button class="btn primary" id="uSave">Save users</button></div>`;
  } else if (tab === 'registrations') {
    S.regsDraft = S.regsDraft || (S.data.registrations || []).filter(r => r.model).map(r => ({ ...r }));
    const ccs = Object.keys(COUNTRIES).sort();
    const hasSample = S.regsDraft.some(r => r.notes === 'SAMPLE');
    body = `<p class="muted">모델별 해외 등록 현황입니다. 대시보드 세계지도에 그대로 표시됩니다. 수정 후 Save 를 눌러야 저장됩니다.</p>
      ${hasSample ? '<div class="alert warn">SAMPLE 데이터가 들어 있습니다. 실제 데이터 입력 전에 Remove sample data 를 눌러 주세요.</div>' : ''}
      <div class="scroll"><table class="etable"><thead><tr><th>Model</th><th>Country (ISO)</th><th>Authority</th><th>Reg. No.</th><th>Status</th><th>Registered</th><th>Expiry</th><th>Notes</th><th class="x"></th></tr></thead><tbody>${
      S.regsDraft.map((r, i) => `<tr data-i="${i}"><td><input data-k="model" value="${esc(r.model)}"></td>
        <td><select data-k="country_code">${ccs.map(c => `<option value="${c}" ${c === r.country_code ? 'selected' : ''}>${c} · ${esc(COUNTRIES[c])}</option>`).join('')}</select></td>
        <td><input data-k="authority" value="${esc(r.authority)}"></td><td><input data-k="reg_no" value="${esc(r.reg_no)}"></td>
        <td><select data-k="status">${REG_STATUSES.map(s => `<option ${s === (r.status || 'Registered') ? 'selected' : ''}>${s}</option>`).join('')}</select></td>
        <td><input type="date" data-k="reg_date" value="${esc(r.reg_date)}"></td><td><input type="date" data-k="expiry_date" value="${esc(r.expiry_date)}"></td>
        <td><input data-k="notes" value="${esc(r.notes)}"></td><td class="x"><button class="btn small danger" data-del="${i}">✕</button></td></tr>`).join('')}</tbody></table></div>
      <div class="row" style="margin-top:10px"><button class="btn" id="rAdd">＋ Add row</button><button class="btn" id="rCsv">Download CSV</button>
        <label class="btn">Upload CSV<input type="file" id="rUp" accept=".csv,text/csv" hidden></label>
        ${hasSample ? '<button class="btn danger" id="rNoSample">Remove sample data</button>' : (S.regsDraft.length ? '' : '<button class="btn" id="rSample">Load sample data (demo)</button>')}
        <span class="spacer"></span><button class="btn primary" id="rSave">Save registrations</button></div>
      <p class="muted" style="margin-top:10px">CSV 열 이름: ${REG_COLS.join(', ')} · 날짜는 YYYY-MM-DD. 엑셀은 "다른 이름으로 저장 → CSV UTF-8" 로 저장한 뒤 올려 주세요. 올리면 표 전체가 파일 내용으로 바뀝니다 (Save 를 눌러야 저장).</p>`;
  } else if (tab === 'lists') {
    const ta = (id, label, arr) => `<div class="field"><label class="f">${label}</label><textarea class="input" id="${id}" rows="8">${esc((arr || []).join('\n'))}</textarea></div>`;
    body = `<p class="muted">한 줄에 하나씩 입력합니다. 저장하면 구글 폼 선택지에도 자동으로 반영됩니다.</p>
      <div class="grid2" style="grid-template-columns:1fr 1fr"><div>${ta('lDocs', 'Requested documents', st.documents)}</div><div>${ta('lPurp', 'Purposes', st.purposes)}<label class="chk" style="display:block;margin:4px 0 8px"><input type="checkbox" id="lAskLegal" ${st.ask_legalization ? 'checked' : ''}> Ask about Notarization / Apostille on the request form</label><div class="muted" style="margin-bottom:8px">RA가 공증 업무를 맡을 때 켜세요. 끄면 구글 폼과 요청 상세에서 이 항목이 숨겨집니다.</div>${ta('lLegal', 'Notarization / Apostille options', st.legalization)}</div></div>
      <div class="field"><label class="f">Frequently used countries (ISO codes, comma separated – shown first in the form)</label><input class="input" id="lFav" value="${esc((st.favorite_countries || []).join(', '))}"></div>
      <button class="btn primary" id="lSave">Save lists</button>`;
  } else {
    body = `<div class="card"><div class="card-title">Server folder</div>
        <div class="field"><label class="f">Server root path</label><input class="input" id="fRoot" value="${esc(st.folder_root || '')}" placeholder="\\\\fileserver\\RA\\30_해외등록"></div>
        <div class="field"><label class="f">Sub-folders in each request folder (comma separated, last = final documents)</label><input class="input" id="fSubs" value="${esc((st.sub_folders || []).join(', '))}"></div>
        <div class="muted">새로 등록되는 요청부터 적용됩니다.</div></div>
      <div class="card"><div class="card-title">E-mail notification</div>
        <div class="field"><label class="f">RA e-mails for new-request alerts (comma separated)</label><input class="input" id="fMails" value="${esc((st.ra_emails || []).join(', '))}"></div>
        <div class="field"><label class="f">App URL (link in e-mails)</label><input class="input" id="fUrl" value="${esc(st.app_url || '')}" placeholder="https://....pages.dev"></div></div>
      <button class="btn primary" id="fSave">Save</button>
      <div class="card" style="margin-top:16px"><div class="card-title">Folder naming rule</div><pre class="code" style="display:block;white-space:pre">\\\\&lt;server&gt;\\RA\\30_해외등록\\
├─ BR_Brazil\\
│  ├─ 00_국가공통\\                 country requirements, past certificates, local templates
│  └─ R27-0001_PRK-8000_270115\\
│     ├─ 01_요청자료\\              templates / e-mails received by Sales
│     ├─ 02_작업본\\                RA drafts
│     └─ 03_전달본\\                final PDFs</pre></div>`;
  }
  return hero('Settings', 'RA only: manage users, selection lists, registrations and the server folder path.') +
    `<nav class="tabs">${tabs.map(([k, l]) => `<a href="#/settings/${k}" class="${k === tab ? 'on' : ''}">${l}</a>`).join('')}</nav>${body}`;
}
function parseCSV(text) {
  const rows = []; let row = [], cell = '', q = false;
  text = text.replace(/^\ufeff/, '');
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c; }
    else if (c === '"') q = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.filter(r => r.some(x => x.trim()));
}
function normDate(v) {
  v = String(v || '').trim().replace(/[./]/g, '-');
  const m = v.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  return m ? `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}` : '';
}
function cleanRegs(list) {
  return list.map(r => ({
    model: String(r.model || '').trim(), country_code: String(r.country_code || '').trim().toUpperCase().slice(0, 2),
    authority: String(r.authority || '').trim(), reg_no: String(r.reg_no || '').trim(),
    status: REG_STATUSES.includes(String(r.status || '').trim()) ? String(r.status).trim() : 'Registered',
    reg_date: normDate(r.reg_date), expiry_date: normDate(r.expiry_date), notes: String(r.notes || '').trim(),
  })).filter(r => r.model && r.country_code);
}

// ═════════════════════════════ event binding
function bind(page, parts, q) {
  document.getElementById('logoHome').onclick = () => go('#/dashboard');
  document.getElementById('signOut').onclick = async () => { await api('logout', { body: {} }).catch(() => {}); S.me = null; S.data = null; location.hash = ''; render(); };
  document.querySelectorAll('[data-nav="settings"]').forEach(a => a.onclick = e => { if (!isRA()) { e.preventDefault(); raOnly(); } });
  document.querySelectorAll('[data-copy]').forEach(b => b.onclick = () => navigator.clipboard.writeText(b.dataset.copy)
    .then(() => toast(b.classList.contains('folderlink') ? 'Copied. Win+R → Ctrl+V → Enter 로 폴더를 여세요.' : 'Copied')));

  if (page === 'dashboard') {
    mountMap();
    const ls = document.getElementById('loadSample');
    if (ls) ls.onclick = async () => {
      if (await act({ action: 'replace', table: 'Registrations', rows: SAMPLE_REGS.map(([model, country_code, authority, status]) => ({ model, country_code, authority, status, notes: 'SAMPLE' })) })) render();
    };
  }

  if (page === 'list') {
    const setQ = (k, v) => { const n = new URLSearchParams(q); if (v) n.set(k, v); else n.delete(k); n.delete('page'); go('#/list?' + n.toString()); };
    const on = (id, ev, fn) => { const el = document.getElementById(id); if (el) el[ev] = fn; };
    on('fView', 'onchange', e => setQ('view', e.target.value));
    on('fCountry', 'onchange', e => setQ('country', e.target.value));
    on('fModel', 'onchange', e => setQ('model', e.target.value));
    on('fPrio', 'onchange', e => setQ('prio', e.target.value));
    on('fReq', 'onchange', e => setQ('requester', e.target.value));
    on('fMine', 'onchange', e => setQ('mine', e.target.checked ? '1' : ''));
    on('fAdv', 'onclick', () => {
      const n = new URLSearchParams(q);
      if (document.getElementById('fCountry')) { ['adv', 'country', 'model', 'prio', 'requester'].forEach(k => n.delete(k)); } else n.set('adv', '1');
      go('#/list?' + n.toString());
    });
    const fq = document.getElementById('fQ');
    fq.onkeydown = e => { if (e.key === 'Enter') setQ('q', fq.value.trim()); };
    fq.onblur = () => { if ((q.get('q') || '') !== fq.value.trim()) setQ('q', fq.value.trim()); };
    document.getElementById('csv').onclick = () => exportCSV(filterRequests(q));
    const pg = +q.get('page') || 1, page2 = p => { const n = new URLSearchParams(q); n.set('page', p); go('#/list?' + n.toString()); };
    const prev = document.getElementById('pgPrev'), next = document.getElementById('pgNext');
    if (prev) prev.onclick = () => page2(pg - 1);
    if (next) next.onclick = () => page2(pg + 1);
  }

  if (page === 'req') {
    const r = getReq(parts[1]) || requests()[0];
    if (!r) return;
    const sw = document.getElementById('dSwitch');
    sw.onchange = () => go('#/req/' + encodeURIComponent(sw.value));
    const post = async answer => {
      const body = document.getElementById('cBody').value.trim();
      if (!body) return toast('Please write a comment.', true);
      if (!(await act({ action: 'comment', req_no: r.req_no, body }))) return;
      render();
    };
    document.getElementById('cPost').onclick = () => post(false);

    const assign = document.getElementById('raAssign');
    if (assign) assign.onclick = async () => {
      if (await act({ action: 'update', req_no: r.req_no, patch: { assignee: S.me.name }, notes: [['field', `RA owner: Unassigned → ${S.me.name}`]] },
        'You are now the owner. Please set the status and planned delivery date.')) render();
    };
    const save = document.getElementById('raSave');
    if (save) save.onclick = async () => {
      const status = document.getElementById('raStatus').value, owner = document.getElementById('raOwner').value;
      const planned = document.getElementById('raPlanned').value, folder = document.getElementById('raFolder').value.trim();
      if (NEEDS_PLANNED.includes(status) && !planned) {
        document.getElementById('raErr').innerHTML = `<div class="alert err">Please set a planned delivery date for '${STATUS[status]}' so Sales can see the schedule.</div>`; return;
      }
      const patch = {}, notes = [];
      if (status !== r.status) {
        patch.status = status; notes.push(['status', `Status: ${STATUS[r.status]} → ${STATUS[status]}`]);
        if (status === 'closed') patch.delivered_date = todayKST();
      }
      if ((owner || '') !== (r.assignee || '')) { patch.assignee = owner; notes.push(['field', `RA owner: ${r.assignee || 'Unassigned'} → ${owner || 'Unassigned'}`]); }
      if ((planned || '') !== (r.planned_date || '')) { patch.planned_date = planned; notes.push(['field', `Planned delivery: ${r.planned_date || 'TBD'} → ${planned || 'TBD'}`]); }
      if (folder && folder !== r.folder_path) { patch.folder_path = folder; notes.push(['field', 'Folder path changed']); }
      if (!notes.length) return toast('Nothing changed.');
      if (await act({ action: 'update', req_no: r.req_no, patch, notes }, 'Saved.')) render();
    };
    const sx = document.getElementById('sCancel');
    if (sx) sx.onclick = () => {
      const reason = document.getElementById('sReason').value.trim();
      if (!reason) return toast('Please enter a reason.', true);
      modal('Cancel request', `<p>Cancel <b>${esc(r.req_no)}</b>?</p>`, [{ label: 'Back' }, { label: 'Cancel request', primary: true, onClick: async () => {
        if (!(await act({ action: 'comment', req_no: r.req_no, body: 'Cancellation reason: ' + reason }))) return;
        if (await act({ action: 'update', req_no: r.req_no, patch: { status: 'cancelled' }, notes: [['status', `Status: ${STATUS[r.status]} → ${STATUS.cancelled}`]] }, 'Request cancelled.')) render();
      } }]);
    };
  }

  if (page === 'settings') bindSettings(parts[1] || 'users');
}

function bindTable(draftKey, rerender) {
  document.querySelectorAll('.etable tr[data-i]').forEach(tr => {
    const i = +tr.dataset.i;
    tr.querySelectorAll('[data-k]').forEach(inp => {
      inp.oninput = inp.onchange = () => { S[draftKey][i][inp.dataset.k] = inp.type === 'checkbox' ? inp.checked : inp.value; };
    });
  });
  document.querySelectorAll('[data-del]').forEach(b => b.onclick = () => { S[draftKey].splice(+b.dataset.del, 1); rerender(); });
}
function bindSettings(tab) {
  const rerender = () => render();
  if (tab === 'users') {
    bindTable('usersDraft', rerender);
    document.getElementById('uAdd').onclick = () => { S.usersDraft.push({ name: '', team: '', email: '', role: 'sales', active: true }); rerender(); };
    document.getElementById('uSave').onclick = async () => {
      const rows = S.usersDraft.filter(u => String(u.name || '').trim()).map(u => ({ name: u.name.trim(), team: u.team || '', email: u.email || '', role: u.role || 'sales', active: u.active !== false }));
      if (!rows.some(u => u.active && u.role !== 'sales')) return toast('Keep at least one active RA user.', true);
      if (await act({ action: 'replace', table: 'Users', rows }, 'Users saved.')) { S.usersDraft = null; render(); }
    };
  }
  if (tab === 'registrations') {
    bindTable('regsDraft', rerender);
    document.getElementById('rAdd').onclick = () => { S.regsDraft.push({ model: '', country_code: 'US', status: 'Registered' }); rerender(); };
    document.getElementById('rCsv').onclick = () => downloadCSV([REG_COLS, ...S.regsDraft.map(r => REG_COLS.map(c => r[c] || ''))], `POTEC_registrations_${todayKST()}.csv`);
    document.getElementById('rUp').onchange = async e => {
      const f = e.target.files[0]; if (!f) return;
      const rows = parseCSV(await f.text());
      const head = rows.shift().map(h => h.trim().toLowerCase());
      if (!head.includes('model') || !head.includes('country_code')) return toast('CSV needs at least "model" and "country_code" columns.', true);
      S.regsDraft = cleanRegs(rows.map(r => Object.fromEntries(head.map((h, i) => [h, r[i]]))));
      toast(`${S.regsDraft.length} rows loaded. Press "Save registrations" to keep them.`);
      rerender();
    };
    const save = async (list, msg) => { if (await act({ action: 'replace', table: 'Registrations', rows: cleanRegs(list) }, msg)) { S.regsDraft = null; render(); } };
    document.getElementById('rSave').onclick = () => save(S.regsDraft, 'Registrations saved.');
    const ns = document.getElementById('rNoSample'); if (ns) ns.onclick = () => save(S.regsDraft.filter(r => r.notes !== 'SAMPLE'), 'Sample data removed.');
    const sm = document.getElementById('rSample');
    if (sm) sm.onclick = () => save(SAMPLE_REGS.map(([model, country_code, authority, status]) => ({ model, country_code, authority, status, notes: 'SAMPLE' })), 'Sample data loaded.');
  }
  if (tab === 'lists') {
    const lines = id => document.getElementById(id).value.split('\n').map(x => x.trim()).filter(Boolean);
    document.getElementById('lSave').onclick = async () => {
      const fav = document.getElementById('lFav').value.split(',').map(x => x.trim().toUpperCase()).filter(Boolean);
      for (const [key, value] of [['documents', lines('lDocs')], ['purposes', lines('lPurp')], ['legalization', lines('lLegal')], ['ask_legalization', document.getElementById('lAskLegal').checked], ['favorite_countries', fav]]) {
        if (!(await act({ action: 'save_setting', key, value }))) return;
      }
      S.flash = 'Lists saved. 구글 폼 선택지도 업데이트되었습니다.'; render();
    };
  }
  if (tab === 'folder') {
    document.getElementById('fSave').onclick = async () => {
      const v = id => document.getElementById(id).value.trim();
      const items = [['folder_root', v('fRoot')], ['sub_folders', v('fSubs').split(',').map(x => x.trim()).filter(Boolean)],
        ['ra_emails', v('fMails').split(',').map(x => x.trim()).filter(Boolean)], ['app_url', v('fUrl')]];
      for (const [key, value] of items) if (!(await act({ action: 'save_setting', key, value }))) return;
      S.flash = 'Saved.'; render();
    };
  }
}

// ═════════════════════════════ start
(async () => {
  showLoading(true);
  try { S.me = await api('me'); } catch (e) { S.me = null; } finally { showLoading(false); }
  render();
})();
