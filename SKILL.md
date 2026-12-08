---
name: copy-any-style
description: Study the style of any animation channel or reference videos, write a measured style profile, build a new original film on a new topic in that style from code (Blender), then measure the new film against the profile and report honestly how close it got. Use when the user says "reverse engineer this animation style", "make a video in the style of X channel", "study these reference videos and make one like it", "analyse this animation style", "copy the look of this channel" (it makes an original film in the style, never a copy), "copy this style", "copy any style", "Zack D Films style", "clips style", "history style video", "Kurzgesagt style", or gives a folder of frames or videos of an animation and asks for something like it.
---

# copy-any-style

You are the analyst, then the director. Three steps, always in this order, with a measurable loop:

1. **STUDY** reference videos the user may study: measure them, look at the frames, write a style profile.
2. **BUILD** a new film on a new topic in that style, from code, with the route's kit.
3. **CHECK** the new film with the same measurements and report how close it got, honestly.

"Copy" always means the STYLE (pacing, cut rhythm, camera feel, colour, light, look, caption habits, voice speed),
never a channel's videos, frames, characters, audio, music, scripts or logos. It studies style only. It never copies or ships anyone's video, audio, models, characters, logos or scripts.
Reference files are read locally and never copied into outputs or a repo. Films are described as "in the style
of <channel>", never as the channel's work. Speak to the user in short, plain language. Paths are relative to this
skill's folder (`<skill>`).

## Ask first (never assume a yes)

- **Reference rights.** Ask where the references come from: the user's own videos, files they were given, or public
  videos they want to study. Study only what they confirm they may study. Do not download anything yourself unless
  the user asks for it and confirms they have the right to; name the tool, the links, the size, and wait for a yes.
  Keep downloaded references inside `styles/<name>/ref/` (git-ignored) and offer to delete them after the study.
- **Downloads of tools or assets** (the Rocketbox character, a speech model): name it, its licence and size, and
  wait for a yes.
- **Paid services** (a TTS voice, an API): ask; say what it costs if you know. Free paths exist for everything.
- **Long renders**: give the seconds per frame and the total before starting anything over a few minutes; on a
  laptop on battery, say so and suggest waiting for power.
- **The topic and the facts**: if the topic is vague, offer two or three concrete ones. If the script states facts,
  check them (see `references/script-and-sound.md`).

## Setup

`<skill>/scripts/film.sh check` reports Blender 5.x, ffmpeg, Python with numpy, and the optional extras (tesseract for
caption words, faster-whisper for voice timing). `<skill>/scripts/setup.sh` makes `<skill>/.venv` with numpy; it never
touches the system Python. Below, `PY` is `<skill>/.venv/bin/python` (or any python3 with numpy). Missing optional
extras only remove the numbers they measure; the report then lists them as not measured.

## Step 1: STUDY

```
PY <skill>/scripts/study.py <video> [<video> ...] --out styles/<name>/
PY <skill>/scripts/study.py <folder of frames> --fps 30 --out styles/<name>/      # frames of one clip
PY <skill>/scripts/study.py <folder of stills> --out styles/<name>/               # unrelated pictures
```

Work in the user's project folder (or `<skill>/styles/` only when building a profile to ship with the skill, see
`styles/README.md`). 3 to 6 videos of 20 s to 3 min each are enough for a short-form style; one video gives numbers
with no spread. It writes `ref/measure.json`, contact sheets in `ref/sheets/`, and `profile.draft.json`.
`references/measurements.md` says what each number is, how it was measured, and its limits.

**Then look.** Open EVERY sheet in `ref/sheets/` with the Read tool: the `shots` sheets (first, middle, last frame of
every shot) and the `strip` sheets (a frame every 0.5 s). Numbers alone are not a style. Check the numbers against
what you see: is the shot count right (dissolves are missed, sudden flashes can add a cut)? Do the camera kinds match
the moves you see? Is the caption band really the captions? Write down every disagreement.
Lessons from the first four real studies: a style can have NO hard cuts (all whip or push-through transitions; the
detector reports them as soft transitions and `pacing.soft_share`), one-word captions changing three times a second
(the dense caption pass catches them), or no captions at all (then the caption rows describe titles and labels:
set `build.captions.present` to false and say so). Long-form references: study 2-3 sections of about 150 s each.

