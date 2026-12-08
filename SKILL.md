---
name: copy-any-style
description: Study the style of any animation channel or reference videos, write a measured style profile, match it to the nearest proven recipe (finished Blender films and looks, or the 17 code-drawn toonshorts styles), adapt that recipe to the profile, build a new original film on a new topic, then measure it with detail and pace gates and report honestly how close it got. Use when the user says "reverse engineer this animation style", "make a video in the style of X channel", "study these reference videos and make one like it", "analyse this animation style", "copy the look of this channel" (it makes an original film in the style, never a copy), "copy this style", "copy any style", "Zack D Films style", "clips style", "history style video", "Kurzgesagt style", or gives a folder of frames or videos of an animation and asks for something like it.
---

# copy-any-style

You are the analyst, then the director. The loop, always in this order:

1. **STUDY** the references: measure them, look at every sheet, write a style profile.
2. **MATCH** the profile to the nearest proven recipe (never start from an empty kit when a recipe is near).
3. **ADAPT** that recipe to the profile and the new topic, with many look rounds on stills.
4. **CHECK** with the same measurements. Detail and pace are gates: a missed gate means the film is NOT DONE.

"Copy" always means the STYLE (pacing, cut rhythm, camera feel, colour, light, look, caption habits, voice speed),
never a channel's videos, frames, characters, audio, music, scripts or logos. Reference files are read locally and
never copied into outputs or a repo. Films are "in the style of <channel>", never the channel's work. Speak to the
user in short, plain language. Paths are relative to this skill's folder (`<skill>`).

Why this design: the first test films built from thin generic kits in one pass were plain and slow, and the owner
rejected them. The films people liked came from rich, hand-tuned scripts refined over many look rounds. So the build
always starts from a proven recipe and is held to measured detail and pace.

## Ask first (never assume a yes)

- **Reference rights.** Ask where the references come from. Study only what the user confirms they may study.
  Download nothing yourself unless the user asks and confirms the right to; name the tool, links and size first.
  Keep references in `styles/<name>/ref/` (git-ignored) and offer to delete them after the study.
- **Downloads of tools or assets** (the Rocketbox character, a speech model, the toonshorts companion skill): name
  it, its licence and size, and wait for a yes.
- **Paid services** (a TTS voice): ask; free paths exist for everything.
- **Long renders**: give seconds per frame and the total first; on battery, say so.
- **Facts**: check every factual claim before rendering (`references/script-and-sound.md`).

## Setup

`<skill>/scripts/film.sh check` (Blender 5.x, ffmpeg, Python with numpy, optional tesseract and faster-whisper).
`<skill>/scripts/setup.sh` makes `<skill>/.venv` with numpy. Below, `PY` is `<skill>/.venv/bin/python`. Route 5 needs
the companion skill toonshorts (Node 18+, Chrome): `<skill>/scripts/toonshorts.sh where`; if missing, ask, then
`toonshorts.sh fetch` and `toonshorts.sh setup`.

## Step 1: STUDY

```
PY <skill>/scripts/study.py <video> [<video> ...] --out styles/<name>/
PY <skill>/scripts/study.py <folder of frames> --fps 30 --out styles/<name>/
```

3 to 6 videos of 20 s to 3 min (or 2-3 sections of about 150 s of long-form work). It writes `ref/measure.json`,
contact sheets in `ref/sheets/` and `profile.draft.json` (`references/measurements.md` explains every number).

**Then look.** Open EVERY sheet in `ref/sheets/` with the Read tool. Check the numbers against what you see: shot
count (a quick crossfade between similar views can merge two shots), camera kinds, caption band. Styles can have no
hard cuts at all (`pacing.soft_share` 1.0), one-word captions three times a second, or no captions (then the caption
rows describe titles and labels: set `build.captions.present` false).

Write `styles/<name>/profile.md` from `references/profile-template.md` (each claim seen or measured) and
`profile.json` from the draft (`in_the_style_of`, `route`, `route_reason`, `build.captions.look`).

## Step 2: MATCH

First by eye, from the sheets: is it 3D or 2D; realistic, sticker, drawn or simple characters; ink lines or none;
what surface (render, painted, vector, paper, clay, pencil, text, pixel). Then:

```
PY <skill>/scripts/match.py styles/<name>/profile.json --dim 3d --chars sticker --line none --surface render
```

It ranks every recipe in `recipes/index.json` (the Blender recipes and the 17 toonshorts styles, each with a profile
measured from our own finished output) and prints the top two, what is already close and what must change. Read the
top two recipes' `CARD.md` and `sheet.jpg` next to the reference sheets and pick one; say why in one line.
If the confidence is LOW, no recipe is close: say so to the user, fall back to the nearest `kits/route*` kit, and
treat the result as low confidence. Hand-drawn frame-by-frame character animation (anime), live action and AI-video
looks cannot be rebuilt from code: say it plainly before anything else and offer the nearest honest recipe.

