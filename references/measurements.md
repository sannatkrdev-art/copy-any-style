# What study.py and check.py measure

Both run the same code (`scripts/measure.py`) with the same settings, so a target and a result are comparable.
Required: ffmpeg/ffprobe and Python with numpy. Optional: `tesseract` (caption words) and `faster-whisper` with a
model already on disk (voice). Each group in `measure.json` has a `how` string; anything skipped is listed under
`not_measured`, never filled with a guess.

| group | numbers | how | library | without the optional library |
|---|---|---|---|---|
| format | width, height, aspect, fps, duration, frames | ffprobe | ffmpeg | - |
| pacing | shots, hard cuts, soft transitions, soft share, cuts per 10 s, shot median / mean / p10 / p90, first cut, every shot's length | hard cuts: one-frame spikes of colour-histogram + pixel change on every frame at 144 px short side (2.5x the calmer side, 1.6x the busier side, layout must change). Soft transitions: a burst of fast change up to 1.5 s long after which the picture is a different picture (thumbnail correlation < 0.35, histogram distance > 0.2): whip pans, push-throughs, quick crossfades | numpy | - |
| camera (per shot and pooled) | kind (locked, fast-then-settle, accelerating, steady, varied), path length, median and peak speed (frame widths per second), share of the move in the first quarter, time of the peak, shake (RMS, frame widths), zoom total, roll, direction, confidence | global 2D motion between frames: whole-frame phase correlation for the shift, zoom and roll fitted to 32 px blocks | numpy | - |
| motion energy | median, p90 | mean absolute pixel change between frames, cuts left out | numpy | - |
| colour | palette (6 colours, k-means in CIE Lab, with shares), L* mean / p5 / p95, contrast (L* spread), chroma, warmth, coloured share, near-black / near-white share, centre minus border brightness and chroma | 2 samples per second at 640 px long side (max 600 samples) | numpy | - |
| detail | gradient entropy (texture richness), colour regions (segments), flat share (empty area), edge density, colours, moving share (secondary motion) | per 2 fps sample at 640 px: entropy of the gradient-strength histogram; connected regions of one quantised colour (216 colours) on a 160 px grid; share of 16 px tiles with almost no variation; share of 8 px tiles that still change after the camera's global shift is removed | numpy | - |
| focus | centre vs border sharpness, blurred-area share, edge energy | Laplacian energy in 16 px tiles | numpy | - |
| captions | present share, y centre, letter height, other text share (from the 2 fps samples); words per card, changes per 10 s, card length, examples (from the dense pass) | 2 fps: OCR (tesseract psm 11 on the frame and a white-text mask, confidence >= 70), the caption band = the height where most words sit. Dense pass: that band only, 6 fps at 1280 px long side, OCR whenever the band's picture changed; a new card = text less than 60 % similar to the previous card | tesseract | pixel heuristic for text bands (position and height only; no words, no dense pass) |
| audio | integrated loudness (LUFS), loudness range, true peak, silent share, onset rate (guess) | ffmpeg ebur128; 50 ms RMS; spectral flux | ffmpeg, numpy | - |
| voice | words, words per second, first word, pause median / p90, pauses per 10 s, speech share, music bed guess and tonality guess | faster-whisper word times on the decoded track; bed = level and spectral flatness in gaps between words | faster-whisper (local model) | quiet-gap count and median from the RMS only |

## Known limits (tested on two finished 30-40 s films with 28 known cuts)

- Hard cuts: 28 of 28 found on two test films, 1 false (a sudden haze change inside a shot).
- Soft transitions: added after the first real study found 0 hard cuts in four Zack D. Films Shorts (every change is
  a whip or push-through). Checked by eye frame by frame on two of them; the detector adds none on the two test films
  with hard cuts and one on each where a whip inside a shot reframes completely. It misses a quick crossfade between
  two similar views of the same set, and slow dissolves or fades longer than 1.5 s.
- Spread across references: standard deviation for 2 videos, median absolute deviation x 1.4826 from 3 on, so one
  odd video (a 37 s single-shot explainer among 2 s shots) does not blow up the tolerances.
- Camera motion is 2D image motion. A 3D orbit or dolly reads as shift plus zoom; parallax lowers the confidence;
  motion-blurred whips are under-measured in their fastest frames. The kinds matched the written shot notes of the
  test films (whip-and-settle vs two-part moves).
