---
name: animation-qa
description: Automated and visual motion verification skill for Roblox Studio and Three.js shorts. Use before full-resolution capture to catch pose snapping, teleports, foot sliding, floating/penetrating contacts, rigid PivotTo motion, frozen stretches, duplicate frames, and audio desync.
---

# Animation Quality Assurance

## Ten-second scene gate before full capture

`render.py` refuses a full render until one finished scene passes. Ranges up to 15 seconds in total stay free for motion tests.

1. Pick the hardest 10 seconds: a reply that changes someone's mind, plus the outdoor set if the story has one. The easiest shot proves nothing.
2. `studio.cmd src/scene_gate.py render ID --at SECONDS` renders it with final voice, captions, faces and set.
3. Give the output of `scene_gate.py prompt ID` to a fresh critic who can hear audio. The maker never records the verdict. If that critic fails it, a second fresh critic decides.
4. Every score needs 4 or 5. Fix the named cause and render the same scene again. After 3 failed takes, stop and show the creator.
5. `approve` and `reopen` are the creator's commands. Run them only on the creator's explicit words.

A pass goes stale when the clip or the voice inside it changes.

## Exchange test

Use the same render for the short motion windows inside this exchange. Inspect separate motion tests only for uncovered actions or changes. Group disjoint fixes from the same pass in one `render.py ID --resume --range START END --range START END` command. Use frame indices with exclusive ends. Recheck the boundaries against the neighboring unchanged frames.

Alongside short motion tests, play a representative 10-15 second exchange or solo turn with intended voice and sound. Watch muted, listen without picture, then combine. Record timestamps for stimulus, gaze, pose, vocal stress and consequence. If the body stays in the old emotion through the reply, test the listener reaction and vocal take before changing global speed. Repair unexplained conflicts and replay the same window.

A still-frame collision test or storyboard check **never** proves an animation moves well. Run `src/motion_qa.py` on sampled telemetry and short preview strips **before** committing to full renders.

## 1. Defect classes audited

`animation-qa` catches both **joint/kinematic telemetry bugs** and **rendered frame defects**:

1. **Telemetry checks (`studio.cmd src/motion_qa.py --telemetry <json>`):**
   - **Pose snapping:** Joint angle velocity spikes beyond calibrated threshold (`pose_snap`) outside tagged `cut` / `impact` frames.
   - **Unexpected teleportation:** Root jumps faster than calibrated `max_root_speed_per_h` outside `cut` transitions.
   - **Foot / paw sliding:** Planted foot (`planted=true`) drifts horizontally on XZ (`foot_sliding`).
   - **Floating / ground penetration:** Planted contact hovers above `floor_y` or sinks below `floor_y - tol`.
   - **Rigid `PivotTo()` fake motion:** Root translates without coordinated limb articulation (`rigid_root_motion`).
   - **Unintended frozen stretches:** Zero root and joint movement lasting `> max_static_seconds` without an explicit `hold=true` tag.
   - **Sudden acceleration spikes:** Sharp jerk discontinuities mid-tween (`acceleration_spike`, often linear-to-linear keyframe seams).
2. **Preview frame checks (`--frames-dir <dir> --strip-out <strip.jpg>`):**
   - **Duplicate / frozen frames:** Consecutive frames nearly identical (`duplicate_frame`) when motion should occur.
   - **Single-frame warm-up / lighting flashes:** One-frame luminance spike against neighbors (`single_frame_flash` caused by forgotten texture warm-up capture or lighting toggle).
3. **Visual motion review checklist (must inspect preview strip + playback video):**
   - Limb disconnection, twisted shoulders, unnatural backward elbows/knees.
   - Missing weight transfer, robotic sine-wave bobbing, dead expressions or sudden expression pops.
   - Clipping between characters, props, blankets, doors, and camera lens obstruction / jitter.
   - Spoken word, foley SFX, and physical impact occurring within `0-2 frames` of each other.

## 2. Preserving intentional horror timing vs real bugs

Always tag intentional breaks in your timeline metadata (`cuts`, `holds`, `impacts`) so `motion_qa.py` never flags deliberate craft:
- **`cut=True`:** Hard scene/camera cuts where characters jump positions intentionally between beats.
- **`hold=True`:** Deliberate horror stillness or tension freeze (`0.6-3.0s`) after a shocking reveal.
- **`impact=True`:** 1-3 frame sudden jolt, door slam, paw slap, or horror snap recoil.

## 3. Running automated Motion QA

```bat
studio.cmd src/motion_qa.py --telemetry work/previews/<id>_telemetry.json --frames-dir work/previews/<id>_frames --strip-out review/<slug>/motion_strip.jpg --report-out work/previews/<id>_qa.json
```

Read [references/qa-calibration.md](references/qa-calibration.md) when calibrating tolerances for massive creatures, tight close-ups, or non-standard frame rates. Never rely on automated checks alone; inspect the resulting preview clip and strip with your own eyes.
