#!/usr/bin/env python3
"""Assemble Cut B (QEMU + simulated STS3215 bus, no hardware) from film/build.sh's clips, console clips replayed from
the committed guest logs, and narration (gpt-4o-mini-tts via the Azure Foundry key in ~/.config/azure-burst/
foundry.env; cached per line in film/vo/, committed, so a re-render makes no API call). Light, runs locally.

  film/build.sh && .venv/bin/python film/make_film.py      -> out/film/sts3215-cutb.mp4 (+ -voice.m4a)
"""
import hashlib, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "out", "film")
PY = os.path.join(ROOT, ".venv", "bin", "python")
VOICE, INSTR = "onyx", ("Calm, low and unhurried. An engineer talking quietly to a friend at a workbench late at "
                        "night, with a little tension underneath. Not a salesman, no hype.")

VO = {
    "v1": "Midnight. I've just pushed a joint through by hand, to free a cable. Now I press run.",
    "v2": "The servo kept a turn it never mentioned. Asked to move four ticks, it goes the long way round.",
    "v3": "Every program that talks to these servos has to know every trap. And when the program dies, its checks "
          "die with it.",
    "v4": "The safety check can't live inside the program that crashes. So it lives in the one place every command "
          "has to pass: a QNX driver that owns the servo bus. Nothing else can even open it.",
    "v5": "Before the motors are switched on, it reads both views of every joint, and clears the hidden turn itself.",
    "v6": "Torque off. A goal goes out, and the servo quietly switches itself back on. Here, that goal never reaches "
          "the bus.",
    "v7": "Now the hard one. The policy pushes the shoulder into a block.",
    "v9": "Then it freezes. Nobody is listening any more. On the left, the servo keeps pushing. On the right, the "
          "driver noticed the silence, and let go.",
    "v10": "And if the policy is still running, still pushing? The driver backs the joint off two degrees, and "
           "stops taking its orders.",
    "v12": "Now the arm's safety doesn't depend on my code staying alive.",
}

CONSOLE = {  # name: (log, start, stop, extra args)
    "cons-status": ("results/qemu-guarded.log", "== /dev/sts3215 guarded run", "== scenarios", []),
    "cons-5324": ("results/qemu-guarded.log", "TRIAL guarded hidden_turn seed 1", "TRIAL guarded hidden_turn seed 2",
                  ["--hold", "2"]),
    "cons-3585": ("results/qemu-guarded.log", "TRIAL guarded goal_torque_off seed 1", "servo limits now",
                  ["--hold", "3"]),
    "cons-5372": ("results/qemu-guarded.log", "TRIAL guarded stall seed 1", "TRIAL guarded stall seed 2",
                  ["--hold", "2.5"]),
    "cons-push": ("results/qemu-push-guarded.log", "TRIAL guarded stall_push seed 1",
                  "TRIAL guarded stall_push seed 2", ["--hold", "3"]),
}

# (source, kind, min length s, freeze at start s, [(vo, at s)])  kind: clip | still
SEGMENTS = [
    ("stills/open.png", "still", 6.0, 0, [("v1", 0.8)]),
    ("clips/hidden_turn.mp4", "clip", 6.5, 0, [("v2", 0.6)]),
    ("stills/hidden_turn-end.png", "still", 3.0, 0, [("v3", 0.2)]),
    ("clips/cons-status.mp4", "clip", 8.0, 0, [("v4", 0.4)]),
    ("clips/cons-5324.mp4", "clip", 5.0, 0, [("v5", 0.4)]),
    ("clips/goal_torque_off.mp4", "clip", 6.5, 0, [("v6", 0.4)]),
    ("clips/cons-3585.mp4", "clip", 4.0, 0, []),
    ("clips/stall.mp4", "clip", 12.0, 3.2, [("v7", 0.3), ("v9", 8.0)]),
    ("clips/cons-5372.mp4", "clip", 4.0, 0, []),
    ("clips/stall_push.mp4", "clip", 10.0, 0, [("v10", 0.6)]),
    ("clips/cons-push.mp4", "clip", 4.0, 0, []),
    ("stills/scoreboard.png", "still", 5.0, 0, []),
    ("stills/name.png", "still", 4.5, 0, [("v12", 0.3)]),
]


