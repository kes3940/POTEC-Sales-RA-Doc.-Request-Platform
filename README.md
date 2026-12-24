# 📑 POTEC Sales → RA Document Request Platform

영업이 RA에 해외 등록 서류를 요청하고, 진행 상황·전달 예정일·완료 문서 폴더를 한 화면에서 확인하는 Streamlit 앱입니다.
Streamlit Community Cloud에 배포하면 **링크 하나로 접속**할 수 있습니다.

## 주요 기능

| 기능 | 내용 |
| --- | --- |
| Document Request Form (영업) | 국가, 딜러, 모델(직접 입력), 목적, 요청 문서(Letter / Declaration 선택 시 내용 입력란), Hard/Soft Copy, 우선순위(High/Medium/Low), 공증/아포스티유 |
| 요청번호 | `R27-0001` 형식 자동 부여 |
| 진행 관리 (RA) | 담당자, 상태, 전달 예정일. 검토중·작성중·외부대기로 바꿀 때 예정일 필수 |
| 이력·댓글 | 모든 변경이 누가 언제 했는지 남음. 요청별 댓글로 질문/답변 |
| 서버 폴더 | `\\서버\RA\30_해외등록\BR_Brazil\R27-0001_PRK-8000_270115` 경로 자동 생성 + 복사 버튼 |
| 대시보드 | New / Open / Overdue / Completed This Month (누르면 목록 필터), 모델별 등록 국가 세계지도 |
| Google Form | 앱을 열지 않고 요청 (시트 모드). 요청번호·폴더 경로 자동 생성, RA·요청자 메일 알림 |
| 목록 | 필터·검색, CSV(엑셀) 내보내기, 요청별 공유 링크 (`?req=R27-0001`) |
| 설정 (RA) | 사용자, 문서 종류·목적 목록, 서버 경로를 코드 수정 없이 화면에서 변경 |
| 로고·글꼴 | `assets/potec_logo.png` (회사 로고), 전체 글꼴 Verdana |

Status: Submitted → Under Review → (Info Needed) → In Progress → (Waiting (External)) → Delivered → Closed, + On Hold / Cancelled

## 1단계: Streamlit Cloud에 배포 (바로 시범 사용)

1. <https://share.streamlit.io> 에 GitHub 계정으로 로그인
2. **Create app → Deploy from GitHub** (비공개 저장소 접근 권한을 묻으면 허용)
   - Repository: `kes3940/POTEC-Sales-RA-Doc.-Request-Platform`, Branch: `main`, Main file path: `app.py`
   - App URL 에 원하는 주소 입력 (예: `potec-reg-request`)
3. **Deploy** → 몇 분 뒤 `https://<주소>.streamlit.app` 링크가 생깁니다.

> 비공개 저장소에서 배포한 앱은 처음에 초대한 사람만 열 수 있습니다. 영업팀이 링크로 바로 열게 하려면 앱 **Settings → Sharing** 에서 공개로 바꾸거나, 영업팀 메일을 viewer 로 초대하세요. 공개로 해도 앱 안은 팀 비밀번호로 보호됩니다.

이 상태는 **시범 모드**입니다. 비밀번호는 Sales `sales`, RA `ra` 이고, 데이터는 앱이 재시작되면(코드 수정, 장기간 미사용 후 재가동 등) 사라질 수 있습니다.

## 2단계(권장): Google Form + Google Sheets 연결

영업은 구글 폼으로 바로 요청하고(앱 로딩 대기 없음), 데이터는 구글 시트에 영구 보관됩니다.
설정 방법: **[google-apps-script/README.md](google-apps-script/README.md)**.
`GAS_URL`, `GAS_TOKEN` 을 Secrets 에 넣으면 앱이 자동으로 시트 모드로 바뀝니다 (아래 Supabase 연결은 필요 없음).

### 앱 잠들지 않게 하기

Streamlit Community Cloud 는 방문자가 없으면 앱을 재웁니다. `.github/workflows/keep-awake.yml` 이
평일 08·12·16·20시(KST)에 앱을 자동으로 열어 깨워 둡니다. 앱 주소가 바뀌면 GitHub 저장소
**Settings → Secrets and variables → Actions → Variables** 에 `APP_URL` 을 추가하세요.
(GitHub 는 저장소에 60일간 변경이 없으면 예약 작업을 멈춥니다. 그때는 Actions 탭에서 다시 켜면 됩니다.)

## (대안) 비밀번호와 Supabase DB 연결

1. <https://supabase.com> 가입 → **New project** (Region: Northeast Asia (Seoul)), DB 비밀번호 기록
2. 프로젝트 상단 **Connect** → **Session pooler** 의 URI 복사, `[YOUR-PASSWORD]` 를 DB 비밀번호로 교체
3. Streamlit Cloud → 내 앱 → **⋮ → Settings → Secrets** 에 붙여넣고 Save
   ```toml
   SALES_PASSWORD = "영업팀-비밀번호"
   RA_PASSWORD = "RA팀-비밀번호"
   DATABASE_URL = "postgresql://postgres.xxxx:DB비밀번호@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres"
   ```
4. 앱이 자동 재시작되며 Supabase에 테이블을 만듭니다. 이후 데이터는 영구 보관됩니다.

> 비밀번호·DB 주소는 **Secrets 에만** 넣고 GitHub 코드에는 절대 넣지 마세요.

## 3단계: 사용자와 목록 정리

RA 계정으로 로그인 → **설정**
- **사용자**: 영업·RA 이름, 팀, 역할(sales/ra/admin) 추가. 퇴사자는 '사용' 체크 해제
- **목록 값**: 모델, 요청 문서 종류, 목적, 공증 선택지, 자주 쓰는 국가
- **서버 폴더**: 회사 서버 최상위 경로 (예: `\\fileserver\RA\30_해외등록`)

## 서버 폴더 규칙

```
\\<서버>\RA\30_해외등록\
├─ BR_Brazil\
│  ├─ 00_국가공통\                  국가 요건, 기존 등록증, 현지 양식 (재사용)
│  └─ R27-0001_PRK-8000_270115\
│     ├─ 01_요청자료\               영업이 받은 현지 양식, 메일 원문
│     ├─ 02_작업본\                 RA 초안
│     └─ 03_전달본\                 최종 PDF (영업은 여기만 보면 됨)
```

- 국가 폴더 `ISO코드_영문국가명`, 요청 폴더 `요청번호_모델_요청일(YYMMDD)` (모델 2개는 `+`, 3개 이상은 `MULTI`)
- 웹 앱은 보안상 회사 서버 폴더를 직접 열 수 없으므로, 경로 옆 복사 아이콘 → 파일 탐색기 주소창에 붙여넣기
- 만든 뒤 폴더 이름을 바꾸지 않기 (앱의 경로와 어긋남)

## 로컬 실행 (선택)

```bash
pip install -r requirements.txt
streamlit run app.py
```
