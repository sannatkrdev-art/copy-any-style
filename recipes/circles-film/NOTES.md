# NOTES: "Why lost people walk in circles" (28.67 s, 12 shots, 860 frames, 720x1280 @ 30 fps)

Made with the cine3d skill (human-xray look without the X-ray: Rocketbox people, Cycles, AgX Punchy) and the heart-film
tools. Not affiliated with any channel; the story-Short format was studied, nothing was copied. One file, `film.py`,
builds every shot from nothing; the shot table comes from the narrator's word times in `voice/timing.json`.

## How to rebuild
```
blender -b --factory-startup -P tools/bake_clips.py           # once: Rocketbox motion FBX -> clips.npz (24 clips, 6.9 MB)
tools/animatic.sh [shots]    # 3 half-size stills per shot (+0.2 s, +0.6 s, end) -> out/animatic.jpg
tools/render_all.sh          # every shot into out/seq/sNN through the skill wrapper, lock = COPYSTYLE_LOCK
python3 tools/mix_audio.py       # voice + footsteps + air + whooshes -> out/audio.wav
tools/finish.sh --rm-seq     # captions, sound, out/film.mp4, 2 fps out/sheet.jpg, delete PNGs
blender -b --factory-startup -P film.py -- check <frame>      # foot-slide numbers for that frame's shot, no render
```
Assets: `../assets/rocketbox/` (Male_Adult_01, Male_Adult_05, Female_Adult_08, Animations/). `CINE3D_ASSETS` overrides.

## Voice
ElevenLabs "Brian" through the owner's own ElevenLabs script (not included): 12 calls, one per line, made once (gap 0.28 s,
extra 0.2-0.25 s at four turns). 80 words came out at 27.77 s (2.88 words/s with pauses), so no tempo change was
needed; the film adds a 0.9 s tail. Word times are the pipeline's character alignment. Kokoro was not needed.

## Per-shot table (final run, Apple M4, Cycles 20 spp + OIDN, motion blur 0.5, one render at a time)
| shot | frames | s | picture | camera move | s/frame |
|---|---|---|---|---|---|
| s01 | 1-76 | 2.53 | grey forest, hiker walks at camera looking round; his glowing path is a closed circle | whip-in, then boom up 12 m | 4.8 |
| s02 | 77-147 | 2.37 | sunny forest, boots then profile | low track beside the feet, whip up to profile | 6.5 |
| s03 | 148-196 | 1.63 | behind him, sun shafts die, forest turns grey (weather value 1 -> 0) | sink and tilt up into the trees | 5.0 |
| s04 | 197-242 | 1.53 | he walks up to the birch with the orange blaze and stops (walk_stop clip) | whip push past the trunk | 3.7 |
| s05 | 243-298 | 1.87 | he looks down and points at a trail of (glowing) footprints | low whip arc toward him | 4.4 |
| s06 | 299-359 | 2.03 | field: two researchers (clipboard, yellow GPS) watch the blindfolded woman set off | whip-in from high and wide to over-shoulder | 3.7 |
| s07 | 360-429 | 2.33 | her feet, then the blindfold in profile | low track, whip up | 3.2 |
| s08 | 430-541 | 3.73 | behind her, up into a top-down map; path draws itself into two loops; 20 m bar | crane-up to 46 m, time speeds up to 41x | 2.6 |
| s09 | 542-585 | 1.47 | her legs from the front, low | backing track, 58 mm | 3.3 |
| s10 | 586-687 | 3.40 | dashed true line, cyan "straight ahead" arrow drifting off it, she follows the arrow | rise behind her | 3.5 |
| s11 | 688-757 | 2.33 | sunny forest, he walks a straight glowing line into the shafts | crane down behind him | 6.4 |
| s12 | 758-860 | 3.43 | he stops, points at a far peak through a gap in the trees | 62 degree whip orbit behind him, settle | 4.8 |

Total render **3689 s = 61.5 minutes** for 860 frames (4.3 s/frame average), inside the 75 minute budget. Tests before
it: about 60 half-size stills (3-4 s each) and two animatic passes. Timing tests of 4-6 frames predicted 3.7 s/frame;
shots with the sun on (26 crossed shaft cards = transparent bounces + tree shadows) took 5-6.5, overcast and field 2.6-4.8.

## How the motion clips were imported and retargeted
- The Rocketbox clips (`*.max.fbx`, 3ds Max Biped) import in Blender 5.3 with `import_scene.fbx` as an armature
  "Bip01" (121 bones) plus an empty `MotionExtractionHelper`. In the `motextr_xy` folder the helper carries the root
  motion (walk_neutral: 32-frame loop, 1.496 m per cycle; f_walk_slow_01: 45 frames, 1.331 m). The avatars' 80 bones
  are a subset with the same names; male avatars have exactly the clip skeleton (pelvis 0.895 m), the woman 0.923 vs 0.919.
- `tools/bake_clips.py` writes per clip and frame: every bone's WORLD quaternion with the helper's position and yaw
  taken out, the pelvis position relative to the helper, the helper's (x, y, yaw), foot and toe heads.
- `film.py` puts a clip on an avatar by world orientation, not by copying f-curves (the clip file's rest pose is not
  the avatar's bind pose): E = G_clip * G_rest^-1 per bone, rebuilt down the hierarchy as E_b = E_parent * (Ec_parent^-1
  * Ec_b) so a layer on one bone (head look, pointing arm, blindfold arms) carries its children; pose quaternion
  q = G_rest^-1 * E_parent^-1 * E_b * G_rest. The armature object carries root position and heading.
