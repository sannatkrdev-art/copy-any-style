# recipe card: doodle-history

5.7 s single shot: inked cut-out general on a horse leads a march over painted multiplane landscapes, an arrow lands

![our output](sheet.jpg)

| | |
|---|---|
| route / engine | route 3 / Blender EEVEE + Pillow painting |
| what it is | single 5.7 s shot (3.2 min render) |
| detail level | high: about 75 painted sprites, multiplane landscape, inked characters, lettering |
| render cost | 1.1 s per frame |
| files | film.py, draw.py (Pillow painting pre-step), NOTES.md |
| needs | a python with Pillow and numpy (CINE3D_PYTHON) |
| adapt it to | history and cartoon cut-out styles over painted backgrounds |

Measured from our own output (`profile.json`, study.py 2026-12-08):

| trait | value |
|---|---|
| texture richness (gradient entropy) | 2.846 bits |
| colour regions per frame / flat share | 473.0 / 0.008 |
| secondary motion (moving share) | 0.0938 |
| median shot / shot changes per 10 s / soft share | 5.67 s / 0.0 / 0.0 |
| camera speed (median) / share of move in first quarter | 0.024 w/s / 0.039 |
| brightness L* / colourfulness / warmth | 62.445 / 24.51 / 1.0 |
| palette | #b3b6aa #cdb87f #878e55 #403926 #a77043 #b03328 |

How to adapt it: see SKILL.md step 3. Palette and light from `build.palette` / `build.exposure`; shot lengths from
`build.shots`; camera shape and transitions from `build.camera` and `build.shots.soft_share`; captions and sound from
`build.captions` and `build.voice`. Keep the set-dressing density of the original; never strip it to fit a topic.
