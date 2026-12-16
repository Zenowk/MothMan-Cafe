# Video Critic Defect Rubric

Use this checklist when auditing decoded sheets and stills from `src/video_review.py`.

## Critical Showstoppers (block publish; require retake)

| Defect category | What to look for in `sheet_*.jpg` / stills | Concrete fix instruction to write |
| --- | --- | --- |
| **Missing set / sky void** | Character floats in flat blue/black void (`flat_upper_pct > 68%`); room, porch, door, or hallway named in caption is absent or camera sits outside wall. | Reposition camera inside room bounds and light the missing wall, floor, porch, rug, or doorway prop so `mean_luma >= 25`. |
| **Floating bar / broken geometry** | Primitive black/colored plank sticking across a face or chest instead of a jointed arm; detached limb or stray floating block intersecting an actor. | Delete the placeholder bar/part and pose the actual `Motor6D` limb joints from a 3/4 angle so the arm connects cleanly to the torso. |
| **Scale or silhouette jump** | Monster shrinks into a tiny curled lump or swaps models unexpectedly between consecutive cuts. | Lock one approved rigged monster across all timestamps (`src/monsters.py` / Vault) and maintain consistent world height. |
| **Pitch-black unreadable subject** | Dark creature or face blends into darkness (`mean_luma < 18`); close-up shows only a tiny sliver or horn tip. | Add cool moonlight rim light / soft fill light and pull camera back slightly so creature bulk, claws, and eyes read on phone screens. |
| **Blown-out white highlights** | Character body or face clips solid white (`clipped_white_pct > 6%`), erasing facial features or outfit detail. | Lower nearby `PointLight` / `SurfaceLight` brightness and range so key features read smoothly without highlight clipping. |
| **Story-vs-picture mismatch** | Caption describes a specific detail (e.g., wide eyes, slippers pressed overhead, crate at door, empty rug) while frame shows top of head, opposite side, or empty space. | Reframe camera and pose actors to show the named visual detail directly while that caption is on screen. |
| **Unreadable or inverted prop text** | Sign, clock, or phone screen is mirrored, upside down, obscured by caption box, or too small to read. | Rotate prop 180 deg / enlarge font inside the mobile safe box (`y: 240-1260 px` at `1080x1920`) clear of captions. |
| **Stiff T-pose / frozen acting** | Character stands in default T/A-pose or stays frozen across active dialogue/action cues (`frozen_runs`). | Apply real `Motor6D` key poses with breathing, recoil, or limb swing (`animation-craft` / `creature-animation`). |

## Medium Polish (fix alongside critical retakes)

| Defect category | What to look for | Concrete fix instruction |
| --- | --- | --- |
| **Weak Frame-1 muted hook** | `frame1_0.0s.png` shows a rigid seated/standing doll or threat hidden behind the `"IN THIS TOWN,"` pill caption. | Move the scary/tense cue and active posture up into the middle third (`y: 240-1260`) at `0.00s` so sound-off viewers lock in immediately. |
| **Stray foreground cube/prop** | Unused marker part, SelectionBox outline, or camera rig cube visible in corner of frame. | Delete/hide marker parts and clear `Selection:Set({})` before capture. |
| **Trailing silence or flat loudness** | `silencedetect` flags `> 1.0s` dead tail at end or `mean_volume < -28 dB` / `max_volume >= -0.5 dB`. | Trim trailing dead frames or normalize stems before final MP4 mux. |
| **Wrong monetization duration** | Vertical TikTok cut under `61.0s`, or `16:9` YouTube anthology under `480.0s` (`8:00`). | Adjust hold/beat spacing cleanly (`>= 61s`) or add a chapter via `compile_longform.py` (`>= 8:00`). |
