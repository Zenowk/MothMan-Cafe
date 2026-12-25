---
name: channel-growth
description: Three-stage viral growth skill: (A1) run FIRST before pitching to run channel_metrics.py, lock hooks, and recommend sounds/music; (A2) run after scripting and before audio.py to benchmark the drafted script against real viral TikTok/Shorts/Reels videos and tighten weak hooks or pacing; (B) run before upload for platform descriptions, tags, and chapter notes.
---

# Channel Growth, Hooks, Viral Script Audit, and Descriptions

Run this single skill at **three clear checkpoints** without inflating agent context:
- **Stage A1 (Pre-Pitch, FIRST step before researching/scripting):** Run `src/channel_metrics.py report`, lock one Semantic ID lane, identify any `>=3x` median hit streaks or `20-30` upload switch triggers, deliver 3-5 spoken + muted visual hooks, and recommend 3 matching music/sound directions before `media-researcher` drafts story pitches.
- **Stage A2 (Pre-Audio Viral Script Audit, run AFTER scripting and BEFORE `audio.py`):** Benchmark the finished script against 3-5 real viral short-form videos across TikTok, YouTube Shorts, and Instagram Reels, score it on 5 viral retention checkpoints, and return surgical line rewrites while audio synthesis has not started yet.
- **Stage B (Post-Render Upload Package, before posting):** Build tailored platform upload packages (`TikTok`, `Instagram Reels`, `YouTube Shorts`, `YouTube Long-Form`) matching `review/<slug>/tiktok-upload.txt`.

Keep channel handles, account metrics, viral benchmark caches, and private analytics strictly local inside `studio/Roblox Studio/` and `work/channel-profile.json`.

## Stage A1: Pre-pitch research (run FIRST)

### 0. Lock visual format first (ask if not already specified)

Before researching hooks or pitching stories, if the creator has not already named the visual style for this episode, stop and ask them to pick one:
1. **3D Roblox Shorts (`style='roblox'`):** Crisp beveled Blender EEVEE / Three.js block characters with real shadows and lighting. Pick one sub-lane:
   - **Rule-horror:** Open with the rule at `0.00s`. The default spoken prefix is `"In this town,"`. Target `61s+` for TikTok Creator Rewards.
   - **3D Roblox True Stories (less crowded lane):** Real documented human/heroic/medical stories acted by blocky Roblox characters. News-style title with ONE ALL-CAPS punch word (e.g., `"The Girl With BUTTERFLY Skin"`, `"This Boy SAVED His WHOLE School By Being Late"`). Runs tight `26-40s` for high-completion YouTube Shorts/Reels, or `61s+` when targeting TikTok Creator Rewards.
2. **PS1 low-poly horror (`style='lowpoly'`):** Separate pipeline (`lowpoly-analog-horror` skill), cold or diary/incident hook.
3. **VHS / CRT analog horror (`style='analog'`):** Separate pipeline (`lowpoly-analog-horror` skill), broadcast/tape/found-footage hook.

Carry the selected `style` into every hook, sound recommendation, pitch card (`media-researcher`), and thumbnail preset (`src/thumbnail.py --style`).

Resolve `opening_policy` separately from `intro_seed`. `default` follows the style and any explicit `require_town_hook`; `exact` requires the creator's nonempty `opening_prefix` verbatim; `free` imposes no phrase. Start at zero for all three. Never treat a concept starter as a sampling seed or a required phrase unless the creator chose it. Carry the policy, resolved words and style through every card, writer brief, spoken audition and episode. Resume a selected story without another pitch round. Cite what you inspected or mark research pending.

### 1. Load or benchmark creator/niche profile

