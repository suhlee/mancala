# 🪵 만칼라 — Mancala (Kalah 6×2)

<img src="screenshot.jpg" alt="만칼라 화면" width="320">

나무 판 위에 반짝이는 보석을 하나씩 떨어뜨리는 만칼라(칼라) 보드게임입니다.
7살 아이와 어른이 같이 하려고 만들었습니다. 한 파일짜리 웹 페이지(`index.html`)로
돌아가고, 두 사람이 각자 폰에서 두는 **원격 대전**만 작은 Flask 백엔드(`app.py`)를 씁니다.

- 🪵 3D 나무 판 — 살짝 기울여 놓은 두꺼운 나무 판, 깊게 파인 구멍과 주머니, 판 두께의 옆면까지 입체로
- 💎 반짝이는 보석 구슬 — 루비·앰버·시트린·로즈 / 사파이어·에메랄드·아메시스트·아쿠아, 컷면과 하이라이트, 가끔 별처럼 반짝임
- 🫧 보석이 포물선을 그리며 날아가 구멍에 또각 — 날아갈 때 부풀어 오르고 그림자가 따라갑니다
- ✨ 7살을 위한 도움 표시 — 한 번 더 되는 칸, 가로채기 되는 칸이 살짝 반짝입니다
- ↺ 처음부터 — 상단바에서 언제든 새 판으로. 보석이 날아가는 중에 눌러도 깔끔하게 처음 자리로 돌아갑니다
- 🥒 피클 AI — 쉬움(무작위에 가까움) / 보통(알파-베타 미니맥스, 5수 앞)
- 🌐 원격 대전 — 초대한 사람과 각자 폰에서 같은 판을 두는 모드

## 📱 플레이스토어 (.aab)

같은 게임을 안드로이드 앱으로 묶어 두었습니다. 순서와 문구는 **[docs/PLAYSTORE_RELEASE.md](docs/PLAYSTORE_RELEASE.md)** 에 전부 있습니다.

```
npm ci
npm run build          # www/ — index.html + sounds/ (바깥 주소가 하나라도 있으면 실패)
npx cap sync android
cd android && ./gradlew bundleRelease   # → app/build/outputs/bundle/release/app-release.aab
```

안드로이드 SDK 가 없는 곳에서는 GitHub Actions 로 만듭니다: 저장소 → **Actions → Android AAB → Run workflow**.
결과는 실행 화면 아래 Artifacts 에서(`mancala-release-aab` · `mancala-debug-apk`) 내려받습니다.
업로드 키 시크릿(`ANDROID_KEYSTORE_BASE64` · `KEYSTORE_PASSWORD` · `KEY_ALIAS` · `KEY_PASSWORD`)을 넣으면
그 키로 서명하고, 없으면 서명 없이 빌드해 그 사실을 요약에 적습니다(플레이 콘솔은 서명된 번들만 받습니다).

앱에서는 **🌐 원격 대전이 나오지 않습니다.** 서버가 필요한 모드라, 폰 한 대에서 도는 스토어 판에서는
카드를 아예 감춥니다(`window.MANCALA_STANDALONE`, Capacitor 감지, `file:` 로 열었을 때). 그래서 앱은
인터넷 없이 1인 · 2인 플레이가 100% 돌아가고, 점수·이름은 기기 밖으로 나가지 않습니다
([개인정보처리방침](docs/privacy.html)).

아이콘·대표 이미지·스크린샷은 `tools/make_icons.py` · `tools/make_store_assets.py` 로 언제든 다시 그립니다
(같은 SVG 에서 512 아이콘·적응형 아이콘·스플래시가 나오고, 스크린샷은 실제 게임 화면을 찍어 compositing 합니다).

## ↺ 처음부터 다시하기

상단바 왼쪽의 **↺ 처음부터** 버튼은 열려 있는 설정과 상관없이 언제나 보입니다.

| 지금 판 | 한 번 누르면 |
| --- | --- |
| 아직 한 알도 안 놓은 판 | 바로 새 판(구멍마다 4알, 주머니 0알) |
| 한 수라도 둔 판 | 버튼이 **한 번 더!** 로 바뀌며 기다립니다. 3.2초 안에 한 번 더 누르면 새 판, 아니면 원래대로 |
| 🌐 원격 대전 | 상대의 판도 함께 새로 시작되므로 늘 두 번 눌러 확인합니다 (`POST /api/room/new`) |

보석이 포물선을 그리며 날아가는 중이거나 피클 AI가 응수 중일 때 눌러도 됩니다. 누르는
순간 `stopMotion()`이 `moveGen`을 올려 그 수를 취소하고, 날아가던 보석·그림자·착지
타이머·가로채기 잔광·가로채기 비행 엘리먼트·결과 화면을 모두 치우고 입력 잠금을 풉니다.
재생 중이던 수는 다음 `await`에서 조용히 빠져나가므로 새 판 위에 덧칠하지 않습니다.
(설정 시트의 **새 게임 시작** 버튼과 `R` 키도 같은 길로 들어옵니다.)

