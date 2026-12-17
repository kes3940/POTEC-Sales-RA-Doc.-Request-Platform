"""해외 등록 서류 요청 플랫폼 (Streamlit)

영업이 RA에 해외 등록 서류를 요청하고, 진행 상황 / 전달 예정일 / 서버 폴더 경로를
한 화면에서 확인한다.

데이터 저장:
  - Streamlit secrets 에 DATABASE_URL 이 있으면 그 DB(예: Supabase Postgres)를 사용
  - 없으면 로컬 SQLite 파일(reg_request.db)을 사용 (데모용: 앱이 재시작되면 초기화될 수 있음)
"""

import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import sqlalchemy as sa
import streamlit as st

st.set_page_config(page_title="해외 등록 서류 요청 플랫폼", page_icon="📑", layout="wide")

KST = ZoneInfo("Asia/Seoul")

# ═══════════════════════════════════════════════════════════════════════════
# 상수
# ═══════════════════════════════════════════════════════════════════════════
STATUS = {
    "submitted": "요청접수",
    "reviewing": "검토중",
    "info_needed": "보완요청",
    "in_progress": "작성중",
    "waiting_external": "외부대기",
    "delivered": "전달완료",
    "closed": "종료",
    "on_hold": "보류",
    "cancelled": "취소",
}
STATUS_ICON = {
    "submitted": "⚪", "reviewing": "🔵", "info_needed": "🟡", "in_progress": "🔵",
    "waiting_external": "🟣", "delivered": "🟢", "closed": "⚫", "on_hold": "🔴", "cancelled": "🔴",
}
OPEN_STATUSES = ["submitted", "reviewing", "info_needed", "in_progress", "waiting_external", "on_hold"]
NEEDS_PLANNED = ["reviewing", "in_progress", "waiting_external"]

DEFAULT_SETTINGS = {
    "folder_root": r"\\fileserver\RA\30_해외등록",
    "sub_folders": ["01_요청자료", "02_작업본", "03_전달본"],
    "models": ["PRK-8000", "PRK-7000", "AKR 500", "PDR-9000", "PLC-9000", "기타"],
    "purposes": ["신규 등록", "갱신", "변경 등록", "입찰", "딜러 등록", "기타"],
    "documents": [
        "CFS (자유판매증명서)", "ISO 13485 인증서", "CE 인증서 (MDR)", "EU DoC (적합성선언서)",
        "위임장 (LoA)", "제조·판매 증명 / 품목허가증", "기술문서 요약 (STED)", "사용설명서",
        "라벨·제품 사진", "시험성적서 (IEC 60601 등)", "위험관리 / 임상평가 요약", "기타",
    ],
    "legalization": ["필요 없음", "공증", "아포스티유", "대사관 영사확인", "모름 (RA 확인 요청)"],
    "favorite_countries": ["US", "JP", "CN", "BR", "MX", "IN", "VN", "TH", "ID", "SA", "AE", "TR", "RU", "AU"],
}

DEFAULT_USERS = [
    ("김영업", "해외영업1팀", "sales"),
    ("박영업", "해외영업2팀", "sales"),
    ("Sunny", "RA", "ra"),
]

