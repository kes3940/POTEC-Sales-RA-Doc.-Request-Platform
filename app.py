"""POTEC Sales → RA Document Request Platform (Streamlit)

영업이 RA에 해외 등록 서류를 요청하고, 진행 상황 / 전달 예정일 / 서버 폴더 경로를
한 화면에서 확인하는 앱.

데이터 저장:
  - Streamlit secrets 에 DATABASE_URL 이 있으면 그 DB(예: Supabase Postgres)를 사용
  - 없으면 로컬 SQLite 파일(reg_request.db)을 사용 (시범용: 앱이 재시작되면 초기화될 수 있음)
"""

import base64
import html as html_lib
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import requests
import sqlalchemy as sa
import streamlit as st

from geo import COUNTRY_GEO

st.set_page_config(page_title="POTEC Document Request Platform", page_icon="📑", layout="wide")

KST = ZoneInfo("Asia/Seoul")
ASSETS = Path(__file__).parent / "assets"
LOGO_PATH = ASSETS / "potec_logo.png"

# ═══════════════════════════════════════════════════════════════════════════
# Brand colours (POTEC blue, gradient)
# ═══════════════════════════════════════════════════════════════════════════
NAVY = "#111B5C"     # darker shade for hover
BLUE = "#182678"     # POTEC homepage navy (menu panel)
MID = "#3699FE"      # POTEC homepage accent blue
SKY = "#6880C0"      # POTEC homepage sub-link blue
ICE = "#EEF1FA"
LINK = "#2259CF"
PALETTE = ["#182678", "#3699FE", "#F2A541", "#2BAE66", "#7B61C9", "#E4572E", "#9DB0E0", "#D94F8A", "#3BB5B0", "#C2A100", "#9AA5B1", "#5C6B7A", "#6880C0"]

# ═══════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════
STATUS = {
    "submitted": "Requested",
    "in_progress": "In Progress",
    "closed": "Closed",
    "on_hold": "On Hold",
    "cancelled": "Cancelled",
}
# statuses used before 2026-12-28 are shown as the nearest simple status
LEGACY_STATUS = {"reviewing": "in_progress", "info_needed": "in_progress", "waiting_external": "in_progress", "delivered": "closed"}
STATUS_COLOR = {  # (background, text)
    "submitted": ("#FDECEA", "#C62828"),    # red
    "in_progress": ("#E3F5EA", "#1E7B4A"),  # green
    "closed": ("#EEF0F2", "#6B7280"),       # grey
    "on_hold": ("#FFF6D1", "#A16B00"),      # yellow
    "cancelled": ("#F1EAFB", "#6D3FC0"),    # purple
}
STATUS_ICON = {"submitted": "🔴", "in_progress": "🟢", "closed": "⚪", "on_hold": "🟡", "cancelled": "🟣"}
OPEN_STATUSES = ["submitted", "in_progress", "on_hold"]
NEEDS_PLANNED = ["in_progress"]


def norm_status(s) -> str:
    s = s or "submitted"
    return LEGACY_STATUS.get(s, s)
PRIORITIES = ["High", "Medium", "Low"]
PRIORITY_BADGE = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟢 Low"}
FORMATS = ["Hard Copy", "Soft Copy"]
LETTER_DOC = "Letter / Declaration"

SETTINGS_VERSION = 2
DEFAULT_SETTINGS = {
    "folder_root": r"\\fileserver\RA\30_해외등록",
    "sub_folders": ["01_요청자료", "02_작업본", "03_전달본"],
    "purposes": ["New Registration", "Renewal", "Change Registration", "Tender", "Dealer Registration", "Other"],
    "documents": [
        "CFS (Certificate of Free Sale)", "ISO 13485 Certificate", "CE Certificate (MDR)",
        "EU Declaration of Conformity", "Letter of Authorization (LoA)", LETTER_DOC,
        "MFDS License / Manufacturing Certificate", "Technical File Summary (STED)", "Instructions for Use",
        "Labels / Product Photos", "Test Reports (IEC 60601 etc.)", "Risk Management / Clinical Evaluation Summary", "Other",
    ],
    "legalization": ["Not required", "Notarization", "Apostille", "Embassy Legalization", "Not sure (RA to check)"],
    "ask_legalization": False,  # show the Notarization / Apostille question (off while RA does not handle notarization)
    "favorite_countries": ["US", "JP", "CN", "BR", "MX", "IN", "VN", "TH", "ID", "SA", "AE", "TR", "RU", "AU"],
}
LIST_SETTING_KEYS = ["purposes", "documents", "legalization"]

DEFAULT_USERS = [
    ("Sales User 1", "Overseas Sales 1", "sales"),
    ("Sales User 2", "Overseas Sales 2", "sales"),
    ("Sunny", "RA", "ra"),
]

# ISO 3166-1 alpha-2 : English name
COUNTRIES = {
    "AE": "United Arab Emirates", "AR": "Argentina", "AT": "Austria", "AU": "Australia", "AZ": "Azerbaijan",
    "BD": "Bangladesh", "BE": "Belgium", "BG": "Bulgaria", "BH": "Bahrain", "BO": "Bolivia", "BR": "Brazil",
    "BY": "Belarus", "CA": "Canada", "CH": "Switzerland", "CL": "Chile", "CN": "China", "CO": "Colombia",
    "CR": "Costa Rica", "CY": "Cyprus", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "DO": "Dominican Republic",
    "DZ": "Algeria", "EC": "Ecuador", "EE": "Estonia", "EG": "Egypt", "ES": "Spain", "ET": "Ethiopia", "FI": "Finland",
    "FR": "France", "GB": "United Kingdom", "GE": "Georgia", "GH": "Ghana", "GR": "Greece", "GT": "Guatemala",
    "HK": "Hong Kong", "HN": "Honduras", "HR": "Croatia", "HU": "Hungary", "ID": "Indonesia", "IE": "Ireland",
    "IL": "Israel", "IN": "India", "IQ": "Iraq", "IR": "Iran", "IS": "Iceland", "IT": "Italy", "JO": "Jordan",
    "JP": "Japan", "KE": "Kenya", "KG": "Kyrgyzstan", "KH": "Cambodia", "KR": "South Korea", "KW": "Kuwait",
    "KZ": "Kazakhstan", "LA": "Laos", "LB": "Lebanon", "LK": "Sri Lanka", "LT": "Lithuania", "LU": "Luxembourg",
    "LV": "Latvia", "LY": "Libya", "MA": "Morocco", "MD": "Moldova", "MM": "Myanmar", "MN": "Mongolia", "MO": "Macao",
    "MT": "Malta", "MX": "Mexico", "MY": "Malaysia", "NG": "Nigeria", "NL": "Netherlands", "NO": "Norway", "NP": "Nepal",
    "NZ": "New Zealand", "OM": "Oman", "PA": "Panama", "PE": "Peru", "PH": "Philippines", "PK": "Pakistan",
    "PL": "Poland", "PT": "Portugal", "PY": "Paraguay", "QA": "Qatar", "RO": "Romania", "RS": "Serbia", "RU": "Russia",
    "SA": "Saudi Arabia", "SE": "Sweden", "SG": "Singapore", "SI": "Slovenia", "SK": "Slovakia", "SV": "El Salvador",
    "SY": "Syria", "TH": "Thailand", "TJ": "Tajikistan", "TN": "Tunisia", "TR": "Türkiye", "TW": "Taiwan",
    "TZ": "Tanzania", "UA": "Ukraine", "UG": "Uganda", "US": "United States", "UY": "Uruguay", "UZ": "Uzbekistan",
    "VE": "Venezuela", "VN": "Vietnam", "YE": "Yemen", "ZA": "South Africa", "ZM": "Zambia", "ZW": "Zimbabwe",
}


def country_label(code: str) -> str:
    return f"{COUNTRIES[code]} ({code})" if code in COUNTRIES else code


def now_kst() -> datetime:
    return datetime.now(KST).replace(tzinfo=None, microsecond=0)


def today_kst() -> date:
    return now_kst().date()


# ═══════════════════════════════════════════════════════════════════════════
# Styling
# ═══════════════════════════════════════════════════════════════════════════
@st.cache_data
def logo_b64() -> str:
    return base64.b64encode(LOGO_PATH.read_bytes()).decode() if LOGO_PATH.exists() else ""


