# 3D Story Video Toolkit

Make vertical comedy action shorts with blocky 3D characters. You or an AI agent write one JSON story file. The toolkit records the voices, builds the set, animates, lights, films, mixes, checks and packages it.

It runs on Windows with Blender 5.3. Voices come from ElevenLabs, or from the free offline Kokoro voice. No cloud rendering, Node.js or Roblox Studio is needed.

## Quick start

Use Windows x64, Git for Windows, and Microsoft Edge or Chrome. Run these in Command Prompt, outside a cloud-synced folder:

```bat
git clone https://github.com/Zenowk/MothMan-Cafe.git
cd MothMan-Cafe
studio.cmd bootstrap
studio.cmd src/publish.py sync
```

Then double-click `Open-Review-App.cmd`. An empty episode list is normal on a new clone. Run Python only through `studio.cmd`. In Git Bash use `./studio.sh` with the same arguments. If you move the folder, run `studio.cmd install`. `./studio.sh test` runs every test in about half a minute.

## Make a video

```bat
studio.cmd src/pipeline.py start SLUG --title "Two To Four Words"
studio.cmd src/pipeline.py next SLUG
studio.cmd src/pipeline.py done SLUG
```

| Stage | Budget | It moves on when |
| --- | --- | --- |
| Premise | 10 min | One premise has a ladder of seven different, growing rungs and names the small early thing that decides the end |
| Script | 25 min | The minute keeps bringing something new, the planted thing pays off and a fight has a stretch without words. Two cold readers stay to the end, and can retell it because it was easy to follow |
| Concept | 15 min | Everyone outside the cast has a reference sheet, size and voice |
| Model | 45 min | Each model matches its sheet, scored 4 of 5 or better by a fresh reader |
| Voice | 10 min | Takes match the words and the film is timed to them |
| Film | 40 min | A still of every shot passes: lit faces, planted feet, people apart |
| Scene | 20 min | A critic who can hear it passes the hardest ten seconds |
| Render | 45 min | The cut passes `daily_loop.py gate` |
| Package | 10 min | Cover, upload text and sound suggestion exist |

`next` prints one short brief, so an agent reads only the stage it is on. `done` runs that stage's test. A stage that fails too often stops and asks you. Nothing approves or publishes itself.

Each video is one JSON story file in the private `src/productions/kit/`. The shared kit turns it into rooms, acting, light, camera and sound: `src/stage.py`, `src/light_kit.py`, `src/story_sound.py`, `src/world_gen.py`. Places from games and anime are in `src/worlds.py` and fights in `src/slapstick.py`. Hand-written scenes still work, see [templates/production.md](templates/production.md).

- **Designs:** everyone outside the cast is drawn and built for its story with `src/designs.py` (`studio.cmd src/designs.py help`).
- **Crowds:** `"crowd": ["design-name"]` inside `place`. Indoors, say where they stand.
- **References:** pictures you add in the Review App guide the designs and the film. `src/reference_study.py URL` studies a video. `measure` and `compare CUT` put numbers beside it, as hints. `strip` lays one moment out frame by frame.
- **Impact frames:** with `"impact_frames": "big"` or `"all"`, a hit stops on bold drawings.

Three commands let you see a film early:

| Command | Time | What you get |
| --- | --- | --- |
| `src/stage.py proof SLUG` | about 25 seconds | One finished still per shot, with faces, feet and spacing measured |
| `src/stage.py draft SLUG` | about 2 minutes | The whole film with sound, small and rough |
| `src/scene_gate.py render SLUG --at SECONDS` | about 1 minute | Ten finished seconds for a critic. The film reuses them |

To hand the job to an agent, say:

> Make one video. Run `studio.cmd src/pipeline.py start SLUG --title "..."` and follow each brief until it says FINISHED or STUCK.

In the Review App you can add notes for the next video: your idea, the game, anime or movie its world is based on, and the creatures, monsters or villains in it. The writer and the director both get them, and the script does not pass without what you asked for. Notes and pictures belong to one video: starting it empties the boxes, and what you add after that is for the next one.

