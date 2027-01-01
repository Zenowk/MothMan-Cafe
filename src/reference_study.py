"""Collect public TikTok evidence for private review. Keep downloaded media out of releases.

    reference_study.py URL [URL ...]          save a video, its frames, captions and comments
    reference_study.py measure [POST|FILE]    measure every listed reference, or only the ones named
    reference_study.py compare CUT            one of our cuts beside the references, and its three largest gaps
    reference_study.py strip POST|FILE START END    one moment as a sheet of numbered frames, and how the picture moved. --wide 600 shows faces and materials

Measures are hints, not a gate."""
import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "work" / "reference-cache"
REFERENCES = ROOT / "work" / "loop" / "references.json"
VERSION = 1                         # raise it when a measure changes, so saved ones are measured again
RATE, WIDE, HIGH = 12, 90, 160      # sampled frames a second, and their size
MOVED = 10                          # a pixel moved when its brightness changed this much of 255 in one sample
STILL, HOLD = 1.5, .5               # under this percent of the picture moving, for this many seconds, is a hold
PAUSE = .3                          # seconds without words
# name: (label, the word in a reference's "take" that lets it count, group). Each group names at most one gap.
MEASURES = {
    "first_cut": ("seconds to the first cut", "hook", "opening"),
    "cuts_per_minute": ("cuts per minute", "timing", "cutting"),
    "shot_median": ("middle shot length, seconds", "timing", "cutting"),
    "shot_longest": ("longest shot, seconds", "timing", "cutting"),
    "moving": ("picture moving each sample, percent", "acting", "motion"),
    "held": ("time the picture holds still, percent", "acting", "motion"),
    "brightness": ("brightness, percent", "models", "brightness"),
    "contrast": ("contrast, percent", "models", "contrast"),
    "colour": ("colour strength, percent", "models", "colour"),
    "words_per_minute": ("words per minute", "voices", "speech"),
    "pauses_per_minute": ("pauses per minute", "voices", "speech"),
    "pause_longest": ("longest pause, seconds", "voices", "speech"),
    "loudness": ("loudness, LUFS", "sound", "loudness"),
    "loudness_range": ("loudness range, LU", "sound", "loudness"),
}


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
            (folder / "measured.json").unlink(missing_ok=True)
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


def sampled(path):
    """Small frames at a steady rate, as one array: frame, row, column, colour."""
    run = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(path), "-an", "-vf",
                          f"fps={RATE},scale={WIDE}:{HIGH}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, timeout=300)
    if run.returncode or not run.stdout:
        raise ValueError(f"No picture could be read from {path}")
    return np.frombuffer(run.stdout, np.uint8).reshape(-1, HIGH, WIDE, 3)


def trimmed(frames):
    """The picture without black bars, which would count as dark and still. Sides stay a multiple of ten for find_cuts."""
    picture = frames
    for axis, other in ((1, 2), (2, 1)):
        lit = np.flatnonzero(np.median(frames.mean((other, 3)), axis=0) > 4)
        if len(lit) >= 30:
            first, size = lit[0], (lit[-1] + 1 - lit[0]) // 10 * 10
            first += (lit[-1] + 1 - lit[0] - size) // 2
            picture = picture.take(range(first, first + size), axis=axis)
    return picture


