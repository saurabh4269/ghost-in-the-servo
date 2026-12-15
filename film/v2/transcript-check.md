# Ghost in the Servo: transcript check

Voice: **Andrew - Fifties Announcer** (ElevenLabs library voice `p0Gik0TBCfzjohLCb7Mr`), `eleven_v3`, stability 0.5, similarity 0.8, style 0, speaker boost on. Takes: `vo/open.txt` (c01–c05, seed 21) and `vo/body.txt` (c06–c23, seed 21; c18 from seed 3, the take with a real cough). Edits: c01–c04 tempo ×1.12 (pitch kept), long pauses capped, edges trimmed (`vo/assemble.py`).

Both checks use ElevenLabs speech-to-text (scribe_v1) and the word-match rule of `shared/video/voice/el.py` (audio tags and uh/um ignored, numbers normalised, flagged below 0.80).

## 1. Each clip on its own (dry voice)

| | id | match | script | heard |
|---|---|---|---|---|
| ok | c01 | 1.00 | [excited] Red corner: STOCK! Green corner: the driver! | Red corner, stock. Green corner, the driver. |
| ok | c02 | 1.00 | One tiny nudge… whoa, whoa, WHOA! | One tiny nudge. Whoa, whoa, whoa! |
| ok | c03 | 1.00 | [laughs] 116 degrees. By itself! | [laughs] 116 degrees, by itself. |
| ok | c04 | 1.00 | Green corner? Didn't budge. | Green corner, didn't budge. |
| ok | c05 | 1.00 | [excited] Ghost… in the servo! | Ghost in the servo. |
| ok | c06 | 1.00 | [clears throat] Rewind. Past midnight. You nudge your robot arm to free a wire… hit run. | [clears throat] Rewind. Past midnight, you nudge your robot arm to free a wire. Hit run. |
| ok | c07 | 1.00 | But the servo kept a secret: one whole extra turn. Real owners hit this. Two more traps like it, too. | But the Servo kept a secret, one whole extra turn. Real owners hit this. Two more traps like it too. |
| ok | c08 | 1.00 | [sighs] Every program driving the arm has to dodge every trap. And when it crashes? Its checks crash with it. | [sighing] Every program driving the arm has to dodge every trap, and when it crashes, its checks crash with it. |
| ok | c09 | 0.92 | House rule: never let the player be the referee. Green's got one: a Q-N-X driver that owns the bus. Your code can't even touch it. | House rule: never let the player be the referee. Green's got one, a QNX driver that owns the bus. Your code can't even touch it. |
| ok | c10 | 1.00 | The motors are off… and it moves anyway! | The motors are off, and it moves anyway. |
| ok | c11 | 0.92 | [laughs] Spooky. [hiccup] Oop, excuse me. Green corner: nope. | [chuckles] Spooky. [hiccups] Oh, excuse me. Green corner. Nope. |
| ok | c12 | 1.00 | Level three. Your code shoves into a block… [whispers] and freezes. | Level three. Your code shoves into a block and freezes. |
| ok | c13 | 1.00 | Twist: the ghost was never in the servo. It's your code. Frozen… and still pushing. | Twist, the ghost was never in the servo. It's your code, frozen and still pushing. |
| ok | c14 | 1.00 | The driver heard the heartbeat stop… and let go. | The driver heard the heartbeat stop and let go. |
| ok | c15 | 0.91 | Level four. Code's alive, and shoving. The driver backs it off… and says no. Sixty-three times. | Level 4. Code's alive and shoving. The driver backs it off and says no 63 times. |
| ok | c16 | 1.00 | [excited] Bonus round! Can your code kill the referee? | Bonus round. Can your code kill the referee? |
| ok | c17 | 1.00 | Not, uh… permitted. [laughs] Fine. We'll do it ourselves. | not, uh, permitted. [chuckles] Fine, we'll do it ourselves. |
| ok | c18 | 1.00 | Signal nine. [coughs] Pardon me. And… it's back. Six motors, still holding. Arm moved: zero. | Signal nine. [coughs] Pardon me. And it's back. Six motors still holding. Arm moved, zero. |
| ok | c19 | 1.00 | Twelve rounds each. Driver: twelve safe. Stock: zero. Game over, pal. | Twelve rounds each. Driver, 12 safe. Stock, zero. Game over, pal. |
| ok | c20 | 1.00 | Oh, and normal moves? Three for three. | Oh, and normal moves, three for three. |
| ok | c21 | 1.00 | So go on. Nudge the joint. Hit run. Go get a coffee. | So go on, nudge the joint, hit run, go get a coffee. |
| ok | c22 | 1.00 | Your code can crash. The arm stays put. | Your code can crash. The arm stays put. |
| ok | c23 | 1.00 | [excited] Ghost in the Servo. | Ghost in the servo. |

0 flagged of 23.

## 2. Each line inside the final film (music and SFX on), from `ghost-in-the-servo.mp4`

