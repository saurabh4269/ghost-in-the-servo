#!/usr/bin/env python3
"""Per-fault scoreboard for the demo film, generated from a run summary (never typed by hand).
usage: demo/scoreboard.py [results/qemu-latest.txt]"""
import re, sys

ROWS = [("hidden_turn", "hidden turn    #5324"), ("goal_torque_off", "torque re-on   #3585"),
        ("stall", "stalled joint  #5372"), ("stall_push", "still pushing  #5372")]


def load(path):
    """-> [(label, missed, n_stock, caught, n_driver)] in ROWS order. 'missed' = trials where the stock client let
    the unsafe state happen; 'caught' = trials where the driver kept it safe. Exits if a row is missing."""
    got = {}
    for line in open(path):
        m = re.match(r"(\w+)\s+(unguarded|guarded)\s+unsafe (\d+)/(\d+)", line)
        if m:
            got[(m.group(1), m.group(2))] = (int(m.group(3)), int(m.group(4)))
    out = []
    for key, label in ROWS:
        u, g = got.get((key, "unguarded")), got.get((key, "guarded"))
        if not u or not g:
            sys.exit(f"missing {key} in {path}")
        out.append((label, u[0], u[1], g[1] - g[0], g[1]))
    return out


def main(path):
    print(f"{'FAULT':24s} {'STOCK LEROBOT':18s} /dev/sts3215")
    for label, missed, nu, caught, ng in load(path):
        print(f"{label:24s} missed {missed:>2d}/{nu:<2d}       caught {caught:>2d}/{ng}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results/qemu-latest.txt")
