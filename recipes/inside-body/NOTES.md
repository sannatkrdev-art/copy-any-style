# inside-body: macro shot inside the body

Example: `examples/inside-body/film.py` (red blood cells in a vessel, 165 frames). Target: `sheet.jpg`.
Captions are added by the encode step, so stills have none.

## What makes the look
- One sharp subject, everything else soft (very shallow depth of field). Readable in one second.
- Bright, saturated, clean colour. Glossy wet highlights and a rim of light on the subject.
- A warm glow in the depth, so the background is never empty or grey.
- Locked or slowly pushing camera. A 2 to 3 word white caption with a dark outline, low centre.

## Recipe (numbers from the example)

**Engine.** EEVEE (`BLENDER_EEVEE`), 32 samples, raytracing on (screen trace), fast GI on, jittered
bokeh depth of field (`use_bokeh_jittered`, overblur 8), motion blur shutter 0.5 with 1 step. Volumetrics:
tile size 2, 96 samples, range 0.02 to 36, volumetric shadows off.

**Colour.** View transform Standard, look Medium High Contrast, exposure -0.55. AgX, AgX Punchy and
Khronos PBR Neutral all turned the scarlet salmon or pale.

**Compositor.** One Glare node: Bloom, threshold 2.0, strength 0.2, size 0.55.

**Scale.** Work in small units: vessel radius 1.0, red cell radius 0.17, white cell 0.27. Everything
below (light watts, SSS scale, f-stop) depends on this scale.

**Hero mesh.** A red cell is the Evans and Fung biconcave profile revolved:
z(rho) = 0.5 * sqrt(1 - rho^2) * (0.81 + 7.83 rho^2 - 4.39 rho^4) micrometres, R = 3.91. 28 rings x 56
segments (hero 48 x 96). A `rho` vertex attribute darkens the base colour to 0.5x at the dimple centre;
without it the dimple does not read. Use the real shape of your subject where a formula exists.

**Cell material.** Principled. Base colour from a ramp (0.30, 0.004, 0.012) to (0.68, 0.018, 0.02) to
(0.95, 0.075, 0.03), driven per instance by an attribute (Attribute node, type Instancer) so no two
cells match. Low-frequency noise multiply 0.78 to 1.1. Subsurface weight 1, radius (1, 0.16, 0.08),
scale 0.022. Roughness 0.32. Coat 0.6, coat roughness 0.12 (this is the wet highlight).

**Crowd.** 400 cells as geometry-nodes instances on a point mesh, one prototype mesh. Each point stores
its speed, tumble axis, tumble rate, phase, scale and colour value. Speed follows Poiseuille flow:
v = 1.7 * (1 - 0.93 r^2) with a 0.9 to 1.1 random factor, so the centre is fast and the wall slow. The
node tree wraps y over a 32 unit window and rotates by axis-angle(axis, phase + rate * t). A pulse is
added as t_eff = t + 0.055 * sin(2 pi * 1.1667 * t) (70 beats per minute). Fixed seed.
Six white cells: icosphere level 5 displaced by voronoi bumps, pale pink, at radius 0.64 to 0.67,
0.55x the flow speed, rolling.

**Clear lane.** No cell streamline is placed within 0.5 units of the camera line. Only the hero travels
in that lane, on an explicit path (0.45 to 1.23 units ahead of the lens over the clip).

**Wall.** A tube of 128 x about 330 quads with baked folds (noise 0.09 + lengthwise pleats 0.04 + ring
bulges 0.05). A geometry-nodes modifier pulses the radius by 4.5 percent as a travelling wave.
Material: Principled with subsurface (weight 0.8, scale 0.25), magenta-red ramp on stretched noise,
roughness 0.22, coat 0.8, bump 0.35, mixed 14 percent Translucent, emission 0.03.
`visible_shadow = False` on the wall, so lights outside the tissue reach the cells.

