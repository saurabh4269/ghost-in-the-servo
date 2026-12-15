# Ghost in the Servo: the film's look

The film is the arcade cabinet. Every overlay the film adds (title stinger, log strip, bonus-round console, end card)
is built from `ui/v2/arcade.css`, `ui/v2/assets/` and `ui/v2/assets/pixelicons.js`, so a frame of the film and a
frame of the UI are indistinguishable in style. No other fonts, colours or icon sets.

## Tokens to import (copy verbatim; `ui/v2/arcade.css:1-18`)

```css
@font-face { font-family: "Press Start 2P"; src: url(assets/fonts/press-start-2p-latin.woff2) format("woff2"); font-display: block; }
@font-face { font-family: "VT323"; src: url(assets/fonts/vt323-latin.woff2) format("woff2"); font-display: block; }
:root {
  --bg: #0a061c;      /* screen glass */
  --arena: #110a2b;   /* arena / console panel */
  --ink: #fff4dc;     /* body text */
  --dim: #7d6fae;     /* footer, labels, omitted-context text */
  --line: #3a2a6e;    /* neutral stepped borders, dark hearts */
  --yellow: #ffd23f;  /* counters, LEVEL, PRESS START */
  --pink: #ff4fb8;    /* chrome only: VS, game title, grid floor */
  --cyan: #45e6ff;    /* chrome only: sub-titles, table heads, "==" headers */
  --red: #ff4040;     /* lost / unsafe / refused */
  --green: #4dff88;   /* safe / blocked / adopted / PASS */
  --px: "Press Start 2P", monospace;
  --vt: "VT323", monospace;
  --step: steps(4, end);
}
```

Font files (OFL 1.1, `ui/v2/assets/fonts/SOURCE.txt`): `ui/v2/assets/fonts/press-start-2p-latin.woff2`,
`ui/v2/assets/fonts/vt323-latin.woff2`. Icons (MIT): `ui/v2/assets/pixelicons/{heart,shield,trophy,zap,lock,alert,
check,close,play}.svg`, or the packed `window.PX` map in `ui/v2/assets/pixelicons.js` (includes `heart-fill`).
Render text with `-webkit-font-smoothing: none` and icons with `shape-rendering: crispEdges` (`arcade.css:21,34`).

Colour rules from `ui/v2/DESIGN.md`, kept in the film: red = lost, green = safe, yellow = counts, pink and cyan for
chrome only. A film overlay never uses green for something that isn't safe, or red for something that isn't a loss
or refusal.

## The screen every overlay lives on

- Build each Remotion composition on the UI's DOM shell: `.stage` 1920×1080 → `.crt` (radial gradient,
  `arcade.css:23-24`) → content → `.scanlines` (z 20, `arcade.css:25-26`) → `.glass` (z 21, bezel + vignette,
  `arcade.css:27-30`).
- Captured UI footage already has scanlines and glass baked in. Film overlays drawn on top of footage must carry
  their own scanline texture (the `.scanlines` gradient, `repeating-linear-gradient(0deg, rgba(0,0,0,0.28) 0 2px,
  transparent 2px 4px)`, multiplied over the overlay box only) and stay inside the glass's safe area (≥ 96 px from
  the left/right edges, ≥ 64 px from the top, matching `.hud`), so they look like they're on the same tube.
- Film-built screens (bonus-round console, end card) render the full shell, including `.scanlines` and `.glass`.

## Components the film reuses

