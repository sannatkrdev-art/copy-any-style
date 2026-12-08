# toonshorts style card: Toy bricks (`bricks`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new bricks <project>`; read the guide first (`toonshorts.sh guide bricks`).

| | |
|---|---|
| looks like | Generic glossy toy bricks with studs, stop-motion on 2s, tabletop focus |
| suits | Build / break / rebuild gags, small creatures, vehicles, "wrong assembly" jokes |
| engine | three.js |
| difficulty for a new film | medium |
| render cost | 0.79 s per frame (toonshorts bench, Apple silicon) |
| pick it if | the joke is things falling apart and snapping back together |
| measured from | an existing render of its example (10.0 s) |
| texture richness / colour regions / flat share / secondary motion | 1.696 bits / 328.5 / 0.449 / 0.0625 |
| brightness L* / colourfulness / warmth | 76.086 / 48.455 / 0.993 |
| palette | #ebdab6 #3db41a #79a95a #e0a238 #dac218 #d54113 |
| shot median / camera speed | 5.0 s / 0.122 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