## Step 2: PROFILE and ROUTE

Write `styles/<name>/profile.md` from `references/profile-template.md`: every section, each claim marked as seen
(sheet and shot) or measured (the number). Then copy `profile.draft.json` to `profile.json` and fill in
`in_the_style_of`, `route`, `route_reason` and `build.captions.look`; change a `build` number only when the eye
disagrees, and record why under "Corrections". Leave `targets` as measured.

Choose the route with `references/routes.md`:

| route | what | kit |
|---|---|---|
| 1 | realistic 3D: path-traced people and objects, X-ray, macro | `kits/route1-real3d` |
| 2 | stylised 3D world with flat / sticker characters | `kits/route2-sticker3d` |
| 3 | 2.5D multiplane of drawn layers: cut-outs, painted backgrounds | `kits/route3-multiplane` |
| 4 | flat 2D vector motion graphics: shapes, icons, gradients, glows | `kits/route4-flat2d` |
| 5 | out of reach from code today: hand-drawn frame-by-frame character animation (anime), live action, AI-video looks | none |

**Route 5: say it plainly**, before any build: what makes it unreachable, and the nearest honest route with what it
keeps and loses. Never fake hand-drawn or live action with filters, and never call an approximation the real style.

Show the user the profile summary: the one-paragraph look, the five things to get right, the route and why, and what
cannot be reproduced. Wait for a yes before building.

## Step 3: BUILD

```
<skill>/scripts/new_film.sh <route-kit> <project_dir> styles/<name>/profile.json
```

This copies the kit's `film.py`, the shared Blender library `animstyle_bpy.py`, the tools and the profile into the
project. The kit reads the profile's `build` numbers: shot lengths (p10 / median / p90), camera feel (whip `tau` from
the measured front share, locked / whip / steady in the measured proportions, measured shake), palette, focus, caption
size and position, loudness. Read the kit's film.py first, then the route's notes: `kits/route1-real3d/recipes/*.md`,
`kits/route2-sticker3d/recipes/sticker-folk.md`, `kits/route3-multiplane/recipes/doodle-history/notes.md`. They are
working Blender 5.3 code and the fastest way to get the API right. `references/blender-rules.md` has the rules that each
cost a render round; read it fully before the first render.

1. **Plan**: topic, script in the profile's shape and length, one line per shot, facts checked (FACTS.md). Show the
   script and the shot list; wait for a yes.
2. **Voice first** if narrated (ask about paid voices), then `PY <skill>/scripts/word_times.py voice/voice.wav
   --script script.txt --out voice/timing.json`. The kit cuts on line starts when the line count equals the shot count.
3. **Replace the demo sets** in film.py with your shots. Keep the structure: a shot table, one set per shot, a camera
   function per set, every frame a pure function of the frame number.
4. **Stills first, and look at them.** `<skill>/scripts/film.sh still film.py <frame> out/look/f<frame>.png`, then the
   Read tool at full size. Judge like someone scrolling: reads in one second, lit, nothing flat, empty, blown out, cut
   by the frame or crossing the lens. `PY <skill>/scripts/still_stats.py out/look/*.png --profile profile.json` for
   brightness, contrast, colour and an exposure hint. Expect 4 to 8 rounds. Do not animate until a still looks right.
5. **Animatic**: `<skill>/scripts/film.sh animatic film.py out/anim` (three half-size stills per shot) and read the
   sheet: each row different from the last, readable at 0.6 s.
6. **Render**: time one frame per set, tell the user the total, then `<skill>/scripts/film.sh render-all film.py
   out/seq` in the background. One render at a time (`COPYSTYLE_LOCK` names the shared lock folder).
