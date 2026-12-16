---
status: template
---
# Channel Profile

Copy this file locally to `studio/Roblox Studio/Channel-Profile.md` (and keep structured metrics in `work/channel-profile.json`). Both stay ignored by Git so private channel links and analytics stay on your machine.

## Accounts

- **Brand Name:** `<Channel Name>`
- **TikTok:** `<https://www.tiktok.com/@handle>`
- **Instagram:** `<https://www.instagram.com/handle/>`
- **YouTube:** `<https://www.youtube.com/@handle>`

## Core Niche & Pillars

- **Primary niche:** `<e.g., 60-75s 3D rule-horror storytelling ("In this town, ...")>`
- **Secondary pillar / expansion:** `<e.g., PS1 low-poly analog horror tapes, regional folklore>`
- **Visual identity:** `<Avatar logo colors, thumbnail badge style, 3D rendering styles>`

## Recent Baseline Performance

| Platform | Date Checked | Followers / Subs | Top Performing Posts | Notes |
| --- | --- | --- | --- | --- |
| TikTok | YYYY-MM-DD | 0 | `<Title (views)>` | |
| Instagram | YYYY-MM-DD | 0 | `<Title (likes)>` | |
| YouTube | YYYY-MM-DD | 0 | `<Title (views)>` | |

## Recurring Hooks & CTAs That Fit

1. `<Opening hook pattern>`
2. `<Rule-based comment CTA>`

## Semantic ID Lane & Warm-Up Checklist

- **One-second channel format:** `<e.g., 65-90s first-person 3D horror stories starting with one town rule>`
- **Primary monetization lane:** `<TikTok 61s+ Creator Rewards + 8-10 min 16:9 YouTube Long-Form anthologies>`
- [ ] Account warmed up naturally for 2-3 days in target niche before first upload (new channels only).
- [ ] Every upload stays inside the same Semantic ID lane (no random off-niche posts).

## Median / 3x-Hit / Streak Tracker (`src/channel_metrics.py`)

Run `studio.cmd src/channel_metrics.py report` before pitching new episodes:
- **TikTok median ("Normal"):** `0` | **3x+ Hit threshold:** `0` | **Active streak format:** `<none>`
- **YouTube median ("Normal"):** `0` | **3x+ Hit threshold:** `0` | **Switch check (<20-30 posts w/ 0 hits?):** `<ok>`

## Cross-Platform & YPP Audit Checklist

- [ ] Verify identical series part numbering and cover titles across TikTok, IG, and YT.
- [ ] Proofread every platform title/caption for typos before uploading.
- [ ] Confirm TikTok uploads meet `>= 61s` (`src/check.py`) and YouTube Long-Form compilations meet `>= 8:00` (`src/compile_longform.py`).
- [ ] Replace generic auto sound labels by pairing clean `TikTok.mp4` with verified in-app sound searches.
- [ ] Before YPP application: audit main theme, most-viewed, newest, top watch-time videos, titles/thumbnails/descriptions, About section, and keep workflow proof archived locally.