Show the user: the one-paragraph look, the five things to get right, the chosen recipe and why, and what cannot be
reproduced. Wait for a yes.

## Step 3: ADAPT (build)

```
<skill>/scripts/new_film.sh <recipe> <project_dir> styles/<name>/profile.json     # e.g. heart-film, sticker-folk
<skill>/scripts/toonshorts.sh new <slug> <project_dir>                             # route 5 styles
```

Read the recipe fully before changing it: `CARD.md`, `NOTES.md`, the code. `references/blender-rules.md` holds the
rules that each cost a render round. Then adapt, from `profile.json`:
- **palette and light mood** (`build.palette`, `build.exposure`; check stills with `still_stats.py`);
- **shot lengths** (`build.shots`), **transitions** (`build.shots.soft_share` above 0.5: soft whip / push-through
  transitions, `scripts/xfade.py --inplace` keeps narration sync), **camera shape and speed** (`build.camera`; the
  full-film recipes switch from whip-then-settle to spread moves when `front_share` is below 0.45);
- **captions** (case, size, position, words per card, outline vs shadow: `kits/common/captions.py`);
- **voice** speed and pauses (`build.voice`; write pauses into the voice tool's line gaps), **loudness** (`lufs`).

### Build discipline (from the films that worked)
- **No empty frames.** Every shot has: at least 3 background layers or depth planes, at least 6 props or set pieces
  in view (named in a shot list before you build), at least 1 foreground object soft in focus or overlapping the
  frame edge, and at least 1 secondary motion besides the hero (particles, background people, a prop, cloth, wind,
  flicker). No bare ground plane, no bare room, no flat single-colour background over more than a third of the frame.
- **Fast pace.** Shot lengths come from the profile, never longer. Every shot has a designed camera move. Transitions
  follow the profile (hard cut or soft). A short test film is still a real cut: at least 5 shots for 10-15 s when
  the profile's median shot is under 3 s; never cut it down to two or three long shots.
- **Look rounds.** At least 5 rounds of full-size stills on the hardest shots, each read next to the reference sheets
  and the recipe's sheet, before any animation. Fix detail first, then light, then colour.
- **Animatic** for every multi-shot film (`film.sh animatic`), read before the full render.
- **Plan first**: topic, script in the profile's shape and length, shot list with the props per shot, facts checked
  (FACTS.md). Show it and wait for a yes.

## Step 4: CHECK (with gates)

```
PY <skill>/scripts/check.py out/film.mp4 --profile profile.json
```

The table has gate rows: texture richness (gradient entropy), colour regions per frame, empty flat area, secondary
motion, median shot length, shot changes per 10 s, camera speed. When the profile has no detail target, the gates use
floors measured on our good films. **If any gate is missed the report says NOT DONE with the fix, and the film is not
finished.** Fix (add set dressing, props, layers, secondary motion; shorten shots; add or speed up moves and
transitions), re-render the shots involved, and check again. Never call a film finished, and never stop early
"because the remaining gap is craft", while a gate is missed.

When all gates pass: make a 2 fps sheet (`sheet.sh out/film_2fps.jpg out/film.mp4 --fps 2`), read it next to the
reference sheets and say where it looks alike and where not. Report the gate result, the check summary, the honest
gaps, what was not measured, and that numbers only say the statistics are similar; nobody here has heard the sound.

## Rules that do not bend

- **No copying** of frames, audio, voice, models, characters, mascots, logos, scripts or stories from references.
- **References stay local**; never commit, publish or embed them, never use their frames as textures.
- **Say "in the style of"**; not affiliated with any channel. Wording: `references/wording.md`.
- **Measured or seen, never invented.** "not measured", "not heard".
- **Facts are checked** before render.
- **Nothing written inside the skill folder** during a user's film.

## Where things are

- `recipes/`: the proven recipe library (`README.md` table, `index.json` for match.py). Blender: `heart-film` and
  `circles-film` (full narrated films with shot table, whip camera, captions, sound, mocap bake), `human-xray`,
  `inside-body`, `sticker-folk`, `doodle-history`. Each has `CARD.md`, `sheet.jpg` (our own output), `profile.json`
  (measured from that output). `recipes/toonshorts/`: cards and measured profiles of the 17 toonshorts styles.
- `scripts/`: `study.py`, `match.py`, `check.py`, `measure.py`, `profile_spec.py` (targets, gates, floors),
  `still_stats.py`, `word_times.py`, `xfade.py`, `film.sh`, `sheet.sh`, `new_film.sh`, `toonshorts.sh`, `setup.sh`,
  `get_character.sh`.
- `kits/`: thin fallback kits per route (only when no recipe is close) and the shared library `animstyle_bpy.py`.
- `references/`: profile template, routes, measurements (incl. the detail calibration), Blender rules, script and
  sound, wording.
- `styles/`: studied profiles (zack-d-films-style, ricks-clips-style, historically-style, kurzgesagt-style).
