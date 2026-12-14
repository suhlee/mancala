# 만칼라 — 플레이스토어 올리기

이 문서는 `projects/mancala` 를 **구글 플레이(Google Play)에 올리는 데 필요한 것 전부**를 담고 있습니다.
웹 페이지 한 장으로 돌던 게임을 안드로이드 앱(.aab)으로 묶었고, 스토어에 넣을 그림·문구·설문 답변까지
준비해 두었습니다. 남은 일은 **개발자 계정으로 업로드하는 것** 하나입니다.

---

## 0. 지금 준비되어 있는 것

| 무엇 | 어디에 | 규격 |
| --- | --- | --- |
| 앱 패키지 설정 | `capacitor.config.json` | 앱 ID `com.suhlee.mancala`, 이름 `만칼라` |
| 안드로이드 프로젝트 | `android/` | Capacitor 8 · compileSdk 36 · minSdk 24 · targetSdk 36 |
| 웹 자산 묶기 | `scripts/build-www.mjs` → `www/` | `index.html` + `sounds/` 9개, 바깥 주소 0개 |
| .aab 자동 빌드 | `.github/workflows/android-aab.yml` | JDK 21 · Android SDK 36 · `bundleRelease` |
| 앱 아이콘 | `store-assets/icon-512.png` | 정확히 512×512 PNG |
| 대표 이미지 | `store-assets/feature-1024x500.png` | 정확히 1024×500 PNG |
| 휴대전화 스크린샷 | `store-assets/screenshot-1~4.png` | 1080×1920 (9:16), 4장 |
| 런처 아이콘·스플래시 | `android/app/src/main/res/` | 48~192dp 5종 + 적응형 + 스플래시 11장 |
| 개인정보처리방침 | `docs/privacy.html` | 한국어·English |
| 스토어 문구 | 이 문서 4장 | 이름·짧은 설명·자세한 설명 |

앱 안에서는 **원격 대전 카드가 보이지 않습니다.** 서버가 필요한 기능이라, 폰 한 대에서 도는
플레이스토어 판에서는 아예 내놓지 않습니다(`index.html` 의 `MANCALA_STANDALONE` / Capacitor 감지).
그래서 스토어 판은 **인터넷 없이 100% 오프라인**으로 1인(AI)·2인 플레이가 됩니다.

---

## 1. 업로드 키 만들기 (한 번만)

플레이 콘솔은 **서명된** .aab 만 받습니다. 이 키는 앱을 업데이트할 때도 계속 쓰는 키이므로,
한 번 만들어 안전한 곳(비밀번호 관리자·`vault`)에 두고 저장소에는 절대 올리지 않습니다.
(플레이 앱 서명을 쓰면 이 키는 "업로드 키"가 되고, 최종 서명 키는 구글이 보관합니다.)

```bash
# Java 가 있는 곳에서 (JDK 17 이상). 비밀번호는 물어보면 직접 정합니다.
keytool -genkeypair -v -keystore upload.jks -alias upload \
        -keyalg RSA -keysize 2048 -validity 10000
```

만든 키를 base64 로 바꿔 GitHub 시크릿에 넣습니다.

```bash
# macOS / Linux
base64 -w0 upload.jks > upload.jks.b64      # macOS: base64 -i upload.jks -o upload.jks.b64
# Windows PowerShell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("upload.jks")) | Set-Content upload.jks.b64

# GitHub CLI 로 한 번에
gh secret set ANDROID_KEYSTORE_BASE64 -R suhlee/mancala < upload.jks.b64
gh secret set KEYSTORE_PASSWORD -R suhlee/mancala        # 스토어 비밀번호
gh secret set KEY_ALIAS -R suhlee/mancala --body upload  # 키 별칭
gh secret set KEY_PASSWORD -R suhlee/mancala             # 키 비밀번호
```

> 웹 화면으로 하려면 저장소 → **Settings → Secrets and variables → Actions → New repository secret**.
> 시크릿 네 개가 없으면 워크플로는 **서명 없이** 빌드하고 그 사실을 실행 요약에 적습니다(그 .aab 는 콘솔에 못 올립니다).

