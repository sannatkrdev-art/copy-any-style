# toonshorts style card: Oil paint (`oilpaint`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new oilpaint <project>`; read the guide first (`toonshorts.sh guide oilpaint`).

| | |
|---|---|
| looks like | Thick brush strokes with bristles and lit paint ridges on canvas weave |
| suits | Transformations (grey to colour, dead to alive), calm nature moments |
| engine | raw WebGL2 |
| difficulty for a new film | hard |
| render cost | 0.66 s per frame (toonshorts bench, Apple silicon) |
| pick it if | the story is one big change of mood or colour |
| measured from | an existing render of its example (10.0 s) |
| texture richness / colour regions / flat share / secondary motion | 4.361 bits / 766.0 / 0.0 / 0.1417 |
| brightness L* / colourfulness / warmth | 49.614 / 22.538 / 0.908 |
| palette | #827160 #b2aa99 #578432 #4d64ac #483c35 #cb7723 |
| shot median / camera speed | 10.0 s / 0.022 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
