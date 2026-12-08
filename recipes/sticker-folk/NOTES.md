# sticker-folk: a flat sticker-headed person in a lit 3D world

Example: `examples/sticker-folk/film.py` (a villager hauls a bucket at a stone well at golden hour; 170
frames). Target: `sheet.jpg`. Captions are part of the picture (compositor overlay).

## What makes the look
The contrast between world and people.
- The world is dense, warm and lit like a film: props everywhere, no bare ground plane, one strong mood
  (golden hour), long soft shadows, pale warm distance, glow on the sun, shallow depth of field with
  blurred foreground and background.
- The people are the opposite: a big near-white head that does not shade, a dark outline, dot eyes,
  thick brows that do the acting, a line mouth, a simple hat, a slim costume body, noodle arms, no
  fingers.
- A slow designed camera move. A 1 to 2 word caption, white with dark outline, lower centre.

## Recipe (numbers from the example)

**Engine.** Cycles, 16 samples, adaptive threshold 0.04, OpenImageDenoise, max bounces 5 (diffuse 3,
glossy 2, transmission 3, volume 0), indirect clamp 6, caustics off. Measured on the same frame:

| setting | s/frame |
|---|---|
| EEVEE 48 samples, raytracing + fast GI | 6.5 (8.5 in a run with a volume) |
| Cycles 48 spp + denoise | 12.8 |
| Cycles 24 spp + denoise | 6.8 to 7.1 |
| Cycles 16 spp + denoise (final) | 4.9 to 5.8 |
| Cycles 32 spp + volume box | 14.3 to 16.2 |

Cycles gave what EEVEE lacked at the same cost: dark contact shadows between stones, a clean long
character shadow, sun rim on pots, grass and leaves glowing from behind, warm bounce under the roof.

**Colour.** AgX, look "AgX - Punchy", exposure +0.4. AgX compresses hard: emission 1.0 renders
mid-grey. The white head is emission (1.0, 0.93, 0.82) x 5.0. The caption white is 6.5.

**Light.**
- Sun lamp: 9 degrees right of the camera axis, elevation 8.5 degrees (so it is in frame, behind the
  subject), energy 24, colour (1.0, 0.56, 0.26), angle 3.5 degrees for soft long shadows.
- Visible sun: an emissive disc 420 m away, angular radius 1.15 degrees, strength 90, visible to the
  camera only. The bloom comes from this.
- World: a hand-built gradient by view-vector Z (warm horizon to blue zenith) plus three sun-glow lobes
  (dot(view, sun) to the powers 14, 160, 1500) and noise streaks near the horizon. No HDRI.
- Fill: 6 m area from camera-left and above, 200 W, warm. Needed because everything is backlit.
- Cool kicker: 5 m area, 90 W, (0.55, 0.72, 1.0), from the right.
- Warm rim: 1.6 m area, 900 W, from back-right. With the sun 9 degrees off axis the true rim is
  hair-thin; this widens it.

**Depth haze, without a volume.** Every material ends in a Mix Shader between the lit shader and an
Emission of the haze colour (1.0, 0.56, 0.26) x 0.95, factor = (view distance 7..120 m mapped 0..1)^0.62
x 0.93. It costs nothing and respects depth of field. Air: 260 tiny emissive octahedra (3.5 to 8 mm)
drifting on sine paths; the lens turns them into bokeh specks.

**Camera.** 42 mm, vertical sensor fit 36 mm, f/1.0, focus object on the front of the head. Low push-in
from (0.20, -4.70, 0.50) to (0.06, -3.95, 0.60), half linear and half smoothstep, with 1 cm of drift.
The horizontal field is only 28 degrees: foreground objects must sit within about 0.3 m of the view axis
1.3 to 2.5 m ahead or they are out of frame.

**The sticker character.**
- Head: UV sphere r 0.36 with a pure Emission material (so it never shades), invisible to diffuse and
  glossy rays (so it does not light the hat). Outline: a dark emissive disc 1.07x the radius at the
  sphere centre, re-aimed at the camera every frame. Hands the same (sphere r 0.052, disc r 0.064).
- The face is geometry, not a texture: two disc eyes r 0.030 at x +-0.064, two capsule brows, a 9-point
  stroke mouth whose vertices are rewritten each frame (width and curve). All are children of a "face"
  empty = camera-facing basis x yaw x pitch x roll, 6 mm in front of the sphere. A head turn rotates
  that empty (yaw up to 0.56 rad): the features slide across the disc like 2D animation while the
  outline stays a circle.
