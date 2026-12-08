# copy-any-style

A free Claude Code skill that studies the **style** of any animation and makes a new, original film in that style
from code: it measures the references, matches them to the nearest proven recipe, adapts that recipe, and checks the
result with hard detail and pace gates.

"Copy" here means the style only: pacing, cut rhythm, camera feel, colour, light, look, caption habits, voice speed.
It never copies a channel's videos, frames, characters, mascots, logos, voice, music or scripts. The films it makes
are "in the style of", never the channel's work.

<p align="center"><img src="docs/showcase.jpg" alt="Frames from the proven Blender recipes" width="640"></p>
<p align="center"><em>Frames from the proven Blender recipes the skill builds from (all our own films): a narrated
heart explainer, a narrated walking story, a sticker-head villager, a cut-out history scene, inside a blood vessel,
an X-ray reveal.</em></p>

## The loop

1. **Study.** Give it a few reference videos you may study (or a folder of frames). It measures cuts and soft
   transitions, shot lengths, camera moves, colour, detail, secondary motion, captions, loudness and voice speed,
   makes contact sheets, looks at them, and writes a style profile.
2. **Match.** It ranks every proven recipe against the profile: first by eye (3D or 2D, kind of characters, line,
   surface), then by the numbers. It names the two closest and what has to change. If nothing is close, it says so.
3. **Adapt.** It starts from that recipe (a finished, hand-tuned film script, not an empty template) and adapts
   palette, light, shot lengths, transitions, camera, captions, voice pace and loudness to the profile, with many
   look rounds on stills against the reference sheets.
4. **Check with gates.** It measures its own film the same way. Detail (texture, colour regions, empty area,
   secondary motion) and pace (shot length, shot changes, camera speed) are gates: if one is missed the report says
   NOT DONE with the fix, and the film is not finished.

## The recipe library

