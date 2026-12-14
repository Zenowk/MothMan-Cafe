---
name: media-researcher
description: Research real media online (horror anthologies, LitRPG/progression fantasy, cultivation manhwa, anime, and viral 60-second short-form structures) and run a 5-point Story Clarity Audit before writing scripts or building episodes.
---
# Media Researcher

Run this procedure before writing dialogue, synthesizing audio, or coding 3D scenes for any new episode or redo. Keep research, pitches and scripts local.

## 1. Live online research

Use live web search to study 2 to 3 real works in the target genre plus 60-second short-form narrative structures. Cite sources in the private research note:

- **Horror anthology:** Goosebumps (`Say Cheese and Die!`, `The Haunted Mask`, `Piano Lessons Can Be Murder`), Creepshow (`Father's Day`, `Something to Tide You Over`, `The Crate`), and 60-second expanded two-sentence horror scripts.
- **LitRPG and progression fantasy:** Unsouled, The Primal Hunter, 1% Lifesteal, He Who Fights with Monsters.
- **Cultivation manhwa and rule-driven anime:** Martial progression tests, No Game No Life, That Time I Got Reincarnated as a Slime.

Save the extracted mechanics in `studio/Roblox Studio/research/<slug>-research.md`. Record the concrete setup, single rule, pattern break, symmetrical twist, and why the mechanics work in under 68 seconds. Invent original characters, settings, and physical props that `src/stage.py` can render cleanly. Keep zero copyrighted names, titles, or lore terms.

## 2. Five-point story clarity audit

Every script must pass all five checks before audio synthesis or 3D scene coding begins:

1. **One-breath rule:** A first-time viewer can repeat the world rule in one plain sentence after second 5.
2. **Zero math or logic leaps:** Every cause directly produces its effect with consistent numbers and physical actions. Never stack unrelated rules or reverse basic cause and effect.
3. **One planted payoff:** The final twist reuses only a concrete detail already shown in seconds 0 to 30, ideally with symmetrical irony.
4. **Mute-watch legibility:** Every beat maps to an unmistakable physical change on `src/stage.py` boxes, spheres, faces, or 768x768 PIL cards so the plot reads clearly with sound muted.
5. **Independent cold-read test:** An independent reviewer who has not read the design notes reads only the 140 to 165 word narration script and summarizes what happened in plain words. If the cold reader hesitates, asks why something happened, or misreads any beat, rewrite the script and repeat the cold read until every beat is obvious.

## 3. Pitch sign-off and unslop

1. Present 2 to 3 researched pitches (each stating its one-sentence rule, 4-beat cause-and-effect chain, and twist) to the user for selection, unless the user already approved the exact pitch or script.
2. Read the approved script aloud and edit the local notes before running `studio.cmd src/audio.py <id>`. Remove filler, unexplained jargon and vague cause and effect. Use the `unslop` skill if available.
