"""Fuzz the driver core's text-API parser and devctl entry points (tests/c/fuzz_arm.c, built with ASan + UBSan)
against the simulator. The fuzzer checks the invariants after every call; this test runs it over several seeds.

`make test` runs seeds 1-4 at 4000 iterations. A longer run over more seeds:
    FUZZ_SEEDS=101-108 FUZZ_ITERS=8000 .venv/bin/python -m pytest tests/test_fuzz.py -q
(record: tests/fuzz-extended.txt)."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sts3215_sim as simmod  # noqa: E402
from ftbus import World  # noqa: E402
from test_driver_edges import free_port_pair  # noqa: E402

EXE = os.path.join(ROOT, "build", "host", "fuzz_arm")
CFG = os.path.join(ROOT, "config", "so101.cfg")
SCENARIOS = ["clean", "hidden_turn", "goal_torque_off", "stall", "stall_push"]
ITERS = os.environ.get("FUZZ_ITERS", "4000")


def _cases():
    spec = os.environ.get("FUZZ_SEEDS")
    if not spec:
        return [(1, "clean"), (2, "hidden_turn"), (3, "goal_torque_off"), (4, "stall")]
    lo, _, hi = spec.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    return [(s, SCENARIOS[i % len(SCENARIOS)]) for i, s in enumerate(seeds)]


@pytest.mark.skipif(not os.path.exists(EXE), reason="run `make host` first")
@pytest.mark.parametrize("seed,scenario", _cases())
def test_fuzz_driver_core(seed, scenario):
    port = free_port_pair()
    h = simmod.serve(port, port + 1, seed=seed)
    try:
        w = World(port=port + 1)
        w(cmd="reset", scenario=scenario, seed=seed)
        w.close()
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0", UBSAN_OPTIONS="print_stacktrace=1")
        p = subprocess.run([EXE, str(port), CFG, ITERS, str(seed)], capture_output=True, text=True, timeout=1200,
                           env=env)
        out = p.stdout + p.stderr
        assert p.returncode == 0 and "fuzz: ok" in out, out[-3000:]
        print(f"seed {seed} {scenario}: " + [l for l in out.splitlines() if l.startswith("fuzz:")][-1])
    finally:
        simmod.shutdown(h)


@pytest.mark.skipif(not os.path.exists(EXE), reason="run `make host` first")
@pytest.mark.parametrize("seed", [1, 2])
def test_fuzz_malformed_lines_all_refused(seed):
    """Only invalid lines (random bytes, near-miss commands, bad numbers and joint lists, stray words, lines cut
    inside a token, valid goals followed by one bad token, lines over 511 bytes), sent by the controller and by
    other clients, with and without a controller: every one must get EINVAL / BAD_ARG and change nothing (no claim,
    torque, goal or bus write)."""
    port = free_port_pair()
    h = simmod.serve(port, port + 1, seed=seed)
    try:
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0", UBSAN_OPTIONS="print_stacktrace=1")
        p = subprocess.run([EXE, str(port), CFG, "20000", str(seed), "malformed"], capture_output=True, text=True,
                           timeout=600, env=env)
        out = p.stdout + p.stderr
        assert p.returncode == 0 and "fuzz malformed: ok" in out, out[-3000:]
    finally:
        simmod.shutdown(h)
