# Mothman Cafe video toolkit

Create vertical 1080x1920, 30 fps block-avatar shorts using local GPU rendering, offline narration, animated punch captions, cover thumbnails, music, and sound effects. This toolkit supports 8 reusable 3D hairstyles, dynamic point lighting, expressive 2D faces, voice-plus-effects `TikTok.mp4` exports, optional `--scored` music cuts, and clean `1080x1920` cover thumbnails without caption overlays. Each creator starts with an empty studio: GitHub shares only general-purpose tools and blank templates, keeping all private scripts, scenes, casts, and renders local. No Roblox Studio, Blender, paid voice service, or cloud login is required to render.

## Tools and AI workflow

Our local pipeline runs Python 3.12 managed automatically by portable `uv` via `studio.cmd`, OpenGL 3.3 (`moderngl`) for fast GPU rendering, `Pillow` and `numpy` for 2D textures and thumbnails, `soundfile` and `imageio-ffmpeg` for audio muxing and H.264 video encoding, Kokoro TTS (`am_adam` with the 1.3x Classic playback profile) plus optional KittenTTS Mini 0.8 for offline voice synthesis, and an optional local Obsidian vault for private episode tracking.

In our studio we currently drive builds with **OMP**, **Astra**, and **Neon** alongside Codex and Antigravity, while keeping the toolkit completely harness-agnostic and model-agnostic. Any AI coding agent, harness, or model can run the workflow directly through `AGENTS.md`, `.agents/skills/`, `templates/`, and `studio.cmd` with zero vendor lock-in.

## First run

Use Windows x64, Git for Windows and a GPU driver with OpenGL 3.3 and multisampling. Accept the repository invitation, then run these commands in Command Prompt outside a cloud sync folder:

