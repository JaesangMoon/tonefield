# Tonefield · 홍대 옷가게 찾기

손님이 자신의 색과 취향에 맞는 실제 상품을 찾고 오프라인 매장 방문으로 이어지게 하는 서비스입니다. 점주는 상품·사진·재고를 등록하고, 관리자는 매장 정보를 검토해 공개 여부를 관리합니다.

## 구현 상태

- FastAPI 서버와 프런트엔드가 로컬에서 실행됩니다. 공개 서버 배포와 실제 매장 입점은 별도로 진행해야 합니다.
- 초기 카탈로그는 비어 있습니다. 기본 관리자, 상품, 가짜 사진과 예시 계정은 생성하지 않습니다.
- 역할별 API 권한, 매장 승인, 실제 이미지 업로드, 상품 관리, 찜, 지도·전화 연결과 집계 CSV 내보내기를 구현했습니다.
- 회원가입 이메일 소유 확인, 비밀번호 재설정, 탈퇴, 운영 정책 반영은 공개 출시 전 남은 작업입니다.
- 결제·주문은 이번 매장 방문 연결 범위에 포함하지 않습니다.

## 1. 가장 먼저 입력할 설정

| 입력할 값 | 입력 위치 | 예시 / 설명 |
| --- | --- | --- |
| 로컬 환경변수 | 루트 `.env.example`을 `.env`로 복사 | 기본값으로 로컬 실행 가능 |
| 실제 프런트 주소 | 백엔드 호스팅의 환경변수 `APP_ORIGIN` | `https://YOUR-SITE.netlify.app` |
| 운영 모드 | 백엔드 환경변수 `APP_ENV` | `production` |
| 데이터 디렉터리 | 백엔드 환경변수 `DATA_DIR` | 영구 디스크가 마운트된 `/data` |
| 실제 백엔드 주소 | Netlify 프로젝트의 환경변수 `BACKEND_URL` | `https://YOUR-FASTAPI-HOST.example.com` |
| 관리자 이메일 | `python app.py create-admin 본인입력이메일` | 실제 사용할 이메일 입력 |
| 관리자 비밀번호 | 위 명령 실행 뒤 비밀번호 입력 프롬프트 | 10자 이상. 화면에 표시하지 않음 |
| 학과·학번·이름·제출 URL | 별도 제공한 `제출답안.txt`의 `[직접 입력]` | 수정 후 제출 폼에 복사 |

이 구현은 OpenAI, Google Maps, Google Sheets API 키를 요구하지 않습니다. 지도 연결은 네이버 지도 검색 링크입니다. 통계는 관리자 CSV를 Google Sheets에 가져오는 방식입니다.

로그인 세션 토큰은 서버가 자동 생성합니다. 소스코드에 직접 넣는 토큰은 없습니다. `.env`, 관리자 비밀번호, 실제 DB, 실제 사진은 공개 GitHub에 커밋하지 않습니다. `.gitignore`에 로컬 데이터와 환경파일 제외 규칙을 넣었습니다.

## 2. 로컬 설치와 실행

Python 3.12 이상이 필요합니다. 이 README와 `app.py`가 있는 폴더에서 실행합니다.

Windows PowerShell

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python app.py create-admin admin@your-domain.com
.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

`admin@your-domain.com`은 직접 정한 관리자 이메일로 바꿉니다. 기존 계정 이메일을 재사용하면 생성이 실패하므로 다른 이메일을 지정합니다. 관리자 비밀번호는 명령 실행 후 프롬프트에서 입력합니다.

macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python app.py create-admin admin@your-domain.com
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

브라우저에서 **http://localhost:8000**을 엽니다. `127.0.0.1` 주소로 브라우저를 열 경우 Origin이 달라 쓰기 요청이 거부되므로 `.env`의 `APP_ORIGIN`과 브라우저 주소를 일치시킵니다. 개발 API 문서는 **http://localhost:8000/docs**입니다.

## 3. 평가자가 실행할 핵심 시나리오

1. 첫 화면에서 등록된 상품이 0개임을 확인합니다.
2. 회원가입에서 점주를 선택하고 매장 이름·주소·전화·영업시간을 등록합니다.
3. 사용 권한이 있는 실제 상품 사진과 가격·색상·사이즈·재고를 입력합니다.
4. 로그아웃 후 공개 목록에 승인 전 상품이 나타나지 않음을 확인합니다.
5. 명령으로 만든 관리자 계정에 로그인하고 매장 관리에서 검토 사유와 함께 승인합니다.
6. 손님 계정을 가입하고 홈에서 상품을 검색합니다. 색상·스타일·분위기·질감 등의 조건을 복수 선택합니다.
7. 상품을 찜하고 상품 상세에서 지도 또는 매장 전화 링크를 누릅니다.
8. 점주가 상품 재고를 0으로 바꾸면 공개 목록에서 빠지는지 확인합니다.
9. 관리자가 매장을 공개 중단하면 해당 매장의 상품 전체가 공개 목록에서 빠집니다.
10. 관리자 화면에서 날짜 범위를 지정하고 집계 CSV를 다운로드합니다.

