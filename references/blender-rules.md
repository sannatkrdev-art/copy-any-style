# Building in Blender: the rules that cost a render round to learn

From the cine3d skill and the two finished narrated films made with it (an 18-shot and a 12-shot film of 30 to 40 s),
folded in here. Blender 5.3, Apple M4 (16 GB). Other machines are not measured; without a GPU expect several times
slower.

## The film.py contract

- **One film.py builds everything from nothing** under `--factory-startup`: no .blend file, no state from a previous
  run. Change one number, render the same frame, compare.
- **A pure function of the frame number.** Keyframes computed from formulas, or an `apply(frame)` that sets every
  transform. Fixed seeds, no physics caches. Frame 85 rendered alone must equal frame 85 in the final run.
- **CLI after `--`:** `shots`, `still <frame> <out.png>`, `render <a> <b> <dir>` (frames named `f_0001.png`). The
  kits get this from `animstyle_bpy.parse()` / `run()`.
- **A shot table.** For more than one shot keep ONE film.py. Each shot has a name, a set and frames. `still` and
  `render` build ONLY the set of the shot that owns the frame and key only frames a-1..b+1. Animation functions take
  shot-local time; anything continuous across cuts (a heartbeat, a walk) takes film time. Render each shot into its
  own folder (`film.sh render-all`) so a failed shot is re-rendered alone.
- **Numbers still being tuned come from environment variables** with the final value as default (`SAMPLES`,
  `EXPO`, light gains, `PCT` for resolution percentage: one name in every kit). Fast A/B without editing.
- **Print with `flush=True`.** Blender's output is lost in a pipe otherwise.
- Keyframes give motion blur; a Python `apply(f)` loop can rewrite meshes every frame but gets none. Choose per set.
- Optional `check` mode: numbers without a render (foot slide, subject distance), run outside the lock.

## Voice first, then the shot table

If the film has narration, make the voice before the shot table and cut on line starts minus 0.09 s
(`animstyle_bpy.voice_cuts`). TTS speed is not predictable (planned 2.8 words/s, got 3.4): fix the length with
pauses between lines, a small tempo change (0.96) or a tail on the last shot, never with a second paid generation.
Compare the voice's words per second with the profile's `build.voice.words_per_s`.

## Stills first, animatic second, render last

1. Render one still of the hardest shot at full size and LOOK at it with the Read tool. Fix; expect 4 to 8 rounds.
   Run `scripts/still_stats.py` on it against the profile for brightness, contrast, colour and palette.
2. `film.sh animatic film.py out/anim`: three half-size stills per shot (+0.2 s, +0.6 s, end). Ask of every row:
   different from the row before, readable at 0.6 s, lit, nothing cut by the frame or crossing the lens?
   54 half-size stills take about 3 minutes.
3. Time one frame per set, multiply, tell the user the total before the full render.

When a still is wrong and you cannot see why, switch parts off (one light, the volume, the compositor) with an env
var. Guessing five things at once cost more rounds than it saved.

## Fast camera (the profile sets how fast)

- Default to a designed move per shot. `whip(u) = (1 - creep) * spring(u, tau) + creep * u`: most of the distance
  early with an 8 % overshoot, then a creep. The kits pick `tau` so the share of the move in its first quarter equals
  the profile's measured `front_share`, and pick locked / whip / steady per shot in the measured proportions.
- Readability: the subject is sharp and centred by 0.5 s. Check stills at +0.2 s, +0.6 s and the end.
- Focus distance = depth of the focus point along the view axis, keyed every frame. Key one frame before and after
  the rendered range so motion blur has data at the cut.
- Handheld: sums of 3 sines. Positional 0.004-0.006 m at human scale, 0.008-0.012 in a 2-unit macro set; the kits add
  the profile's measured shake as rotation jitter.
- Nothing may cross the lens. Keep a clear lane around the camera path; place the hero on an explicit path.
- With a long lens the field is narrow (vertical fit uses the 24 mm sensor height); compute what is in frame.

## Engine and colour, per look

