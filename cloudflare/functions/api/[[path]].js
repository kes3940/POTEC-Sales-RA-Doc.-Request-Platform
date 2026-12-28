/**
 * Cloudflare Pages Function: /api/*
 *
 * 브라우저와 Google Apps Script(구글 시트) 사이의 문지기입니다.
 *  - 팀 비밀번호 로그인 → 서명된 쿠키(세션) 발급
 *  - 구글 시트 토큰(GAS_TOKEN)은 여기에만 있고 브라우저로 나가지 않습니다
 *  - 영업 계정은 할 수 있는 일(댓글, 본인 요청 수령확인/취소)만 허용합니다
 *
 * 환경 변수 (Cloudflare → Pages 프로젝트 → Settings → Variables and Secrets)
 *   GAS_URL, GAS_TOKEN, SALES_PASSWORD, RA_PASSWORD, SESSION_SECRET(선택)
 */

const COOKIE = 'potec_session';
const SESSION_HOURS = 12;
const CACHE_MS = 8000;
const enc = new TextEncoder();

let memo = { at: 0, data: null };   // short cache per worker instance

// ───────────────────────── helpers
const json = (obj, status = 200, headers = {}) =>
  new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...headers } });

function b64url(buf) {
  const bytes = buf instanceof ArrayBuffer ? new Uint8Array(buf) : buf;
  let s = '';
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function b64urlDecode(str) {
  const s = str.replace(/-/g, '+').replace(/_/g, '/');
  const bin = atob(s + '==='.slice((s.length + 3) % 4));
  return new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0)));
}
async function sign(secret, msg) {
  const key = await crypto.subtle.importKey('raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return b64url(await crypto.subtle.sign('HMAC', key, enc.encode(msg)));
}
function safeEqual(a, b) {
  a = String(a); b = String(b);
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}
const secretOf = env => env.SESSION_SECRET || ('s:' + env.GAS_TOKEN + ':' + (env.RA_PASSWORD || ''));

async function makeCookie(env, user, secure) {
  const payload = b64url(enc.encode(JSON.stringify({ name: user.name, role: user.role, exp: Date.now() + SESSION_HOURS * 3600e3 })));
  const token = payload + '.' + (await sign(secretOf(env), payload));
  return `${COOKIE}=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${SESSION_HOURS * 3600}${secure ? '; Secure' : ''}`;
}
async function readSession(request, env) {
  const m = (request.headers.get('Cookie') || '').match(new RegExp(COOKIE + '=([^;]+)'));
  if (!m) return null;
  const [payload, sig] = m[1].split('.');
  if (!payload || !sig || !safeEqual(sig, await sign(secretOf(env), payload))) return null;
  try {
    const s = JSON.parse(b64urlDecode(payload));
    return s.exp > Date.now() ? s : null;
  } catch (e) { return null; }
}

// ───────────────────────── Google Apps Script
async function gasGet(env, fresh = false) {
  if (!fresh && memo.data && Date.now() - memo.at < CACHE_MS) return memo.data;
  const r = await fetch(env.GAS_URL + (env.GAS_URL.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(env.GAS_TOKEN), { redirect: 'follow' });
  let d;
  try { d = await r.json(); } catch (e) { throw new Error('Google Apps Script returned non-JSON (HTTP ' + r.status + '). Check the web app deployment (access: Anyone).'); }
  if (!d.ok) throw new Error('Google Apps Script error: ' + d.error);
  memo = { at: Date.now(), data: d };
  return d;
}
async function gasPost(env, body) {
  const r = await fetch(env.GAS_URL, {
    method: 'POST', redirect: 'follow',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token: env.GAS_TOKEN, ...body }),
  });
  memo = { at: 0, data: null };
  let d;
  try { d = await r.json(); } catch (e) { throw new Error('Google Apps Script returned non-JSON (HTTP ' + r.status + ').'); }
  if (!d.ok) throw new Error('Google Apps Script error: ' + d.error);
  return d;
}
const isActive = u => !['false', '0', 'no', ''].includes(String(u.active).trim().toLowerCase());
const isRA = s => s && (s.role === 'ra' || s.role === 'admin');

