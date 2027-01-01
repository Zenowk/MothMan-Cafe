---
name: animation-craft
description: Central animation discipline for fluid, weighted Roblox-style R6/R15, custom creature, and Three.js block-character movement. Use when blocking character acting, choreographing physical interactions, choosing easings and timing at 30 fps, or converting static beats into expressive performances.
---

# Animation Craft for Blocky Characters

## Act the change of mind

For a key exchange, mark the stimulus, first glance, delayed body response, decision and recovery. Track hands against a prop and feet against the ground. Reuse a familiar action with one meaningful change or omission. If the character goes still, show what the audience expected to move. Test the pose at phone size before increasing speed.

Apply traditional animation principles to rigid Roblox-style limbs without breaking the blocky silhouette (`src/three_engine/motion.js` and `src/roblox_motion.luau`). Never slide feet, teleport roots across shots, or leave speakers frozen during narration.

## 1. Core mechanical principles (adapted for rigid limbs)

1. **Pose-to-pose first, straight-ahead second:** Block strong readable **key poses** (start, peak, end) first; refine **breakdowns** (mid-step passing pose, twist peak) and spacing before polishing secondary overlap. Reserve straight-ahead logic for trembling, smoke, or reactive chaos.
2. **Anticipation (`4-10f`), action, overshoot (`10-20%`), settle (`4-8f`):** A sudden reach, turn, or recoil needs a 4-8 frame opposite wind-up (`ease_in_quad`), fast thrust (`ease_out_cubic`), brief overshoot (`ease_out_back`), and soft settle (`smoothstep`).
3. **Follow-through and overlapping action:** Never freeze every joint on the exact same frame. Offset timing by **2-4 frames** down the chain: hips/torso arrive first -> shoulders/arms follow -> head/prop settles last.
4. **Arcs over straight lines:** Arms swing along shoulder arcs; crouched steps dip pelvis height slightly on contact (`hip_y -0.04..0.10`) instead of moving horizontally along a ruler.
5. **Choose easing by physical force (never one curve everywhere):**
   - `ease_in_quad`: winding up, heavy lift start, gathering weight.
   - `ease_out_cubic`: natural deceleration into reach, door stop, landing.
   - `ease_in_out_cubic`: weight shifts, turns, standing up, smooth camera moves.
   - `ease_out_back`: quick purposeful gestures (pointing, double-take, settle).
   - `ease_in_expo`: sudden horror jolt, slam, startle recoil.
   - `hold`: deliberate unblinking stillness after a shock (`6-30f`, keeping tiny breath drift outside absolute freezes).
6. **Weight transfer and counterbalance:** Before lifting a foot or reaching far forward, shift the torso and opposite arm to keep balance over the supporting foot. When carrying weight, lean back slightly and shorten stride length.
7. **Continuous life vs deliberate horror stillness:** Give listening/standing characters `idle_breath` (`0.02` hip/chest pulse + subtle head drift). Only drop to near-zero stillness for intentional terror beats (`shock_freeze`).
8. **Eye direction, head leads, and face-to-line emotional match (3D Roblox):** Always lead turns and reactions with the head (`3-5f` ahead of torso and `6-8f` after the triggering sound or flash). Swap 2D face decals on key emotional turns (max once per shot) and verify every expression reads unmistakably in `< 1 second` on a phone:
   - Match the exact emotion of the spoken line (no smirk on a sincere beat).
   - Check eyebrow slant polarity (inverted angry brows read as sad) and mouth layering (teeth must render in front of the mouth cavity, never hidden behind the mouth line).
   - Keep hair geometry shaped cleanly around the head silhouette so side hair blocks do not read like headphones.
9. **Complete named actions & stateful props:** If narration names a physical action, animate all of it. When a clock, countdown timer, or monitor appears across beats, advance its displayed reading so it never stays frozen on the same number.
10. **Sync to voice, SFX, and music lifts:** Land physical impacts and reveals **0-2 frames early** on the stressed spoken word or foley transient (`BEATS` dict in `src/productions/scores.py`), never late. Align emotional music swells and bass drops directly to the climax frame; landing a second late on quiet bass flattens the peak.

## 2. Adaptation by rig / engine

- **Three.js (`src/three_engine/avatars.js` + `src/three_engine/motion.js`):** Call `poseAvatar(avatar, pose)` every frame from `direct(t, ctx)`. Avatars have waist-pivoted `torso`, `head`, two-segment arms and legs (`l_arm`/`l_elbow`, `l_leg`/`l_knee`), `hip_y`, and flush CanvasTexture faces. Build acting from `keyframes()` (velocity-continuous splines, `hold` for contacts) or the ready clips (`knock`, `tapGlass`, `rubEyes`, `sleepwalk`, `walkCycle`, `pointAt`, `wave`, `nervousIdle`, `whisperLean`, `creepTilt`, `coverMouth`, `flinch`, `crouch`), then layer `breath()` or `tremble()` with `addPose`/`mergeDelta` so nobody freezes. Plan contacts with `handWorld()` (for example, solve where a hand lands before placing the other character).
- **Roblox R6 (`src/roblox_motion.luau`):** Pose `RootJoint`, `Neck`, `Left/Right Shoulder`, and `Left/Right Hip` around rest `C0` (`StarterPlayer.AvatarJointUpgrade = Disabled`). Use upper-body torso pitch (`4-18 deg`) and arm angle separation to express weight since R6 lacks elbows/knees.
- **Roblox R15 / Custom Motor6D rigs:** Add elbow/knee bend on lifting, running, and crawling beats; blend `Motor6D.Transform` cleanly in Play mode or `baseC0 * offset` in Edit mode.
- **Blender IK foot-locking & secondary spring motion:** Use IK constraints with realistic joint limits so planted feet lock cleanly to floors and stairs without ice-sliding, and drive tails, capes, hair, or antennae with damped-track or spring secondary follow-through.

## 3. Concrete timing recipes

Read [references/recipes.md](references/recipes.md) for exact 30 fps frame counts, key poses, easings, and contact rules across all 14 standard story actions (walk, run, sit/stand, turn, reach, door, carry, phone, lamp switch, look back/up, wake up, fear/shock/relief, stumble/fall, physical contact).

## Reference motion breakdown checklist

When studying a reference clip solely for movement mechanics (never copying plot or copyrighted choreography), isolate the specific beat (`t0` -> `t1`, 30 fps frames) and record a compact row in `studio/Roblox Studio/qa/<slug>-motion-ref.md`:

```text
beat | duration (frames @ 30fps) | origin joint | planted contacts | weight shift | key easing & lag | original adaptation
```

- **Four mechanical phases:** anticipation frames opposite the action, core action origin joint + limb arc, planted contacts + pelvis weight transfer, and follow-through/lag (`2-5f`) + landing hold.
- **Horror timing & creatures:** measure stillness duration before/after turns, asymmetric stops vs fast recoils (`ease_in_expo`), footfall order, spine roll/compression, and head-lock stabilization.
