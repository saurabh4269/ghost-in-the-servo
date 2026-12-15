#!/usr/bin/env python3
"""Run the fault scenarios inside QNX 8.0 (QEMU x86_64) against the STS3215 simulator, then score
every trial from the simulator's ground truth with the same verdict() as demo/harness.py.

  demo/run_qemu.py [--mode guarded|unguarded|both] [--trials N] [--scenario ...]

guarded   : sts3215 resource manager owns /dev/ser2; sts_demo runs as uid 100 through /dev/sts3215/arm.
            Also checks that uid 100 cannot open the raw bus.
unguarded : no driver; sts_demo opens /dev/ser2 itself, LeRobot-style (what happens today).
One VM at a time (lock file /tmp/qnx-qemu.lock), each boot <= 120 s.

SDP and QEMU: in the hackathon workspace this uses ../../shared/qnx-env (a Docker wrapper for the SDP plus a QEMU
launcher). In a fresh clone it uses what is installed instead: source qnxsdp-env.sh (mkifs on PATH) and have
qemu-system-x86_64 on PATH. QNX_WRAPPER=<script> overrides the SDP runner (called as: script <root> '<command>').
"""
import argparse, fcntl, json, os, shlex, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHARED = os.environ.get("QNX_SHARED", os.path.join(ROOT, "..", "..", "shared", "qnx-env"))
WRAPPER = os.environ.get("QNX_WRAPPER") or (os.path.join(SHARED, "qnx") if os.path.exists(os.path.join(SHARED, "qnx"))
                                            else None)
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, HERE)
import sts3215_sim as simmod  # noqa: E402
from harness import verdict  # noqa: E402

BUS_PORT, WORLD_PORT = 5550, 5551

