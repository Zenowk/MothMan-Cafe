---
name: media-researcher
description: Research a genre online, pitch at least five original stories, then audit the selected script for short-form video. Covers horror, wuxia, xianxia, cultivation, LitRPG, anime, manga, manhwa and other genres.
---
# Media Researcher

Run this procedure before writing dialogue, synthesizing audio, or coding 3D scenes for any new episode or redo. Keep research, pitches and scripts local.

## 0. Read Pre-Production Channel Growth Brief first

Before researching pitches or drafting narration, check the `channel-growth` Stage A brief (hooks, niche angle, target style `roblox`/`lowpoly`/`analog`, and the 3 music/sound recommendations). Feed the selected hook shape and music/sound mood directly into each pitch card's `hook`, `beats`, and `notes` (`music direction`) below.

## 1. Live online research

Use live web search to study 2 to 3 real works in the target genre plus 60-second short-form narrative structures. Cite sources in the private research note:

- **Horror anthology:** Goosebumps (`Say Cheese and Die!`, `The Haunted Mask`, `Piano Lessons Can Be Murder`), Creepshow (`Father's Day`, `Something to Tide You Over`, `The Crate`), and 60-second expanded two-sentence horror scripts.
- **Creepypasta and internet horror:** Check the creator's preferred channels in local Creative direction. Use their episode lists to discover stories, then follow the credits to the original author. Cite both the coverage and the story. Note what you actually read or watched. Extract one device, such as a routine that reveals an intruder. Leave behind the signature ritual, plot, dialogue, host delivery and recordings.
- **LitRPG and progression fantasy:** Unsouled, The Primal Hunter, 1% Lifesteal, He Who Fights with Monsters.
- **Wuxia:** Test a martial oath against a personal debt or a rival school's code.
- **Xianxia and cultivation:** Show a breakthrough, its visible cost and the choice to advance or protect someone.
- **Anime, manga and manhwa:** Identify the specific appeal, such as a ranking reversal, a costly power or a second chance. These formats span many genres. Follow the creator's requested tone.
- **3D Roblox true stories (`style='roblox'` only):** Research primary published accounts (news reports, hospital/official records, eyewitness quotes) and cite them in the private research note. Verify every name, date, headcount, and motive (never invent "by accident" when someone acted deliberately, never inflate numbers, and name real heroes respectfully). Treat real tragedies with dignity: never give real-world attackers cartoon villain grins or trivialize real deaths.

Save citations and mechanics in `studio/Roblox Studio/research/<slug>-research.md`. Name the broad premise fans will recognize and what changes in our version. Keep source titles in research, not in the story. Invent the cast, setting, visual symbols, rule details, decisions and ending. If a scene-by-scene comparison still matches, start over.

### Pitch round before scripting

For every new brainstorm, present **at least five distinct original pitches** in the chosen genre or mix. Vary the central dilemma and payoff, not just the names or props. Research once for the batch. Skip this round only when continuing a story the creator already selected.

Save cards privately in `work/pitch-options.json`. Append to the JSON array without replacing earlier cards. Cite only sources you inspected. If a source is unavailable, mark research pending and ask for it before relying on it.

- `id` (unique lowercase slug), `title`, `genre`, `source_mode` (original, media or hybrid), `media_refs` (private references), `research_file` (relative note path).
- `intro_seed` for inspiration only, `style`, `opening_policy` (`default`, `exact`, `free`) and `opening_prefix`. Default follows the episode's `require_town_hook` override or style (`"In this town,"` for Roblox). Exact uses the nonempty prefix verbatim, including a starter only when chosen. Free removes the phrase requirement only. Keep these values on edits and transfer them into the writer brief and `Episode`.
- `hook` is the actual speakable first line at `0.000s` under that policy. Include `one_sentence_rule` (or true-story stake) in plain language. Verify the opener across all its aligned caption groups.
- `beats`: a four-beat causal synopsis where each beat causes the next (setup/threat -> failed attempt or escalating obstacle -> turning point/choice -> consequence). Place all tension *before* the resolution, never after a false ending. Pick actions the block avatars can perform on screen.
- `twist`: pay off an earlier visible clue. A victory or sacrifice can work better than a scare outside horror.
- `notes`: suggest a length or part count, what each follow-up resolves, atmosphere and a music direction. Give each part at least 60 seconds and a payoff of its own. Keep music optional and separate from the TikTok cut.

Recommend a favorite with a reason. Stop for the creator to compare, combine or shortlist. Selection authorizes scripting only, not production.

### Script routing

- Without `work/script-handoff.json`, continue with the same agent after selection. No second model or export needed.
- With that local file, the producer runs `studio.cmd src/review_app.py --script-brief` followed by this batch's IDs in presentation order before handing off the options. Include all five or more, not older batches. Return the generated Markdown path to the creator. Regenerate after editing the cards.
- The writer uses the brief and the owner's selection, or the selected card's script prompt. Draft only the requested parts. Return a title, estimated duration, word count and timed narration per part. Keep continuity and payoff notes separate. Use the draft path in the brief or return Markdown in chat. Do not repeat research or touch production files.
- The producer performs the checks below, returns script revisions to the writer, registers the draft and runs `studio.cmd src/check.py ID` for Script Review. A fresh reader can be a human.
- Before audio, complete the `channel-growth` A2 benchmark with 3-5 cited shorts. Do not mark an independent cold read or benchmark complete based on a model's self-assessment.

### Reference and feedback videos

- For movement mechanics, anticipation, weight transfer, foot/hand contacts, creature gaits, or horror stillness timing, use `.agents/skills/motion-reference-researcher/SKILL.md` (do not duplicate story research for motion-only studies).
- Start with any moments the creator flagged. Otherwise sample the hook, a reaction and the payoff. Save only useful observations in the private research or QA note: `timestamp | observed detail | intended effect | change to test`.
- For pictures, compare framing, silhouette, eyes and mouth, caption size and contrast side by side at phone size. For sound, compare equal-length reads at similar loudness and note pace, pauses and emphasis. Never identify a voice provider from pitch alone.
- If only captions, a still or metadata are available, say so. Do not claim to have seen or heard more. Turn feedback into a short numbered list of fixes and check the affected moments before another full render.

## 2. Five-point story clarity audit

Every script must pass all five checks before audio synthesis or 3D scene coding begins:

1. **One-breath stake:** A first-time viewer can repeat the world rule (or true-story stake) in one plain sentence after second 5.
2. **Causal chain & zero logic leaps:** Every line directly causes the next with consistent numbers, verified facts (for true stories), and physical actions. Never stack unrelated rules, reverse cause and effect, or introduce new obstacles after a false ending.
3. **One planted payoff & climax peak:** The final twist reuses only a concrete detail already shown in the first half, or lands one unmistakable audio-visual climax beat.
4. **Mute-watch legibility & caption chunking (3D Roblox shorts):** Every beat maps to an unmistakable physical change on block avatars, flush faces, or props. Chunk spoken lines into short `1-3` word caption beats with `1` stressed emphasis word, and sync captions to the actual synthesized voice timestamps (if TTS alters a word, update the caption to match spoken audio).
5. **Independent cold-read test:** Give one fresh reader only the narration, with no outline or design notes. Ask for a plain retelling and any unclear beats. If they hesitate or misread a beat, get a revision and repeat the cold read. Choose word count from the approved pace and time available for speech. Never fill a pause just to hit a target.

## 3. Script sign-off and unslop

Read the selected script aloud and edit the local notes. Remove filler, unexplained jargon and vague cause and effect. Use the `unslop` skill if available. Stop for script approval before running `studio.cmd src/audio.py <id>` or building scenes.