def find_cuts(frames):
    """Sample numbers where a new shot starts. A flash that returns to the same picture is not a cut."""
    small = frames.reshape(len(frames), frames.shape[1] // 10, 10, frames.shape[2] // 10, 10, 3).mean((2, 4))

    def apart(a, b):
        return float(np.abs(small[a] - small[b]).mean())
    step = np.array([0.] + [apart(i - 1, i) for i in range(1, len(small))])
    cuts = []
    for i in range(1, len(step)):
        near = np.r_[step[max(1, i - 4):i], step[i + 1:i + 5]]
        change = np.abs(small[i] - small[i - 1]).mean(2)
        share = (change > .2 * (1 + np.maximum(small[i], small[i - 1]).mean(2))).mean()
        if share < .5 and (change > 12).mean() < .8:        # an arm or a head moved, and the room stayed
            continue
        if step[i] < 6 or step[i] < 2.5 * (np.median(near) if len(near) else 0) or step[i] < near.max(initial=0) * .6:
            continue
        back = [apart(i - 1, j) for j in (i + 1, i + 2) if j < len(small)] + [apart(j, i) for j in (i - 2, i - 3) if j >= 0]
        if min(back, default=step[i]) < .4 * step[i] or cuts and i - cuts[-1] < 3:
            continue
        cuts.append(i)
    return cuts


def loudness(path):
    """Loudness for each tenth of a second, then for the whole video, and its range. None without sound."""
    run = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128",
                          "-f", "null", "-"], capture_output=True, timeout=300)
    text = run.stderr.decode("utf-8", "replace")
    moments = [float(m) for m in re.findall(r"\bM:\s*(-?[\d.]+|nan|-inf)", text)]
    if run.returncode or not moments:
        return None
    whole = text.rpartition("Summary:")[2]
    total, spread = (float(re.search(rf"\b{key}:\s*(-?[\d.]+)", whole)[1]) for key in ("I", "LRA"))
    return [max(-70., m) if m == m else -70. for m in moments], total, spread


def spoken(vtt):
    """[start, end, words] from a WEBVTT text."""
    def clock(t):
        return sum(float(n) * 60 ** i for i, n in enumerate(reversed(t.replace(",", ".").split(":"))))
    found = re.findall(r"([\d:.,]+)[ \t]*-->[ \t]*([\d:.,]+)[^\n]*\n(.*?)(?=\n\s*\n|\Z)", vtt.replace("\r", ""), re.S)
    return [[clock(a), clock(b), words] for a, b, words in found]


def own_captions(path):
    """The timed words of one of our cuts, found through its manifest or its folder name."""
    manifest = path.parent / "manifest.json"
    slug = json.loads(manifest.read_text(encoding="utf-8")).get("id") if manifest.is_file() else path.parent.name
    saved = ROOT / "work" / "audio" / str(slug) / "captions.json"
    return json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else None


def count_words(text):
    """Sounds in brackets are not words."""
    return len(re.findall(r"[^\W_]+(?:['\u2019][^\W_]+)*", re.sub(r"[\[(].*?[\])]|<[^>]*>", " ", text)))


def speech(cues, length):
    """Words per minute of video, and the pauses between the first word and the last."""
    cues = sorted((start, end, count_words(text)) for start, end, text in cues or [] if count_words(text))
    if not cues:
        return {"words_per_minute": None, "pauses_per_minute": None, "pause_longest": None, "pauses": None}
    pauses, heard = [], cues[0][1]
    for start, end, _ in cues[1:]:
        if start - heard >= PAUSE:
            pauses.append([round(heard, 2), round(start, 2)])
        heard = max(heard, end)
    return {"words_per_minute": round(sum(c[2] for c in cues) * 60 / length, 1),
            "pauses_per_minute": round(len(pauses) * 60 / length, 1),
            "pause_longest": round(max((b - a for a, b in pauses), default=0), 2), "pauses": pauses}


def by_second(values, rate):
    return [round(float(np.mean(values[i:i + rate])), 1) for i in range(0, len(values), rate)]


