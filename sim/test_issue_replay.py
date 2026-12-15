"""Check the simulator against the issues, NOT against our driver.

Each test replays the exact host-side sequence a GitHub issue reports, on the raw bus (no driver),
and asserts the behaviour the issue author measured on hardware. Run: python3 -m pytest sim -q
"""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import sts3215_sim as simmod  # noqa: E402
from ftbus import FtBus, LeRobotLike, World  # noqa: E402


@pytest.fixture()
def rig():
    h = simmod.serve(0, 0, seed=1)
    sim, _, bus_srv, world_srv = h
    bus = FtBus(port=bus_srv.server_address[1])
    world = World(port=world_srv.server_address[1])
    yield sim, bus, world
    bus.close()
    world.close()
    simmod.shutdown(h)


ORIG_OFFSET = -1772  # shoulder_lift Homing_Offset in #5324 (comment table, run 1)


def straddle_setup(bus, world, sid=2, start_raw=3192):
    """A joint whose travel includes the raw encoder zero; clean state with the original offset.
    start_raw 3192 with offset -1772 gives homed 868, the run-1 starting point in #5324's comment."""
    world(cmd="geometry", id=sid, hard_lo=2000, hard_hi=6500, phys=start_raw)
    bus.write("Lock", sid, 0)
    bus.write("Homing_Offset", sid, ORIG_OFFSET)
    bus.write("Min_Position_Limit", sid, 700)
    bus.write("Max_Position_Limit", sid, 3400)
    world(cmd="geometry", id=sid, phys=start_raw)  # fresh tracker, like a power-on in this pose


def make_hidden_turn(bus, world, sid=2, up=True):
    """lerobot #5324 steps 1-3: Homing_Offset 0, move by hand through the encoder zero, offset back.
    up: raw 3192 -> 4095 -> 0 -> 775 (comment run 1). down: raw 775 -> 0 -> 4095 -> 3771."""
    if not up:
        straddle_setup(bus, world, sid, start_raw=4096 + 775)
    LeRobotLike(bus).disable_torque([sid])
    bus.write("Homing_Offset", sid, 0)
    world(cmd="hand_move", id=sid, by=(4096 - 3192 + 775) if up else -(775 + 325))
    bus.write("Homing_Offset", sid, ORIG_OFFSET)


# ------------------------------------------------------------------ #5324