점주 한 계정은 한 매장을 관리합니다. 상품은 대표 사진 한 장과 전체 수량을 가집니다. 사이즈별 수량과 정확한 지도 좌표는 현재 관리하지 않습니다. 매장 정보 변경은 재승인 대상입니다.

## 4. 소프트웨어 구성

```text
손님 / 점주 / 관리자 브라우저
  └─ Netlify HTML·CSS·JavaScript
       ├─ /api/*   → Netlify proxy → FastAPI → SQLite
       └─ /media/* → Netlify proxy → FastAPI → 영구 이미지 폴더

FastAPI에서 검증하는 항목
  세션 인증 → 역할 → 매장 소유권 → 입력값 → 승인·재고·공개 상태
```

테이블은 `users`, `sessions`, `stores`, `images`, `products`, `favorites`, `audit`, `measurements`, `attempts`입니다. 외래키와 트랜잭션을 사용하며, SQL 값은 파라미터로 전달합니다. 비밀번호는 scrypt 해시로, 세션은 토큰 해시와 만료 시각으로 저장합니다. 운영 쿠키는 Secure·HttpOnly·SameSite=Lax를 설정합니다.

퍼스널컬러 추천은 사용자가 고른 4계절 팔레트와 상품 HEX 색의 RGB 거리로 정렬합니다. 피부 진단이나 학습 기반 AI 모델을 구현한 것으로 설명하지 않습니다. 사진 조명과 점주의 색상 입력에 영향을 받는 초기 알고리즘입니다.

## 5. Netlify 프런트 + 별도 FastAPI 배포

### 백엔드

Python 또는 Docker 서비스를 지원하고 영구 디스크를 제공하는 호스팅에 이 폴더를 배포합니다. Dockerfile은 Python 3.12, 포트 8000, 비루트 사용자로 구성되어 있습니다.

빌드 명령

```bash
pip install -r requirements.txt
```

시작 명령 예시

```bash
uvicorn app:app --host 0.0.0.0 --port 8000 --no-proxy-headers
```

호스팅이 지정한 포트를 요구하면 `8000`을 그 포트로 바꿉니다. 환경변수는 아래와 같이 설정합니다.

```text
APP_ENV=production
APP_ORIGIN=https://YOUR-SITE.netlify.app
DATA_DIR=/data
```

`/data`에는 영구 디스크를 마운트하고 서버 실행 사용자에게 쓰기 권한을 부여합니다. 임시 파일시스템을 사용하는 배포는 재시작 후 DB와 사진이 사라질 수 있습니다. DB와 이미지 폴더를 함께 백업하고 복원을 시험합니다. 현재는 단일 서버 구성이며 다중 인스턴스 공유 SQLite 배포는 지원하지 않습니다.

호스팅 터미널에서 `python app.py create-admin 직접입력이메일`을 실행해 운영 관리자를 만듭니다. 개발 환경에서 만든 DB를 공개 저장소로 옮겨 관리자 계정을 전달하지 않습니다.

### Netlify

1. 프로젝트 폴더 내용을 GitHub 저장소 루트에 올립니다. `README.md`, `netlify.toml`, `requirements.txt`, `app.py`, `web/`, `scripts/`가 저장소 루트에서 보이게 합니다.
2. 기존 Netlify 프로젝트를 이 저장소에 연결합니다. 저장소 하위 폴더에 넣었다면 Base directory를 그 폴더로 지정합니다.
3. Netlify 환경변수에 `BACKEND_URL=https://실제백엔드주소`를 추가합니다. 경로·쿼리·끝의 `/`는 생략합니다.
4. `netlify.toml`이 빌드 명령 `python scripts/build_frontend.py`와 게시 폴더 `dist`를 설정합니다.
5. 배포 후 최종 Netlify 주소를 백엔드의 `APP_ORIGIN`에 정확히 입력하고 백엔드를 재시작합니다.
6. Netlify 주소에서 회원가입·로그인·사진 업로드·승인·지도 연결을 확인합니다.

브라우저는 `/api`와 `/media`를 같은 Netlify 주소로 요청하고 Netlify가 백엔드로 전달합니다. 공개 프런트 파일에는 백엔드 비밀키를 넣지 않습니다. 이 구조는 교차 사이트 쿠키 의존성을 줄입니다. API 응답은 `Cache-Control: no-store`로 설정합니다.

Netlify 미리보기 주소와 운영 주소는 서로 다른 Origin입니다. 현재 설정은 지정한 운영 프런트 주소 하나만 쓰기 요청을 허용합니다. 관리되지 않는 모든 Origin을 허용하도록 바꾸지 않습니다.

Netlify 공식 프록시 설명 https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/

## 6. 런칭 지표와 공개 Google Sheets

관리자 화면의 집계 CSV에는 분석 기간, 분석 대상, 고유 손님 계정 수 `visitors`, 지도·전화 링크 클릭 계정 수 `successes`만 포함됩니다. 이메일·IP·원시 세션 토큰은 내보내지 않습니다.