| | id | at (s) | match | script | heard in the final mix |
|---|---|---|---|---|---|
| ok | c01 | 0.05 | 1.00 | [excited] Red corner: STOCK! Green corner: the driver! | Red corner, stock. Green corner, the driver. |
| ok | c02 | 3.15 | 1.00 | One tiny nudge… whoa, whoa, WHOA! | One tiny nudge. Whoa, whoa, whoa. |
| ok | c03 | 5.55 | 1.00 | [laughs] 116 degrees. By itself! | [laughs] 116 degrees by itself. |
| ok | c04 | 8.50 | 1.00 | Green corner? Didn't budge. | Green Corner didn't budge. |
| ok | c05 | 9.95 | 1.00 | [excited] Ghost… in the servo! | Ghost in the Servo. |
| ok | c06 | 11.80 | 1.00 | [clears throat] Rewind. Past midnight. You nudge your robot arm to free a wire… hit run. | [clears throat] Rewind. Past midnight, you nudge your robot arm to free a wire. Hit run. |
| ok | c07 | 17.70 | 1.00 | But the servo kept a secret: one whole extra turn. Real owners hit this. Two more traps like it, too. | But the servo kept a secret, one whole extra turn. Real owners hit this. Two more traps like it too. |
| ok | c08 | 24.30 | 1.00 | [sighs] Every program driving the arm has to dodge every trap. And when it crashes? Its checks crash with it. | [sighs] Every program driving the arm has to dodge every trap, and when it crashes, its checks crash with it. |
| ok | c09 | 30.90 | 0.92 | House rule: never let the player be the referee. Green's got one: a Q-N-X driver that owns the bus. Your code can't even touch it. | House rule: never let the player be the referee. Green's got one, a QNX driver that owns the bus. Your code can't even touch it. |
| ok | c10 | 38.70 | 1.00 | The motors are off… and it moves anyway! | The motors are off, and it moves anyway. |
| ok | c11 | 42.75 | 0.92 | [laughs] Spooky. [hiccup] Oop, excuse me. Green corner: nope. | [laughs] Spooky. [hiccups] Oh, excuse me. Green corner. Nope. |
| ok | c12 | 46.60 | 1.00 | Level three. Your code shoves into a block… [whispers] and freezes. | Level three. Your code shoves into a block and freezes. |
| ok | c13 | 50.80 | 1.00 | Twist: the ghost was never in the servo. It's your code. Frozen… and still pushing. | Twist. The ghost was never in the servo. It's your code, frozen and still pushing. |
| ok | c14 | 57.00 | 1.00 | The driver heard the heartbeat stop… and let go. | The driver heard the heartbeat stop and let go. |
| ok | c15 | 61.20 | 0.91 | Level four. Code's alive, and shoving. The driver backs it off… and says no. Sixty-three times. | Level four. Code's alive and shoving. The driver backs it off and says no 63 times. |
| ok | c16 | 71.80 | 1.00 | [excited] Bonus round! Can your code kill the referee? | Bonus round. Can your code kill the referee? |
| ok | c17 | 75.00 | 1.00 | Not, uh… permitted. [laughs] Fine. We'll do it ourselves. | Not, uh, permitted. [chuckles] Fine, we'll do it ourselves. |
| ok | c18 | 78.80 | 1.00 | Signal nine. [coughs] Pardon me. And… it's back. Six motors, still holding. Arm moved: zero. | Signal nine. [coughing] Pardon me. And it's back. Six motors still holding. Arm moved, zero. |
| ok | c19 | 87.20 | 0.82 | Twelve rounds each. Driver: twelve safe. Stock: zero. Game over, pal. | Twelve rounds each. Driver, 12 saves. Doc, zero. Game over, pal. |
| ok | c20 | 92.60 | 1.00 | Oh, and normal moves? Three for three. | Oh, and normal moves, three for three. |
| ok | c21 | 96.60 | 1.00 | So go on. Nudge the joint. Hit run. Go get a coffee. | So go on, nudge the joint, hit run, go get a coffee. |
| ok | c22 | 100.10 | 1.00 | Your code can crash. The arm stays put. | Your code can crash, the arm stays put. |
| ok | c23 | 103.00 | 1.00 | [excited] Ghost in the Servo. | Ghost in the Servo. |

0 below 0.8 of 23.

Human textures that came through (STT tags in brackets): clears throat (c06), laughs/chuckles (c03, c11, c17), sighs (c08), hiccup (c11), cough (c18), the "uh" (c17) and the whisper on "and freezes" (c12).

Earlier fixes, from the first takes: "kit arm" was heard as "kid arm" (now "robot arm"); "a hundred sixteen" is written "116" so STT and script agree; in the first mix "Spooky" was masked by the LIFE LOST sound and "Stock" by the jingle, so SFX are ducked under speech and the jingle moved after the line.