---

## 2. .aab 만들기

### 가. GitHub Actions (권장 — 이 PC 에 안드로이드 SDK 가 없어도 됨)

> **먼저 확인:** 저장소에 `.github/workflows/android-aab.yml` 이 있어야 Actions 왼쪽에 **Android AAB** 가 보입니다.
> 아직 없다면 GitHub 웹에서 **Add file → Create new file** 로 경로를 `.github/workflows/android-aab.yml`
> 이라고 적고, 이 저장소의 **`docs/android-aab.workflow.yml`** 내용을 그대로 붙여 넣으면 됩니다.
> (Pickle 의 GitHub 연결에는 워크플로 파일을 쓸 권한이 없어, 이 파일 하나만 대신 올릴 수 없습니다.)

1. 저장소 → **Actions** → 왼쪽 **Android AAB** → **Run workflow**
2. 무엇을 만들지 고릅니다: `aab` / `apk` / `both`(기본)
3. 끝나면 실행 화면 아래 **Artifacts** 에서 내려받습니다.
   - `mancala-release-aab` → `app-release.aab` — 플레이 콘솔에 올리는 파일
   - `mancala-debug-apk` → `app-debug.apk` — 폰에 바로 설치해 보는 파일(디버그 키 서명)
4. `v1.0.0` 같은 태그를 밀면 같은 빌드가 자동으로 한 번 더 돌아갑니다.

### 나. 이 컴퓨터에서 바로

JDK 21 과 Android SDK(platform 36, build-tools 36)가 있으면:

```bash
cd projects/mancala
npm ci
npm run build                  # www/ 만들기 (바깥 주소가 있으면 여기서 실패)
npx cap sync android
cd android
./gradlew bundleRelease        # → app/build/outputs/bundle/release/app-release.aab
```

로컬에서 서명하려면 `android/keystore.properties` 를 만들어 둡니다(이 파일은 `.gitignore` 에 있습니다).

```properties
storeFile=/절대/경로/upload.jks
storePassword=...
keyAlias=upload
keyPassword=...
```

### 버전 올리기

업데이트를 올릴 때마다 `android/app/build.gradle` 의 두 줄을 올립니다.

```gradle
versionCode 2          // 정수, 반드시 이전 것보다 커야 함
versionName "1.0.1"    // 사용자에게 보이는 버전
```

---

## 3. 플레이 콘솔에 올리기

1. <https://play.google.com/console> → **앱 만들기**
   - 앱 이름 `만칼라 - 3D 원목 보드게임`, 기본 언어 **한국어**, 앱 유형 **게임**, **무료**
   - 개발자 프로그램 정책에 동의 (등록비 25달러, 계정당 1회)
2. 왼쪽 **테스트 → 내부 테스트** → **새 버전 만들기**
   - `app-release.aab` 업로드 → 출시 노트(예: "첫 출시 — 3D 원목 만칼라, 1:1 피클 AI와 2인 플레이")
   - 테스터로 본인 구글 계정 추가 → **출시 검토 → 출시**
3. 스토어 등록 정보(4장)·데이터 보안(5장)·콘텐츠 등급(6장)을 채웁니다.
4. 정식 출시 전에 **비공개 테스트**를 요구받을 수 있습니다. 최근에 만든 **개인 개발자 계정**은
   테스터를 모아 일정 기간 테스트를 거친 뒤에야 프로덕션 출시가 열립니다 — 콘솔이 안내하는
   인원·기간을 따라 주세요. (법인/오래된 계정은 해당 없음)

> 첫 업로드 뒤에는 **같은 업로드 키**로 서명해야 업데이트가 받아들여집니다. 키를 잃어버리면
> 콘솔에서 업로드 키 재설정을 요청해야 하니, `upload.jks` 와 비밀번호를 꼭 보관하세요.

---

## 4. 스토어 등록 문구

### 앱 이름 (30자 이내)
```
만칼라 - 3D 원목 보드게임
```

### 짧은 설명 (80자 이내)
```
3D 원목 판에 반짝이는 보석을 한 알씩. 일곱 살부터 어른까지, 한 폰으로 둘이서.
```
(공백 포함 44자)

