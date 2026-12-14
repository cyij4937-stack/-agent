"""플랫폼 발행 연결 모듈.

모든 함수는 같은 모양이다:  publish(cfg, files, caption, title) -> 게시물 주소(없으면 None)
  cfg     : config.json 안의 해당 플랫폼 설정
  files   : 올릴 파일 경로 목록 (1개 이상)
  caption : 본문 글
  title   : 제목 (유튜브만 사용)

연결 정보가 비어 있으면 NotConfigured, 이 방식으로는 못 올리는 형태면 ManualOnly 를 낸다.
"""
import json
import pathlib
import time

import requests


class NotConfigured(Exception):
    """config.json 에 연결 정보가 없음"""


class ManualOnly(Exception):
    """자동 발행이 안 되는 형태 → 1분 올리기로"""


VIDEO_EXT = {".mp4", ".mov", ".m4v"}


def is_video(p):
    return pathlib.Path(p).suffix.lower() in VIDEO_EXT


def _need(cfg, *keys):
    missing = [k for k in keys if not (cfg or {}).get(k)]
    if missing:
        raise NotConfigured("config.json 에 값이 비어 있음: " + ", ".join(missing))


def _graph(cfg, host="graph.facebook.com"):
    ver = (cfg.get("graph_version") or "").strip("/")
    return f"https://{host}/{ver}" if ver else f"https://{host}"


def _size_ok(files, video_mb, image_mb, name):
    """파일이 플랫폼 허용 크기를 넘으면 1분 올리기로 넘긴다."""
    for f in files:
        mb = pathlib.Path(f).stat().st_size / 1048576
        limit = video_mb if is_video(f) else image_mb
        if mb > limit:
            raise ManualOnly(f"{name} 자동 발행은 파일당 {limit}MB까지 ({pathlib.Path(f).name} {mb:.0f}MB)")


def _check(r):
    try:
        j = r.json()
    except ValueError:
        r.raise_for_status()
        raise RuntimeError(r.text[:300])
    if r.status_code >= 400 or (isinstance(j, dict) and j.get("error")):
        err = j.get("error") if isinstance(j, dict) else j
        msg = err.get("message") if isinstance(err, dict) else err
        raise RuntimeError(f"{r.status_code}: {msg}")
    return j


# ---------------------------------------------------------------- 텔레그램
def telegram(cfg, files, caption, title=None):
    _need(cfg, "bot_token", "chat_id")
    _size_ok(files, 50, 10, "텔레그램")
    base = f"https://api.telegram.org/bot{cfg['bot_token']}"
    cap = caption[:1024]
    if len(files) == 1:
        f = files[0]
        method, field = ("sendVideo", "video") if is_video(f) else ("sendPhoto", "photo")
        with open(f, "rb") as fh:
            r = requests.post(f"{base}/{method}",
                              data={"chat_id": cfg["chat_id"], "caption": cap, "supports_streaming": "true"},
                              files={field: fh}, timeout=600)
    else:
        media, handles = [], {}
        try:
            for i, f in enumerate(files[:10]):
                item = {"type": "video" if is_video(f) else "photo", "media": f"attach://f{i}"}
                if i == 0:
                    item["caption"] = cap
                media.append(item)
                handles[f"f{i}"] = open(f, "rb")
            r = requests.post(f"{base}/sendMediaGroup",
                              data={"chat_id": cfg["chat_id"], "media": json.dumps(media)},
                              files=handles, timeout=900)
        finally:
            for h in handles.values():
                h.close()
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(j.get("description", r.text[:300]))
    res = j["result"]
    msg = res[0] if isinstance(res, list) else res
    user = msg.get("chat", {}).get("username")
    return f"https://t.me/{user}/{msg['message_id']}" if user else None


# ---------------------------------------------------------------- 디스코드
def discord(cfg, files, caption, title=None):
    _need(cfg, "webhook_url")
    _size_ok(files, 10, 10, "디스코드")
    handles = {}
    try:
        for i, f in enumerate(files[:10]):
            handles[f"files[{i}]"] = (pathlib.Path(f).name, open(f, "rb"))
        r = requests.post(cfg["webhook_url"], params={"wait": "true"},
                          data={"payload_json": json.dumps({"content": caption[:2000]})},
                          files=handles, timeout=900)
    finally:
        for _, h in handles.values():
            h.close()
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code}: {r.text[:300]}")
    return None


