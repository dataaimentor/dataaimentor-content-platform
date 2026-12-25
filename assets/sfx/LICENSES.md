# SFX licenses

All sounds in this directory are CC0 1.0 (Creative Commons public domain
dedication, https://creativecommons.org/publicdomain/zero/1.0/): free to use,
including commercially, with no attribution required. Attribution is recorded
here anyway for provenance.

Each file was downloaded as the Freesound high-quality preview MP3, trimmed
(<= 1.5 s; riser <= 2.5 s), converted to MP3 44.1 kHz mono, given a 40 ms
fade-out, and peak-normalized to approx. -6 dB with FFmpeg. The CC0 license
was verified on each sound's Freesound page on the access date. `whoosh` was
discovered via the Openverse API (`license=cc0`); the rest via Freesound's
CC0-filtered search (Openverse anonymous search was rate-limited).

Accessed: 2026-12-18.

| File | Original title | Creator | Source | Preview downloaded | License |
| --- | --- | --- | --- | --- | --- |
| `whoosh.mp3` (0.60 s) | Whoosh #1 | Kinoton | https://freesound.org/people/Kinoton/sounds/427823/ | https://cdn.freesound.org/previews/427/427823_2247456-hq.mp3 | CC0 1.0 |
| `ding.mp3` (1.20 s) | Ding.wav | LanooskiProductions | https://freesound.org/people/LanooskiProductions/sounds/394795/ | https://cdn.freesound.org/previews/394/394795_6887623-hq.mp3 | CC0 1.0 |
| `pop.mp3` (0.40 s) | UI Pop-up Open | Qvantor | https://freesound.org/people/Qvantor/sounds/878253/ | https://cdn.freesound.org/previews/878/878253_19512113-hq.mp3 | CC0 1.0 |
| `click.mp3` (0.14 s) | Videogame Menu BUTTON CLICK | Christopherderp | https://freesound.org/people/Christopherderp/sounds/342200/ | https://cdn.freesound.org/previews/342/342200_3908740-hq.mp3 | CC0 1.0 |
| `riser.mp3` (2.45 s) | Riser sound effect short.wav | syntheffects | https://freesound.org/people/syntheffects/sounds/685256/ | https://cdn.freesound.org/previews/685/685256_12265588-hq.mp3 | CC0 1.0 |

No music bed is bundled. `audio_mixer.build_mix_command` / `mix_audio` accept
an optional `bed_path` (looped, default -24 dB) if a suitable CC0 loop is
added later; record its provenance in this file when doing so.

Note: the MP3 binaries are not committed (text-only push path); at render
time `audio_mixer.ensure_sfx` synthesises equivalent cues procedurally with
FFmpeg lavfi when the files are absent. Dropping the CC0 MP3s above into this
directory overrides the synthesised versions automatically.

## Self-made reaction sounds (25 Dec 2026)

`src/content_platform/renderers/sfx_library.py` synthesises these at render
time with numpy, so no recording of anyone else is used: faaah, bruh, boom,
sad_trombone, buzzer, correct, record_scratch, dun_dun, crickets, tada. They
are sound-alikes made from sine waves, noise and simple vowel filters, and are
ours to use.

To add a downloaded sound, put the file here and list it in `library.json` as
`{"name": {"file": "x.mp3", "licence": "CC0", "source": "<page>", "tags": ["reaction"]}}`.
Entries whose licence isn't CC0, royalty-free or self-made are ignored.
