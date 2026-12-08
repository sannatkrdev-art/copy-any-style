# recipe card: heart-film

38 s narrated explainer, 18 shots: a library man in a park turns to X-ray glass, then macro organs, fibres, vessel; whip camera, two-word captions, sound mix

![our output](sheet.jpg)

| | |
|---|---|
| route / engine | route 1 / Blender Cycles + EEVEE |
| what it is | full narrated film (38 s, 18 shots, 4248 s render = 71 min on an Apple M4) |
| detail level | very high: macro sets with dozens of instanced cells, motes, glow cards, labels, a counter; a textured library person in a dressed park |
| render cost | 3.7 s per frame |
| files | film.py (one file, four sets), tools/animatic.sh, render_all.sh, captions.py, mix_audio.py (whooshes, heartbeat), finish.sh (profile-driven: soft transitions, caption style, loudness), voice/timing.json (example input), script.txt, FACTS.md, NOTES.md (21 lessons) |
| needs | Rocketbox Male_Adult_01 (scripts/get_character.sh, ask first) for the human set; voice: any voice file + scripts/word_times.py |
| adapt it to | any body/science explainer with a person and macro sets; full film pipeline (shot table from voice timing, animatic, render loop, captions, audio) |

Measured from our own output (`profile.json`, study.py 2026-12-08):

| trait | value |
|---|---|
| texture richness (gradient entropy) | 1.562 bits |
| colour regions per frame / flat share | 300.0 / 0.433 |
| secondary motion (moving share) | 0.1042 |
| median shot / shot changes per 10 s / soft share | 2.07 s / 4.68 / 0.056 |
| camera speed (median) / share of move in first quarter | 0.072 w/s / 0.697 |
| brightness L* / colourfulness / warmth | 36.103 / 36.93 / 0.891 |
| palette | #521816 #c15137 #d7cbb0 #24306c #7994b2 #4c793e |

How to adapt it: see SKILL.md step 3. Palette and light from `build.palette` / `build.exposure`; shot lengths from
`build.shots`; camera shape and transitions from `build.camera` and `build.shots.soft_share`; captions and sound from
`build.captions` and `build.voice`. Keep the set-dressing density of the original; never strip it to fit a topic.