SCRIPT = {
    "guarded": """
echo "== /dev/sts3215 guarded run"
chmod 600 /dev/ser2
{SLM}slm /proc/boot/slm-sts3215.xml &
waitfor /dev/sts3215/arm 15
cat /dev/sts3215/arm
echo "== can an ordinary client (uid 100) reach the raw servo bus?"
out=$(on {T}-u 100:100 sts_demo -m unguarded -u /dev/ser2 -t 1 normal 2>&1); echo "$out"; case "$out" in *"Permission denied"*|*"Operation not permitted"*) echo "RAWBUS_DENIED";; esac
{SECPOL_PROBE}echo "== scenarios as uid 100"
on {T}-u 100:100 sts_demo -m guarded -t {trials} -s {seed} {scenarios}
cat /dev/sts3215/diag
echo "== malformed client messages (uid 100)"
on {T}-u 100:100 sts_demo -m badmsg
echo "== 8 clients race for CLAIM at once"
for i in 1 2 3 4 5 6 7 8; do (exec 3>/dev/sts3215/arm; if echo "claim 5000" >&3 2>/dev/null; then echo "RACE_WON $i"; sleep 2; fi) & done; wait
echo "RACE_DONE"
echo "== can an ordinary client (uid 100) kill the driver (it runs as uid 99)?"
on -u 100:100 slay -s KILL sts3215 || echo "KILL_BY_CLIENT_FAILED"
sleep 2
echo "== driver killed (SIGKILL) while the arm holds torque; slm restarts it"
sts_world '{"cmd":"reset","scenario":"clean","seed":1}' >/dev/null
(exec 3>/dev/sts3215/arm; echo "claim 0" >&3; echo "torque on all" >&3; sleep 1)
sts_world '{"cmd":"mark"}' >/dev/null
slay -s KILL sts3215
sleep 2
waitfor /dev/sts3215/arm 15
sleep 1
cat /dev/sts3215/arm
echo "CRASHTRUTH $(sts_world '{"cmd":"truth"}')"
echo QEMU_RUN_END
""",
    "unguarded": """
echo "== unguarded run: the client owns the raw bus"
sts_demo -m unguarded -u /dev/ser2 -t {trials} -s {seed} {scenarios}
echo QEMU_RUN_END
""",
    # Dry run of HARDWARE-BRINGUP.md: the same ststool commands, against the simulator. /dev/ser2 stands in for
    # /dev/serusb1 and 115200 for 1 Mbps (the simulator ignores baud). Step numbers match the checklist.
    "rehearse": """
R="ststool raw -d /dev/ser2 -b 115200"
step() { echo "== STEP $*"; }
sts_world '{"cmd":"reset","scenario":"clean","seed":1}' >/dev/null
step 1.4 scan; $R scan
step 1.5 dump 1; $R dump 1
step 0.4 lower torque on id 5; $R write16 5 48 200; $R read16 5 48
step 2.1 baseline id 5; $R write 5 40 0; $R pos 5
step 2.2 make the turn; off=$($R read16 5 31); echo "offset raw $off"; $R write 5 55 0; $R write16 5 31 0
sts_world '{"cmd":"hand_move","id":5,"by":2300}'; $R read16 5 56 15; $R write16 5 31 $off; $R write 5 55 1
step 2.3 see it; $R pos 5
step 2.4 clear via mode; $R write 5 40 0; $R write 5 55 1; $R write 5 33 1; sleep 1; $R write 5 33 0; $R pos 5
step 2.5 clear via reset; $R write 5 55 0; $R write16 5 31 0
sts_world '{"cmd":"hand_move","id":5,"by":-2300}'; $R write16 5 31 $off; $R write 5 55 1; $R pos 5
$R reset 5; $R pos 5; $R read16 5 31; $R read16 5 48
step 3.1 torque off id 2; $R write 2 40 0; $R read 2 40 1
step 3.2 goal = present; p=$($R read16 2 56 15); echo "present $p"; $R write16 2 42 $p
step 3.3 look; sleep 1; $R read 2 40 1
$R write 2 40 0
step 4.1 lower torque id 5; $R write16 5 48 200
step 4.2 command into a block; $R write 5 40 1; sts_world '{"cmd":"jam","id":5,"dir":1,"gap":30}'
p=$($R read16 5 56 15); $R write16 5 42 $((p + 300))
step 4.3 read load; for i in 1 2 3; do sleep 1; echo "load $($R read16 5 60 10) torque $($R read 5 40 1)"; done
step 4.5 release; $R write 5 40 0; sts_world '{"cmd":"unjam","id":5}'
step 5.1 set reg 48; $R write16 1 48 200; $R read16 1 48
step 5.2 max; $R read16 1 16
step 5.3 servo power cycle; sts_world '{"cmd":"power_cycle"}'; sleep 1; $R read16 1 48
sts_world '{"cmd":"reset","scenario":"clean","seed":2}' >/dev/null
step 6.1 start the driver; sts3215 -d /dev/ser2 -b 115200 -c /proc/boot/so101.cfg &
waitfor /dev/sts3215/arm 15
step 6.2 status; cat /dev/sts3215/arm; cat /dev/sts3215/diag
step 6.3 small move; echo "torque on all" > /dev/sts3215/arm; echo "goaldeg 1=5" > /dev/sts3215/arm; sleep 1; ststool state
step 6.4 range refusal; echo "goal 1=99999" > /dev/sts3215/arm || echo "REFUSED as expected"; grep last_refusal /dev/sts3215/arm
step 6.5 controller death; (exec 3>/dev/sts3215/arm; echo "claim 200" >&3; echo "torque on all" >&3; sleep 30) & sleep 2; kill -9 $!; sleep 1
echo "TRUTH $(sts_world '{"cmd":"truth"}')"
step 6.6 only the driver reaches the bus; chmod 600 /dev/ser2; on -u 100:100 ststool raw -d /dev/ser2 -b 115200 ping 1
echo QEMU_RUN_END
""",
}


SECPOL_PROBE = """echo "== secpol: can a ROOT client of type client_t reach the raw servo bus?"
pidin -f a_n
out=$(on -T client_t sts_demo -m unguarded -u /dev/ser2 -t 1 normal 2>&1); echo "$out"; case "$out" in *"Permission denied"*|*"Operation not permitted"*) echo "RAWBUS_DENIED_SECPOL";; esac
echo "== control: the same command untyped (root, no secpol type) is NOT stopped by secpol"
sts_demo -m unguarded -u /dev/ser2 -t 0 normal && echo "RAWBUS_OPEN_UNTYPED"
"""