def inject_css():
    st.markdown(f"""
<style>
  html, body, [class*="st-"], .stApp, .stMarkdown, p, span, div, label, input, textarea, select, button, h1, h2, h3, h4, h5, h6, li, td, th {{
    font-family: Verdana, Geneva, Tahoma, sans-serif !important;
  }}
  [data-testid="stIconMaterial"], .material-symbols-rounded, [class*="material-symbols"] {{ font-family: "Material Symbols Rounded" !important; }}
  code, pre, .stCode * {{ font-family: Consolas, "Courier New", monospace !important; }}
  [data-testid="stSidebar"] {{
    background: {BLUE};
  }}
  [data-testid="stSidebar"] * {{ color: #FFFFFF; }}
  [data-testid="stSidebar"] [data-testid="stAlert"] * {{ color: #1d2433; }}
  [data-testid="stSidebar"] button {{ background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.45); }}
  [data-testid="stSidebar"] button:hover {{ background: rgba(255,255,255,0.25); }}
  [data-testid="stSidebar"] [role="radiogroup"] label {{ padding: 6px 8px; border-radius: 8px; }}
  [data-testid="stSidebar"] [data-testid="stLinkButton"] a {{ background: #FFFFFF; border: none; box-shadow: 0 3px 10px rgba(0,0,0,0.18); }}
  [data-testid="stSidebar"] [data-testid="stLinkButton"] a * {{ color: {NAVY} !important; font-weight: 700; }}
  [data-testid="stSidebar"] [data-testid="stLinkButton"] a:hover {{ background: {ICE}; }}
  [data-testid="stSidebar"] [role="radiogroup"] label:hover {{ background: rgba(255,255,255,0.12); }}
  .logo-card {{ background: #FFFFFF; border-radius: 14px; padding: 20px 18px; margin: -8px 0 14px;
               display: flex; align-items: center; justify-content: center;
               box-shadow: 0 4px 14px rgba(0,0,0,0.18); text-align: center; }}
  .logo-card img {{ display: block; width: 150px; max-width: 100%; height: auto; margin: 0 auto; }}
  .logo-card .sub {{ color: {BLUE} !important; font-size: 9.5px; font-weight: 700; letter-spacing: .04em; margin-top: 6px; white-space: nowrap; }}
  [data-testid="stMainBlockContainer"], .block-container {{ padding-top: 3.4rem !important; padding-bottom: 3rem !important; }}
  header[data-testid="stHeader"] {{ background: transparent; }}
  .hero {{ background: {BLUE};
           border-radius: 16px; padding: 16px 26px; margin-bottom: 12px; color: #FFFFFF; }}
  .hero h1 {{ color: #FFFFFF; font-size: 25px; margin: 0; padding: 0; }}
  .hero p {{ color: rgba(255,255,255,0.88); margin: 4px 0 0; font-size: 14px; }}
  .kpi {{ background: linear-gradient(160deg, #FFFFFF 0%, {ICE} 100%); border: 1px solid #D9DEF0;
          border-left: 6px solid {BLUE}; border-radius: 14px; padding: 14px 18px; }}
  .kpi .num {{ font-size: 32px; font-weight: 800; color: {NAVY}; line-height: 1.1; }}
  .kpi .lbl {{ color: #5B6B82; font-size: 13px; margin-top: 2px; }}
  .kpi.alert {{ border-left-color: #E4572E; }} .kpi.alert .num {{ color: #C0352B; }}
  .kpi.ok {{ border-left-color: #2BAE66; }}
  .kpi.soon {{ border-left-color: {SKY}; }}
  .badge {{ display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: 12px; font-weight: 700; white-space: nowrap; }}
  .card-title {{ font-size: 17px; font-weight: 700; color: {NAVY}; margin-bottom: 6px; }}
  .muted {{ color: #667085; font-size: 12.5px; }}
  .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"], [data-testid="stBaseLinkButton-primary"], a[kind="primary"] {{
    background: {BLUE}; border: none; }}
  .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover, [data-testid="stBaseLinkButton-primary"]:hover, a[kind="primary"]:hover {{
    background: {NAVY}; }}
  div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 14px; }}
  /* clickable KPI cards: an invisible button covers the whole card */
  [class*="st-key-kpibox_"] {{ position: relative; }}
  [class*="st-key-kpibox_"] [data-testid="stElementContainer"]:has(.stButton) {{ position: absolute !important; inset: 0; z-index: 2; width: auto !important; height: auto !important; margin: 0; }}
  [class*="st-key-kpibox_"] .stButton {{ position: absolute; inset: 0; }}
  [class*="st-key-kpibox_"] .stButton button {{ width: 100%; height: 100%; opacity: 0; cursor: pointer; }}
  [class*="st-key-kpibox_"] .kpi {{ transition: transform .12s, box-shadow .12s; }}
  [class*="st-key-kpibox_"]:hover .kpi {{ transform: translateY(-2px); box-shadow: 0 6px 16px rgba(24,38,120,.18); }}
  .kpi .go {{ float: right; color: {MID}; font-size: 12px; font-weight: 700; margin-top: 14px; }}
  /* floating "+" button (new request) */
  .st-key-fab_new {{ position: fixed; right: 34px; bottom: 34px; z-index: 1000; width: auto !important; }}
  .st-key-fab_new button, .st-key-fab_new a {{ width: 58px; height: 58px; border-radius: 50%; border: none; color: #FFFFFF;
      background: {BLUE}; box-shadow: 0 6px 18px rgba(24,38,120,.35);
      display: flex; align-items: center; justify-content: center; padding: 0; }}
  .st-key-fab_new button p, .st-key-fab_new a p {{ font-size: 30px !important; font-weight: 400; line-height: 1; color: #FFFFFF !important; }}
  .st-key-fab_new button:hover, .st-key-fab_new a:hover {{ background: {MID}; color: #FFFFFF; }}
  /* loading indicator: spinner in the middle of the screen while the app is working */
  @keyframes potec-spin {{ to {{ transform: rotate(360deg); }} }}
  @keyframes potec-show {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  .stApp::after, .stApp::before {{ display: none; position: fixed; left: 50%; z-index: 100000; pointer-events: none; }}
  .stApp::after {{ content: ""; top: 50%; width: 54px; height: 54px; margin: -46px 0 0 -27px; border-radius: 50%;
      border: 5px dotted {MID}; border-top-color: {NAVY}; box-sizing: border-box; z-index: 100001; }}
  .stApp::before {{ content: "Loading…"; top: 50%; width: 150px; height: 128px; margin: -64px 0 0 -75px; box-sizing: border-box;
      padding-top: 92px; text-align: center; background: rgba(255,255,255,.97); border-radius: 18px;
      box-shadow: 0 10px 30px rgba(24,38,120,.22); color: {NAVY}; font-size: 13px; font-weight: 700; letter-spacing: .04em; }}
  .stApp:has([data-testid^="stStatusWidgetRunning"])::after, .stApp:has([data-stale="true"])::after {{
      display: block; animation: potec-spin 1s linear infinite, potec-show .3s ease-out .25s both; }}
  .stApp:has([data-testid^="stStatusWidgetRunning"])::before, .stApp:has([data-stale="true"])::before {{
      display: block; animation: potec-show .3s ease-out .25s both; }}
  [data-stale="true"] {{ opacity: .55 !important; transition: opacity .2s; }}
  /* overlay containers: no negative markdown margins, so the invisible button covers the whole card/row */
  [class*="st-key-kpibox_"] [data-testid="stMarkdownContainer"], .st-key-logo_home [data-testid="stMarkdownContainer"],
  [class*="st-key-lrow_"] [data-testid="stMarkdownContainer"], .st-key-ltable [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
  [class*="st-key-kpibox_"] [data-testid="stElementContainer"], .st-key-logo_home [data-testid="stElementContainer"],
  [class*="st-key-lrow_"] [data-testid="stElementContainer"] {{ margin-bottom: 0 !important; }}
  /* sidebar: clickable logo (→ Dashboard) */
  .st-key-logo_home {{ position: relative; }}
  .st-key-logo_home [data-testid="stVerticalBlock"], .st-key-logo_home {{ gap: 0 !important; }}
  [class*="st-key-kpibox_"], [class*="st-key-kpibox_"] [data-testid="stVerticalBlock"] {{ gap: 0 !important; }}
  .st-key-logo_home [data-testid="stElementContainer"]:has(.stButton) {{ position: absolute !important; inset: 0; z-index: 2; width: auto !important; height: auto !important; margin: 0; }}
  .st-key-logo_home .stButton {{ position: absolute; inset: 0; }}
  .st-key-logo_home .stButton button {{ width: 100%; height: 100%; opacity: 0; cursor: pointer; }}
  .st-key-logo_home:hover .logo-card {{ box-shadow: 0 6px 20px rgba(0,0,0,0.30); }}
  .platform-name {{ color: #FFFFFF; font-size: 11.5px; font-weight: 700; letter-spacing: .08em; text-align: center;
                    white-space: nowrap; margin: -4px 0 18px; opacity: .95; }}
  /* sidebar menu: plain text items separated by thin translucent lines */
  .st-key-navmenu, .st-key-navmenu [data-testid="stVerticalBlock"] {{ gap: 0 !important; }}
  [data-testid="stSidebar"] .st-key-navmenu button > div {{ justify-content: flex-start; width: 100%; }}
  .st-key-navmenu {{ border-top: 1px solid rgba(255,255,255,0.28); }}
  [data-testid="stSidebar"] .st-key-navmenu button {{ background: transparent; border: none; border-bottom: 1px solid rgba(255,255,255,0.28);
      border-radius: 0; justify-content: flex-start; padding: 10px 14px; min-height: 0; }}
  [data-testid="stSidebar"] .st-key-navmenu button:hover {{ background: rgba(255,255,255,0.12); }}
  [data-testid="stSidebar"] .st-key-navmenu button p {{ font-size: 15px !important; white-space: nowrap; }}
  [data-testid="stSidebar"] .st-key-navmenu [class*="st-key-navon_"] button {{ background: rgba(255,255,255,0.18); box-shadow: inset 4px 0 0 #FFFFFF; }}
  [data-testid="stSidebar"] .st-key-navmenu [class*="st-key-navon_"] button p {{ font-weight: 700; }}
  /* request list: header + whole-row click */
  .st-key-ltable, .st-key-ltable [data-testid="stVerticalBlock"] {{ gap: 0 !important; }}
  .lgrid {{ display: grid; grid-template-columns: 1.25fr 1.3fr 1.25fr 1.1fr 1.9fr .95fr 1.15fr .95fr 1.3fr 1.3fr; gap: 10px;
            align-items: center; padding: 10px 12px; font-size: 13px; border-bottom: 1px solid #E3EAF5; }}
  .lgrid > div {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .lhead {{ background: #E3E7F5; color: {NAVY}; font-weight: 700; border-radius: 10px 10px 0 0; border-bottom: 2px solid #C3CAE6; }}
  .lrow {{ background: #FFFFFF; color: #1d2433; transition: background .1s; }}
  .lrow .rno {{ font-weight: 700; color: {BLUE}; }}
  [class*="st-key-lrow_"] {{ position: relative; }}
  [class*="st-key-lrow_"] [data-testid="stElementContainer"]:has(.stButton) {{ position: absolute !important; inset: 0; z-index: 2; width: auto !important; height: auto !important; margin: 0; }}
  [class*="st-key-lrow_"] .stButton {{ position: absolute; inset: 0; }}
  [class*="st-key-lrow_"] .stButton button {{ width: 100%; height: 100%; opacity: 0; cursor: pointer; }}
  [class*="st-key-lrow_"]:hover .lrow {{ background: {ICE}; box-shadow: inset 4px 0 0 {MID}; }}
  .st-key-list_adv_btn button p {{ font-size: 11.5px !important; white-space: nowrap; }}
  /* request detail: coloured section title bands (same colours as the list header row) */
  .card-title.sec {{ margin: -1rem -1rem 0.4rem; padding: 11px 1rem; background: #E3E7F5; border-bottom: 2px solid #C3CAE6;
                     border-radius: 13px 13px 0 0; font-size: 16px; }}
  [data-testid="stMarkdownContainer"]:has(> div > .card-title.sec), [data-testid="stMarkdown"]:has(.card-title.sec) {{ overflow: visible; }}
  /* priority pills coloured like the list badges (High red, Medium orange, Low green) */
  [class*="st-key-nf_prio_"] button {{ border-width: 2px; font-weight: 700; }}
  [class*="st-key-nf_prio_"] button:nth-of-type(1) {{ border-color: #E4572E; color: #C0352B; }}
  [class*="st-key-nf_prio_"] button:nth-of-type(2) {{ border-color: #F2A541; color: #B7701B; }}
  [class*="st-key-nf_prio_"] button:nth-of-type(3) {{ border-color: #2BAE66; color: #1E7F4A; }}
  [class*="st-key-nf_prio_"] button:nth-of-type(1)[aria-checked="true"] {{ background: #E4572E !important; border-color: transparent !important; color: #FFFFFF; }}
  [class*="st-key-nf_prio_"] button:nth-of-type(2)[aria-checked="true"] {{ background: #F2A541 !important; border-color: transparent !important; color: #FFFFFF; }}
  [class*="st-key-nf_prio_"] button:nth-of-type(3)[aria-checked="true"] {{ background: #2BAE66 !important; border-color: transparent !important; color: #FFFFFF; }}
  [class*="st-key-nf_prio_"] button[aria-checked="true"] * {{ color: #FFFFFF !important; }}
</style>""", unsafe_allow_html=True)


