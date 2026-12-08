# recipe card: inside-body

5.5 s single shot: travelling inside a blood vessel, red cells tumbling, warm glow, shallow focus

![our output](sheet.jpg)

| | |
|---|---|
| route / engine | route 1 / Blender EEVEE + volume |
| what it is | single 5.5 s shot (14-18 min render) |
| detail level | high: 400 instanced cells with per-cell colour, vessel wall, volume, glow |
| render cost | 6.0 s per frame |
| files | film.py, NOTES.md |
| needs | nothing |
| adapt it to | macro worlds: inside the body, cells, chemistry, micro machines |

Measured from our own output (`profile.json`, study.py 2026-12-08):

| trait | value |
|---|---|
| texture richness (gradient entropy) | 1.367 bits |
| colour regions per frame / flat share | 317.0 / 0.349 |
| secondary motion (moving share) | 0.0979 |
| median shot / shot changes per 10 s / soft share | 5.5 s / 0.0 / 0.0 |
| camera speed (median) / share of move in first quarter | 0.115 w/s / 0.263 |
| brightness L* / colourfulness / warmth | 46.617 / 59.532 / 1.0 |
| palette | #9d321d #cf473e #cf3b1d #e78655 #f9e4ce #1a0f0e |

How to adapt it: see SKILL.md step 3. Palette and light from `build.palette` / `build.exposure`; shot lengths from
`build.shots`; camera shape and transitions from `build.camera` and `build.shots.soft_share`; captions and sound from
`build.captions` and `build.voice`. Keep the set-dressing density of the original; never strip it to fit a topic.
