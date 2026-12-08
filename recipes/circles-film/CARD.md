# recipe card: circles-film

29 s narrated true story, 12 shots: walkers in a code-built forest and field with mocap walks, glowing path lines, top-down map

![our output](sheet.jpg)

| | |
|---|---|
| route / engine | route 1 / Blender Cycles |
| what it is | full narrated film (29 s, 12 shots, 3689 s render = 61 min) |
| detail level | high: code-built forest (spruces, ferns, grass, shafts), field with researchers, glowing path ribbons, footprints, map overlay |
| render cost | 4.3 s per frame |
| files | film.py, tools/bake_clips.py (Rocketbox motion FBX -> clips.npz), animatic.sh, render_all.sh, captions.py, mix_audio.py (footsteps from the walk), finish.sh, voice/timing.json, script.txt, FACTS.md, NOTES.md |
| needs | three Rocketbox avatars and motion clips (download only with the user's yes); run bake_clips.py once |
| adapt it to | stories with people walking/acting outdoors; mocap retarget (bake_clips.py), weather value, set dressing with lens exclusions |

Measured from our own output (`profile.json`, study.py 2026-12-08):

| trait | value |
|---|---|
| texture richness (gradient entropy) | 1.503 bits |
| colour regions per frame / flat share | 274.0 / 0.423 |
| secondary motion (moving share) | 0.15 |
| median shot / shot changes per 10 s / soft share | 1.95 s / 4.53 / 0.077 |
| camera speed (median) / share of move in first quarter | 0.12 w/s / 0.609 |
| brightness L* / colourfulness / warmth | 44.767 / 12.831 / -0.253 |
| palette | #5d6f49 #4e4f44 #878378 #1a1d18 #7da3c2 #dbdcda |

How to adapt it: see SKILL.md step 3. Palette and light from `build.palette` / `build.exposure`; shot lengths from
`build.shots`; camera shape and transitions from `build.camera` and `build.shots.soft_share`; captions and sound from
`build.captions` and `build.voice`. Keep the set-dressing density of the original; never strip it to fit a topic.