- Acting channels: blink (eye Y scale), effort (inner brow ends down 0.42 rad, frown, squint), relief,
  happy (brows up, smile), a one-brow raise.
- Body: a lathe robe 0.87 m tall with subdivision, sash, scarf collar, hem band, stub legs. Head centre
  at 1.20 m, so the head is 0.72 m wide on a 0.87 m body.
- Arms: 12-point poly curves with bevel 0.038, recomputed each frame as a quadratic Bezier from
  shoulder to hand whose control point sags by sqrt(L^2 - d^2) / 2 (L = 0.57).
- Hat: lathe + Solidify, straw material with 0.3 translucency, tilting with the face.
- Action: three heaves of 24 frames, body lean +6.5 to -9.5 degrees with 5 percent squash, the bucket
  swinging as a damped pendulum kicked at each heave.

**World building.**
- One painted-material function for everything: two tones mixed by object-space noise, a finer dab
  noise, optional per-object random value and hue, optional stretched coordinates (wood grain, thatch),
  bump from the fine noise, roughness 0.75 to 0.95. No flat colours except the character's emissive
  parts.
- Ground: one grid with a per-vertex "dirt" attribute (distance to a path, clearings) that mixes grass
  and dirt tones with a noisy threshold.
- Grass: numpy-built blade strips (about 11k tufts near, 9k far, 46 in the foreground), vertex colours
  dark root to yellow-green tip, 45 percent translucent. Wind rewrites the vertices each frame:
  offset = height^2 x (0.11 sin(2 pi 0.55 t + phase) + 0.045 sin(2 pi 1.3 t + 2.3 phase) + 0.06).
- Tree and bushes: dark jittered icosphere cores + thousands of leaf cards, more golden on the sun side.
- Props: 44 individually jittered, bevelled stones; well frame, plank roof, pulley; round hut with
  ragged thatch and a glowing window; fence, crates, barrels, pots, sacks, hills, far trees.

**Post, in the Blender compositor.** Render Layers -> Glare (Bloom, threshold 7.0, smoothness 0.4,
strength 0.55, size 0.62) -> Alpha Over a full-frame float EXR overlay. The overlay holds the vignette
(alpha up to 0.62 at the corners) and the caption. Caption text is rendered once at start in a tiny
second scene (a Font object with a second dark copy using `offset` 0.075 as the outline, orthographic
camera, transparent film), read back with numpy, scaled to 6.5 and pasted 20.5 percent from the bottom.
Each frame the Image node is pointed at one of the overlays. Set `SF_FONT` to choose the font file.

## Render time
Final: 170 frames in 877.4 s, 5.16 s/frame (14.6 minutes). Scene build about 1 s. Frames are rendered
one at a time from a Python loop because vertices are rewritten per frame, so there is no motion blur.

## What goes wrong
- **Grey head.** Emission 1.9 and 3.4 were grey under AgX. 8.0 with bloom threshold 6 bloomed and
  washed the ink features. 5.0 with threshold 7.0 is white without bloom.
- **Pink-grey veil, no shafts, double the time.** A real volume box while looking into the sun. Off.
- **No sun shadows.** Sun 7.5 with fill 520: the fill flattened everything. Sun 24, fill 200.
- **Whole set in shadow.** With an 8.5 degree sun, shadows are 6.7x the object height. Far trees are
  rejected inside a 5 m corridor around the line from the set to the sun.
- **Lower half covered by grass.** Foreground blades 0.4 to 0.6 m tall at 1 m from a lens 0.5 m high.
  Cut to 0.2 to 0.36 m and pushed sideways.
- **Effort looks sad, smile looks angry.** Brow rotation sign inverted. Check a contact sheet.
- **Props not in the picture.** Placed outside the 28 degree field.

## Honest gap
- The sky is a gradient with faint streaks, with no sculpted clouds with lit edges.
- No visible light shafts through the tree; haze is a distance tint only.
- Materials are noise-painted. No hand-painted textures, edge wear or brush strokes, so close surfaces
  look clean and slightly like clay.
- The character has one pose family: no walk, no squash on the head, no mouth shapes for speech, no
  secondary motion on robe or scarf. The far arm passes close to the scarf.
- No motion blur. At 16 samples fine blades in the blurred foreground can shimmer between frames.
- One shot; the studied channel cuts about every 3 seconds. The caption is static, in a system font.
- No sound.

## Adapting it
Keep the character kit, the painted-material function, the haze mix, the light rig and the compositor.
Build a new set from the same prop functions and write a new `apply(frame)`. A new mood means a new sun
colour and angle, and the haze colour must follow the sun colour.
