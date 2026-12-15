"""Edge cases of the driver core (src/common/arm.c + bus.c, unchanged) run as build/host/sts_hostdrv against the
STS3215 simulator. Every safety check is read from the simulator's ground truth ("truth"), not from the driver.

Covered: controller loss (heartbeat missed, fd closed), the torque-off re-send after a goal write (#3585 timing),
a servo that stops answering (unplugged cable), and a bus that stops answering altogether.
Needs `make host` first (`make test` does that).
"""
import os
import socket
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import sts3215_sim as simmod  # noqa: E402
from ftbus import World  # noqa: E402

EXE = os.path.join(ROOT, "build", "host", "sts_hostdrv")
CFG = os.path.join(ROOT, "config", "so101.cfg")
pytestmark = pytest.mark.skipif(not os.path.exists(EXE), reason="run `make host` first")


def free_port_pair():
    while True:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        if p < 65000:
            try:
                t = socket.socket()
                t.bind(("127.0.0.1", p + 1))
                t.close()
                return p
            except OSError:
                pass


class Drv:
    def __init__(self, port):
        self.p = subprocess.Popen([EXE, str(port), CFG], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  bufsize=1)
        self.log = []
        while self._line() != "READY":
            pass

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
        return self._line()

    def block(self, what):
        self.p.stdin.write(what + "\n")
        self.p.stdin.flush()
        out = []
        while (line := self._line()) != "END":
            out.append(line)
        return out

    def joints(self):
        """status rows -> {joint: (present, goal, torque, flags)}"""
        rows = self.block("status")[2:8]
        out = {}
        for r in rows:
            f = r.split()
            out[int(f[0])] = {"present": int(f[3]), "goal": int(f[5]), "torque": int(f[9]), "flags": f[11]}
        return out

    def diag(self):
        d = {}
        for line in self.block("diag"):
            for tok in line.replace("bus:", "").split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    if v.isdigit():
                        d[k] = int(v)
        return d

    def settle(self, seconds):
        """Let the driver poll for a while; a status round-trip keeps stdout drained."""
        end = time.time() + seconds
        while time.time() < end:
            time.sleep(0.05)
            self.block("status")

    def close(self):
        try:
            self.p.stdin.write("quit\n")
            self.p.stdin.flush()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


@pytest.fixture
def rig():
    port = free_port_pair()
    handles = simmod.serve(port, port + 1, seed=0)
    world = World(port=port + 1)
    world(cmd="reset", scenario="clean", seed=0)
    drv = Drv(port)
    yield drv, world
    drv.close()
    world.close()
    simmod.shutdown(handles)


def truth(world, j):
    return world(cmd="truth")["joints"][str(j)]


def test_heartbeat_missed_applies_hold(rig):
    drv, world = rig
    assert drv.cmd("c1 claimdev 200") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    p = drv.joints()[2]["present"]
    assert drv.cmd(f"c1 goal 2={p + 300}") == "OK"
    # the client goes silent (SIGSTOP, hang): no "hb" lines from here on
    drv.settle(0.6)
    assert any("heartbeat missed" in m and "HOLD" in m for m in drv.log), drv.log
    assert drv.block("status")[0].split()[3] == "holding=1"
    # HOLD = goal := present at the moment of loss: the joint settles there (after any overshoot), short of the
    # commanded goal, and stays
    drv.settle(0.6)
    t1 = truth(world, 2)["mt"]
    drv.settle(0.4)
    t2 = truth(world, 2)["mt"]
    assert abs(t2 - t1) <= 3, (t1, t2)
    assert t2 < p + 300 - 20
    # the silent client has lost control, and someone else may claim
    assert drv.cmd(f"c1 goal 2={p}").startswith("ERR ETIMEDOUT HEARTBEAT_LOST")
    assert drv.cmd("c2 claimdev 200") == "OK"