**Glow.** A cylinder with Principled Volume: density 0.05, colour (0.7, 0.3, 0.17), emission
(1, 0.30, 0.05) x 0.09. Every light has `volume_factor = 0`. The warm glow in the distance is volume
emission adding up with depth, not light scattering.

**Lights** (area discs parented to the camera rig; position relative to the rig, size, watts):

| light | position | size | watts | notes |
|---|---|---|---|---|
| RimL | (-2.6, 3.4, 1.6) | 1.6 | 320 | warm white, transmission factor 0.3 |
| RimR | (2.7, 4.6, -0.4) | 1.8 | 210 | warmer, transmission factor 0.3 |
| Back | (0.25, 13, 0.35) | 2.3 | 160 | orange, far down the vessel |
| Key | (-1.5, 0.75, 1.2) | 0.7 | 62 | no shadow, transmission 0 |
| Fill | (0.9, -1.4, -0.9) | 1.6 | 3 | no shadow |
| Kick | (0.5, 2.0, 0.5) | 0.5 | 16 | aimed at the hero, specular factor 0.35 |

World: (0.5, 0.08, 0.05) x 0.03.

**Camera.** 27 mm on a 36 mm vertical sensor, f/0.42 (that low because the scene is 1 unit across).
Drifts forward at 0.45 units/s, slightly off the vessel axis, pitch 4.5 and yaw 3 degrees, about 1
degree of sway. A focus object moves from 3.4 units ahead to the hero between 1.15 s and 2.05 s (the
rack focus is the "reveal"), then stays on the hero.

**Post.** `film.sh encode ... --caption "red blood cells"` (the example used Arial Rounded Bold,
74 px, 7 px border, y = 0.775 h).

## Render time
EEVEE at these settings: a 6-frame test measured about 5 s/frame; the final 165 frames took 1071 s, 6.5
s/frame (17.9 minutes) while other renders shared the machine. Cycles on the same scene: about 10 to 14
s/frame at 14 to 24 samples with the volume, about 8 without, plus about 3 minutes of Metal kernel
compiling on the first run.

## What goes wrong
- **Pastel pink frame.** Lights too strong for a 1-unit scene; the first pass was about 8x over.
- **Flat, waxy cells with no dimple.** Subsurface scale too large (0.11). 0.022 works at this scale.
- **White hot spots on the wall.** Lights just outside a translucent wall. Lower `transmission_factor`
  per light.
- **Dirty olive smudges near the hero** (Cycles). Lights scattering in the volume make every cell cast a
  shadow shaft. `volume_factor = 0` on all lights.
- **Grainy blotches** (Cycles). A bright light disc visible to the camera under strong depth of field.
  Make it invisible to the camera.
- **Salmon reds.** AgX. Use Standard.
- **Something huge and blurred crosses the frame.** A cell in the camera lane. Enforce the clear lane.
- `modifier[identifier] = obj` on a geometry-nodes modifier fails in 5.3; set the Object Info node.

## Honest gap
- Subsurface in EEVEE is screen-space. Thin parts do not glow from behind the way a path-traced render
  does; the rims come from highlights and the kick light.
- The wall pulse is in the geometry but is hard to see once the focus racks to the hero.
- In the first second two pale cells near the lens show as soft whitish streaks.
- The far glow is yellow-gold with slightly muddy shapes where distant cells overlap it.
- Motion blur is EEVEE's 1-step blur. No branching vessels, no cell pattern on the wall, no platelets.
- One shot, one caption, no sound. The studied channel cuts every 1 to 2 seconds with narration and
  uses sculpted anatomy.
- At 6.5 s/frame the example ran over the 15 minute target it was built to.

## Adapting it
Keep the camera rig with its lights, the colour management, the volume glow and the clear-lane rule.
Replace the hero mesh and the crowd. For another organ, change the wall ramp and the glow colour first,
then re-balance exposure by eye.
