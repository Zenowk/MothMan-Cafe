---
name: video-critic
description: Independent post-render video critic and retake prompt writer. Runs `studio.cmd src/video_review.py` on any rendered MP4, visually inspects timeline contact sheets and flagged stills against burned-in captions and story intent, ranks exact timestamped defects, and generates a focused, token-efficient copy-paste retake prompt for OMP or any production agent.
---

# Video Critic & Targeted Retake Generator

## Performance review

Use the current report's `lighting.jpg` as an overview. Inspect the exact hook and turn at full resolution. Identify the strongest light, the intended subject, any highlights behind the eyes or captions, contact shadows and continuity across reverse angles. Use `--inspect-times` for missed events. Log an actionable time and cause. Check intentional darkness in context. Reuse unchanged technical reports while giving the performance a fresh independent read.

Use only the finished cut and rubric. Find the moment a character changes their mind. Compare the same window muted, audio only and combined. Timestamp what the listener sees, what the voice conveys and what the body does. Distinguish purposeful comic contrast from accidental mismatch. Check whether the final beat pays off an earlier choice and whether removing a redundant line improves it. Return specific retake windows.

Never judge or approve a cut from a passing render exit code or telemetry log alone. Run an independent visual, audio, and story-logic review on the decoded MP4 frames and hand the production agent a surgical retake prompt.

## 1. Mandatory review workflow

For a selected excerpt, inspect only the supplied range, frame, marks and audio. Name each reference, the exact defect, what stays fixed, the comparison to make and the next human decision. Do not claim a full-cut verdict or infer speech or music from a still. Ask for missing evidence. Treat a saved retake note as a proposal, never as approval or a request to replace the cut.

1. **Run automated video forensics first:**
   ```bat
   studio.cmd src/video_review.py path/to/video.mp4
   ```
   Optionally pass `--inspect-times t1 t2 ...` to extract extra full-resolution frames at key plot reveals or suspect cuts.

2. **Inspect every generated sheet and flagged key still:**
   - Open every `sheet_*.jpg`, `frame1_0.0s.png`, `hook_1.0s.png`, and any auto-flagged `worst_*.png` / `ending_*.png` printed by `video_review.py`.
   - Never assume an unseen shot looks right. If a second looks suspicious on the thumbnail grid, re-run `--inspect-times <sec>` and inspect the full-resolution PNG before writing feedback.

3. **Check the video across all 6 defect dimensions** (see [references/defect-rubric.md](references/defect-rubric.md)):
   1. **Frame-1 (`0.0s`) & `1.0s` muted scroll-stop hook:** Does the very first frame immediately show a tense, curious, or abnormal subject with clear silhouette above the caption bar, or is it a static standing character / hidden blob?
   2. **Set & environment integrity:** Look for empty sky/horizon voids (`void_suspects`), missing room walls/ceilings, missing props named in captions, or cameras placed outside wall geometry.
   3. **Character/creature scale, rig consistency & articulation:** Catch size/appearance jumps between cuts, primitive stick limbs, floating detached bars/planks replacing real arms, stiff doll/T-poses, and static unmoving figures during action lines.
   4. **Lighting & phone readability:** Catch pitch-black close-ups (`luma < 18`), sub-floor black frames, blown-out clipped-white highlights or VFX lens white-outs (`clipped_white_pct > 6%`), washed-out gray skin from over-bright lights, and blue compositor glare/bloom halos on characters.
   5. **Story-vs-caption accuracy, faces & framing:** Read the burned-in caption at each timestamp and verify the picture literally depicts what the line claims right then (including close-ups on named props, and advancing clocks or monitors). Verify every 3D Roblox face expression matches the line's emotion (no smirk on a sincere beat, no inverted angry eyebrows or hidden teeth, no headphone-like hair blocks). Check prop orientation, adjacent-beat prop, door, and lighting continuity against the Beat State Ledger on repaired shots, unobstructed emotional climax frames (no emojis/stickers/captions over faces or chins), and audio-to-caption word match.
   6. **Duration, pacing & audio health:** Confirm target runtime (`>= 61.0s` for TikTok Creator Rewards `9:16`, `26-40s` when targeting short-completion YouTube Shorts true stories, or `>= 8:00` for YouTube mid-roll `16:9`), `mean_volume` healthy without clipping (`max_volume < -0.5 dB`), music/bass swells landing ON the emotional climax beat (never 1s late), no unintentional mid-video silence or excessive trailing dead air, and visual changes spaced every `10-15s`.

## 2. Mandatory critic report format

Always structure your review into these exact four sections:

1. **Verdict:** Either **`PASS - ready for publish.py approve`** (no critical defects) or **`RETAKE REQUIRED`** (list count of Critical vs Polish fixes).
2. **What Is Working (DO NOT BREAK):** Concrete timestamps, sets, audio, faces, or props that already look strong so the production agent preserves them instead of rebuilding from scratch.
3. **Ranked Defects (Exact Timestamps):** Group into **Critical Showstoppers** (broken story clarity, missing sets, glitched bars/teleports, unreadable dark/white blowouts) and **Medium Polish** (minor stray props, trailing silence, minor stiffness). Cite the exact `XXs-XXs` window, quoted caption text if relevant, and what the image actually showed.
4. **Copy-Paste Retake Prompt for OMP / Production Agent:** End with one self-contained blockquote containing:
   - Explicit instruction: *"Do NOT redo the whole video from scratch. Keep [working items at timestamps]. Fix ONLY these ranked defects:"*
   - Numbered, concrete spatial/lighting/animation fixes tied to exact timestamps.
   - **One-Shot Scope isolation:** Keep beat-specific retake directives turn-local to the listed timestamps; do not overwrite studio-wide rules unless the creator explicitly approves updating `studio/Roblox Studio/Welcome.md`.
   - Explicit **stills checkpoint before video render** (mode split): in manual mode, ask the production agent to render **1 compact 4-6 panel contact sheet at ONLY the repaired timestamps** and **STOP for owner approval** before retaking affected frame ranges and re-muxing the MP4. In Autonomous-to-Review / daily-loop mode, apply up to 2 targeted self-critique polish passes, re-verify with `video_review.py`, and stop strictly at `review/<slug>/`.
