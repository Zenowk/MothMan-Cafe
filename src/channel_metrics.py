"""Track post performance, median baselines, 3x hits, streak signals, and monetization eligibility."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE = ROOT / 'work' / 'channel-profile.json'

VALID_PLATFORMS = ('tiktok', 'youtube', 'instagram')
VALID_KINDS = ('short', 'longform')


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load_profile(path: Path = DEFAULT_PROFILE) -> dict:
    if not path.exists():
        return {'version': 1, 'posts': []}
    raw = path.read_text(encoding='utf-8').strip()
    if not raw:
        return {'version': 1, 'posts': []}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f'Corrupt channel profile JSON at {path}')
    posts = data.get('posts')
    # `since` restarts the channel's story on a date. A sync downloads older posts again, and they stay out.
    since = str(data.get('since') or '')
    data['posts'] = [p for p in posts if str(p.get('date') or '9') >= since] if isinstance(posts, list) else []
    return data


def save_profile(data: dict, path: Path = DEFAULT_PROFILE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    return path


def log_post(
    *,
    platform: str,
    title: str,
    views: int,
    series_format: str,
    duration: float = 0.0,
    kind: str = 'short',
    post_date: str = '',
    slug: str = '',
    profile_path: Path = DEFAULT_PROFILE,
) -> tuple[dict, Path]:
    data = load_profile(profile_path)
    posts: list[dict] = list(data.get('posts') or [])
    clean_date = (post_date or date.today().isoformat()).strip()
    entry = {
        'platform': platform,
        'kind': kind,
        'title': title.strip(),
        'slug': slug.strip(),
        'views': int(views),
        'series_format': series_format.strip(),
        'duration': round(float(duration), 2),
        'date': clean_date,
        'updated_at': _now_iso(),
    }

    # Upsert by (platform, title) or non-empty (platform, slug)
    replaced = False
    for i, prev in enumerate(posts):
        same_title = prev.get('platform') == platform and prev.get('title') == entry['title']
        same_slug = bool(entry['slug']) and prev.get('platform') == platform and prev.get('slug') == entry['slug']
        if same_title or same_slug:
            posts[i] = entry
            replaced = True
            break
    if not replaced:
        posts.append(entry)

    posts.sort(key=lambda p: (str(p.get('date', '')), str(p.get('updated_at', ''))))
    data['posts'] = posts
    saved = save_profile(data, profile_path)
    return entry, saved


def _classify(views: int, median_views: float) -> str:
    if median_views <= 0:
        return 'NORMAL'
    ratio = views / median_views
    if ratio >= 5.0:
        return 'BREAKOUT'
    if ratio >= 3.0:
        return 'HIT'
    if ratio < 0.5:
        return 'LOW'
    return 'NORMAL'


def analyze_platform(posts: list[dict], platform: str, *, window: int = 20) -> dict:
    scoped = [p for p in posts if p.get('platform') == platform]
    scoped.sort(key=lambda p: (str(p.get('date', '')), str(p.get('updated_at', ''))))
    recent = scoped[-window:] if window > 0 else scoped

    views_list = [int(p.get('views', 0)) for p in recent]
    median_views = float(statistics.median(views_list)) if views_list else 0.0

    classified: list[dict] = []
    for p in scoped:
        v = int(p.get('views', 0))
        ratio = round(v / median_views, 2) if median_views > 0 else 0.0
        classified.append({
            **p,
            'ratio': ratio,
            'tier': _classify(v, median_views),
        })

    recent_classified = classified[-window:] if window > 0 else classified
    last3 = classified[-3:]
    # Three times the median of a handful of posts is luck, so nothing is called a streak before ten.
    streak_hits = [p for p in last3 if p['tier'] in ('HIT', 'BREAKOUT')] if len(scoped) >= 10 else []
    streak_signal = None
    if streak_hits:
        top_hit = max(streak_hits, key=lambda p: p['ratio'])
        fmt = top_hit.get('series_format') or 'default'
        streak_signal = (
            f"STREAK ACTIVE: '{fmt}' hit {top_hit['ratio']:.2f}x median ({top_hit['views']} vs {median_views:.0f}). "
            'Try a follow-up with the same kind of joke and a new cast, place, cause and payoff.'
        )

    # Check format switch signal across all logged posts on this platform
    by_format: dict[str, list[dict]] = {}
    for p in classified:
        fmt = (p.get('series_format') or 'default').strip()
        by_format.setdefault(fmt, []).append(p)
    switch_signals: list[str] = []
    for fmt, items in sorted(by_format.items()):
        hits = [x for x in items if x['tier'] in ('HIT', 'BREAKOUT')]
        if len(items) >= 20 and not hits:
            switch_signals.append(
                f"SWITCH SIGNAL: '{fmt}' has {len(items)} posts on {platform} with 0 hits >=3x median. "
                'Pivot format or core hook instead of tweaking upload times or hashtags.'
            )

    monetization = {}
    if platform == 'tiktok':
        timed = [p for p in scoped if float(p.get('duration', 0)) > 0]
        eligible = [p for p in timed if float(p.get('duration', 0)) >= 61.0]
        monetization = {
            'timed_posts': len(timed),
            'creator_rewards_61s_plus': len(eligible),
        }
    elif platform == 'youtube':
        longforms = [p for p in scoped if p.get('kind') == 'longform' or float(p.get('duration', 0)) >= 480.0]
        midroll = [p for p in longforms if float(p.get('duration', 0)) >= 480.0]
        monetization = {
            'longform_count': len(longforms),
            'midroll_8min_plus': len(midroll),
        }

    return {
        'platform': platform,
        'total_posts': len(scoped),
        'window_posts': len(recent),
        'median_views': round(median_views, 1),
        'hit_count_window': sum(1 for p in recent_classified if p['tier'] in ('HIT', 'BREAKOUT')),
        'streak_signal': streak_signal,
        'switch_signals': switch_signals,
        'monetization': monetization,
        'recent': list(reversed(recent_classified)),
    }


def log_follower_snapshot(
    platform: str,
    followers: int,
    *,
    snapshot_date: str = '',
    likes_total: int = 0,
    video_count: int = 0,
    profile_path: Path = DEFAULT_PROFILE,
) -> dict:
    """Upsert a daily follower count snapshot for a platform in work/channel-profile.json."""
    plat = platform.strip().lower()
    if plat not in VALID_PLATFORMS:
        raise ValueError(f'Unsupported platform {platform!r}; choose from {", ".join(VALID_PLATFORMS)}')
    day = (snapshot_date or date.today().isoformat()).strip()[:10]
    data = load_profile(profile_path)
    hist_map = data.get('follower_history')
    if not isinstance(hist_map, dict):
        hist_map = {}
    rows = list(hist_map.get(plat) or [])
    entry = {
        'date': day,
        'followers': max(0, int(followers)),
        'likes_total': max(0, int(likes_total)),
        'video_count': max(0, int(video_count)),
        'updated_at': _now_iso(),
    }
    replaced = False
    for i, row in enumerate(rows):
        if str(row.get('date') or '')[:10] == day:
            # Preserve non-zero likes/video_count if a CSV row omits them
            if not entry['likes_total'] and row.get('likes_total'):
                entry['likes_total'] = int(row['likes_total'])
            if not entry['video_count'] and row.get('video_count'):
                entry['video_count'] = int(row['video_count'])
            rows[i] = entry
            replaced = True
            break
    if not replaced:
        rows.append(entry)
    rows.sort(key=lambda r: str(r.get('date') or ''))
    hist_map[plat] = rows[-365:]
    data['follower_history'] = hist_map
    save_profile(data, profile_path)
    return entry


def summarize_followers(data: dict) -> dict:
    """Compute current followers, net daily, 7-day net, and 30-day net per platform."""
    hist_map = data.get('follower_history')
    if not isinstance(hist_map, dict):
        return {}
    out: dict = {}
    for plat, raw_rows in hist_map.items():
        if not isinstance(raw_rows, list) or not raw_rows:
            continue
        rows = sorted(
            [r for r in raw_rows if isinstance(r, dict) and r.get('date')],
            key=lambda r: str(r.get('date') or ''),
        )
        if not rows:
            continue
        history = []
        prev_val = None
        for r in rows:
            cur_val = int(r.get('followers', 0))
            net = (cur_val - prev_val) if prev_val is not None else 0
            history.append({'date': str(r.get('date'))[:10], 'followers': cur_val, 'net': net})
            prev_val = cur_val
        latest = rows[-1]
        cur_f = int(latest.get('followers', 0))
        net_daily = (cur_f - int(rows[-2].get('followers', cur_f))) if len(rows) >= 2 else 0
        try:
            latest_dt = date.fromisoformat(str(latest.get('date'))[:10])
        except ValueError:
            latest_dt = date.today()

        def _delta_by_index(days: int) -> int:
            if len(rows) < 2:
                return 0
            try:
                cutoff_ord = latest_dt.toordinal() - days
            except Exception:
                return cur_f - int(rows[0].get('followers', cur_f))
            ref = rows[0]
            for r in rows:
                try:
                    if date.fromisoformat(str(r.get('date'))[:10]).toordinal() <= cutoff_ord:
                        ref = r
                    else:
                        break
                except ValueError:
                    continue
            return cur_f - int(ref.get('followers', cur_f))

        out[plat] = {
            'current': cur_f,
            'net_daily': net_daily,
            'net_7d': _delta_by_index(7),
            'net_30d': _delta_by_index(30),
            'likes_total': int(latest.get('likes_total', 0)),
            'video_count': int(latest.get('video_count', 0)),
            'updated_at': str(latest.get('updated_at') or ''),
            'days_tracked': len(rows),
            'history': list(reversed(history[-14:])),
        }
    return out


def generate_report(data: dict, *, platform: str = 'all', window: int = 20) -> dict:
    posts = list(data.get('posts') or [])
    targets = VALID_PLATFORMS if platform == 'all' else (platform,)
    platforms = {}
    for p in targets:
        rep = analyze_platform(posts, p, window=window)
        if rep['total_posts'] > 0 or platform != 'all':
            platforms[p] = rep
    return {
        'window': window,
        'total_logged': len(posts),
        'platforms': platforms,
        'followers': summarize_followers(data),
        'ypp_note': (
            'Feb 1, 2027 YPP reminder: new channels need 8,000 watch hours (long-form) or 20M Shorts views (90d), '
            'and existing channels need 10M Shorts views / 90d to retain Shorts ad revenue; 8+ min 16:9 YouTube '
            'anthologies build durable watch hours without the Shorts cliff.'
        ),
    }


def _print_report(report: dict) -> None:
    if not report['platforms']:
        print('No posts logged yet in channel profile.')
        print(
            'Log one with: studio.cmd src/channel_metrics.py log --platform tiktok '
            '--title "Example" --views 4500 --series-format "skit" --duration 68'
        )
        return

    for plat, info in report['platforms'].items():
        print(f"=== {plat.upper()} (last {info['window_posts']} of {info['total_posts']} logged) ===")
        print(
            f"Median ('Normal'): {info['median_views']:.0f} views  |  "
            f"3x+ Hits in window: {info['hit_count_window']}"
        )
        if info['monetization']:
            if plat == 'tiktok':
                m = info['monetization']
                print(f"TikTok 61s+ Creator Rewards ready: {m['creator_rewards_61s_plus']}/{m['timed_posts']} timed posts")
            elif plat == 'youtube':
                m = info['monetization']
                print(f"YouTube 8+ min Mid-Roll eligible: {m['midroll_8min_plus']} ({m['longform_count']} long-form logged)")
        if info['streak_signal']:
            print(info['streak_signal'])
        for msg in info['switch_signals']:
            print(msg)
        if info['recent']:
            print('  DATE        TIER      RATIO  VIEWS     FORMAT          TITLE')
            for item in info['recent'][:10]:
                fmt = (item.get('series_format') or '-')[:14]
                title = (item.get('title') or '')[:38]
                print(
                    f"  {item.get('date', ''):10}  {item['tier']:8}  "
                    f"{item['ratio']:4.2f}x  {int(item.get('views', 0)):<8}  {fmt:14}  {title}"
                )
        print()
    print(report['ypp_note'])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=DEFAULT_PROFILE, help='Override channel-profile.json path')
    sub = parser.add_subparsers(dest='command')

    p_log = sub.add_parser('log', help='Log or update a published post')
    p_log.add_argument('--platform', required=True, choices=VALID_PLATFORMS, help='Platform name')
    p_log.add_argument('--title', required=True, help='Post title or hook summary')
    p_log.add_argument('--views', required=True, type=int, help='Current view count')
    p_log.add_argument('--series-format', required=True, help='Format lane key (e.g., skit, horror-comedy)')
    p_log.add_argument('--duration', type=float, default=0.0, help='Duration in seconds')
    p_log.add_argument('--kind', choices=VALID_KINDS, default='short', help='short or longform')
    p_log.add_argument('--date', default='', help='Publish date YYYY-MM-DD (default today)')
    p_log.add_argument('--slug', default='', help='Optional episode slug')

    p_rep = sub.add_parser('report', help='Compute median baseline, hits, streaks, and format signals')
    p_rep.add_argument('--platform', default='all', choices=('all', *VALID_PLATFORMS), help='Filter platform')
    p_rep.add_argument('--window', type=int, default=20, help='Recent post window for median (default 20)')
    p_rep.add_argument('--json', action='store_true', dest='as_json', help='Print JSON report')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or 'report'

    if cmd == 'log':
        entry, saved = log_post(
            platform=args.platform,
            title=args.title,
            views=args.views,
            series_format=args.series_format,
            duration=args.duration,
            kind=args.kind,
            post_date=args.date,
            slug=args.slug,
            profile_path=args.profile,
        )
        print(f"Logged [{entry['platform']}] '{entry['title']}' ({entry['views']} views) -> {saved}")
        return 0

    data = load_profile(args.profile)
    platform = getattr(args, 'platform', 'all')
    window = getattr(args, 'window', 20)
    report = generate_report(data, platform=platform, window=window)
    if getattr(args, 'as_json', False):
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
