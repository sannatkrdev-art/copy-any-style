# What study.py and check.py measure

Both run the same code (`scripts/measure.py`) with the same settings, so a target and a result are comparable.
Required: ffmpeg/ffprobe and Python with numpy. Optional: `tesseract` (caption words) and `faster-whisper` with a
model already on disk (voice). Each group in `measure.json` has a `how` string; anything skipped is listed under
`not_measured`, never filled with a guess.

| group | numbers | how | library | without the optional library |
|---|---|---|---|---|
| format | width, height, aspect, fps, duration, frames | ffprobe | ffmpeg | - |
| pacing | shots, cuts per 10 s, shot median / mean / p10 / p90, first cut, every shot's length | hard cuts as one-frame spikes of colour-histogram + pixel change on every frame at 144 px short side; the spike must be 2.5x the calmer side and 1.6x the busier side (two frames each way), and the picture layout must change (thumbnail correlation < 0.85) | numpy | - |
| camera (per shot and pooled) | kind (locked, fast-then-settle, accelerating, steady, varied), path length, median and peak speed (frame widths per second), share of the move in the first quarter, time of the peak, shake (RMS, frame widths), zoom total, roll, direction, confidence | global 2D motion between frames: whole-frame phase correlation for the shift, zoom and roll fitted to 32 px blocks | numpy | - |
| motion energy | median, p90 | mean absolute pixel change between frames, cuts left out | numpy | - |
| colour | palette (6 colours, k-means in CIE Lab, with shares), L* mean / p5 / p95, contrast (L* spread), chroma, warmth, coloured share, near-black / near-white share, centre minus border brightness and chroma | 2 samples per second at 640 px long side (max 600 samples) | numpy | - |
| focus | centre vs border sharpness, blurred-area share, edge energy | Laplacian energy in 16 px tiles | numpy | - |
| captions | present share, y centre, letter height, words per card, lines per card, changes per 10 s, other text share, examples | OCR (tesseract psm 11 on the frame and a white-text mask, confidence >= 70), the caption band = the height where most words sit | tesseract | pixel heuristic for text bands (position and height only; no words) |
| audio | integrated loudness (LUFS), loudness range, true peak, silent share, onset rate (guess) | ffmpeg ebur128; 50 ms RMS; spectral flux | ffmpeg, numpy | - |
| voice | words, words per second, first word, pause median / p90, pauses per 10 s, speech share, music bed guess and tonality guess | faster-whisper word times on the decoded track; bed = level and spectral flatness in gaps between words | faster-whisper (local model) | quiet-gap count and median from the RMS only |

## Known limits (tested on two finished 30-40 s films with 28 known cuts)

- Cuts: 28 of 28 found, 1 false cut (a sudden haze change inside a shot). Dissolves, fades and whip transitions
  without a hard cut are not counted; a style built on dissolves will look like long shots. Check the shot sheets.
- Camera motion is 2D image motion. A 3D orbit or dolly reads as shift plus zoom; parallax lowers the confidence;
  motion-blurred whips are under-measured in their fastest frames. The kinds matched the written shot notes of the
  test films (whip-and-settle vs two-part moves).
- Caption changes are counted between 2-per-second samples, so faster card changes are undercounted, and OCR
  misreads count as changes. Letter height is the tight box of the letters (outline excluded).
- Focus numbers depend on resolution and compression. Compare only videos measured by this tool, at similar size.
- Colour is measured on the encoded video (sRGB). Burned-in captions and overlays are part of the picture.
- The music and effects fields are guesses from the spectrum, marked as such. Nothing here hears music or recognises
  a voice.
- Not measured at all: character design, model detail, materials, acting, story, meaning. These come from looking
  at the sheets, and from a person listening.

## Contact sheets (study.py)

- `ref/sheets/<ref>_shots_N.jpg`: first, middle and last frame of every shot (labelled S<n> a/b/c and time), two
  shots per row for vertical video, one for horizontal, five rows per page (about 1000 x 1500 px).
- `ref/sheets/<ref>_strip_N.jpg`: a frame every 0.5 s with its time, 60 per page; thinned for long videos so a video
  has at most 4 pages.

## Speed (Apple M4, one 38 s 720x1280 video)

About 25 s for everything with OCR and speech-to-text, 6 s with numpy only. Roughly 0.7 s per second of video with
all extras; a 10-minute reference takes about 7 minutes.