### 자세한 설명 (4000자 이내)
```
나무 판 위에 반짝이는 보석을 한 알씩 떨어뜨리는 만칼라(Kalah) 보드게임입니다.
7살 아이와 어른이 한 폰을 사이에 두고 같이 놀려고 만들었습니다.

🪵 3D 원목 판
살짝 기울여 놓은 두꺼운 나무 판, 깊게 파인 구멍과 주머니, 판 두께의 옆면까지 입체로 그렸습니다.
어두운 펠트 위에 놓인 진짜 보드게임 같은 화면입니다.

💎 반짝이는 보석 구슬
아래쪽은 루비·앰버·시트린·로즈, 위쪽은 사파이어·에메랄드·아메시스트·아쿠아.
집은 구슬이 그 색 그대로 포물선을 그리며 날아가 구멍에 또각하고, 그대로 쌓입니다.

✨ 일곱 살도 바로 이해하는 규칙
규칙은 다섯 줄. 내 차례에 구멍 하나를 누르면 한 알씩 놓이고, 마지막 알이 내 주머니에 들어가면
한 번 더, 내 빈 구멍에 들어가면 맞은편 구멍을 통째로 가져옵니다.
한 번 더 되는 칸과 가로채기 되는 칸이 살짝 반짝여서, 아이가 먼저 알아봅니다.

🥒 피클 AI와 1:1 대전
쉬움은 무작위에 가까워 7세에게 딱 맞고, 보통은 5수 앞을 내다보는 진짜 실력입니다.

👀 한 폰으로 둘이서
마주 앉아서(판이 서로의 방향으로 돌아갑니다) 또는 나란히 앉아서 같은 방향으로.
이름을 넣어 두면 점수판에 그 이름이 뜹니다.

↺ 언제든 다시하기 · ↩ 한 턴 되돌리기
상단바의 ↺ 버튼 하나로 언제든 새 판(보석이 날아가는 중에 눌러도 깔끔하게).
하단의 ↩ 버튼은 한 턴을 통째로 되돌립니다 — 한 번 더!로 이은 수까지, 피클 AI와 둘 때는
AI의 응수까지 함께 물러나 내가 다시 고를 수 있습니다.
앱을 닫았다가 열어도 판과 되돌리기 기록은 그대로 저장되어 다음에 이어서 둘 수 있습니다.

🔇 광고 없음 · 인터넷 없음 · 개인정보 없음
광고도, 결제도, 계정도 없습니다. 인터넷에 연결하지 않아도 모든 기능이 돌아가고,
어떤 정보도 기기 밖으로 나가지 않습니다.
```

### 카테고리 · 태그
- 카테고리: **게임 → 보드**
- 태그: 보드게임, 만칼라, 칼라, 2인, 가족, 아이와 함께, 오프라인

### 연락처
- 이메일: `loveew99@gmail.com`
- 웹사이트(선택): 개인정보처리방침 주소

### 개인정보처리방침 URL 만들기 (GitHub Pages)

플레이스토어는 **모든 앱에 개인정보처리방침 URL**을 요구합니다. `docs/privacy.html` 은 이미 그대로
올릴 수 있는 한 장짜리 페이지이므로, 저장소의 Pages 만 켜면 됩니다(공개 저장소는 무료).

1. 저장소 → **Settings → Pages**
2. **Source: Deploy from a branch** → Branch **`main`**, 폴더 **`/docs`** → **Save**
3. 1～2분 뒤 아래 주소가 열립니다 — 이것을 콘솔의 **개인정보처리방침** 칸에 넣습니다.
   - `https://suhlee.github.io/mancala/privacy.html`
   - (루트로 열리면) `https://suhlee.github.io/mancala/`

> Pages 를 켜지 않으려면 이미 쓰는 다른 곳(Notion 공개 페이지, 개인 사이트)에 같은 내용을 올려도 됩니다.
> 주소만 공개되어 있으면 되고, 로그인 없이 열려야 합니다.

---

## 5. 데이터 보안 설문 — 이렇게 답합니다

