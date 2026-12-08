# NOTES: "Why your heart never gets tired" (38.4 s, 18 shots, 1153 frames, 720x1280 @ 30 fps)

Made with the cine3d skill (looks: human-xray + inside-body). Not affiliated with any channel; the format was
studied, nothing was copied. One file, `film.py`, builds every shot from nothing; the shot table comes from the
narrator's word times in `voice/timing.json`.

## How to rebuild
```
tools/animatic.sh            # 3 half-size check stills per shot (+0.2 s, +0.6 s, end) -> out/animatic.jpg
tools/render_all.sh          # every shot into out/seq/sNN through <skill>/scripts/cine3d.sh (GPU lock), resumable
python3 tools/mix_audio.py       # voice + whooshes + heartbeat -> out/audio.wav
tools/finish.sh --rm-seq     # captions (cine3d.sh encode), sound, out/film.mp4, 2 fps out/sheet.jpg, delete PNGs
```
`CINE3D_CHARACTER` must point at the Rocketbox `Male_Adult_01` folder (the tools default to
`../assets/rocketbox/Male_Adult_01` next to the project).

## Voice
ElevenLabs "Brian" through the owner's own ElevenLabs script (not included) (14 calls, one per line, made once; the
second run that only changed the pauses came from its cache). Word times are the pipeline's own (character
alignment), not Whisper. Brian read the 110 words in 30 s, faster than planned, so the film reaches 38.4 s by
(a) pauses of 0.35 s between lines and 0.55 s at the four section turns, (b) `atempo=0.96` on the finished
track (times scaled to match), (c) a 1.5 s tail on the last shot. Kokoro was not needed.

## Per-shot table (measured in the final run, Apple M4, nothing else rendering)

| shot | frames | s | picture | camera move | engine, samples | s/frame |
|---|---|---|---|---|---|---|
| s01 | 1-72 | 2.40 | man jogs on the spot, hand to chest, torso turns to glass | whip onto the legs, then whip up to the chest | Cycles 24 + OIDN | 4.3 |
| s02 | 73-148 | 2.53 | heart over an odometer racing to 100,000 | whip push-in that settles | EEVEE 36 | 2.2 |
| s03 | 149-210 | 2.07 | glass torso, then through the chest to the heart | orbit-settle, then crash dive with roll | Cycles 24 | 5.8 |
| s04 | 211-286 | 2.53 | pale leg-muscle fibre, its few mitochondria flicker out | fast truck along the fibre | EEVEE 36 | 2.8 |
| s05 | 287-351 | 2.17 | hero heart beating (squeeze, twist, rest) | 75 degree whip orbit | EEVEE 36 | 2.7 |
| s06 | 352-391 | 1.33 | heart-muscle fibre crowded with mitochondria | crash dive at its side | EEVEE 36 | 3.0 |
| s07 | 392-462 | 2.37 | macro: cut-open mitochondria, glowing folds | whip glide along the row, creep | EEVEE 36 | 4.9 |
| s08 | 463-519 | 1.90 | cut end of the fibre, about a third gold | push onto the cross-section | EEVEE 36 | 3.2 |
| s09 | 520-580 | 2.03 | leg fibre above heart fibre, labelled | whip pull-out from the pale one | EEVEE 36 | 2.7 |
| s10 | 581-634 | 1.80 | heart, coronary arteries lit | low-angle crash-in with roll | EEVEE 36 | 2.0 |
| s11 | 635-726 | 3.07 | artery leaving the root, pulses of flow | whip to the root, then ride down the artery | EEVEE 36 | 5.1 |
| s12 | 727-804 | 2.60 | inside the artery, red cells | rush forward, settle on one cell | EEVEE 32 + volume | 7.1 |
| s13 | 805-848 | 1.47 | heart from under the apex, blue, slow motion: lets go and rests | back-out pull | EEVEE 36 | 2.0 |
| s14 | 849-898 | 1.67 | glass torso, heart beating | quick orbit | Cycles 24 | 4.7 |
| s15 | 899-969 | 2.37 | heart + squeeze/rest bar, playhead runs with the beat | whip push-in | EEVEE 36 | 1.6 |
| s16 | 970-1031 | 2.07 | glass turns back into the man | whip pull-out from the chest | Cycles 24 | 3.8 |
| s17 | 1032-1072 | 1.37 | odometer clicks 099,99x -> 100,000, blue | low, close, tracking along the digits | EEVEE 36 | 1.4 |
| s18 | 1073-1153 | 2.70 | man breathes out, hand on chest, smiles | push-in that settles | Cycles 24 | 4.3 |

