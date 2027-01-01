---
name: channel-growth
description: Read the channel's own numbers, and write the upload text, sound picks and thumbnail words for a finished video. Use when the creator asks about results, what to post next, captions, hashtags or sounds.
---
# Channel growth

The pipeline picks premises and judges scripts. This skill reads results and writes the words around a finished video.

## Read the numbers

- Run `studio.cmd src/channel_metrics.py report`. It counts posts from the `since` date in `work/channel-profile.json`. Earlier posts are not evidence, so never quote or copy them.
- Under ten posts on a platform, say "too early to tell". One big video is luck until a second one like it does well.
- From ten posts on, compare each video with the median. Three times the median earns a follow-up: same kind of joke, new people, place, cause and payoff.
- Twenty posts of one kind with nothing above three times the median: change the premise lane, not the posting time.
- Retention beats views. Find the second where viewers leave, name what was on screen, and give that one fact to the next run.
- Predicted scores from readers and critics are not results. Keep them apart.

Handles, numbers and research stay in `studio/Roblox Studio/` and `work/`.

## Write the upload text

| Platform | Needs |
| --- | --- |
| TikTok | A teaser of 150 characters or fewer, 4 to 6 hashtags, a sound search phrase, one question people can answer. 61 seconds or longer for Creator Rewards |
| Instagram Reels | Two short visual lines, 5 to 8 hashtags, a reason to send it to one friend |
| YouTube Shorts | A title of 60 characters or fewer, two sentences that hide the ending, 3 to 5 tags |

- Write the title the way a friend would describe the video. Do not explain the joke.
- Name the pop culture thing in the text when the video plays with one. People search for it.
- The comment question comes from an argument the video leaves open.
- Thumbnail: one face, one thing, three words or fewer, readable at 180 by 240. `src/thumbnail.py` writes the phone-size check.

## Pick a sound

Offer one main sound and one backup that suit this video's mood. Give the title, the artist, the exact in-app search phrase and the volume: 8 to 15 percent under the voices. Use `work/viral-radar.json` first. Look for new ones when nothing there fits. Say which ones you could not check.

## Save it

Write `tiktok-upload.txt` and `upload-package.json` in `review/<title>/`. `src/social_upload.py` reads only `ready-to-publish/`, after the creator approves. Preview first. Never upload from `review/`.
