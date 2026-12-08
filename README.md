# copy-any-style

A free Claude Code skill that studies the **style** of an animation channel and makes a new, original film in that
style, entirely from code. Then it measures its own film against the style and tells you how close it got.

"Copy" here means the style only: pacing, cut rhythm, camera feel, colour, light, look, caption habits, voice speed.
It never copies a channel's videos, frames, characters, mascots, logos, voice, music or scripts, and the films it
makes are "in the style of", never the channel's work.

1. **Study.** You give it a few reference videos you may study (or a folder of frames). It measures them: hard cuts
   and soft transitions, camera moves, colours, focus, captions, loudness, voice speed. It makes contact sheets,
   looks at them, and writes a style profile.
2. **Build.** It writes a new film on a new topic in that style with Blender, using one of four kits (realistic 3D,
   stylised 3D with sticker characters, 2.5D layered cut-outs, flat vector graphics). The profile's numbers drive the
   kit: shot lengths, camera feel, palette, caption size, position and rate, loudness.
3. **Check.** It runs the same measurements on the new film and prints a table: target, result, pass / near / miss.

<p align="center"><img src="docs/tests.jpg" alt="Frames from the three test films made from the studied profiles" width="720"></p>
<p align="center"><em>Frames from our own test films (rows: Kurzgesagt-style, Historically-style, Rick's-Clips-style
profiles). Original scenes, not the channels' work.</em></p>

## Honest notes first

- **It copies no content.** Reference files are read on your machine and never copied into the film or into git.
- **Not affiliated** with or endorsed by any channel named here or any channel you study.
- **Numbers are not likeness.** Matching statistics (cut rhythm, colour spread) is not looking alike. Every check
  report says so. You still need to watch the film yourself.
- **It cannot hear.** Loudness and voice speed are measured; tone and timing need your ears.
- **You need Claude Code**, which is a paid product. The skill, Blender, ffmpeg and Python are free.

## What "any style" really means

The skill can **study** any animation you can give it as video or frames: the measurements work on 3D, 2D, motion
graphics, anime and live action alike.

It can **rebuild** a style from code only when the style is made of things code can make:

| can study and rebuild (with the gaps listed) | can study, cannot rebuild convincingly |
|---|---|
| realistic or stylised 3D renders (people, objects, macro, sticker characters in lit sets) | frame-by-frame hand-drawn character animation (anime, classic 2D acting) |
| flat vector motion graphics (shapes, gradients, glows, icons, labels) | live action, rotoscope |
| cut-out / limited 2D animation over painted backgrounds | the look of AI-generated video |
| cut rhythm, transitions, camera feel, colour grade, captions, loudness of any of these | a channel's own characters, voice, music and illustration craft (never copied) |

Even inside the "rebuild" column the craft gap stays. The Kurzgesagt test below was a style the skill had never
seen: it matched 24 of 32 measured traits and still looks sparse and generic next to the real illustrations.

## Results: four real styles (studied 2026-12-08)

The profiles are in `styles/`. Each was studied from public videos of the channel, for style only. Check numbers are
pass / near / miss out of the traits that could be measured (silent test films: the sound rows are not measured).

| style profile | studied | route | test film | check | verdict by eye |
|---|---|---|---|---|---|
| `zack-d-films-style` | 4 Shorts, 2.2 min | 1 realistic 3D | no new render: the author's two earlier 3D films checked against it | 17 / 9 / 10 and 22 / 9 / 5 of 36 | right length, voice speed and caption rhythm; wrong transitions (hard cuts, theirs are 100 % whip or push-through), front-loaded camera, 8 dB quieter mix |
| `ricks-clips-style` | 4 Shorts, 4.1 min | 2 stylised 3D + sticker people | the 1859 solar storm and the telegraph, 10.4 s | 21 / 6 / 5 of 32 | warm lit room, a sticker face that acts, one-word captions at 0.70; shots too long, the set far emptier than theirs |
| `historically-style` | 2 x 150 s sections | 3 cut-outs over painted backgrounds | the first recorded strike, 11 s, 2:1 | 19 / 7 / 6 of 32 | ink-outlined white heads, warm sky, held drawings, hard cuts, a title card; the drawing is clip-art simple and low in contrast |
| `kurzgesagt-style` | 2 x 150 s sections, never seen before | 4 flat vector | why the sky is blue, 13 s | 24 / 5 / 3 of 32 | navy-violet gradients, glows, labels, calm long shots; sparse and generic next to their illustration |