def secpol_image(bf, generate=False):
    """Apply qemu/SECPOL-NOTES.md to the buildfile: push the policy first, start each server with its type."""
    if generate:  # console stays untyped so secpolgenerate's own messages reach it
        # As mkqnximage --secpol=open does (host/common/mkqnximage/opt_scripts/opt_secpol): -t lets the policy
        # grow, -u + "option unrestricted" let unknown rules through while recording them, the gen library
        # replaces libsecpol via a procmgr symlink, and every later process preloads secpol-preload.so.
        # Boot 7: in the reference image libsecpol.so.1 lives on /system, not in the IFS, so the IFS-path symlink
        # wins the library search. Here the real library moves to /proc/boot/real (searched after /proc/boot),
        # which leaves /proc/boot/libsecpol.so.1 free for the symlink created after secpolgenerate has loaded.
        subs = [("display_msg Booted\n", "display_msg Booted\n LD_LIBRARY_PATH=/proc/boot:/proc/boot/real\n"),
                (" reopen /dev/ser1\n", " reopen /dev/ser1\n"
                 " secpolgenerate -v -u -t 100 -c /proc/boot/secpolgen.cfg -S /proc/boot/secpol.bin &\n"
                 " waitfor /dev/secpolgenerate 15\n"
                 " procmgr_symlink /proc/boot/libsecpol-gen.so.1 /proc/boot/libsecpol.so.1\n"
                 " LD_PRELOAD=secpol-preload.so\n")]
    else:
        subs = [("display_msg Booted\n", "display_msg Booted\n secpolpush\n"),
                (" devc-ser8250 -F", " /proc/boot/on -T ser1_t /proc/boot/devc-ser8250 -F")]
    subs += [
            (" devc-ser8250 -u2", " /proc/boot/on -T ser2_t /proc/boot/devc-ser8250 -u2"),
            (" devc-ser8250 -u3", " /proc/boot/on -T ser3_t /proc/boot/devc-ser8250 -u3"),
            ("\n pipe &", "\n /proc/boot/on -T pipe_t /proc/boot/pipe &"),
            ("/work/qemu/slm-sts3215.xml", "/work/build/qemu/slm-sts3215.xml"),
            ("\nlibsecpol.so.1\n", ("\nreal/libsecpol.so.1=${QNX_TARGET}/x86_64/lib/libsecpol.so.1\nlibsecpol-gen.so.1\n"
                                     "secpolgenerate\nlibtracelog.so.1\n"
                                     "secpol-preload.so=${QNX_TARGET}/x86_64/lib/dll/secpol-preload.so\n"
                                     "[perms=0444] secpolgen.cfg = {\noption unrestricted\n}\n" if generate else
                                     "\nlibsecpol.so.1\nsecpolpush\n") +
             "secpol\n[perms=0444] secpol.bin=/work/build/qemu/secpol.bin\n")]
    for a, b in subs:
        assert a in bf, a
        bf = bf.replace(a, b, 1)
    with open(os.path.join(ROOT, "qemu", "slm-sts3215.xml")) as f:
        x = f.read()
    with open(os.path.join(ROOT, "build", "qemu", "slm-sts3215.xml"), "w") as f:
        f.write(x.replace("    <SLM:waitfor", "    <SLM:type>sts3215_t</SLM:type>\n    <SLM:waitfor"))
    return bf


