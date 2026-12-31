/**
 * POTEC Sales → RA Document Request Platform – Google side
 *
 * 이 스크립트 하나로 다음을 합니다.
 *  1) setup() 한 번 실행 → 시트 5개(Requests, History, Registrations, Users, Settings)와 Google Form 자동 생성
 *  2) 영업이 Google Form을 제출하면 → 요청번호(R26-0001)·서버 폴더 경로를 만들고 Requests 시트에 기록, RA에게 메일 알림
 *  3) 웹 앱(Web App)으로 배포하면 → Streamlit 앱이 이 시트를 데이터베이스처럼 읽고 씁니다 (토큰으로 보호)
 *
 * 설치 방법은 google-apps-script/README.md 를 보세요.
 */

// ─────────────────────────────────────────────────────────────────────────
// 기본값 (Settings 시트에서 바꿀 수 있음)
// ─────────────────────────────────────────────────────────────────────────
var TZ = 'Asia/Seoul';
var LETTER_DOC = 'Letter / Declaration';

var DEFAULT_SETTINGS = {
  folder_root: '\\\\fileserver\\RA\\30_해외등록',
  sub_folders: ['01_요청자료', '02_작업본', '03_전달본'],
  purposes: ['New Registration', 'Renewal', 'Change Registration', 'Tender', 'Dealer Registration', 'Other'],
  documents: [
    'CFS (Certificate of Free Sale)', 'ISO 13485 Certificate', 'CE Certificate (MDR)',
    'EU Declaration of Conformity', 'Letter of Authorization (LoA)', LETTER_DOC,
    'MFDS License / Manufacturing Certificate', 'Technical File Summary (STED)', 'Instructions for Use',
    'Labels / Product Photos', 'Test Reports (IEC 60601 etc.)', 'Risk Management / Clinical Evaluation Summary', 'Other'
  ],
  legalization: ['Not required', 'Notarization', 'Apostille', 'Embassy Legalization', 'Not sure (RA to check)'],
  ask_legalization: false, // 공증/아포스티유 문항을 폼에 보일지 (RA가 공증 업무를 맡으면 true)
  favorite_countries: ['US', 'JP', 'CN', 'BR', 'MX', 'IN', 'VN', 'TH', 'ID', 'SA', 'AE', 'TR', 'RU', 'AU'],
  ra_emails: [],          // 새 요청 알림을 받을 RA 메일 주소
  app_url: '',            // 앱 주소 (메일 안 "앱에서 보기" 링크)
  notify_requester: false // 요청자에게 '접수 완료' 메일 보내기 (보내는 주소가 이 구글 계정이라 일단 끔)
};

var DEFAULT_USERS = [
  ['Sales User 1', 'Overseas Sales 1', '', 'sales', true],
  ['Sales User 2', 'Overseas Sales 2', '', 'sales', true],
  ['Sunny', 'RA', '', 'ra', true]
];

