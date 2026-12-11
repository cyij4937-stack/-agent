"""원소스 멀티유즈 자동 발행기.

  python autopilot.py prepare 원본.mp4 --title "제목" --when "2026-12-10 20:00"
        원본을 플랫폼별 비율로 바꾸고 발행 묶음(posts/<id>/post.json)을 만든다. 상태는 '초안'.
  python autopilot.py list                  발행 묶음과 플랫폼별 상태 보기
  python autopilot.py approve <id>          캡션 확인 끝 → '예약' 상태로 (이때부터 발행 대상)
  python autopilot.py hold <id>             다시 '초안'으로 되돌리기
  python autopilot.py publish               예약 시간이 지난 것만 발행 (매일 정해진 시간에 실행)
  python autopilot.py publish --dry-run     실제로 올리지 않고 무엇을 할지만 보여주기
  python autopilot.py done <id> <플랫폼> [주소]   1분 올리기로 올린 것을 '발행됨'으로 표시
  python autopilot.py check                 어떤 플랫폼이 연결돼 있는지 확인
"""
import argparse
import datetime as dt
import html
import json
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

BASE = pathlib.Path(__file__).resolve().parent
POSTS = BASE / "posts"
LOG = BASE / "logs" / "publish_log.jsonl"
CONFIG = BASE / "config.json"

# key: (이름, 비율, 캡션 최대 글자, 자동 연결 모듈, 직접 올릴 때 여는 주소, 캡션 쓰는 요령)
PLATFORMS = {
    "instagram_reels": ("인스타그램 릴스", "9x16", 2200, "instagram", "https://www.instagram.com/",
                        "첫 줄에 핵심, 줄바꿈 넉넉히, 해시태그 3~5개, 마지막에 댓글 유도"),
    "youtube_shorts": ("유튜브 쇼츠", "9x16", 5000, None, "https://studio.youtube.com/",
                       "첫 줄이 제목(100자 이내)처럼 읽히게, 검색 키워드 포함, #Shorts"),
    "facebook": ("페이스북 페이지", "4x5", 2000, "facebook", "https://business.facebook.com/latest/composer",
                 "2~4문장으로 풀어 쓰기, 해시태그 1~2개"),
    "telegram": ("텔레그램 채널", "4x5", 1024, "telegram", "https://web.telegram.org/",
                 "공지처럼 짧게, 링크 포함 가능"),
    "discord": ("디스코드", "4x5", 2000, "discord", "https://discord.com/app",
                "커뮤니티 말투로 짧게"),
    "instagram_feed": ("인스타그램 피드(캐러셀)", "4x5", 2200, None, "https://www.instagram.com/",
                       "릴스와 같은 캡션 사용 가능"),
    "threads": ("스레드", "4x5", 500, None, "https://www.threads.com/",
                "500자 이내, 대화 걸듯이, 해시태그 1개"),
    "tiktok": ("틱톡", "9x16", 2200, None, "https://www.tiktok.com/tiktokstudio/upload",
               "한두 줄, 해시태그 3~5개"),
    "x": ("X", "16x9", 280, None, "https://x.com/compose/post",
          "280자 이내(한글은 140자 안쪽 권장), 한 문장 훅"),
    "linkedin": ("링크드인", "1x1", 3000, None, "https://www.linkedin.com/feed/",
                 "업무 관점의 배운 점 3줄, 존댓말"),
    "pinterest": ("핀터레스트", "2x3", 500, None, "https://www.pinterest.com/pin-creation-tool/",
                  "검색어 중심 설명 1~2문장"),
}
DEFAULT_TARGETS = ["instagram_reels", "youtube_shorts", "facebook", "threads", "tiktok", "x"]

DRAFT, SCHEDULED, DONE, FAILED, MANUAL = "초안", "예약", "발행됨", "실패", "1분 올리기"


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}


def post_path(pid):
    p = POSTS / pid / "post.json"
    if not p.exists():
        sys.exit(f"발행 묶음을 찾을 수 없음: {pid}  (python autopilot.py list 로 확인)")
    return p