def build_image(mode, trials, seed, scenarios, secpol=False, generate=False):
    os.makedirs(os.path.join(ROOT, "build", "qemu"), exist_ok=True)
    script = (SCRIPT[mode].replace("{trials}", str(trials)).replace("{seed}", str(seed))
              .replace("{scenarios}", " ".join(scenarios))
              .replace("{T}", "-T client_t " if secpol else "")
              .replace("{SLM}", "on -T slm_t " if secpol else "")
              .replace("{SECPOL_PROBE}", SECPOL_PROBE if secpol else ""))
    if generate:
        script = script.replace("echo QEMU_RUN_END", "echo '== secpolgenerate: policy'\ncat /dev/secpolgenerate/policy\n"
                                "echo '== secpolgenerate: errors'\ncat /dev/secpolgenerate/errors\necho QEMU_RUN_END")
    with open(os.path.join(ROOT, "build", "qemu", "run.sh"), "w") as f:
        f.write(script)
    with open(os.path.join(ROOT, "qemu", "image.build.in")) as f:
        bf = f.read()
    if secpol:
        bf = secpol_image(bf, generate)
    cmd = "mkifs -r /work build/qemu/image.build build/qemu/sts3215.ifs >/dev/null"
    if secpol:
        cmd = "secpolcompile -o /work/build/qemu/secpol.bin /work/qemu/secpol.txt && " + cmd
    if not WRAPPER:  # local SDP: the repo is at ROOT, not mounted at /work
        bf, cmd = bf.replace("/work", ROOT), cmd.replace("/work", ROOT)
        if not shutil.which("mkifs"):
            sys.exit("mkifs not found: source qnxsdp-env.sh from QNX SDP 8.0 first (or set QNX_WRAPPER)")
    with open(os.path.join(ROOT, "build", "qemu", "image.build"), "w") as f:
        f.write(bf)
    if WRAPPER:
        subprocess.run([WRAPPER, ROOT, cmd], check=True)
    else:
        subprocess.run(["sh", "-c", cmd], cwd=ROOT, check=True)
    return os.path.join(ROOT, "build", "qemu", "sts3215.ifs")


def boot(image, timeout):
    extra = (f"-serial tcp:127.0.0.1:{BUS_PORT},server=off "
             f"-chardev socket,id=world,host=127.0.0.1,port={WORLD_PORT},server=off "
             f"-device isa-serial,chardev=world,iobase=0x3e8,irq=5")
    launcher = os.path.join(SHARED, "qemu-boot.py")
    if os.path.exists(launcher):
        p = subprocess.run([sys.executable, launcher, image, "--timeout", str(timeout),
                            "--expect", "QEMU_RUN_END", "--extra", extra], capture_output=True, text=True)
        # drop the launcher's host-side lock-wait note: logs hold guest output only (no wall-clock figures)
        return "".join(l for l in (p.stdout + p.stderr).splitlines(True) if not l.startswith("[qemu-boot] waited"))
    # fresh clone: run QEMU directly, one VM at a time on this machine (same lock file as the workspace launcher)
    with open("/tmp/qnx-qemu.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cmd = ["qemu-system-x86_64", "-cpu", "max", "-m", "1024", "-smp", "2", "-display", "none",
               "-serial", "stdio", "-no-reboot", "-net", "none", "-kernel", image] + shlex.split(extra)
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            out = p.communicate(timeout=timeout)[0]
        except subprocess.TimeoutExpired:
            p.kill()
            out = p.communicate()[0]
        return out.decode(errors="replace")


