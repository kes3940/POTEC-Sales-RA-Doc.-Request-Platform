# Google Form + Google Sheets 연결 가이드

영업은 **Google Form**으로 바로 요청하고(로딩 없음), 모든 데이터는 **Google Sheets**에 쌓입니다.
Streamlit 앱은 이 시트를 읽고 써서 RA의 상태 관리·대시보드·세계지도로 씁니다.
앱이 잠들었다 깨어나도 데이터는 시트에 남습니다.

```
영업 ──(Google Form)──┐
                      ├─► Google Sheets (Requests / History / Registrations / Users / Settings)
RA·영업 ──(Streamlit 앱)┘        │
                                 └─► 새 요청 메일 알림 (RA, 요청자)
```

## 1. 시트와 스크립트 만들기 (10분)

1. 회사에서 쓰는 Google 계정으로 [sheets.new](https://sheets.new) 를 열어 새 스프레드시트를 만듭니다.
   이름 예: `POTEC Doc Request DB`
2. 메뉴 **확장 프로그램 → Apps Script** 를 누릅니다.
3. 왼쪽 `Code.gs` 의 내용을 모두 지우고, 이 폴더의 [`Code.gs`](Code.gs) 내용을 통째로 붙여 넣고 저장(💾)합니다.
4. 위쪽 함수 선택 칸에서 **`setup`** 을 고르고 **▶ 실행** 을 누릅니다.
   - "승인 필요" 창이 뜨면 본인 계정을 고르고 → *고급* → *(안전하지 않음) 이동* → *허용*.
     (본인이 만든 스크립트라 Google이 경고만 띄우는 것입니다.)
5. 아래 **실행 로그**에 나온 두 가지를 메모해 둡니다.
   - `Google Form (영업용 링크)` → 영업팀에 공유할 링크
   - `API_TOKEN` → 3단계에서 사용
   (나중에 다시 보려면 `showInfo` 함수를 실행하세요.)

스프레드시트에 `Requests`, `History`, `Registrations`, `Users`, `Settings` 시트와
폼 원본 응답 시트(`설문지 응답 시트1`)가 생깁니다.

## 2. 웹 앱으로 배포 (앱이 시트에 접근하는 문)

1. Apps Script 오른쪽 위 **배포 → 새 배포**.
2. 톱니바퀴 ⚙ → **웹 앱** 선택.
3. 설정
   - 설명: `api`
   - 다음 사용자 인증 정보로 실행: **나**
   - 액세스 권한이 있는 사용자: **모든 사용자**
     (토큰이 없으면 아무것도 읽을 수 없게 되어 있습니다.)
4. **배포** → 나오는 **웹 앱 URL** (`https://script.google.com/macros/s/..../exec`) 을 복사합니다.

> 코드를 고친 뒤에는 **배포 → 배포 관리 → ✏ 편집 → 버전: 새 버전 → 배포** 를 해야 반영됩니다. URL은 그대로입니다.

## 3. Streamlit 앱에 연결

1. [share.streamlit.io](https://share.streamlit.io) → 앱 오른쪽 ⋮ → **Settings → Secrets**.
2. 아래처럼 붙여 넣고 저장합니다 (기존 비밀번호 줄은 그대로 두세요).

```toml
GAS_URL = "https://script.google.com/macros/s/..../exec"
GAS_TOKEN = "1단계에서 메모한 API_TOKEN"
SALES_PASSWORD = "영업팀 비밀번호"
RA_PASSWORD = "RA 비밀번호"
```

3. 앱이 자동으로 다시 시작되면 왼쪽 메뉴의 "Pilot mode" 경고가 사라지고
   **⚡ Quick request (Google Form)** 버튼이 보입니다. 연결 완료입니다.
4. 앱 **Settings → Server Folder** 탭 아래에서
   - **RA e-mails**: 새 요청 알림을 받을 주소
   - **App URL**: 이 앱 주소 (메일 속 "Open in app" 링크용)
   를 입력하고 저장합니다.

## 4. 영업팀 안내

- 요청은 **Google Form 링크**로 (브라우저 즐겨찾기 권장). 제출하면 요청번호와 서버 폴더 경로가 메일로 옵니다.
  - 요청자 메일을 받으려면 폼의 이메일 칸을 채워야 합니다.
- 진행 상황 확인은 Streamlit 앱 링크로.

## 자주 묻는 것

| 질문 | 답 |
|---|---|
| 폼 선택지(목적, 문서 종류)를 바꾸려면? | 앱 Settings → Lists 에서 저장하면 폼에도 자동 반영됩니다. |
| 폼 질문 문구를 바꿔도 되나요? | 질문 **제목**은 바꾸지 마세요(스크립트가 제목으로 답을 찾습니다). 설명 문구는 바꿔도 됩니다. |
| 시트를 직접 고쳐도 되나요? | 됩니다. 단 첫 행(머리글)과 열 순서는 바꾸지 마세요. |
| 메일 발송 한도는? | 일반 Gmail 계정 하루 100통, Google Workspace 1,500통. |
| 기존 시범 데이터(SQLite)는? | 옮겨지지 않습니다. 시범 데이터였으므로 새로 시작합니다. |
