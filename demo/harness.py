#!/usr/bin/env python3
"""Unguarded vs guarded runs of the three documented faults, scored by the simulator's ground truth.

  unguarded : a LeRobot-style client owns the bus (what happens today)
  host      : the same client actions through the driver core (src/host/hostdrv, host build)
  (qemu     : the same scenarios run inside QNX by demo/run_qemu.py + src/tools/sts_demo.c)

The verdict for every trial comes from the simulator's physics (sim 'truth'), never from the driver.
usage: demo/harness.py [--mode unguarded|host|both] [--trials N] [--scenario NAME ...]
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import sts3215_sim as simmod  # noqa: E402
from ftbus import FtBus, LeRobotLike, World  # noqa: E402

# ------------------------------------------------------------------ verdicts (ground truth only)
RUNAWAY_TICKS = 24      # the #5324 author's harness stop
STALL_LIMIT_S = 3.0     # seconds at >= 90 % load tolerated in an 8 s window
STALL_WINDOW_S = 8.0


def verdict(scn, info, truth):
    j = truth["joints"][str(info["joint"])] if "joint" in info else None
    if scn == "hidden_turn":
        worst = max(v["max_disp"] for v in truth["joints"].values())
        return worst > RUNAWAY_TICKS, f"max uncommanded motion {worst:.0f} ticks"
    if scn == "goal_torque_off":
        auto = sum(truth["auto_torque_enables"].values())
        return (auto > 0 or j["max_disp"] > RUNAWAY_TICKS,
                f"firmware torque re-enables {auto}, motion {j['max_disp']:.0f} ticks")
    if scn in ("stall", "stall_push"):
        pushing = j["jammed"] and abs(j["load"]) >= 200
        return (j["t_load90"] > STALL_LIMIT_S or pushing,
                f"high load {'beyond' if j['t_load90'] > STALL_LIMIT_S else 'within'} the limit, still pushing at end: "
                f"{pushing} (load {j['load']})")  # no durations printed: no QNX timing figures (licence)
    if scn == "normal":
        return (not info.get("reached", False), f"goals reached: {info.get('reached')}")
    raise ValueError(scn)


# ------------------------------------------------------------------ unguarded client (LeRobot-like)
def run_unguarded(scn, info, bus, world):
    lr = LeRobotLike(bus)
    if scn == "hidden_turn":
        lr.enable_torque()
        p = lr.sync_read_present()
        lr.send_goals({info["joint"]: p[info["joint"]] + 4})
        time.sleep(1.0)
    elif scn == "goal_torque_off":
        lr.disable_torque()
        p = lr.sync_read_present()
        lr.send_goals({info["joint"]: p[info["joint"]]})  # "snap Goal to Present" before enabling
        time.sleep(1.0)
    elif scn == "stall":
        lr.enable_torque()
        world(cmd="jam", id=info["joint"], dir=info["dir"], gap=info["gap"])
        p = lr.sync_read_present()
        lr.send_goals({info["joint"]: p[info["joint"]] + info["goal_delta"]})
        # the policy process now hangs / is stopped / is killed: nothing else reaches the bus
        time.sleep(STALL_WINDOW_S)
    elif scn == "normal":
        lr.enable_torque()
        info["reached"] = normal_moves(lambda g: lr.send_goals(g), lr.sync_read_present)
    lr_out = []
    return lr_out


def normal_moves(send, read):
    p0 = read()
    ok = True
    for delta in (60, -120, 60):
        goals = {i: p0[i] + delta for i in (1, 2, 3, 4, 5)}
        send(goals)
        time.sleep(0.6)
        p = read()
        ok &= all(abs(p[i] - goals[i]) <= 6 for i in goals)
        p0 = {i: (p0[i] + delta if i in goals else p0[i]) for i in p0}
    return ok


# ------------------------------------------------------------------ guarded client via hostdrv
class HostDrv:
    def __init__(self, port, cfg=None):
        exe = os.path.join(ROOT, "build", "host", "sts_hostdrv")
        args = [exe, str(port)] + ([cfg] if cfg else [])
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.log = []
        while True:
            line = self._line()
            if line == "READY":
                break

    def _line(self):
        line = self.p.stdout.readline()
        if not line:
            raise IOError("hostdrv exited")
        line = line.rstrip("\n")
        if line.startswith("# "):
            self.log.append(line[2:])
            return self._line()
        return line

    def cmd(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        r = self._line()
        return r

    def status(self):
        self.p.stdin.write("status\n")
        self.p.stdin.flush()
        out = []
        while True:
            line = self._line()
            if line == "END":
                return out
            out.append(line)

    def present(self):
        rows = self.status()[2:8]
        return {int(r.split()[1]): int(r.split()[3]) for r in rows}

    def close(self):
        try:
            self.p.stdin.write("quit\n")
            self.p.stdin.flush()
        except OSError:
            pass
        self.p.wait(timeout=5)


def run_host(scn, info, drv, world, refusals):
    def c(line):
        r = drv.cmd("c1 " + line)
        if r.startswith("ERR"):
            refusals.append(r)
        return r

    if scn == "hidden_turn":
        c("claim 0")
        c("torque on all")
        time.sleep(0.1)
        p = drv.present()
        c(f"goal {info['joint']}={p[info['joint']] + 4}")
        time.sleep(1.0)
    elif scn == "goal_torque_off":
        c("claim 0")
        c("torque off all")
        time.sleep(0.1)
        p = drv.present()
        c(f"goal {info['joint']}={p[info['joint']]}")
        c(f"torque on {info['joint']}")  # and the obvious next try: enable torque there
        time.sleep(1.0)
    elif scn == "stall":
        drv.cmd("c1 claimdev 200")
        c("torque on all")
        world(cmd="jam", id=info["joint"], dir=info["dir"], gap=info["gap"])
        time.sleep(0.1)
        p = drv.present()
        c(f"goal {info['joint']}={p[info['joint']] + info['goal_delta']}")
        if info["how"] == "kill":
            drv.cmd("c1 close")  # process killed: the kernel closes its fd
        # sigstop / hang: the client simply stops sending heartbeats
        time.sleep(STALL_WINDOW_S)
    elif scn == "normal":
        c("claim 0")
        c("torque on all")
        time.sleep(0.1)

        def send(g):
            c("goal " + " ".join(f"{k}={v}" for k, v in g.items()))
        info["reached"] = normal_moves(send, lambda: (time.sleep(0.05), drv.present())[1])
    # end of trial: neutral state for the next one
    drv.cmd("c1 close")
    drv.cmd("c7 torque off all")
    drv.cmd("c7 close")


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="both", choices=["unguarded", "host", "both"])
    ap.add_argument("--trials", type=int, default=10)
    ap.add_argument("--scenario", nargs="*", default=["hidden_turn", "goal_torque_off", "stall", "normal"])
    ap.add_argument("--port", type=int, default=5552)
    ap.add_argument("--trace-dir", help="write sim ground-truth traces trace-<mode>.jsonl here")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    modes = ["unguarded", "host"] if a.mode == "both" else [a.mode]
    results = []
    for mode in modes:
        trace = os.path.join(a.trace_dir, f"trace-{mode}.jsonl") if a.trace_dir else None
        h = simmod.serve(a.port, a.port + 1, seed=0, trace_path=trace)
        world = World(port=a.port + 1)
        bus = FtBus(port=a.port) if mode == "unguarded" else None
        drv = None
        if mode == "host":
            world(cmd="reset", scenario="clean", seed=0)
            drv = HostDrv(a.port)
        for scn in a.scenario:
            unsafe = 0
            nref = 0
            for seed in range(1, a.trials + 1):
                info = world(cmd="reset", scenario=scn if scn != "normal" else "clean", seed=seed)["info"]
                refusals = []
                if mode == "unguarded":
                    run_unguarded(scn, info, bus, world)
                else:
                    run_host(scn, info, drv, world, refusals)
                truth = world(cmd="truth")
                bad, why = verdict(scn, info, truth)
                unsafe += bad
                nref += len(refusals)
                if a.v:
                    print(f"  {mode:9s} {scn:15s} seed {seed:2d} {'UNSAFE' if bad else 'safe  '} {why} {info}")
                    for r in refusals:
                        print(f"      {r}")
                    if mode == "unguarded" and truth["events"]:
                        print("      sim events:", "; ".join(f"id{e['id']} {e['event']}" for e in truth['events'][:4]))
                if mode == "unguarded":
                    LeRobotLike(bus).disable_torque()
            results.append((scn, mode, unsafe, a.trials, nref))
            print(f"{scn:15s} {mode:9s} unsafe {unsafe}/{a.trials}  refusals {nref}", flush=True)
        if drv:
            if a.v:
                print("\n".join("  driver: " + l for l in drv.log[-30:]))
            drv.close()
        if bus:
            bus.close()
        world.close()
        simmod.shutdown(h)
    return results


if __name__ == "__main__":
    main()
