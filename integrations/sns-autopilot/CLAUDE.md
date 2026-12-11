# SNS 자동발행 키트 (원소스 멀티유즈)

이 폴더는 영상·카드뉴스 1개를 여러 SNS에 올리는 키트다. 사용자는 초보자일 수 있으니 쉬운 한국어로 안내한다.
모든 명령은 이 폴더에서 `python autopilot.py <명령>` 으로 실행한다.

## 처음 한 번
- `python --version`, `ffmpeg -version` 이 되는지 확인. 안 되면 설치를 도와준다 (윈도우: `winget install Python.Python.3.12`, `winget install Gyan.FFmpeg` / 맥: `brew install python ffmpeg`).
- `pip install requests` (맥에서 막히면 `python3 -m pip install --user --break-system-packages requests`)
- 맥은 `python` 대신 `python3` 로 실행한다.
- `python autopilot.py check` 로 연결 상태 확인.

## 발행 순서
1. **준비**: `prepare <원본...> --title "제목" --when "YYYY-MM-DD HH:MM" [--platforms ...] [--mode pad|blur|crop]`
   - 카드뉴스·그래픽은 pad(기본), 실사 영상은 blur, 인물 영상은 crop
   - 플랫폼 키: instagram_reels, youtube_shorts, facebook, telegram, discord, instagram_feed, threads, tiktok, x, linkedin, pinterest
   - 날짜·시간·플랫폼을 사용자가 말하지 않았으면 물어본다
2. **캡션**: `posts/<id>/post.json` 의 각 target `caption` 을 채운다. `caption_limit`(글자 수)와 `caption_tip`(말투)을 지키고 플랫폼마다 다르게 쓴다.
3. **확인**: 캡션을 사용자에게 보여 주고 승인을 받는다. 승인 전에는 `approve` 하지 않는다.
4. **예약**: 승인하면 `approve <id>`.
5. **발행**: 예약 시간이 지나면 `publish`. 먼저 `publish --dry-run` 결과를 보여 준다. 실제 `publish` 는 공개 게시이므로 사용자가 분명히 요청했을 때만 실행한다.
6. **1분 올리기**: 연결하지 않은 플랫폼은 `posts/<id>/1분올리기.html` 을 열어 캡션 복사 → 업로드 화면 → 파일 올리기.
7. **완료**: 사용자가 올렸다고 하면 `done <id> <플랫폼키> [주소]`.

`list` 현황, `check` 연결 상태, `hold <id>` 초안으로 되돌리기.

## 지킬 것
- 토큰·비밀번호는 사용자가 `config.json` 에 직접 넣는다. Claude가 입력하거나 화면에 출력하지 않는다.
- 자동 발행: 텔레그램, 디스코드, 인스타그램 릴스(영상 1개), 페이스북 페이지(파일 1개). 그 밖은 1분 올리기.
- 플랫폼을 새로 연결한 뒤 첫 발행은 가벼운 테스트 글로 먼저 확인하자고 제안한다.