Total render: **4248 s = 70.8 minutes** for 1153 frames (3.7 s/frame average), inside the 2 hour budget.
Before that: about 25 minutes of test stills and three animatic passes (54 half-size stills take about 3 min).
Short timing tests (5 frames) predicted human 3.4-3.6, heart 2.1, fibre 3.5, vessel 5.6 s/frame at lower samples;
the final run was 20 to 30 percent above those, as the skill warns.

## What was checked by eye, and what was not
- Checked: animatic sheet of all 18 shots, three rounds (fixed: flat background, counter cut by the frame, counter
  hidden behind black slabs, blown-out mitochondria, unreadable artery close-up, veiled heart at the end of the
  dive, caption over the lower fibre). Full-size stills of 12 frames. After the render: the whole film at 2 fps
  (77 frames) at 216 px per frame, plus 12 frames of shot 1 and 15 frames of shots 2-3.
- Not checked: the film was never played as video, so motion smoothness, strobing in the whips and the feel of
  the cuts are judged only from stills with motion blur. **The sound was never heard**: levels are measured
  (voice rms -22.7 dB, effects rms -31.9 dB, peak 0.96) but whoosh tone, thump tone and their sync are untested
  by ear. Reproducibility of a frame (render twice, compare) was not re-tested for this film.

## Known flaws
- Shots 5, 13 and 15 are all "the heart in space" from a similar front angle; colour and props differ, the
  silhouette does not. Shot 13 was meant to be from under the apex and reads only slightly lower.
- The heart is a blob model: no atrial detail, the four vessel stumps on top read a little like fingers.
- The heart inside the body (Cycles, AgX) is pale pink; the hero heart (EEVEE, Standard) is deep red. Same mesh.
- Shot 4 (leg fibre) reads as "grey rods" more than "tired muscle"; after the whip lands it is nearly static.
- Shot 17: the far zeros are squeezed by perspective; the heart is out of frame.
- Shot 1 shows hips-to-feet while he jogs, so the face only appears at 1.2 s. The jog is procedural (thigh and
  knee rotations), no foot planting.
- Shot 16 ends with the man fairly small in frame. The last shot holds about 1.3 s after the last word.
- Captions cover the lower part of the heart at the end of the dive (shot 3) and his hand in shot 18. No face is
  covered. "THOUSAND TINY" is the widest caption and nearly fills the frame width.
- Voice is slowed 4 percent; pauses between lines are longer than this genre usually has.
- Rocketbox face: game quality, as the skill says. It is never closer than a medium shot.

## What the skill got wrong, missed or made harder (proposed edits)

### SKILL.md
1. **Add a section "Longer films: a shot table".** The workflow assumes one 150-180 frame shot. Proposed text:
   "For more than one shot keep ONE film.py. A table gives each shot a name, a set and start/end frames (from the
   narration's word times if there is a voice). `still <frame>` and `render <a> <b>` look up the shot, build ONLY
   that shot's set, and key only frames a-1..b+1. Animation functions take shot-local time; anything continuous
   across cuts (heartbeat) takes film time. Render each shot into its own folder (`out/seq/s07`) with film frame
   numbers so a failed shot is re-rendered alone, then hard-link all into one folder for `encode`."
2. **Add "Voice first" to the plan step.** "If the clip has narration, make the voice before the shot table; cut
   on line starts minus 0.09 s. TTS speed is not predictable (planned 2.8 words/s, got 3.4): fix length with
   pauses, never with a second paid generation."
3. **Step 3/4, add the animatic.** "For a multi-shot film render three half-size stills per shot (start + 0.2 s,
   + 0.6 s, end; `PCT=50`) and tile them, shots in rows. Ask of each row: different from the row before, readable
   at 0.6 s, lit?" Needs `resolution_percentage` from an env var in every example (inside-body calls it `SCALE`,
   human-xray `PCT`: use one name).
4. **Render time table: add a row.** "EEVEE macro without a volume (hero organ, fibres, graphics; 36 samples,
   jittered DOF, motion blur): 1.4 to 3.2 s/frame, up to 5 when emissive surfaces fill the frame." The current
   table makes EEVEE macro look like 5-6.5 s/frame; that is only the volume. Also: "Cycles human at 24 spp:
   3.8-4.7 s/frame, 5.8 when the camera is inside the glass torso."
