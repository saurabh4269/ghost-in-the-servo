# Ghost in the Servo: the voice

## The character: THE CABINET

The announcer who has lived inside this arcade cabinet since the late 80s. He has called ten thousand fights between
players and machines, and he loves a spectacular wipeout almost as much as a clean block. He talks like a boxing-ring
announcer who moonlights as the attract-mode voice: big calls ("Red corner… STOCK!"), quick asides out of the side
of his mouth ("Spooky."), and when something is actually serious, he leans in and whispers. He is never sarcastic
about the viewer; he's on your side, he's just seen it all before. He doesn't explain code; he calls what happens.

How he differs from the rest of the set:
- vs the **game-show host** (Nobody Has To Die): no contestants, no questions, no prizes, no "come on down". He calls
  fights, corners, rounds, knockouts.
- vs the **deadpan inspector** (Permission Slip): he is loud and warm, not dry.
- vs the **night-drive narrator** (Eyes Only): same gravel range, but he runs hot and fast; the narrator is slow and
  low. Keep their pitch apart (pick the announcer with more grit and upper energy).
- vs the **warm dad** (Hold My Paw): no tenderness except the last line.

## Voice requirements

| | Requirement |
|---|---|
| Gender / age | Male, sounds 40s–50s |
| Accent | General American, a little East Coast boardwalk is welcome; no British or "movie trailer" baritone |
| Texture | Gravel and grit in the chest voice, clean enough that "QNX", "torque" and "sixty-three" stay intelligible |
| Range | Must do three gears in one take: ring call (projected, stretched vowels "STOOOCK"), conversational aside, true whisper |
| Energy | 7/10 baseline, 10/10 on the cold open and bonus round, 3/10 for the freeze and the twist |
| Pace | Fast and clipped on calls (3+ words/s for short bursts), slow with real pauses on S10a–S10c and S14 |
| Laugh | A short, delighted chuckle, not a cackle; must sound like the same man |
| Avoid | Trademarked catchphrases (no "Let's get ready to…"), cartoon voices, any robotic or vocoded effect, reverb baked into the voice (reverb is added in the mix, only on S04) |

### eleven_v3 settings (starting point)

- Model: `eleven_v3`. Stability: **Natural** (≈0.5) for S05–S08, S10b, S10c, S14; **Creative** (≈0.3) for the hype
  shots S01–S04, S09, S11, S12, S13, taking 3–4 generations each and keeping the best by ear.
- Style exaggeration (if the voice exposes it): 0.4–0.6. Speaker boost on. Speed 1.0 (adjust in the edit, not in TTS).
- Text normalisation: write "QNX" as "Q-N-X" in the TTS text; "Sixty-three" spelled out (already is).
- One clip per shot (S03, S09, S12, S13, S14 as single clips cut at the "…" pauses) so the delivery carries through.
- Check every take by transcribing it back; fix by rewording, not by forcing tags.

### Three example lines (with tags, as they'll be sent)

1. `[clears throat] Red corner… STOCK! Green corner… the driver!`
2. `Level three. Code shoves into a block… [whispers] …and freezes.`
3. `[excited] Bonus round! … Can your code kill the referee? … Not, uh… permitted. … [laughs] Fine. We'll do it ourselves.`

## Candidates

`shared/video/voice/samples/` does not exist yet (checked when this file was written: `shared/video/voice/` is
empty), so no specific ElevenLabs voices are proposed here. When the samples exist, audition 2–3 voices against
example lines 1 and 2 above (one tests the ring call, the other the whisper), and reject any voice that can't do
both in a single take. Search terms for the ElevenLabs voice library: "announcer", "boxing", "gravelly", "arcade",
"sports caller", "radio DJ 80s".