var COUNTRIES = {
  AE: 'United Arab Emirates', AR: 'Argentina', AT: 'Austria', AU: 'Australia', AZ: 'Azerbaijan',
  BD: 'Bangladesh', BE: 'Belgium', BG: 'Bulgaria', BH: 'Bahrain', BO: 'Bolivia', BR: 'Brazil',
  BY: 'Belarus', CA: 'Canada', CH: 'Switzerland', CL: 'Chile', CN: 'China', CO: 'Colombia',
  CR: 'Costa Rica', CY: 'Cyprus', CZ: 'Czechia', DE: 'Germany', DK: 'Denmark', DO: 'Dominican Republic',
  DZ: 'Algeria', EC: 'Ecuador', EE: 'Estonia', EG: 'Egypt', ES: 'Spain', ET: 'Ethiopia', FI: 'Finland',
  FR: 'France', GB: 'United Kingdom', GE: 'Georgia', GH: 'Ghana', GR: 'Greece', GT: 'Guatemala',
  HK: 'Hong Kong', HN: 'Honduras', HR: 'Croatia', HU: 'Hungary', ID: 'Indonesia', IE: 'Ireland',
  IL: 'Israel', IN: 'India', IQ: 'Iraq', IR: 'Iran', IS: 'Iceland', IT: 'Italy', JO: 'Jordan',
  JP: 'Japan', KE: 'Kenya', KG: 'Kyrgyzstan', KH: 'Cambodia', KR: 'South Korea', KW: 'Kuwait',
  KZ: 'Kazakhstan', LA: 'Laos', LB: 'Lebanon', LK: 'Sri Lanka', LT: 'Lithuania', LU: 'Luxembourg',
  LV: 'Latvia', LY: 'Libya', MA: 'Morocco', MD: 'Moldova', MM: 'Myanmar', MN: 'Mongolia', MO: 'Macao',
  MT: 'Malta', MX: 'Mexico', MY: 'Malaysia', NG: 'Nigeria', NL: 'Netherlands', NO: 'Norway', NP: 'Nepal',
  NZ: 'New Zealand', OM: 'Oman', PA: 'Panama', PE: 'Peru', PH: 'Philippines', PK: 'Pakistan',
  PL: 'Poland', PT: 'Portugal', PY: 'Paraguay', QA: 'Qatar', RO: 'Romania', RS: 'Serbia', RU: 'Russia',
  SA: 'Saudi Arabia', SE: 'Sweden', SG: 'Singapore', SI: 'Slovenia', SK: 'Slovakia', SV: 'El Salvador',
  SY: 'Syria', TH: 'Thailand', TJ: 'Tajikistan', TN: 'Tunisia', TR: 'Türkiye', TW: 'Taiwan',
  TZ: 'Tanzania', UA: 'Ukraine', UG: 'Uganda', US: 'United States', UY: 'Uruguay', UZ: 'Uzbekistan',
  VE: 'Venezuela', VN: 'Vietnam', YE: 'Yemen', ZA: 'South Africa', ZM: 'Zambia', ZW: 'Zimbabwe'
};

// 시트 구조 (첫 행 = 머리글). 순서를 바꾸지 마세요.
var SCHEMA = {
  Requests: ['req_no', 'created_at', 'updated_at', 'requester', 'requester_email', 'country_code', 'dealer', 'models',
             'purpose', 'documents', 'letter_content', 'doc_format', 'copies', 'legalization', 'priority', 'details',
             'ref_link', 'status', 'assignee', 'planned_date', 'delivered_date', 'folder_path', 'source'],
  History: ['created_at', 'req_no', 'author', 'kind', 'body'],
  Registrations: ['model', 'country_code', 'authority', 'reg_no', 'status', 'reg_date', 'expiry_date', 'notes'],
  Users: ['name', 'team', 'email', 'role', 'active'],
  Settings: ['key', 'value']
};
var LIST_SEP = ' | ';   // 시트 한 칸에 여러 값을 넣을 때 구분자 (models, documents)

// Form 질문 제목 (onFormSubmit 에서 이 제목으로 답을 찾습니다)
var Q = {
  name: 'Your name / 요청자 이름',
  country: 'Country / 국가',
  dealer: 'Dealer / Local Registration Agent',
  models: 'Model(s) / 모델',
  purpose: 'Purpose / 목적',
  documents: 'Requested Documents / 요청 문서',
  letter: 'Letter / Declaration – content',
  format: 'Format',
  copies: 'No. of hard copies',
  priority: 'Priority',
  legal: 'Notarization / Apostille',
  details: 'Details',
  ref: 'Reference link'
};

