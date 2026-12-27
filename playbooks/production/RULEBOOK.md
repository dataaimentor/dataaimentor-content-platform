# Production rule book

- Text must fit: shorten with an ellipsis, never fail a reel for a long title and never print text outside the safe area.
- One focal element per scene; nothing holds still longer than 6 seconds.
- Voice: Kokoro for now (owner, 27 Dec: "Kokoro for now"), until his cloned voice by IndicF5 runs on a GPU; repo variable VOICE_CLONE=on brings IndicF5 back. A reel with no voice is never posted.
- Free and open tools only (Pillow, ffmpeg, Kokoro, IndicF5, Chatterbox, OpenVoice); no paid APIs.
- Contrast at least 4.5 between text and background.
- No copyrighted art, logos or music; our own logo only.

## Added 25 Dec 2026 (reference creator analysis)

- Change the visual every 3 to 6 seconds; one accent colour per frame; headline under 8 words.
- Elements animate in under a second with ease-out; frame 0 is never blank.

- Never robotic: a clone engine whose voice comes out flat (pitch spread under 1 semitone) is skipped for the next engine.
- Sound effects only from `renderers/sfx_library.py`: our own synthesised sounds or CC0 files listed in assets/sfx. Never ripped film, TV, song or meme audio; never a famous voice line.
- At most one reaction sound per reel, at the punchline or reveal; cues stay at least 16 dB under the voice.