- Caption cards: the dense pass found 66 cards where a film had 61 (about +8 %: a misread half of a two-word card
  counts as a new card). Card length is therefore a little short. The 2 fps values are kept as *_sparse.
  Letter height is the tight box of the letters (outline excluded).
- Transitions: dissolves, wipes and whip transitions are not detected and are listed as not measured.
- Focus numbers depend on resolution and compression. Compare only videos measured by this tool, at similar size.
- Colour is measured on the encoded video (sRGB). Burned-in captions and overlays are part of the picture.
- The music and effects fields are guesses from the spectrum, marked as such. Nothing here hears music or recognises
  a voice.
- Not measured at all: character design, model detail, materials, acting, story, meaning. These come from looking
  at the sheets, and from a person listening.

## Detail and pace gates (calibration, 2026-12-08)

The first three test films were rejected by the owner as plain and slow; the films he liked came from rich,
hand-tuned scripts. The detail metrics were chosen to separate the two, and measured on both:

| film | texture (bits) | colour regions | flat share | moving share | median shot |
|---|---|---|---|---|---|
| GOOD heart-film | 1.56 | 300 | 0.43 | 0.104 | 2.07 s |
| GOOD circles-film | 1.50 | 274 | 0.42 | 0.150 | 1.95 s |
| GOOD sticker-folk | 1.63 | 302 | 0.30 | 0.046 | single 5.7 s shot |
| GOOD doodle-history | 2.85 | 473 | 0.01 | 0.094 | single 5.7 s shot |
| GOOD inside-body | 1.37 | 317 | 0.35 | 0.098 | single 5.5 s shot |
| GOOD zack-human (human-xray) | 1.94 | 319 | 0.19 | 0.000 | single 5.5 s shot |
| REJECTED kurzgesagt test | 0.44 | 92 | 0.71 | 0.000 | 6.5 s |
| REJECTED historically test | 0.62 | 75 | 0.69 | 0.000 | 2.55 s |
| REJECTED rick's test | 1.38 | 269 | 0.40 | 0.017 | 5.2 s |

Texture, colour regions and flat share separate the two flat rejected films clearly. The rejected Rick's test is a
path-traced 3D film and scores near the good ones on these (render noise and shading add texture); what failed
there is pace (5.2 s shots against the profile's 2.6 s, few shot changes, a slow camera) and an empty set that the
moving-share number shows (0.017). So the gates are detail AND pace together:

- gates (`scripts/profile_spec.py: GATES`): texture, colour regions, flat share, moving share (when the profile has a
  measured target), median shot length, shot changes per 10 s, camera speed. Detail gates are one-sided (richer is
  never a fault); pace gates are two-sided. A gate is missed when the distance on the bad side is above 1.
- floors when a profile has no measured detail (`FLOORS`, from the good films): texture >= 1.3 bits, colour regions
  >= 270, flat share <= 0.43. Styles that are flat by design (X-ray scans, stick figures) need their own measured
  target instead; study a reference and the floor is not used.
- The four profiles in `styles/` were studied before the detail metric existed and their reference videos were
  deleted after the study, so they use the floors for detail and their measured numbers for pace.
- check.py reports a missed gate as NOT DONE with the fix. SKILL.md forbids calling such a film finished.

## Tolerances (what "pass" means)

Each target's tolerance is a fixed rule per trait (in `scripts/profile_spec.py`: an absolute width, or a share of the
value with a floor), widened to 1.5 x the spread between the reference videos when that is larger. distance =
|got - target| / tolerance; pass <= 1, near <= 2, miss > 2. One reference video gives no spread, so its targets are
narrower than the style really is: study 3 or more.

## Camera speed in a build

The kits match the *shape* of camera moves from the profile (share of the move in its first quarter, locked / whip /
steady proportions, shake). Absolute speed in frame widths per second depends on the 3D distances in each shot, so
it is tuned by eye and by re-running check.py until the camera rows pass.

## Contact sheets (study.py)

- `ref/sheets/<ref>_shots_N.jpg`: first, middle and last frame of every shot (labelled S<n> a/b/c and time), two
  shots per row for vertical video, one for horizontal, five rows per page (about 1000 x 1500 px).
- `ref/sheets/<ref>_strip_N.jpg`: a frame every 0.5 s with its time, 60 per page; thinned for long videos so a video
  has at most 4 pages.

## Speed (Apple M4, one 38 s 720x1280 video)

About 25 s for everything with OCR and speech-to-text, 6 s with numpy only. Roughly 0.7 s per second of video with
all extras; a 10-minute reference takes about 7 minutes.