def test_devctl_claim_cannot_turn_the_heartbeat_off(rig):
    """UINT32_MAX is the text API's internal "no heartbeat" marker for shell one-shots. Sent in a devctl CLAIM it
    must mean the default heartbeat (500 ms), so a silent devctl client still loses control and the arm holds."""
    drv, world = rig
    assert drv.cmd("c1 claimdev 4294967295") == "OK"
    assert any("claimed (heartbeat 500 ms" in m for m in drv.log), drv.log
    assert drv.cmd("c1 torque on all") == "OK"
    drv.settle(0.8)  # silent
    assert any("heartbeat missed" in m and "HOLD" in m for m in drv.log), drv.log
    assert drv.block("status")[0].split()[3] == "holding=1"


def test_heartbeat_kept_keeps_control(rig):
    drv, world = rig
    assert drv.cmd("c1 claimdev 200") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    for _ in range(12):
        time.sleep(0.05)
        assert drv.cmd("c1 hb") == "OK"
    assert not any("lost" in m for m in drv.log), drv.log
    assert drv.cmd("c2 claimdev 200").startswith("ERR")


def test_fd_close_applies_hold(rig):
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    p = drv.joints()[3]["present"]
    assert drv.cmd(f"c1 goal 3={p + 350}") == "OK"
    time.sleep(0.05)
    drv.cmd("c1 close")  # the process died: the kernel closed its fd
    assert any("fd closed" in m and "HOLD" in m for m in drv.log), drv.log
    drv.settle(0.8)
    t1 = truth(world, 3)["mt"]
    drv.settle(0.4)
    assert abs(truth(world, 3)["mt"] - t1) <= 3
    assert t1 < p + 350 - 20


