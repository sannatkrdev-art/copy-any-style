# profile.md template

Copy this into `styles/<name>/profile.md` and fill every section. Write it only after you have opened every
contact sheet in `styles/<name>/ref/sheets/` with the Read tool, and read `ref/measure.json`. Each claim is either
**seen** (you looked at a frame: name the sheet and shot, e.g. "shots_1, S4") or **measured** (quote the number from
measure.json). Do not write what you neither saw nor measured. Short plain sentences.

Then make `profile.json` from `profile.draft.json`: fill `in_the_style_of`, `route`, `route_reason`, the
`build.captions.look` line, and change any `build` number the eye disagrees with (say which, and why, in
"Corrections" below). Leave `targets` as measured: they are what `check.py` compares against.

---

```markdown
# <name>: style profile

Studied from: <what, how many videos, total minutes; never the files themselves>. In the style of <channel or
genre>. Not affiliated with or endorsed by them; this profile describes a style, it copies nothing.

## The look in one paragraph
<What a viewer sees in the first second. Medium (3D render, painted 2D, vector, ...), the light, the colour mood,
how busy the frame is, where the eye goes.>

## Shots and camera
- Framing habits: <close / medium / wide; subject centred or thirds; vertical composition>
- Moves: <measured: share locked, share fast-then-settle, peak speed, push-in share; seen: whips, orbits, crash
  zooms, handheld, roll>
- Lens feel: <wide and close / long and flat; depth of field: measured centre_border_sharpness, seen>

## Pacing and cut rhythm
<measured: median shot, p10, p90, cuts per 10 s, first cut. Seen: do cuts land on words? hard cuts only, or
transitions (whip, flash, match cut)? Where in the video the rhythm speeds up or slows down.>

## Colour and light
<measured palette with shares (hex), brightness, contrast, chroma, warmth, centre-vs-border. Seen: key/rim/fill,
time of day, glow, fog, black levels, grading.>

## Models, materials and character design
<seen only: realistic or stylised, proportions, faces, outline or not, surface texture, how detailed the props are,
recurring objects. Never name or copy a specific character; describe the design rules.>

## Motion and acting
<seen + measured motion energy: how things move (snappy, floaty, physical), squash and stretch, holds, how
characters act (poses, faces), loops, particles.>

## Text and captions
<measured: present share, y_centre, letter height, words per card, changes per 10 s. Seen: font family guess,
case, colour, outline/box, animation (pop, typewriter, karaoke highlight), other on-screen text (labels, counters).>

## Sound and voice
<measured: loudness, words per second, pause length, bed guess, onset rate (marked "guess"). Heard (only if a
person listened and told you): voice type, music genre, effects. If nobody listened, write "not heard".>

## Story and script shape
<seen from the sheets and the transcript, if any: hook in the first 2 s, structure (question -> answer, list,
countdown, story with a twist), length, ending (loop, call to action, reveal). Describe the shape, do not copy the
words.>

## What makes it recognisably this style (get these 5 right first)
1. ...
2. ...
3. ...
4. ...
5. ...

## What cannot be reproduced from code, and why
<e.g. hand-drawn character acting, a specific voice actor, sculpted hero models, licensed music, the channel's own
characters and logos (never reproduced). Say how close the chosen route gets instead.>

## Route
Route <1-5 or none>: <name>, and the recipe match.py ranked first. Reason: <one or two sentences from what you saw>.
If out of reach (none): say plainly that this style is
out of reach from code today and what the nearest honest alternative is.

## Corrections to the measured numbers
<Any build number changed by eye, with the reason. Any measurement you distrust (e.g. cuts missed because the
style uses dissolves; captions confused with labels).>

## Not measured
<Copy profile.json "not_measured", plus anything else you could not check.>
```
