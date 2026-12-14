"""원소스 멀티유즈 1단계: 영상/이미지 하나를 플랫폼별 비율로 변환한다.

사용법:
  python reformat.py 원본.mp4                 # 기본: 여백 채우기(배경색 자동 감지)
  python reformat.py 원본.mp4 --mode blur     # 여백을 흐린 원본으로 채우기 (실사 영상용)
  python reformat.py 원본.mp4 --mode crop     # 꽉 차게 잘라내기 (토킹헤드용)
  python reformat.py 원본.png --bg "#F4EEE4"  # 여백 색 직접 지정
  python reformat.py 원본.mp4 --only 9x16 1x1 # 일부 비율만

결과: <원본이름>_멀티/ 폴더에 비율별 파일 + 플랫폼별_사용파일.md
"""
import argparse
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

TARGETS = {
    "9x16": (1080, 1920),
    "4x5": (1080, 1350),
    "1x1": (1080, 1080),
    "16x9": (1920, 1080),
    "2x3": (1000, 1500),
}

# 플랫폼 → 사용할 비율 (2026년 기준 권장 규격, 플랫폼 정책은 바뀔 수 있음)
PLATFORMS = [
    ("인스타그램 릴스", "9x16"),
    ("유튜브 쇼츠", "9x16"),
    ("틱톡", "9x16"),
    ("인스타그램 피드", "4x5"),
    ("페이스북 피드", "4x5"),
    ("스레드", "4x5"),
    ("링크드인", "1x1"),
    ("X", "16x9"),
    ("유튜브 (가로)", "16x9"),
    ("핀터레스트", "2x3"),
]

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        sys.exit("ffmpeg 오류:\n" + r.stderr.decode("utf-8", "replace")[-1500:])
    return r.stdout


def probe(src):
    out = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
               "-of", "json", str(src)])
    streams = json.loads(out)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in streams)
    return v["width"], v["height"], has_audio


def detect_bg(src):
    """원본 왼쪽 위 모서리 근처 픽셀 색을 여백 색으로 쓴다."""
    raw = run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", "crop=2:2:6:6",
               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    r, g, b = raw[:3]
    return f"0x{r:02X}{g:02X}{b:02X}"


def vf_for(mode, w, h, bg):
    fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease"
    if mode == "crop":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    if mode == "blur":
        return (f"split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                f"boxblur=40:2,eq=brightness=-0.06[bg];[b]{fit}[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
    return f"{fit},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg},setsar=1"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--mode", choices=["pad", "blur", "crop"], default="pad")
    ap.add_argument("--bg", default="auto", help='여백 색 (예: "#F4EEE4"), 기본 auto')
    ap.add_argument("--only", nargs="*", choices=list(TARGETS))
    ap.add_argument("--out")
    a = ap.parse_args()

    src = pathlib.Path(a.src).resolve()
    is_img = src.suffix.lower() in IMAGE_EXT
    sw, sh, has_audio = probe(src)
    bg = detect_bg(src) if a.bg == "auto" else "0x" + a.bg.lstrip("#").upper()
    out = pathlib.Path(a.out) if a.out else src.parent / f"{src.stem}_멀티"
    out.mkdir(parents=True, exist_ok=True)

    made = {}
    for ratio in a.only or TARGETS:
        w, h = TARGETS[ratio]
        dst = out / f"{src.stem}_{ratio}{'.png' if is_img else '.mp4'}"
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src)]
        if is_img:
            cmd += ["-vf", vf_for(a.mode, w, h, bg), "-frames:v", "1", str(dst)]
        else:
            cmd += ["-filter_complex", "[0:v:0]" + vf_for(a.mode, w, h, bg) + "[v]",
                    "-map", "[v]", "-map", "0:a?",
                    "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
            cmd += (["-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"]) + [str(dst)]
        run(cmd)
        made[ratio] = dst.name
        print(f"  {ratio:5} {w}x{h}  → {dst.name}")

    lines = [f"# {src.name} 플랫폼별 사용 파일", "",
             f"원본 {sw}×{sh} · 방식 {a.mode}" + (f" · 여백색 #{bg[2:]}" if a.mode == "pad" else ""), "",
             "| 플랫폼 | 비율 | 파일 |", "|---|---|---|"]
    for name, ratio in PLATFORMS:
        if ratio in made:
            lines.append(f"| {name} | {ratio.replace('x', ':')} | {made[ratio]} |")
    (out / "플랫폼별_사용파일.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"완료: {out}")


if __name__ == "__main__":
    main()
