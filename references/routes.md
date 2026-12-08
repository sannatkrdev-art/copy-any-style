# Routes and recipes: how a style gets built from code

The build starts from the nearest **proven recipe** (`recipes/`, ranked by `scripts/match.py`), not from an empty
kit. The routes group the recipes by how the picture is made. Pick by what you SAW on the sheets.

| route | what it is | proven recipes | engine, s/frame (Apple M4) |
|---|---|---|---|
| 1 | realistic 3D: path-traced people and objects, X-ray, macro worlds | heart-film, circles-film (full narrated films), human-xray, inside-body | Blender: EEVEE macro 1.4-3.2 (5-7 with a volume); Cycles 20-24 spp 3.7-6.5 |
| 2 | stylised 3D world with flat sticker characters | sticker-folk; toonshorts roundfolk, minitown, bricks, clay | Blender Cycles 5.2; toonshorts three.js 0.35-1.9 |
| 3 | 2.5D cut-outs over painted backgrounds | doodle-history; toonshorts papercut, collage | Blender EEVEE 1.1; toonshorts 0.56-0.7 |
| 4 | flat 2D vector motion graphics | toonshorts stick, type, xray, cel, popart (no dense dark-gradient vector recipe yet: see below) | toonshorts canvas 0.17-1.0 |
| 5 | code-drawn web styles from the companion skill toonshorts: the 17 styles (pop art, clay, X-ray scan, paper cutout, pencil, miniature town, toy bricks, oil paint, stick figure, kinetic type, old ink cartoon, collage, watercolour, ASCII, lo-fi anime, cel anime, 3D roundfolk) | `recipes/toonshorts/<slug>.md` | node + Chrome, 0.17-1.94 |
| none | out of reach from code today: frame-by-frame hand-drawn character animation (anime acting, classic 2D), live action, rotoscope, AI-video looks | none | - |

Routes 2-4 overlap with route 5 on purpose: several toonshorts styles are the best recipe for those looks.
`kits/route1-4` hold thin starting films; use them only when match.py says LOW confidence, and say so.

## Signs on the sheets

- **Route 1**: soft shadows with colour bleed, subsurface glow in skin or organs, depth of field, motion blur.
- **Route 2**: a lit world simplified into toy-like shapes; characters are graphic and do not shade like the world.
- **Route 3**: flat elements facing the camera; depth from layers sliding at different speeds; inked edges.
- **Route 4**: flat colour fields, perfect geometry, gradients and glows, eased pops and slides, text as design.
- **Route 5**: the toonshorts styles; compare with `docs/route5-styles.jpg` and each card.
- **Out of reach**: shapes that are redrawn every frame (the silhouette changes, not only moves), hand-animated hair
  and cloth, smears; camera footage of real people and places; the morphing look of generated video.

## Out of reach: say it plainly

Tell the user before anything else: "This style depends on <reason>. Code cannot make it convincingly today. I can
(a) make a film from the nearest recipe (<name>: what it keeps, what it loses), or (b) stop here." Never fake it
with filters, and never present an approximation as the real style. Its pacing, captions, sound and story numbers
still apply to any recipe.

## A known hole: dense dark-gradient flat vector (the Kurzgesagt test)

match.py finds no recipe close to the kurzgesagt-style profile (LOW confidence): the toonshorts vector styles are
stick figures, type, scans and cel anime, not dense illustrated vector scenes. The first-pass film from the thin
route-4 kit passed 24 of 32 statistics and was still too plain to show. A dense vector recipe (many layered shapes,
gradients, particles, characters) is open work; until then say LOW confidence for this kind of style.

## Mixing

A film may cut between sets of two engines (the heart film mixed Cycles daylight with EEVEE macro). Keep one shot
table; expect a colour jump across such a cut and re-tint one side on purpose.