What the measurements corrected in the author's earlier hand-made notes on these looks:
- **Zack D. Films:** no hard cuts at all in the four Shorts studied; every change is a whip or push-through. The camera
  is never locked. Captions are small, sentence-case two-word cards.
- **Rick's Clips:** one-word captions sit at 0.70 of the height, changing about 27 times per 10 s. The narrator speaks
  3.6 words per second.
- **Historically:** the camera barely moves; cuts and pose swaps carry the story. There are no running captions, and
  the studied videos are 2:1 widescreen, not vertical.

Details are in each `profile.md`.

## Install

```bash
git clone https://github.com/sannatkrdev-art/copy-any-style.git ~/.claude/skills/copy-any-style
```
```bash
~/.claude/skills/copy-any-style/scripts/setup.sh && ~/.claude/skills/copy-any-style/scripts/film.sh check
```

Needs Blender 5.x, ffmpeg and Python 3 (the setup makes a small venv with numpy).
- Optional: `tesseract` reads caption words.
- Optional: `faster-whisper` (`setup.sh --with-speech`) measures voice speed.
- Without them those numbers are skipped and listed as "not measured".

Built and tested on macOS (Apple M4). Render times measured there: 0.2 to 0.3 s per frame for flat and cut-out
styles, 2 to 6 s for path-traced 3D.

## Use

In Claude Code, say one of these:

- "Study these three videos and make one like it about volcanoes." (with the file paths)
- "Reverse engineer this animation style: ~/refs/frames/"
- "Make a video in the Kurzgesagt style about why the sky is blue." (uses the ready-made profile)

Claude then:
1. asks where the references come from and studies them;
2. shows you the profile and the route it picked;
3. writes and fact-checks a script;
4. renders test stills and looks at them;
5. renders the film and checks it.

## One run, by hand

```bash
S=~/.claude/skills/copy-any-style
$S/.venv/bin/python $S/scripts/study.py ref1.mp4 ref2.mp4 --out styles/mystyle/
# read styles/mystyle/ref/sheets/*.jpg, write profile.md, copy profile.draft.json to profile.json, fill the route
$S/scripts/new_film.sh route4-flat2d myfilm styles/mystyle/profile.json
$S/scripts/film.sh still myfilm/film.py 40 myfilm/out/look/f40.png
$S/scripts/film.sh render-all myfilm/film.py myfilm/out/seq
$S/scripts/film.sh encode myfilm/out/seq/all myfilm/out/film.mp4
$S/.venv/bin/python $S/scripts/check.py myfilm/out/film.mp4 --profile styles/mystyle/profile.json
```

## What is measured, and what is not

**Measured:**
- hard cuts and soft transitions (on two films with 28 known cuts: 28 found, 1 false);
- shot lengths, camera move kinds and speed;
- palette, brightness, contrast, warmth, focus;
- caption position, size, words per card and card rate (a dense pass at 6 frames per second);
- loudness, voice speed and pauses.

**Not measured:**
- slow dissolves and fades;
- true 3D camera paths (measured as 2D image motion);
- music and effects (a rough guess only);
- character design, acting, story, humour.

The unmeasured traits are judged by eye from the contact sheets, and every report lists them.

## What is inside

- `SKILL.md`: the study, build, check loop for Claude.
- `scripts/`: `study.py`, `check.py`, `measure.py`, `still_stats.py`, `word_times.py`, `xfade.py`, `film.sh`,
  `sheet.sh`, `new_film.sh`, `setup.sh`, `get_character.sh`.
- `kits/`: a profile-driven starting film per route, a shared Blender library, caption and sound tools, and worked
  examples in `recipes/`.
- `references/`: profile template, route guide, what each measurement means, Blender rules, script and sound,
  and the wording guide (what you can and cannot claim when you post).
- `styles/`: the four ready-made profiles. Reference material in `styles/*/ref/` is never committed.

## Licence

MIT, see [LICENSE](LICENSE).
- The worked examples in `kits/*/recipes/` come from the author's earlier cine3d skill (MIT).
- The optional library character is Microsoft Rocketbox (MIT), downloaded only when you allow it.
- Channel names are used only to say whose style was studied; all trademarks belong to their owners.