Press **Start** in the Review App to send the same prompt with your channel settings filled in.

## The Review App

Double-click `Open-Review-App.cmd` in the repository root (or create a Desktop shortcut to it) to launch the localhost Review & Prompt Creator workbench at `http://127.0.0.1:8765/` without typing Python commands.

- **First-run bootstrap:** If `.venv` is missing on a fresh clone, `Open-Review-App.cmd` runs `studio.cmd bootstrap` automatically before opening the app.
- **Existing browser profile & single instance:** Launches into your active default browser profile instead of spawning an isolated window. Opening `Open-Review-App.cmd` again opens a tab to the running server.
- **Clean shutdown:** Click **Stop Server** in the header (`POST /api/shutdown`) to close the server cleanly.

| Tab | What it does |
| --- | --- |
| **Script Review** | Runs `check.py` plus `/unslop` linting, lets you pin cue edits, blocks approval until issues resolve, and supports reversible Scrap. |
| **Dailies Review** | Streams `review/<slug>/` MP4s (`Space` play/pause, `J`/`L` seek 2s) with TikTok Safe Zones overlay, 20-panel storyboard lightbox, timecode retake pins, overflow Scrap menu, and cut approval. |
| **Ready to Publish** | Displays SHA-256 verification status, 3:4 cover crop guide, copyable `tiktok-upload.txt`, and **Mark as Published** with optional upload URL tracking. |
| **Published** | Lists episodes in `published-videos/<slug>/` with local MP4 size (`Cloud Only` once cleared), Drive backup path copy, and confirmation-gated **Delete Local Media**. |
| **Scrapped** | Holds archived cuts from `work/scrapped/` and scrapped scripts with one-click **Restore Script & Video**. |
| **Prompt Creator** | Generates research prompts, loads editable pitch cards, and builds stage prompts for your coding agent. |
| **Skills** | Browse stage presets, edit private copies, test fields and restore earlier versions without changing bundled Markdown. |

### Direct a revision in the Review App

Existing installations: run `studio.cmd install` after updating the dependencies. Start the app as usual. Choose **Settings > Appearance > Navigation** for top tabs or a collapsible tree. On a small screen use **Menu** for stages and **Queue** for items in a stage.

1. In **Dailies Review**, set In and Out in seconds or drag the waveform. Out is excluded. Check **Time range** and **Audio clip**, then **Mark first frame**. Circle the prop with **Ellipse** and choose **Save to prompt**. For a script, choose **Use in prompt** on the cue instead.
2. In **Agent**, select **Targeted Retake**, **Propose** and **Directed**. Describe the desired result. Lock dialogue and music. Review each attachment, the marked region and the exact text. References like `@F1` are ordered by the tray. Only pinned earlier exchanges go to a model.
3. **Copy with manifest** works without a connection. Attach the listed derivatives manually, then paste the complete JSON reply under **Review a copied reply offline**. Or open **Settings > Connections**, save a named Agent profile and consent to the small inference test. Select the verified model in Agent. **Review and run** requires separate confirmation of the current payload and destination. A two-call budget permits one repeat of the same request on malformed output. No alternate route is tried.
4. Compare options and check only the changes to keep. **Apply checked** writes a private draft or a timecoded note, not an approval. Reopen the thread for undo or branch from a turn. A changed source requires a new preview. Private draft edits take precedence over the unchanged catalog while its source revision matches. Review the script, storyboard, motion and cut separately before promotion.

In **Prompt Creator**, **Use in Agent** starts a separate brainstorm with the selected inspiration, format, voice, references and locks. Save a card and choose **Select for scripting** to see its script prompt. A shortlist does not unlock it. After editing, save and select the new version.

Keys are session-only unless saved with Windows Credential Manager. Use **Forget key** before changing a remembered destination. Use only trusted local endpoints. Provider retention and charges may apply. Profiles, thread history, overlays, auditions and private presets stay in `work/review-workspace/`, outside both the toolkit and production data sync. Applied pitch cards and review notes still use the existing private production files.

