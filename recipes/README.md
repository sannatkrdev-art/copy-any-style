# Recipe library

Proven starting points. `scripts/match.py` ranks them against a studied style; `scripts/new_film.sh <recipe> <dir>`
(Blender) or `scripts/toonshorts.sh new <slug> <dir>` (route 5) starts a project. Every measured number comes from
our own finished output of that recipe (study.py, 2026-12-08). Sheets are our own work.

| recipe | route | engine | s/frame | looks like | texture / regions / flat / motion | card |
|---|---|---|---|---|---|---|
| heart-film | route 1 | Blender Cycles + EEVEE | 3.7 | 38 s narrated explainer, 18 shots: a library man in a park turns to X-ray glass, then macro organs, fibres, vessel; whip camera, two-word captions, sound mix | 1.562 / 300.0 / 0.433 / 0.1042 | [card](heart-film/CARD.md) |
| circles-film | route 1 | Blender Cycles | 4.3 | 29 s narrated true story, 12 shots: walkers in a code-built forest and field with mocap walks, glowing path lines, top-down map | 1.503 / 274.0 / 0.423 / 0.15 | [card](circles-film/CARD.md) |
| human-xray | route 1 | Blender Cycles | 4.2 | 5.5 s single shot: a realistic man puts a hand on his chest, the torso turns to glass and shows a beating heart | 1.938 / 319.0 / 0.192 / 0.0 | [card](human-xray/CARD.md) |
| inside-body | route 1 | Blender EEVEE + volume | 6.0 | 5.5 s single shot: travelling inside a blood vessel, red cells tumbling, warm glow, shallow focus | 1.367 / 317.0 / 0.349 / 0.0979 | [card](inside-body/CARD.md) |
| sticker-folk | route 2 | Blender Cycles | 5.2 | 5.7 s single shot: a sticker-head villager hauls a bucket at a stone well at golden hour in a dense, warm, lit set | 1.627 / 302.0 / 0.297 / 0.0458 | [card](sticker-folk/CARD.md) |
| doodle-history | route 3 | Blender EEVEE + Pillow painting | 1.1 | 5.7 s single shot: inked cut-out general on a horse leads a march over painted multiplane landscapes, an arrow lands | 2.846 / 473.0 / 0.008 / 0.0938 | [card](doodle-history/CARD.md) |
| toonshorts-ascii | route 5 | toonshorts: canvas 2D (system monospace font) | 0.65 | The whole picture made of coloured monospace characters on a dark terminal | 3.058 / 294.0 / 0.057 / 0.0833 | [card](toonshorts/ascii.md) |
| toonshorts-bricks | route 5 | toonshorts: three.js | 0.79 | Generic glossy toy bricks with studs, stop-motion on 2s, tabletop focus | 1.696 / 328.5 / 0.449 / 0.0625 | [card](toonshorts/bricks.md) |
| toonshorts-cel | route 5 | toonshorts: canvas 2D (jointed rig) | 0.26 | Clean ink outlines, flat fills with one hard shadow, big eyes, golden-hour clouds | 1.842 / 327.0 / 0.315 / 0.0312 | [card](toonshorts/cel.md) |
| toonshorts-clay | route 5 | toonshorts: ray-march shader (in three.js) | 1.94 | Soft modelling-clay blobs with fingerprints on a tabletop, shallow focus | 1.81 / 366.5 / 0.348 / 0.0271 | [card](toonshorts/clay.md) |
| toonshorts-collage | route 5 | toonshorts: canvas 2D | 0.7 | Torn paper, halftone photo dots, newsprint, tape and stamps, 10 fps | 3.884 / 451.0 / 0.153 / 0.0187 | [card](toonshorts/collage.md) |
| toonshorts-ink | route 5 | toonshorts: canvas 2D | 0.53 | Wobbly dip-pen lines, muted flat colours, caricatures on 12 fps, aged film | 3.706 / 384.0 / 0.002 / 0.1896 | [card](toonshorts/ink.md) |
| toonshorts-lofi | route 5 | toonshorts: canvas 2D | 0.99 | 90s anime night city, big moon, lit windows, rain, VHS grain | 2.887 / 428.0 / 0.107 / 0.0104 | [card](toonshorts/lofi.md) |
| toonshorts-minitown | route 5 | toonshorts: three.js | 1.18 | Toy 3D hill town from above, strong tilt-shift blur, many tiny moving things | 1.696 / 434.5 / 0.256 / 0.0333 | [card](toonshorts/minitown.md) |
| toonshorts-oilpaint | route 5 | toonshorts: raw WebGL2 | 0.66 | Thick brush strokes with bristles and lit paint ridges on canvas weave | 4.361 / 766.0 / 0.0 / 0.1417 | [card](toonshorts/oilpaint.md) |
| toonshorts-papercut | route 5 | toonshorts: three.js | 0.56 | Layered craft paper with real soft shadows between layers | 2.556 / 483.5 / 0.207 / 0.0021 | [card](toonshorts/papercut.md) |
| toonshorts-pencil | route 5 | toonshorts: canvas 2D | 0.7 | Boiling graphite lines and hatching on a sketchbook page, plus one smooth "real" object | 2.47 / 231.5 / 0.406 / 0.0208 | [card](toonshorts/pencil.md) |
| toonshorts-popart | route 5 | toonshorts: canvas 2D | 0.9 | Loud flat colours, thick black outlines, halftone dots, comic panels and starbursts | 3.074 / 160.5 / 0.278 / 0.1479 | [card](toonshorts/popart.md) |
| toonshorts-roundfolk | route 5 | toonshorts: three.js (toon + ink outlines) | 0.35 | Simple people with flat white sticker heads and dot eyes in a sunlit 3D world with soft ground shadows and focus blur | not measured (no render found) | [card](toonshorts/roundfolk.md) |
| toonshorts-stick | route 5 | toonshorts: canvas 2D | 0.22 | Clean black stick person, off-white flat room, one accent colour | 1.125 / 162.0 / 0.472 / 0.0563 | [card](toonshorts/stick.md) |
| toonshorts-type | route 5 | toonshorts: canvas 2D (system font) | 0.17 | Huge bold words slam in on the beat, split, stretch and get shoved | 1.549 / 155.0 / 0.233 / 0.1708 | [card](toonshorts/type.md) |
| toonshorts-watercolour | route 5 | toonshorts: canvas 2D | 0.66 | Soft bleeding washes, pooled pigment edges, granulation, loose ink lines | 3.668 / 593.0 / 0.0 / 0.0333 | [card](toonshorts/watercolour.md) |
| toonshorts-xray | route 5 | toonshorts: canvas 2D (additive + blur bloom) | 1.0 | Glowing see-through outlines on near-black, moving gears inside, scan bar, bloom | 1.838 / 219.0 / 0.619 / 0.0583 | [card](toonshorts/xray.md) |

Route 5 needs the companion skill toonshorts (MIT, same author): `scripts/toonshorts.sh where`; with the
user's yes `toonshorts.sh fetch` (git clone of the public repo, about 9 MB) and `toonshorts.sh setup` (Node 18+,
Chrome). Its 8 short "more_" examples are 4 s segments of one video, so their pacing numbers mean little.

Blender recipes come from the author's cine3d work (MIT). The full narrated films include their tools; the voice
audio and the Rocketbox files are not included (get_character.sh, ask first; any voice file + word_times.py).
