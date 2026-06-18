# Audio

The preferred workflow uses three distinct voices configured in `config/dialogue.json`:
Narrator, Yusuf, and off-screen Mama. Generate or record the individual files under
`audio/dialogue/`, then run:

```bash
sunnah-video voices --validate
sunnah-video voices --mix
```

This creates `audio/dialogue_mix.wav`, which final assembly selects automatically.

As a fallback, place a finished three-minute narration here as one of:

- `narration.m4a`
- `narration.wav`
- `narration.mp3`

An optional `ambience.m4a`, `ambience.wav`, or `ambience.mp3` can also be added. Generated
audio files are ignored by Git to avoid publishing private recordings accidentally.