1. Read `studio/Roblox Studio/Channel-Profile.md` and `work/channel-profile.json` first if they exist.
2. **If the creator already has channels** and neither file exists (or a refresh is requested): copy `templates/channel-profile.md` to `studio/Roblox Studio/Channel-Profile.md`, inspect the creator's TikTok, Instagram, and YouTube links once via browser/web research (never bypass login walls or CAPTCHAs), and log handles, baseline metrics, brand style, recent top/weak posts, and quick cross-platform consistency fixes.
3. **If starting a brand-new channel or testing a new genre** with no accounts yet: research 3-5 public viral short-form videos in the target niche and extract their opening hooks, pacing rhythm, comment CTAs, and recurring music/sound textures into a local research summary (`studio/Roblox Studio/research/`).

## 2. Diagnose winning patterns, baselines, and monetization readiness

Run `studio.cmd src/channel_metrics.py report` before choosing a topic or pitching:
- **Single Semantic ID lane:** Keep each channel strictly locked to one recognizable format (for example, 3D rule-horror micro-stories) so YouTube and TikTok know who to serve every upload. Never mix unrelated genres on the same channel.
- **New-account warm-up:** On a fresh account, browse, watch, selectively like, comment, and subscribe naturally in the target niche for 2-3 days before posting the first video.
- **Median / 3x Hit / 5-Streak rule:** Compute your channel's median ("Normal") views across the last 20 uploads (`src/channel_metrics.py`). Ignore posting-time, day-of-week, and volume myths. When a video scores **>=3x median**, immediately pitch **5 streak follow-ups** inside that exact format family with fresh twists. Give a new format ~10 uploads before judging; if **20-30 uploads** pass with zero 3x hits, pivot the format instead of tweaking upload times or hashtags.
- **Dual-platform monetization cadence (`61s+` Shorts + `8+ min` 16:9 Long-Form):** Build episodes as tight **65-90s** stories in native `9:16` (eligible for TikTok `61s+` Creator Rewards and fast hook validation), then compile 4-6 winners natively in `16:9` (`studio.cmd src/render.py ID --aspect 16:9` + `studio.cmd src/compile_longform.py`) into an **8-10+ minute YouTube Long-Form anthology** (unlocking mid-roll ads and insulating revenue from the Feb 1, 2027 YouTube Partner Program shift requiring 8,000 watch hours or 20M Shorts views in 90 days for new channels and 10M/90d ongoing Shorts views).
- **YPP 6-point audit & human authorship proof:** Before applying for YouTube Partner Program, audit main theme, most-viewed videos, newest videos, top watch-time videos, titles/thumbnails/descriptions, and the About section. Keep local scripts, voice/foley stems, 3D scene files, and manifests organized so an under-5-minute workflow walkthrough can clear any reused-content review.
- **Visual & cross-platform consistency:** Flag any cover mismatch, cluttered thumbnail typography, style drift, typos in titles, or broken auto-generated sound names.

## 3. Generate a 3-5 Hook Pack for a video