// ─────────────────────────────────────────────────────────────────────────
// 1. 설치: setup() 을 한 번 실행하세요
// ─────────────────────────────────────────────────────────────────────────
function setup() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  Object.keys(SCHEMA).forEach(function (name) {
    var sh = ss.getSheetByName(name) || ss.insertSheet(name);
    var head = SCHEMA[name];
    sh.getRange(1, 1, 1, head.length).setValues([head]).setFontWeight('bold').setBackground('#EAF2FD');
    sh.setFrozenRows(1);
    sh.getRange(2, 1, sh.getMaxRows() - 1, head.length).setNumberFormat('@');  // 날짜가 자동 변환되지 않도록 텍스트 서식
  });
  var users = ss.getSheetByName('Users');
  if (users.getLastRow() < 2) users.getRange(2, 1, DEFAULT_USERS.length, 5).setValues(DEFAULT_USERS);
  var have = readTable_('Settings').map(function (r) { return r.key; });
  Object.keys(DEFAULT_SETTINGS).forEach(function (k) { if (have.indexOf(k) < 0) writeSetting_(k, DEFAULT_SETTINGS[k]); });
  var s1 = ss.getSheetByName('Sheet1') || ss.getSheetByName('시트1');
  if (s1 && s1.getLastRow() === 0 && ss.getSheets().length > 1) ss.deleteSheet(s1);

  var props = PropertiesService.getScriptProperties();
  if (!props.getProperty('API_TOKEN')) props.setProperty('API_TOKEN', Utilities.getUuid().replace(/-/g, ''));

  var form = getForm_();
  if (!form) {
    form = FormApp.create('POTEC – Document Request Form (해외 등록 서류 요청)');
    props.setProperty('FORM_ID', form.getId());
    form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());   // 원본 응답도 백업으로 남김
    buildForm_(form);
  }
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'onFormSubmit') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('onFormSubmit').forForm(form).onFormSubmit().create();

  var msg = [
    '✅ 설치 완료',
    'Google Form (영업용 링크): ' + form.getPublishedUrl(),
    'Form 편집: ' + form.getEditUrl(),
    'API_TOKEN (Streamlit Secrets 의 GAS_TOKEN 에 붙여 넣기): ' + props.getProperty('API_TOKEN'),
    '다음 단계: 배포 → 새 배포 → 웹 앱 (실행: 나, 액세스: 모든 사용자) → URL을 GAS_URL 로'
  ].join('\n');
  Logger.log(msg);
  return msg;
}

/** 토큰·폼 링크를 다시 보고 싶을 때 실행 */
function showInfo() {
  var form = getForm_();
  var msg = 'Form: ' + (form ? form.getPublishedUrl() : '(없음 – setup 실행)') +
            '\nAPI_TOKEN: ' + PropertiesService.getScriptProperties().getProperty('API_TOKEN');
  Logger.log(msg);
  return msg;
}

function getForm_() {
  var id = PropertiesService.getScriptProperties().getProperty('FORM_ID');
  if (!id) return null;
  try { return FormApp.openById(id); } catch (e) { return null; }
}

function countryChoices_(s) {
  var fav = (s.favorite_countries || []).filter(function (c) { return COUNTRIES[c]; });
  var rest = Object.keys(COUNTRIES).filter(function (c) { return fav.indexOf(c) < 0; })
    .sort(function (a, b) { return COUNTRIES[a] < COUNTRIES[b] ? -1 : 1; });
  return fav.concat(rest).map(function (c) { return COUNTRIES[c] + ' (' + c + ')'; });
}

function buildForm_(form) {
  var s = readSettings_();
  form.setDescription('영업 → RA 해외 등록 서류 요청서입니다. 제출하면 요청번호가 매겨지고, 진행 상황은 RA가 앱에서 업데이트합니다.\n' +
                      'Letter / Declaration 을 고른 경우 아래 내용란을 꼭 적어 주세요.');
  form.setCollectEmail(true);
  form.setProgressBar(false);
  form.setConfirmationMessage('제출되었습니다. 요청번호와 서버 폴더 경로를 메일로 보내 드립니다. / Submitted. You will receive the request number by e-mail.');
  form.addTextItem().setTitle(Q.name).setRequired(true);
  form.addListItem().setTitle(Q.country).setHelpText('자주 쓰는 국가가 위에 있습니다').setChoiceValues(countryChoices_(s)).setRequired(true);
  form.addTextItem().setTitle(Q.dealer);
  form.addTextItem().setTitle(Q.models).setHelpText('여러 모델은 쉼표(,)로 구분. 예: PRK-8000, AKR 500').setRequired(true);
  form.addListItem().setTitle(Q.purpose).setChoiceValues(s.purposes).setRequired(true);
  form.addCheckboxItem().setTitle(Q.documents).setChoiceValues(s.documents).setRequired(true);
  form.addParagraphTextItem().setTitle(Q.letter).setHelpText('Letter / Declaration 을 고른 경우 필수: 수신처, 목적, 선언할 문구');
  form.addCheckboxItem().setTitle(Q.format).setChoiceValues(['Hard Copy', 'Soft Copy']).setRequired(true);
  form.addTextItem().setTitle(Q.copies).setHelpText('Hard Copy 인 경우. 예: 원본 2부');
  form.addMultipleChoiceItem().setTitle(Q.priority)
      .setHelpText('🔴 High: 1주 이내 / 🟠 Medium: 2~3주 / 🟢 Low: 일정 여유').setChoiceValues(['High', 'Medium', 'Low']).setRequired(true);
  form.addParagraphTextItem().setTitle(Q.details).setHelpText('현지 요구사항, 딜러 메일 요약, 마감일 등');
  form.addTextItem().setTitle(Q.ref).setHelpText('현지 양식·메일 공유 링크 (선택)');
  syncLegalItem_(form, s);
}

