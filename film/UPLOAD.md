# Upload checklist: /dev/sts3215 demo film (Cut B)

Work top to bottom. Each box is one action. Text blocks are ready to paste as they are; only the `<…>` placeholders change.
Devpost form text is in `../SUBMISSION-FORM.md`. What is real, simulated or changed in the film: `AUDIT.md`.

## 1. Before uploading
- [ ] File: `film/sts3215-cutb.mp4` (committed; 1:52, 1920x1080, H.264 + AAC). Rebuild only if a source changed:
      `film/build.sh && .venv/bin/python film/make_film.py`, then copy `out/film/sts3215-cutb.mp4` to `film/`.
- [ ] Watch it once with sound. The header of every arm shot reads "simulated STS3215 bus · QNX 8.0 in QEMU". The
      name card reads "QNX 8.0 · QEMU x86_64 + simulated STS3215 bus".
- [ ] No timing or latency numbers on screen (QNX licence §4.6(i)): time axes have no tick labels.
- [ ] Length under 3:00.

## 2. YouTube
- [ ] Upload `film/sts3215-cutb.mp4`.
- [ ] Visibility: **Public** (the rules need a public video; Unlisted is not enough).
- [ ] Audience: "No, it's not made for kids".
- [ ] Altered or synthetic content: **Yes** (AI voice). The film shows a simulated arm, and the description says so.
- [ ] Title (paste):

```
/dev/sts3215: a QNX driver that refuses unsafe servo states (QNX 8.0 in QEMU, simulated servo bus)
```

- [ ] Description (paste, then fill in the repo URL):

```
/dev/sts3215 is a QNX 8.0 resource manager and the only process allowed to talk to an SO-101 arm's Feetech STS3215
servo bus. It refuses three unsafe states that LeRobot users have reported:
- a hidden turn count after a hand move (lerobot #5324)
- a goal write that silently re-enables torque (lerobot #3585)
- a joint left pushing into an obstacle, whether the policy has stopped or keeps pushing (lerobot #5372)

The protections live in the driver, so a hung, frozen or killed client can't take them down.

How this film was made: everything shown runs in QNX 8.0 x86_64 under QEMU against an STS3215 bus simulator. No real
arm appears; the narrator describes the #5324 situation, not a filmed night. The simulator is checked against the
numbers in the issues themselves. Each split screen shows the same seeded fault twice: once with a client that
replays LeRobot's calls on the raw bus, once through /dev/sts3215. The drawn arm and every number come from the
simulator's ground-truth traces and the run logs in the repo (results/). The #5324 and #3585 clips play at half
speed. The console shots replay the committed guest logs line by line. The voice is AI text-to-speech; there is no
music.

Credits: the #5324 author, the #3585 reporters, and bluvtx09 (the #5372 measurements and the stall back-off idea).
Code (Apache-2.0): <repo URL>
```

- [ ] Chapters are optional; if used, take the segment start times from the `make_film.py` output.
- [ ] Copy the video URL.

## 3. Devpost
- [ ] Paste the video URL into the video field.
- [ ] Paste the repo URL. Check that the repo page shows the Apache-2.0 licence.
- [ ] Fill in the form fields from `SUBMISSION-FORM.md`, including the "What is real and what is simulated" section.
- [ ] Category: Low-level Software.
- [ ] Replace `<repo URL>` and `<YouTube URL>` in `SUBMISSION-FORM.md`, and `<repo URL>` in the YouTube description.

## 4. Do not
- Do not add music unless its licence allows it, and credit it in the description and in `AUDIT.md`.
- Do not trim off the disclosures, the name card, or the "simulated STS3215 bus" headers.
- Do not upload anything from `qnx-context.zip`, and nothing from `~/.config`.