def load_post(pid):
    return json.loads(post_path(pid).read_text(encoding="utf-8"))


def save_post(post):
    (POSTS / post["id"] / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    write_manual_page(post)


def all_posts():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(POSTS.glob("*/post.json"))]


def log(entry):
    LOG.parent.mkdir(exist_ok=True)
    entry["time"] = dt.datetime.now().isoformat(timespec="seconds")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ prepare
def cmd_prepare(a):
    when = dt.datetime.strptime(a.when, "%Y-%m-%d %H:%M")
    targets = a.platforms or DEFAULT_TARGETS
    for t in targets:
        if t not in PLATFORMS:
            sys.exit(f"모르는 플랫폼: {t}\n가능: {', '.join(PLATFORMS)}")
    slug = re.sub(r'[\\/:*?"<>|\s]+', "_", a.title).strip("_")[:40]
    pid = a.id or f"{when:%Y-%m-%d}_{slug}"
    pdir = POSTS / pid
    media = pdir / "media"
    media.mkdir(parents=True, exist_ok=True)

    ratios = sorted({PLATFORMS[t][1] for t in targets})
    sources = [pathlib.Path(s).resolve() for s in a.src]
    for s in sources:
        if not s.exists():
            sys.exit(f"원본 파일이 없음: {s}")
        subprocess.run([sys.executable, str(BASE / "reformat.py"), str(s), "--mode", a.mode,
                        "--only", *ratios, "--out", str(media)], check=True, stdout=subprocess.DEVNULL)

    post = {"id": pid, "title": a.title, "scheduled": when.isoformat(timespec="minutes"),
            "sources": [str(s) for s in sources], "master_caption": "", "targets": {}}
    for t in targets:
        name, ratio, limit, _, _, tip = PLATFORMS[t]
        files = []
        for s in sources:
            ext = ".png" if s.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"} else ".mp4"
            files.append(f"media/{s.stem}_{ratio}{ext}")
        post["targets"][t] = {"name": name, "files": files, "caption": "", "caption_limit": limit,
                              "caption_tip": tip, "status": DRAFT, "url": None, "error": None}
    save_post(post)
    print(f"발행 묶음 생성: {pid}")
    print(f"  폴더  {pdir}")
    print(f"  비율  {', '.join(ratios)} / 원본 {len(sources)}개 / 플랫폼 {len(targets)}개")
    print("  다음  post.json 에 플랫폼별 캡션을 채우고 → python autopilot.py approve " + pid)


# ------------------------------------------------------------------ list / approve / hold / done
def cmd_list(a):
    posts = all_posts()
    if not posts:
        print("발행 묶음이 없습니다.")
    for p in posts:
        print(f"\n■ {p['id']}  |  {p['title']}  |  예약 {p['scheduled'].replace('T', ' ')}")
        for t in p["targets"].values():
            extra = t["url"] or t["error"] or ("캡션 없음" if not t["caption"] else "")
            print(f"   {t['status']:6}  {t['name']:14}  파일 {len(t['files'])}개  {extra or ''}")


def cmd_approve(a):
    post = load_post(a.id)
    problems = []
    for t in post["targets"].values():
        if t["status"] != DRAFT:
            continue
        n = len(t["caption"])
        if n == 0:
            problems.append(f"{t['name']}: 캡션이 비어 있음")
        elif n > t["caption_limit"]:
            problems.append(f"{t['name']}: 캡션 {n}자 (최대 {t['caption_limit']}자)")
        for f in t["files"]:
            if not (POSTS / post["id"] / f).exists():
                problems.append(f"{t['name']}: 파일 없음 {f}")
    if problems:
        sys.exit("예약할 수 없습니다. 먼저 고쳐 주세요:\n  - " + "\n  - ".join(problems))
    for t in post["targets"].values():
        if t["status"] == DRAFT:
            t["status"] = SCHEDULED
    save_post(post)
    print(f"예약 완료: {post['id']}  ({post['scheduled'].replace('T', ' ')} 이후 publish 때 발행)")


