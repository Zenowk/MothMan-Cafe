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

- **Primary niche:** `<one sentence: what every video is>`
- **Secondary pillar / expansion:** `<optional second kind of video>`
- **Visual identity:** `<Avatar logo colors, thumbnail badge style, 3D rendering styles>`

## Recent Baseline Performance

| Platform | Date Checked | Followers / Subs | Top Performing Posts | Notes |
| --- | --- | --- | --- | --- |
| TikTok | YYYY-MM-DD | 0 | `<Title (views)>` | |
| Instagram | YYYY-MM-DD | 0 | `<Title (likes)>` | |
| YouTube | YYYY-MM-DD | 0 | `<Title (views)>` | |

## Recurring Hooks & CTAs That Fit

1. `<Opening hook pattern>`
2. `<Comment question>`

## Results (`src/channel_metrics.py`)

- **Start date:** `since` in `work/channel-profile.json`. Earlier posts do not count as evidence.
- **Posts so far:** `0`. Under ten, it is too early to call anything a pattern.
- **What a stranger recognizes in one second:** `<the look and the kind of joke>`

## Cross-Platform & YPP Audit Checklist

- [ ] Verify identical series part numbering and cover titles across TikTok, IG, and YT.
- [ ] Proofread every platform title/caption for typos before uploading.
- [ ] Confirm TikTok uploads meet `>= 61s` (`src/check.py`) and YouTube Long-Form compilations meet `>= 8:00` (`src/compile_longform.py`).
- [ ] Replace generic auto sound labels by pairing clean `TikTok.mp4` with verified in-app sound searches.
- [ ] Before YPP application: audit main theme, most-viewed, newest, top watch-time videos, titles/thumbnails/descriptions, About section, and keep workflow proof archived locally.
