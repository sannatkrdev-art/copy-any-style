# zack-d-films-style: style profile

Studied from 4 public videos of the Zack D. Films channel on 2026-12-08 (vertical Shorts, 27 to 37 s, 2.2 minutes
in all), with `scripts/study.py`. Not affiliated with or endorsed by Zack D. Films. This profile describes a style
only: no frames, characters, voices or scripts are copied.

## The look in one paragraph
Realistic, game-cinematic 3D renders (soft global illumination, real-ish skin, hair and fur, glossy props) told as a
true story or a "how does this work" fact. Almost every picture is a close or medium-close shot of hands, faces,
animals or objects, often from a high or very low angle, with shallow focus. The camera never stops: it drifts,
pushes and swoops, and the shots are joined by fast camera moves that blur from one picture into the next instead of
hard cuts. A small white sentence-case caption of two words sits low in the frame the whole time. (seen: all four
strip sheets; measured: see below)

## Shots and camera
- Framing: close-ups dominate (a hand pouring oil, a fingernail, a foot, a rat's fur); medium shots of people for
  story beats; rare wide shots (a park, a field of soldiers). Subject centred. (seen: strips of all four)
- Moves (measured over 38 shots): **0 % locked-off**, 0 % fast-then-settle; 66 % "varied" (more than one move or a
  changing speed inside the shot), 32 % steady drift. Median speed 0.30 frame widths per second, peak 1.29.
  Only 28 % of a move happens in its first quarter: moves are spread across the shot, not front-loaded. Push-ins in
  53 % of shots, pull-outs in 21 %. Handheld shake about 0.7 % of the frame width.
- Lens feel: shallow focus (centre 2.0x sharper than the border, 67 % of the picture soft). (measured)
- One of the four videos (a physics explainer with stacked blocks) is a single continuous 37 s shot on one blue set,
  with the camera moving around it. (measured: 0 transitions; seen: vHE strip)

## Pacing and cut rhythm
- Measured (3 story videos + 1 explainer): median shot 2.35 s, short shots 0.62 s (p10), long 5.3 s (p90), 2.6 shot
  changes per 10 s pooled (2.9 to 4.0 in the three story videos), first change at 0.9 s.
- **Every shot change is soft: 34 of 34 are whip or push-through transitions, 0 hard cuts.** The camera flies
  fast toward or past something (fur, a table edge, a zoom-blur burst), and the next picture is already there when
  the blur clears (seen: frames 62-73 and 152-163 of the first video, one frame at a time).
- The rhythm follows the narration: a new picture for each clause, roughly every 1.5 to 3 s.

## Colour and light
- Measured palette (pooled): sky blue `#49a2db` 23 %, near-black `#1d1b1c` 21 %, grey-blue `#94b7c6` 21 %, plus
  greys, warm skin and brown. Brightness L* 47 (spread 13 between videos), contrast 19.9, colourfulness 20 (low to
  medium), warmth -0.26 (slightly cool), 7 % near-black.
- Centre 6 L* brighter than the border: a lit subject over a darker surround, often a vignette. (measured, seen)
- Seen: soft daylight or blue clinical light, blue walls and sky behind warm skin; night scenes are dark with a
  rim light. Glossy highlights on wet things (oil, sauce).

## Models, materials and character design
- Seen: realistic adult people with game-quality faces and clothes (doctors, nurses, soldiers, a man in a hat);
  animals with real fur; props with readable printed labels (a form, a pepper shaker, a monitor). Text inside the
  picture carries story facts ("NO ACTIVITY", "ORGAN DONATION FORM").
- Explainer videos switch to a clean stylised set: wooden blocks, a table, a plain blue gradient background, drawn
  graphic overlays (arrows, dimension lines, fractions, dots on the centre of mass).

## Motion and acting
- Measured motion energy 0.021 (high: about twice our earlier test films). Seen: hands do things in close-up
  (pouring, scraping, writing), faces react with clear expressions, animals walk and steal.

## Text and captions
- Measured: captions in 94 % of samples, centred at 0.78 of the height, letter height 3.0 % of the frame (small),
  2 words per card, 14 card changes per 10 s (dense pass, 6 fps), cards last about 0.5 to 0.8 s.
- Seen: white sentence-case text ("and dumping oil", "He popped a wheelie"), regular bold sans weight, a soft dark
  shadow, no heavy outline, no box. Lower-case except sentence starts and names.

## Sound and voice
- Measured: one narrator for the whole video, 3.02 words per second (spread 0.11), pauses about 0.33 s, speech
  88 % of the time, starting at 0.0 s. Very loud master: -11 LUFS integrated (-9 to -14), almost no silence.
- Guess: a continuous bed under the voice about 10 dB down, noisy rather than tonal (ambience and effects).
  Onsets about 6.6 per 10 s (effects hits, guess). Not heard by a person.

## Story and script shape
- Seen and transcribed: first word at 0.0 s with the subject in frame ("He popped a wheelie", "The bronze tiger");
  a chain of short clauses in past tense, each with its own picture; a twist or reveal in the last third; ends on
  the consequence. About 75 to 110 words.

## What makes it recognisably this style (get these 5 right first)
1. Realistic, softly lit 3D close-ups of hands, faces, animals and objects; shallow focus.
2. No hard cuts: fast camera whips or push-throughs carry you from one picture to the next.
3. A camera that never stops moving (0 % locked shots).
4. A small white two-word caption low in the frame, changing with every phrase.
5. A fast, flat, continuous narration (about 3 words per second, short pauses) from the first frame.

## What cannot be reproduced from code, and why
- Their character quality (faces, hair, cloth) comes from game-engine assets and artists. The route-1 kit has one
  MIT library person (Rocketbox), game-quality, with limited faces and no hair simulation.
- Fur, liquids (oil pouring, sauce) and crowds need simulation or sculpted assets; code-built versions read simpler.
- The voice: never imitate the channel's narrator. Use your own voice or a neutral TTS.

## Route
Route 1 (realistic 3D). Reason: path-traced people, skin, fur and props with shallow focus are route 1; nothing is
flat or drawn. The physics-explainer variant (plain set, drawn overlays) is also route 1 with route-4 overlays.

## Corrections to the earlier hand-made assumptions
The earlier cine3d look notes (human-xray, inside-body) and the heart and circles films assumed things the
measurements now change:
- "Locked or slowly pushing camera" (inside-body notes): wrong. 0 % of 38 shots are locked; the camera always
  moves. The films' fix (fast whips that settle, 71-78 % front-loaded) is also not what the channel does: its moves
  are spread over the shot (28 % in the first quarter) and the speed sits in the transitions.
- Hard cuts on line starts (heart and circles films): the channel uses no hard cuts at all in these four videos.
- Captions "white, dark outline, 1 to 3 words, upper case" (notes) / 70 px Arial Black upper case (films): the
  channel's cards are 2 words, sentence case, small (3.0 % letter height against the films' 4.1 %), with a soft
  shadow instead of a thick outline.
- Voice: the films' 3.0 words per second was right; their pauses (0.42-0.52 s) are longer than the channel's 0.33 s
  (the heart NOTES already suspected this). The films are 8 LU quieter (-19 against -11 LUFS).
- Shot length: the films' 2.1 s median is close to the channel's 2.35 s, but the channel has more very short
  (0.6 s) and very long (5.3 s) shots.

## Corrections to the measured numbers
- The pooled shot-length numbers include the single-shot explainer (37 s); the three story videos alone have a
  median of 1.6 to 2.5 s. Build numbers keep the pooled values.
- Shot boundaries in these videos are soft transitions found by the burst detector; a slow push between two framings
  of the same subject is not counted, which matches what a viewer calls one shot.

## Not measured
Character design, model detail, materials, acting and story beyond what is written above (eye only); music and effects
beyond the spectral guess (nobody listened); slow dissolves and fades longer than 1.5 s.