# ISO 3166-1 alpha-2 : (영문명, 한글명)
COUNTRIES = {
    "AE": ("United Arab Emirates", "아랍에미리트"), "AR": ("Argentina", "아르헨티나"), "AT": ("Austria", "오스트리아"),
    "AU": ("Australia", "호주"), "AZ": ("Azerbaijan", "아제르바이잔"), "BD": ("Bangladesh", "방글라데시"),
    "BE": ("Belgium", "벨기에"), "BG": ("Bulgaria", "불가리아"), "BH": ("Bahrain", "바레인"), "BO": ("Bolivia", "볼리비아"),
    "BR": ("Brazil", "브라질"), "BY": ("Belarus", "벨라루스"), "CA": ("Canada", "캐나다"), "CH": ("Switzerland", "스위스"),
    "CL": ("Chile", "칠레"), "CN": ("China", "중국"), "CO": ("Colombia", "콜롬비아"), "CR": ("Costa Rica", "코스타리카"),
    "CY": ("Cyprus", "키프로스"), "CZ": ("Czechia", "체코"), "DE": ("Germany", "독일"), "DK": ("Denmark", "덴마크"),
    "DO": ("Dominican Republic", "도미니카공화국"), "DZ": ("Algeria", "알제리"), "EC": ("Ecuador", "에콰도르"),
    "EE": ("Estonia", "에스토니아"), "EG": ("Egypt", "이집트"), "ES": ("Spain", "스페인"), "ET": ("Ethiopia", "에티오피아"),
    "FI": ("Finland", "핀란드"), "FR": ("France", "프랑스"), "GB": ("United Kingdom", "영국"), "GE": ("Georgia", "조지아"),
    "GH": ("Ghana", "가나"), "GR": ("Greece", "그리스"), "GT": ("Guatemala", "과테말라"), "HK": ("Hong Kong", "홍콩"),
    "HN": ("Honduras", "온두라스"), "HR": ("Croatia", "크로아티아"), "HU": ("Hungary", "헝가리"), "ID": ("Indonesia", "인도네시아"),
    "IE": ("Ireland", "아일랜드"), "IL": ("Israel", "이스라엘"), "IN": ("India", "인도"), "IQ": ("Iraq", "이라크"),
    "IR": ("Iran", "이란"), "IS": ("Iceland", "아이슬란드"), "IT": ("Italy", "이탈리아"), "JO": ("Jordan", "요르단"),
    "JP": ("Japan", "일본"), "KE": ("Kenya", "케냐"), "KG": ("Kyrgyzstan", "키르기스스탄"), "KH": ("Cambodia", "캄보디아"),
    "KR": ("South Korea", "대한민국"), "KW": ("Kuwait", "쿠웨이트"), "KZ": ("Kazakhstan", "카자흐스탄"), "LA": ("Laos", "라오스"),
    "LB": ("Lebanon", "레바논"), "LK": ("Sri Lanka", "스리랑카"), "LT": ("Lithuania", "리투아니아"), "LU": ("Luxembourg", "룩셈부르크"),
    "LV": ("Latvia", "라트비아"), "LY": ("Libya", "리비아"), "MA": ("Morocco", "모로코"), "MD": ("Moldova", "몰도바"),
    "MM": ("Myanmar", "미얀마"), "MN": ("Mongolia", "몽골"), "MO": ("Macao", "마카오"), "MT": ("Malta", "몰타"),
    "MX": ("Mexico", "멕시코"), "MY": ("Malaysia", "말레이시아"), "NG": ("Nigeria", "나이지리아"), "NL": ("Netherlands", "네덜란드"),
    "NO": ("Norway", "노르웨이"), "NP": ("Nepal", "네팔"), "NZ": ("New Zealand", "뉴질랜드"), "OM": ("Oman", "오만"),
    "PA": ("Panama", "파나마"), "PE": ("Peru", "페루"), "PH": ("Philippines", "필리핀"), "PK": ("Pakistan", "파키스탄"),
    "PL": ("Poland", "폴란드"), "PT": ("Portugal", "포르투갈"), "PY": ("Paraguay", "파라과이"), "QA": ("Qatar", "카타르"),
    "RO": ("Romania", "루마니아"), "RS": ("Serbia", "세르비아"), "RU": ("Russia", "러시아"), "SA": ("Saudi Arabia", "사우디아라비아"),
    "SE": ("Sweden", "스웨덴"), "SG": ("Singapore", "싱가포르"), "SI": ("Slovenia", "슬로베니아"), "SK": ("Slovakia", "슬로바키아"),
    "SV": ("El Salvador", "엘살바도르"), "SY": ("Syria", "시리아"), "TH": ("Thailand", "태국"), "TJ": ("Tajikistan", "타지키스탄"),
    "TN": ("Tunisia", "튀니지"), "TR": ("Turkey", "튀르키예"), "TW": ("Taiwan", "대만"), "TZ": ("Tanzania", "탄자니아"),
    "UA": ("Ukraine", "우크라이나"), "UG": ("Uganda", "우간다"), "US": ("United States", "미국"), "UY": ("Uruguay", "우루과이"),
    "UZ": ("Uzbekistan", "우즈베키스탄"), "VE": ("Venezuela", "베네수엘라"), "VN": ("Vietnam", "베트남"), "YE": ("Yemen", "예멘"),
    "ZA": ("South Africa", "남아프리카공화국"), "ZM": ("Zambia", "잠비아"), "ZW": ("Zimbabwe", "짐바브웨"),
}


def country_label(code: str) -> str:
    c = COUNTRIES.get(code)
    return f"{c[1]} ({code})" if c else code


def now_kst() -> datetime:
    return datetime.now(KST).replace(tzinfo=None, microsecond=0)


def today_kst() -> date:
    return now_kst().date()