## 노는 방법

1. 내 차례에 내 쪽 구멍 하나를 콕 누르면 그 구멍의 구슬을 전부 손에 쥡니다.
2. 시계 반대 방향으로 한 구멍에 하나씩 떨어뜨립니다. 내 주머니에는 넣고, 상대 주머니는 건너뜁니다.
3. 마지막 구슬이 **내 주머니**에 들어가면 **한 번 더**.
4. 마지막 구슬이 **내 빈 구멍**에 들어가고 맞은편 구멍에 구슬이 있으면, 둘 다 내 주머니로 **가로채기**.
5. 한쪽 구멍이 모두 비면 끝. 남은 구슬은 그 사람 주머니로 가고, 주머니가 더 많은 사람이 이깁니다.

## 게임 방식

| 방식 | 설명 |
| --- | --- |
| 🪵 2인 · 마주보기 | 폰을 사이에 두고 마주 앉아서. 상대 쪽 이름·숫자가 거꾸로 뒤집혀 상대도 읽을 수 있습니다. |
| 👀 2인 · 같은 방향 | 나란히 앉아 한 화면으로. |
| 🥒 1인 · 피클 AI | 쉬움(7세 추천) / 보통(진짜 실력, 깊이 5) |
| 🌐 원격 대전 | 각자 폰에서. 피클 앱에서 **⋯ → 공유 → 함께 쓰기**로 상대를 초대한 뒤 고르세요. |

## 파일

```
index.html            게임 전체 (CSS·JS·규칙 엔진이 모두 안에 있습니다)
app.py                원격 대전용 Flask 백엔드 (방 하나, 좌석 둘)
screenshot.jpg        화면 캡처
capacitor.config.json 플레이스토어 앱 설정 (appId com.suhlee.mancala, webDir www)
scripts/build-www.mjs index.html + sounds/ 를 www/ 로 묶기 (바깥 주소가 있으면 실패)
android/              Capacitor 안드로이드 프로젝트 (JDK 21 · compileSdk 36)
.github/workflows/    android-aab.yml — .aab 자동 빌드
store-assets/         플레이스토어 그래픽 (아이콘 512 · 대표 이미지 1024×500 · 스크린샷 4장)
docs/                 PLAYSTORE_RELEASE.md (올리는 순서·문구·설문 답변) · privacy.html
sounds/drop.mp3       루비가 나무 그릇에 또각 (가장 낮고 따뜻한 소리)
sounds/drop2.mp3      사파이어 — 조금 높고 유리 같은 소리
sounds/drop3.mp3      에메랄드 — 밝고 짧게 울리는 소리
sounds/drop4.mp3      다이아몬드 — 가장 맑고 높은 소리
sounds/pickup.mp3     구멍에서 보석을 움켜쥘 때 (나무를 톡 치는 소리)
sounds/bonus.mp3      "한 번 더" — 보석이 쏟아지듯 올라가는 소리
sounds/capture.mp3    "가로채기" — 보석을 쓸어 담는 소리
sounds/win.mp3        이겼을 때 팡파르 + 보석비
sounds/bgm.mp3        24초 칼림바 배경 음악 (이음매 없이 반복)
src/kalah.js          index.html 안의 규칙 엔진을 뽑아 둔 사본 (테스트용, 자동 생성)
tests/                테스트
tools/                엔진 추출, 소리 합성, 로컬 실행, 템포 측정 도구
```

`index.html` 하나만 있으면 로컬 2인·AI 모드는 다 됩니다. 원격 대전은 `app.py`가
있어야 하고, 여러 사람이 함께 쓰는 미니앱으로 올렸을 때 동작합니다.

## 실행

**피클 미니앱으로 올리기**

```
mini-app create index.html --icon 🪵
```

`sounds/` 폴더의 mp3와 `app.py`가 함께 올라갑니다.

**컴퓨터에서 둘러보기 (원격 대전 포함)**

```
pip install flask
python3 tools/dev_server.py
```

브라우저 두 개로 `http://127.0.0.1:8000/u/alice/` 와 `http://127.0.0.1:8000/u/bob/` 을
열면 서로 다른 사람으로 원격 대전을 해 볼 수 있습니다. (주소의 이름이 그 창의 사용자입니다.)

## 소리 다시 만들기

소리는 모두 파이썬으로 합성하고 ffmpeg로 mp3로 굽습니다. 샘플 파일을 쓰지 않습니다.

```
python3 tools/make_sounds.py                  # 전부 다시 만들기
python3 tools/make_sounds.py --only drop,bonus   # 일부만
```

보석 소리는 작은 크리스탈이 나무 그릇에 떨어질 때의 소리를 흉내 냅니다. 정수비가 아닌
배음(1 : 2.34 : 3.93 : 5.66 : 8.31)이 짧게 울리고, 닿는 순간의 아주 짧은 잡음, 그 아래
나무 그릇의 낮은 울림, 그리고 조금 뒤 한 번 튕기는 소리가 겹칩니다. 배경 음악은 80 bpm
8마디(24초)이고, 마지막 음이 버퍼 끝을 넘으면 처음으로 감기도록 렌더링해서 반복할 때
이음매가 들리지 않습니다.

