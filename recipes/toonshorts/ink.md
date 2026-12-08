# toonshorts style card: Old ink cartoon (`ink`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new ink <project>`; read the guide first (`toonshorts.sh guide ink`).

| | |
|---|---|
| looks like | Wobbly dip-pen lines, muted flat colours, caricatures on 12 fps, aged film |
| suits | Slapstick, grumpy characters, animals, park and street gags, nostalgia |
| engine | canvas 2D |
| difficulty for a new film | medium |
| render cost | 0.53 s per frame (toonshorts bench, Apple silicon) |
| pick it if | it is a slapstick gag with a big reaction |
| measured from | an existing render of its example (4.0 s) |
| texture richness / colour regions / flat share / secondary motion | 3.706 bits / 384.0 / 0.002 / 0.1896 |
| brightness L* / colourfulness / warmth | 59.262 / 16.486 / 0.234 |
| palette | #cebf9c #729480 #9e8f77 #527264 #282620 #715341 |
| shot median / camera speed | 4.0 s / 0.055 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