# ═══════════════════════════════════════════════════════════════════════════
# DB
# ═══════════════════════════════════════════════════════════════════════════
def _secret(key: str, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


DB_URL = _secret("DATABASE_URL") or "sqlite:///reg_request.db"
IS_DEMO_DB = DB_URL.startswith("sqlite")

meta = sa.MetaData()
T_USERS = sa.Table(
    "rr_users", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("name", sa.String(100), nullable=False),
    sa.Column("team", sa.String(100)),
    sa.Column("email", sa.String(200)),
    sa.Column("role", sa.String(20), nullable=False, server_default="sales"),
    sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
)
T_REQ = sa.Table(
    "rr_requests", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("req_no", sa.String(20), unique=True, nullable=False),
    sa.Column("created_at", sa.DateTime, nullable=False),
    sa.Column("updated_at", sa.DateTime, nullable=False),
    sa.Column("requester", sa.String(100), nullable=False),
    sa.Column("country_code", sa.String(2), nullable=False),
    sa.Column("dealer", sa.String(200)),
    sa.Column("models", sa.Text),        # JSON list
    sa.Column("purpose", sa.String(50)),
    sa.Column("documents", sa.Text),     # JSON list
    sa.Column("doc_language", sa.String(100)),
    sa.Column("copies", sa.String(200)),
    sa.Column("legalization", sa.String(50)),
    sa.Column("desired_date", sa.Date),
    sa.Column("urgent", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("urgent_reason", sa.String(300)),
    sa.Column("details", sa.Text),
    sa.Column("ref_link", sa.String(500)),
    sa.Column("status", sa.String(30), nullable=False, server_default="submitted"),
    sa.Column("assignee", sa.String(100)),
    sa.Column("planned_date", sa.Date),
    sa.Column("delivered_date", sa.Date),
    sa.Column("folder_path", sa.String(500)),
)
T_EVT = sa.Table(
    "rr_events", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("request_id", sa.Integer, sa.ForeignKey("rr_requests.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("created_at", sa.DateTime, nullable=False),
    sa.Column("author", sa.String(100)),
    sa.Column("kind", sa.String(20), nullable=False),  # created / status / field / comment
    sa.Column("body", sa.Text),
)
T_SET = sa.Table(
    "rr_settings", meta,
    sa.Column("key", sa.String(50), primary_key=True),
    sa.Column("value", sa.Text, nullable=False),
)


@st.cache_resource
def get_engine():
    eng = sa.create_engine(DB_URL, pool_pre_ping=True)
    meta.create_all(eng)
    if eng.dialect.name == "postgresql":
        # Supabase 자동 REST API로 테이블이 노출되지 않도록 RLS를 켠다 (앱의 DB 계정은 영향 없음)
        with eng.begin() as c:
            for t in ("rr_users", "rr_requests", "rr_events", "rr_settings"):
                c.execute(sa.text(f"alter table {t} enable row level security"))
    with eng.begin() as c:
        if c.execute(sa.select(sa.func.count()).select_from(T_USERS)).scalar() == 0:
            c.execute(T_USERS.insert(), [{"name": n, "team": t, "role": r, "active": True} for n, t, r in DEFAULT_USERS])
        have = {r[0] for r in c.execute(sa.select(T_SET.c.key))}
        for k, v in DEFAULT_SETTINGS.items():
            if k not in have:
                c.execute(T_SET.insert().values(key=k, value=json.dumps(v, ensure_ascii=False)))
    return eng


ENG = get_engine()


def get_settings() -> dict:
    with ENG.connect() as c:
        rows = c.execute(sa.select(T_SET)).all()
    s = dict(DEFAULT_SETTINGS)
    s.update({k: json.loads(v) for k, v in rows})
    return s


def save_setting(key: str, value):
    with ENG.begin() as c:
        c.execute(T_SET.delete().where(T_SET.c.key == key))
        c.execute(T_SET.insert().values(key=key, value=json.dumps(value, ensure_ascii=False)))


def list_users(active_only=True) -> pd.DataFrame:
    q = sa.select(T_USERS).order_by(T_USERS.c.role, T_USERS.c.name)
    if active_only:
        q = q.where(T_USERS.c.active == sa.true())
    with ENG.connect() as c:
        return pd.DataFrame(c.execute(q).mappings().all(), columns=[col.name for col in T_USERS.columns])


def _row_to_dict(r) -> dict:
    d = dict(r)
    d["models"] = json.loads(d.get("models") or "[]")
    d["documents"] = json.loads(d.get("documents") or "[]")
    return d


def list_requests() -> list:
    with ENG.connect() as c:
        rows = c.execute(sa.select(T_REQ).order_by(T_REQ.c.created_at.desc())).mappings().all()
    return [_row_to_dict(r) for r in rows]


def get_request_by_no(req_no: str):
    with ENG.connect() as c:
        r = c.execute(sa.select(T_REQ).where(T_REQ.c.req_no == req_no)).mappings().first()
    return _row_to_dict(r) if r else None


def list_events(request_id: int) -> list:
    with ENG.connect() as c:
        return [dict(r) for r in c.execute(
            sa.select(T_EVT).where(T_EVT.c.request_id == request_id).order_by(T_EVT.c.created_at, T_EVT.c.id)
        ).mappings().all()]


def safe_seg(s: str) -> str:
    for ch in '/\\:*?"<>|':
        s = s.replace(ch, "")
    return "_".join(s.split())


def build_folder_path(settings: dict, req_no: str, country_code: str, models: list, created: date) -> str:
    en = COUNTRIES.get(country_code, (country_code, ""))[0]
    ms = [m for m in models if m != "기타"]
    model_part = "GENERAL" if not ms else ("MULTI" if len(ms) >= 3 else "+".join(safe_seg(m) for m in ms))
    root = settings["folder_root"].rstrip("\\")
    return f"{root}\\{country_code}_{safe_seg(en)}\\{req_no}_{model_part}_{created.strftime('%y%m%d')}"


def create_request(data: dict, user: str, settings: dict) -> str:
    ts = now_kst()
    prefix = f"R{ts.strftime('%y')}-"
    with ENG.begin() as c:
        last = c.execute(
            sa.select(sa.func.max(T_REQ.c.req_no)).where(T_REQ.c.req_no.like(prefix + "%"))
        ).scalar()
        n = int(last.split("-")[1]) + 1 if last else 1
        req_no = f"{prefix}{n:04d}"
        row = dict(data)
        row.update(
            req_no=req_no, created_at=ts, updated_at=ts, requester=user, status="submitted",
            models=json.dumps(data["models"], ensure_ascii=False),
            documents=json.dumps(data["documents"], ensure_ascii=False),
            folder_path=build_folder_path(settings, req_no, data["country_code"], data["models"], ts.date()),
        )
        rid = c.execute(T_REQ.insert().values(**row)).inserted_primary_key[0]
        c.execute(T_EVT.insert().values(request_id=rid, created_at=ts, author=user, kind="created", body="요청 등록"))
    return req_no


def update_request(rid: int, patch: dict, notes: list, user: str, old_status: str):
    ts = now_kst()
    if patch.get("status") == "delivered" and old_status != "delivered" and not patch.get("delivered_date"):
        patch["delivered_date"] = ts.date()
    patch["updated_at"] = ts
    with ENG.begin() as c:
        c.execute(T_REQ.update().where(T_REQ.c.id == rid).values(**patch))
        for kind, body in notes:
            c.execute(T_EVT.insert().values(request_id=rid, created_at=ts, author=user, kind=kind, body=body))


def add_comment(rid: int, body: str, user: str):
    ts = now_kst()
    with ENG.begin() as c:
        c.execute(T_EVT.insert().values(request_id=rid, created_at=ts, author=user, kind="comment", body=body))
        c.execute(T_REQ.update().where(T_REQ.c.id == rid).values(updated_at=ts))


def is_overdue(r: dict) -> bool:
    return r["status"] in OPEN_STATUSES and r.get("planned_date") is not None and r["planned_date"] < today_kst()


def status_text(s: str) -> str:
    return f"{STATUS_ICON.get(s, '')} {STATUS.get(s, s)}"


# ═══════════════════════════════════════════════════════════════════════════
# 로그인
# ═══════════════════════════════════════════════════════════════════════════
PW_SALES = _secret("SALES_PASSWORD", "sales")
PW_RA = _secret("RA_PASSWORD", "ra")
USING_DEFAULT_PW = _secret("SALES_PASSWORD") is None or _secret("RA_PASSWORD") is None


def login_view():
    st.title("📑 해외 등록 서류 요청 플랫폼")
    st.caption("영업 → RA 해외 등록 서류 요청, 진행 상황, 전달 예정일, 서버 폴더를 한 곳에서 관리합니다.")
    users = list_users()
    if users.empty:
        st.error("등록된 사용자가 없습니다. 관리자에게 문의하세요.")
        return
    labels = {f"{r['name']} ({r['team'] or ''}) · {'RA' if r['role'] in ('ra', 'admin') else '영업'}": r for _, r in users.iterrows()}
    with st.form("login"):
        pick = st.selectbox("이름", list(labels.keys()))
        pw = st.text_input("팀 비밀번호", type="password")
        ok = st.form_submit_button("들어가기", type="primary")
    if USING_DEFAULT_PW:
        st.info("시범 운영 중: 비밀번호는 영업 `sales`, RA `ra` 입니다. 운영 전에 Streamlit secrets 에서 바꿔 주세요.")
    if ok:
        u = labels[pick]
        expected = PW_RA if u["role"] in ("ra", "admin") else PW_SALES
        if pw == expected:
            st.session_state.user = {"name": u["name"], "team": u["team"], "role": u["role"]}
            st.rerun()
        else:
            st.error("비밀번호가 맞지 않습니다.")


def me() -> dict:
    return st.session_state.get("user")


def is_ra() -> bool:
    return bool(me()) and me()["role"] in ("ra", "admin")


# ═══════════════════════════════════════════════════════════════════════════
# 화면: 대시보드
# ═══════════════════════════════════════════════════════════════════════════
def go_detail(req_no: str):
    st.session_state["_goto"] = "요청 상세"
    st.session_state.detail_no = req_no
    st.session_state.list_ver = st.session_state.get("list_ver", 0) + 1
    st.query_params["req"] = req_no


def mini_table(rows: list, key: str):
    if not rows:
        st.caption("해당 요청이 없습니다.")
        return
    for r in rows[:8]:
        c1, c2, c3, c4 = st.columns([1.5, 2, 1.3, 1.3])
        if c1.button(r["req_no"], key=f"{key}_{r['req_no']}", width="stretch"):
            go_detail(r["req_no"])
            st.rerun()
        c2.markdown(f"{country_label(r['country_code'])}  \n<span style='color:#667085;font-size:12px'>{', '.join(r['models'])}</span>", unsafe_allow_html=True)
        c3.write(status_text(r["status"]) + (" 🚨" if r["urgent"] else ""))
        pd_ = r.get("planned_date")
        if pd_ and is_overdue(r):
            c4.markdown(f":red[**{pd_}**]")
        else:
            c4.write(str(pd_) if pd_ else "예정일 미정")


def page_dashboard():
    st.header("대시보드")
    rows = list_requests()
    t = today_kst()
    open_ = [r for r in rows if r["status"] in OPEN_STATUSES]
    overdue = [r for r in rows if is_overdue(r)]
    week = [r for r in open_ if r.get("planned_date") and t <= r["planned_date"] <= t + timedelta(days=7)]
    done_month = [r for r in rows if r.get("delivered_date") and r["delivered_date"] >= t.replace(day=1)]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("진행 중인 요청", len(open_))
    m2.metric("전달 예정일 지남", len(overdue))
    m3.metric("7일 안에 전달 예정", len(week))
    m4.metric("이번 달 전달 완료", len(done_month))

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        if is_ra():
            mine = [r for r in open_ if r.get("assignee") == me()["name"]]
            st.markdown("#### " + f"내 담당 진행 건 ({len(mine)})")
        else:
            mine = [r for r in open_ if r["requester"] == me()["name"]]
            st.markdown("#### " + f"내 요청 진행 건 ({len(mine)})")
        mini_table(mine, "mine")
    with c2, st.container(border=True):
        if is_ra():
            new = [r for r in rows if r["status"] == "submitted"]
            st.markdown("#### " + f"새로 접수된 요청 ({len(new)})")
            mini_table(new, "new")
        else:
            st.markdown("#### " + f"전달 예정일 지난 요청 ({len(overdue)})")
            mini_table(overdue, "over")

    if rows:
        c3, c4 = st.columns(2)
        with c3, st.container(border=True):
            st.markdown("#### " + "상태별")
            s = pd.Series([STATUS[r["status"]] for r in rows]).value_counts()
            s = s.reindex([v for v in STATUS.values() if v in s.index])
            st.bar_chart(s, horizontal=True, height=260)
        with c4, st.container(border=True):
            st.markdown("#### " + "국가별 요청 (전체)")
            s = pd.Series([country_label(r["country_code"]) for r in rows]).value_counts().head(10)
            st.bar_chart(s, horizontal=True, height=260)


# ═══════════════════════════════════════════════════════════════════════════
# 화면: 새 요청
# ═══════════════════════════════════════════════════════════════════════════
def page_new():
    st.header("새 해외 등록 서류 요청")
    s = get_settings()
    fav = [c for c in s["favorite_countries"] if c in COUNTRIES]
    rest = sorted([c for c in COUNTRIES if c not in fav], key=lambda c: COUNTRIES[c][1])
    options = [""] + fav + rest

    with st.form("new_req", clear_on_submit=False):
        c1, c2 = st.columns(2)
        country = c1.selectbox("국가 *", options, format_func=lambda c: "선택하세요 (자주 쓰는 국가가 위에 있습니다)" if c == "" else country_label(c))
        dealer = c2.text_input("딜러 / 현지 등록 대행사", placeholder="예: Oftalmo Brasil Ltda.")
        models = st.multiselect("모델 *", s["models"])
        purpose = st.selectbox("요청 목적 *", [""] + s["purposes"], format_func=lambda x: x or "선택하세요")
        documents = st.multiselect("요청 문서 *", s["documents"], help="목록에 없는 문서는 '기타'를 고르고 상세 내용에 적어 주세요.")
        c3, c4 = st.columns(2)
        lang = c3.text_input("문서 언어", value="영어")
        copies = c4.text_input("형태·부수", placeholder="예: PDF 1부, 원본 2부")
        c5, c6 = st.columns(2)
        legal = c5.selectbox("공증 / 아포스티유", s["legalization"])
        desired = c6.date_input("희망 납기 *", value=None, min_value=today_kst(), format="YYYY-MM-DD",
                                help="공증·아포스티유가 필요하면 보통 1~2주가 더 걸립니다.")
        urgent = st.checkbox("긴급 요청")
        urgent_reason = st.text_input("긴급 사유 (긴급일 때 필수)", placeholder="예: 입찰 마감 1/20")
        details = st.text_area("상세 내용", placeholder="현지 요구사항, 특정 양식, 메일 원문 요약 등")
        ref_link = st.text_input("참고 링크", placeholder="현지 양식이나 메일이 있는 공유 링크 (선택)")
        submitted = st.form_submit_button("요청 등록", type="primary")

    if submitted:
        errs = []
        if not country: errs.append("국가를 선택하세요.")
        if not models: errs.append("모델을 하나 이상 선택하세요.")
        if not purpose: errs.append("요청 목적을 선택하세요.")
        if not documents: errs.append("요청 문서를 하나 이상 선택하세요.")
        if not desired: errs.append("희망 납기를 입력하세요.")
        if urgent and not urgent_reason.strip(): errs.append("긴급 사유를 적어 주세요.")
        if errs:
            st.error("\n".join(f"- {e}" for e in errs))
            return
        req_no = create_request(dict(
            country_code=country, dealer=dealer.strip(), models=models, purpose=purpose, documents=documents,
            doc_language=lang.strip(), copies=copies.strip(), legalization=legal, desired_date=desired,
            urgent=urgent, urgent_reason=urgent_reason.strip(), details=details.strip(), ref_link=ref_link.strip(),
        ), me()["name"], s)
        st.session_state.flash = f"{req_no} 요청이 등록되었습니다. 현지 양식 파일은 아래 서버 폴더의 01_요청자료 에 넣어 주세요."
        go_detail(req_no)
        st.rerun()


# ═══════════════════════════════════════════════════════════════════════════
# 화면: 목록
# ═══════════════════════════════════════════════════════════════════════════
def to_frame(rows: list) -> pd.DataFrame:
    return pd.DataFrame([{
        "요청번호": r["req_no"],
        "요청일": r["created_at"].date() if r["created_at"] else None,
        "국가": country_label(r["country_code"]),
        "딜러": r["dealer"] or "",
        "모델": ", ".join(r["models"]),
        "요청 문서": ", ".join(r["documents"]),
        "요청자": r["requester"],
        "RA 담당": r["assignee"] or "",
        "희망 납기": r["desired_date"],
        "긴급": "🚨" if r["urgent"] else "",
        "전달 예정일": r["planned_date"],
        "상태": status_text(r["status"]),
        "지연": "⚠️ 지남" if is_overdue(r) else "",
        "전달완료일": r["delivered_date"],
        "폴더 경로": r["folder_path"],
    } for r in rows])


def page_list():
    st.header("요청 목록")
    rows = list_requests()
    s = get_settings()
    t = today_kst()
    c1, c2, c3, c4 = st.columns([1.3, 1.3, 1.2, 2])
    view = c1.selectbox("보기", ["진행 중", "예정일 지남", "7일 안에 전달 예정", "전달완료·종료", "전체"] + [f"상태: {v}" for v in STATUS.values()])
    used = sorted({r["country_code"] for r in rows}, key=lambda c: country_label(c))
    country = c2.selectbox("국가", [""] + used, format_func=lambda c: "모든 국가" if c == "" else country_label(c))
    model = c3.selectbox("모델", [""] + s["models"], format_func=lambda m: m or "모든 모델")
    q = c4.text_input("검색", placeholder="요청번호, 딜러, 문서, 담당자").strip().lower()
    mine = st.checkbox("내 담당만" if is_ra() else "내 요청만")

    def keep(r):
        if view == "진행 중" and r["status"] not in OPEN_STATUSES: return False
        if view == "예정일 지남" and not is_overdue(r): return False
        if view == "7일 안에 전달 예정" and not (r["status"] in OPEN_STATUSES and r["planned_date"] and t <= r["planned_date"] <= t + timedelta(days=7)): return False
        if view == "전달완료·종료" and r["status"] not in ("delivered", "closed"): return False
        if view.startswith("상태: ") and STATUS[r["status"]] != view[4:]: return False
        if country and r["country_code"] != country: return False
        if model and model not in r["models"]: return False
        if mine and (r.get("assignee") if is_ra() else r["requester"]) != me()["name"]: return False
        if q:
            hay = " ".join([r["req_no"], r["dealer"] or "", country_label(r["country_code"]), " ".join(r["documents"]),
                            " ".join(r["models"]), r["requester"], r["assignee"] or "", r["details"] or ""]).lower()
            if q not in hay: return False
        return True

    filtered = [r for r in rows if keep(r)]
    st.caption(f"{len(filtered)}건 · 행을 클릭하면 상세 화면으로 이동합니다.")
    if not filtered:
        st.info("조건에 맞는 요청이 없습니다.")
        return
    df = to_frame(filtered)
    ev = st.dataframe(
        df.drop(columns=["폴더 경로", "전달완료일"]), hide_index=True, width="stretch",
        on_select="rerun", selection_mode="single-row", key=f"list_table_{st.session_state.get('list_ver', 0)}",
    )
    sel = ev.selection.rows if ev and ev.selection else []
    if sel:
        go_detail(df.iloc[sel[0]]["요청번호"])
        st.rerun()

    csv = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("엑셀(CSV) 내보내기", csv, file_name=f"해외등록요청_{t}.csv", mime="text/csv")


# ═══════════════════════════════════════════════════════════════════════════
# 화면: 상세
# ═══════════════════════════════════════════════════════════════════════════
def page_detail():
    rows = list_requests()
    if not rows:
        st.info("아직 요청이 없습니다.")
        return
    nos = [r["req_no"] for r in rows]
    cur = st.session_state.get("detail_no") or st.query_params.get("req") or nos[0]
    if cur not in nos:
        cur = nos[0]
    pick = st.selectbox("요청 선택", nos, index=nos.index(cur),
                        format_func=lambda n: next(f"{n} · {country_label(r['country_code'])} · {', '.join(r['models'])} · {STATUS[r['status']]}" for r in rows if r["req_no"] == n))
    if pick != cur:
        go_detail(pick)
        st.rerun()
    st.session_state.detail_no = pick
    st.query_params["req"] = pick
    r = get_request_by_no(pick)
    s = get_settings()

    if st.session_state.get("flash"):
        st.success(st.session_state.pop("flash"))

    st.subheader(f"{r['req_no']} · {country_label(r['country_code'])}  {status_text(r['status'])}" + ("  🚨 긴급" if r["urgent"] else ""))
    left, right = st.columns([2, 1])

    with left:
        with st.container(border=True):
            st.markdown("#### 요청 내용")
            info = {
                "요청자": f"{r['requester']} · {r['created_at']:%Y-%m-%d %H:%M}",
                "딜러 / 대행사": r["dealer"] or "-",
                "모델": ", ".join(r["models"]),
                "요청 목적": r["purpose"] or "-",
                "요청 문서": ", ".join(r["documents"]),
                "언어 / 부수": " / ".join([x for x in [r["doc_language"], r["copies"]] if x]) or "-",
                "공증·아포스티유": r["legalization"] or "-",
                "희망 납기": f"{r['desired_date']}" + (f"  (긴급: {r['urgent_reason']})" if r["urgent"] else ""),
                "상세 내용": r["details"] or "-",
                "참고 링크": r["ref_link"] or "-",
            }
            for k, v in info.items():
                a, b = st.columns([1, 3])
                a.markdown(f"<span style='color:#667085'>{k}</span>", unsafe_allow_html=True)
                b.write(v)

        with st.container(border=True):
            st.markdown("#### 진행 이력 · 댓글")
            for e in list_events(r["id"]):
                when = f"{e['created_at']:%Y-%m-%d %H:%M}"
                if e["kind"] == "comment":
                    with st.chat_message("user", avatar="💬"):
                        st.caption(f"{when} · {e['author']}")
                        st.write(e["body"])
                else:
                    st.caption(f"• {when} · {e['author']} — {e['body']}")
            with st.form("comment", clear_on_submit=True):
                body = st.text_area("댓글", placeholder="질문, 보완 답변, 진행 메모를 남기세요", label_visibility="collapsed")
                cc1, cc2 = st.columns(2)
                send = cc1.form_submit_button("댓글 등록", type="primary")
                answer = False
                if r["requester"] == me()["name"] and r["status"] == "info_needed":
                    answer = cc2.form_submit_button("댓글 등록 + 보완 답변 완료")
            if send or answer:
                if not body.strip():
                    st.warning("댓글 내용을 입력하세요.")
                else:
                    add_comment(r["id"], body.strip(), me()["name"])
                    if answer:
                        update_request(r["id"], {"status": "reviewing"},
                                       [("status", f"상태: {STATUS['info_needed']} → {STATUS['reviewing']} (보완 답변)")],
                                       me()["name"], r["status"])
                    st.rerun()

    with right:
        with st.container(border=True):
            st.markdown("#### 진행 상황")
            st.write(f"**상태**: {status_text(r['status'])}")
            st.write(f"**RA 담당**: {r['assignee'] or '미지정'}")
            if r["planned_date"]:
                if is_overdue(r):
                    st.markdown(f"**전달 예정일**: :red[{r['planned_date']} (지남)]")
                else:
                    st.write(f"**전달 예정일**: {r['planned_date']}")
            else:
                st.write("**전달 예정일**: 미정")
            st.write(f"**전달 완료일**: {r['delivered_date'] or '-'}")

        with st.container(border=True):
            st.markdown("#### 서버 폴더")
            path = r["folder_path"]
            st.caption("오른쪽 위 복사 아이콘을 누른 뒤 파일 탐색기 주소창에 붙여넣으세요 (Ctrl+V).")
            st.code(path, language=None, wrap_lines=True)
            st.caption("완료 문서(전달본) 폴더")
            st.code(path + "\\" + s["sub_folders"][-1], language=None, wrap_lines=True)
            st.caption("하위 폴더: " + ", ".join(s["sub_folders"]))
            st.caption("이 요청 바로가기 링크: 브라우저 주소창의 주소를 그대로 복사해 공유하면 됩니다.")

        if is_ra():
            ra_panel(r)
        elif r["requester"] == me()["name"]:
            sales_panel(r)


def ra_panel(r: dict):
    users = list_users()
    ra_names = users[users["role"].isin(["ra", "admin"])]["name"].tolist()
    keys = list(STATUS.keys())
    with st.container(border=True):
        st.markdown("#### RA 처리")
        if not r["assignee"] and st.button("내가 담당", width="stretch"):
            update_request(r["id"], {"assignee": me()["name"]}, [("field", f"RA 담당: 미지정 → {me()['name']}")], me()["name"], r["status"])
            st.session_state.flash = "담당자로 지정했습니다. 상태와 전달 예정일을 입력해 주세요."
            st.rerun()
        with st.form("ra_form"):
            status = st.selectbox("상태", keys, index=keys.index(r["status"]), format_func=lambda k: STATUS[k])
            opts = [""] + ra_names
            cur_assignee = r["assignee"] or ""
            assignee = st.selectbox("RA 담당", opts, index=opts.index(cur_assignee) if cur_assignee in opts else 0,
                                    format_func=lambda x: x or "미지정")
            planned = st.date_input("전달 예정일", value=r["planned_date"], format="YYYY-MM-DD",
                                    help="검토중·작성중·외부대기로 바꿀 때는 필수입니다.")
            folder = st.text_input("폴더 경로 (필요 시 수정)", value=r["folder_path"])
            save = st.form_submit_button("저장", type="primary", width="stretch")
        if save:
            if status in NEEDS_PLANNED and not planned:
                st.error(f"'{STATUS[status]}' 상태에서는 전달 예정일을 입력해야 영업이 일정을 알 수 있습니다.")
                return
            patch, notes = {}, []
            if status != r["status"]:
                patch["status"] = status
                notes.append(("status", f"상태: {STATUS[r['status']]} → {STATUS[status]}"))
            if (assignee or None) != (r["assignee"] or None):
                patch["assignee"] = assignee or None
                notes.append(("field", f"RA 담당: {r['assignee'] or '미지정'} → {assignee or '미지정'}"))
            if planned != r["planned_date"]:
                patch["planned_date"] = planned
                notes.append(("field", f"전달 예정일: {r['planned_date'] or '미정'} → {planned or '미정'}"))
            if folder.strip() and folder.strip() != r["folder_path"]:
                patch["folder_path"] = folder.strip()
                notes.append(("field", "폴더 경로 변경"))
            if not notes:
                st.info("바뀐 내용이 없습니다.")
                return
            update_request(r["id"], patch, notes, me()["name"], r["status"])
            st.session_state.flash = "저장했습니다."
            st.rerun()


def sales_panel(r: dict):
    can_close = r["status"] == "delivered"
    can_cancel = r["status"] in OPEN_STATUSES
    if not (can_close or can_cancel):
        return
    with st.container(border=True):
        st.markdown("#### 요청자 작업")
        if can_close and st.button("수령 확인 (종료)", type="primary", width="stretch"):
            update_request(r["id"], {"status": "closed"}, [("status", f"상태: {STATUS[r['status']]} → {STATUS['closed']} (수령 확인)")], me()["name"], r["status"])
            st.rerun()
        if can_cancel:
            reason = st.text_input("취소 사유")
            if st.button("요청 취소", width="stretch"):
                if not reason.strip():
                    st.warning("취소 사유를 적어 주세요.")
                else:
                    add_comment(r["id"], "취소 사유: " + reason.strip(), me()["name"])
                    update_request(r["id"], {"status": "cancelled"}, [("status", f"상태: {STATUS[r['status']]} → {STATUS['cancelled']}")], me()["name"], r["status"])
                    st.rerun()


# ═══════════════════════════════════════════════════════════════════════════
# 화면: 설정 (RA 전용)
# ═══════════════════════════════════════════════════════════════════════════
def page_settings():
    st.header("설정 (RA 전용)")
    s = get_settings()
    t1, t2, t3 = st.tabs(["사용자", "목록 값", "서버 폴더"])

    with t1:
        st.caption("행을 추가·수정한 뒤 저장하세요. role: sales(영업) / ra(RA) / admin(관리자). 퇴사자는 active 체크 해제.")
        df = list_users(active_only=False)
        edited = st.data_editor(
            df, num_rows="dynamic", hide_index=True, width="stretch", key="users_editor",
            column_config={
                "id": None,
                "name": st.column_config.TextColumn("이름", required=True),
                "team": st.column_config.TextColumn("팀"),
                "email": st.column_config.TextColumn("메일"),
                "role": st.column_config.SelectboxColumn("역할", options=["sales", "ra", "admin"], required=True, default="sales"),
                "active": st.column_config.CheckboxColumn("사용", default=True),
            },
        )
        if st.button("사용자 저장", type="primary"):
            with ENG.begin() as c:
                keep_ids = []
                for _, row in edited.iterrows():
                    if not str(row.get("name") or "").strip():
                        continue
                    vals = dict(name=str(row["name"]).strip(), team=row.get("team") or "", email=row.get("email") or "",
                                role=row.get("role") or "sales", active=bool(row.get("active") if pd.notna(row.get("active")) else True))
                    if pd.notna(row.get("id")):
                        c.execute(T_USERS.update().where(T_USERS.c.id == int(row["id"])).values(**vals))
                        keep_ids.append(int(row["id"]))
                    else:
                        keep_ids.append(c.execute(T_USERS.insert().values(**vals)).inserted_primary_key[0])
                c.execute(T_USERS.update().where(T_USERS.c.id.not_in(keep_ids)).values(active=False))
            st.success("저장했습니다. (삭제한 행은 '사용 안 함'으로 바뀝니다)")
            st.rerun()

    with t2:
        st.caption("한 줄에 하나씩 적으세요. 이미 등록된 요청의 값은 바뀌지 않습니다.")
        with st.form("lists"):
            models = st.text_area("모델", "\n".join(s["models"]), height=160)
            documents = st.text_area("요청 문서 종류", "\n".join(s["documents"]), height=260)
            purposes = st.text_area("요청 목적", "\n".join(s["purposes"]), height=140)
            legal = st.text_area("공증 / 아포스티유 선택지", "\n".join(s["legalization"]), height=120)
            fav = st.text_input("자주 쓰는 국가 (ISO 2자리, 쉼표로 구분)", ", ".join(s["favorite_countries"]))
            if st.form_submit_button("목록 저장", type="primary"):
                lines = lambda x: [v.strip() for v in x.splitlines() if v.strip()]
                save_setting("models", lines(models))
                save_setting("documents", lines(documents))
                save_setting("purposes", lines(purposes))
                save_setting("legalization", lines(legal))
                save_setting("favorite_countries", [v.strip().upper() for v in fav.split(",") if v.strip()])
                st.success("저장했습니다.")

    with t3:
        with st.form("folder"):
            root = st.text_input("서버 최상위 경로", s["folder_root"], help=r"예: \\fileserver\RA\30_해외등록")
            subs = st.text_input("요청 폴더 안 하위 폴더 (쉼표로 구분, 마지막이 전달본)", ", ".join(s["sub_folders"]))
            if st.form_submit_button("저장", type="primary"):
                save_setting("folder_root", root.strip())
                save_setting("sub_folders", [v.strip() for v in subs.split(",") if v.strip()])
                st.success("저장했습니다. 새로 등록되는 요청부터 적용됩니다.")
        st.markdown("**폴더 규칙**")
        st.code(
            "\\\\<서버>\\RA\\30_해외등록\\\n"
            "├─ BR_Brazil\\\n"
            "│  ├─ 00_국가공통\\                 국가 요건, 기존 등록증, 현지 양식\n"
            "│  └─ R27-0001_PRK-8000_270115\\\n"
            "│     ├─ 01_요청자료\\              영업이 받은 현지 양식, 메일 원문\n"
            "│     ├─ 02_작업본\\                RA 초안\n"
            "│     └─ 03_전달본\\                최종 PDF\n",
            language=None,
        )


# ═══════════════════════════════════════════════════════════════════════════
# 메인
# ═══════════════════════════════════════════════════════════════════════════
def main():
    if not me():
        login_view()
        return

    pages = ["대시보드", "새 요청", "요청 목록", "요청 상세"] + (["설정"] if is_ra() else [])
    if "_goto" in st.session_state:
        st.session_state.page = st.session_state.pop("_goto")
    if "page" not in st.session_state:
        st.session_state.page = "요청 상세" if st.query_params.get("req") else "대시보드"

    with st.sidebar:
        st.markdown("### 📑 해외 등록 서류 요청")
        st.caption(f"{me()['name']} · {'RA' if is_ra() else '영업'}")
        st.radio("메뉴", pages, key="page", label_visibility="collapsed")
        st.divider()
        if IS_DEMO_DB:
            st.warning("시범 모드: 데이터가 앱 재시작 시 초기화될 수 있습니다. 운영 전 README의 DB 연결을 해 주세요.", icon="⚠️")
        if st.button("로그아웃", width="stretch"):
            st.session_state.clear()
            st.query_params.clear()
            st.rerun()

    page = st.session_state.page
    if page != "요청 상세" and "req" in st.query_params:
        del st.query_params["req"]
    if page == "대시보드":
        page_dashboard()
    elif page == "새 요청":
        page_new()
    elif page == "요청 목록":
        page_list()
    elif page == "요청 상세":
        page_detail()
    elif page == "설정":
        page_settings()


main()
