# Video Critic Defect Rubric

Use this checklist when auditing decoded sheets and stills from `src/video_review.py`.

## Critical Showstoppers (block publish; require retake)

| Defect category | What to look for in `sheet_*.jpg` / stills | Concrete fix instruction to write |
| --- | --- | --- |
| **Missing set / sky void** | Character floats in flat blue/black void (`flat_upper_pct > 68%`); room, porch, door, or hallway named in caption is absent or camera sits outside wall. | Reposition camera inside room bounds and light the missing wall, floor, porch, rug, or doorway prop so `mean_luma >= 25`. |
| **Floating bar / broken geometry** | Primitive black/colored plank sticking across a face or chest instead of a jointed arm; detached limb or stray floating block intersecting an actor. | Delete the placeholder bar/part and pose the actual `Motor6D` limb joints from a 3/4 angle so the arm connects cleanly to the torso. |
| **Scale or silhouette jump** | Monster shrinks into a tiny curled lump or swaps models unexpectedly between consecutive cuts. | Lock one approved rigged monster across all timestamps (`src/monsters.py` / Vault) and maintain consistent world height. |
| **Pitch-black unreadable subject** | Dark creature or face blends into darkness (`mean_luma < 18`); close-up shows only a tiny sliver or horn tip. | Add cool moonlight rim light / soft fill light and pull camera back slightly so creature bulk, claws, and eyes read on phone screens. |
| **Blown-out highlights / gray skin / blue glow** | Character body or face clips solid white (`clipped_white_pct > 6%`), VFX/fireball whites out the lens, over-bright light washes skin into flat gray, or a compositor glare/color filter casts a blue halo on characters. | Lower key/sun/fill light until skin tones read naturally, tune or disable glare/bloom filter causing blue halos, and film VFX bursts from a side/3/4 angle instead of straight into the lens. |
| **Camera floor-clip, mesh-clip, or back-of-head** | Low-angle camera dips below `floor_y` (solid black frame), clips inside an actor mesh, or stays static as a character walks past leaving only the back of their head. | Clamp camera height strictly above `floor_y + clearance`, enforce actor clearance, and track moving/turning actors so their face stays framed. |
| **Face-emotion mismatch / broken facial decals** | Face fights the spoken line (smirk/troll grin on a tender or tragic beat, creepy laugh during a hug), angry eyebrows slanted the wrong way (reading sad), or teeth hidden behind the mouth line. | Swap to a verified emotion decal matching the exact spoken line, fix eyebrow slant polarity and mouth/teeth layer order, and inspect the close-up at phone size. |
| **Story-vs-picture mismatch / missed action** | Caption names a specific detail or physical action (gavel bang, thrown rock, eyes, slippers, crate) while frame stays on a bystander face, prop is tiny/dark, character holds the object frozen without throwing, or a visible timer/monitor never advances. | Cut to a clear close-up/insert of the named prop in motion, animate the full physical action, and advance stateful prop readings across beats. |
| **Unreadable prop text or obstructed climax** | Sign, clock, or phone screen is mirrored/upside down/too small, or an emoji, sticker, or caption bar covers a face/chin on the most emotional frame. | Rotate prop 180 deg / enlarge font inside the mobile safe box (`y: 240-1260 px` at `1080x1920`) and clear all overlays off faces on emotional climax frames. |
| **Stiff T-pose / frozen acting** | Character stands in default T/A-pose or stays frozen across active dialogue/action cues (`frozen_runs`). | Apply real `Motor6D` key poses with breathing, recoil, or limb swing (`animation-craft` / `creature-animation`). |

## Medium Polish (fix alongside critical retakes)

| Defect category | What to look for | Concrete fix instruction |
| --- | --- | --- |
| **Weak Frame-1 muted hook** | `frame1_0.0s.png` shows a rigid seated/standing doll or threat hidden behind the `"IN THIS TOWN,"` pill caption. | Move the scary/tense cue and active posture up into the middle third (`y: 240-1260`) at `0.00s` so sound-off viewers lock in immediately. |
| **Late music lift or flat audio climax** | Soundtrack swell or bass hit lands `>= 0.5-1.0s` after the emotional hug, reveal, or impact beat, or `silencedetect` flags `> 1.0s` dead tail / `mean_volume < -28 dB` / `max_volume >= -0.5 dB`. | Shift the music lift/drop directly onto the climax action frame, trim trailing dead frames, and normalize stems before final MP4 mux. |
| **Headphone-like hair or stray foreground prop** | Side hair blocks protrude like headphones, or an unused marker part, SelectionBox outline, or camera rig cube is visible in frame. | Reshape hair silhouette cleanly around the head, delete/hide marker parts, and clear `Selection:Set({})` before capture. |
| **Wrong monetization duration** | Vertical TikTok cut under `61.0s`, or `16:9` YouTube anthology under `480.0s` (`8:00`). | Adjust hold/beat spacing cleanly (`>= 61s`) or add a chapter via `compile_longform.py` (`>= 8:00`). |
