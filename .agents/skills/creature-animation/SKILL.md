---
name: creature-animation
description: Specialist choreography for non-human creatures (quadrupeds, long-limbed crawlers, ceiling/wall stalkers, predatory monsters). Use when animating creatures crawling, stalking, climbing onto surfaces, pouncing, crouching, dragging, or holding unsettling horror stillness in Studio or the Three.js engine. Never for story file videos.
---

# Creature & Non-Human Animation

**Not for story file videos** (`src/productions/kit/`). The kit animates their designs, see `studio.cmd src/designs.py help`.

Non-human monsters fail when agents slide an entire rigid creature model with `PivotTo()` or mirror human walk cycles onto four long limbs. Before blocking creature motion, check `studio.cmd src/monsters.py list` and `.agents/skills/creature-foundry/SKILL.md` to confirm the rig's joint tree (`Motor6D` R15, custom `Motor6D`, or `Bone`). Every creature motion starts from limb contacts, weight distribution, shoulder/spine mechanics, and head-first tracking.

- **Posing R15 `generate_avatar` beasts:** Keep legs flexed (`UpperLeg`/`LowerLeg` bent outward in a heavy beast crouch), pitch `LowerTorso`/`UpperTorso` forward (`15-35 deg`), widen `UpperArm` shoulders into an intimidating hunch, and keep head tucked forward (`Neck` counter-pitched so eyes lock on target). Never leave an R15 monster standing stiff like a stock human NPC.

## 1. Core creature mechanics

- **The root follows articulated limbs (never the reverse):** Only advance or lift the root after a limb plants and pulls weight. Free paws move fast (`ease_out_cubic`); weight-bearing paws lock cleanly onto the floor/mattress.
- **Shoulder & spine drive long-limbed anatomy:** Roll shoulders (`+-12-20 deg`) forward as a long forearm reaches, curve the spine/torso (`pitch`/`twist`) toward the load, and stagger rear legs `0.25-0.35` phase behind opposite front limbs (diagonal quadruped walk).
- **Head-first tracking & predatory stillness:** Eyes and horns acquire the target **3-6 frames** before shoulders follow. During stalking or ambushes, hold the head locked razor-steady on the target while torso and shoulders creep underneath.
- **Weight distribution across supported limbs:** Always keep at least **2-3 limbs planted** during slow creeping or surface climbs unless performing an explicit burst pounce (`ease_in_expo` launch -> `ease_in_quad` drop -> crouch compress).
- **Supernatural, yet intentional:** Slow crawling can pause unnaturally mid-reach (`hold` for `0.25-0.4s`), twitch the neck off-axis (`12 deg` roll), or keep joints locked at sharp spider angles while climbing ceilings/walls. Deliberate asymmetry reads terrifying; unintentional sliding reads broken.
- **Secondary overlap on horns, ears, fur, & tails:** Offset horns/head (`+2f`), tail/coat (`+3f`), and loose fur tufts slightly behind spinal impulses so heavy steps settle organically.

## 2. Locomotion & action modes

| Behavior | Joint mechanics & horror rhythm |
| --- | --- |
| **Quadrupedal / long-limbed crawl** | Spine parallel to floor (`70-82 deg` pitch), head pitched back (`-55..-68 deg`) keeping glowing eyes forward, diagonal limb pairs (`left_paw + right_foot`) alternating `0.7-1.1s`/cycle (`creature_crawl`). |
| **Stalking (slow threat)** | Asymmetric uneven cadence (long pause `0.3s` with one paw hovering before quiet set-down), shoulders hunching (`42 deg` lean), head locked level (`creature_stalk`). |
| **Climbing onto bed / counter / window** | 12-stage contact-driven ascent where each paw plants and bears weight before torso rises (`creature_climb_surface`). Never float straight upward through bed rails! |
| **Dragging & gripping surfaces** | Anchor both claws/paws firmly on edge (`planted=True`), pitch torso forward then pull root linearly in small strain surges (`0.4s` tug + `0.15s` hold). |
| **Crouching & pouncing** | Coiled crouch compression (`hip_y` deep low, `0.3s` anticipation gather) -> explosive vector launch -> spread arms/claws mid-air -> heavy landing compress (`-0.25` overshoot). |
| **Hanging inverted / wall cling** | All four contact points pressed flush against ceiling/wall surface plane (verify signed distance `== 0`), head rotated independently downward to track prey directly below. |

## 3. Detailed multi-stage example

Read [references/bed-climb-choreography.md](references/bed-climb-choreography.md) for the reusable 12-stage bed/surface climb breakdown (exact joints, contacts, weight transfer, and `30 fps` timing), implemented in code as `motion.creature_climb_surface`.
