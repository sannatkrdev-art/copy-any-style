# kurzgesagt-style: style profile

Studied from 2 public videos of the Kurzgesagt – In a Nutshell channel on 2026-12-08 (one 150 s section of each,
16:9 1280x720 at 60 fps, 5 minutes in all), with `scripts/study.py`. Not affiliated with or endorsed by Kurzgesagt.
This profile describes a style only: no frames, characters, voices, music or scripts are copied. It was written the way
a user's run would write it: only from the study output and from looking at the sheets, with no earlier notes on this
channel. Two sections are a small sample.

## The look in one paragraph
Flat vector illustration at its most polished: smooth geometric shapes with soft gradients, bright saturated colour on
deep navy-to-violet backgrounds, glows and radial light bursts, tiny details everywhere (isometric tiles, stars,
particles, small machines), and round, friendly characters with simple faces. The picture is calm: long shots, slow
drifts and zooms, a narrator with long pauses; the energy is in the colour and the detail. (seen: all strips)

## Shots and camera
- Framing: wide illustrated scenes (a pyramid at sunset, a city on a book, a gas giant's clouds), medium shots of a
  character, a few close-ups of a face in a helmet. Isometric diagrams for ideas. (seen)
- Moves (measured over 36 shots): **0 % locked**; 58 % varied, 22 % fast-then-settle (a quick zoom that eases in), 14 %
  steady drift. Median speed 0.042 frame widths per second (slow), peak 1.2 during the eases. Push-ins and pull-outs
  equal (36 % each). No shake (0.1 %).
- Focus: centre sharper than the border (3.1x; 68 % soft area): seen as blurred foreground and background layers.

## Pacing and cut rhythm
- Measured: median shot **6.9 s**, p10 2.6 s, p90 15.7 s, 1.1 shot changes per 10 s, 85 % hard cuts (5 soft of 34).
- Seen: a scene often stays on screen while new elements pop in, so the picture changes more often than the cuts.

## Colour and light
- Measured palette (pooled): deep navy `#111048` 32 %, sky blue `#5ca1cc` 17 %, dark plum `#2f171e` 14 %, plus violet,
  mint and gold. Brightness L* 31 (dark; spread 11 between the two), contrast 19.9, **colourfulness 41** (the highest of
  the four styles studied), warmth -0.29 (cool), near-black share 22 % (one video is mostly space).
- Seen: gradients in every background (navy to violet, orange to pink), glow halos around light sources, rim
  highlights on shapes, star specks; warm sunset palettes for Earth scenes.

## Models, materials and character design
- Seen: everything is flat shapes with one gradient and one highlight; no outlines; isometric tiles and blocks; round
  characters with big heads, dot eyes and simple mouths; small rounded pill labels ("Writing") and speech bubbles.

## Motion and acting
- Measured motion energy 0.003 (low; most of the frame holds still). Seen: elements pop, slide and bob; particles
  drift; lightning and glow pulses; faces change expression in a few frames.

## Text and captions
- Measured: no running captions. Text in 19 % of samples, at the top (y about 0.09): titles and labels ("The Kardashev
  Scale", "Human History"), small HUD readouts. Seen: small labels in pills next to objects.

## Sound and voice
- Measured: one narrator, **2.5 words per second** (slow), **pauses about 0.58 s** (longest of the four), speech 79 % of
  the time; -15 LUFS.
- Guess: a continuous bed about 7 dB under the voice (music), onsets about 6 per 10 s. Not heard.

## Story and script shape
- Seen and transcribed: a calm explainer that builds an idea step by step with diagrams, a character as a guide, and a
  bigger-picture turn; long-form, not a Short.

## What makes it recognisably this style (get these 5 right first)
1. Deep navy-violet gradient backgrounds with saturated, glowing flat shapes (chroma about 40).
2. Smooth flat vector shapes with a soft gradient and a highlight; no outlines.
3. Many small details: stars, particles, little objects, labels in pills.
4. Long, calm shots (about 7 s) with slow drifts and eased zooms; nothing is locked dead still.
5. Round, simple, friendly characters.

## What cannot be reproduced from code, and why
- The illustration density and design taste: every frame is a designed illustration with dozens of crafted shapes.
  Code can place gradients, glows and simple shapes, but its scenes are sparse and generic next to these.
- Character drawing and expressive faces; the bespoke music and sound design; the narrator (not imitated).

## Route
Route 4 (flat 2D vector motion graphics). Reason: flat shapes, gradients and glows, no 3D lighting, no outlines.

## Notes on this run (the "never seen" test)
- Study: 244 s of compute for 5 minutes of video. Writing this profile from the sheets: about 10 minutes.
- Guessed, not measured: that the backgrounds are gradients (seen, not numbered), the design rules for shapes and
  characters, the role of labels, and the music (nobody listened).
- The caption numbers describe titles and labels at the top, not captions (`build.captions.present` is false).

## Not measured
Illustration detail, shape design, character design, story, music (eye only or not at all); slow dissolves and fades
longer than 1.5 s.