# ---------------------------------------------------------------- 인스타그램 릴스
def instagram(cfg, files, caption, title=None):
    """릴스 1개(영상 1개)를 내 컴퓨터 파일에서 바로 올린다. (Meta 이어올리기 방식)"""
    _need(cfg, "ig_user_id", "access_token")
    if len(files) != 1 or not is_video(files[0]):
        raise ManualOnly("인스타 자동 발행은 영상 1개(릴스)만 지원. 여러 장·이미지는 1분 올리기")
    tok, uid = cfg["access_token"], cfg["ig_user_id"]
    g = _graph(cfg)
    # 1) 올릴 자리 만들기
    j = _check(requests.post(f"{g}/{uid}/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
        "share_to_feed": "true", "access_token": tok}, timeout=60))
    cid = j["id"]
    upload_url = j.get("uri") or f"{_graph(cfg, 'rupload.facebook.com')}/ig-api-upload/{cid}"
    # 2) 파일 보내기
    size = pathlib.Path(files[0]).stat().st_size
    with open(files[0], "rb") as fh:
        _check(requests.post(upload_url, data=fh, timeout=1800, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}))
    # 3) 처리 끝날 때까지 기다리기 (최대 10분)
    for _ in range(60):
        s = _check(requests.get(f"{g}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=60))
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError("인스타 영상 처리 실패: " + str(s.get("status")))
        time.sleep(10)
    else:
        raise RuntimeError("인스타 영상 처리가 10분 안에 끝나지 않음")
    # 4) 게시
    pub = _check(requests.post(f"{g}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60))
    link = _check(requests.get(f"{g}/{pub['id']}", params={"fields": "permalink", "access_token": tok}, timeout=60))
    return link.get("permalink")


# ---------------------------------------------------------------- 페이스북 페이지
def facebook(cfg, files, caption, title=None):
    _need(cfg, "page_id", "page_access_token")
    if len(files) != 1:
        raise ManualOnly("페이스북 자동 발행은 파일 1개만 지원. 여러 장은 1분 올리기")
    tok, pid, f = cfg["page_access_token"], cfg["page_id"], files[0]
    with open(f, "rb") as fh:
        if is_video(f):
            j = _check(requests.post(f"{_graph(cfg, 'graph-video.facebook.com')}/{pid}/videos",
                                     data={"description": caption, "access_token": tok},
                                     files={"source": fh}, timeout=1800))
        else:
            j = _check(requests.post(f"{_graph(cfg)}/{pid}/photos",
                                     data={"caption": caption, "access_token": tok},
                                     files={"source": fh}, timeout=600))
    return f"https://www.facebook.com/{j.get('post_id') or j['id']}"


# ---------------------------------------------------------------- 유튜브
YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def youtube_login(cfg, interactive=False):
    _need(cfg, "client_secret_file")
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise NotConfigured("유튜브용 라이브러리 설치 필요: pip install google-api-python-client google-auth-oauthlib")
    base = pathlib.Path(__file__).parent
    tok = base / cfg.get("token_file", "youtube_token.json")
    secret = base / cfg["client_secret_file"]
    creds = Credentials.from_authorized_user_file(str(tok), YT_SCOPES) if tok.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        tok.write_text(creds.to_json(), encoding="utf-8")
    if not creds or not creds.valid:
        if not interactive:
            raise NotConfigured("유튜브 로그인이 필요함 → python autopilot.py youtube-login")
        creds = InstalledAppFlow.from_client_secrets_file(str(secret), YT_SCOPES).run_local_server(port=0)
        tok.write_text(creds.to_json(), encoding="utf-8")
    return creds


def youtube(cfg, files, caption, title=None):
    if len(files) != 1 or not is_video(files[0]):
        raise ManualOnly("유튜브 자동 발행은 영상 1개만 지원")
    creds = youtube_login(cfg)
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=creds)
    body = {"snippet": {"title": (title or caption.splitlines()[0])[:100], "description": caption[:5000],
                        "categoryId": str(cfg.get("category_id", "22"))},
            "status": {"privacyStatus": cfg.get("privacy", "private"), "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(files[0], chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return f"https://youtu.be/{resp['id']}"


CONNECTORS = {"telegram": telegram, "discord": discord, "instagram": instagram,
              "facebook": facebook, "youtube": youtube}