/** Settings 의 목록(목적, 문서, 공증, 자주 쓰는 국가)을 Form 선택지에 반영 */
function refreshFormChoices() {
  var form = getForm_();
  if (!form) return;
  var s = readSettings_();
  var map = {};
  map[Q.country] = countryChoices_(s);
  map[Q.purpose] = s.purposes;
  map[Q.documents] = s.documents;
  map[Q.legal] = s.legalization;
  form.getItems().forEach(function (it) {
    var v = map[it.getTitle()];
    if (!v || !v.length) return;
    var t = it.getType();
    if (t === FormApp.ItemType.LIST) it.asListItem().setChoiceValues(v);
    if (t === FormApp.ItemType.CHECKBOX) it.asCheckboxItem().setChoiceValues(v);
  });
  syncLegalItem_(form, s);
}

/** 공증/아포스티유 문항: Settings 의 ask_legalization 이 true 일 때만 폼에 둔다 (Priority 바로 다음). */
function syncLegalItem_(form, s) {
  var items = form.getItems();
  var legal = null, prio = -1;
  items.forEach(function (it, i) {
    if (it.getTitle() === Q.legal) legal = it;
    if (it.getTitle() === Q.priority) prio = i;
  });
  if (!s.ask_legalization) {
    if (legal) form.deleteItem(legal);
    return;
  }
  if (legal) return;
  var item = form.addListItem().setTitle(Q.legal).setChoiceValues(s.legalization).setRequired(true);
  if (prio >= 0) form.moveItem(form.getItems().length - 1, prio + 1);
  return item;
}

/** Apps Script 편집기에서 직접 실행해도 됩니다: 공증 문항 숨기기 / 다시 보이기 */
function hideNotarization() { writeSetting_('ask_legalization', false); refreshFormChoices(); }
function showNotarization() { writeSetting_('ask_legalization', true); refreshFormChoices(); }

// ─────────────────────────────────────────────────────────────────────────
// 2. Form 제출 처리
// ─────────────────────────────────────────────────────────────────────────
function onFormSubmit(e) {
  var a = {};
  e.response.getItemResponses().forEach(function (ir) { a[ir.getItem().getTitle()] = ir.getResponse(); });
  var arr = function (v) { return Array.isArray(v) ? v : (v ? [v] : []); };
  var str = function (v) { return Array.isArray(v) ? v.join(', ') : String(v || '').trim(); };
  var m = /\(([A-Z]{2})\)\s*$/.exec(str(a[Q.country]));
  var formats = arr(a[Q.format]);
  var data = {
    requester: str(a[Q.name]) || 'Unknown',
    requester_email: e.response.getRespondentEmail() || '',
    country_code: m ? m[1] : str(a[Q.country]).slice(0, 2).toUpperCase(),
    dealer: str(a[Q.dealer]),
    models: str(a[Q.models]).replace(/;/g, ',').split(',').map(function (x) { return x.trim(); }).filter(String),
    purpose: str(a[Q.purpose]),
    documents: arr(a[Q.documents]),
    letter_content: str(a[Q.letter]),
    doc_format: ['Hard Copy', 'Soft Copy'].filter(function (f) { return formats.indexOf(f) >= 0; }).join(', '),
    copies: formats.indexOf('Hard Copy') >= 0 ? str(a[Q.copies]) : '',
    legalization: str(a[Q.legal]),
    priority: str(a[Q.priority]) || 'Medium',
    details: str(a[Q.details]),
    ref_link: str(a[Q.ref]),
    source: 'form'
  };
  createRequest_(data, data.requester);
}