def run(cmd, **kw):
    subprocess.run(cmd, check=True, cwd=ROOT, **kw)


def dur(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                          "csv=p=0", path], text=True).strip())


def tts():
    """Narration per line, cached in film/vo/ (committed, so a re-render needs no API call). The Foundry key is read
    only when a line's text, voice or instructions changed and its file is missing."""
    vodir = os.path.join(HERE, "vo")
    os.makedirs(vodir, exist_ok=True)
    paths, env = {}, None
    for k, text in VO.items():
        h = hashlib.sha1(f"{VOICE}|{INSTR}|{text}".encode()).hexdigest()[:10]
        p = os.path.join(vodir, f"{k}-{h}.mp3")
        if not os.path.exists(p):
            if env is None:
                env = {}
                for ln in open(os.path.expanduser("~/.config/azure-burst/foundry.env")):
                    ln = ln.strip().removeprefix("export ")
                    if "=" in ln and not ln.startswith("#"):
                        kk, v = ln.split("=", 1)
                        env[kk] = v.strip().strip('"').strip("'")
            body = json.dumps({"model": "gpt-4o-mini-tts", "voice": VOICE, "input": text, "instructions": INSTR})
            subprocess.run(["curl", "-sf", env["AZURE_FOUNDRY_OPENAI_V1"] + "audio/speech", "-H",
                            "api-key: " + env["AZURE_FOUNDRY_KEY"], "-H", "content-type: application/json",
                            "-d", body, "-o", p], check=True)
        paths[k] = p
    return paths


def stills():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i", f"{OUT}/clips/hidden_turn.mp4", "-frames:v", "1",
         f"{OUT}/stills/hidden_turn-end.png"])
    run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i", f"{OUT}/clips/stall.mp4", "-frames:v", "1",
         f"{OUT}/stills/stall-end.png"])
    img = plt.imread(f"{OUT}/stills/stall-end.png")
    fig = plt.figure(figsize=(16, 9), dpi=120)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(img, alpha=0.25)
    ax.axis("off")
    fig.text(0.5, 0.56, "/dev/sts3215", color="#3dff7a", fontsize=64, family="monospace", weight="bold",
             ha="center")
    fig.text(0.5, 0.45, "QNX 8.0  ·  QEMU x86_64 + simulated STS3215 bus", color="#3dff7a", fontsize=22,
             family="monospace", ha="center")
    fig.text(0.5, 0.39, "lerobot #5324 · #3585 · #5372", color="#1d6b38", fontsize=18, family="monospace",
             ha="center")
    fig.savefig(f"{OUT}/stills/name.png", facecolor="#050805")
    plt.close(fig)


def consoles():
    for name, (log, start, stop, extra) in CONSOLE.items():
        run([PY, "demo/console_clip.py", log, "--start", start, "--stop", stop, "--out",
             f"{OUT}/clips/{name}.mp4", *extra], stdout=subprocess.DEVNULL)