- **Macro (route 1): EEVEE, Standard + Medium High Contrast, exposure about -0.55.** AgX, AgX Punchy and Khronos PBR
  Neutral turned saturated scarlet into salmon. Cycles with a volume took 10-14 s/frame against about 5 for EEVEE.
  EEVEE subsurface is screen-space, so thin parts do not glow from behind.
- **Daylight people and objects (route 1), stylised worlds (route 2): Cycles 16-24 spp + OpenImageDenoise, AgX
  Punchy.** Sun, sky and skin need the highlight roll-off. AgX compresses: emission 1.0 renders mid-grey, a white
  sticker needs about 5, and bloom threshold must sit above it (7). A plain sky goes grey-blue: give camera rays a
  more saturated copy.
- **Flat and painted (routes 3, 4): EEVEE, Standard + None**, so a hex colour comes out as that hex colour.
- "EEVEE is faster" is not a rule: it was faster only with a volume. A Cycles frame has a fixed 2.5-3 s scene sync plus
  about 2 s of denoise, so samples below 14 save little.

## Light and scale

- Light power depends on scene size (watts go with the square of the scale). A 1-unit macro set uses 3 to 900 W; a
  human-scale daylight set a sun of 6 to 24 and areas of 20 to 1500 W. Set exposure by looking, never by formula.
- **Rig that turns with the camera:** key, rims and fill on an empty that sits on the subject and copies the camera
  rotation each frame (`macro_rig` + `key_camera(rig=...)`). A rig that only translates loses the rim as soon as the
  camera orbits.
- **Glow card instead of a volume:** an emissive plane with a spherical gradient behind the subject on the rig
  (`glow_card`) gives a warm depth glow at no cost. Generated coordinates of a flat plane have z = 0: map with
  scale (2, 2, 0) or the gradient is black.
- Do not let lights scatter in a volume (`volume_factor = 0`); put distance haze in materials (Camera Data > View
  Distance). Forests with material haze rendered at 3.7-6.5 s/frame.
- A low sun makes shadows 6-7x the object height; keep tall things off the line between set and sun.
- Backlit scenes need a fill and a separate rim; a rim at 420 W was invisible against a sun of 6, 1500 W worked.
- **Weather as one value:** one keyed value read by material fog, world mix, sun and shaft cards lets a set be
  overcast, sunny or change mid-shot. Shaft cards cost 1.5-2.5 s/frame.
- **Set dressing vs lens:** scatter with three exclusions computed from the shot: the walked lane, the camera
  positions and the camera-to-subject sightline. Without them a fern covers the lens in every low tracking shot.

## People (route 1) and X-ray

- Rocketbox avatars (MIT, `scripts/get_character.sh`, only after the user says yes): the FBX stores texture paths
  of the authors' machine; `animstyle_bpy.import_character` relinks them by file name. Remove the FBX take
  (`animation_data_clear()`), or every `frame_set` snaps the pose back.
- Motion clips: bake every bone's world rotation per frame with the clip's root (on `MotionExtractionHelper`) taken
  out, then retarget by world orientation, never by copying f-curves (the clip's rest pose is not the avatar's bind
  pose). Root speed comes from the clip itself, never from a chosen speed, so the stride matches; drive the path
  line, footprints, footstep sounds and camera from the same per-frame root. Foot slide measured 0.8-2.4 cm mean.
  No IK lock: feet can slip for 0.3 s where two clips cross-fade. Full recipe: route-1 `recipes/human-xray.md`.
- Split a pose into `ctl(frame)` (how much hand, x-ray, smile) and `pose(ctl)`; anchor organs on the rest pose.
- The glass shell veils the lens closer than about 0.5 m: multiply its emission by view distance mapped 0.16..0.50 m.
- A procedural jog that reads: thigh -46 deg and calf +78 deg on alternating half-sines at 1.45 Hz, pelvis bob 2.8 cm.
- The same organ renders pale pink under AgX daylight and deep red under EEVEE/Standard: expect a colour jump.

## Blender 5.x API, as actually hit (5.3)

