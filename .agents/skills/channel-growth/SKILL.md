---
name: channel-growth
description: Audit a creator's TikTok, Instagram, and YouTube Shorts channels to identify winning niche patterns, fix cross-platform consistency gaps, generate 3-5 spoken and muted visual hooks, look up matching trending or atmospheric sounds, and draft ready-to-paste upload descriptions, hashtags, and CTAs. Use whenever preparing uploads, analyzing channel direction, or refreshing upload metadata.
---

# Channel Growth, Hooks, Sounds, and Descriptions

Use local creator context (when present) to align every hook, sound choice, cover, and platform description with what actually performs across the creator's channels. Keep channel handles, account metrics, and private analytics strictly local inside `studio/Roblox Studio/Channel-Profile.md` and `work/channel-profile.json`.

## 1. Load or refresh creator profile

1. Read `studio/Roblox Studio/Channel-Profile.md` and `work/channel-profile.json` first if they exist.
2. If neither file exists yet (or the user asks for a live refresh), copy `templates/channel-profile.md` to `studio/Roblox Studio/Channel-Profile.md`, inspect the user's TikTok, Instagram, and YouTube links once via browser research (never bypass login walls or CAPTCHAs), and record:
   - Platform handles, bio, follower/view baseline, and brand visual identity (avatar emblem, color palette, thumbnail layout).
   - Recent posts per platform (title, views/likes, caption pattern, hashtags, audio attribution).
   - Recurring winning formats (e.g., serialized rules vs standalone folklore vs analog horror).
   - Quick cross-platform fixes (title typos, mismatched covers across apps, missing platform cross-links, generic `"original sound"` labels).

## 2. Diagnose winning patterns and gaps

Group recent uploads into formats and identify:
- **Primary niche & sub-niches:** State the exact core hook formula (e.g., rule-driven horror micro-stories, regional folklore, low-poly PS1 analog horror) and which style each channel audience rewards.
- **Visual consistency:** Flag any cover mismatch, cluttered thumbnail typography, or style drift between TikTok, Instagram Reels, and YouTube Shorts.
- **Cross-platform hygiene:** Flag typos in titles, missing `tiktok-upload.txt` descriptions, or uploads using broken auto-generated sound names instead of curated original sound names or trending audio overlays.

## 3. Generate a 3-5 Hook Pack for a video

Before locking an upload or new episode opening, deliver 3 to 5 distinct options for the first `0-3s`:
- **Spoken opening line:** Under 14 words, concrete noun/number/rule up front (starts with `"In this town,"` for `style='roblox'`; cold tape/broadcast/diary hook allowed for `style='lowpoly'` or `style='analog'`).
- **Muted visual hook (`0-1.5s`):** What stops the scroll with sound OFF (clear readable subject, visible rule prop, stark contrast, or analog HUD cue inside the TikTok safe zone).
- **Cover thumbnail text:** Short 2-4 word all-caps headline (`+ PART N` badge only when part of a multi-part series) plus 2-5 word suspense subtitle.

## 4. Sound lookup and audio strategy

Match the audio delivery to the platform and cut:
1. Check `work/channel-profile.json` and recent genre winners (via web search or browser lookup when requested) for current high-retention horror/analog audio flavors (e.g., music-box ambient loops, low drone / VHS static, distorted synth textures, subtle clock ticks).
2. Output 3 concrete TikTok / Reels search keywords, target mood/BPM (e.g., `muted horror ambience`, `weirdcore eerie music box`, `analog horror static drone`), and volume guidance (`8-12 dB` below voice or `8-15%` in-app slider).
3. Recommend the right cut per platform:
   - **TikTok:** Prefer clean voice-plus-foley `TikTok.mp4` (music overlaid in-app to ride trending sound discovery), and name the original sound cleanly if posting without external music.
   - **YouTube Shorts / Instagram Reels:** Recommend `Scored.mp4` (when original atmospheric score carries pacing cleanly) or clean `TikTok.mp4` paired with a trending Reel sound.

## 5. Build the per-platform upload package

For any finished cut (and compatible with `review/<slug>/tiktok-upload.txt`), generate three distinct upload packages rather than copying one block everywhere:

| Platform | Required fields | Guidelines |
| --- | --- | --- |
| **TikTok** | Short punchy caption (`<= 150` chars teaser), 4-6 targeted hashtags, in-app sound search keyword, 1 rule-based comment CTA | Hook curiosity without spoiling the twist; ask viewers what they would do under the rule. |
| **Instagram Reels** | 2-line atmospheric hook + whitespace, 5-8 mixed niche hashtags (`#inhistown #robloxhorror #analoghorror #storytime` etc.), share/save trigger | Keep text above the bottom reel chrome; align cover frame with `thumbnail.png`. |
| **YouTube Shorts** | Clean searchable title (`<= 60` chars, zero typos), 2-sentence spoiler-free synopsis with series part link/hint, 3-5 tags | Include clear series label (`Part 1`, `Part 2`, `Final`) when serialized; avoid leading truncation bugs. |
