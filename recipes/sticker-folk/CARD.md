# recipe card: sticker-folk

5.7 s single shot: a sticker-head villager hauls a bucket at a stone well at golden hour in a dense, warm, lit set

![our output](sheet.jpg)

| | |
|---|---|
| route / engine | route 2 / Blender Cycles |
| what it is | single 5.7 s shot (14.6 min render) |
| detail level | very high: grass, well, hut, barrels, pots, crates, tree, hills, motes, painted materials, distance haze |
| render cost | 5.2 s per frame |
| files | film.py, NOTES.md |
| needs | nothing |
| adapt it to | true stories with simple people in rich lit 3D worlds |

Measured from our own output (`profile.json`, study.py 2026-12-08):

| trait | value |
|---|---|
| texture richness (gradient entropy) | 1.627 bits |
| colour regions per frame / flat share | 302.0 / 0.297 |
| secondary motion (moving share) | 0.0458 |
| median shot / shot changes per 10 s / soft share | 5.67 s / 0.0 / 0.0 |
| camera speed (median) / share of move in first quarter | 0.031 w/s / 0.247 |
| brightness L* / colourfulness / warmth | 48.243 / 19.608 / 0.948 |
| palette | #aca19e #8d6341 #684113 #31210f #e7dcd3 #375252 |

How to adapt it: see SKILL.md step 3. Palette and light from `build.palette` / `build.exposure`; shot lengths from
`build.shots`; camera shape and transitions from `build.camera` and `build.shots.soft_share`; captions and sound from
`build.captions` and `build.voice`. Keep the set-dressing density of the original; never strip it to fit a topic.