// ─────────────────────────────────────────────────────────────────────────
// 3. 웹 앱 API (Streamlit 앱이 호출)
// ─────────────────────────────────────────────────────────────────────────
function doGet(e) {
  var p = (e && e.parameter) || {};
  if (!checkToken_(p.token)) return json_({ ok: false, error: 'unauthorized' });
  if (p.action === 'ping') return json_({ ok: true });
  return json_({
    ok: true,
    requests: readTable_('Requests'),
    history: readTable_('History'),
    registrations: readTable_('Registrations'),
    users: readTable_('Users'),
    settings: readSettings_(),
    form_url: (getForm_() || { getPublishedUrl: function () { return ''; } }).getPublishedUrl()
  });
}

function doPost(e) {
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return json_({ ok: false, error: 'bad json' }); }
  if (!checkToken_(b.token)) return json_({ ok: false, error: 'unauthorized' });
  try {
    switch (b.action) {
      case 'create':
        return json_({ ok: true, req_no: createRequest_(b.data, b.user, true) });
      case 'update':
        updateRequest_(b.req_no, b.patch || {}, b.notes || [], b.user);
        return json_({ ok: true });
      case 'comment':
        addHistory_(b.req_no, b.user, 'comment', b.body);
        updateRequest_(b.req_no, {}, [], b.user);
        return json_({ ok: true });
      case 'save_setting':
        writeSetting_(b.key, b.value);
        if (['purposes', 'documents', 'legalization', 'ask_legalization', 'favorite_countries'].indexOf(b.key) >= 0) refreshFormChoices();
        return json_({ ok: true });
      case 'replace':
        if (['Users', 'Registrations'].indexOf(b.table) < 0) throw new Error('table not allowed');
        replaceTable_(b.table, b.rows || []);
        return json_({ ok: true, count: (b.rows || []).length });
      default:
        return json_({ ok: false, error: 'unknown action' });
    }
  } catch (err) {
    return json_({ ok: false, error: String(err && err.message || err) });
  }
}

function checkToken_(t) {
  var tok = PropertiesService.getScriptProperties().getProperty('API_TOKEN');
  return !!tok && t === tok;
}

function json_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