**Blender recipes** (from the author's cine3d work; each has a card with our own frames and measured numbers):

| recipe | what it is | s/frame |
|---|---|---|
| heart-film | 38 s narrated explainer, 18 shots: a person turns to X-ray glass, macro organs, cells, a vessel; whip camera, captions, sound mix | 3.7 |
| circles-film | 29 s narrated true story, 12 shots: mocap walkers in a code-built forest and field, path lines, map | 4.3 |
| human-xray | a realistic person, the torso turns to glass and shows a beating heart | 4.2 |
| inside-body | inside a blood vessel, hundreds of cells, warm glow | 6.0 |
| sticker-folk | a sticker-head villager at a well in a dense, warm, lit 3D set | 5.2 |
| doodle-history | inked cut-outs over painted multiplane landscapes | 1.1 |

**The 17 toonshorts styles** (route 5, from the author's companion skill
[toonshorts](https://github.com/sannatkrdev-art/toonshorts-skill), MIT): pop art, clay, X-ray scan, paper cutout,
pencil, miniature town, toy bricks, oil paint, stick figure, kinetic type, old ink cartoon, collage, watercolour,
ASCII terminal, lo-fi anime, cel-shaded anime, 3D roundfolk. copy-any-style does not copy them; it drives that skill.
Each has a card in `recipes/toonshorts/` with numbers measured from an existing render (roundfolk: from its guide
only, no render found).

<p align="center"><img src="docs/route5-styles.jpg" alt="The toonshorts styles grid" width="360"></p>

## What "any style" means

It can **study** any animation given as video or frames. It can **rebuild** a style when a proven recipe is near:
realistic and stylised 3D, sticker people in lit worlds, cut-outs over painted backgrounds, and the 17 code-drawn
styles. It **cannot** rebuild frame-by-frame hand-drawn character animation (anime acting), live action, or the
look of AI-generated video, and it never reproduces a channel's characters, voice, music or illustration craft.

A lesson that shaped this design: in the first version, a style the skill had never seen (Kurzgesagt) was built from
a thin generic kit in one pass. It passed 24 of 32 measured statistics and was still far too plain to show; the
owner rejected it and two similar first-pass films. That is why the build now starts from proven recipes, why
detail and pace are gates, and why the matching step says "LOW confidence" when no recipe is close (it does for
Kurzgesagt today: there is no dense dark-gradient vector recipe yet).

## Studied styles

`styles/` holds four profiles studied from public videos on 2026-12-08, for style only, not affiliated:
`zack-d-films-style` (nearest recipes: circles-film, human-xray, heart-film), `ricks-clips-style` (sticker-folk),
`historically-style` (doodle-history, then toonshorts ink / lo-fi / watercolour), `kurzgesagt-style` (no close
recipe: LOW confidence). Their reference videos were deleted after the study.

What the measurements corrected in the author's earlier hand-made notes: the Zack D. Films Shorts use no hard cuts
(every change is a whip or push-through), never lock the camera, spread each move over the shot, and caption in
small sentence-case two-word cards with a shadow; the narrator speaks about 3 words per second with 0.33 s pauses
at about -11 LUFS. The heart-film recipe now follows these when the profile says so (and keeps the original values
when it does not).

## Install

```bash
git clone https://github.com/sannatkrdev-art/copy-any-style.git ~/.claude/skills/copy-any-style
```
```bash
~/.claude/skills/copy-any-style/scripts/setup.sh && ~/.claude/skills/copy-any-style/scripts/film.sh check
```

Needs Blender 5.x, ffmpeg and Python 3 (setup makes a small venv with numpy). Optional: `tesseract` (caption words),
`faster-whisper` (`setup.sh --with-speech`, voice speed). For the 17 route-5 styles: the toonshorts skill (Claude
asks first, then `scripts/toonshorts.sh fetch` and `setup`; it needs Node 18+ and Chrome). The realistic-person
recipes use a free Microsoft Rocketbox character (MIT, about 90 MB, downloaded only with your yes). Built and
tested on macOS (Apple M4).

## Use

- "Study these three videos and make one like it about volcanoes." (with the file paths)
- "Reverse engineer this animation style: ~/refs/frames/"
- "Make a video in the Zack D. Films style about why we yawn." (uses the studied profile)

## One run, by hand

```bash
S=~/.claude/skills/copy-any-style
$S/.venv/bin/python $S/scripts/study.py ref1.mp4 ref2.mp4 --out styles/mystyle/
# look at styles/mystyle/ref/sheets/*.jpg, write profile.md and profile.json
$S/.venv/bin/python $S/scripts/match.py styles/mystyle/profile.json --dim 3d --chars sticker --line none --surface render
$S/scripts/new_film.sh sticker-folk myfilm styles/mystyle/profile.json
$S/scripts/film.sh still myfilm/film.py 85 myfilm/out/look/f85.png      # many look rounds before animating
$S/scripts/film.sh render myfilm/film.py 1 170 myfilm/out/seq
$S/scripts/film.sh encode myfilm/out/seq myfilm/out/film.mp4
$S/.venv/bin/python $S/scripts/check.py myfilm/out/film.mp4 --profile styles/mystyle/profile.json   # gates
```

## What is measured, and what is not

Measured: hard cuts and soft transitions, shot lengths, camera move kinds and speed, palette, brightness, contrast,
warmth, focus, detail (texture, colour regions, empty area, secondary motion), caption position, size, words per
card and card rate, loudness, voice speed and pauses. Not measured: slow dissolves and fades, true 3D camera paths,
music and effects (a rough guess only), character design, acting, story, humour. Numbers say only that the
statistics are similar; every report says that likeness also needs a human eye, and the model cannot hear.

## Honest notes

- Not affiliated with or endorsed by any channel named here or any channel you study.
- Rendering takes time: 1 to 6.5 s per frame for the Blender recipes, 0.2 to 2 s for the toonshorts styles.
- You need Claude Code, which is a paid product. The skill, Blender, ffmpeg, Node and Python are free.
- What you can truthfully say about a film made with it: `references/wording.md`.

## Licence

MIT, see [LICENSE](LICENSE). The Blender recipes come from the author's cine3d work (MIT); the toonshorts styles stay
in the toonshorts repository (MIT). The optional character is Microsoft Rocketbox (MIT). Channel names only say whose
style was studied; all trademarks belong to their owners.
