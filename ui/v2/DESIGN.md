# v2 design: RETRO ARCADE

**The idea.** Each documented servo fault is a **level** of an 80s arcade game, and two players face off.
STOCK is today's setup, where the program talks to the servos directly. /DEV/STS3215 is the driver that owns the
bus. When the arm does something unsafe, the player **loses a life**. When the driver stops it, the hit is
**BLOCKED**. The finale is a **HIGH SCORES** table: /DEV/STS3215 12/12 SAFE, STOCK 0/12, GAME OVER. A stranger
knows lives, hearts and high scores before reading a word, so the 3-second test comes from the genre itself.

**Real arm, pixel style.** The arm is not drawn by hand. Each sprite is a MuJoCo render of the real SO-101
model, posed from the simulator's recorded joint trace and seen side-on. The render is downsampled to 2-px
pixels, and each link gets its own two-tone ramp (warm tan and cool ivory, alternating base to jaw) with a dark
seam where parts meet and a 1-px outline, so the links read apart. The overloaded servo turns arcade red,
so you see the strain. A grey ghost sprite stays where the arm started, so 116° of uncommanded motion is obvious.

**Screen.** A CRT: deep purple-black glass, scanlines, a vignette and a rounded bezel. Each arena has a
synthwave grid floor and stepped pixel borders. The borders turn red (lost) or green (blocked) at the verdict.
While the stock arm runs away, its arena shakes.

**Type and words.** Press Start 2P is used for everything you read. VT323 is used only for the tiny lines: the
setup, the issue number and the disclosure. Each screen has one level name ("HIDDEN TURN"), a setup of three words
or so ("A TINY NUDGE"), one verdict per side of six words or fewer ("ARM MOVED ON ITS OWN" / "ARM HELD STILL"),
and the counts. There are no ticks, register names or graphs. The issue number ("LEROBOT #5324") and
"QNX 8.0 · QEMU · SIMULATED SERVO BUS" sit in the footer.

**Colour.** Red means lost and green means safe. Yellow is for the score counters, and pink and cyan are for
chrome only. Hearts are the unit: 3 per player per level, one for each real trial.

**Why it fits.** The project's claim is a count: unsafe 3/3 without the driver, 0/3 with it, for each of four
faults. An arcade game is a machine for showing counts, so the data maps onto it with nothing invented. Every
number on screen comes from the run's own files, and no QNX timing figure appears anywhere.
