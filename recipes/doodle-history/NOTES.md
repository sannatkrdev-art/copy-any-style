# doodle-history: 2D cut-outs on multiplane layers

Example: `examples/doodle-history/draw.py` + `film.py` (a general on a horse leads a march, an arrow
lands, he reacts; 170 frames). Target: `sheet.jpg`. Lettering is part of the picture.

## What makes the look
- It is 2D, not 3D: hand-drawn cut-out characters over painted backgrounds, animated by moving,
  rotating and swapping pieces. Blender is used as a multiplane camera.
- Characters: a big round off-white head (about 45 percent of body height), a simple face (dot eyes,
  thick brows, one-line mouth), a small body in flat costume colours, an even dark outline, one soft
  shadow tone.
- Backgrounds: a muted painted landscape with no ink lines, so the saturated inked characters sit on top.
- Camera: pans and push-ins with parallax between layers; far and near layers soft.
- Lettering that pops in (date ribbon, short caption), glow, vignette, paper grain.

## Pipeline
Two files. `draw.py` paints every layer with Pillow + numpy and writes about 75 PNGs plus `meta.json`
(each sprite's bounds in scene units relative to its pivot, and the rig offsets) into `layers/`.
`film.py` builds the Blender scene from those. Blender's Python has numpy but no Pillow, so `film.py`
calls `draw.py` with a normal Python when `layers/meta.json` is missing or older than `draw.py`; set
`CINE3D_PYTHON` if the `python3` on PATH has no Pillow. Painting takes about 25 s.

`draw.py` also writes flat previews (`layers/_preview_wide.jpg`, `_preview_close.jpg`). Look at those
first: the art loop is 25 s without Blender. Keep rig numbers in `meta.json` so they live in one place.

## Recipe

**Ink sprites** (characters, props, lettering). 360 px per scene unit, drawn at 2x and downsampled.
Convert to premultiplied `RGBa` before resizing, or transparent black fringes the edges.
- Shapes are closed Catmull-Rom paths, resampled to even spacing, then wobbled with two low-frequency
  sines (amplitude 0.008 units). This is the "wobbly but clean" line.
- Outline = round dots stamped along the path at spacing width / 3.5: even weight and round joins.
  Pillow's wide `line` is not used. Line weight 0.030 units (3 px in the wide shot, about 6 px in the
  close-up). Ink colour (46, 31, 28), not black.
- One shadow tone: multiply the fill by (0.80, 0.72, 0.74) wherever the shape is not covered by a copy
  of itself shifted toward the light (up-right). One call gives a matching crescent on every part.
- Limbs: a thick polyline stroked twice (ink width, then fill width). Lettering uses the same trick with
  hand-defined stroke skeletons per glyph, +-3.5 degrees of tilt and baseline jitter per letter. No fonts.
- Palette: head (252, 246, 234), red (203, 58, 44), gold (236, 180, 66), bronze (206, 150, 74), leather
  (126, 80, 50), horse (182, 116, 68). Characters are the only saturated things in frame.
- Face parts are separate full-head-sized sprites (eyes x4, brows x3, mouth x3), so an expression
  change is only visibility.

**Painted layers** (numpy, no ink lines). Each layer:
- outline = a ridge profile (sum of sines and peaks) thresholded against two octaves of noise, which
  gives a dabbed brush edge;
- inside = a field (depth below the ridge + stretched noise + slope) posterised into 3 to 5 flat tones
  with soft thresholds;
- details (trees, town, field patches, rocks, road) as wobbly polygons in 2 to 3 flat tones;
- finish = multiply by horizontal bristle streaks (90 x 9 px cells), blotch noise and fine grain;
- far layers are mixed toward a haze colour (240, 224, 190) with depth below the ridge.
Mountains get slanted light and shadow facets by comparing each pixel's sheared x with its peak's x.

**Scene.** Every layer is a quad in the XZ plane at its own depth (Y).
- Behind the character plane: sky 110, clouds 80 and 62, mountains 46, far hills 26, town hill 12, near
  hill 4, road 0. In front: verge -0.6, grass band -3, dark clumps at -6 and -7.
- Each layer is drawn in wide-shot design units and scaled by (12 + depth) / 12 about the wide-shot
  centre. The first frame then matches the 2D design, and every camera move gives true parallax.
