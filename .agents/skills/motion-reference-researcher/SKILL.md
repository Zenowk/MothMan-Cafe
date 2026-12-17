---
name: motion-reference-researcher
description: Analyze video, film, animation, or animal movement references strictly for body mechanics, anticipation, weight transfer, contact timing, and horror stillness, translating observations into original timestamped choreography tables. Pairs with `media-researcher` without duplicating story ideation.
---

# Motion Reference Researcher

Use this skill when studying a reference clip to improve **how characters or creatures move**, rather than what the story is about. For genre/plot research, follow `.agents/skills/media-researcher/SKILL.md`.

## 1. Movement analysis workflow

Inspect only the specific beats that need sharper motion (one action or transition per pass — never transcribe whole unrelated videos):

1. **Isolate the beat:** Note exact start/end timestamps (`t0` -> `t1`, total duration in seconds and `30 fps` frames).
2. **Identify the 4 mechanical phases:**
   - **Anticipation:** Which part gathers or shifts opposite the action first, and how many frames?
   - **Core action & origin:** Does movement start in the eyes/head, chest, hips, or lead paw? What arc does the limb trace?
   - **Weight transfer & contacts:** Which feet/hands stay planted vs slide/release, and when does the pelvis dip or shift over support?
   - **Follow-through / recovery / hold:** Which secondary parts overshoot or lag by `2-5f`, and how long does the landing pose hold?
3. **Horror timing check:** Measure stillness duration before/after shock turns, blink/expression freeze points, and whether tension comes from sudden asymmetric stops vs fast recoils (`ease_in_expo`).
4. **Creature locomotion specifics:** Record footfall order (diagonal walk vs bounding gallop vs asymmetric limp drag), spine roll/compression, and head-lock stabilization.

## 2. Deliverable format (timestamped breakdown table)

Save reusable breakdowns concisely in `studio/Roblox Studio/qa/<slug>-motion-ref.md` (or return directly when planning a beat) and discard raw clutter:

```text
beat | duration (frames @ 30fps) | origin joint | planted contacts | weight shift | key easing & lag | original adaptation
```

- **Translate, never copy:** Map observations onto our parameterized tools (`src/three_engine/motion.js` keyframe clips / Roblox `AnimationTrack` clips) adjusted to rigid Roblox R6/R15 or creature proportions. Never clone recognizable copyrighted sequences.