5. **Light and scale: add the glow card.** "The warm depth glow does not need a volume. An emissive plane with a
   spherical gradient, parented behind the subject on the camera-following rig, costs nothing. Gotcha: Generated
   coordinates on a flat plane have z = 0, so map with scale (2, 2, 0) or the gradient is black."
6. **Light and scale: rig that turns with the camera.** "For orbits and whips put key, rims and fill on an empty
   that sits on the subject and copies the camera's rotation each frame. A rig that only translates loses the rim
   as soon as the camera goes round."
7. **New rule block "Fast camera".** The references call the look "locked or slowly pushing camera" and "slow
   push"; the owner's first complaint was exactly that. Proposed text: "Default to a designed move per shot.
   whip(u) = 0.84 * spring(u, tau 0.08) + 0.16 * u covers most of the distance in the first quarter with an 8 %
   overshoot, then creeps. Readability rule: subject sharp and centred by 0.5 s; check stills at +0.2, +0.6, end.
   Focus distance = depth of the focus point along the view axis, keyed every frame. Key one frame before and
   after the shot so motion blur has data at the cut. Handheld noise: sums of 3 sines, amplitude 0.004-0.006 m at
   human scale, 0.008-0.012 in a 2-unit macro set. Set `preferences.edit.keyframe_new_interpolation_type =
   'LINEAR'` once instead of walking f-curves."
8. **One render at a time: name the lock.** `cine3d.sh` locks `$TMPDIR/cine3d-gpu.lock`; the lab's COMMON.md uses
   another folder. Two tools following two documents do not exclude each other. Say: "set
   CINE3D_LOCK to the shared path if anything else on the machine renders."
9. **Self-check: add** "played the MP4 and listened to it, or say that you did not".

### scripts
10. `cine3d.sh encode`: add `--audio file.wav` (mux with `-c:a aac`), and warn when a caption is wider than the
    frame (at 70 px Arial Black about 13 characters fit in 720 px). 61 timed captions worked as is.
11. `sheet.sh`: add `--fps N --cols M` (a 2 fps grid of a whole film); today it only makes one row of 6.
12. `cine3d.sh`: add `animatic <film.py> <outdir>` that reads a `shots` listing from film.py, and let `render`
    print FRAMETIME lines while running (now the log is filtered only at the end, so a 9 minute shot is silent).
13. `cine3d.sh check` reports "character not downloaded" unless the env var is set in that call; it should also
    look in `../assets/rocketbox` beside the project, where film.py looks.

### references/human-xray.md
14. The example's `pose(f)` has its timeline hard-coded in frame numbers. Say: "split it into `ctl(frame)` (how
    much hand, x-ray, smile) and `pose(ctl)`", and "anchor the organ on the REST pose before baking keys".
15. Add: "The glass shell veils the lens when the camera comes closer than about 0.5 m. Multiply the shell's
    emission by Camera Data > View Distance mapped 0.16..0.50 m. The heart centre is only 9 cm behind the chest
    surface, so a camera cannot sit inside the torso and still frame the heart; let the glass clear instead."
16. Add a second proven action: "jog on the spot = thigh -46 deg and calf +78 deg about the left axis on
    alternating half-sines at 1.45 Hz, pelvis bob 2.8 cm on the armature object, arms swung by changing the
    upper-arm and forearm target directions. Reads well with hips-to-feet framing and motion blur."
17. The organ recipe: "metaball surface radius is about 0.4 x the element radius at threshold 0.6. Colour parts by
    blending per-vertex over the nearest elements (weights d^-7); lay arteries by ray-casting (height, angle)
    paths onto the baked mesh and sweeping tubes; deform heart and arteries with one geometry-nodes group that
    reads an empty's location = (squeeze, twist, atrial kick)."
18. Honest gap: add "the same organ renders pale pink under AgX daylight and deep red in the EEVEE/Standard macro
    look; expect a colour jump across such a cut or darken the base colour for the Cycles copy."

### references/inside-body.md
19. "Locked or slowly pushing camera" should become "one sharp subject; the camera may move fast if the hero is
    on an explicit path and in focus from the first half second". The example rack-focuses for 2 s before
    anything is sharp, which fails the 0.5 s rule.
20. The flow node group uses Scene Time from frame 0; for a film it must subtract the shot's first frame.
21. Add the tip for readable counters/labels: "a Font object's digits can be hidden when not facing the viewer with
    Mix(Transparent, Emission) by dot(True Normal, front) mapped 0.86..0.97; extrude 0 or the side faces show."