// ───────────────────────── routes
async function route(request, env, path) {
  const method = request.method;
  const secure = new URL(request.url).protocol === 'https:';

  if (path === 'users' && method === 'GET') {
    const d = await gasGet(env);
    const users = (d.users || []).filter(isActive).map(u => ({ name: u.name, team: u.team, role: u.role || 'sales' }));
    return json({ users });
  }

  if (path === 'login' && method === 'POST') {
    const { name, password } = await request.json();
    const d = await gasGet(env, true);
    const u = (d.users || []).filter(isActive).find(x => x.name === name);
    if (!u) return json({ error: 'Unknown user' }, 401);
    const role = u.role || 'sales';
    const expected = (role === 'ra' || role === 'admin') ? env.RA_PASSWORD : env.SALES_PASSWORD;
    if (!expected || !safeEqual(password || '', expected)) return json({ error: 'Incorrect password.' }, 401);
    return json({ name: u.name, role }, 200, { 'Set-Cookie': await makeCookie(env, { name: u.name, role }, secure) });
  }

  if (path === 'logout') {
    return json({ ok: true }, 200, { 'Set-Cookie': `${COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0` });
  }

  const s = await readSession(request, env);
  if (!s) return json({ error: 'Not signed in' }, 401);

  if (path === 'me') return json({ name: s.name, role: s.role });

  if (path === 'data' && method === 'GET') {
    const d = await gasGet(env, new URL(request.url).searchParams.has('fresh'));
    return json({
      requests: d.requests || [], history: d.history || [], registrations: d.registrations || [],
      users: (d.users || []).map(u => ({ name: u.name, team: u.team, email: isRA(s) ? u.email : '', role: u.role, active: isActive(u) })),
      settings: d.settings || {}, form_url: d.form_url || '',
    });
  }

  if (path === 'action' && method === 'POST') {
    const b = await request.json();
    const user = s.name;
    if (!isRA(s)) {
      // Sales: comments, and closing / cancelling / answering their own requests
      if (b.action === 'comment') {
        return json(await gasPost(env, { action: 'comment', req_no: b.req_no, body: String(b.body || ''), user }));
      }
      if (b.action === 'update') {
        const d = await gasGet(env, true);
        const r = (d.requests || []).find(x => x.req_no === b.req_no);
        if (!r || r.requester !== user) return json({ error: 'You can only change your own requests.' }, 403);
        const st = (b.patch || {}).status;
        const ok = Object.keys(b.patch || {}).length === 1 && (
          (st === 'closed' && r.status === 'delivered') ||
          (st === 'cancelled' && ['submitted', 'reviewing', 'info_needed', 'in_progress', 'waiting_external', 'on_hold'].includes(r.status)) ||
          (st === 'reviewing' && r.status === 'info_needed'));
        if (!ok) return json({ error: 'Not allowed for Sales accounts.' }, 403);
        return json(await gasPost(env, { action: 'update', req_no: b.req_no, patch: { status: st }, notes: b.notes || [], user }));
      }
      return json({ error: 'RA only' }, 403);
    }
    const allowed = ['create', 'update', 'comment', 'save_setting', 'replace'];
    if (!allowed.includes(b.action)) return json({ error: 'Unknown action' }, 400);
    const { action, ...rest } = b;
    return json(await gasPost(env, { ...rest, action, user }));
  }

  return json({ error: 'Not found' }, 404);
}

export async function onRequest({ request, env, params }) {
  if (!env.GAS_URL || !env.GAS_TOKEN) return json({ error: 'GAS_URL / GAS_TOKEN are not set in Cloudflare settings.' }, 500);
  const path = [].concat(params.path || []).join('/');
  try {
    return await route(request, env, path);
  } catch (e) {
    return json({ error: String(e && e.message || e) }, 502);
  }
}