def measure(path, cues=None):
    """Every measure of one video. The times of cuts, holds and pauses and the by_second lists say where to look."""
    frames = trimmed(sampled(path))
    length = len(frames) / RATE
    cuts = find_cuts(frames)
    edges = [0, *cuts, len(frames)]
    shots = [(b - a) / RATE for a, b in zip(edges, edges[1:])]
    rgb = frames.astype(np.float32)
    light = rgb @ np.array([.2126, .7152, .0722], np.float32)
    moved = (np.abs(np.diff(light, axis=0)) > MOVED).mean((1, 2)) * 100      # moved[i] is sample i to i + 1
    within = np.ones(len(moved), bool)
    within[[c - 1 for c in cuts]] = False                                     # a cut is not movement
    holds, start = [], None
    for i in range(len(moved) + 1):
        quiet = i < len(moved) and within[i] and moved[i] < STILL
        if quiet and start is None:
            start = i
        if not quiet and start is not None:
            if i - start >= HOLD * RATE:
                holds.append([round(start / RATE, 2), round(i / RATE, 2)])
            start = None
    sound = loudness(path)
    return {
        "version": VERSION, "duration": round(length, 2),
        "first_cut": round(shots[0], 2) if cuts else None, "cuts_per_minute": round(len(cuts) * 60 / length, 1),
        "shot_median": round(float(np.median(shots)), 2), "shot_longest": round(max(shots), 2),
        "moving": round(float(moved[within].mean()), 1) if within.any() else 0.,
        "held": round(sum(b - a for a, b in holds) * 100 / length, 1),
        "brightness": round(float(light.mean()) / 2.55, 1),
        "contrast": round(float(light.std((1, 2)).mean()) / 2.55, 1),
        "colour": round(float((rgb.max(3) - rgb.min(3)).mean()) / 2.55, 1),
        **speech(cues, length),
        "loudness": sound and sound[1], "loudness_range": sound and sound[2],
        "cuts": [round(c / RATE, 2) for c in cuts], "shots": [round(s, 2) for s in shots], "holds": holds,
        "moving_by_second": by_second(np.where(within, moved, 0), RATE),
        "brightness_by_second": by_second(light.mean((1, 2)) / 2.55, RATE),
        "loudness_by_second": sound and by_second(sound[0], 10),
    }


def measure_reference(post, again=False):
    """Measure a saved reference once and keep the result beside it."""
    folder = CACHE / post
    saved = folder / "measured.json"
    if saved.is_file() and not again:
        old = json.loads(saved.read_text(encoding="utf-8"))
        if old.get("version") == VERSION:
            return old
    evidence = folder / "evidence.json"
    captions = json.loads(evidence.read_text(encoding="utf-8")).get("captions") if evidence.is_file() else None
    result = measure(folder / "source.mp4", spoken(captions or ""))
    saved.write_text(json.dumps(result), encoding="utf-8")
    return result


def gaps(ours, references):
    """Rows of (name, ours, low, middle, high, how far off), largest gap first. references: [(take, measures)]."""
    rows = []
    for name, (_, needs, _) in MEASURES.items():
        values = [m[name] for take, m in references
                  if needs in take.lower().partition("not ")[0] and m.get(name) is not None]
        if ours.get(name) is None or not values:
            continue
        low, q1, middle, q3, high = (float(v) for v in np.percentile(values, [0, 25, 50, 75, 100]))
        spread = max(q3 - q1, .1 * abs(middle), .1)         # references that all agree do not make a tiny gap huge
        rows.append((name, ours[name], low, middle, high, abs(ours[name] - middle) / spread))
    return sorted(rows, key=lambda r: -r[5])


def largest(rows, count=3):
    """The largest gaps, one for each group, so three names are three different problems."""
    best = {}
    for row in rows:
        best.setdefault(MEASURES[row[0]][2], row)
    return list(best.values())[:count]


def compare(path):
    listed = json.loads(REFERENCES.read_text(encoding="utf-8"))
    saved = [(r["take"], measure_reference(r["id"])) for r in listed if (CACHE / r["id"] / "source.mp4").is_file()]
    if not saved:
        raise ValueError("No saved references to compare with")
    rows = gaps(measure(path, own_captions(path)), saved)
    print(f"{path} beside {len(saved)} references. Hints, not a gate.\n")
    print(f"{'':40}{'ours':>8}{'low':>8}{'middle':>8}{'high':>8}")
    for name, (label, _, _) in MEASURES.items():
        row = next((r for r in rows if r[0] == name), None)
        if row:
            print(f"{label:40}" + "".join(f"{v:8.1f}" for v in row[1:5]) + ("" if row[2] <= row[1] <= row[4] else "  outside"))
        else:
            print(f"{label:40}{'unknown':>8}")
    print("\nLargest gaps:")
    for n, (name, value, low, middle, high, _) in enumerate(largest(rows), 1):
        print(f"{n}. {MEASURES[name][0]}: {value:.1f}, references {low:.1f} to {high:.1f}, middle {middle:.1f}")
    return rows