앱이 **아무것도 수집하지 않으므로** 대부분 "아니요"입니다.

| 질문 | 답 |
| --- | --- |
| 앱이 필수 사용자 데이터를 수집하거나 공유하나요? | **아니요** |
| 데이터가 전송 중 암호화되나요? | (수집이 없어 물어보지 않음) |
| 사용자가 데이터 삭제를 요청할 수 있나요? | (해당 없음) |
| 앱에 광고가 포함되어 있나요? | **아니요** |
| 앱에 인앱 결제가 있나요? | **아니요** |

이유: 앱은 폰 안에서만 도는 웹 페이지 한 장이고, 서버·계정·분석 도구·광고 SDK 가 없습니다.
점수와 이름은 폰의 `localStorage` 에만 남고 어디로도 보내지 않습니다.

> 앱이 `INTERNET` 권한을 갖고 있는 것은 Capacitor 껍데기가 화면을 띄우는 데 쓰는 기본 권한입니다.
> 실제로 어떤 주소로도 요청하지 않습니다(스토어 판에서는 원격 대전 코드가 서버를 부르지 못하게 막혀 있습니다).

---

## 6. 콘텐츠 등급 설문 — 이렇게 답합니다

IARC 설문에서 **게임**을 고르고, 아래 항목은 전부 "없음"입니다.

- 폭력·공포·성적 콘텐츠·욕설·약물·도박(베팅) 없음
- 사용자 간 상호작용/채팅 없음 (스토어 판에는 원격 대전이 없습니다)
- 위치 공유 없음, 개인정보 교환 없음
- 인앱 구매·광고 없음

결과는 보통 **전체이용가(3세 이상)** 입니다.

**대상 연령(타깃층)**: 아이와 함께 노는 게임이지만, 콘솔에서 **아동을 대상으로 지정하면**
Families(가족) 정책 요건이 추가로 붙습니다. 광고·수집이 없어 통과에는 문제가 없지만 절차가
늘어나므로, 처음에는 **만 13세 이상**으로 두고 필요하면 나중에 넓히는 편이 간단합니다.

---

## 7. 올리기 전 체크리스트

- [ ] `npm run build` 가 통과한다 (바깥 주소를 부르는 자원이 없다)
- [ ] `python3 tests/run_tests.py` · `tests/test_backend.py` · `tests/test_reset.py` · `tests/test_gems.py` 모두 통과
- [ ] `store-assets/icon-512.png` 가 정확히 512×512
- [ ] `store-assets/feature-1024x500.png` 가 정확히 1024×500
- [ ] 스크린샷 4장이 1080×1920 (가로:세로 1:2 안)
- [ ] 업로드 키 시크릿 4개가 저장소에 들어 있다
- [ ] Actions 에서 받은 `app-release.aab` 가 **서명됨**(실행 요약의 `서명 확인` 줄)
- [ ] 개인정보처리방침 URL 이 열린다 (4장의 GitHub Pages 단계)
- [ ] 폰에 `app-debug.apk` 를 설치해 소리·저장·다시하기·되돌리기가 모두 되는지 눈으로 확인

---

## 8. 자주 걸리는 곳

| 증상 | 원인 · 해결 |
| --- | --- |
| `SDK location not found` | 로컬에 안드로이드 SDK 가 없음 → GitHub Actions 로 빌드하거나 Android Studio 설치 |
| `Failed to read key ... keystore password was incorrect` | 시크릿 `KEYSTORE_PASSWORD`/`KEY_PASSWORD` 확인 (스토어 비밀번호와 키 비밀번호는 다를 수 있음) |
| 콘솔: "버전 코드가 이미 사용되었습니다" | `versionCode` 를 올려 다시 빌드 |
| 콘솔: "서명되지 않은 번들" | 업로드 키 시크릿이 비어 있음 → 1장부터 |
| 앱을 열면 흰 화면 | `www/index.html` 이 비었거나 `npm run build` 를 건너뜀 → `npx cap sync android` 다시 |
| 소리가 안 남 | 폰의 미디어 음량 · 앱 설정의 효과음 스위치 확인 (처음 한 번은 화면을 눌러야 재생됨) |