def segment(i, seg, vo):
    src, kind, need, freeze, lines = seg
    end = max([at + dur(vo[k]) + 0.7 for k, at in lines] or [0])
    L = round(max(need, end, (dur(f"{OUT}/{src}") + freeze) if kind == "clip" else 0), 2)
    out = f"{OUT}/seg/{i:02d}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if kind == "still":
        cmd += ["-loop", "1", "-t", str(L), "-i", f"{OUT}/{src}"]
        vf = "scale=1920:1080,fps=25,format=yuv420p"
    else:
        cmd += ["-i", f"{OUT}/{src}"]
        vf = (f"tpad=start_mode=clone:start_duration={freeze}:stop_mode=clone:stop_duration={L},"
              f"trim=duration={L},setpts=PTS-STARTPTS,scale=1920:1080,fps=25,format=yuv420p")
    cmd += ["-f", "lavfi", "-t", str(L), "-i", "anullsrc=r=48000:cl=stereo"]
    for k, _ in lines:
        cmd += ["-i", vo[k]]
    af = []
    for n, (k, at) in enumerate(lines):
        ms = int(at * 1000)
        af.append(f"[{n + 2}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{n}]")
    mix = "[1:a]" + "".join(f"[a{n}]" for n in range(len(lines)))
    af.append(f"{mix}amix=inputs={len(lines) + 1}:normalize=0:duration=first,atrim=0:{L}[aout]")
    cmd += ["-filter_complex", f"[0:v]{vf}[vout];" + ";".join(af), "-map", "[vout]", "-map", "[aout]",
            "-t", str(L), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "160k", out]
    run(cmd)
    return out, L


def check():
    """Every input the render needs is in the repo; renders nothing, calls no API."""
    import gzip
    bad = []
    for k, text in VO.items():
        h = hashlib.sha1(f"{VOICE}|{INSTR}|{text}".encode()).hexdigest()[:10]
        if not os.path.exists(os.path.join(HERE, "vo", f"{k}-{h}.mp3")):
            bad.append(f"narration {k} not cached (text changed?): a render would call the TTS API")
    for name, (log, start, stop, _) in CONSOLE.items():
        path = os.path.join(ROOT, log)
        text = open(path).read() if os.path.exists(path) else ""
        if start not in text or stop not in text.split(start, 1)[-1]:
            bad.append(f"{name}: markers not found in {log}")
    for f in ("trace-unguarded", "trace-guarded", "trace-push-unguarded", "trace-push-guarded"):
        path = os.path.join(ROOT, "results", f + ".jsonl.gz")
        try:
            with gzip.open(path, "rt") as g:
                g.readline()
        except OSError:
            bad.append(f"results/{f}.jsonl.gz missing or unreadable")
    if not os.path.exists(os.path.join(ROOT, "results", "qemu-latest.txt")):
        bad.append("results/qemu-latest.txt missing")
    for tool in ("ffmpeg", "ffprobe"):
        if subprocess.run(["which", tool], capture_output=True).returncode:
            bad.append(f"{tool} not on PATH")
    print("\n".join(bad) if bad else "film inputs: ready (film/build.sh && python film/make_film.py renders offline)")
    return 1 if bad else 0


def main():
    if "--check" in sys.argv:
        sys.exit(check())
    for need in ("clips/hidden_turn.mp4", "clips/stall_push.mp4", "stills/scoreboard.png"):
        if not os.path.exists(f"{OUT}/{need}"):
            sys.exit(f"missing {need}: run film/build.sh first")
    os.makedirs(f"{OUT}/seg", exist_ok=True)
    vo = tts()
    stills()
    consoles()
    segs, t = [], 0.0
    for i, s in enumerate(SEGMENTS):
        p, L = segment(i, s, vo)
        print(f"{t:6.1f}s  {L:5.1f}s  {s[0]}  {' '.join(k for k, _ in s[4])}")
        segs.append(p)
        t += L
    with open(f"{OUT}/seg/list.txt", "w") as f:
        f.writelines(f"file '{os.path.basename(p)}'\n" for p in segs)
    film = f"{OUT}/sts3215-cutb.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{OUT}/seg/list.txt", "-c", "copy",
         film])
    run(["ffmpeg", "-v", "error", "-y", "-i", film, "-vn", "-c:a", "copy", f"{OUT}/sts3215-cutb-voice.m4a"])
    print(f"{film}: {dur(film):.1f} s")


if __name__ == "__main__":
    main()