```bat
git clone https://github.com/Zenowk/MothMan-Cafe.git
cd MothMan-Cafe
studio.cmd bootstrap
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

An empty episode list is correct. `bootstrap` downloads and verifies portable uv and the two Kokoro voice files, installs Python 3.12 locally and builds `.venv`. After moving this folder, `studio.cmd install` rebuilds the environment. Always use `studio.cmd` for Python.

## Compare free narrators

New productions use `voice='classic'` in the template. This follows the [Classic voice recipe](https://inthistown.io/in-this-town-ai-voice): generate speech at normal speed, then play it at 1.3x so speed and pitch rise together. We use Kokoro `am_adam` as a local approximation. The site does not name its exact preset.

Create `work/read.txt` privately. Begin with `In this town,` and write one short spoken line per scene. Compare the same take at normal speed and 1.3x:

```bat
studio.cmd src/audio.py --audition work/read.txt --voices adam classic
```

Open `work/auditions/read-playback/comparison.wav` or `classic.wav`. The fixed-rate profiles ignore `--wpm`. The actual pace depends on the words and punctuation. Leave room for each line plus 0.16 seconds between cuts and 0.42 at the end. If a line overruns, shorten it or move the cut. Captions follow the final audio. Existing registrations without a voice keep Eric.

For timed alternatives, use the first command for Kokoro alone. For both engines, run the second and third to install [KittenTTS Mini 0.8](https://huggingface.co/KittenML/kitten-tts-mini-0.8) locally (about 82 MB) and audition all five timed voices.

```bat
studio.cmd src/audio.py --audition work/read.txt --wpm 225 --voices eric fenrir puck
studio.cmd voices
studio.cmd src/audio.py --audition work/read.txt --wpm 225
```

Listen to `work/auditions/read-225/comparison.wav` or the individual WAVs. The default order is Eric, Fenrir, Puck, Jasper, Bruno. Compare the first sentence, pauses and final consonants. WPM sets a time budget, not a guarantee. Set `voice='jasper'` or another listed lowercase name on a private `Episode` to use it. Episode cue times set production pace, not the audition flag. Regenerate audio after changing the voice.

Unchanged speech takes are cached locally in `work/voice-cache/`. Delete that folder to reclaim space or force fresh synthesis. To remove KittenTTS, delete `assets/voice/kitten_tts_mini_v0_8.onnx` and `assets/voice/voices.npz` after switching back to a Kokoro voice.

## Prompts to give your coding agent

Open the clone as your agent's workspace. Run each prompt separately. Replace the bracketed choices, not the shared files.

**1. Find a story.**

> Read AGENTS.md and my local STATUS.md. Follow .agents/skills/media-researcher/SKILL.md. Research [horror anthology / cultivation and martial arts / anime-inspired fantasy] and pitch three original stories for a vertical video. Give each a one-sentence rule, a visible change in the first five seconds, a choice, and a payoff that uses an earlier clue. Use original characters, scenes and dialogue. Save sources privately and stop for my selection.

**2. Plan the selected pitch.**

> Turn my selection into a self-contained story of at least 60 seconds. Start the narration exactly with "In this town," at zero. Plan short lines for Classic at 1.3x, roughly 264 spoken words per minute. Time the actual read before locking cuts. Leave room for reactions and reveals. Use concrete first-person language. Give each timed beat a visible action, camera angle, facial reaction and sound cue. Resolve the main question. Only plan further parts if there is a new question worth answering. Complete the clarity audit and get an independent reader to explain the narration without seeing the outline. Fix unclear beats. Save the private episode note and show me the script before production.

**3. Produce the approved script.**

> Follow templates/production.md and the usage budget in AGENTS.md. Assign only changed work to casting, audio and editing specialists. Reuse the approved cue sheet, rigs and effects. Work only in private production files. Give each character a readable block silhouette and expressive face. Animate camera and body language around timed actions. Use the selected local voice, duck original music and synchronize effects. Run the local checks. Inspect the storyboard for continuity, readable captions, framing and mute-watch clarity. Show me the storyboard before rendering the cuts.

**4. Render and check.**

> Render both cuts of the selected ID, inspect decoded frames and verify runtime, sound, caption timing and the opening phrase. Save QA and update the local handoff. Report paths and any issues. Leave both cuts in review. Do not approve, upload or commit anything.

**For a reference or revision:**

> Review [link or file] at [timestamps]. Compare the hook, expression, framing or vocal delivery I flagged with our current sample. Tell me what differs, in priority order. Show a matched frame or the same short read with one change before reworking the full episode. Keep my recurring preferences under Creative direction in the private vault's Welcome.md and episode decisions in the episode note.

## From storyboard to review

The [production template](templates/production.md) covers local registration, cast, scenes and sound. The [episode note](templates/episode.md) is a blank worksheet. For an existing local ID, replace `ID` below:

```bat
studio.cmd src/check.py ID
studio.cmd src/audio.py ID
studio.cmd src/check.py ID --audio
studio.cmd src/render.py ID --preview
```

Inspect `review/<slug>/storyboard.jpg` before continuing. A preview is not a finished video. Rerun audio after dialogue, timing or sound changes. Render the full video again after any production change.

```bat
studio.cmd src/render.py ID
studio.cmd src/render.py ID --scored
studio.cmd src/thumbnail.py ID --time SEC --badge "PART 1" --title "TITLE" --subtitle "HOOK"
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

Watch the 1080x1920, 30 fps output. `render.py ID` writes voice-plus-effects `TikTok.mp4` by default, so you can add licensed music in TikTok. Pass `--scored` when you also want `Scored.mp4` with original music, and use `thumbnail.py` to render a clean `1080x1920` cover frame without caption overlays. Manually upload the completed folder with MP4s, storyboard, thumbnail and manifest to the shared Google Drive review folder. `sync` updates local notes, not Drive. Only after explicit human approval, use `studio.cmd src/publish.py approve ID --cut scored --copy` or `--cut tiktok --copy` for the selected cut. This stages a local copy; it does not post to TikTok.

## Share tools, not productions

- Keep scripts, scenes, casts, scores and filled prompts in `src/productions/` or the local `studio/Roblox Studio/` vault. Research, QA, `STATUS.md`, `work/`, `review/` and `ready-to-publish/` stay local. **Back these up separately.** A new clone cannot restore them. Never clean ignored files or clone over a working studio.
- Use Git branches and pull requests only for reusable changes. `.gitignore` excludes new files by default. Add a narrow exception for a new shared tool, check its contents for story material and never force-add private files. A change inside an already tracked file is still visible to Git.
- To remove only the runtime, close the studio and remove `.tools/`, `.venv/` and `assets/voice/`. Keep private work and backups. Bootstrap can restore the dependencies.
