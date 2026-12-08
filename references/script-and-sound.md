# Script, facts, voice and sound

## Script shape
- Take the shape from profile.md "Story and script shape" (hook, structure, ending), never the words. Write a new
  script on the user's topic.
- Length: aim for the profile's median duration (`pooled.format.duration_s_median` in measure.json). Words =
  duration x the profile's words per second, minus pauses.
- One line of narration per shot is the simplest cut rule: the shot table then comes from the line starts.
- Captions: the profile's words per card, case and position (`kits/common/captions.py`).

## Facts
- Every factual claim (numbers, dates, medicine, history, science) is checked against a source before any render.
  Write the claims and their sources in the project's `FACTS.md`. Leave out what you cannot confirm, or say "about".
- A style that is known for one kind of claim (shocking facts, "you won't believe") does not lower the bar. Prefer a
  true, slightly less shocking line over a false one.
- Never put a real, identifiable private person in a film. Public figures only in factual, non-defamatory context.

## Voice
- Ask before using any paid voice service; it costs the user money and needs their key. Free options: the user's own
  recording, a local TTS they have installed, or captions only.
- Make one generation per line and keep it; fix timing with pauses, not with a second paid call.
- Word times: from the voice tool's own alignment if it has one, else `scripts/word_times.py` (local model only).
- Never imitate or clone the voice of the channel being studied, or any real person, without their permission.

## Sound
- `kits/common/mix_audio.py` makes whooshes on cuts and an optional drone bed by code, and sets loudness to the
  profile's measured LUFS. No music or effect files are shipped or downloaded.
- Licensed music the user owns can be mixed under the voice with ffmpeg; never take music from the references.
- The model cannot hear. Report the measured levels and say that tone and sync were not checked by ear.