In **Settings > Connections**, configure common AI endpoints (OpenAI, Anthropic Claude, Google Gemini, OpenRouter, Groq, DeepSeek, xAI Grok, Mistral, Together, Fireworks, Perplexity, local Ollama/LM Studio, or Custom OpenAI/Google/Anthropic-compatible) and TTS endpoints (OpenAI HTTP TTS & Realtime, Google Gemini speech, ElevenLabs, Cartesia, Deepgram Aura, Fish Audio, Google Cloud TTS, Azure Speech, local Kokoro API/OpenAI-compatible shims, or Custom TTS).

In **Script Review**, open **Voice audition** for a cue. Kokoro remains offline by default. A verified Speech profile enables any configured remote or local TTS endpoint. Review the exact words and directions separately. Compare A and B at matched loudness. Confirm the words and caption timing before choosing a take. Timing without provider timestamps is an estimate. A recorded cue requires separate replacement consent. `studio.cmd src/audio.py ID` uses selected takes without contacting a provider. Check `studio.cmd src/check.py ID` before synthesis and add `--audio` afterwards.

### User media account integration and uploading (YouTube Shorts, Instagram Reels, TikTok)

Connect creator accounts in **Settings > Connections > Social Accounts** (OAuth 2.0 + PKCE or runtime token, stored in memory or Windows Credential Manager; never written to Git or private data sync). Once a cut is explicitly promoted into `ready-to-publish/<slug>/` via `publish.py approve`, edit `upload-package.json` (titles, descriptions, captions, tags, hashtags, visibility, cover timestamp, and sound hints) in the **Ready to Publish** tab or via `studio.cmd src/social_upload.py`. Both the UI and CLI default to dry-run validation and verify SHA-256 hashes inside `ready-to-publish/<slug>/manifest.json` before uploading. Use `--execute` on CLI or the explicit dry-run ticket confirmation checkbox in the Review App to upload, then record platform receipts and mark the episode published.

### Agent handoff via `--inbox`

Any coding agent starts cleanly by reading `AGENTS.md`, `STATUS.md`, and running:

```bat
studio.cmd src/review_app.py --inbox
studio.cmd src/review_app.py --inbox --json
```

## Daily loop (opt-in)

New users supply their own channels privately. Channel handles, URLs, sync logs, and daily briefs stay in git-ignored `work/` files and never enter Git.

```bat
studio.cmd src/channel_sync.py setup
studio.cmd src/daily_loop.py prepare
studio.cmd src/daily_loop.py gate --episode <id> --video review/<slug>/TikTok.mp4
studio.cmd src/daily_loop.py schedule --time 08:00
```

- `channel_sync.py setup` prompts for YouTube, TikTok, and Instagram handles/URLs and saves them locally to `work/channels.json`. If TikTok or Instagram gates automated access with a login wall or anti-bot challenge, the puller logs a warning (never bypassing) and accepts CSV/JSON exports via `studio.cmd src/channel_sync.py import --platform <p> --file <path>`.
- `daily_loop.py prepare` pulls daily stats into `work/channel-profile.json`, lists approved Monster Vault rigs, and writes `work/daily-loop/brief-YYYY-MM-DD.md` plus `agent-prompt.md`.
- `daily_loop.py gate` runs script/pacing, model/Monster Vault, `motion_qa.py`, and `video_review.py` checks and writes `review/<slug>/loop-qa.json`. Add `--apply` to `schedule` to register the Windows Task Scheduler job, or use `/schedule` with the printed prompt. Autonomous runs stop strictly at `review/<slug>/` and never auto-publish.
- Manage all of this from the **Automated Hub** inside `Open-Review-App.cmd` (`src/review_studio.py`): add channels tagged by niche (`horror`, `comedy`, or any custom genre), pull stats and prepare daily briefs, track viral competitor channels/ideas in the **Viral Niche Radar**, follow each video through the nine stages in **Pipeline**, view live heartbeats across `OMP`, `Antigravity`, `Claude`, and `Freehand`, and copy token-efficient single-stage delegated prompts.

### T3 Code teams