def travel(frames):
    """Each frame beside the one before: percent of the picture that moved, then how far it slid right and down, in percent of its width.

    The slide is the one that fits most of the picture, so a limb is not a camera move. A whip pan is too far to measure."""
    light = frames.astype(np.float32).mean(3)
    high, wide = light.shape[1:]
    rows = [(0., 0., 0.)]
    for a, b in zip(light, light[1:]):
        both = np.fft.rfft2(b - b.mean()) * np.conj(np.fft.rfft2(a - a.mean()))
        fit = np.fft.irfft2(both / (np.abs(both) + 1.), a.shape)
        y, x = (int(v) for v in np.unravel_index(fit.argmax(), fit.shape))
        x, y = x - wide * (x > wide // 2), y - high * (y > high // 2)
        rows.append((round(float((np.abs(a - b) > MOVED).mean() * 100), 1), round(x * 100 / wide, 1), round(y * 100 / wide, 1)))
    return rows


def strip(path, start, end, rate=10, wide=180):
    """Every frame from start to end on one sheet beside the video, with its number and time. A `wide` of 600 shows faces and cloth. Returns the sheet and the rows of `travel`."""
    if not 0 <= start < end or not 1 <= rate <= 60 or (end - start) * rate > 120:
        raise ValueError("Give a start before the end, 1 to 60 frames a second, and at most 120 frames")
    if not 90 <= wide <= 900:
        raise ValueError("Frames can be 90 to 900 pixels wide")
    high, across = round(wide * 16 / 9), 1800 // wide
    run = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-ss", str(start), "-t", str(end - start), "-i", str(path), "-an",
                          "-vf", f"fps={rate},scale={wide}:{high}:force_original_aspect_ratio=decrease,pad={wide}:{high}:(ow-iw)/2:(oh-ih)/2",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=120)
    if run.returncode or not run.stdout:
        raise ValueError(f"No picture could be read from {path} at {start}")
    frames = np.frombuffer(run.stdout, np.uint8).reshape(-1, high, wide, 3)
    sheet = Image.new("RGB", (across * wide, (len(frames) + across - 1) // across * (high + 14)))
    for n, frame in enumerate(frames):
        x, y = n % across * wide, n // across * (high + 14)
        sheet.paste(Image.fromarray(frame), (x, y + 14))
        ImageDraw.Draw(sheet).text((x + 3, y + 1), f"{n}   {start + n / rate:.2f}s", fill="white")
    out = path.parent / f"strip-{start:g}-{end:g}-{rate}{'' if wide == 180 else f'-{wide}'}.jpg"
    sheet.save(out, quality=88)
    return out, travel(frames)


def measuring(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    one = jobs.add_parser("measure")
    one.add_argument("videos", nargs="*", help="Post ids or video files. Default: every reference in the list")
    one.add_argument("--again", action="store_true", help="Measure saved references again")
    jobs.add_parser("compare").add_argument("cut")
    run = jobs.add_parser("strip")
    run.add_argument("video", help="A post id or a video file")
    run.add_argument("start", type=float)
    run.add_argument("end", type=float)
    run.add_argument("--rate", type=int, default=10, help="Frames a second")
    run.add_argument("--wide", type=int, default=180, help="Pixels across each frame. 600 shows faces and materials")
    args = parser.parse_args(argv)
    if args.job == "strip":
        video = CACHE / args.video / "source.mp4" if re.fullmatch(r"\d{15,22}", args.video) else Path(args.video)
        try:
            out, rows = strip(video, args.start, args.end, args.rate, args.wide)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            print("Could not make a strip of", video, exc)
            return 1
        print(f"{out}\nframe: percent moved, slide right, slide down")
        print("  ".join(f"{n}: {m:g} {x:g} {y:g}" for n, (m, x, y) in enumerate(rows)))
        return 0
    if args.job == "compare":
        videos = [args.cut]
    else:
        videos = args.videos or [r["id"] for r in json.loads(REFERENCES.read_text(encoding="utf-8"))]
    failed = False
    for video in videos:
        try:
            if args.job == "compare":
                compare(Path(video))
                continue
            found = (measure_reference(video, args.again) if re.fullmatch(r"\d{15,22}", video)
                     else measure(Path(video), own_captions(Path(video))))
            print(video, *(f"{name}={found[name]}" for name in MEASURES))
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            failed = True
            print("Could not measure", video, exc)
    return int(failed)


def main():
    if sys.argv[1:2] in (["measure"], ["compare"], ["strip"]):
        return measuring(sys.argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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
