---
name: channel-growth
description: Run FIRST before pitching or scripting to audit existing channels or research viral niche benchmarks, extract winning hook formulas, generate 3-5 spoken and muted visual hooks, and recommend matching music and atmospheric sounds with cut strategy. Also run before upload to build TikTok, Instagram Reels, and YouTube Shorts descriptions, hashtags, and CTAs.
---

# Channel Growth, Hooks, Sounds, and Descriptions

Run this skill at **two clear stages**:
- **Stage A (Pre-production, FIRST step before pitching or scripting):** Audit local creator channels (or benchmark 3-5 top viral shorts in the target niche if starting fresh), lock the winning hook formula, deliver 3-5 spoken + muted visual hooks, and recommend specific music/sound choices before `media-researcher` drafts story pitches.
- **Stage B (Post-production, before upload):** Refresh cross-platform upload packages (`TikTok`, `Instagram Reels`, `YouTube Shorts`) matching `review/<slug>/tiktok-upload.txt`.

Keep channel handles, account metrics, and private analytics strictly local inside `studio/Roblox Studio/Channel-Profile.md` and `work/channel-profile.json`.

## Stage A: Pre-production research (run FIRST)

### 1. Load or benchmark creator/niche profile

1. Read `studio/Roblox Studio/Channel-Profile.md` and `work/channel-profile.json` first if they exist.
2. **If the creator already has channels** and neither file exists (or a refresh is requested): copy `templates/channel-profile.md` to `studio/Roblox Studio/Channel-Profile.md`, inspect the creator's TikTok, Instagram, and YouTube links once via browser/web research (never bypass login walls or CAPTCHAs), and log handles, baseline metrics, brand style, recent top/weak posts, and quick cross-platform consistency fixes.
3. **If starting a brand-new channel or testing a new genre** with no accounts yet: research 3-5 public viral short-form videos in the target niche and extract their opening hooks, pacing rhythm, comment CTAs, and recurring music/sound textures into a local research summary (`studio/Roblox Studio/research/`).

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

## 4. Sound lookup, music recommendations, and audio strategy

Match the audio delivery and pacing to the platform and cut **before scripting** so line pauses and reveals align with the soundtrack vibe:
1. Inspect `work/channel-profile.json` (when present) and run live research on current high-retention shorts in the target niche (`@viral` horror/lore/analog sound patterns) to pick **3 music/sound recommendations**.
2. For each recommendation, specify:
   - **Track vibe / texture** (e.g., eerie music-box loop, sub-bass dread drone + VHS hiss, dry ticking clock + sparse piano)
   - **TikTok / Reels in-app search keywords** (exact phrases to search on TikTok/IG audio library)
   - **Target mood & BPM range** + **loudness rule** (`8-12 dB` below voice, or `8-15%` in-app music slider)
   - **Cut strategy:** recommend clean voice-plus-foley `TikTok.mp4` (so the creator can overlay the recommended trending TikTok sound in-app and ride discovery), paired with `Scored.mp4` (generated via `src/productions/scores.py` matching the chosen mood/BPM) for YouTube Shorts or Instagram Reels when an original bed fits better.

### Pre-production handoff brief (deliver before `media-researcher`)

Before generating story pitches or scripts, output this concise brief and lock choices with the creator:

```text
Channel / Niche Brief:
- Niche angle & pacing: <recommended style: roblox / lowpoly / analog, target 60-75s>
- Hook options (3-5): <spoken 0-3s line + muted 0-1.5s visual hook + cover headline>
- Recommended sounds (3): <1. mood/BPM + TikTok search term | 2. ... | 3. ...>
- Cut plan: <TikTok clean voice+foley for in-app overlay; Scored.mp4 or trending Reels sound>
- Consistency fixes (if existing channels): <any title/cover/sound fixes>
```

Pass the approved hooks, mood/BPM, and cut plan directly into `.agents/skills/media-researcher/SKILL.md`.

## Stage B: Post-production upload package

## 5. Build the per-platform upload package

For any finished cut (and compatible with `review/<slug>/tiktok-upload.txt`), generate three distinct upload packages rather than copying one block everywhere:

| Platform | Required fields | Guidelines |
| --- | --- | --- |
| **TikTok** | Short punchy caption (`<= 150` chars teaser), 4-6 targeted hashtags, in-app sound search keyword, 1 rule-based comment CTA | Hook curiosity without spoiling the twist; ask viewers what they would do under the rule. |
| **Instagram Reels** | 2-line atmospheric hook + whitespace, 5-8 mixed niche hashtags (`#inhistown #robloxhorror #analoghorror #storytime` etc.), share/save trigger | Keep text above the bottom reel chrome; align cover frame with `thumbnail.png`. |
| **YouTube Shorts** | Clean searchable title (`<= 60` chars, zero typos), 2-sentence spoiler-free synopsis with series part link/hint, 3-5 tags | Include clear series label (`Part 1`, `Part 2`, `Final`) when serialized; avoid leading truncation bugs. |
