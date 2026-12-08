# route 1 recipes

Full worked examples, ported unchanged from the cine3d skill (same author, MIT). Each is one Blender script that
builds a 5.5 s shot from nothing; the `.md` beside it is the recipe with numbers, what went wrong and the honest gap;
the `.jpg` is six frames of its real output.

- `human-xray.py` / `.md`: a Rocketbox person in daylight; the torso turns to glass and shows a beating heart.
  Needs the character: `scripts/get_character.sh` (about 90 MB, MIT, ask the user first), then
  `COPYSTYLE_CHARACTER=<folder>/Male_Adult_01` (the older name `CINE3D_CHARACTER` also works).
- `inside-body.py` / `.md`: travelling inside a blood vessel, EEVEE with a volume.

Run one: `<skill>/scripts/film.sh still <skill>/kits/route1-real3d/recipes/inside-body.py 80 out/test.png`.
These examples are single shots with their own CLI (`still`, `render`); they do not read profile.json. Take their
materials, rigs and set builders into a kit film.py.
