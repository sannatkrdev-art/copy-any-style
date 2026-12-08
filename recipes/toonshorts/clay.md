# toonshorts style card: Clay (`clay`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new clay <project>`; read the guide first (`toonshorts.sh guide clay`).

| | |
|---|---|
| looks like | Soft modelling-clay blobs with fingerprints on a tabletop, shallow focus |
| suits | Transformation gags, cute animals, food, "a giant hand fixes it" |
| engine | ray-march shader (in three.js) |
| difficulty for a new film | hard |
| render cost | 1.94 s per frame (toonshorts bench, Apple silicon) |
| pick it if | you want the warmest handmade 3D look and the story fits on one tabletop |
| measured from | an existing render of its example (10.0 s) |
| texture richness / colour regions / flat share / secondary motion | 1.81 bits / 366.5 / 0.348 / 0.0271 |
| brightness L* / colourfulness / warmth | 75.156 / 36.883 / 0.167 |
| palette | #e9d3ad #67be9c #f3d421 #d26748 #4c7052 #191813 |
| shot median / camera speed | 2.23 s / 0.059 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