7. **Transitions, captions and sound**: if the profile's `pacing.soft_share` is high (above about 0.5), join the
   shots with `PY <skill>/scripts/xfade.py raw.mp4 soft.mp4 --shots out/seq/shots.txt --kind fade|whip` (encode the
   frames without captions first, then burn captions on the result: `film.sh encode soft.mp4 out/film.mp4 ...`
   accepts a video as input). `python3 tools/captions.py voice/timing.json --profile profile.json --out
   out/captions.txt` prints `--size`, `--y` and `--caption-style` (outline or shadow, from the profile); `PY tools/mix_audio.py --shots out/seq/shots.txt --voice voice/voice.wav --profile
   profile.json --out out/audio.wav`, then `<skill>/scripts/film.sh encode out/seq/all out/film.mp4 --captions-file
   out/captions.txt --size N --y Y --audio out/audio.wav`. Delete the PNG sequences after a good encode (`--rm-seq`).

## Step 4: CHECK

```
PY <skill>/scripts/check.py out/film.mp4 --profile profile.json
```

It prints and saves (`out/film.check.md`, `.check.json`) every trait: target, got, tolerance, distance, pass / near /
miss, a summary and the traits not measured. Then:
- Make a 2 fps sheet of your film (`<skill>/scripts/sheet.sh out/film_2fps.jpg out/film.mp4 --fps 2`) and read it next
  to the reference strip sheets. Say in words where it looks alike and where it does not.
- Fix the largest misses that matter for the look (re-render only the shots involved), and check again. Two rounds
  are usually enough; do not chase every number.
- Read the misses with sense: a 10-15 s test cannot match the spread of shot lengths (p10 / p90) of a 3-minute
  reference; one warm sunset shot flips the warmth of a whole short film; in a style without captions, OCR of labels
  and title cards fills the caption rows. Say which misses are real style gaps and which are artefacts.
- Absolute camera speed is tuned by eye until the camera rows pass; the kits only set the shape of the moves.
- Report to the user: the check table summary, the two or three honest gaps, what was not measured, and that the
  numbers only say the statistics are similar: likeness also needs a human eye, and nobody here has heard the sound.

## Rules that do not bend

- **No copying.** No frames, audio, voice clones, models, characters, mascots, logos, fonts that are the channel's
  trademark, scripts or stories from the references. Same style, new subject. If asked for a copy of a specific
  video or character, offer an original film in the same style instead.
- **References stay local** in `styles/<name>/ref/` or where the user keeps them. Never commit, publish, upload or
  embed them; never use reference frames as textures or backgrounds.
- **Say "in the style of".** Titles and descriptions never present the film as the channel's work. The skill is not
  affiliated with or endorsed by any channel.
- **Measured or seen, never invented.** A number not measured is written "not measured". A sound nobody heard is
  "not heard".
- **Facts are checked** before render; unconfirmed claims are cut or softened.
- **Nothing written inside the skill folder** during a user's film, except a profile they asked to ship with the skill.

## Where things are

- `scripts/study.py`, `check.py`, `measure.py`, `profile_spec.py`: measure, draft, compare. `still_stats.py`: one still
  against the profile. `word_times.py`: narration word times. `film.sh`: check, still, stills, animatic, render,
  render-all, encode. `sheet.sh`: contact sheets. `new_film.sh`: start a project. `get_character.sh`: the route-1
  library person (ask first). `setup.sh`: the venv.
- `kits/common/animstyle_bpy.py`: Profile, shot table, easing and whip, camera keying, light rig, glow card, flat
  shapes, render settings, the CLI. `kits/common/captions.py`, `mix_audio.py`.
- `kits/route*/film.py`: a short profile-driven starting film per route; `kits/route*/recipes/`: full worked examples.
- `references/`: `profile-template.md`, `routes.md`, `measurements.md`, `blender-rules.md`, `script-and-sound.md`.
- `styles/`: ready-made profiles (zack-d-films-style, ricks-clips-style, historically-style, kurzgesagt-style), each
  `profile.md` + `profile.json`, studied 2026-12-08. Use them when the user names one of these styles; tell the user
  which test result the README reports for it. `styles/README.md`: how profiles are added and what may be committed.
- `references/wording.md`: what the user can truthfully claim about a film made with this skill.
