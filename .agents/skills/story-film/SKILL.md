---
name: story-film
description: Write and direct a one-minute comedy action or comedy as a story file, using the shared cast, rooms, poses, lights, camera and sound. Use when writing, fixing or re-directing any video in src/productions/kit/.
---
# Story films

One JSON file holds the words, the acting, the camera and the sound. Change the file, run the proof, look at the picture.

| Job | Command |
| --- | --- |
| Is the script strong for the whole minute? | `studio.cmd src/story.py check SLUG` |
| Where would a stranger leave? | `studio.cmd src/story.py read SLUG --reader R1`, then `verdict SLUG` |
| How does it compare with past results? | `studio.cmd src/story.py compare` |
| Record and time the voices | `studio.cmd src/stage.py voice SLUG` (`--draft` is free) |
| See every shot | `studio.cmd src/stage.py proof SLUG` |
| List poses, faces, shots, moods, places, props, sounds | `studio.cmd src/stage.py options` |

## When it is confusing

- Say the goal in the first five seconds, in words a child would use.
- Cut the second rule. Then look at whether the first one is needed.
- Read the retellings in the verdict. What both readers got wrong is what the film never showed.

## When the fight is flat

- Show the plan before the blow. A hit nobody saw coming is noise.
- Change the way he loses each time: flung, flattened, spun, outsmarted, ignored.
- Put attacker and victim in one `two` or `wide` shot, then go `close` on the face on the floor.
- Make the villain larger or smaller than anyone expects.

## When the script sags

- Find the first stretch with nothing new. Cut it or put an arrival, a cost or a reversal there. A louder reaction is not new.
- If the best moment is before 30 seconds, move it to 50 and find a smaller one for its old place.
- If you cannot name what changes at 40 seconds, the premise is thin. Use the runner-up.

## When it is not funny

- Someone must believe the wrong thing completely. Find that person and give them the line.
- Cut to the listener and hold for half a second. The reaction gets the laugh.
- Put the funny word last. Delete everything after it.

## When the picture is weak

- Change the shot size before you change the light.
- Give hands a job: `take`, `put`, `point`, `read`.
- A scene needs one new thing in the room every twenty seconds.
- For a gag the kit cannot perform, set `"module": "productions.kit.NAME"` and write only that gag.

## Adding to the kit

A character or monster is a design file, not kit code: `studio.cmd src/designs.py help`. Add a landmark or look to `src/worlds.py`. Add a pose, room, prop, mood or sound to `src/stage.py`, `src/light_kit.py` or `src/story_sound.py` when two videos would use it. Keep it general, then run `studio.cmd test test_pipeline`.