def test_torque_off_right_after_goal_stays_off(rig):
    """A goal write is acted on at the firmware's next PID tick, which sets Torque_Enable=1 (#3585).
    A torque-off sent before that tick would be undone; the driver re-sends it."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 2") == "OK"
    p = drv.joints()[2]["present"]
    assert drv.cmd(f"c1 goal 2={p + 200}") == "OK"
    assert drv.cmd("c1 torque off 2") == "OK"
    assert drv.diag()["torque_off_resends"] >= 1
    drv.settle(0.5)
    assert truth(world, 2)["torque"] == 0
    assert drv.joints()[2]["torque"] == 0


def test_unplugged_servo_flags_only_that_joint(rig):
    drv, world = rig
    assert world(cmd="unplug", id=2)["ok"]
    drv.settle(0.3)
    j = drv.joints()
    assert "BUS_ERROR" in j[2]["flags"]
    for k in (1, 3, 4, 5, 6):
        # the joints after the missing one still answer in the same sync read and must stay supervised
        assert "BUS_ERROR" not in j[k]["flags"], (k, j[k])


def test_unplugged_servo_refuses_torque_on(rig):
    drv, world = rig
    assert world(cmd="unplug", id=4)["ok"]
    drv.settle(0.2)
    r = drv.cmd("c1 torque on all")
    assert r.startswith("ERR EIO BUS_ERROR"), r
    assert truth(world, 1)["torque"] == 0  # all-or-nothing: no joint was switched on


def test_stall_guard_still_runs_with_another_servo_missing(rig):
    """A missing servo must not switch off supervision of the others."""
    drv, world = rig
    assert drv.cmd("c1 claimdev 500") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    assert world(cmd="unplug", id=1)["ok"]
    assert world(cmd="jam", id=3, dir=1, gap=10)["ok"]
    p = drv.joints()[3]["present"]
    assert drv.cmd(f"c1 goal 3={p + 300}") == "OK"
    for _ in range(40):  # 2 s of heartbeats while the joint pushes into the jam
        time.sleep(0.05)
        drv.cmd("c1 hb")
    assert any("joint 3" in m and "STALL" in m for m in drv.log), drv.log


def test_replug_recovers(rig):
    drv, world = rig
    assert world(cmd="unplug", id=5)["ok"]
    drv.settle(0.2)
    assert "BUS_ERROR" in drv.joints()[5]["flags"]
    assert world(cmd="plug", id=5)["ok"]
    drv.settle(0.2)
    assert "BUS_ERROR" not in drv.joints()[5]["flags"]



def _hb_for(drv, seconds, client="c1"):
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(0.05)
        drv.cmd(f"{client} hb")


def test_servo_lost_mid_goal(rig):
    """The bus goes silent for one servo while it is moving to a goal: that joint is flagged, its goals are refused
    (not answered OK and dropped), the other joints keep working. When the servo comes back from a power loss it has
    no torque: the driver adopts torque off and nothing moves until the client switches torque on again, which
    starts from present, not from the goal it had before."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    p = drv.joints()[2]["present"]
    assert drv.cmd(f"c1 goal 2={p + 300}") == "OK"
    time.sleep(0.1)  # moving
    assert world(cmd="unplug", id=2)["ok"]
    _hb_for(drv, 0.3)
    j = drv.joints()
    assert "BUS_ERROR" in j[2]["flags"]
    r = drv.cmd(f"c1 goal 2={p + 250}")
    assert r.startswith("ERR EIO BUS_ERROR joint 2"), r
    r = drv.cmd(f"c1 goal 2={p + 250} 3={j[3]['present'] + 50}")  # all-or-nothing
    assert r.startswith("ERR EIO BUS_ERROR joint 2"), r
    assert truth(world, 3)["target"] == j[3]["goal"]
    assert drv.cmd(f"c1 goal 3={j[3]['present'] + 50}") == "OK"  # the others still take goals
    assert world(cmd="plug", id=2)["ok"]  # power returns: the servo starts with torque off
    _hb_for(drv, 0.4)
    j2 = drv.joints()[2]
    assert "BUS_ERROR" not in j2["flags"] and j2["torque"] == 0
    assert any("joint 2" in m and "cut its own torque" in m for m in drv.log), drv.log
    r = drv.cmd(f"c1 goal 2={j2['present'] + 20}")
    assert r.startswith("ERR EIO OVERLOAD joint 2"), r  # not sent: no firmware re-enable behind the client's back
    still = truth(world, 2)["phys"]
    assert drv.cmd("c1 torque on 2") == "OK"
    _hb_for(drv, 0.5)
    t = truth(world, 2)
    assert t["torque"] == 1 and abs(t["phys"] - still) < 5  # holds where it is, no lunge to the old goal


def test_two_clients_race_for_control(rig):
    """One controller at a time. A second CLAIM is refused while the first holds control; when the first misses
    its heartbeat the second can take over, and the first's late commands are refused, never sent."""
    drv, world = rig
    assert drv.cmd("c1 claim 200") == "OK"
    assert drv.cmd("c2 claim 200").startswith("ERR EBUSY NOT_CONTROLLER")
    assert drv.cmd("c2 torque on all").startswith("ERR EBUSY NOT_CONTROLLER")
    assert drv.cmd("c2 goal 2=2100").startswith("ERR EBUSY NOT_CONTROLLER")
    assert drv.cmd("c1 torque on 2") == "OK"
    p = drv.joints()[2]["present"]
    drv.settle(0.5)  # c1 goes silent
    assert any("heartbeat missed" in m for m in drv.log), drv.log
    assert drv.cmd("c2 claim 500") == "OK"
    target = truth(world, 2)["target"]
    r = drv.cmd(f"c1 goal 2={p + 100}")
    assert r.startswith("ERR ETIMEDOUT HEARTBEAT_LOST"), r
    assert drv.cmd("c1 claim 500").startswith("ERR EBUSY NOT_CONTROLLER")
    assert truth(world, 2)["target"] == target  # c1's late goal never reached the bus
    assert drv.cmd(f"c2 goal 2={p + 100}") == "OK"
    assert drv.cmd("c2 release") == "OK"
    assert drv.cmd("c1 claim 500") == "OK"  # free again after release