분모는 지정 기간 중 공개 상품이 있는 카탈로그를 열람한 로그인 손님 계정입니다. 분자는 그 계정 중 첫 노출 이후 같은 기간에 공개 상품의 지도 또는 전화 링크를 클릭한 계정입니다. 점주·관리자는 집계에서 제외하며, 같은 계정의 반복 클릭은 성공 1건으로 셉니다. 비회원 유입, 직접 상품 링크만 본 사용자, 실제 매장 방문·구매는 이 지표의 측정 대상이 아닙니다.

관리자는 날짜를 한국시간으로 입력합니다. CSV의 시작 시각은 포함, 종료 시각은 제외이며, 선택한 종료일 다음 날 0시가 종료 시각입니다. CSV 시각은 UTC Unix 초로 저장됩니다. 네트워크 실패로 누락될 수 있으며, 이메일 소유 확인이 없으므로 복수 계정까지 제거하지는 못합니다.

공개 검정 자료 준비

1. 연구 시작 전에 대상, 기간, 목표 비율, 표본 수와 분석 규칙을 고정합니다.
2. 관리자 화면에서 해당 기간의 집계 CSV를 내려받습니다.
3. Google Sheets에 CSV를 가져옵니다. 같은 파일 또는 별도 탭에 가설·기간·분모·분자·제외 규칙·검정 결과를 작성합니다.
4. 공개 공유 범위에는 이 집계와 방법론만 담습니다. 기존 시트에 이메일·IP가 있으면 공개용 사본을 만들고 그 사본의 URL을 제출합니다.
5. 제출 폼의 DB URL에는 실제로 평가자가 읽을 수 있는 공개용 Google Sheets 주소를 입력합니다.

서비스 운영 DB는 SQLite입니다. Google Sheets는 평가용 집계 공유에 사용합니다. Google Sheets 자동 동기화는 구현하지 않았으므로 API 키가 필요하지 않습니다.

Exact Binomial 검정 재현 예시

```bash
python scripts/analyze_metrics.py --csv tonefield-metrics.csv --baseline 0.10
```

위 `0.10`은 예시이며 연구 전에 정한 기준으로 바꿉니다. H0는 p≤기준, H1은 p>기준입니다. 단측 exact p-value와 양측 Wilson 95% 구간을 출력합니다. 표본 0은 오류로 처리합니다. 동일 계정이 중복될 수 있으므로 서로 겹치는 기간의 집계를 합산하지 않습니다. 사용자를 독립 표본으로 보는 가정, 가입자에 한정된 선택 편향, 로그 누락을 해석에 반영합니다.

검정 정의 참고 https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html

과거 두 Excel 파일은 공개 저장소에 포함하지 않습니다. 원본을 별도로 가진 평가자는 아래 명령으로 과거 기록의 조건부 정제 집계를 재현할 수 있습니다. 제외 규칙은 관측된 비정상 묶음을 대상으로 하며 남은 기록의 진위를 보장하지 않습니다.

```powershell
.venv\Scripts\python -m pip install openpyxl
.venv\Scripts\python scripts/analyze_legacy.py "MVT-DB.xlsx" "MVT-DB (1).xlsx" --host voluble-wisp-304d71.netlify.app
.venv\Scripts\python scripts/analyze_metrics.py --visitors 235 --successes 17 --baseline 0.10
```

과거 원본은 `MVT-DB.xlsx`와 `MVT-DB (1).xlsx`의 `visitors`, `events` 시트입니다. 개인정보가 포함된 원본 전체를 공개하지 않고 결과 집계와 방법론만 공개합니다.

## 7. 검증 실행

```powershell
.venv\Scripts\python -m pip install httpx==0.29.0
.venv\Scripts\python -m unittest test_app -v
```

임시 DB와 테스트용 이미지 바이트를 사용합니다. 테스트 데이터는 운영 카탈로그에 넣지 않습니다. 역할 권한·소유권·승인·재고·찜·로그아웃·인증 시도 제한·집계 접근 제어와 집계 중복 처리를 확인합니다.

프런트 빌드 확인

```powershell
$env:BACKEND_URL="https://실제백엔드주소"
python scripts/build_frontend.py
```

## 8. 배포 전 확인

- 실제 Netlify와 백엔드 주소, HTTPS 쿠키, 사진 업로드와 로그아웃, 휴대폰 동작 확인.
- 영구 디스크 재시작 후 데이터 보존과 백업 복구 확인.
- 공개 출시를 위한 이메일 검증·비밀번호 재설정·탈퇴·처리 고지·보유기간과 삭제 절차 반영.
- 실제 매장 확인과 사진 사용 권한, 신고 처리 절차 확정.
- 프록시 요청 크기 9MB 제한과 업로드·인증 속도 제한 설정. 현재 직접 peer 기준 로그인 제한은 Netlify 프록시 IP로 묶일 수 있으므로 운영 경로에 맞춰 검증.
- 트래픽 증가 시 서버 검색·페이지네이션, PostgreSQL·객체 스토리지, 스키마 마이그레이션 도입.

수업 데모용 평가 계정이 필요하면 전용 환경에서 직접 생성하고 제출 폼의 비공개 Credential 칸에 전달합니다. 공개 README에는 계정 비밀번호를 작성하지 않습니다.
