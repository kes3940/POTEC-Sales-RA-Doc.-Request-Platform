# Cloudflare Pages 버전

Streamlit 앱과 같은 기능을 **Cloudflare Pages(무료)** 에서 돌리는 버전입니다.
앱이 잠들지 않아서 링크를 누르면 바로 열립니다. 데이터는 지금처럼 **구글 시트**(Apps Script)를 그대로 씁니다.

```
브라우저 ──► Cloudflare Pages (화면: public/)
                 └─► Pages Function (/api: 로그인·권한·토큰 보관) ──► Google Apps Script ──► Google Sheets
영업 ──(Google Form)───────────────────────────────────────────────► 같은 시트
```

| 폴더 | 내용 |
|---|---|
| `public/` | 화면 (index.html, app.js, style.css, map.html, 로고, 지도 라이브러리) |
| `functions/api/[[path]].js` | 서버 기능: 팀 비밀번호 로그인, 구글 시트 읽기/쓰기, 영업 계정 권한 제한 |
| `build_static.py` | Streamlit 쪽 국가 목록·지도 파일을 `public/` 으로 복사 (지도 디자인을 바꿨을 때만 실행) |

## 설정 (약 10분, 한 번만)

1. <https://dash.cloudflare.com/sign-up> 에서 무료 계정을 만듭니다.
2. 왼쪽 메뉴 **Workers & Pages → Create → Pages 탭 → Connect to Git**.
   - GitHub 연결을 허용하고 저장소 `POTEC-Sales-RA-Doc.-Request-Platform` 선택 → **Begin setup**
3. 빌드 설정
   - Project name: 원하는 주소 (예: `potec-doc-request` → `https://potec-doc-request.pages.dev`)
   - Production branch: `main`
   - Framework preset: **None**
   - Build command: *(비워 둠)*
   - Build output directory: `public`
   - **Root directory (advanced)**: `cloudflare`
4. 같은 화면의 **Environment variables (advanced)** 에 아래 4개를 추가합니다 (Type: *Secret* 권장).

   | Variable | 값 |
   |---|---|
   | `GAS_URL` | Streamlit Secrets 에 넣은 것과 같은 Apps Script 웹 앱 URL |
   | `GAS_TOKEN` | Streamlit Secrets 의 GAS_TOKEN 과 같은 값 |
   | `SALES_PASSWORD` | 영업팀 비밀번호 |
   | `RA_PASSWORD` | RA 비밀번호 |

   (선택) `SESSION_SECRET`: 아무 긴 문자열. 바꾸면 모든 사람이 다시 로그인해야 합니다.
5. **Save and Deploy** → 1~2분 뒤 `https://<프로젝트명>.pages.dev` 가 열립니다.
6. 앱에 RA로 로그인 → **Settings → Server Folder & E-mail** 의 *App URL* 을 새 주소로 바꿔 저장합니다
   (알림 메일의 "Open in app" 링크).

> 환경 변수를 나중에 추가·변경했다면 **Deployments → 최신 배포 ⋯ → Retry deployment** 를 한 번 눌러야 적용됩니다.
> Apps Script 는 바꿀 필요가 없습니다. Streamlit 앱과 Cloudflare 앱은 같은 시트를 함께 써서 동시에 비교해 볼 수 있습니다.

## 무료 한도 (2026년 기준)

- 페이지 방문: 무제한
- Pages Function 호출: 하루 100,000건 (팀 사용량의 1% 미만)
- 배포(빌드): 월 500회

## 화면 주소

| 화면 | 주소 |
|---|---|
| 대시보드 | `/#/dashboard` |
| 요청 목록 (필터) | `/#/list?view=Overdue` |
| 요청 상세 (공유용) | `/#/req/R26-0001` |
| 설정 (RA) | `/#/settings/users` |