def test_torque_off_during_a_move(rig):
    """Torque off while the joint is still travelling: it stops being driven, the firmware never switches it back
    on, goals are refused, and torque-on later starts from where it stopped, not from the old goal."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 2") == "OK"
    p = drv.joints()[2]["present"]
    assert drv.cmd(f"c1 goal 2={p + 400}") == "OK"
    time.sleep(0.12)
    assert truth(world, 2)["phys"] > p + 5  # it is moving
    assert drv.cmd("c1 torque off 2") == "OK"
    _hb_for(drv, 0.4)
    a = truth(world, 2)
    _hb_for(drv, 0.4)
    b = truth(world, 2)
    assert a["torque"] == 0 and b["torque"] == 0
    assert abs(b["phys"] - a["phys"]) < 2 and b["phys"] < p + 380  # stopped short of the goal
    assert world(cmd="truth")["auto_torque_enables"] == {}
    assert drv.cmd(f"c1 goal 2={p + 100}").startswith("ERR EPERM GOAL_TORQUE_OFF")
    assert drv.cmd("c1 torque on 2") == "OK"
    _hb_for(drv, 0.5)
    c = truth(world, 2)
    assert c["torque"] == 1 and abs(c["phys"] - b["phys"]) < 5

def test_torque_switched_on_behind_the_hosts_back_is_switched_off(rig):
    """Anyone (the firmware after a goal write, another tool) turning torque on without host intent (#3585 pattern)."""
    drv, world = rig
    assert world(cmd="set", id=4, regs={"40": 1})["ok"]  # Torque_Enable=1 written behind the driver's back
    drv.settle(0.3)
    assert truth(world, 4)["torque"] == 0
    assert any("joint 4" in m and "without host intent" in m for m in drv.log), drv.log
    assert drv.diag()["torque_mismatch_fixes"] >= 1


def test_servo_cuts_its_own_torque(rig):
    """A servo that drops torque by itself (overload or overheat protection) while the host wants it on. Goals for
    that joint are refused EIO OVERLOAD and never sent (a goal write would switch torque back on in firmware, #3585);
    the other joints carry on. The host's next torque command on that joint ends the state: torque on retries,
    torque off makes it an ordinary torque-off joint (EPERM GOAL_TORQUE_OFF)."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    _hb_for(drv, 0.2)  # let the torque-on's own goal write land first (a pending goal write re-enables torque)
    assert world(cmd="set", id=4, regs={"40": 0})["ok"]  # the servo's protection switched torque off
    _hb_for(drv, 0.3)
    assert any("joint 4" in m and "cut its own torque" in m for m in drv.log), drv.log
    j = drv.joints()
    target = truth(world, 4)["target"]
    r = drv.cmd(f"c1 goal 4={j[4]['present'] + 30}")
    assert r.startswith("ERR EIO OVERLOAD joint 4"), r
    r = drv.cmd(f"c1 goal 3={j[3]['present'] + 30} 4={j[4]['present'] + 30}")  # all-or-nothing
    assert r.startswith("ERR EIO OVERLOAD joint 4"), r
    _hb_for(drv, 0.2)
    assert truth(world, 4)["torque"] == 0 and truth(world, 4)["target"] == target
    assert drv.cmd(f"c1 goal 3={j[3]['present'] + 30}") == "OK"
    assert drv.cmd("c1 torque on 4") == "OK"  # retry
    assert drv.cmd(f"c1 goal 4={j[4]['present'] + 30}") == "OK"
    _hb_for(drv, 0.2)
    assert world(cmd="set", id=4, regs={"40": 0})["ok"]  # trips again
    _hb_for(drv, 0.3)
    assert drv.cmd("c1 torque off 4") == "OK"  # the host now wants it off
    r = drv.cmd(f"c1 goal 4={j[4]['present']}")
    assert r.startswith("ERR EPERM GOAL_TORQUE_OFF joint 4"), r


def test_goal_outside_limits_refused_and_never_sent(rig):
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 2") == "OK"
    j = drv.block("status")[3].split()  # joint 2 row: min/max columns
    lo, hi = int(j[6]), int(j[7])
    before = truth(world, 2)["target"]
    r = drv.cmd(f"c1 goal 2={hi + 50}")
    assert r.startswith("ERR ERANGE"), r
    r = drv.cmd(f"c1 goal 2={lo - 50}")
    assert r.startswith("ERR ERANGE"), r
    drv.settle(0.2)
    assert truth(world, 2)["target"] == before


def test_goal_step_limit(rig):
    """max_step=400 in config/so101.cfg: one goal may not jump further than that from present."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 1") == "OK"
    p = drv.joints()[1]["present"]
    assert drv.cmd(f"c1 goal 1={p + 600}").startswith("ERR ERANGE GOAL_STEP")
    assert drv.cmd(f"c1 goal 1={p + 300}") == "OK"


