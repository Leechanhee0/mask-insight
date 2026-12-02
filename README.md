# 마스크팩 · ODM 인사이트 (제닉 영업팀)

화장품 ODM 업계 뉴스와 마스크팩 이슈를 매일 2회(07:30, 17:30) 자동 수집해서 팀이 보는 웹페이지로 보여 줍니다.

## 파일 구성
| 파일 | 역할 |
|---|---|
| `index.html` | 팀이 보는 화면 (뉴스 / 랭킹 탭, 검색, 기간 필터) |
| `config.json` | **수집 키워드** (여기만 고치면 됩니다) |
| `data/news.json` | 수집된 기사 (자동 갱신) |
| `data/rankings.csv` | 주간 랭킹 입력용 (직접 입력, 선택) |
| `scripts/update_news.py` | 기사 수집 프로그램 |
| `.github/workflows/update.yml` | "매일 자동 실행" 설정 |

## 처음 한 번만 하는 설정 (약 15분, 무료)
1. **GitHub 가입** : https://github.com 에서 무료 계정을 만듭니다.
2. **저장소 만들기** : 오른쪽 위 `+` → `New repository` → 이름 예) `mask-insight` → **Public** 선택 → `Create repository`.
   - Public이면 주소를 아는 누구나 볼 수 있습니다. 이 사이트에는 회사 내부 자료가 없고 공개 기사 링크만 있습니다. 내부 정보는 절대 올리지 마세요.
3. **파일 올리기** : 저장소 화면에서 `uploading an existing file` 클릭 → 이 폴더의 **모든 파일과 폴더(.github 포함)** 를 끌어다 놓기 → `Commit changes`.
   - `.github` 폴더는 숨김 폴더라 안 보일 수 있습니다. 보이지 않으면 압축 파일을 풀어서 폴더째 올리거나, GitHub에서 `Add file → Create new file` 로 `.github/workflows/update.yml` 을 만들어 내용을 붙여 넣으세요.
4. **웹사이트로 공개** : 저장소 `Settings` → `Pages` → Source: `Deploy from a branch` → Branch: `main` / `(root)` → `Save`. 1~2분 뒤 `https://내아이디.github.io/mask-insight/` 주소가 생깁니다. **이 주소를 팀에 공유**하면 됩니다.
5. **자동 실행 권한** : `Settings` → `Actions` → `General` → 맨 아래 `Workflow permissions` → **Read and write permissions** 선택 → `Save`.
6. **첫 실행** : 상단 `Actions` 탭 → `뉴스 자동 갱신` → `Run workflow` 버튼. 1~2분 뒤 사이트를 새로고침하면 실제 최신 기사로 바뀌고 "예시" 표시가 사라집니다.

이후에는 아무것도 하지 않아도 매일 07:30, 17:30(한국시간)에 자동으로 갱신됩니다.

## 일상적으로 하는 일
- **키워드 바꾸기** : 저장소의 `config.json` 클릭 → 연필(편집) 아이콘 → `queries` 안의 키워드를 추가/삭제 → `Commit changes`. 다음 갱신부터 반영됩니다. (고객사 이름을 넣으면 해당 고객사 기사가 모입니다)
- **지금 바로 갱신** : `Actions` → `뉴스 자동 갱신` → `Run workflow`.
- **랭킹 입력(선택)** : 올리브영·아마존 등은 자동 수집을 막는 경우가 많아 랭킹은 수동 입력 방식입니다. 엑셀에 `source, rank, brand, name, note, url` 열로 정리해 **CSV(UTF-8)** 로 저장 → 저장소의 `data/rankings.csv` 를 덮어쓰기 업로드 → 다음 갱신 때(또는 Run workflow) `랭킹` 탭에 표시됩니다.
- **AI 핵심 요약 켜기(선택)** : Anthropic API 키를 발급받아 `Settings → Secrets and variables → Actions → New repository secret` 에 이름 `ANTHROPIC_API_KEY` 로 저장하면, 화면 상단 "오늘의 핵심"이 AI 요약으로 바뀝니다. 키가 없으면 최신 기사 3건을 보여 줍니다. (API 사용료가 소액 발생합니다.)

## 자주 묻는 질문
- **기사가 안 올라와요** : `Actions` 탭에서 실행 기록을 눌러 빨간 X가 있는지 확인하세요. 5번(Workflow permissions) 설정이 빠진 경우가 가장 많습니다.
- **회사 보안상 Public이 곤란해요** : GitHub Private 저장소의 Pages는 유료(Team) 플랜이 필요합니다. 대안은 사내 서버/공유 폴더에 `index.html`과 `data` 폴더를 두고 `scripts/update_news.py` 를 작업 스케줄러(Windows) 또는 cron(Mac/Linux)으로 돌리는 방식입니다. 필요하면 도움을 요청하세요.
- **로컬에서 열어보기** : `index.html` 을 더블클릭하면 데이터가 안 보입니다. 터미널에서 `python -m http.server` 실행 후 http://localhost:8000 으로 접속하세요.
- 수집은 구글 뉴스 검색 결과를 이용하므로 일부 기사는 누락되거나 중복될 수 있습니다. 중요한 의사결정은 원문을 확인하세요.