- Material: Image Texture -> Emission (strength 1) mixed with Transparent by texture alpha x Object
  Info alpha (object colour alpha is a per-object fade, used for dust).
  `surface_render_method = 'DITHERED'`: depth-tested, so order is right and depth of field works on
  cut-outs. No lights, black world.
- Cut-out pieces are parented to empties. Each piece sits 3 mm nearer the lens than the one before, for
  ordering. Soldiers are 5 cm apart in depth with the leftmost nearest, so no helmet hides a face.

**Engine and colour.** EEVEE, 64 samples for the world pass and 16 for the lettering pass. View
transform Standard, look None, so painted colours come out unchanged.

**Camera.** Perspective, vertical sensor fit 36 mm, lens 33.75 mm (the frame is 7.2 x 12.8 units at 12
units distance). Slow creep 12.45 -> 12.0 while trucking with the march, then a smootherstep dolly over
frames 72 to 112 in to 5.67 units, with a small damped shake on the hit. Depth of field on, f/0.55,
focus distance = distance to the character plane each frame.

**Animation** (one pure `apply(frame)`).
- March: 16-frame cycle, hip bob 0.045 x |sin|, legs +-27 degrees in opposite phase, head, shield and
  spear following with phase lags of 0.5 to 1.0 rad. Horse legs +-24 degrees in diagonal pairs.
- Cape: a 16 x 5 grid mesh, vertex z += amp x d^1.3 x sin(5.2 d - 0.62 f), d = distance from the clasp.
- The hit: an arrow flies in over 6 frames and swaps to a "stuck" sprite with a damped wobble; 5 dust
  puffs (ease-out drift, scale 0.35 -> 1.1, fade), impact dashes for 5 frames, 4 pebbles on a parabola.
- Reaction: root scale z = 1 - 0.12 e^(-u/1.5) + 0.22 e^(-u/6) sin(0.7 u), x = 1 / sqrt(z); a head hop.
  Face swaps: smug -> shock -> worry, with a blink and a sweat drop.
- Lettering pops with a back-out ease and leaves by shrinking.

**Two passes and post.** Lettering is parented to the camera in its own collection and rendered as a
second pass (transparent film, depth of field off). Both passes are read back with the image API and
combined in numpy inside Blender: warm light leak from the sun corner (screen, max 0.20), vignette
toward warm brown (max 0.34), lettering alpha-over, static paper grain multiply.

## Render time
1.11 s/frame for both passes plus post: 170 frames in about 3.2 minutes. A still takes 1 to 2 s plus
the first paint (about 25 s). Encode with `film.sh encode out/seq out/clip.mp4` (no `--caption`).

## What goes wrong
- **Blurred lettering.** In the world pass, lettering is blurred by depth of field unless it sits at
  the focus distance, where foreground layers would cover it. Hence the second pass.
- **Dark fringes on sprites.** Resizing straight-alpha RGBA. Use premultiplied `RGBa`.
- `GaussianBlur` on a Pillow mode 'F' image raises "image has wrong mode": blur an 8-bit copy.
- Pillow draw calls reject float colour tuples: round to int.
- **Arm covers the face** on a big pose. Drop the arm instead of raising it.
- **Cauliflower dust.** Per-lobe shading on puffs. One shadow over the union reads as a cloud.
- **Dirt on the picture.** Floating dust-mote sprites read as specks; removed.
- **Silent script.** Blender's output is lost in a pipe unless `print(..., flush=True)`.

## Honest gap
- Drawing: real artists vary line weight and draw hands, folds and props from observation. These
  characters are built from ellipses and splines, and the horse is stiff (straight legs, no knees).
- Backgrounds convince at phone size but are posterised noise, not composed brushwork. Characters cast
  only a soft ellipse on the ground. No figures or life in the town.
- Only whole-piece swaps: no in-between drawings, no mouth shapes for speech, no smear frames.
- One shot. The studied channel also uses animated maps with moving borders and arrows; that is not
  built or tested here.
- No sound.

## Adapting it
Keep the ink helpers, the painted-layer helpers, the layer depth scheme, the material and the two-pass
post. Draw new sprites and layers, list them in `meta.json`, and write a new `apply(frame)`. Check dates
and names against a source before lettering them.
