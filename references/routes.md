# Routes: how a style gets built from code

Pick the route from what you SAW on the sheets, not from the channel's name. Write the reason in one or two
sentences in profile.md and in `profile.json` (`route`, `route_reason`). If two routes fit, prefer the cheaper one
(4 < 3 < 2 < 1 in render time) and say so.

| route | what it is | pick it when the sheets show | kit | engine, measured s/frame (Apple M4, 720x1280) |
|---|---|---|---|---|
| 1 | realistic 3D | path-traced people or objects, skin, glass, X-ray cutaways, macro worlds inside the body, product shots | `kits/route1-real3d` | EEVEE macro 1.5-3 (5-7 with a volume); Cycles 20-24 spp 3.5-6.5 |
| 2 | stylised 3D world with flat or sticker characters | a lit, soft-shadowed toy-like 3D set; characters are flat, outlined, simple faces | `kits/route2-sticker3d` | Cycles 16 spp + denoise 1.6-5 |
| 3 | 2.5D multiplane of drawn layers | flat painted or inked cut-outs at different depths, parallax, jointed paper-puppet characters, maps and documents | `kits/route3-multiplane` | EEVEE 0.7-1.1 |
| 4 | flat 2D vector motion graphics | shapes, icons, charts, gradients, glows, kinetic type; no lighting, no perspective | `kits/route4-flat2d` | EEVEE 0.3-1.1 |
| 5 | out of reach from code today | frame-by-frame hand-drawn character animation (anime, classic 2D acting), live action, AI-generated video looks, rotoscoped footage | none | - |

The kit stills that prove each route renders were made in phase 1 at 1 to 4 s per still (single frame, including
Blender start-up). Full-film times come from the finished cine3d films: 3.7 to 4.3 s/frame average for route 1.

## Signs on the sheets

- **Route 1**: soft shadows with colour bleed, subsurface glow in skin or organs, real depth of field, motion blur
  on fast moves, glossy wet highlights. Faces are real-ish (library people) or absent (macro).
- **Route 2**: the world is lit like route 1 but simplified (rounded props, painted textures, warm sun, haze);
  characters are graphic (white disc head, dot eyes, outline) and do not shade like the world.
- **Route 3**: every element is flat and faces the camera; depth comes only from layers sliding at different speeds
  and from blur; edges are inked or cut; paper or paint grain; characters move by rotating parts.
- **Route 4**: flat colour fields with hard or rounded edges, perfect geometry, gradients and glows, objects pop and
  slide on eased curves; text is part of the design.
- **Route 5**: line drawings that redraw their shapes every frame (the silhouette changes, not just moves), hair
  and cloth animated by hand, smears; or camera footage of real places and people; or the melting, morphing,
  over-detailed look of generated video.

## Route 5: say it plainly

When the style is route 5, tell the user before anything else: "This style depends on <reason>. Code cannot make
it convincingly today. I can (a) make a film in the nearest code route (<n>: what it keeps, what it loses), or (b)
stop here." Never fake it with filters that pretend to be hand-drawn, and never present an approximation as the
real style. A route-5 profile is still useful: its pacing, captions, sound and story numbers apply to any route.

## Mixing routes

A film may cut between sets of two routes (the finished heart film mixed Cycles daylight people with EEVEE macro
organs). Keep one film.py with one shot table; each set builds only when its shot is rendered. Expect a colour
jump across such a cut (AgX daylight vs Standard macro) and darken or re-tint one side on purpose.