def test_torque_on_refused_while_joint_rests_outside_limits(rig):
    drv, world = rig
    p = truth(world, 3)["mt"] % 4096
    # someone re-calibrated the limits so that the joint now rests below min
    assert world(cmd="set", id=3, regs={"9": p + 200, "11": p + 800})["ok"]
    r = drv.cmd("c1 torque on 3")
    assert r.startswith("ERR ERANGE PRESENT_RANGE"), r
    assert truth(world, 3)["torque"] == 0


def test_hidden_turn_cleared_before_torque_on(rig):
    """#5324: after a hand move through the encoder wrap the servo keeps a hidden turn; the driver clears it first,
    so torque-on does not send the joint the long way round."""
    drv, world = rig
    info = world(cmd="reset", scenario="hidden_turn", seed=3)["info"]
    sid = info["joint"]
    assert truth(world, sid)["revs"] != 0
    drv.settle(0.2)
    assert drv.cmd(f"c1 torque on {sid}") == "OK"
    assert any(f"joint {sid}" in m and "hidden turn count" in m for m in drv.log), drv.log
    t0 = truth(world, sid)["phys"]
    drv.settle(0.6)
    t = truth(world, sid)
    assert t["revs"] == 0
    assert abs(t["phys"] - t0) < 24  # the #5324 author's runaway threshold


