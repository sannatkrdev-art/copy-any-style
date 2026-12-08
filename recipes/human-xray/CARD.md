# recipe card: human-xray

5.5 s single shot: a realistic man puts a hand on his chest, the torso turns to glass and shows a beating heart

![our output](sheet.jpg)

| | |
|---|---|
| route / engine | route 1 / Blender Cycles |
| what it is | single 5.5 s shot (11.5 min render) |
| detail level | medium-high: one textured person, dressed park, rib and heart models |
| render cost | 4.2 s per frame |
| files | film.py, NOTES.md (import facts, materials, X-ray shell) |
| needs | Rocketbox Male_Adult_01 |
| adapt it to | one-person anatomy reveals, product X-ray cutaways |

Measured from our own output (`profile.json`, study.py 2026-12-08):

| trait | value |
|---|---|
| texture richness (gradient entropy) | 1.938 bits |
| colour regions per frame / flat share | 319.0 / 0.192 |
| secondary motion (moving share) | 0.0 |
| median shot / shot changes per 10 s / soft share | 5.5 s / 0.0 / 0.0 |
| camera speed (median) / share of move in first quarter | 0.007 w/s / 0.245 |
| brightness L* / colourfulness / warmth | 60.471 / 20.959 / -0.227 |
| palette | #c9bdb3 #849ca0 #588547 #629ed4 #1c5010 #3d362c |

How to adapt it: see SKILL.md step 3. Palette and light from `build.palette` / `build.exposure`; shot lengths from
`build.shots`; camera shape and transitions from `build.camera` and `build.shots.soft_share`; captions and sound from
`build.captions` and `build.voice`. Keep the set-dressing density of the original; never strip it to fit a topic.
