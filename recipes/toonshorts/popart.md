# toonshorts style card: Pop art / comic (`popart`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new popart <project>`; read the guide first (`toonshorts.sh guide popart`).

| | |
|---|---|
| looks like | Loud flat colours, thick black outlines, halftone dots, comic panels and starbursts |
| suits | Loud gags with one big moment, street life, reaction faces |
| engine | canvas 2D |
| difficulty for a new film | medium |
| render cost | 0.90 s per frame (toonshorts bench, Apple silicon) |
| pick it if | the story has one explosive beat and big reaction faces |
| measured from | an existing render of its example (10.0 s) |
| texture richness / colour regions / flat share / secondary motion | 3.074 bits / 160.5 / 0.278 / 0.1479 |
| brightness L* / colourfulness / warmth | 62.755 / 37.249 / 0.56 |
| palette | #e8c687 #43527d #44b6de #241c20 #e34b2a #17914c |
| shot median / camera speed | 2.03 s / 0.021 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