| Film element | Built from | Notes |
|---|---|---|
| **Title stinger** "GHOST IN THE SERVO" (S04) | `.hs-title` (`arcade.css:108-109`) + the per-letter colour cycle yellow → pink → cyan → green (`arcade.js:117-118`) | 72 px Press Start 2P, `letter-spacing: 4px`, each letter `text-shadow: 0 0 18px currentColor`. Letters step in left to right, 1 frame apart, with the `--step` easing. Behind it the held frame dims to 40 %. |
| **Level calls** (LEVEL N / name / sub) | the UI itself (`.lv`, `.lv-name`, `.lv-sub`, `arcade.css:58-62`) | The film adds no level cards; it plays the real levels. |
| **Log strip** (S06, S08, S09, S10, S11, S13) | `.stamp` box (`arcade.css:90-95`) + `.foot` type (`arcade.css:136`) | Band at y 304–356 (between `.lv-sub` and the arenas). Background `--bg`; 5 px stepped border from 4 box-shadows (`0 -5px 0 0 C, 0 5px 0 0 C, -5px 0 0 0 C, 5px 0 0 0 C`), C = `--line` for neutral lines, `--red` for REFUSED / not permitted / signal 9, `--green` for HOLD / cleared / adopted / PASS. Text VT323 26 px, `--ink`, `letter-spacing: 1px`; a Press Start 2P 12 px tag on the left in `--cyan`: `QNX GUEST LOG`. Lines over 128 characters use the two-line variant (band grows to y 304–392 and overlaps the arenas' top border at 92 % opacity). Enters with the stamp's `scale(0.6) → 1` in `steps(3, end)` over 0.25 s; leaves with a 2-frame opacity cut. One line at a time; never a paragraph. |
| **Data strip** (S06 "SERVO SAYS 2120 · SERVO THINKS 6216", S13 normal moves) | same band, Press Start 2P 18 px | Numbers in `--yellow`, words in `--ink`, separators `·` in `--dim`. |
| **Bonus-round console** (S12) | `.arena` panel (`arcade.css:67-70`) widened to the `.arenas` box (x 96–1824, y 368–838), `.floor` grid at 30 % opacity (`arcade.css:74-77`), `.counter` / `.c-num` / `.c-lab` top-right (`arcade.css:85-88`) | Lines in VT323 30 px, line height 38 px, max 11 visible (older lines scroll up in 38 px steps). Colours: `==` headers `--cyan`; refusal / kill lines `--red`; "adopted" and "PASS" `--green` (rest of those lines `--ink`). A 14×26 px `--ink` block cursor blinks with `@keyframes blink` (`arcade.css:97`). Border goes `--line` → `--red` on the signal-9 line → `--green` on the first adopted line (same box-shadow sets as `.arena-wrap.bad/.good`, `arcade.css:69-70`). Counter shows `0` / `MOVED` in `--yellow` when the PASS line lands. Title block above uses `.lv` "BONUS ROUND", `.lv-name` "KILL THE REFEREE", `.lv-sub` "SIGNAL 9 WHILE THE ARM HOLDS". HUD (`.hud`) shows the pips all done and the trophy pip; footer keeps `QNX 8.0 · QEMU · SIMULATED SERVO BUS`, left slot `QNX GUEST CONSOLE`, right slot `REPLAYED FROM LOG`. A `zap` pixel icon (44 px, `--red`) sits left of "KILL THE REFEREE". |
| **End card** (S14) | full shell + `.hs-title`, `.lv-sub`, `.ready`, `.foot` | Line 1: GHOST IN THE SERVO in the title-stinger style, y ≈ 330. Line 2: `.lv-sub` (VT323 40 px `--cyan`) "/DEV/STS3215 · A QNX 8.0 DRIVER FOR THE SO-101 ARM". Line 3: Press Start 2P 24 px `--green` "YOUR CODE CAN CRASH. THE ARM STAYS PUT." Line 4: `.ready` box (Press Start 2P 28 px `--yellow`, blinking `1s steps(1,end)`) "PRESS START". Line 5: VT323 28 px `--dim` `github.com/saurabh4269/ghost-in-the-servo`. HUD as on HIGH SCORES: STOCK hearts dark (`--line`), /DEV/STS3215 hearts lit (`--red`), trophy pip lit. Footer as in the UI. Two pixel arm sprites from `ui/v2/frames/` flank the title: left `px-hidden_turn-ghost.png` at 20 % (the ghost), right the driver's last Level 1 frame at full colour. |

## Transitions (three, nothing else)

1. **Hard cut on the beat.** Default between shots; arcades don't dissolve.
2. **Channel flip** (S04 in/out, S11 → S12, S13 → S14 end card): the frame squashes vertically to 4 % height in
   4 steps (`--step`, 4 frames), a 2-frame `--ink` horizontal line, then the next frame expands in 4 steps. Scanlines
   stay on throughout.
3. **CRT power-off / power-on** (S12 only, on the signal-9 line): the whole stage collapses to a 2 px `--ink` line
   (6 frames), then to a dot (3 frames), then 1.0 s black; power-on reverses it in 9 frames with a 1-frame
   over-bright flash. It is the film's only "dramatic" transition, saved for the driver being killed.

Push-ins and drifts (S05, S07, S08) stay ≤ 1.04× and never crop an arena, the HUD or the footer.

## Type sizes at a glance

| Use | Font | Size | Colour |
|---|---|---|---|
| Title / end-card name | Press Start 2P | 72 px | rainbow cycle |
| Console / log strip text | VT323 | 26–30 px | `--ink` + rule colours |
| Data strip | Press Start 2P | 18 px | `--yellow` numbers / `--ink` words |
| Small tags | Press Start 2P | 12–14 px | `--cyan` |
| Footer / repo URL | VT323 | 28 px | `--dim` |

## Subtitles

No burned-in subtitles: the screen already carries the log strip and the UI's own words, and a third text layer
would bury the arms. Ship an `.srt` with the upload, generated from the final VO transcript.
