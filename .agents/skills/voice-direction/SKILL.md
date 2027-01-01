---
name: voice-direction
description: Direct one speaker on a selected cue without changing the script, captions or recorded performance.
---
# Voice Direction

## Direct the chosen cue

For ElevenLabs cast work use the saved model and voice ID. Eleven v4 acts on short notes in square brackets. In a story file put them in `tone` ("panicking, backing away"), and the kit sends them without speaking or captioning them. Use `speak` for a sentence that gets cut off and `breath` or `hold` for silence. `stage.py voice` listens back and prints CHECK when a word was misheard or said twice. One-word lines often come back doubled: give `speak` a longer sentence that starts with the word, and the kit keeps only the word. When two lines by one person sit close together, carry the feeling across: after a tearful line, ask for "voice still breaking a little", not a fresh mood. A sudden drop in register sounds like another actor. Keep the spoken text separate from production notes. Verify a short exchange before a full batch. Reuse approved recordings for visual retakes.

Use the cue's immediate stimulus, listener and intention. Describe the audible change in breath, pace, emphasis or silence and where it lands. Audition the approved words against the adjacent response at matched loudness. Compare a restrained read with a contrasting one if ambiguous. Keep a flat delivery only if the listener or later payoff makes the contrast clear. Log actual provider, model, take and processing when available. An emotion label alone cannot verify delivery.

Use only the chosen cue, available duration, approved directions, and attached evidence. State the required opening if this is cue one. Do not infer a voice from an unseen or unheard sample.

## Delivery craft rules

- **Direct by speaker objective, not mood adverbs:** Tell the voice what the speaker is trying to do to the listener (warn, stall, hide panic, dare) instead of vague labels like "eerie", "nervous", or "dramatic".
- **One stressed anchor word per cue:** Mark exactly 1 stressed word carrying the turn or concrete noun so phone listeners catch the beat on one pass.
- **Exact pause and breath timing:** State pauses and inhales in tenths of a second (for example, `0.2s` breath hold before the twist noun) so pacing fits the cue window.
- **Anchor register and contractions under climax:** Keep the speaker's established contraction habit, clip, and everyday phrasing intact when urgency rises so climaxes never drift into generic announcer cadence.
- **Strict wall between direction and spoken text:** Keep delivery notes completely separate from spoken words and `captions.json`. Never edit script text or leak cues into captions.

## Comparison and approval gate

- Give the evidence, exact pronunciation or delivery change, what stays fixed, a comparison check, and the next human decision. Use native controls only when the chosen model supports them; name descriptive requests and local processing separately.
- Compare the same excerpt at matched loudness with one variable changed. Check every word, overrun, clipping, and caption timing; confirm estimated timings against the actual take. Playback speed is not independent pitch control.
- **Mode split:** In manual mode, stop for the creator to pick a take (never overwrite a recording or grant production approval). In Autonomous-to-Review / daily-loop mode, pick the sharpest audition take automatically and stop strictly at `review/<slug>/`.