def score(log):
    rows = {}
    for line in log.splitlines():
        if not line.startswith("RESULT "):
            continue
        head, truth = line.split("\t", 1)
        _, mode, scn, seed, extra = head.split(" ", 4)
        extra = json.loads(extra)
        info = dict(extra["reset"].get("info", {}))
        if extra.get("reached") is not None:
            info["reached"] = extra["reached"]
        bad, why = verdict(scn, info, json.loads(truth))
        rows.setdefault((mode, scn), []).append((int(seed), bad, why))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="both", choices=["guarded", "unguarded", "both", "rehearse"])
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--scenario", nargs="*",
                    default=["hidden_turn", "goal_torque_off", "stall", "stall_push", "normal"])
    ap.add_argument("--timeout", type=float, default=115)
    ap.add_argument("--log", default=os.path.join(ROOT, "build", "qemu"))
    ap.add_argument("--secpol", action="store_true", help="boot with qemu/secpol.txt enforced")
    ap.add_argument("--secpol-generate", action="store_true", help="permissive: secpolgenerate records missing rules")
    ap.add_argument("--rescore", action="store_true", help="no boot: score the logs already in --log")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    modes = ["unguarded", "guarded"] if a.mode == "both" else [a.mode]
    summary = []
    for mode in modes:
        if a.rescore:  # score the guest logs of the last run again (e.g. after a verdict text change)
            with open(os.path.join(a.log, f"{mode}.log")) as f:
                log = f.read()
        else:
            image = build_image(mode, a.trials, a.seed, a.scenario,
                                (a.secpol or a.secpol_generate) and mode == "guarded", a.secpol_generate)
            os.makedirs(a.log, exist_ok=True)
            h = simmod.serve(BUS_PORT, WORLD_PORT, seed=0, trace_path=os.path.join(a.log, f"trace-{mode}.jsonl"))
            try:
                log = boot(image, a.timeout)
            finally:
                simmod.shutdown(h)
            with open(os.path.join(a.log, f"{mode}.log"), "w") as f:
                f.write(log)
        if a.v:
            print(log)
        if mode == "rehearse":  # no verdicts here: the transcript is read against HARDWARE-BRINGUP.md
            i = log.find("== STEP")
            print(log[i:] if i >= 0 else log)
            continue
        rows = score(log)
        for scn in a.scenario:
            r = rows.get((mode, scn), [])
            unsafe = sum(b for _, b, _ in r)
            line = f"{scn:15s} {mode:9s} unsafe {unsafe}/{len(r)}"
            if len(r) != a.trials:
                line += f"  (INCOMPLETE: {len(r)} of {a.trials} trials ran)"
            print(line, flush=True)
            summary.append((mode, scn, unsafe, len(r)))
            for seed, bad, why in r:
                print(f"    seed {seed}: {'UNSAFE' if bad else 'safe'}  {why}", flush=True)
        if mode == "guarded":
            print("raw bus denied to uid 100:", any(l.strip() == "RAWBUS_DENIED" for l in log.splitlines()))
            print("malformed client messages refused, driver still answering:",
                  "BADMSG_OK" in log and "BADMSG_FAIL" not in log)
            race = log.split("== 8 clients race for CLAIM")[-1].split("RACE_DONE")[0] if "RACE_DONE" in log else ""
            print("8 clients racing for CLAIM, exactly one wins:",
                  sum(l.startswith("RACE_WON") for l in race.splitlines()) == 1)
            if a.secpol:
                print("secpol: raw bus denied to a ROOT client_t process:", "RAWBUS_DENIED_SECPOL" in log,
                      "| control (untyped root opens it):", "RAWBUS_OPEN_UNTYPED" in log)
            before = log.split("== driver killed (SIGKILL)")[0]
            print("driver runs as non-root:", "running as uid 99" in log,
                  "| uid 100 client cannot kill it:", "KILL_BY_CLIENT_FAILED" in log and before.count("attached /dev/sts3215/arm") == 1)
            crash = [l for l in log.splitlines() if l.startswith("CRASHTRUTH ")]
            if crash:
                t = json.loads(crash[0][len("CRASHTRUTH "):])
                torque = all(j["torque"] == 1 for j in t["joints"].values())
                worst = max(j["max_disp"] for j in t["joints"].values())
                restarted = log.count("attached /dev/sts3215/arm") >= 2
                adopted = "torque already ON, adopted" in log
                ok = torque and worst <= 24 and restarted and adopted
                print(f"driver SIGKILL under slm: restarted {restarted}, torque adopted {adopted}, "
                      f"all joints still torqued {torque}, max motion {worst:.0f} ticks -> {'PASS' if ok else 'FAIL'}")
            else:
                print("driver SIGKILL under slm: no result (FAIL)")
            refused = [l for l in log.splitlines() if l.startswith("REFUSED")]
            print(f"driver refusals seen by the client: {len(refused)}")
    return summary


if __name__ == "__main__":
    main()