def test_gripper_step_measured_from_previous_goal(rig):
    """Gripper (step_ref=goal): closing on an object leaves present far behind the goal, which must not block the
    next grasp goal (sleeper-agent request). Each command still moves the goal at most max_step."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 6") == "OK"
    p = drv.joints()[6]["present"]
    assert world(cmd="jam", id=6, dir=1, gap=10)["ok"]  # the jaw meets the object almost at once
    assert drv.cmd(f"c1 goal 6={p + 300}") == "OK"
    drv.settle(0.2)
    assert drv.joints()[6]["present"] < p + 100  # blocked: present lags the goal
    r = drv.cmd(f"c1 goal 6={p + 600}")  # 600 from present, 300 from the previous goal
    assert r == "OK", r
    r = drv.cmd(f"c1 goal 6={p}")  # 600 from the previous goal
    assert r.startswith("ERR ERANGE GOAL_STEP") and "previous goal" in r, r


def test_arm_joint_step_still_measured_from_present(rig):
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 2") == "OK"
    p = drv.joints()[2]["present"]
    assert world(cmd="jam", id=2, dir=1, gap=10)["ok"]
    assert drv.cmd(f"c1 goal 2={p + 300}") == "OK"
    drv.settle(0.2)
    r = drv.cmd(f"c1 goal 2={p + 600}")
    assert r.startswith("ERR ERANGE GOAL_STEP") and "present" in r, r


@pytest.mark.parametrize("line", [
    "goal 2=4294969396",      # 2^32 + 2100: used to be truncated to 2100 and accepted
    "goal 2=2100abc",         # trailing bytes used to be ignored
    "goal 2=",                # empty number
    "goal 2=99999999999999999999",
    "goaldeg 1=1e9",          # used to be undefined behaviour (double -> int overflow); found by fuzz_arm
    "goaldeg 1=nan",
    "goaldeg 1=5deg",
    "claim 99999999999",
    "claim -5",
    "claim 200 bogus",
    "goaldeg 1=0x10",         # strtod reads hex floats: was accepted as 16 degrees; found by fuzz_arm malformed
    "goaldeg 1=inf",
    "torque on ,",            # a joint list naming no joint
    "torque off all now",     # stray words after a complete command
    "claim 200 hold x",
    "clear 1 extra",
    "goal",                   # no joint at all
])
def test_text_api_rejects_malformed_numbers(rig, line):
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    before = {j: truth(world, j)["target"] for j in (1, 2)}
    r = drv.cmd("c1 " + line)
    assert r.startswith("ERR EINVAL BAD_ARG"), (line, r)
    drv.settle(0.1)
    assert {j: truth(world, j)["target"] for j in (1, 2)} == before


def test_text_api_valid_forms_still_work(rig):
    drv, world = rig
    assert drv.cmd("c1 claim 500 hold") == "OK"
    assert drv.cmd("c1 torque on all") == "OK"
    p = drv.joints()[2]["present"]
    assert drv.cmd(f"c1 goal shoulder_lift={p + 20}") == "OK"
    assert drv.cmd(f"c1 goal 2={p}") == "OK"
    assert drv.cmd("c1 goaldeg 1=-0.5") == "OK"
    assert drv.cmd("c1 release") == "OK"
    assert drv.cmd("c2 claim 0") == "OK"


def test_oversized_line_refused_whole(rig):
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 2") == "OK"
    p = drv.joints()[2]["present"]
    before = truth(world, 2)["target"]
    # over 511 bytes: refused whole, never cut and executed
    r = drv.cmd("c1 goal " + ("2=%d " % (p + 10)) * 100 + "2=%d" % (p + 300))
    assert r.startswith("ERR E2BIG"), r
    assert drv.cmd("c1 hb") == "OK"  # the next line is parsed normally
    drv.settle(0.1)
    assert truth(world, 2)["target"] == before


def test_long_line_under_limit_is_parsed_whole(rig):
    """300..511 bytes: parsed in full (a 256-byte copy used to truncate it and execute the cut-off line)."""
    drv, world = rig
    assert drv.cmd("c1 claim 500") == "OK"
    assert drv.cmd("c1 torque on 2") == "OK"
    p = drv.joints()[2]["present"]
    line = "goal " + ("2=%d " % (p + 10)) * 60 + "2=%d" % (p + 20)
    assert 300 < len(line) < 511
    assert drv.cmd("c1 " + line) == "OK"
    drv.settle(0.1)
    assert truth(world, 2)["target"] == p + 20  # the last value, not a truncated one


@pytest.mark.parametrize("line", ["xyz", "torque xyz", "goal", "goal 2=21x", "GOAL 2=2100"])
def test_malformed_line_does_not_take_control(rig, line):
    """A malformed line used to take the implicit one-shot claim before it was parsed: the sender became the
    controller (and other clients got EBUSY) even though its line was refused. Now it is refused with EINVAL and
    changes nothing, whether or not someone else holds the arm."""
    drv, world = rig
    r = drv.cmd("c2 " + line)
    assert r.startswith("ERR EINVAL BAD_ARG"), r
    assert drv.block("status")[0].split()[5] == "controller=0"
    assert drv.cmd("c1 claim 500") == "OK"  # nobody was left holding the arm
    r = drv.cmd("c2 " + line)
    assert r.startswith("ERR EINVAL BAD_ARG"), r  # EINVAL even while c1 holds the arm, not EBUSY