Open the project in T3 Code with the `t3` command available. In **Automated Hub > Sources & Loop**, select **T3 Code (multi-agent)**. Choose a lead and any stage overrides using `provider/model` IDs from your installation. A blank lead uses the project default. Blank stages inherit the lead. A team saved before the artist and builder roles existed gets the recommended model for each. The suggestions are examples and availability depends on your T3 providers.

**Save T3 settings** remembers the runner and team locally without starting a job. **Start T3 Code** sends the brief to one project thread and instructs the lead to delegate the nine stages to eight roles. Review tracks the CLI result. Follow progress, answer questions and stop the thread in T3 Code. Auto-next uses the saved team when enabled. The Windows daily schedule keeps its separate command.

## Improvement loop

`studio.cmd src/loop.py run` (or `Run-Improvement-Loop.cmd`) has fresh agent sessions work through `work/loop/roadmap.md`, one task each, at medium effort unless the task has an `- effort:` line. The script runs the tests, asks a fresh reviewer and commits locally. It never pushes or publishes. `src/loop.py status` shows progress.

## Optional script handoff (split writer mode)

**One agent is the default.** Use one model from channel research through production, with a human or fresh reader for the cold read. To separate scriptwriting from production, create `work/script-handoff.json` locally and refresh the Review App:

```json
{"producer": "ProducerAgent", "writer": "WriterAgent"}
```

Remove the JSON file and refresh to return to solo mode.

## What is where

| Path | Purpose |
| --- | --- |
| `src/pipeline.py`, `src/story.py` | The nine stages, story rules and cold readers |
| `src/designs.py`, `src/sculpt.py`, `src/creatures.py` | Character designs, their shapes and plain bodies |
| `src/loop.py`, `src/reference_study.py` | The improvement loop and reference videos |
| `src/stage.py`, `src/light_kit.py`, `src/world_gen.py`, `src/story_sound.py` | The kit: acting, camera, light, streets and sound |
| `src/worlds.py`, `src/slapstick.py` | Anime and game worlds, where crowds stand, cartoon hits and falls, health bars and power-ups |
| `src/scene_gate.py`, `src/render.py`, `src/check.py`, `src/motion_qa.py`, `src/video_review.py` | The ten-second gate, full render and checks |
| `src/audio.py`, `src/narration.py`, `src/soundtrack.py` | Voices, mix and captions |
| `src/review_app.py`, `src/review_studio.py`, `src/review_ui/` | The Review App |
| `src/publish.py`, `src/social_upload.py`, `src/social_accounts.py` | Approval, manifests and uploads |
| `src/channel_sync.py`, `src/channel_metrics.py`, `src/daily_loop.py` | Channel numbers and the daily loop |
| `src/monsters.py`, `src/three_engine/`, `src/roblox_studio_mcp.py`, `src/blender_mcp.py`, `src/compile_longform.py` | Optional extras: creature vault, low-poly renderer, editor links, long compilations |
| `AGENTS.md`, `.agents/skills/`, `templates/` | Rules, skills and blank templates for agents |

These stay private and ignored by Git: `src/productions/`, `work/`, `review/`, `ready-to-publish/`, `published-videos/`, `studio/Roblox Studio/` (notes, opens in Obsidian), `STATUS.md` and `backups/`.

## Keeping private work safe

- Never force-add an ignored folder. Read `git diff --cached` before you commit.
- A new clone recovers only the toolkit. To share private work with a collaborator, create a private GitHub repo, run `studio.cmd src/data_sync.py init <url>` once, then `studio.cmd src/data_sync.py sync`. Scripts, notes, models and voice takes travel. Videos and `STATUS.md` stay on each machine.
- Sync stops when it would delete more than 25 shared files. Check with your collaborator, then run `sync --allow-deletes`.
- `data_sync.py pause` stops sync on this computer until `data_sync.py resume`. Agents that run sync then send nothing.
- `pipeline.py park SLUG` drops a video from every queue and keeps its files.
- To free space, close the studio and delete `.tools/` and `.venv/`. `studio.cmd bootstrap` restores them.
