# human-xray: a realistic person, then an X-ray cutaway

Example: `examples/human-xray/film.py` (a man turns, puts a hand on his chest, the torso turns to glass
and shows a beating heart; 165 frames). Target: `sheet.jpg`. Captions are added by the encode step.

This is the only look that uses a downloaded asset: one rigged character. Everything else (heart, ribs,
spine, park, sky, lights, animation) is built by the script.

## The character
Microsoft Rocketbox `Male_Adult_01`, MIT licence, from https://github.com/microsoft/Microsoft-Rocketbox.
Get it with `scripts/get_character.sh` after the user agrees: 9 files, 89.9 MB (the facial FBX, seven
2048 px TGA textures, the licence). It lands in `<skill>/assets/rocketbox/Male_Adult_01`, which git
ignores. `film.py` finds it there, or set `CINE3D_CHARACTER=/path/to/Male_Adult_01`. Keep the licence
file with the character and never copy the files into a repo.

What the FBX is: one mesh, 4,025 vertices / 7,440 triangles, 3 material slots (body, head, opacity =
hair cards and lashes), an 80-bone 3ds Max Biped (`Bip01 ...`, with eye bones and 5 x 3 finger bones
per hand) and 173 shape keys (ARKit `AK_*`, FACS `AU_*`, visemes). Blink is `AU_45_Blink`.

## Import facts (each cost a debugging round)
1. `bpy.ops.import_scene.fbx` gives the right size: 1.82 m tall, feet at z = 0. No scale fix.
2. The FBX carries a take that animates the armature object, so any `frame_set` snaps the rotation back.
   Call `animation_data_clear()` on armature and mesh and remove all actions right after import.
3. Forward axis: average the left and right `Toe0 - Foot` vectors. One foot alone is splayed about 20
   degrees.
4. The armature origin is at the pelvis, not the floor. Add the ground offset in character-space maths.
5. Skin and clothes share the `body` texture. Skin mask = linear R - G mapped 0.09..0.20 to 0..1 (skin
   is the only red-over-green area).
6. The head texture also holds the eyeball (UV u 0.19 to 0.37, v < 0.165) and mouth interior (u < 0.19,
   v < 0.42). Mask by UV box; the eye gets roughness 0.04 + coat 1 and no subsurface.
7. Hair cards: alpha from the opacity TGA with `alpha_mode = 'CHANNEL_PACKED'`, remapped 0.08..0.75 to
   0..1.
8. A Subdivision modifier (render level 1) after the armature works with the shape keys and removes the
   low-poly outline. Level 2 looked the same in a medium shot and cost about 1 s/frame more.

## Recipe

**Engine.** Cycles on the GPU, 20 samples, adaptive threshold 0.03, OpenImageDenoise, motion blur
shutter 0.5, bounces 6 total / 16 transparent, persistent data on.

**Colour.** AgX, look "AgX - Punchy", exposure 0.

**Skin.** Principled, subsurface method `RANDOM_WALK_SKIN`, weight = skin mask, radius (1.0, 0.28, 0.14),
scale 0.008 m, subsurface IOR 1.4. At 0.011 the face washed out to pale wax. Roughness from the
specular texture mapped to 0.50..0.34 plus fine noise. Normal map strength 0.55. Cloth roughness 0.86,
sheen 0.35. The head texture is paler than the arms: head saturation 1.18 / value 0.96, body value
1.06, or the face reads grey next to orange arms.

**X-ray shell.** One node group appended to the body and head materials:
Mix(Transparent (0.86, 0.95, 1.0), blue Emission (0.10, 0.50, 1.0) x 3.2) with factor
0.05 + 0.92 * Facing(blend 0.42)^1.6, so edges glow and the middle is clear. It replaces the normal
surface where `xmask * xray * 1.5` crosses 0.17..0.47.
- `xmask` is a per-vertex attribute written at build time: the sum of skin weights of pelvis, the three
  spine bones and both clavicles (1.0) plus the neck (0.35). The torso fades, head, arms and hands stay
  solid, and the edge follows the skin weights, so it is soft.
- `xray` is a custom property on the mesh object, keyframed 0 to 1 over frames 86 to 118, read by an
  Attribute node of type Object.

**Organ.** The heart is metaballs (5 ellipsoids + 3 tubes of balls) converted to a mesh, then Smooth +
subdivision. Red subsurface + coat 0.6, voronoi "distance to edge" for vessel lines, emission driven by
a keyframed `glow` property. Scale is keyframed with a lub-dub curve at 70 bpm (25.7 frames per beat,
-8.5 and -4 percent). A halo sphere around it (Mix of Transparent and red Emission by (1 - Facing)^2.4)
gives glow without the compositor, and a red point light (14 W x beat) lights the hand.

**Skeleton.** 8 pairs of rib arcs (NURBS, 5.5 mm bevel) and 17 flattened spheres for the spine, pale
blue emission mixed with transparent, parented to the `Bip01 Spine2` bone so they breathe with the
chest. The opaque torso hides them for free in the first half.