When a call fails, inspect the real API (`dir(x)`, `bpy.types.X.bl_rna.properties.keys()`) instead of guessing.
- EEVEE's engine id is `'BLENDER_EEVEE'`. Enum lists can be empty in background mode until set: assign the string
  and wrap the look in `try`.
- The compositor is a node group: `bpy.data.node_groups.new(name, 'CompositorNodeTree')`, an output socket from
  `interface.new_socket`, a `NodeGroupOutput`, then `scene.compositing_node_group = group`. Glare settings are input
  sockets: `glare.inputs['Type'].default_value = 'Bloom'`.
- `ShaderNodeMix` sockets share names; select them by identifier: `A_Color`, `B_Color`, `Factor_Float`,
  `Result_Color` (`animstyle_bpy.sock`).
- A geometry-nodes modifier input cannot be set to an object with `modifier[identifier]`; set the Object Info node.
- F-curves live in `action.layers[].strips[].channelbags[].fcurves`, not `action.fcurves`. Set
  `preferences.edit.keyframe_new_interpolation_type = 'LINEAR'` once instead of walking f-curves.
- The sky texture type is `'MULTIPLE_SCATTERING'` (Cycles). Sun disc off, a sun lamp for the light.
- Alpha cut-outs in EEVEE: `material.surface_render_method = 'DITHERED'`. Packed alpha: `alpha_mode = 'CHANNEL_PACKED'`.
- A Font object's digits can be hidden when not facing the viewer with Mix(Transparent, Emission) by
  dot(True Normal, front) mapped 0.86..0.97; extrude 0 or the side faces show.
- Metaball surface radius is about 0.4 x the element radius at threshold 0.6.
- Blender's Python has numpy but no Pillow: draw in a pre-step with a normal Python, use ffmpeg `drawtext`, or
  build shapes as curves (routes 3 and 4 do).

## Render time (measured)

| set | setting | s/frame |
|---|---|---|
| route 1 macro, no volume (hero organ, fibres, graphics) | EEVEE 36 samples, jittered DOF, motion blur | 1.4-3.2, up to 5 when emissive surfaces fill the frame |
| route 1 inside a vessel | EEVEE 32 + volume | 5-7.1 |
| route 1 person in daylight | Cycles 20-24 spp + denoise | 3.8-4.7, 5.8 inside the glass torso |
| route 1 person in a code-built forest | Cycles 20 spp | 3.7-4.8 overcast, 5-6.5 with sun shafts, 2.6-3.7 open field |
| route 2 sticker world | Cycles 16 spp + denoise | 5.2 (full example), 1.6-2.9 (kit still) |
| route 3 multiplane | EEVEE | 0.7-1.1 |
| route 4 flat vector | EEVEE 16 | 0.3-1.1 |

- A single still costs more than a frame in a run (start-up, build, kernel load); a 5-frame test under-predicted the
  final run by 20 to 30 %.
- A 30 s film is 900 frames: at 4 s/frame that is 1 hour. Say this before the user asks for "a full film".

## One render at a time

Renders that share the machine slow each other (5 s/frame alone became 6.5) and share memory. `film.sh` takes a lock
folder before every render and frees it after, also on failure. If anything else on the machine renders, point
everything at the SAME lock with `ANIMSTYLE_LOCK=<folder>`; two tools with two lock paths do not exclude each other.
Never hold the lock while you edit. Do not start a second render in parallel or in a subagent.

## Self-check before you say a film is done

- Looked at full-size stills of the first, middle and last frame, not only sheets?
- Subject reads in one second, one sharp thing, the rest softer?
- Any area flat grey, empty, blown out, cut by the frame or crossing the lens?
- Captions inside the frame and not over a face (the encoder warns when a card is too wide)?
- Same frame renders the same picture twice?
- MP4 is h264 yuv420p with the expected frame count (encode prints it)?
- Did you play the MP4 and listen to it? If not (the model cannot), say so plainly.
- `check.py` run, report given to the user with its "statistics only" note?
- Original content only, facts checked, "in the style of", no channel character, logo, shot or script?
