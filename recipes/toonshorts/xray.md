# toonshorts style card: X-ray scan (`xray`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new xray <project>`; read the guide first (`toonshorts.sh guide xray`).

| | |
|---|---|
| looks like | Glowing see-through outlines on near-black, moving gears inside, scan bar, bloom |
| suits | "What is really inside", hidden machines, how things work |
| engine | canvas 2D (additive + blur bloom) |
| difficulty for a new film | hard |
| render cost | 1.00 s per frame (toonshorts bench, Apple silicon) |
| pick it if | the surprise is hidden inside something |
| measured from | an existing render of its example (10.0 s) |
| texture richness / colour regions / flat share / secondary motion | 1.838 bits / 219.0 / 0.619 / 0.0583 |
| brightness L* / colourfulness / warmth | 17.646 / 10.343 / -0.056 |
| palette | #040911 #0b192c #404651 #d7e8dd #6b9bb9 #c2936a |
| shot median / camera speed | 10.0 s / 0.042 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
