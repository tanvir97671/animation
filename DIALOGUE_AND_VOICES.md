# Dialogue and voices

The production uses three genuinely different voice identities without cloning a real child,
celebrity, or private person.

| Role | Story function | Kokoro voice | Direction |
| --- | --- | --- | --- |
| Narrator | Connects actions and explains sources carefully | `af_heart` | Warm, calm American adult |
| Yusuf | Asks and answers in child-friendly language | `am_puck` | Bright and youthful, not babyish |
| Mama | Off-screen teacher who prompts rather than lectures | `af_bella` | Patient, distinct American adult |

Mama remains off-screen. This lets the story use natural dialogue without requiring a second
Gemini character in all sequential images.

## Option A: generate distinct synthetic voices

On Lightning after running the TTS bootstrap:

```bash
source scripts/env.sh
sunnah-video voices --plan
sunnah-video voices --generate --device cpu
sunnah-video voices --validate
sunnah-video voices --mix
```

The generator uses the Apache-licensed Kokoro model weights and unique voices from
`config/dialogue.json`. It uses CPU by default because the model is small; save the L4 for
video. Listen to every Islamic phrase and replace any poor line with a manually recorded WAV.

Regenerate one cast member after changing text, speed, or voice:

```bash
sunnah-video voices --generate --speaker yusuf --device cpu --force
sunnah-video voices --validate
sunnah-video voices --mix
```

## Option B: record the cast

Run `sunnah-video voices --plan` and record the exact file names it prints. WAV, M4A, and MP3
are accepted. Each take must be shorter than its displayed cue window. An adult may perform a
youthful character voice, but do not clone a real child's voice. Keep all private recordings
under `audio/dialogue/`; Git ignores them.

## Review gates

- Confirm Bismillah, Alhamdulillah, Sunnah, and Assalamu alaikum with a qualified reviewer.
- Keep Yusuf sincere and capable; avoid a caricatured baby voice.
- Mama asks guiding questions instead of shaming mistakes.
- The narrator does not present the sitting/standing issue as invalidating the drink.
- Do not animate lip-sync. Dialogue plays over restrained expressions and approved stills.
- Upload `subtitles/subtitles.srt` separately so religious wording remains correctable.