Before locking an upload or new episode opening, deliver 3 to 5 distinct options for the first `0-3s`:
- **Spoken opening line:** Use the resolved policy. Put a concrete noun, number or rule up front. Aim under 14 words without shortening an exact prefix.
- **Muted visual hook (`0-1.5s`):** What stops the scroll with sound OFF (clear readable subject, visible rule prop, stark contrast, or analog HUD cue inside the TikTok safe zone).
- **Cover thumbnail text (`src/thumbnail.py`):** Must pass the 3 profile-grid rules: readable in 0.5 seconds at `180x240` phone-grid size, **1 huge focal subject + 1 readable face + 3 words max** (with 1 punch word highlighted in `--accent`), matching the video's `roblox` or `analog` style, and verified via `<name>-grid-check.png`.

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
- Concept seed (inspiration only): <starter and premise>
- Spoken opening: <policy, style, required prefix if any, first line at zero>
- Hook options (3-5): <spoken 0-3s line + muted 0-1.5s visual hook + cover headline>
- Recommended sounds (3): <1. mood/BPM + TikTok search term | 2. ... | 3. ...>
- Cut plan: <TikTok clean voice+foley for in-app overlay; Scored.mp4 or trending Reels sound>
- Consistency fixes (if existing channels): <any title/cover/sound fixes>
```

Pass the approved hooks, mood/BPM, and cut plan directly into `.agents/skills/media-researcher/SKILL.md`.

## Stage A2: Pre-audio viral script benchmark audit

Run this checkpoint **after** drafting the script and **before** running `studio.cmd src/audio.py ID` or building 3D scenes so weak hooks or flat middles get fixed in 30 seconds at zero audio/render cost.

1. **Load or refresh cross-platform viral benchmarks:** Read `studio/Roblox Studio/research/viral-benchmarks.md` first if it already covers this niche and is fresh (`<= 30` days old). Otherwise inspect 3-5 public viral short-form videos across **TikTok, YouTube Shorts, and Instagram Reels** (never bypass login walls or CAPTCHAs) and cache their opening `0-3s` hook shapes, pacing cadences, twist structures, and top comment triggers into `studio/Roblox Studio/research/viral-benchmarks.md` for future scripts.
2. **Score the drafted script against those real viral benchmarks:**
   - **0-3s Spoken Hook Punch (`PASS` / `WEAK`):** Immediate curiosity gap, strange rule, or physical threat in under 14 words with zero slow backstory setup.
   - **Frame-1 (`0.0s`) Muted Visual Hook (`PASS` / `WEAK`):** Opening cue forces an unmistakable strange or tense visual above the bottom caption bar with sound off.
   - **10-15s Escalation Resets & Causal Spine (`PASS` / `WEAK`):** Every line causes the next (danger -> failed attempt -> turning point) with zero flat explanation stretches. Tension lands *before* the emotional resolution, never after a false ending.
   - **Climax Peak & Rewatch Loop (`PASS` / `WEAK`):** One unmistakable audio-visual climax where camera, visual action, and music/bass hit together, and the ending re-frames an earlier visible clue or delivers a clean emotional payoff.
   - **Comment & Share Pull (`PASS` / `WEAK`):** Ending or rule naturally sparks viewer debate or "what would you do?" replies.
3. **Token-efficient output:** Return a compact **5-row Viral Scorecard** plus **Surgical Line Rewrites** (rewriting only weak opening, sagging middle, or flat ending lines while keeping `media-researcher`'s Story Clarity Audit intact) before the creator approves the script for `src/audio.py`.

## Stage B: Post-production upload package

## 5. Build the per-platform upload package

For any finished cut (and compatible with `review/<slug>/tiktok-upload.txt`), generate four platform-specific upload packages rather than copying one block everywhere:

| Platform | Required fields | Guidelines |
| --- | --- | --- |
| **TikTok (`61s+`)** | Short punchy caption (`<= 150` chars teaser), 4-6 targeted hashtags, in-app sound search keyword, 1 rule-based comment CTA | Verify `duration >= 61s` (`src/check.py`) so the post qualifies for TikTok Creator Rewards; ask viewers what they would do under the rule. |
| **Instagram Reels** | 2-line atmospheric hook + whitespace, 5-8 mixed niche hashtags, share/save trigger | Keep text above bottom reel chrome; align cover frame with `thumbnail.png`. |
| **YouTube Shorts** | Clean searchable title (`<= 60` chars, zero typos; for 3D Roblox true stories use news-style phrasing with ONE ALL-CAPS punch word), 2-sentence spoiler-free synopsis with series part link/hint, 3-5 tags | Put strong searchable keywords in title + description + opening audio; include clear series label (`Part 1`, `Part 2`) when serialized. |
| **YouTube Long-Form (`16:9`, `8+ min`)** | High-curiosity title + `1920x1080` cover (`thumbnail-youtube.png`), 2-sentence premise synopsis, auto-generated `youtube-chapters.txt` from `src/compile_longform.py` | Keep native `16:9` framing (zero cropped sidebars), clean left-aligned thumbnail text, and verify runtime >= `8:00` for mid-roll eligibility. |
