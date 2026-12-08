# historically-style: style profile

Studied from 2 public videos of the Historically channel on 2026-12-08 (one 150 s section of each, 2:1 widescreen
1280x640 at 60 fps, 5 minutes in all), with `scripts/study.py`. Not affiliated with or endorsed by Historically. This
profile describes a style only: no frames, characters, voices or scripts are copied. Two sections are a small sample:
the numbers have a spread from only two values.

## The look in one paragraph
A 2D cartoon: hand-drawn characters with big round white heads, thick dark ink outlines, simple cel shading and very
expressive faces (squints, grins, rage close-ups), over painted backgrounds (sunset skies, hills, a brick town, a
tree) and top-down painted maps where tiny troops move along lines. Most pictures are held drawings that move only a
little; the story moves by hard cuts between drawn poses and by occasional slow camera drifts. Comedy beats come from
extreme face close-ups and title cards ("5 SECONDS LATER"). (seen: strip sheets of both videos)

## Shots and camera
- Framing: wide shots of a character in a landscape, two-shots, and extreme face close-ups for jokes; map shots from
  straight above for battles and movements. (seen)
- Moves (measured over 51 shots): 12 % locked-off; the rest move very slowly: median speed **0.008 frame widths per
  second** (about 40 times slower than the Shorts studied), peak 0.40; 49 % varied, 18 % accelerating, 12 %
  fast-then-settle. Shake none (0.07 %). Pull-outs 24 %, push-ins 16 %.
- Focus: nearly even (centre only 1.6x sharper); seen: no depth-of-field blur except an occasional blurred
  foreground.

## Pacing and cut rhythm
- Measured: median shot **5.1 s**, p10 1.2 s, p90 10.4 s, 1.6 shot changes per 10 s; **96 % hard cuts** (2 soft
  transitions in 49 changes).
- Seen: some shots run 10-18 s while the narration explains (a map with moving troops, a walking scene).

## Colour and light
- Measured palette (pooled): dark brown `#55402c` 37 %, pale grey-white `#c8cdc7` 24 %, near-black `#1b1717` 14 %, plus
  gold, brick red and blue. Brightness L* 46, **contrast 26.7** (high: white heads and black ink), colourfulness 19,
  **warmth +0.88**, 6 % near-black, 4 % near-white.
- Seen: warm painted light (orange-pink sunset skies, golden hills), muted green-brown maps, a few cold teal
  backgrounds for mood shifts; flat cel shadows, no 3D light.

## Models, materials and character design
- Seen: characters drawn with a white circle head, thick black outline, dot or line eyes, big expressive mouth;
  simple costumes (tunic, helmet, numbered shirts); exaggerated rage and grin close-ups with extra line detail.
  Props drawn in the same ink style. Backgrounds painted, partly inked.

## Motion and acting
- Measured motion energy **0.001** (very low: most frames barely change). Seen: limited animation: a held drawing
  with small moves (an arm, a head turn, a bounce), pose swaps on cuts, objects sliding (troops along a map line, a
  bucket swung). This is cut-out style motion, not full frame-by-frame animation.

## Text and captions
- Measured: no running captions (text in 3.5 % of samples). Seen: occasional full-screen title cards (white bold
  text on black), numbers on shirts, and the channel's end card. Do not add running captions to this style.

## Sound and voice
- Measured: one narrator, **2.9 words per second**, pauses about 0.33 s, speech 81 % of the time; -15 LUFS integrated.
- Guess: a continuous bed about 12 dB under the voice (music or ambience), onsets about 5 per 10 s. Not heard.

## Story and script shape
- Seen and transcribed: long-form history told as a comedy: a narrator explains, characters react, jokes land on
  close-ups and title cards; about 2.9 words per second over minutes, not a 60 s Short.

## What makes it recognisably this style (get these 5 right first)
1. Thick-ink 2D cartoon characters with big white round heads and extreme expressions.
2. Warm painted backgrounds (sunset gradients, hills) and top-down painted maps.
3. Held drawings with small moves; the story moves by hard cuts and pose swaps, not by camera motion.
4. Long shots (about 5 s median) under a calm, steady narration (2.9 words per second).
5. No running captions; title cards for comic timing.

## What cannot be reproduced from code, and why
- The drawing itself: hand-inked expressive faces and poses, a new drawing for each joke. Code can draw simple
  cartoon shapes and swap a few prepared expressions, but not draw new expressive poses like an artist. This is the
  biggest gap.
- Frame-by-frame acting in the few fully animated moments.
- The narrator's voice and the music are not imitated.

## Route
Route 3 (2.5D multiplane of drawn layers). Reason: everything is flat drawing; the motion is cut-out style (held poses,
sliding and rotating parts, slow pans) over painted backgrounds. The character drawing quality is the limit, not the
motion. (If a reference relied on full frame-by-frame acting it would be out of reach from code.)
Nearest recipe (match.py): doodle-history, then the toonshorts ink, lofi and watercolour styles.

## Corrections to the earlier hand-made assumptions
From the earlier doodle-history notes:
- Format: the notes built a 720x1280 vertical Short; the studied videos are 2:1 widescreen long-form (1280x640).
- "Camera: pans and push-ins with parallax between layers": the camera barely moves (median 0.008 frame widths per
  second, 12 % fully locked); parallax is rare. The motion is in the drawings and the cuts.
- "Lettering that pops in (date ribbon, short caption), glow, vignette, paper grain": running captions are absent
  (3.5 %), text appears only as title cards; no paper grain or vignette was seen.
- "Backgrounds: a muted painted landscape with no ink lines": backgrounds are warm and saturated (sunsets), and town
  backgrounds do have ink lines.
- The character design in the notes (round off-white head, simple face, even dark outline) was right.

## Corrections to the measured numbers
- The caption band numbers (y 0.81, height 0.107) come from title cards and the end card, not from captions;
  ignore them for the build (`build.captions.present` is false).
- Two references only: tolerances come from the fixed rules more than from the spread.

## Not measured
Drawing quality, character expressions, story and humour (eye only); music and effects (nobody listened); slow
dissolves and fades longer than 1.5 s.
