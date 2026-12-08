# ricks-clips-style: style profile

Studied from 4 public videos of the Rick's Clips channel on 2026-12-08 (vertical Shorts, 55 to 67 s, 4.1 minutes in
all), with `scripts/study.py`. Not affiliated with or endorsed by Rick's Clips. This profile describes a style only:
no frames, characters, voices or scripts are copied.

## The look in one paragraph
Detailed, warmly lit 3D sets (a palace hall, a space station, a castle gate, a field) full of props, with people who
are flat stickers: a big white round head that does not shade, a dark outline, small ink eyes and brows that act, on a
simple 3D costume body. A true or odd-but-real story told fast by one narrator, one word of caption at a time, with a
camera that keeps moving and pictures that blend or swoop into each other. (seen: all strip sheets)

## Shots and camera
- Framing: medium shots of one or a few characters dominate, with wide establishing shots of the set (a crowd in a
  courtyard, a ship over the Earth) and close-ups of key props (a cup of wine, a star map, a radio). (seen)
- Moves (measured over 58 shots): 3 % locked, 14 % fast-then-settle, 14 % accelerating, 21 % steady, 48 % varied.
  Median speed 0.13 frame widths per second, peak 1.08; 29 % of a move in its first quarter (spread, not
  front-loaded). Push-ins 48 %, pull-outs 34 %. Shake small (0.35 % of the width).
- Focus: centre 2.7x sharper than the border, about half the frame soft (shallow depth of field). (measured)

## Pacing and cut rhythm
- Measured: median shot 2.6 s, p10 1.1 s, p90 8.9 s (some long held set-pieces), 2.2 shot changes per 10 s, first
  change at about 1.1 s.
- 76 % of shot changes are soft (crossfades and camera swoops; 13 hard cuts out of 54 changes, most in one video).
  Seen: quick crossfades (7.5 s and 13.5 s of the dragon-jar video show both pictures at once).

## Colour and light
- Measured palette (pooled): dark violet-grey `#3a3340` 26 %, light grey `#b4b2b3` 22 %, warm gold `#bd9056` 16 %, plus
  deep blue, brown and green. Brightness L* 40, contrast 21, colourfulness 20, **warmth +0.80** (strongly warm),
  9 % near-black, centre 7 L* brighter than the border.
- Seen: warm interiors (gold, red, candle and window light) and cool night or space scenes with warm accents; soft
  global illumination, bloom on lights, dust and sparkles; night scenes are deep blue-black (one video is 30 %
  near-black).

## Models, materials and character design
- Seen: sticker people. White disc head about 1/3 of the figure, dark outline, two black dot eyes (sometimes big
  round eyes or sunglasses), expressive brows and mouth (smirk, frown, open laugh), hats and hair as simple 3D
  shapes; capsule body in a costume colour with simple arms. Faces always toward the camera.
- Sets are rich and realistic-ish (stone, velvet, metal, screens with text, crowds of the same sticker people).
- On-screen signs carry story beats ("NO FLUSHING TONIGHT", "OFF COURSE", countdowns 3-2-GO).

## Motion and acting
- Measured motion energy 0.018. Seen: acting is in the faces (brows and mouth change per beat), small body moves,
  props that animate (a ball dropping, a ripple in wine), crowds that laugh.

## Text and captions
- Measured: captions in 81 % of samples, centred at **0.70** of the height (higher than other Shorts), letter height
  2.8 % of the frame, **1 word per card**, about 27 cards per 10 s (dense pass at 6 fps; cards last about 0.2-0.3 s).
- Seen: white bold sans with a dark edge and soft shadow, as written (lower case with punctuation: "toilet.",
  "the emperor,"). Some two-word cards ("in the world,").

## Sound and voice
- Measured: one narrator, **3.6 words per second** (fast), pauses about 0.22 s, speech 88 % of the time from 0.0 s;
  -14 LUFS integrated (spread 0.1: very consistent mastering), no silence.
- Guess: a continuous bed about 8 dB under the voice, noisy (ambience and effects). Not heard by a person.

## Story and script shape
- Seen and transcribed: starts mid-action with the hook ("If you flush the toilet on a spaceship", "He put a bronze
  ball in a dragon's mouth"); a setup, a rule or problem, a twist, a payoff; 205 to 235 words in about a minute.

## What makes it recognisably this style (get these 5 right first)
1. Flat white sticker heads with ink faces that act, on simple 3D bodies, in a richly lit 3D set.
2. Warm light: gold and red interiors, bloom, soft shadows; night scenes deep blue with warm accents.
3. One-word captions at 0.70 of the height, changing about three times a second.
4. A fast narrator (about 3.6 words per second) with almost no pauses.
5. A moving camera with soft transitions (crossfades and swoops) more often than hard cuts.

## What cannot be reproduced from code, and why
- The set density (dozens of modelled props, crowds, textured architecture) takes artists; code-built sets are
  simpler and emptier. The route-2 kit and the sticker-folk recipe get the light and the characters, not the detail.
- Face acting is drawn per beat; code can swap a small set of ink expressions (brows, mouth) but not draw new ones.
- The narrator's voice is not imitated.

## Route
Route 2 (stylised 3D world with flat sticker characters). Reason: the world is lit and shaded in 3D, the people are
flat unshaded stickers with outlines: exactly the route-2 split.

## Corrections to the earlier hand-made assumptions
From the earlier sticker-folk notes:
- "1 to 2 word caption, lower centre": measured 1 word per card, placed at 0.70 of the height (not lower centre),
  changing about 27 times per 10 s.
- "Slow designed camera move": partly right. Moves are spread over the shot (29 % in the first quarter), but only 3 %
  of shots are locked, and many shots change speed or direction (48 % varied).
- "One strong mood (golden hour)": the warmth is right (+0.80), but the channel moves between interiors, night and
  space; golden hour is one of several moods.
- Not in the notes at all: the fast narration (3.6 words per second, 0.22 s pauses) and the soft transitions
  (76 % of shot changes).

## Corrections to the measured numbers
- OCR splits some one-word cards into fragments ("pu", "nze"), so the card count may be 5-10 % high; the eye agrees
  with one word per card.
- The long-shot value (p90 8.9 s) comes from held set-pieces where the camera moves through one set; a viewer may
  feel more cuts there than the detector counts.

## Not measured
Character design, set detail, acting and story beyond what is written (eye only); music and effects beyond the
spectral guess (nobody listened); slow dissolves and fades longer than 1.5 s.