VFONT = "Verdana, Geneva, Tahoma, sans-serif"


def vfont(chart):
    return chart.configure(font=VFONT).configure_axis(labelFont=VFONT, titleFont=VFONT).configure_legend(labelFont=VFONT, titleFont=VFONT)


def hero(title: str, subtitle: str = ""):
    st.markdown(f"<div class='hero'><h1>{title}</h1>{f'<p>{subtitle}</p>' if subtitle else ''}</div>", unsafe_allow_html=True)


def badge(status: str) -> str:
    bg, fg = STATUS_COLOR.get(status, ("#EEE", "#333"))
    return f"<span class='badge' style='background:{bg};color:{fg}'>{STATUS.get(status, status)}</span>"


def kpi(col, num, label, cls=""):
    col.markdown(f"<div class='kpi {cls}'><div class='num'>{num}</div><div class='lbl'>{label}</div></div>", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════
# DB
# ═══════════════════════════════════════════════════════════════════════════
def _secret(key: str, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


DB_URL = _secret("DATABASE_URL") or "sqlite:///reg_request.db"
# Google Sheets mode: Apps Script web app URL + token (see google-apps-script/README.md)
GAS_URL = _secret("GAS_URL")
GAS_TOKEN = _secret("GAS_TOKEN")
USE_SHEETS = bool(GAS_URL and GAS_TOKEN)
IS_DEMO_DB = DB_URL.startswith("sqlite") and not USE_SHEETS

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
    sa.Column("letter_content", sa.Text),
    sa.Column("doc_format", sa.String(50)),   # "Hard Copy, Soft Copy"
    sa.Column("doc_language", sa.String(100)),
    sa.Column("copies", sa.String(200)),
    sa.Column("legalization", sa.String(50)),
    sa.Column("priority", sa.String(10)),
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
REG_STATUSES = ["Registered", "In Progress", "Expired", "Withdrawn"]
T_REG = sa.Table(
    "rr_registrations", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("model", sa.String(100), nullable=False),
    sa.Column("country_code", sa.String(2), nullable=False),
    sa.Column("authority", sa.String(100)),
    sa.Column("reg_no", sa.String(100)),
    sa.Column("status", sa.String(20), nullable=False, server_default="Registered"),
    sa.Column("reg_date", sa.Date),
    sa.Column("expiry_date", sa.Date),
    sa.Column("notes", sa.String(300)),
)
T_SET = sa.Table(
    "rr_settings", meta,
    sa.Column("key", sa.String(50), primary_key=True),
    sa.Column("value", sa.Text, nullable=False),
)


def _migrate(eng):
    """Add columns introduced after the first version (keeps existing data)."""
    insp = sa.inspect(eng)
    have = {c["name"] for c in insp.get_columns("rr_requests")}
    with eng.begin() as c:
        for col in T_REQ.columns:
            if col.name not in have:
                c.execute(sa.text(f"ALTER TABLE rr_requests ADD COLUMN {col.name} {col.type.compile(eng.dialect)}"))


@st.cache_resource
def get_engine():
    eng = sa.create_engine(DB_URL, pool_pre_ping=True)
    meta.create_all(eng)
    _migrate(eng)
    if eng.dialect.name == "postgresql":
        # Supabase 자동 REST API로 테이블이 노출되지 않도록 RLS를 켠다 (앱의 DB 계정은 영향 없음)
        with eng.begin() as c:
            for t in ("rr_users", "rr_requests", "rr_events", "rr_settings", "rr_registrations"):
                c.execute(sa.text(f"alter table {t} enable row level security"))
    with eng.begin() as c:
        if c.execute(sa.select(sa.func.count()).select_from(T_USERS)).scalar() == 0:
            c.execute(T_USERS.insert(), [{"name": n, "team": t, "role": r, "active": True} for n, t, r in DEFAULT_USERS])
        have = {r[0]: r[1] for r in c.execute(sa.select(T_SET.c.key, T_SET.c.value))}
        ver = int(json.loads(have.get("settings_version", "1")))
        for k, v in DEFAULT_SETTINGS.items():
            if k not in have or (ver < SETTINGS_VERSION and k in LIST_SETTING_KEYS):
                c.execute(T_SET.delete().where(T_SET.c.key == k))
                c.execute(T_SET.insert().values(key=k, value=json.dumps(v, ensure_ascii=False)))
        if ver < SETTINGS_VERSION:
            c.execute(T_SET.delete().where(T_SET.c.key == "settings_version"))
            c.execute(T_SET.insert().values(key="settings_version", value=str(SETTINGS_VERSION)))
    return eng


ENG = None if USE_SHEETS else get_engine()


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
    d["status"] = norm_status(d.get("status"))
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


REG_COLS = ["model", "country_code", "authority", "reg_no", "status", "reg_date", "expiry_date", "notes"]


def list_registrations() -> pd.DataFrame:
    with ENG.connect() as c:
        rows = c.execute(sa.select(T_REG).order_by(T_REG.c.model, T_REG.c.country_code)).mappings().all()
    return pd.DataFrame(rows, columns=["id"] + REG_COLS)


def normalize_registrations(df: pd.DataFrame) -> list:
    recs = []
    for _, r in df.iterrows():
        model = str(r.get("model") or "").strip()
        cc = str(r.get("country_code") or "").strip().upper()[:2]
        if not model or not cc:
            continue
        def d(v):
            if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT or str(v).strip() in ("", "NaT", "nan"):
                return None
            return pd.to_datetime(v).date()
        status = str(r.get("status") or "Registered").strip()
        recs.append(dict(model=model, country_code=cc, authority=str(r.get("authority") or "").strip() or None,
                         reg_no=str(r.get("reg_no") or "").strip() or None,
                         status=status if status in REG_STATUSES else "Registered",
                         reg_date=d(r.get("reg_date")), expiry_date=d(r.get("expiry_date")),
                         notes=str(r.get("notes") or "").strip() or None))
    return recs


def replace_registrations(df: pd.DataFrame):
    recs = normalize_registrations(df)
    with ENG.begin() as c:
        c.execute(T_REG.delete())
        if recs:
            c.execute(T_REG.insert(), recs)
    return len(recs)


SAMPLE_REGS = [
    ("PRK-8000", "US", "FDA", "Registered"), ("PRK-8000", "JP", "PMDA", "Registered"), ("PRK-8000", "BR", "ANVISA", "Registered"),
    ("PRK-8000", "MX", "COFEPRIS", "Registered"), ("PRK-8000", "IN", "CDSCO", "In Progress"), ("PRK-8000", "SA", "SFDA", "Registered"),
    ("PRK-7000", "US", "FDA", "Registered"), ("PRK-7000", "VN", "DMEC", "Registered"), ("PRK-7000", "TH", "Thai FDA", "Registered"),
    ("PRK-7000", "TR", "TITCK", "Registered"), ("PRK-7000", "RU", "Roszdravnadzor", "Withdrawn"), ("AKR 500", "CN", "NMPA", "Registered"),
    ("AKR 500", "ID", "Kemenkes", "Registered"), ("AKR 500", "AE", "MOHAP", "Registered"), ("AKR 500", "AU", "TGA", "In Progress"),
    ("PDR-9000", "JP", "PMDA", "In Progress"), ("PDR-9000", "CO", "INVIMA", "Registered"),
]


def load_sample_registrations():
    df = pd.DataFrame([{"model": m, "country_code": c, "authority": a, "status": st_, "notes": "SAMPLE"} for m, c, a, st_ in SAMPLE_REGS])
    replace_registrations(df)


def safe_seg(s: str) -> str:
    for ch in '/\\:*?"<>|':
        s = s.replace(ch, "")
    return "_".join(s.split())


def build_folder_path(settings: dict, req_no: str, country_code: str, models: list, created: date) -> str:
    en = COUNTRIES.get(country_code, country_code)
    ms = [m for m in models if m]
    model_part = "GENERAL" if not ms else ("MULTI" if len(ms) >= 3 else "+".join(safe_seg(m) for m in ms))
    root = settings["folder_root"].rstrip("\\")
    return f"{root}\\{country_code}_{safe_seg(en)}\\{req_no}_{model_part}_{created.strftime('%y%m%d')}"


def create_request(data: dict, user: str, settings: dict) -> str:
    ts = now_kst()
    prefix = f"R{ts.strftime('%y')}-"
    with ENG.begin() as c:
        last = c.execute(sa.select(sa.func.max(T_REQ.c.req_no)).where(T_REQ.c.req_no.like(prefix + "%"))).scalar()
        n = int(last.split("-")[1]) + 1 if last else 1
        req_no = f"{prefix}{n:04d}"
        row = dict(data)
        row.update(
            req_no=req_no, created_at=ts, updated_at=ts, requester=user, status="submitted",
            urgent=data.get("priority") == "High",
            models=json.dumps(data["models"], ensure_ascii=False),
            documents=json.dumps(data["documents"], ensure_ascii=False),
            folder_path=build_folder_path(settings, req_no, data["country_code"], data["models"], ts.date()),
        )
        rid = c.execute(T_REQ.insert().values(**row)).inserted_primary_key[0]
        c.execute(T_EVT.insert().values(request_id=rid, created_at=ts, author=user, kind="created", body="Request submitted"))
    return req_no


def update_request(rid: int, patch: dict, notes: list, user: str, old_status: str):
    ts = now_kst()
    if patch.get("status") == "closed" and old_status != "closed" and not patch.get("delivered_date"):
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


def _user_vals(row) -> dict:
    return dict(name=str(row["name"]).strip(), team=row.get("team") or "", email=row.get("email") or "",
                role=row.get("role") or "sales", active=bool(row.get("active") if pd.notna(row.get("active")) else True))


def save_users(edited: pd.DataFrame):
    with ENG.begin() as c:
        keep_ids = []
        for _, row in edited.iterrows():
            if not str(row.get("name") or "").strip():
                continue
            vals = _user_vals(row)
            if pd.notna(row.get("id")):
                c.execute(T_USERS.update().where(T_USERS.c.id == int(row["id"])).values(**vals))
                keep_ids.append(int(row["id"]))
            else:
                keep_ids.append(c.execute(T_USERS.insert().values(**vals)).inserted_primary_key[0])
        c.execute(T_USERS.update().where(T_USERS.c.id.not_in(keep_ids)).values(active=False))


# ═══════════════════════════════════════════════════════════════════════════
# Google Sheets backend (used when GAS_URL / GAS_TOKEN are set)
# Same function names as the SQL versions above, so the pages don't change.
# ═══════════════════════════════════════════════════════════════════════════
LIST_SEP = " | "


class SheetsError(Exception):
    pass


@st.cache_data(ttl=20, show_spinner=False)
def _gs_all() -> dict:
    r = requests.get(GAS_URL, params={"token": GAS_TOKEN}, timeout=40)
    try:
        data = r.json()
    except ValueError:
        raise SheetsError(f"Google Apps Script returned non-JSON (HTTP {r.status_code}). 웹 앱 배포 설정(액세스: 모든 사용자)을 확인하세요.")
    if not data.get("ok"):
        raise SheetsError(f"Google Apps Script error: {data.get('error')}")
    return data


def _gs_post(action: str, **payload) -> dict:
    r = requests.post(GAS_URL, json={"token": GAS_TOKEN, "action": action, **payload}, timeout=60)
    try:
        data = r.json()
    except ValueError:
        raise SheetsError(f"Google Apps Script returned non-JSON (HTTP {r.status_code}).")
    _gs_all.clear()
    if not data.get("ok"):
        raise SheetsError(f"Google Apps Script error: {data.get('error')}")
    return data


def _d(v):
    v = str(v or "").strip()
    if not v:
        return None
    try:
        return date.fromisoformat(v[:10])
    except ValueError:
        return None


def _dt(v):
    v = str(v or "").strip()
    if not v:
        return None
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        return None


def _split(v) -> list:
    return [x.strip() for x in str(v or "").split(LIST_SEP.strip()) if x.strip()]


def _gs_request(r: dict) -> dict:
    d = {k: (v if v != "" else None) for k, v in r.items()}
    d.update(
        id=r["req_no"], created_at=_dt(r.get("created_at")), updated_at=_dt(r.get("updated_at")),
        models=_split(r.get("models")), documents=_split(r.get("documents")),
        planned_date=_d(r.get("planned_date")), delivered_date=_d(r.get("delivered_date")),
        status=norm_status(r.get("status")), requester=r.get("requester") or "",
        urgent=r.get("priority") == "High", desired_date=None,
    )
    return d


def gs_form_url() -> str:
    try:
        return _gs_all().get("form_url") or ""
    except Exception:
        return ""


def _sheets_backend():
    """Replace the SQL data functions with Google Sheets versions."""
    g = globals()

    def get_settings() -> dict:
        s = dict(DEFAULT_SETTINGS)
        s.update(_gs_all().get("settings") or {})
        return s

    def save_setting(key, value):
        _gs_post("save_setting", key=key, value=value)

    def list_users(active_only=True) -> pd.DataFrame:
        rows = []
        for i, u in enumerate(_gs_all().get("users") or [], start=1):
            active = str(u.get("active")).strip().lower() not in ("false", "0", "no", "")
            if active_only and not active:
                continue
            rows.append(dict(id=i, name=u.get("name"), team=u.get("team"), email=u.get("email"), role=u.get("role") or "sales", active=active))
        df = pd.DataFrame(rows, columns=["id", "name", "team", "email", "role", "active"])
        return df.sort_values(["role", "name"]).reset_index(drop=True) if not df.empty else df

    def save_users(edited):
        rows = [_user_vals(r) for _, r in edited.iterrows() if str(r.get("name") or "").strip()]
        _gs_post("replace", table="Users", rows=rows)

    def list_requests() -> list:
        reqs = [_gs_request(r) for r in _gs_all().get("requests") or [] if r.get("req_no")]
        return sorted(reqs, key=lambda r: r["created_at"] or datetime.min, reverse=True)

    def get_request_by_no(req_no):
        return next((r for r in list_requests() if r["req_no"] == req_no), None)

    def list_events(request_id) -> list:
        ev = [dict(e, created_at=_dt(e.get("created_at"))) for e in _gs_all().get("history") or [] if e.get("req_no") == request_id]
        return sorted(ev, key=lambda e: e["created_at"] or datetime.min)

    def list_registrations() -> pd.DataFrame:
        rows = []
        for i, r in enumerate(_gs_all().get("registrations") or [], start=1):
            rows.append(dict(id=i, **{c: r.get(c) or None for c in REG_COLS}))
        df = pd.DataFrame(rows, columns=["id"] + REG_COLS)
        for c in ("reg_date", "expiry_date"):
            df[c] = df[c].map(_d)
        return df.sort_values(["model", "country_code"]).reset_index(drop=True) if not df.empty else df

    def replace_registrations(df):
        recs = normalize_registrations(df)
        rows = [{k: (v.isoformat() if isinstance(v, date) else (v or "")) for k, v in r.items()} for r in recs]
        _gs_post("replace", table="Registrations", rows=rows)
        return len(rows)

    def create_request(data, user, settings):
        return _gs_post("create", data=dict(data), user=user)["req_no"]

    def update_request(rid, patch, notes, user, old_status):
        p = {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in patch.items()}
        _gs_post("update", req_no=rid, patch=p, notes=[list(n) for n in notes], user=user)

    def add_comment(rid, body, user):
        _gs_post("comment", req_no=rid, body=body, user=user)

    for f in (get_settings, save_setting, list_users, save_users, list_requests, get_request_by_no, list_events,
              list_registrations, replace_registrations, create_request, update_request, add_comment):
        g[f.__name__] = f


if USE_SHEETS:
    _sheets_backend()


def closed_date(r: dict):
    """Date the request was set to Closed (from history; falls back to last update)."""
    if r["status"] != "closed":
        return None
    evs = [e for e in list_events(r["id"]) if e["kind"] == "status" and ("→ Closed" in (e["body"] or "") or "→ Delivered" in (e["body"] or ""))]
    when = evs[-1]["created_at"] if evs else (r.get("updated_at") or r.get("created_at"))
    return when.date() if isinstance(when, datetime) else when


def is_overdue(r: dict) -> bool:
    return r["status"] in OPEN_STATUSES and r.get("planned_date") is not None and r["planned_date"] < today_kst()


def status_text(s: str) -> str:
    return f"{STATUS_ICON.get(s, '')} {STATUS.get(s, s)}"


def priority_of(r: dict) -> str:
    return r.get("priority") or ("High" if r.get("urgent") else "Medium")


# ═══════════════════════════════════════════════════════════════════════════
# Login
# ═══════════════════════════════════════════════════════════════════════════
PW_SALES = _secret("SALES_PASSWORD", "sales")
PW_RA = _secret("RA_PASSWORD", "ra")
USING_DEFAULT_PW = _secret("SALES_PASSWORD") is None or _secret("RA_PASSWORD") is None


def login_view():
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        if logo_b64():
            st.markdown(f"<div style='text-align:center;margin:30px 0 10px'><img src='data:image/png;base64,{logo_b64()}' style='width:200px'></div>", unsafe_allow_html=True)
        hero("Document Request Platform", "Sales → RA overseas registration document requests")
        users = list_users()
        if users.empty:
            st.error("No users registered. Please contact RA.")
            return
        labels = {f"{r['name']} · {'RA' if r['role'] in ('ra', 'admin') else 'Sales'}" + (f" ({r['team']})" if r["team"] and r["team"] != "RA" else ""): r
                  for _, r in users.iterrows()}
        with st.form("login"):
            pick = st.selectbox("Name", list(labels.keys()))
            pw = st.text_input("Team password", type="password")
            ok = st.form_submit_button("Sign in", type="primary", width="stretch")
        if USING_DEFAULT_PW:
            st.info("시범 운영 중: 비밀번호는 Sales `sales`, RA `ra` 입니다. 운영 전에 Streamlit Secrets 에서 바꿔 주세요.")
        if ok:
            u = labels[pick]
            expected = PW_RA if u["role"] in ("ra", "admin") else PW_SALES
            if pw == expected:
                st.session_state.user = {"name": u["name"], "team": u["team"], "role": u["role"]}
                st.rerun()
            else:
                st.error("Incorrect password.")


def me() -> dict:
    return st.session_state.get("user")


def is_ra() -> bool:
    return bool(me()) and me()["role"] in ("ra", "admin")


# ═══════════════════════════════════════════════════════════════════════════
# Dashboard
# ═══════════════════════════════════════════════════════════════════════════
NAV_PARENT = {"New Request": "Request List", "Request Detail": "Request List"}


def new_request_button(label: str, key: str, **kw):
    """New Request = Google Form (opens in a new tab). Falls back to the in-app form only in pilot mode."""
    url = gs_form_url() if USE_SHEETS else ""
    if url:
        st.link_button(label, url, key=key, help="Google Form 이 새 탭으로 열립니다.", **kw)
    elif st.button(label, key=key, **kw):
        goto("New Request")
        st.rerun()


def goto(page: str, list_view: str | None = None):
    """Move to a page on the next run (applied in main() before widgets are drawn)."""
    st.session_state["_goto"] = page
    if list_view:
        st.session_state["_list_view"] = list_view


def go_detail(req_no: str):
    st.session_state["_goto"] = "Request Detail"
    st.session_state.detail_no = req_no
    st.session_state.list_ver = st.session_state.get("list_ver", 0) + 1
    st.query_params["req"] = req_no


def mini_table(rows: list, key: str):
    if not rows:
        st.markdown("<div class='muted' style='padding:18px 0'>No requests.</div>", unsafe_allow_html=True)
        return
    for r in rows[:8]:
        c1, c2, c3, c4 = st.columns([1.7, 2.1, 1.5, 1.2])
        if c1.button(r["req_no"], key=f"{key}_{r['req_no']}", width="stretch"):
            go_detail(r["req_no"])
            st.rerun()
        c2.markdown(f"**{country_label(r['country_code'])}**  \n<span class='muted'>{', '.join(r['models'])} · {r['requester']}</span>", unsafe_allow_html=True)
        c3.markdown(badge(r["status"]) + "&nbsp;" + f"<span class='muted'>{PRIORITY_BADGE.get(priority_of(r), '')}</span>", unsafe_allow_html=True)
        c4.markdown(f"<span class='muted'>{r['created_at']:%Y-%m-%d}</span>", unsafe_allow_html=True)


@st.cache_data
def _asset(name: str) -> str:
    return (ASSETS / name).read_text(encoding="utf-8")


def registration_map(height: int | None = None):
    regs = list_registrations()
    if regs.empty:
        st.markdown("<div class='card-title'>Global Registration</div>", unsafe_allow_html=True)
        st.info("아직 등록 현황 데이터가 없습니다. RA가 Settings → Registrations 에서 모델별 등록 국가를 입력하거나 엑셀(CSV)로 올리면 여기에 세계지도로 표시됩니다.")
        if is_ra() and st.button("Load sample data (demo)"):
            load_sample_registrations()
            st.rerun()
        return
    rows = []
    for _, r in regs.iterrows():
        geo = COUNTRY_GEO.get(r["country_code"])
        if not geo:
            continue
        num, lon, lat = geo
        rows.append({"model": r["model"], "cc": r["country_code"], "num": num, "name": COUNTRIES.get(r["country_code"], r["country_code"]),
                     "lon": lon, "lat": lat, "authority": r["authority"] or "", "reg_no": r["reg_no"] or "", "status": r["status"],
                     "reg_date": str(r["reg_date"] or ""), "expiry": str(r["expiry_date"] or ""), "notes": r["notes"] or ""})
    models = sorted({x["model"] for x in rows})
    # orange = "In progress", grey = "Withdrawn" on the map, so models avoid those colours
    model_palette = [c for c in PALETTE if c not in ("#F2A541", "#9AA5B1", "#C2A100", "#E4572E")]
    colors = {m: model_palette[i % len(model_palette)] for i, m in enumerate(models)}
    sample = bool((regs["notes"].fillna("") == "SAMPLE").any())
    html = (_asset("reg_map.html")
            .replace("__D3_ARRAY__", _asset("vendor/d3-array.min.js"))
            .replace("__D3_GEO__", _asset("vendor/d3-geo.min.js"))
            .replace("__TOPOJSON__", _asset("vendor/topojson-client.min.js"))
            .replace("__WORLD__", _asset("vendor/countries-110m.json"))
            .replace("__REGS__", json.dumps(rows, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__COLORS__", json.dumps(colors))
            .replace("__SAMPLE__", "true" if sample else "false"))
    if height is None:  # fit the country ranking list without empty space
        n = len({x["num"] for x in rows if x["status"] != "Withdrawn"})
        height = 640 + 30 * min(max(n, 3), 8)
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:  # older Streamlit
        import streamlit.components.v1 as components
        components.html(html, height=height, scrolling=False)


def page_dashboard():
    hero("Dashboard", "Welcome RA &amp; Sales Document Request Platform")
    rows = list_requests()
    t = today_kst()
    new = [r for r in rows if r["status"] == "submitted"]
    open_ = [r for r in rows if r["status"] in OPEN_STATUSES]
    overdue = [r for r in rows if is_overdue(r)]
    done_month = [r for r in rows if r["status"] == "closed" and (closed_date(r) or date.min) >= t.replace(day=1)]

    sp, b1, b2 = st.columns([6, 1.6, 1.4])
    sp.markdown("<div class='muted' style='padding-top:8px'>숫자 카드를 누르면 해당 요청만 목록에서 볼 수 있습니다.</div>", unsafe_allow_html=True)
    if b1.button("📋 All Requests", width="stretch"):
        goto("Request List", "All"); st.session_state.pop("list_card", None); st.rerun()
    with b2:
        new_request_button("＋ New Request", "dash_new", type="primary", width="stretch")

    cards = [("new", len(new), "New Requests", "soon", "New"),
             ("open", len(open_), "Open Requests", "", "Open"),
             ("overdue", len(overdue), "Overdue Requests", "alert" if overdue else "", "Overdue"),
             ("done", len(done_month), "Closed This Month", "ok", "Closed this month")]
    for col, (key, n, label, cls, view) in zip(st.columns(4), cards):
        with col.container(key=f"kpibox_{key}"):
            st.markdown(f"<div class='kpi {cls}'><span class='go'>View →</span><div class='num'>{n}</div><div class='lbl'>{label}</div></div>",
                        unsafe_allow_html=True)
            if st.button(label, key=f"kpi_btn_{key}"):
                goto("Request List", view)
                st.session_state["list_card"] = view
                st.rerun()
    st.write("")
    with st.container(border=True):
        registration_map()


# ═══════════════════════════════════════════════════════════════════════════
# Document Request Form
# ═══════════════════════════════════════════════════════════════════════════
def page_new():
    hero("Document Request Form", "해외 등록에 필요한 서류를 RA에 요청합니다. * 표시는 필수 항목입니다.")
    if USE_SHEETS and gs_form_url():
        st.info(f"다음부터는 앱을 열지 않고 [Google Form]({gs_form_url()})으로 바로 요청할 수 있습니다. 같은 목록에 저장됩니다.", icon="⚡")
    s = get_settings()
    fav = [c for c in s["favorite_countries"] if c in COUNTRIES]
    rest = sorted([c for c in COUNTRIES if c not in fav], key=lambda c: COUNTRIES[c])
    options = [""] + fav + rest
    v = st.session_state.get("form_ver", 0)
    k = lambda name: f"nf_{name}_{v}"

    with st.container(border=True):
        c1, c2 = st.columns(2)
        country = c1.selectbox("Country *", options, key=k("country"),
                               format_func=lambda c: "Select (frequently used countries first)" if c == "" else country_label(c))
        dealer = c2.text_input("Dealer / Local Registration Agent", key=k("dealer"), placeholder="e.g. Oftalmo Brasil Ltda.")
        c3, c4 = st.columns(2)
        models_txt = c3.text_input("Model(s) *", key=k("models"), placeholder="e.g. PRK-8000, AKR 500",
                                   help="모델이 여러 개면 쉼표(,)로 구분해 주세요.")
        purpose = c4.selectbox("Purpose *", [""] + s["purposes"], key=k("purpose"), format_func=lambda x: x or "Select")
        documents = st.multiselect("Requested Documents *", s["documents"], key=k("docs"),
                                   help="목록에 없는 문서는 'Other'를 고르고 Details 에 적어 주세요.")
        letter = ""
        if LETTER_DOC in documents:
            letter = st.text_area("Letter / Declaration – content *", key=k("letter"), height=140,
                                  placeholder="Addressee, purpose and the statement to be declared. 필요한 문구나 현지 양식 내용을 적어 주세요.")
        c5, c6, c7 = st.columns([1.2, 1, 1])
        fmt = c5.pills("Format *", FORMATS, selection_mode="multi", key=k("fmt"), default=["Soft Copy"])
        copies = c6.text_input("No. of hard copies", key=k("copies"), placeholder="e.g. 2 originals",
                               disabled="Hard Copy" not in (fmt or []))
        priority = c7.pills("Priority *", PRIORITIES, key=k("prio"), default="Medium")
        legal = st.selectbox("Notarization / Apostille", s["legalization"], key=k("legal")) if s.get("ask_legalization") else ""
        details = st.text_area("Details", key=k("details"), placeholder="Local requirements, specific templates, summary of the dealer's e-mail, deadline if any")
        ref_link = st.text_input("Reference link", key=k("ref"), placeholder="Shared link to local templates or e-mails (optional)")
        submitted = st.button("Submit Request", type="primary")

    if submitted:
        models = [m.strip() for m in (models_txt or "").replace(";", ",").split(",") if m.strip()]
        errs = []
        if not country: errs.append("Select a country.")
        if not models: errs.append("Enter at least one model.")
        if not purpose: errs.append("Select a purpose.")
        if not documents: errs.append("Select at least one document.")
        if LETTER_DOC in documents and not letter.strip(): errs.append("Describe the Letter / Declaration content.")
        if not fmt: errs.append("Select a format (Hard Copy / Soft Copy).")
        if not priority: errs.append("Select a priority.")
        if errs:
            st.error("\n".join(f"- {e}" for e in errs))
            return
        req_no = create_request(dict(
            country_code=country, dealer=dealer.strip(), models=models, purpose=purpose, documents=documents,
            letter_content=letter.strip(), doc_format=", ".join(f for f in FORMATS if f in fmt),
            copies=copies.strip() if "Hard Copy" in fmt else "", legalization=legal, priority=priority,
            details=details.strip(), ref_link=ref_link.strip(),
        ), me()["name"], s)
        st.session_state.form_ver = v + 1
        st.session_state.flash = f"{req_no} has been submitted. 현지 양식 파일은 아래 서버 폴더의 01_요청자료 에 넣어 주세요."
        go_detail(req_no)
        st.rerun()


# ═══════════════════════════════════════════════════════════════════════════
# Request List
# ═══════════════════════════════════════════════════════════════════════════
def to_frame(rows: list) -> pd.DataFrame:
    return pd.DataFrame([{
        "Request No.": r["req_no"],
        "Requested": r["created_at"].date() if r["created_at"] else None,
        "Country": country_label(r["country_code"]),
        "Dealer": r["dealer"] or "",
        "Model(s)": ", ".join(r["models"]),
        "Documents": ", ".join(r["documents"]),
        "Format": r.get("doc_format") or "",
        "Priority": PRIORITY_BADGE.get(priority_of(r), ""),
        "Requester": r["requester"],
        "RA Owner": r["assignee"] or "",
        "Planned Delivery": r["planned_date"],
        "Status": status_text(r["status"]),
        "Overdue": "⚠️" if is_overdue(r) else "",
        "Closed On": closed_date(r),
        "Folder Path": r["folder_path"],
    } for r in rows])


PAGE_SIZE = 50
LIST_HEAD = ["Request No.", "Requested", "Country", "Model(s)", "Documents", "Priority", "Requester", "RA Owner", "Planned", "Status"]
PRIORITY_COLOR = {"High": ("#FDE7E1", "#C0352B"), "Medium": ("#FFF1DC", "#B7701B"), "Low": ("#E3F5EA", "#1E7F4A")}


def _esc(v) -> str:
    return html_lib.escape(str(v if v is not None else ""))


def request_table(rows: list):
    """Request list as rows: click anywhere on a row to open its detail page."""
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    pg = 1
    if pages > 1:
        pg = st.number_input(f"Page (1–{pages})", 1, pages, 1, key="list_page", width=160)
    chunk = rows[(pg - 1) * PAGE_SIZE: pg * PAGE_SIZE]
    with st.container(key="ltable"):
        st.markdown("<div class='lgrid lhead'>" + "".join(f"<div>{h}</div>" for h in LIST_HEAD) + "</div>", unsafe_allow_html=True)
        for r in chunk:
            p = priority_of(r)
            pbg, pfg = PRIORITY_COLOR.get(p, ("#EEE", "#333"))
            cells = [
                f"<div class='rno'>{_esc(r['req_no'])}{' ⚠️' if is_overdue(r) else ''}</div>",
                f"<div>{_esc(r['created_at'].date() if r['created_at'] else '')}</div>",
                f"<div title='{_esc(country_label(r['country_code']))}'>{_esc(country_label(r['country_code']))}</div>",
                f"<div title='{_esc(', '.join(r['models']))}'>{_esc(', '.join(r['models']))}</div>",
                f"<div title='{_esc(', '.join(r['documents']))}'>{_esc(', '.join(r['documents']))}</div>",
                f"<div><span class='badge' style='background:{pbg};color:{pfg}'>{_esc(p)}</span></div>",
                f"<div>{_esc(r['requester'])}</div>",
                f"<div>{_esc(r.get('assignee') or '—')}</div>",
                f"<div>{_esc(r['planned_date'] or '—')}</div>",
                f"<div>{badge(r['status'])}</div>",
            ]
            with st.container(key=f"lrow_{r['req_no']}"):
                st.markdown("<div class='lgrid lrow'>" + "".join(cells) + "</div>", unsafe_allow_html=True)
                if st.button(r["req_no"], key=f"open_{r['req_no']}"):
                    go_detail(r["req_no"])
                    st.rerun()
    st.write("")


CARD_TITLES = {"New": "New Requests", "Open": "Open Requests", "Overdue": "Overdue Requests", "Closed this month": "Closed This Month"}


def _view_match(r: dict, view: str, t: date) -> bool:
    if view == "Open" and r["status"] not in OPEN_STATUSES: return False
    if view == "New" and r["status"] != "submitted": return False
    if view == "Closed this month" and not (r["status"] == "closed" and (closed_date(r) or date.min) >= t.replace(day=1)): return False
    if view == "Overdue" and not is_overdue(r): return False
    if view == "Due within 7 days" and not (r["status"] in OPEN_STATUSES and r["planned_date"] and t <= r["planned_date"] <= t + timedelta(days=7)): return False
    if view == "Closed" and r["status"] != "closed": return False
    if view.startswith("Status: ") and STATUS[r["status"]] != view[8:]: return False
    return True


def page_list():
    hero("Request List", "Click anywhere on a row to open the request details.")
    rows = list_requests()
    t = today_kst()
    card = st.session_state.get("list_card")
    h1, h_all, h2 = st.columns([3.2, 2.8, 1.6])
    h1.markdown(f"<div class='card-title' style='padding-top:6px'>{CARD_TITLES.get(card, 'All Document Requests')}</div>", unsafe_allow_html=True)
    if card and h_all.button("View all requests →", key="list_all", type="tertiary"):
        st.session_state.pop("list_card", None); goto("Request List", "All"); st.rerun()
    with h2:
        new_request_button("＋ New Request", "list_new", type="primary", width="stretch")
    model = requester = ""
    mine = False
    if card:
        # opened from a dashboard card: search first, the rest under "Advanced Search"
        view = card
        base = [r for r in rows if _view_match(r, view, t)]
        sc, ac, _ = st.columns([3, 1.1, 1.9], vertical_alignment="center")
        q = sc.text_input("Search", placeholder="Search: request no., model, dealer, document, owner",
                          label_visibility="collapsed").strip().lower()
        adv = st.session_state.get("list_adv", False)
        if ac.button(("▾ " if adv else "▸ ") + "Advanced Search", key="list_adv_btn", type="tertiary"):
            st.session_state["list_adv"] = not adv
            st.rerun()
        country = prio = ""
        if adv:
            with st.container(border=True):
                a1, a2, a3, a4 = st.columns(4)
                cs = sorted({r["country_code"] for r in base}, key=lambda c: country_label(c))
                country = a1.selectbox("Country", [""] + cs, format_func=lambda c: "All countries" if c == "" else country_label(c), key="adv_country")
                model = a2.selectbox("Model", [""] + sorted({m for r in base for m in r["models"]}), format_func=lambda m: m or "All models", key="adv_model")
                prio = a3.selectbox("Priority", [""] + PRIORITIES, format_func=lambda p: p or "All", key="adv_prio")
                requester = a4.selectbox("Requester", [""] + sorted({r["requester"] for r in base if r["requester"]}), format_func=lambda x: x or "All requesters", key="adv_req")
    else:
        c1, c2, c3, c4 = st.columns([1.3, 1.3, 1, 2])
        view = c1.selectbox("View", LIST_VIEWS, key="list_view")
        used = sorted({r["country_code"] for r in rows}, key=lambda c: country_label(c))
        country = c2.selectbox("Country", [""] + used, format_func=lambda c: "All countries" if c == "" else country_label(c))
        prio = c3.selectbox("Priority", [""] + PRIORITIES, format_func=lambda p: p or "All")
        q = c4.text_input("Search", placeholder="Request no., model, dealer, document, owner").strip().lower()
        mine = st.checkbox("Only my assignments" if is_ra() else "Only my requests")

    def keep(r):
        if not _view_match(r, view, t): return False
        if model and model not in r["models"]: return False
        if requester and r["requester"] != requester: return False
        if country and r["country_code"] != country: return False
        if prio and priority_of(r) != prio: return False
        if mine and (r.get("assignee") if is_ra() else r["requester"]) != me()["name"]: return False
        if q:
            hay = " ".join([r["req_no"], r["dealer"] or "", country_label(r["country_code"]), " ".join(r["documents"]),
                            " ".join(r["models"]), r["requester"], r["assignee"] or "", r["details"] or ""]).lower()
            if q not in hay: return False
        return True

    filtered = [r for r in rows if keep(r)]
    st.caption(f"{len(filtered)} request(s)")
    if not filtered:
        st.info("No requests match the filters.")
        return
    df = to_frame(filtered)
    request_table(filtered)
    csv = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Export to Excel (CSV)", csv, file_name=f"POTEC_doc_requests_{t}.csv", mime="text/csv")


# ═══════════════════════════════════════════════════════════════════════════
# Request Detail
# ═══════════════════════════════════════════════════════════════════════════
def page_detail():
    # request detail page only: everything at 90% (other pages unchanged)
    st.markdown("<style>[data-testid=\"stMainBlockContainer\"] { zoom: .9; }</style>", unsafe_allow_html=True)
    rows = list_requests()
    if not rows:
        hero("Request Detail")
        st.info("No requests yet.")
        return
    nos = [r["req_no"] for r in rows]
    cur = st.session_state.get("detail_no") or st.query_params.get("req") or nos[0]
    if cur not in nos:
        cur = nos[0]
    r = get_request_by_no(cur)
    s = get_settings()
    hero(f"{r['req_no']} · {country_label(r['country_code'])}",
         f"{', '.join(r['models'])} · requested by {r['requester']} on {r['created_at']:%Y-%m-%d}")

    pick = st.selectbox("Switch request", nos, index=nos.index(cur),
                        format_func=lambda n: next(f"{n} · {country_label(x['country_code'])} · {', '.join(x['models'])} · {STATUS[x['status']]}" for x in rows if x["req_no"] == n))
    if pick != cur:
        go_detail(pick)
        st.rerun()
    st.session_state.detail_no = cur
    st.query_params["req"] = cur

    if st.session_state.get("flash"):
        st.success(st.session_state.pop("flash"))

    left, right = st.columns([2, 1])
    with left:
        with st.container(border=True):
            st.markdown("<div class='card-title sec'>Request</div>", unsafe_allow_html=True)
            info = {
                "Requester": f"{r['requester']} · {r['created_at']:%Y-%m-%d %H:%M}",
                "Dealer / Agent": r["dealer"] or "-",
                "Model(s)": ", ".join(r["models"]),
                "Purpose": r["purpose"] or "-",
                "Documents": ", ".join(r["documents"]),
                "Letter / Declaration": r.get("letter_content") or None,
                "Format": (r.get("doc_format") or "-") + (f" · {r['copies']}" if r.get("copies") else ""),
                "Priority": PRIORITY_BADGE.get(priority_of(r), "-"),
                "Notarization / Apostille": (r["legalization"] or "-") if s.get("ask_legalization") else None,
                "Desired date": str(r["desired_date"]) if r.get("desired_date") else None,
                "Details": r["details"] or "-",
                "Reference link": r["ref_link"] or "-",
            }
            for key, val in info.items():
                if val is None:
                    continue
                a, b = st.columns([1, 3])
                a.markdown(f"<span class='muted'>{key}</span>", unsafe_allow_html=True)
                b.write(val)

        with st.container(border=True):
            st.markdown("<div class='card-title sec'>History & Comments</div>", unsafe_allow_html=True)
            for e in list_events(r["id"]):
                when = f"{e['created_at']:%Y-%m-%d %H:%M}"
                if e["kind"] == "comment":
                    with st.chat_message("user", avatar="💬"):
                        st.caption(f"{when} · {e['author']}")
                        st.write(e["body"])
                else:
                    st.caption(f"• {when} · {e['author']} — {e['body']}")
            with st.form("comment", clear_on_submit=True):
                body = st.text_area("Comment", placeholder="Questions, answers, progress notes", label_visibility="collapsed")
                cc1, cc2 = st.columns(2)
                send = cc1.form_submit_button("Post comment", type="primary")
            if send:
                if not body.strip():
                    st.warning("Please write a comment.")
                else:
                    add_comment(r["id"], body.strip(), me()["name"])
                    st.rerun()

    with right:
        with st.container(border=True):
            st.markdown("<div class='card-title sec'>Progress</div>", unsafe_allow_html=True)
            st.markdown(f"**Status**&nbsp;&nbsp;{badge(r['status'])}", unsafe_allow_html=True)
            st.write(f"**RA owner**: {r['assignee'] or 'Unassigned'}")
            if r["planned_date"]:
                if is_overdue(r):
                    st.markdown(f"**Planned delivery**: :red[{r['planned_date']} (overdue)]")
                else:
                    st.write(f"**Planned delivery**: {r['planned_date']}")
            else:
                st.write("**Planned delivery**: TBD")
            st.write(f"**Closed on**: {closed_date(r) or '-'}")

        with st.container(border=True):
            st.markdown("<div class='card-title sec'>Server Folder</div>", unsafe_allow_html=True)
            path = r["folder_path"]
            st.caption("오른쪽 위 복사 아이콘을 누른 뒤 Win+R → Ctrl+V → Enter 로 폴더가 바로 열립니다.")
            st.code(path, language=None, wrap_lines=True)
            st.caption(f"Final documents ({s['sub_folders'][-1]})")
            st.code(path + "\\" + s["sub_folders"][-1], language=None, wrap_lines=True)
            st.caption("Sub-folders: " + ", ".join(s["sub_folders"]))
            st.caption("이 요청을 공유하려면 브라우저 주소창의 주소를 그대로 복사하면 됩니다.")

        if is_ra():
            ra_panel(r)
        elif r["requester"] == me()["name"]:
            sales_panel(r)


def ra_panel(r: dict):
    users = list_users()
    ra_names = users[users["role"].isin(["ra", "admin"])]["name"].tolist()
    keys = list(STATUS.keys())
    with st.container(border=True):
        st.markdown("<div class='card-title sec'>RA Actions</div>", unsafe_allow_html=True)
        if not r["assignee"] and st.button("Assign to me", width="stretch"):
            update_request(r["id"], {"assignee": me()["name"]}, [("field", f"RA owner: Unassigned → {me()['name']}")], me()["name"], r["status"])
            st.session_state.flash = "You are now the owner. Please set the status and planned delivery date."
            st.rerun()
        with st.form("ra_form"):
            status = st.selectbox("Status", keys, index=keys.index(r["status"]), format_func=lambda k: STATUS[k])
            opts = [""] + ra_names
            cur_assignee = r["assignee"] or ""
            assignee = st.selectbox("RA owner", opts, index=opts.index(cur_assignee) if cur_assignee in opts else 0,
                                    format_func=lambda x: x or "Unassigned")
            planned = st.date_input("Planned delivery date", value=r["planned_date"], format="YYYY-MM-DD",
                                    help="In Progress 로 바꿀 때는 필수입니다.")
            folder = st.text_input("Folder path (edit if needed)", value=r["folder_path"])
            save = st.form_submit_button("Save", type="primary", width="stretch")
        if save:
            if status in NEEDS_PLANNED and not planned:
                st.error(f"Please set a planned delivery date for '{STATUS[status]}' so Sales can see the schedule.")
                return
            patch, notes = {}, []
            if status != r["status"]:
                patch["status"] = status
                notes.append(("status", f"Status: {STATUS[r['status']]} → {STATUS[status]}"))
            if (assignee or None) != (r["assignee"] or None):
                patch["assignee"] = assignee or None
                notes.append(("field", f"RA owner: {r['assignee'] or 'Unassigned'} → {assignee or 'Unassigned'}"))
            if planned != r["planned_date"]:
                patch["planned_date"] = planned
                notes.append(("field", f"Planned delivery: {r['planned_date'] or 'TBD'} → {planned or 'TBD'}"))
            if folder.strip() and folder.strip() != r["folder_path"]:
                patch["folder_path"] = folder.strip()
                notes.append(("field", "Folder path changed"))
            if not notes:
                st.info("Nothing changed.")
                return
            update_request(r["id"], patch, notes, me()["name"], r["status"])
            st.session_state.flash = "Saved."
            st.rerun()


def sales_panel(r: dict):
    can_cancel = r["status"] in OPEN_STATUSES
    if not can_cancel:
        return
    with st.container(border=True):
        st.markdown("<div class='card-title sec'>Requester Actions</div>", unsafe_allow_html=True)
        if can_cancel:
            reason = st.text_input("Reason for cancellation")
            if st.button("Cancel request", width="stretch"):
                if not reason.strip():
                    st.warning("Please enter a reason.")
                else:
                    add_comment(r["id"], "Cancellation reason: " + reason.strip(), me()["name"])
                    update_request(r["id"], {"status": "cancelled"}, [("status", f"Status: {STATUS[r['status']]} → {STATUS['cancelled']}")], me()["name"], r["status"])
                    st.rerun()


# ═══════════════════════════════════════════════════════════════════════════
# Settings (RA only)
# ═══════════════════════════════════════════════════════════════════════════
def page_settings():
    hero("Settings", "RA only: manage users, selection lists, registrations and the server folder path.")
    s = get_settings()
    t1, t4, t2, t3 = st.tabs(["Users", "Registrations", "Lists", "Server Folder"])

    with t1:
        st.caption("행을 추가·수정한 뒤 저장하세요. Role: sales / ra / admin. 퇴사자는 Active 체크를 해제하세요.")
        df = list_users(active_only=False)
        edited = st.data_editor(
            df, num_rows="dynamic", hide_index=True, width="stretch", key="users_editor",
            column_config={
                "id": None,
                "name": st.column_config.TextColumn("Name", required=True),
                "team": st.column_config.TextColumn("Team"),
                "email": st.column_config.TextColumn("E-mail"),
                "role": st.column_config.SelectboxColumn("Role", options=["sales", "ra", "admin"], required=True, default="sales"),
                "active": st.column_config.CheckboxColumn("Active", default=True),
            },
        )
        if st.button("Save users", type="primary"):
            save_users(edited)
            st.success("Saved. (삭제한 행은 Inactive 로 바뀝니다)")
            st.rerun()

    with t4:
        st.caption("모델별 해외 등록 현황입니다. 대시보드 세계지도에 그대로 표시됩니다. 행을 추가·수정·삭제한 뒤 저장하세요.")
        regs = list_registrations().drop(columns=["id"])
        edited_regs = st.data_editor(
            regs, num_rows="dynamic", hide_index=True, width="stretch", key="regs_editor",
            column_config={
                "model": st.column_config.TextColumn("Model", required=True),
                "country_code": st.column_config.SelectboxColumn("Country (ISO)", options=sorted(COUNTRIES), required=True,
                                                                 help="ISO 2-letter code, e.g. BR = Brazil"),
                "authority": st.column_config.TextColumn("Authority"),
                "reg_no": st.column_config.TextColumn("Reg. No."),
                "status": st.column_config.SelectboxColumn("Status", options=REG_STATUSES, required=True, default="Registered"),
                "reg_date": st.column_config.DateColumn("Registered", format="YYYY-MM-DD"),
                "expiry_date": st.column_config.DateColumn("Expiry", format="YYYY-MM-DD"),
                "notes": st.column_config.TextColumn("Notes"),
            },
        )
        b1, b2, b3 = st.columns([1, 1, 2])
        if b1.button("Save registrations", type="primary"):
            n = replace_registrations(edited_regs)
            st.success(f"Saved {n} rows.")
            st.rerun()
        tmpl = (regs if not regs.empty else pd.DataFrame(columns=REG_COLS)).to_csv(index=False).encode("utf-8-sig")
        b2.download_button("Download CSV", tmpl, file_name="registrations.csv", mime="text/csv")
        with st.expander("Upload CSV / Excel (덮어쓰기)"):
            st.caption("열 이름: model, country_code(ISO 2자리, 예: BR), authority, reg_no, status(Registered / In Progress / Expired / Withdrawn), reg_date, expiry_date, notes. 올리면 기존 데이터를 모두 바꿉니다.")
            up = st.file_uploader("File", type=["csv", "xlsx"], label_visibility="collapsed")
            if up is not None and st.button("Replace with uploaded file"):
                df = pd.read_csv(up) if up.name.lower().endswith(".csv") else pd.read_excel(up)
                df.columns = [str(c).strip().lower() for c in df.columns]
                n = replace_registrations(df)
                st.success(f"Imported {n} rows.")
                st.rerun()
        if (regs["notes"].fillna("") == "SAMPLE").any() and b3.button("Remove sample data"):
            replace_registrations(regs[regs["notes"].fillna("") != "SAMPLE"])
            st.rerun()

    with t2:
        st.caption("한 줄에 하나씩 적으세요. 이미 등록된 요청의 값은 바뀌지 않습니다.")
        with st.form("lists"):
            documents = st.text_area("Requested documents", "\n".join(s["documents"]), height=300)
            purposes = st.text_area("Purposes", "\n".join(s["purposes"]), height=150)
            ask_legal = st.checkbox("Ask about Notarization / Apostille on the request form", value=bool(s.get("ask_legalization")),
                                    help="RA가 공증 업무를 맡을 때 켜세요. 끄면 구글 폼과 요청 상세에서 이 항목이 숨겨집니다.")
            legal = st.text_area("Notarization / Apostille options", "\n".join(s["legalization"]), height=130)
            fav = st.text_input("Frequently used countries (ISO 2-letter codes, comma separated)", ", ".join(s["favorite_countries"]))
            if st.form_submit_button("Save lists", type="primary"):
                lines = lambda x: [v.strip() for v in x.splitlines() if v.strip()]
                save_setting("documents", lines(documents))
                save_setting("purposes", lines(purposes))
                save_setting("legalization", lines(legal))
                save_setting("ask_legalization", ask_legal)
                save_setting("favorite_countries", [v.strip().upper() for v in fav.split(",") if v.strip()])
                st.success("Saved.")

    with t3:
        with st.form("folder"):
            root = st.text_input("Server root path", s["folder_root"], help=r"예: \\fileserver\RA\30_해외등록")
            subs = st.text_input("Sub-folders in each request folder (comma separated, last = final documents)", ", ".join(s["sub_folders"]))
            if st.form_submit_button("Save", type="primary"):
                save_setting("folder_root", root.strip())
                save_setting("sub_folders", [v.strip() for v in subs.split(",") if v.strip()])
                st.success("Saved. 새로 등록되는 요청부터 적용됩니다.")
        if USE_SHEETS:
            st.markdown("**Google Form e-mail notification**")
            with st.form("notify"):
                emails = st.text_input("RA e-mails for new-request alerts (comma separated)", ", ".join(s.get("ra_emails") or []),
                                       help="구글 폼이나 앱으로 새 요청이 들어오면 이 주소로 메일이 갑니다.")
                app_url = st.text_input("App URL (link in e-mails)", s.get("app_url") or "", placeholder="https://....streamlit.app")
                if st.form_submit_button("Save", type="primary"):
                    save_setting("ra_emails", [v.strip() for v in emails.split(",") if v.strip()])
                    save_setting("app_url", app_url.strip())
                    st.success("Saved.")
        st.markdown("**Folder naming rule**")
        st.code(
            "\\\\<server>\\RA\\30_해외등록\\\n"
            "├─ BR_Brazil\\\n"
            "│  ├─ 00_국가공통\\                 country requirements, past certificates, local templates\n"
            "│  └─ R27-0001_PRK-8000_270115\\\n"
            "│     ├─ 01_요청자료\\              templates / e-mails received by Sales\n"
            "│     ├─ 02_작업본\\                RA drafts\n"
            "│     └─ 03_전달본\\                final PDFs\n",
            language=None,
        )


# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════
PAGES = ["Dashboard", "New Request", "Request List", "Request Detail"]
NAV_PAGES = ["Dashboard", "Request List"]
LIST_VIEWS = ["Open", "New", "Overdue", "Due within 7 days", "Closed this month", "Closed", "All"] + [f"Status: {v}" for v in STATUS.values()]


@st.dialog("RA only")
def ra_only_dialog():
    st.markdown("🔒 **Settings is available to RA only.**")
    st.caption("설정 화면은 RA 계정에서만 열 수 있습니다. 변경이 필요하면 RA에 요청해 주세요.")
    if st.button("OK", type="primary"):
        st.rerun()


def main():
    inject_css()
    if not me():
        login_view()
        return

    pages = PAGES + (["Settings"] if is_ra() else [])
    nav_pages = NAV_PAGES + ["Settings"]
    if "_goto" in st.session_state:
        st.session_state.page = st.session_state.pop("_goto")
    if "_list_view" in st.session_state:
        st.session_state.list_view = st.session_state.pop("_list_view")
    if st.session_state.get("page") not in pages:
        st.session_state.page = "Request Detail" if st.query_params.get("req") else "Dashboard"

    with st.sidebar:
        with st.container(key="logo_home"):
            if logo_b64():
                st.markdown(f"<div class='logo-card'><img src='data:image/png;base64,{logo_b64()}'></div>", unsafe_allow_html=True)
            if st.button("Dashboard", key="logo_btn"):
                goto("Dashboard"); st.rerun()
        st.markdown("<div class='platform-name'>DOCUMENT REQUEST PLATFORM</div>", unsafe_allow_html=True)
        active = NAV_PARENT.get(st.session_state.page, st.session_state.page)
        with st.container(key="navmenu"):
            for p in nav_pages:
                if st.button(p, key=f"{'navon' if p == active else 'nav'}_{p.replace(' ', '_')}", width="stretch"):
                    if p == "Settings" and not is_ra():
                        ra_only_dialog()
                    else:
                        st.session_state.pop("list_card", None)
                        goto(p); st.rerun()
        st.write("")
        if IS_DEMO_DB:
            st.warning("Pilot mode: 앱이 재시작되면 데이터가 초기화될 수 있습니다. 운영 전 README의 DB 연결을 해 주세요.", icon="⚠️")
        if st.button("Sign out", width="stretch"):
            st.session_state.clear()
            st.query_params.clear()
            st.rerun()

    page = st.session_state.page
    if page != "Request Detail" and "req" in st.query_params:
        del st.query_params["req"]
    if page != "New Request":
        new_request_button("＋", "fab_new")
    {"Dashboard": page_dashboard, "New Request": page_new, "Request List": page_list,
     "Request Detail": page_detail, "Settings": page_settings}[page]()


try:
    main()
except SheetsError as e:
    st.error(f"구글 시트 연결 오류: {e}")
    st.caption("잠시 후 새로고침해 보세요. 계속되면 Streamlit Secrets 의 GAS_URL / GAS_TOKEN 과 Apps Script 배포 상태를 확인하세요.")
except requests.RequestException as e:
    st.error(f"구글 시트에 연결하지 못했습니다: {e}")
