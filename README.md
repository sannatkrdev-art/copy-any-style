# animstyle

A free Claude Code skill that studies the style of an animation channel and makes a new, original film in that
style, entirely from code. Then it measures its own film against the style and tells you how close it got.

1. **Study.** You give it a few reference videos you may study (or a folder of frames). It measures them: cut rhythm,
   camera moves, colours, focus, captions, loudness, voice speed. It makes contact sheets, looks at them, and writes
   a style profile.
2. **Build.** It writes a new film on a new topic in that style with Blender, using one of four kits (realistic 3D,
   stylised 3D with sticker characters, 2.5D layered cut-outs, flat vector graphics). The profile's numbers drive the
   kit: shot lengths, camera speed, palette, caption size and position, loudness.
3. **Check.** It runs the same measurements on the new film and prints a table: target, result, pass / near / miss.

<p align="center"><img src="docs/kits.jpg" alt="One test still from each of the four kits, default palette" width="640"></p>
<p align="center"><em>One still from each kit with the default palette: starting points, not finished looks.</em></p>

## Honest notes first

- **It copies nothing.** No frames, sound, characters, logos or scripts from the references. Reference files are
  read on your machine and never copied into the film or into git. Films are "in the style of", never the channel's.
- **Not affiliated** with or endorsed by any channel whose style you study.
- **Numbers are not likeness.** Matching statistics (cut rhythm, colour spread) is not the same as looking alike. The
  report says so, and you still need to watch the film yourself.
- **Some styles are out of reach.** Hand-drawn frame-by-frame animation (anime), live action and AI-video looks
  cannot be made convincingly from code today. The skill says so instead of faking them.
- **It cannot hear.** Sound levels are measured; tone and timing need your ears.
- **Rendering takes time.** 0.3 to 6.5 seconds per frame on an Apple M4. A 30 s film is 900 frames.
- **You need Claude Code**, which is a paid product. The skill, Blender, ffmpeg and Python are free.

## Install

```bash
git clone https://github.com/<owner>/animstyle-skill.git ~/.claude/skills/animstyle
```
```bash
~/.claude/skills/animstyle/scripts/setup.sh && ~/.claude/skills/animstyle/scripts/film.sh check
```

Needs Blender 5.x, ffmpeg and Python 3 (the setup makes a small venv with numpy). Optional: `tesseract` reads
caption words, `faster-whisper` (`setup.sh --with-speech`) measures voice speed. Without them those numbers are
skipped and listed as "not measured". Built and tested on macOS (Apple silicon).

## Use

In Claude Code, say one of these:

- "Study these three videos and make one like it about volcanoes." (with the file paths)
- "Reverse engineer this animation style: ~/refs/frames/"
- "Make a video in the style of a 3D medical explainer channel about how vaccines work."

Claude asks where the references come from, studies them, shows you the profile and the route it picked, writes and
fact-checks a script, renders test stills and looks at them, renders the film, and checks it.

## One run, by hand

```bash
S=~/.claude/skills/animstyle
$S/.venv/bin/python $S/scripts/study.py ref1.mp4 ref2.mp4 --out styles/mystyle/
# read styles/mystyle/ref/sheets/*.jpg, write profile.md, copy profile.draft.json to profile.json and fill the route
$S/scripts/new_film.sh route4-flat2d myfilm styles/mystyle/profile.json
$S/scripts/film.sh still myfilm/film.py 40 myfilm/out/look/f40.png
$S/scripts/film.sh render-all myfilm/film.py myfilm/out/seq
$S/scripts/film.sh encode myfilm/out/seq/all myfilm/out/film.mp4
$S/.venv/bin/python $S/scripts/check.py myfilm/out/film.mp4 --profile styles/mystyle/profile.json
```

## What works, what does not

Works (tested on two finished 30-40 s films): cut detection (28 of 28 known cuts, 1 false), shot lengths, camera
move kinds (whip-and-settle vs steady vs two-part), palette, brightness, contrast, warmth, caption position, size and
words per card, loudness, voice speed and pauses. A film checked against its own profile passes all 35 traits; two
films by the same tools but with different colours pass pacing, captions and sound and miss colour, as they should.
All four kits render.

Does not (yet): dissolves and fades are not counted as cuts; 3D camera moves are measured as 2D image motion; music
and effects are rough guesses; character design, acting and story are judged by eye only; the kits are starting
points, not finished looks. No ready-made style profiles are included yet.

## What is inside

- `SKILL.md`: the study, build, check loop for Claude.
- `scripts/`: `study.py`, `check.py`, `measure.py`, `still_stats.py`, `word_times.py`, `film.sh`, `sheet.sh`,
  `new_film.sh`, `setup.sh`, `get_character.sh`.
- `kits/`: a profile-driven starting film per route, a shared Blender library, caption and sound tools, and full
  worked examples in `recipes/`.
- `references/`: profile template, route guide, what each measurement means, Blender rules, script and sound.
- `styles/`: where profiles live (reference material in `styles/*/ref/` is never committed).

## Licence

MIT, see [LICENSE](LICENSE). The worked examples in `kits/*/recipes/` come from the author's earlier cine3d skill
(MIT). The optional library character is Microsoft Rocketbox (MIT), downloaded only when you allow it.