def cmd_hold(a):
    post = load_post(a.id)
    for t in post["targets"].values():
        if t["status"] in (SCHEDULED, MANUAL, FAILED):
            t["status"], t["error"] = DRAFT, None
    save_post(post)
    print(f"초안으로 되돌림: {post['id']}")


def cmd_done(a):
    post = load_post(a.id)
    if a.platform not in post["targets"]:
        sys.exit("이 묶음에 없는 플랫폼: " + a.platform)
    t = post["targets"][a.platform]
    t["status"], t["url"], t["error"] = DONE, a.url, None
    save_post(post)
    log({"post": post["id"], "platform": a.platform, "result": "직접 올림", "url": a.url})
    print(f"발행됨으로 표시: {t['name']}")


# ------------------------------------------------------------------ publish
def cmd_publish(a):
    import connectors as C
    cfg = load_config()
    now = dt.datetime.now()
    todo = 0
    for post in all_posts():
        if a.id and post["id"] != a.id:
            continue
        due = dt.datetime.fromisoformat(post["scheduled"]) <= now or a.now
        pending = {k: t for k, t in post["targets"].items() if t["status"] == SCHEDULED}
        if not pending:
            continue
        if not due:
            print(f"아직 시간 전: {post['id']} ({post['scheduled'].replace('T', ' ')})")
            continue
        print(f"\n■ {post['id']}  {post['title']}")
        for key, t in pending.items():
            todo += 1
            conn = PLATFORMS[key][3]
            files = [str(POSTS / post["id"] / f) for f in t["files"]]
            auto = bool(conn) and bool(cfg.get(conn))
            if a.dry_run:
                how = f"자동 발행({conn})" if auto else ("연결 전 → 1분 올리기" if conn else "1분 올리기")
                print(f"   [모의] {t['name']:14} {how}  파일 {len(files)}개  캡션 {len(t['caption'])}자")
                continue
            if not conn:
                t["status"] = MANUAL
                print(f"   1분 올리기  {t['name']}")
                continue
            try:
                t["url"] = C.CONNECTORS[conn](cfg.get(conn) or {}, files, t["caption"], post["title"])
                t["status"], t["error"] = DONE, None
                print(f"   발행됨      {t['name']}  {t['url'] or ''}")
            except (C.NotConfigured, C.ManualOnly) as e:
                t["status"], t["error"] = MANUAL, str(e)
                print(f"   1분 올리기  {t['name']}  ({e})")
            except Exception as e:  # noqa: BLE001  한 플랫폼 실패가 나머지를 막지 않게
                t["status"], t["error"] = FAILED, str(e)[:500]
                print(f"   실패        {t['name']}  {t['error']}")
            log({"post": post["id"], "platform": key, "result": t["status"], "url": t["url"], "error": t["error"]})
        if not a.dry_run:
            save_post(post)
            if any(t["status"] == MANUAL for t in post["targets"].values()):
                print(f"   → 1분 올리기 안내 페이지: {POSTS / post['id'] / '1분올리기.html'}")
    if todo == 0:
        print("지금 발행할 것이 없습니다.")