- A `Track` is a list of clip segments with cross-fades. Each frame the root advances by the blended clips' own root
  delta, and heading turns by kappa(distance) * step. The same integration gives the glowing path ribbon (attribute s
  = distance, revealed by a keyed `head` property), the footprints (first frame a foot is flat) and the footstep
  frames for the sound (`out/anim/steps_sNN.json`, 40 steps).
- Clips used: m_walk_neutral, m_walk_stop, m_idle_look_around_01, m_idle_neutral_01, m_documents_note, f_walk_slow_01,
  f_walk_neutral, f_idle_breathe_01. Downloaded but unused: run, bruised, stroll, start, turns, shrug, thoughtful,
  scratch head, presentation, documents_check, the other look-arounds. No procedural walk was needed.

## What worked for foot contact
- Root speed comes from the clip itself, never from a chosen speed, so the stride always matches.
- `film.py -- check` measures how far the ankle moves while the foot is flat: mean 0.8-2.4 cm, worst 3.5 cm (s12, the
  stop), about 2 cm in the forest walks, about 1 cm for the woman. Part of that is the foot rolling. On the 10 fps
  strips of s02 and s07 the planted boot stays on its spot.
- Bending the path (radius 6.2 m in s01, 6.4 m in s10) adds no visible slide.
- Not solved: there is no IK lock, so where two clips cross-fade (idle -> walk in s06, walk -> stop in s04/s12) the
  feet can slip for about 0.3 s. Those moments are far from the camera or short.

## What was checked by eye, and what was not
- Checked: two animatic passes (fixed: fern and grass in front of the lens, birch out of frame, head pitch sign,
  pointing direction, researchers cut by the frame, path ribbon too wide near the camera, scale bar under the caption,
  headless framing in s09, dark hiker in sunny shots). One full-size frame of s04. After the render: the whole film at
  2 fps (58 frames, out/sheet.jpg) and 10 fps strips of s02 and s07 (out/check/).
- Not checked: **the film was never played as video and the sound was never heard.** Motion feel, whip strobing, cut
  rhythm, caption timing against the voice, footstep sync and tone, whoosh and air levels are untested by eye/ear
  (measured only: voice rms -22.8 dB, effects rms -34.5 dB, peak 0.90). s12 was changed (left arm, orbit side) after
  the last animatic and first seen in the final sheet. Frame reproducibility was not re-tested.

## Known flaws
- The blindfold is a fitted band and reads a little like a red visor. Trees are low-poly spruce shapes; ferns are large.
- s07 starts over bare ground (tufts are cleared round the camera path too widely); s09 frames hips to feet only.
- s05: the old footprints glow orange so they read; real prints (dark sole marks) are faint in the other shots.
- s08 is a time-lapse: the walker dot moves up to 41x real speed along the film's own curvature function. It is an
  illustration of the recorded kind of path, not a GPS track. Loop about 17 m across.
- s10 exaggerates: she turns on a 6.4 m radius within a few steps so the drift shows in 3.4 s.
- s06: the second researcher is the hiker avatar with tinted clothes; the clipboard is mostly hidden by his body.
- The far peak in s12 is a plain blue cone. Sunny forest shots are hazy beige; the hiker is back-lit and darkish.
- "TWENTY METRES" nearly fills the frame width. Face is game quality (front-on medium shots in s01, s04, s05).
- Forest layout is re-scattered per shot (kept clear of path and sightline), so only the blazed birch is "the same".

## Further proposed skill edits (beyond heart-film's list)
1. **New reference "people in motion"**: the bake + world-orientation retarget above, with the two facts that cost
   time: do not assign the clip action to the avatar (different rest), and the clips' root lives on
   `MotionExtractionHelper`. Include `bake_clips.py`, `Clip`, `Track`, `Actor.solve`.
2. `get_character.sh`: add `--avatar NAME` and `--clips "a b c"` with the size table from the GitHub tree API, and
   write one SOURCE.md per download. Note the three animation folders (static / motextr_xy / motextr_xyz).
3. **Rule "drive everything from the track"**: path line, footprints, footstep sound and camera all read the same
   per-frame root array; never animate a walker with a hand-picked speed.
4. **Add a `check` mode** to the film.py contract (numbers without a render: foot drift, subject distance), run
   outside the GPU lock.
5. **Set dressing versus lens**: scatter with three exclusions computed from the shot itself: walked lane, camera
   positions, camera-to-subject sightline. Without them a fern or trunk covers the lens in every low tracking shot.
6. **Weather as one value**: a node group with one keyed Value read by fog-in-material, world mix, sun lamp and shaft
   cards lets one set be overcast, sunny, or change mid-shot. Distance haze in materials (Camera Data > View
   Distance) kept forests at 3.7-6.5 s/frame with no volume. Shaft cards cost about 1.5-2.5 s/frame.
7. `cine3d.sh`: a waiting `still` starves behind a render loop (5 s poll against an immediate re-lock). Add a short
   sleep after unlock in `render`, or a FIFO queue.
8. `cine3d.sh run_blender` filters the log to fixed keywords; add a `CINE3D_GREP` extra pattern for debug prints.
9. Render table: add "Rocketbox person in a code-built forest, 20 spp: 3.7-4.8 s/frame overcast, 5-6.5 with sun
   shafts; open field 2.6-3.7".
10. human-xray.md "Other Rocketbox avatars are untested" can go: Male_Adult_05 and Female_Adult_08 import the same
    way; the skin mask (R-G 0.09..0.20) also catches tan cloth, so clothes tint needs a tighter mask (0.15..0.24).