**Animation** (no clip retargeted; computed per frame and baked to keys):
- Every rotation is a delta D in armature space, converted to the pose bone's local quaternion with
  q = R^-1 * Dp^-1 * Db * R (R = rest orientation, Dp = parent's delta). This avoids guessing Biped
  bone axes.
- Arms: shortest-arc rotation of the rest bone direction to a wanted direction. Clavicles -5.5 degrees
  to drop the A-pose shrug.
- Hand to chest: analytic two-bone IK along a quadratic Bezier wrist path, frames 40 to 80. The palm
  normal (cross product of finger roots) is turned to face the chest, half of that twist on the forearm.
  Chest depth is read from mesh vertices; the wrist stops 3 cm in front of it.
- Fingers curl about (finger direction x palm normal): relaxed 10/20/14 degrees, flattening on the chest.
- Head turn: the eyes lead by up to 22 degrees, then neck (frames 20 to 50), head (23 to 56), chest
  (26 to 70); the head dips 3 degrees mid-turn. A blink
  hides the turn. Blinks at 31, 112, 150.
- Breathing: 3.6 s cycle on the three spine bones (0.4/0.9/1.3 degrees), clavicles with a lag, a
  nostril shape key. Small head motion from slow sines.
- Face: smile `AU_12` 0.10 to 0.42, cheek raiser 0.30, brow flash in the turn, lid droop 0.14 (without
  it the eyes stare).

**Light.**
- Sky Texture `MULTIPLE_SCATTERING`, sun elevation 40 degrees, sun disc off, world strength 0.11.
  Camera rays see a separate copy (saturation 1.9, tinted (0.62, 0.86, 1.25), 1.5x), switched by Light
  Path "Is Camera Ray". Without it the sky is pale grey-blue through AgX.
- Sun lamp: strength 6.0, angle 2.5 degrees, (1.0, 0.93, 0.82), from front screen-right (azimuth 48,
  elevation 40).
- Rim: 1 m area, 1500 W, behind-left and above. Fill: 2.5 m area, 22 W, pale blue, camera-left.
  Eye light: 0.7 m area, 90 W, specular only.

**Camera.** 85 mm, f/2.4, focus on the face, slow push from 2.62 m to 2.30 m, camera at 1.30 m aimed at
1.415 m, so the top half of the frame is sky.

**Background.** Grass plane, pale path, 10 displaced-icosphere trees at 16 to 62 m, a hedge line at 75 m,
hill spheres at 420 to 520 m. All blurred by the lens, so it can be simple.

**Post.** `film.sh encode out/seq out/clip.mp4 --caption "FEEL THAT?@6-84" --caption "YOUR HEART@90-165"`
(the example used Arial Black 78 px).

## Render time
Final: 165 frames in 692.6 s, 4.2 s/frame (11.5 minutes). Break-down from tests: about 2.5 to 3 s fixed
per frame, about 2 s for the denoiser, the rest samples. 24 samples + subdivision 2 took 7.7 to 8.8 s;
10 samples with no denoiser 3.5 s. The first frame of a run adds about 3 s for the import. The GPU
denoise flag made no measurable difference.

## What goes wrong
- **Horror mask.** Fading the whole body shows eye sockets and teeth geometry. Keep the head solid.
- **Organ hidden.** A solid sternum and ribs that close at the front covered the heart. The ribs stop
  at about 150 degrees, which is not anatomical.
- **Invisible rim.** 420 W was lost against the sun; 1500 W reads.
- **Grey face, orange arms.** Apply the head/body colour correction.
- **Rotation snaps back.** The FBX take (import fact 2).
- **Black sky, hard skin.** EEVEE. Use Cycles for this look.
- **Hand through the chest.** There is no collision. For another avatar, re-check the chest depth probe.
- At 14 to 20 samples the denoiser makes hair cards slightly painterly and smooths skin pores.

## Honest gap
- The face is the weak point. Rocketbox heads are 2020 game/VR quality: about 3,000 polygons, eyes are
  textured spheres with no cornea bulge, hair is a painted cap plus a few cards, teeth are flat. In a
  medium shot it reads as a good video-game character, not the near-film humans of the studied channel.
  It does not hold in a close-up.
- Body, clothes and hands hold at this distance. The shirt has baked wrinkles only, no cloth simulation.
- The rig has no twist bones, so a strong forearm rotation would candy-wrap. One clear action per shot.
- The inside is a hollow shell with stylised ribs and a metaball heart. The studied channel uses
  anatomically modelled organs and a full glass body.
- Good for mid and wide shots of an everyman doing one action, and for cutaways. Not for hero close-ups.
- One character only (an adult man). Other Rocketbox avatars are untested here.

## Adapting it
Keep import, materials, lights, camera and the rotation-delta method. Change the action (the IK target
and the timing), which bones feed `xmask`, and the organ. Check any medical claim before captioning it.
