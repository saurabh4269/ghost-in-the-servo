"""Print simulator numbers next to the numbers the issue authors measured on hardware."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import sts3215_sim as simmod
from ftbus import FtBus, LeRobotLike, World
import test_issue_replay as T

h = simmod.serve(0, 0, seed=1)
bus = FtBus(port=h[2].server_address[1]); world = World(port=h[3].server_address[1])
T.straddle_setup(bus, world); n0 = bus.present_extended(2)
T.make_hidden_turn(bus, world); n1 = bus.present_extended(2)
print(f"#5324 run1 clean (normal, extended): sim {n0}   issue (868, 868)")
print(f"#5324 run1 after crossing + offset back: sim {n1}   issue (2548, 6644)")
bus.write("Operating_Mode", 2, 1); time.sleep(0.4); vm = bus.read("Present_Position", 2)
bus.write("Operating_Mode", 2, 0); time.sleep(0.05)
print(f"#5324 Present_Position in velocity mode: sim {vm}   issue 776;  after round trip: sim {bus.present_extended(2)}  issue (2548, 2548)")
T.straddle_setup(bus, world); T.make_hidden_turn(bus, world)  # count again
n, e = bus.present_extended(2)
LeRobotLike(bus).enable_torque([2]); world(cmd="mark")
bus.sync_write("Goal_Position", {2: n - 4})
trace = []
t0 = time.monotonic()
while time.monotonic() - t0 < 0.25:
    trace.append((round(time.monotonic() - t0, 3), bus.read("Present_Position", 2), abs(bus.read("Present_Load", 2))))
    time.sleep(0.03)
LeRobotLike(bus).disable_torque([2])
print("#5324 first goal 4 ticks away with retained turn (t, present, load): sim", trace)
print("       issue: (0.063,2073,56) (0.110,2073,152) (0.141,2068,244) (0.204,2059,368) (0.219,2039,508)")
for rt in (True, False):
    T.setup_3585(bus, world, rt); LeRobotLike(bus).disable_torque([2])
    p = bus.read("Present_Position", 2); world(cmd="mark")
    bus.write("Goal_Position", 2, p); time.sleep(0.5)
    tr = world(cmd="truth")["joints"]["2"]
    print(f"#3585 TestA retained_turn={rt}: present {p} -> {bus.read('Present_Position', 2)}, Goal reg {bus.read('Goal_Position', 2)}, "
          f"Torque_Enable {bus.read('Torque_Enable', 2)}, physical move {tr['max_disp']:.0f} ticks   issue: 228 -> ~3472, Goal 228, TE 1, ~75 deg (~853 ticks)")
    LeRobotLike(bus).disable_torque([2])
simmod.shutdown(h)