## 보석 놓는 손맛(템포)

한 알씩 놓는 간격은 `index.html`의 `TEMPO` 한 곳에 모여 있습니다. 보석 소리
(`drop1~4`)가 0.44초쯤 울리므로, 한 스텝을 그보다 조금 길게 두면 또각 소리가
하나씩 다 울리고 잠깐의 숨이 지난 뒤 다음 알이 떠납니다.

| 값 | 지금 | 하는 일 |
| --- | --- | --- |
| `lift` | 380ms | 구멍에서 보석을 움켜쥐고 첫 알을 던지기까지 |
| `step` | 560ms | 한 알이 떠나고 다음 알이 떠나기까지 |
| `flight` | 0.84 | 한 스텝 중 날아가는 비율 (560 × 0.84 ≈ 470ms) — 착지가 다음 알보다 먼저 |
| `settle` | 200ms | 마지막 알이 또각이고 판이 가라앉는 여유 |
| `aiThink` | 1150ms | 피클 AI가 응수하기 전 한 박자 |
| `bonusBeat` · `captureBeat` · `endBeat` | 620 · 560 · 620ms | 한 번 더 · 가로채기 · 결과 화면 앞 여유 |

바꾼 뒤 실제로 그 박자로 도는지는 이렇게 재어 봅니다.

```
python3 tools/measure_tempo.py --move 0                 # 4알 놓기
python3 tools/measure_tempo.py --move 0 --mode ai       # 내 차례 + AI 응수
python3 tools/measure_tempo.py --move 2                 # 한 번 더(보너스) 나는 수
```

`--state '{"pits":[...],"stores":[0,1],"turn":1}'`로 판을 지정하면 가로채기
장면도 바로 볼 수 있고, `--raw`는 소리·착지·발사 시각을 전부 찍습니다.

## 테스트

```
python3 tests/run_tests.py          # 규칙 엔진 (node 또는 quickjs)
python3 tests/test_backend.py       # 원격 대전 API (Flask 테스트 클라이언트)
python3 tests/test_rules_match.py   # 서버 규칙과 브라우저 규칙이 같은 게임인지 대조
python3 tests/test_reset.py         # ↺ 처음부터 버튼 (헤드리스 Chromium, Playwright)
python3 tests/test_gems.py          # 집은 구슬이 그 색 그대로 날아가 쌓이는지 (24개 검사)
python3 tests/test_gem_count.py     # 구멍 숫자 = 그려진 보석 수 = 보이는 보석 수 (92개 검사)
python3 tests/test_standalone.py    # 플레이스토어 빌드(www/)가 오프라인 단독으로 도는지
```

`tests/test_reset.py`는 페이지를 루프백 포트로 띄우고 진짜 브라우저로 눌러 봅니다.
처음 판·한 수도 둔 판·보석이 날아가는 중·피클 AI가 응수 중·원격 대전 다섯 경우에
새 판이 깨끗한지, 보석·잔광·입력 잠금이 남지 않는지를 확인합니다(52개 검사).
`python3 -m pip install playwright && python3 -m playwright install chromium` 필요.

`tests/run_tests.py`는 `index.html`에서 규칙 엔진을 뽑아 `src/kalah.js`로 만든 뒤
검사합니다. 그래서 테스트가 실제로 배포되는 코드를 검사합니다.

## 원격 대전은 어떻게 도나

- 방은 하나입니다. 먼저 들어온 사람이 좌석 0(아래), 다음 사람이 좌석 1(위)을 받습니다.
- 서버가 정답을 들고 있고(`app.py`의 규칙), 폰은 자기 차례에만 `POST /api/room/move`로 둡니다.
- 상대 차례에는 2.5초마다 `GET /api/room`을 불러 `event_seq`가 늘었는지 봅니다.
  늘었으면 그 수를 폰에서 똑같이 재생해 애니메이션으로 보여 주고, 마지막에는 서버가 준 판으로 맞춥니다.
- 좌석 1인 사람은 판이 180도 돌아가서 자기 줄이 항상 아래에 옵니다.

| 경로 | 하는 일 |
| --- | --- |
| `GET /api/load` | 페이지가 열릴 때 주는 고정 정보 (`supports_remote: true`) |
| `POST /api/room/join` | 좌석 배정(0 또는 1), 이름 저장 |
| `GET /api/room` | 지금 판·좌석·마지막 수 |
| `POST /api/room/move` | 내 차례·내 칸인지 확인하고 규칙대로 두기 |
| `POST /api/room/new` | 새 판 |
| `POST /api/room/leave` | 좌석 반납 |

사용자는 `X-User`, `X-User-Role` 헤더로 구분하고(피클 앱이 붙여 줍니다), 방 상태는
`DATA_DIR` 아래 SQLite에 저장합니다.

## 만든 것

이수형 (suhlee) — 가족과 두려고.