# ------------------------------------------------------------------ 직접 올리기 안내 페이지
def write_manual_page(post):
    rows = []
    for key, t in post["targets"].items():
        url = PLATFORMS[key][4]
        files = "".join(f"<li><code>{html.escape(f)}</code></li>" for f in t["files"])
        rows.append(f"""<section class="s-{'done' if t['status'] == DONE else 'todo'}">
<h2>{html.escape(t['name'])} <small>{html.escape(t['status'])}</small></h2>
<p>올릴 파일 (이 폴더 안):</p><ul>{files}</ul>
<textarea readonly>{html.escape(t['caption'])}</textarea>
<p><button onclick="navigator.clipboard.writeText(this.parentNode.previousElementSibling.value);this.textContent='복사됨'">캡션 복사</button>
<a href="{url}" target="_blank">업로드 화면 열기</a></p></section>""")
    page = f"""<!doctype html><meta charset="utf-8"><title>{html.escape(post['title'])} 1분 올리기</title>
<style>body{{font-family:'Malgun Gothic',sans-serif;max-width:760px;margin:30px auto;padding:0 16px;background:#F4EEE4;color:#1B1A17}}
section{{background:#fff;border-radius:12px;padding:16px 20px;margin:14px 0;border:1px solid #E6DDCF}}
.s-done{{opacity:.5}} h2{{margin:0 0 6px;font-size:20px}} small{{font-size:13px;color:#E8693A;margin-left:8px}}
textarea{{width:100%;height:110px;font:inherit;padding:8px;box-sizing:border-box}}
button,a{{display:inline-block;padding:8px 14px;border-radius:8px;border:0;background:#E8693A;color:#fff;font:inherit;text-decoration:none;cursor:pointer;margin-right:8px}}
a{{background:#1B1A17}}</style>
<h1>{html.escape(post['title'])}</h1><p>예약 시간: {post['scheduled'].replace('T', ' ')} · 순서: ① 캡션 복사 → ② 업로드 화면 열기 → ③ 파일 올리고 붙여넣기</p>
{''.join(rows)}"""
    (POSTS / post["id"] / "1분올리기.html").write_text(page, encoding="utf-8")


# ------------------------------------------------------------------ check / youtube-login
def cmd_check(a):
    cfg = load_config()
    if not CONFIG.exists():
        print("config.json 이 없습니다. config.example.json 을 복사해 config.json 으로 만들고 값을 채우세요.\n")
    need = {"telegram": ["bot_token", "chat_id"], "discord": ["webhook_url"],
            "instagram": ["ig_user_id", "access_token"], "facebook": ["page_id", "page_access_token"]
            }
    for conn, keys in need.items():
        c = cfg.get(conn) or {}
        missing = [k for k in keys if not c.get(k)]
        state = "연결 정보 있음" if not missing else "비어 있음: " + ", ".join(missing)
        if conn == "youtube" and not missing:
            state += " / 로그인 " + ("완료" if (BASE / c.get("token_file", "youtube_token.json")).exists() else "필요(youtube-login)")
        print(f"  {conn:10} {state}")
    manual = [v[0] for v in PLATFORMS.values() if not v[3]]
    print("  1분 올리기 방식: " + ", ".join(manual))


def cmd_youtube_login(a):
    import connectors as C
    C.youtube_login(load_config().get("youtube") or {}, interactive=True)
    print("유튜브 로그인 완료")


def main():
    ap = argparse.ArgumentParser(description="원소스 멀티유즈 자동 발행기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("src", nargs="+"); p.add_argument("--title", required=True)
    p.add_argument("--when", required=True, help='"2026-12-10 20:00"'); p.add_argument("--platforms", nargs="*")
    p.add_argument("--mode", choices=["pad", "blur", "crop"], default="pad"); p.add_argument("--id"); p.set_defaults(f=cmd_prepare)
    sub.add_parser("list").set_defaults(f=cmd_list)
    p = sub.add_parser("approve"); p.add_argument("id"); p.set_defaults(f=cmd_approve)
    p = sub.add_parser("hold"); p.add_argument("id"); p.set_defaults(f=cmd_hold)
    p = sub.add_parser("done"); p.add_argument("id"); p.add_argument("platform"); p.add_argument("url", nargs="?"); p.set_defaults(f=cmd_done)
    p = sub.add_parser("publish"); p.add_argument("--dry-run", action="store_true"); p.add_argument("--now", action="store_true")
    p.add_argument("--id"); p.set_defaults(f=cmd_publish)
    sub.add_parser("check").set_defaults(f=cmd_check)
    sub.add_parser("youtube-login").set_defaults(f=cmd_youtube_login)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