// ─────────────────────────────────────────────────────────────────────────
// 업무 규칙
// ─────────────────────────────────────────────────────────────────────────
function now_() { return Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss'); }

// 폴더 이름에 못 쓰는 글자와, 복사 명령(cmd)을 깨뜨릴 수 있는 % ! ^ 와 제어문자를 뺀다
function safeSeg_(s) { return String(s).replace(/[\/\\:*?"<>|%!^\x00-\x1f\x7f]/g, '').trim().split(/\s+/).join('_'); }

// 폴더 규칙: 기본위치\국가명\딜러\요청번호_모델명_요청날짜 (딜러가 비어 있으면 No_Dealer)
function buildFolderPath_(s, reqNo, cc, models, created, dealer) {
  var en = COUNTRIES[cc] || cc;
  var dl = safeSeg_(dealer || '') || 'No_Dealer';
  var ms = (models || []).filter(String);
  var part = !ms.length ? 'GENERAL' : (ms.length >= 3 ? 'MULTI' : ms.map(safeSeg_).join('+'));
  var root = String(s.folder_root || '').replace(/\\+$/, '');
  var yymmdd = created.slice(2, 4) + created.slice(5, 7) + created.slice(8, 10);
  return root + '\\' + safeSeg_(en) + '\\' + dl + '\\' + reqNo + '_' + part + '_' + yymmdd;
}

/** 요청번호 발급 + Requests 행 추가 + 이력 + 메일. 동시에 두 건이 들어와도 번호가 겹치지 않도록 잠금 사용 */
function createRequest_(data, user, fromApp) {
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  var reqNo, row;
  try {
    var s = readSettings_();
    var ts = now_();
    var prefix = 'R' + ts.slice(2, 4) + '-';
    var max = 0;
    readTable_('Requests').forEach(function (r) {
      if (String(r.req_no).indexOf(prefix) === 0) max = Math.max(max, parseInt(String(r.req_no).slice(prefix.length), 10) || 0);
    });
    reqNo = prefix + ('000' + (max + 1)).slice(-4);
    var models = Array.isArray(data.models) ? data.models : String(data.models || '').split(',').map(function (x) { return x.trim(); }).filter(String);
    var docs = Array.isArray(data.documents) ? data.documents : String(data.documents || '').split(LIST_SEP).filter(String);
    row = {
      req_no: reqNo, created_at: ts, updated_at: ts, requester: user || data.requester || 'Unknown',
      requester_email: data.requester_email || '', country_code: String(data.country_code || '').toUpperCase(),
      dealer: data.dealer || '', models: models.join(LIST_SEP), purpose: data.purpose || '',
      documents: docs.join(LIST_SEP), letter_content: data.letter_content || '', doc_format: data.doc_format || '',
      copies: data.copies || '', legalization: data.legalization || '', priority: data.priority || 'Medium',
      details: data.details || '', ref_link: data.ref_link || '', status: 'submitted', assignee: '',
      planned_date: '', delivered_date: '', folder_path: '', source: data.source || (fromApp ? 'app' : 'form')
    };
    row.folder_path = buildFolderPath_(s, reqNo, row.country_code, models, ts, row.dealer);
    appendRow_('Requests', row);
    addHistory_(reqNo, row.requester, 'created', 'Request submitted' + (row.source === 'form' ? ' (Google Form)' : ''));
  } finally {
    lock.releaseLock();
  }
  try { notify_(row); } catch (err) { console.log('mail failed: ' + err); }
  return reqNo;
}

function updateRequest_(reqNo, patch, notes, user) {
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var sh = sheet_('Requests');
    var head = SCHEMA.Requests;
    var data = sh.getDataRange().getValues();
    var idx = -1;
    for (var i = 1; i < data.length; i++) if (String(data[i][0]) === String(reqNo)) { idx = i; break; }
    if (idx < 0) throw new Error('request not found: ' + reqNo);
    var rowVals = data[idx].map(cell_);
    var old = {};
    head.forEach(function (h, j) { old[h] = rowVals[j]; });
    var p = {};
    Object.keys(patch).forEach(function (k) { if (head.indexOf(k) >= 0 && k !== 'req_no') p[k] = patch[k] == null ? '' : String(patch[k]); });
    if (p.status === 'closed' && old.status !== 'closed' && !p.delivered_date) p.delivered_date = now_().slice(0, 10);
    p.updated_at = now_();
    Object.keys(p).forEach(function (k) { rowVals[head.indexOf(k)] = p[k]; });
    sh.getRange(idx + 1, 1, 1, head.length).setValues([rowVals]);
    (notes || []).forEach(function (n) { addHistory_(reqNo, user, n[0], n[1]); });
  } finally {
    lock.releaseLock();
  }
}

function addHistory_(reqNo, user, kind, body) {
  appendRow_('History', { created_at: now_(), req_no: reqNo, author: user || '', kind: kind, body: body || '' });
}

function notify_(row) {
  var s = readSettings_();
  var base = s.app_url ? String(s.app_url).replace(/\/$/, '') : '';
  var link = !base ? '' : (base.indexOf('streamlit.app') >= 0 ? base + '/?req=' + row.req_no : base + '/#/req/' + row.req_no);
  var country = (COUNTRIES[row.country_code] || row.country_code) + ' (' + row.country_code + ')';
  var lines = [
    'Request No.: ' + row.req_no,
    'Requester: ' + row.requester + (row.requester_email ? ' <' + row.requester_email + '>' : ''),
    'Country: ' + country,
    'Model(s): ' + row.models.split(LIST_SEP).join(', '),
    'Purpose: ' + row.purpose,
    'Documents: ' + row.documents.split(LIST_SEP).join(', '),
    row.letter_content ? 'Letter / Declaration: ' + row.letter_content : '',
    'Format: ' + row.doc_format + (row.copies ? ' (' + row.copies + ')' : ''),
    'Priority: ' + row.priority,
    row.legalization ? 'Notarization / Apostille: ' + row.legalization : '',
    row.details ? 'Details: ' + row.details : '',
    row.ref_link ? 'Reference: ' + row.ref_link : '',
    '',
    'Server folder: ' + row.folder_path,
    link ? 'Open in app: ' + link : ''
  ].filter(function (x) { return x !== ''; }).join('\n');
  var ra = (s.ra_emails || []).filter(String);
  if (ra.length) {
    MailApp.sendEmail(ra.join(','), '[Doc Request] ' + row.req_no + ' · ' + country + ' · ' + row.priority, lines,
                      row.requester_email ? { replyTo: row.requester_email } : {});
  }
  if (s.notify_requester === true && row.requester_email) {
    MailApp.sendEmail(row.requester_email, '[Doc Request] 접수 완료 ' + row.req_no,
      '요청이 접수되었습니다. 진행 상황은 RA가 업데이트합니다.\n' +
      '현지 양식 파일이 있으면 RA에게 보내 주세요.\n\n' + lines,
      ra.length ? { replyTo: ra.join(',') } : {});
  }
}

// ─────────────────────────────────────────────────────────────────────────
// 시트 읽기/쓰기 도우미
// ─────────────────────────────────────────────────────────────────────────
function sheet_(name) {
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(name);
  if (!sh) throw new Error('sheet missing: ' + name + ' (setup 을 실행하세요)');
  return sh;
}

function cell_(v) {
  if (v instanceof Date) {
    var hasTime = v.getHours() || v.getMinutes() || v.getSeconds();
    return Utilities.formatDate(v, TZ, hasTime ? 'yyyy-MM-dd HH:mm:ss' : 'yyyy-MM-dd');
  }
  return v === null || v === undefined ? '' : v;
}

function readTable_(name) {
  var sh = sheet_(name);
  var head = SCHEMA[name];
  var n = sh.getLastRow() - 1;
  if (n < 1) return [];
  return sh.getRange(2, 1, n, head.length).getValues()
    .filter(function (r) { return r.some(function (c) { return c !== '' && c !== null; }); })
    .map(function (r) { var o = {}; head.forEach(function (h, j) { o[h] = cell_(r[j]); }); return o; });
}

function appendRow_(name, obj) {
  var head = SCHEMA[name];
  var sh = sheet_(name);
  var vals = head.map(function (h) { var v = obj[h]; return v === undefined || v === null ? '' : (typeof v === 'boolean' ? v : String(v)); });
  sh.getRange(sh.getLastRow() + 1, 1, 1, head.length).setNumberFormat('@').setValues([vals]);
}

function replaceTable_(name, rows) {
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var head = SCHEMA[name];
    var sh = sheet_(name);
    if (sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, head.length).clearContent();
    if (!rows.length) return;
    var vals = rows.map(function (o) {
      return head.map(function (h) { var v = o[h]; return v === undefined || v === null ? '' : (typeof v === 'boolean' ? v : String(v)); });
    });
    sh.getRange(2, 1, vals.length, head.length).setNumberFormat('@').setValues(vals);
  } finally {
    lock.releaseLock();
  }
}

function readSettings_() {
  var out = {};
  readTable_('Settings').forEach(function (r) {
    try { out[r.key] = JSON.parse(r.value); } catch (e) { out[r.key] = r.value; }
  });
  Object.keys(DEFAULT_SETTINGS).forEach(function (k) { if (!(k in out)) out[k] = DEFAULT_SETTINGS[k]; });
  return out;
}

function writeSetting_(key, value) {
  var sh = sheet_('Settings');
  var data = sh.getDataRange().getValues();
  var json = JSON.stringify(value);
  for (var i = 1; i < data.length; i++) {
    if (data[i][0] === key) { sh.getRange(i + 1, 2).setNumberFormat('@').setValue(json); return; }
  }
  sh.getRange(sh.getLastRow() + 1, 1, 1, 2).setNumberFormat('@').setValues([[key, json]]);
}