def test_5324_clean_start_normal_equals_extended(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    n, e = bus.present_extended(2)
    assert n == e == 868


def test_5324_crossing_leaves_exactly_one_turn(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world, up=True)
    n, e = bus.present_extended(2)
    # comment table run 1: normal 2548, extended 6644 (+4096); our hand move lands on raw 775 like theirs
    assert (n, e) == (2547, 2547 + 4096)
    assert 700 <= n <= 3400, "normal reading sits inside the recorded range, so a range guard cannot see it"


def test_5324_crossing_down_gives_minus_one_turn(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world, up=False)
    n, e = bus.present_extended(2)
    assert e == n - 4096


def test_5324_rewriting_offset_and_limits_does_not_clear(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world)
    bus.write("Homing_Offset", 2, ORIG_OFFSET)
    bus.write("Min_Position_Limit", 2, 700)
    bus.write("Max_Position_Limit", 2, 3400)
    n, e = bus.present_extended(2)
    assert e - n == 4096


def test_5324_count_kept_with_phase_bit4_clear(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    assert bus.read("Phase", 2) & 0x10 == 0
    make_hidden_turn(bus, world)
    assert bus.read("Phase", 2) & 0x10 == 0
    n, e = bus.present_extended(2)
    assert e - n == 4096


def test_5324_reset_0x0A_clears_and_keeps_registers(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world)
    before = {r: bus.read(r, 2) for r in ("Homing_Offset", "Min_Position_Limit", "Max_Position_Limit",
                                          "Phase", "Lock", "Torque_Enable")}
    bus.reset_turns(2)
    n, e = bus.present_extended(2)
    assert n == e
    after = {r: bus.read(r, 2) for r in before}
    assert after == before


@pytest.mark.parametrize("lock", [0, 1])
def test_5324_mode_roundtrip_clears(rig, lock):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world)
    eeprom_before = sim.eeprom_writes
    if lock:
        bus.write("Lock", 2, 1)
    bus.write("Operating_Mode", 2, 1)
    time.sleep(0.4)
    # in velocity mode Present_Position is the raw angle: no offset, no turn (comment: 776 = 2548 - 1772)
    assert bus.read("Present_Position", 2) == (2547 + ORIG_OFFSET) % 4096
    bus.write("Operating_Mode", 2, 0)
    if lock:
        bus.write("Lock", 2, 0)
    time.sleep(0.05)
    n, e = bus.present_extended(2)
    assert n == e == 2547
    assert bus.read("Homing_Offset", 2) == ORIG_OFFSET
    if lock:
        # with Lock 1 around the mode writes nothing from them reaches EEPROM (the Phase reads/writes and
        # the final Lock=0 write itself may still save, as on the servo)
        assert sim.servos[2].eeprom[33] == 0


def test_5324_power_cycle_clears(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world)
    world(cmd="power_cycle")
    n, e = bus.present_extended(2)
    assert n == e


def first_goal_motion(bus, world, sid, goal, window=0.3):
    LeRobotLike(bus).enable_torque([sid])
    p0 = world(cmd="truth")["joints"][str(sid)]["phys"]
    world(cmd="mark")
    bus.sync_write("Goal_Position", {sid: goal})
    time.sleep(window)
    t = world(cmd="truth")["joints"][str(sid)]
    LeRobotLike(bus).disable_torque([sid])
    return abs(t["phys"] - p0), t["max_load"]


def test_5324_first_goal_runs_away_with_retained_turn(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world)
    n, _ = bus.present_extended(2)
    moved, load = first_goal_motion(bus, world, 2, n - 4)  # "a goal four ticks from the current position"
    assert moved > 24, f"moved only {moved}"   # the issue's harness cut torque at a 24-tick stop
    assert load >= 500                          # load rose 56 -> 508 in the issue


def test_5324_same_goal_holds_in_clean_state(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    n, _ = bus.present_extended(2)
    moved, load = first_goal_motion(bus, world, 2, n - 1)
    assert moved < 4 and load < 200


def test_5324_same_goal_holds_after_reset(rig):
    sim, bus, world = rig
    straddle_setup(bus, world)
    make_hidden_turn(bus, world)
    bus.reset_turns(2)
    n, _ = bus.present_extended(2)
    moved, load = first_goal_motion(bus, world, 2, n)
    assert moved < 4


# ------------------------------------------------------------------ #3585

def setup_3585(bus, world, retained_turn):
    world(cmd="geometry", id=2, hard_lo=-1000, hard_hi=7000, phys=228 + (4096 if retained_turn else 0))
    bus.write("Homing_Offset", 2, 0)
    bus.write("Min_Position_Limit", 2, 2045)
    bus.write("Max_Position_Limit", 2, 3919)
    world(cmd="geometry", id=2, phys=228)
    if retained_turn:
        bus.write("Homing_Offset", 2, 0)
        world(cmd="hand_move", id=2, by=4096)  # one turn past the wrap with torque off


@pytest.mark.parametrize("retained_turn", [True, False])
def test_3585_testA_goal_equals_present_re_enables_torque_and_moves(rig, retained_turn):
    sim, bus, world = rig
    setup_3585(bus, world, retained_turn)
    lr = LeRobotLike(bus)
    lr.disable_torque([2])
    present = bus.read("Present_Position", 2)
    assert present == 228
    p0 = world(cmd="truth")["joints"]["2"]["phys"]
    bus.write("Goal_Position", 2, present)
    time.sleep(0.5)
    p1 = world(cmd="truth")["joints"]["2"]["phys"]
    assert bus.read("Goal_Position", 2) == 228, "register keeps the host's value"
    assert bus.read("Torque_Enable", 2) == 1, "firmware set it; the host never enabled torque"
    assert abs(p1 - p0) > 400
    if retained_turn:
        # moving down from 228+4096 toward 2045 crosses the encoder seam: Present jumps across 0/4095
        assert p1 < 4096 < p0
        assert abs(bus.read("Present_Position", 2) - present) > 2000


def test_3585_testB_torque_enable_alone_does_not_move(rig):
    sim, bus, world = rig
    setup_3585(bus, world, retained_turn=False)
    LeRobotLike(bus).disable_torque([2])
    p0 = world(cmd="truth")["joints"]["2"]["phys"]
    bus.write("Torque_Enable", 2, 1)
    time.sleep(0.5)
    assert abs(world(cmd="truth")["joints"]["2"]["phys"] - p0) < 3


def test_3585_in_range_goal_equals_present_enables_torque_without_motion(rig):
    """satokazu1957's comment: Goal=Present inside the limits -> Torque_Enable 1, no movement;
    after a power cycle Torque_Enable 0 and Goal_Position 0."""
    sim, bus, world = rig
    world(cmd="geometry", id=5, phys=1167)
    assert bus.read("Torque_Enable", 5) == 0
    p = bus.read("Present_Position", 5)
    bus.write("Goal_Position", 5, p)
    time.sleep(0.2)
    assert bus.read("Torque_Enable", 5) == 1
    assert abs(bus.read("Present_Position", 5) - p) <= 1
    world(cmd="power_cycle")
    assert bus.read("Torque_Enable", 5) == 0
    assert bus.read("Goal_Position", 5) == 0


# ------------------------------------------------------------------ #5372 and other servo facts

def test_5372_jammed_joint_holds_high_load_until_firmware_protection(rig):
    sim, bus, world = rig
    lr = LeRobotLike(bus)
    # shorten Protection_Time (reg 35) so the test is quick: 20 x10 ticks
    bus.write_raw(5, 35, [20])
    lr.enable_torque([5])
    world(cmd="jam", id=5, dir=1, gap=30)
    p = bus.read("Present_Position", 5)
    world(cmd="mark")
    bus.sync_write("Goal_Position", {5: p + 300})
    time.sleep(0.8)
    t = world(cmd="truth")["joints"]["5"]
    assert t["max_load"] >= 900 and t["jammed"]
    time.sleep(1.2)  # past 200 ticks at the calibrated tick rate
    t = world(cmd="truth")["joints"]["5"]
    assert t["status"] & 0x20, "stall bit set"
    assert 150 <= abs(t["load"]) <= 200, "output clamped to Protective_Torque*10 but still pushing"
    assert t["torque"] == 1


def test_gripper_squeeze_peaks_near_50_then_20(rig):
    """bluvtx09 (#5372): gripper Max_Torque_Limit 500 / Overload_Torque 25 peaked near 50 % then ~20 %."""
    sim, bus, world = rig
    world(cmd="power_cycle")  # Torque_Limit picks up Max_Torque_Limit 500
    bus.write_raw(6, 35, [20])
    assert bus.read("Torque_Limit", 6) == 500
    LeRobotLike(bus).enable_torque([6])
    world(cmd="jam", id=6, dir=1, gap=20)
    p = bus.read("Present_Position", 6)
    world(cmd="mark")
    bus.sync_write("Goal_Position", {6: p + 400})
    time.sleep(2.5)
    t = world(cmd="truth")["joints"]["6"]
    assert 450 <= t["max_load"] <= 500
    assert abs(t["load"]) <= 200


def test_register48_resets_to_max_on_power_cycle(rig):
    sim, bus, world = rig
    bus.write("Torque_Limit", 3, 300)
    assert bus.read("Torque_Limit", 3) == 300
    world(cmd="power_cycle")
    assert bus.read("Torque_Limit", 3) == bus.read("Max_Torque_Limit", 3) == 1000


def test_lock_register_writable_by_anyone(rig):
    sim, bus, world = rig
    bus.write("Lock", 1, 0)
    assert bus.read("Lock", 1) == 0
    bus.write("Lock", 1, 1)
    assert bus.read("Lock", 1) == 1


def test_eeprom_persists_only_with_lock0(rig):
    sim, bus, world = rig
    bus.write("Lock", 3, 1)
    bus.write("Min_Position_Limit", 3, 1234)
    world(cmd="power_cycle")
    assert bus.read("Min_Position_Limit", 3) != 1234
    bus.write("Lock", 3, 0)
    bus.write("Min_Position_Limit", 3, 1234)
    world(cmd="power_cycle")
    assert bus.read("Min_Position_Limit", 3) == 1234


def test_protocol_sync_read_order_and_bad_checksum(rig):
    sim, bus, world = rig
    assert set(bus.sync_read("Present_Position", [1, 2, 3, 4, 5, 6])) == {1, 2, 3, 4, 5, 6}
    bus.s.sendall(b"\xff\xff\x01\x02\x01\x00")  # PING with a wrong checksum: dropped silently
    with pytest.raises(TimeoutError):
        bus._recv_status()
    assert bus.ping(1)[0] == 1
    bus.s.sendall(b"\xff\xff\x01\x04\x02\x60\x02" + bytes([(~(1 + 4 + 2 + 0x60 + 2)) & 0xFF]))
    with pytest.raises(TimeoutError):
        bus._recv_status()  # READ above address 86: no reply
