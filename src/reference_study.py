"""Collect public TikTok evidence for private review. Keep downloaded media out of releases."""
import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

import imageio_ffmpeg
from PIL import Image, ImageDraw

CACHE = Path(__file__).resolve().parents[1] / "work" / "reference-cache"


def canonical(url):
    match = re.fullmatch(r"https://(?:www\.)?tiktok\.com/(@[\w.]+)/video/(\d{15,22})/?(?:[?#].*)?", url)
    if not match:
        raise ValueError("Expected a public TikTok post URL")
    return "https://www.tiktok.com/" + match[1] + "/video/" + match[2], match[2]


def fetch(url, redirects=3):
    host = urlsplit(url).hostname or ""
    if not host.endswith((".tiktok.com", ".tiktokcdn.com", ".tiktokcdn-us.com")):
        raise ValueError("Unexpected media host")
    result = subprocess.run(["curl", "-q", "--proto", "=https", "--fail", "--silent",
                             "--max-time", "65", "--max-filesize", "150000000",
                             "-w", "\n%{redirect_url}", "-e", "https://www.tiktok.com/", url], capture_output=True)
    if result.returncode:
        raise ValueError(f"Request failed on {host} (curl {result.returncode})")
    data, _, location = result.stdout.rpartition(b"\n")
    if location:
        if not redirects:
            raise ValueError("Too many redirects")
        return fetch(location.decode(), redirects - 1)
    return data


def parse_page(page, post):
    tag = re.search(rb'id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', page, re.S)
    if not tag:
        raise ValueError("No public video data. Check the post in a browser or use a supplied file.")
    item = json.loads(tag[1])["__DEFAULT_SCOPE__"]["webapp.video-detail"]["itemInfo"]["itemStruct"]
    if item["id"] != post:
        raise ValueError("Wrong post returned")
    return item


def sources(video):
    streams = sorted(video.get("bitrateInfo", []), key=lambda b: not b.get("GearName", "").startswith("normal"))
    urls = [u for b in streams for u in b["PlayAddr"]["UrlList"]]
    urls.extend(video.get("PlayAddrStruct", {}).get("UrlList", []))
    urls.append(video.get("playAddr"))
    return sorted(dict.fromkeys(filter(None, urls)), key=lambda u: urlsplit(u).hostname != "www.tiktok.com")


def comments(raw, post):
    return [{"text": c["text"], "likes": c.get("digg_count")} for c in json.loads(raw).get("comments") or []
            if str(c.get("aweme_id")) == post and c.get("text")]


def decode(path, seconds, audio=False):
    opts = (["-t", "1", "-vn", "-f", "s16le", "-ac", "1", "-ar", "8000"] if audio else
            ["-frames:v", "1", "-vf", "scale=180:320:force_original_aspect_ratio=decrease,pad=180:320:(ow-iw)/2:(oh-ih)/2",
             "-f", "image2pipe", "-vcodec", "png"])
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-ss", str(seconds),
                           "-i", str(path), *opts, "-"], capture_output=True, timeout=25).stdout


def collect(url, scope):
    url, post = canonical(url)
    folder = CACHE / post
    folder.mkdir(parents=True, exist_ok=True)
    evidence = folder / "evidence.json"
    if evidence.exists() and json.loads(evidence.read_text(encoding="utf-8")).get("scope") == "exclude-art":
        scope = "exclude-art"
    item = parse_page(fetch(url), post)
    v = item["video"]
    length = float(v["duration"])
    if length <= 0:
        raise ValueError("Missing duration")
    target = folder / "source.mp4"
    temp = folder / "candidate.mp4"
    sound = found = False
    for link in sources(v):
        try:
            temp.write_bytes(fetch(link))
            if not decode(temp, 0) or not decode(temp, max(0, length - 1)):
                continue
            sound = bool(decode(temp, 0, True))
            temp.replace(target)
            found = True
            if sound:
                break
        except (ValueError, subprocess.TimeoutExpired):
            continue
        finally:
            temp.unlink(missing_ok=True)
    else:
        if not found:
            raise ValueError("No decodable video. Try the public player or a supplied copy.")
    times = sorted({round(min(max(0, length - .5), t), 2) for t in
                    [0, .5, 1, 2, 3, 4, 5, 8, length*.25, length*.5, length*.75, length-4, length-1]})
    sheet = Image.new("RGB", (900, 340*((len(times)+4)//5)))
    for n, t in enumerate(times):
        x, y = n%5*180, n//5*340
        sheet.paste(Image.open(io.BytesIO(decode(target, t))), (x, y))
        ImageDraw.Draw(sheet).text((x, y+320), f"{t}s")
    sheet.save(folder / "frames.jpg", quality=92)
    sample, captions = [], None
    try:
        sample = comments(fetch(f"https://www.tiktok.com/api/comment/list/?aid=1988&aweme_id={post}&count=30&cursor=0"), post)
    except (ValueError, KeyError, TypeError):
        pass
    for track in v.get("subtitleInfos") or []:
        try:
            data = fetch(track["Url"]).decode("utf-8-sig")
            if "-->" in data:
                captions = data
                break
        except (ValueError, KeyError):
            continue
    report = dict(url=url, collected=datetime.now(timezone.utc).isoformat(), scope=scope,
                  views=item.get("stats", {}).get("playCount") or None, duration=length,
                  frames=times, audio_decoded=sound, captions=captions, comments=sample,
                  review="unreviewed", missing=[k for k, ok in
                  (("audio", sound), ("captions", captions), ("comments", sample)) if not ok])
    evidence.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(post, folder, "comments", len(sample), "missing", report["missing"], "unreviewed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--no-art", action="store_true", help="Exclude design and art style from transfer")
    args = parser.parse_args()
    failed = False
    for url in args.urls:
        try:
            collect(url, "exclude-art" if args.no_art else "general")
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
            failed = True
            print("Reference unavailable:", exc)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
