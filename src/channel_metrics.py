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
    if not isinstance(posts, list):
        data['posts'] = []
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
    streak_hits = [p for p in last3 if p['tier'] in ('HIT', 'BREAKOUT')]
    streak_signal = None
    if streak_hits:
        top_hit = max(streak_hits, key=lambda p: p['ratio'])
        fmt = top_hit.get('series_format') or 'default'
        streak_signal = (
            f"STREAK ACTIVE: '{fmt}' hit {top_hit['ratio']:.2f}x median ({top_hit['views']} vs {median_views:.0f}). "
            'Make your next 5 videos in this exact format family with fresh twists.'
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
            '--title "Example" --views 4500 --series-format "town-rule" --duration 68'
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
    p_log.add_argument('--series-format', required=True, help='Format lane key (e.g., town-rule, analog-tape)')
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
