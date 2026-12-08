# toonshorts style card: Cel-shaded anime (`cel`)

Route 5 (code-drawn 2D/3D web styles) from the companion skill toonshorts (MIT, same author). Start a film with
`<skill>/scripts/toonshorts.sh new cel <project>`; read the guide first (`toonshorts.sh guide cel`).

| | |
|---|---|
| looks like | Clean ink outlines, flat fills with one hard shadow, big eyes, golden-hour clouds |
| suits | Character moments, slice of life, reactions, school and city stories |
| engine | canvas 2D (jointed rig) |
| difficulty for a new film | hard |
| render cost | 0.26 s per frame (toonshorts bench, Apple silicon) |
| pick it if | one expressive character carries the story |
| measured from | an existing render of its example (4.0 s) |
| texture richness / colour regions / flat share / secondary motion | 1.842 bits / 327.0 / 0.315 / 0.0312 |
| brightness L* / colourfulness / warmth | 56.351 / 33.933 / 0.985 |
| palette | #1e429d #da9f8d #f8dfc0 #b996af #6088ce #543c4a |
| shot median / camera speed | 2.0 s / 0.005 frame widths per s (short example: take pacing from the profile) |

Adapt from the profile: palette, shot lengths and transitions, camera moves, captions (drawn on a 2D canvas: case,
size, position, words per card from build.captions), voice speed and loudness (its render tool masters to -14 LUFS;
re-master if the profile differs).
