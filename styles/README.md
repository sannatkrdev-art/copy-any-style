# styles/

One folder per studied style. What may be committed, and what never:

```
styles/<name>/
  profile.md          the written profile (references/profile-template.md)      committed
  profile.json        targets + build numbers (check.py and the kits read it)  committed
  profile.draft.json  what study.py drafted before Claude looked                 committed or deleted
  sheets/             contact sheets of OUR OWN films made in this style         committed (optional)
  ref/                everything made from the reference videos:                 NEVER committed (.gitignore)
    measure.json        full measurements, incl. OCR'd caption words and file names
    sheets/             contact sheets made of the reference frames
    (reference media)   if the user keeps videos here, they stay here, local only
```

`ref/` holds frames and words of someone else's work. It exists so Claude can look at them while studying; it is
never copied into a film, a repo, or anything published. `.gitignore` excludes `styles/*/ref/` and every common
video, audio and image format inside `styles/` except our own `sheets/*.jpg`.

## Adding a ready-made profile

A ready-made profile is a `profile.md` + `profile.json` that ships with the skill, so a user can make a film in that
style without studying references first. To add one:

1. Get references the right way: the user's own files, or videos they confirm they may study (see SKILL.md, "Ask
   first"). Note what was studied in profile.md as counts and minutes, not as file names or links.
2. `scripts/study.py <videos...> --out styles/<name>/` and read every sheet in `ref/sheets/`.
3. Write `profile.md` from the template and `profile.json` from the draft (route, route_reason, in_the_style_of,
   caption look). Name the folder after the look, e.g. `macro-explainer-3d`, and say "in the style of <channel>" in
   profile.md; a profile never claims to be the channel's.
4. Prove it: make a short film with the route's kit, run `check.py`, and keep the report and our own film's sheet in
   `styles/<name>/sheets/`. Say honestly in profile.md how close it got and what was not measured.
5. Commit only `profile.md`, `profile.json` and `sheets/`. Run `git status` and check that nothing from `ref/` shows.

Included (studied 2026-12-08): `zack-d-films-style`, `ricks-clips-style`, `historically-style`,
`kurzgesagt-style`. Their reference videos were deleted after the study; detail gates use the floors (references/measurements.md).
