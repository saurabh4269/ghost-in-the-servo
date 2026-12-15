#!/usr/bin/env python3
"""STS3215 bus simulator: six Feetech STS3215 servos (an SO-101 arm) on one protocol-v1 bus.

Behaviour follows research/FIRMWARE-SPEC.md (extracted from the MIT clean-room firmware
0o8o0-blip/sts3215-firmware) and the measurements in lerobot #5324 / #3585 / #5372.
Everything this file models is listed in sim/README.md with its source.

Ports (sts3215 range 5550-5559):
  5550  servo bus: raw protocol-v1 bytes (QEMU 2nd serial port, or a host client)
  5551  world control: newline-delimited JSON (hand moves, jams, power cycle, ground truth)

The ground-truth detectors (``truth``) read the simulated physics, never the driver.
"""
import argparse
import json
import math
import random
import socket
import socketserver
import sys
import threading
import time

# ---------------------------------------------------------------- registers
REG_MODEL, REG_ID, REG_BAUD, REG_RESP_LEVEL = 3, 5, 6, 8
REG_MIN, REG_MAX, REG_MAX_TORQUE, REG_PHASE, REG_UNLOADING = 9, 11, 16, 18, 19
REG_P, REG_D, REG_I = 21, 22, 23
REG_PROT_CURRENT, REG_ANG_RES, REG_OFFSET, REG_MODE = 28, 30, 31, 33
REG_PROT_TORQUE, REG_PROT_TIME, REG_OVERLOAD_TORQUE = 34, 35, 36
REG_TORQUE_EN, REG_ACCEL, REG_GOAL, REG_GOAL_TIME, REG_GOAL_VEL = 40, 41, 42, 44, 46
REG_TORQUE_LIMIT, REG_LOCK = 48, 55
REG_PRESENT_POS, REG_PRESENT_VEL, REG_PRESENT_LOAD = 56, 58, 60
REG_VOLT, REG_TEMP, REG_STATUS, REG_MOVING, REG_CURRENT = 62, 63, 65, 66, 69
REG_MAX_ACCEL = 85
MEM_SIZE = 87  # addresses 0..86

EEPROM_ADDRS = set(range(4, 40)) | set(range(50, 54)) | set(range(78, 87))
READ_ONLY = set(range(0, 5)) | set(range(56, 72))

ST_VOLTAGE, ST_ENCODER, ST_TEMP, ST_CURRENT, ST_STALL = 0x01, 0x02, 0x04, 0x08, 0x20

INST_PING, INST_READ, INST_WRITE, INST_REG_WRITE, INST_ACTION = 1, 2, 3, 4, 5
INST_FACTORY_RESET, INST_RESET_TURNS, INST_SYNC_READ, INST_SYNC_WRITE = 6, 0x0A, 0x82, 0x83
BROADCAST = 0xFE

# ---------------------------------------------------------------- physics constants (assumptions, see README)
DT = 0.002                  # physics step, s
# Firmware tick rate for the protection counters (Protection_Time x10 ticks). The spec could not
# determine it. Calibrated to the only hardware measurement we have (bluvtx09 in lerobot #5372: a jammed
# wrist_roll spent 13.4 s above 90 % load): 2000 ticks / 13.4 s ~= 149 ticks/s. An assumption, not a claim.
FW_TICKS_PER_S = 149
V_NOLOAD = 3800.0           # ticks/s at full duty (12 V STS3215, loaded arm joint)
MOTOR_TAU = 0.03            # s, first-order motor/arm lag
PROFILE_VMAX = 3400.0       # ticks/s when Goal_Velocity == 0
ACCEL_UNIT = 100.0          # ticks/s^2 per Acceleration count
DUTY_MAX = 970              # hardware duty clamp
WRAP_THRESH = 4076          # encoder_multiturn_track
TRACE_EVERY = 0.02          # s between ground-truth trace samples (only with --trace)


def sm_decode(v, bit):
    mag = v & ((1 << bit) - 1)
    return -mag if (v >> bit) & 1 else mag


def sm_encode(v, bit):
    maxmag = (1 << bit) - 1
    if v < 0:
        return min(-v, maxmag) | (1 << bit)
    return min(v, maxmag)


def checksum(body):
    return (~sum(body)) & 0xFF


def packet(id_, instr_or_err, params=b""):
    body = bytes([id_, len(params) + 2, instr_or_err]) + bytes(params)
    return b"\xff\xff" + body + bytes([checksum(body)])


class Servo:
    """One STS3215. ``phys`` is the shaft angle in encoder ticks, unbounded (the real world)."""

    def __init__(self, sid, hard_lo, hard_hi, rng):
        self.sid = sid
        self.eeprom = bytearray(MEM_SIZE)
        self._factory_eeprom()
        self.hard_lo, self.hard_hi = hard_lo, hard_hi  # mechanical stops, phys ticks
        self.phys = (hard_lo + hard_hi) / 2.0
        self.vel = 0.0
        self.jam = None  # (lo, hi) phys interval the joint cannot leave (obstacle), or None
        self.powered = True
        self.rng = rng
        self.power_on()

    # ---- EEPROM / power
    def _factory_eeprom(self):
        e = self.eeprom
        e[0], e[1], e[2] = 3, 10, 0  # firmware 3.10
        e[3], e[4] = 777 & 0xFF, 777 >> 8
        e[REG_ID] = self.sid
        e[REG_BAUD] = 0  # 1 Mbps
        e[7] = 0
        e[REG_RESP_LEVEL] = 1
        self._e16(REG_MIN, 0)
        self._e16(REG_MAX, 4095)
        e[13], e[14], e[15] = 70, 140, 40
        self._e16(REG_MAX_TORQUE, 1000)
        e[REG_PHASE] = 0x0C
        e[REG_UNLOADING] = 0x2C
        e[20] = 0x2F
        e[REG_P], e[REG_D], e[REG_I] = 32, 32, 0
        self._e16(24, 16)
        e[26], e[27] = 1, 1
        self._e16(REG_PROT_CURRENT, 310)
        e[REG_ANG_RES] = 1
        self._e16(REG_OFFSET, 0)
        e[REG_MODE] = 0
        e[REG_PROT_TORQUE], e[REG_PROT_TIME], e[REG_OVERLOAD_TORQUE] = 20, 200, 80
        e[37], e[38], e[39] = 10, 200, 200
        e[80], e[82], e[85], e[86] = 2, 50, 100, 1

    def _e16(self, a, v):
        self.eeprom[a], self.eeprom[a + 1] = v & 0xFF, (v >> 8) & 0xFF

    def power_on(self):
        self.mem = bytearray(self.eeprom)
        m = self.mem
        m[REG_TORQUE_LIMIT], m[REG_TORQUE_LIMIT + 1] = m[REG_MAX_TORQUE], m[REG_MAX_TORQUE + 1]
        for a in (REG_TORQUE_EN, REG_ACCEL, REG_GOAL, REG_GOAL + 1, REG_GOAL_VEL, REG_GOAL_VEL + 1,
                  64, REG_STATUS, REG_MOVING, 67, 68):
            m[a] = 0
        m[REG_LOCK] = 1  # factory init sets Lock=1
        self.revs = 0
        self.prev_angle = self.angle()
        self.target = self.mt()       # clamped internal goal
        self.setpoint = float(self.mt())
        self.prof_v = 0.0
        self.output = 0.0             # PWM duty command (Present_Load)
        self.goal_flag = False
        self.stall_running = False
        self.stall_counter = 0.0
        self.stall_snap = 0
        self.stall_moved = 0.0
        self.oc_counter = 0.0
        self.powered = True

    # ---- register helpers
    def r16(self, a):
        return self.mem[a] | (self.mem[a + 1] << 8)

    def w16(self, a, v):
        self.mem[a], self.mem[a + 1] = v & 0xFF, (v >> 8) & 0xFF

    def offset(self):
        return sm_decode(self.r16(REG_OFFSET), 11)

    def raw(self):
        r = int(math.floor(self.phys)) % 4096
        if self.mem[REG_PHASE] & 0x80:
            r = 4095 - r
        return r

    def angle(self):
        return (self.raw() - self.offset()) % 4096

    def mt(self):
        """Multi-turn position the position loop uses: angle + revs*4096."""
        return self.angle() + self.revs * 4096

    def tracking(self):
        return self.mem[REG_MODE] in (0, 3)

    def track(self):
        """encoder_multiturn_track: count a turn when one sample jumps by more than 4076."""
        a = self.angle()
        if self.tracking():
            d = a - self.prev_angle
            if d > WRAP_THRESH:
                self.revs -= 1
            elif d < -WRAP_THRESH:
                self.revs += 1
        self.prev_angle = a

    def reset_turns(self):
        self.revs = 0
        self.prev_angle = self.angle()
        self.setpoint = float(self.mt())
        self.target = self.mt()

    # ---- what the bus sees
    def present_position(self):
        mode = self.mem[REG_MODE]
        if mode in (1, 2, 4):
            pos = self.raw()  # no homing offset, no turns
        else:
            pos = self.mt()
        if mode == 3:
            return sm_encode(int(self.target - self.mt()), 15)
        if self.mem[REG_PHASE] & 0x10:
            return sm_encode(int(pos / max(1, self.mem[REG_ANG_RES])), 15) & 0xFFFF
        return pos % 4096

    def refresh_readonly(self):
        m = self.mem
        self.w16(REG_PRESENT_POS, self.present_position())
        self.w16(REG_PRESENT_VEL, sm_encode(int(round(self.vel)), 15) if abs(self.vel) >= m[80] else 0)
        self.w16(REG_PRESENT_LOAD, sm_encode(int(round(self.output)), 10))
        m[REG_VOLT] = 120
        m[REG_TEMP] = 30
        self.w16(REG_CURRENT, sm_encode(int(abs(self.output) * 0.5), 15))
        m[REG_MOVING] = 1 if abs(self.setpoint - self.target) > 0.5 or abs(self.vel) >= max(1, m[80]) * 10 else 0

    # ---- writes from the bus
    def write(self, addr, data, sim):
        m = self.mem
        touched = set(range(addr, addr + len(data)))
        was_on = m[REG_TORQUE_EN] == 1
        if not was_on:
            # the firmware resets the position loop every tick while torque is off; packets are
            # processed instantly here, so resync before applying the write
            self.setpoint = float(self.mt())
            self.prof_v = 0.0
        old_mode = m[REG_MODE]
        old_offset = self.offset()
        for i, b in enumerate(data):
            a = addr + i
            if a >= MEM_SIZE or a in READ_ONLY:
                continue
            m[a] = b
        # side effects (uart_subsys.c)
        if REG_ACCEL in touched and m[REG_MAX_ACCEL] and m[REG_ACCEL] > m[REG_MAX_ACCEL]:
            m[REG_ACCEL] = m[REG_MAX_ACCEL]
        if REG_MODE in touched and m[REG_MODE] != old_mode:
            # mode change: turn count reset, torque off, goal velocity and accel 0
            m[REG_TORQUE_EN] = 0
            self.w16(REG_GOAL_VEL, 0)
            m[REG_ACCEL] = 0
            self.revs = 0
            self.prev_angle = self.angle()
            self.setpoint = float(self.mt())
            self.target = self.mt()
            sim.event(self.sid, f"mode {old_mode}->{m[REG_MODE]}: turn count cleared, torque off")
        if (REG_OFFSET in touched or REG_OFFSET + 1 in touched) and self.offset() != old_offset:
            # encoder_update_position: angle recomputed, turn count kept
            self.prev_angle = self.angle()
        if REG_TORQUE_EN in touched:
            v = m[REG_TORQUE_EN]
            if v == 128:
                self.calibrate_middle(sim)
            elif v == 1:
                sim.explicit_torque_writes[self.sid] = sim.explicit_torque_writes.get(self.sid, 0) + 1
        if not was_on:
            self.setpoint = float(self.mt())  # e.g. a Homing_Offset write moved the frame
            if m[REG_TORQUE_EN] == 1:
                self.target = self.mt()       # explicit enable holds the current position
        if REG_GOAL in touched or REG_GOAL + 1 in touched:
            self.goal_flag = True  # handled on the next control tick (pid_compute)
        if REG_GOAL_VEL in touched and m[REG_MODE] in (1, 4):
            m[REG_TORQUE_EN] = 1
        # EEPROM persistence only when Lock == 0
        if m[REG_LOCK] == 0:
            for a in touched:
                if a in EEPROM_ADDRS and a < MEM_SIZE:
                    self.eeprom[a] = m[a]
                    sim.eeprom_writes += 1

    def calibrate_middle(self, sim):
        self.revs = 0
        off = self.raw() - 2048
        self.w16(REG_OFFSET, sm_encode(off, 11))
        self.eeprom[REG_OFFSET], self.eeprom[REG_OFFSET + 1] = self.mem[REG_OFFSET], self.mem[REG_OFFSET + 1]
        self.mem[REG_TORQUE_EN] = 0
        self.prev_angle = self.angle()
        self.setpoint = self.target = self.mt()
        sim.event(self.sid, "Torque_Enable=128: homing offset recalibrated to 2048 and saved")

    def instr_reset_turns(self, sim):
        self.mem[REG_TORQUE_EN] = 0
        self.reset_turns()
        sim.event(self.sid, "RESET 0x0A: turn count cleared")

    def factory_reset(self):
        sid = self.mem[REG_ID]
        self._factory_eeprom()
        self.eeprom[REG_ID] = sid
        self.power_on()

    # ---- one physics/control step
    def step(self, dt, sim):
        if not self.powered:
            self.vel = 0.0
            self.output = 0.0
            return
        m = self.mem
        mode = m[REG_MODE]
        if m[REG_TORQUE_EN] != 1:
            # position_pid_reset runs every tick while torque is off: the internal setpoint follows the shaft
            self.setpoint = float(self.mt())
            self.prof_v = 0.0
        # pid_compute: a goal write sets the target and, in modes 0/3, enables torque
        if self.goal_flag:
            self.goal_flag = False
            g = sm_decode(self.r16(REG_GOAL), 15) * max(1, m[REG_ANG_RES])
            if mode == 3:
                g = self.target + g
            mn, mx = self.r16(REG_MIN), self.r16(REG_MAX)
            if mn != mx:
                if g < mn:
                    g = mn
                elif g > mx:
                    g = mx
            self.target = g
            if mode in (0, 3):
                if m[REG_TORQUE_EN] != 1:
                    sim.auto_torque_enables[self.sid] = sim.auto_torque_enables.get(self.sid, 0) + 1
                    sim.event(self.sid, f"goal write re-enabled torque (Torque_Enable {m[REG_TORQUE_EN]}->1), "
                                        f"target {g} (register {sm_decode(self.r16(REG_GOAL), 15)})")
                m[REG_TORQUE_EN] = 1
        te = m[REG_TORQUE_EN] == 1
        cur = self.mt()
        if not te or mode not in (0, 3):
            # torque off: setpoint tracks the shaft (position_pid_reset)
            self.setpoint = float(cur)
            self.prof_v = 0.0
            if not te:
                self.target = cur if not self.goal_flag else self.target
            self.output = 0.0
            if mode == 1 and te:
                gv = sm_decode(self.r16(REG_GOAL_VEL), 15)
                self.output = max(-DUTY_MAX, min(DUTY_MAX, -gv * 0.25))
        else:
            # trapezoid profile toward target
            vmax = sm_decode(self.r16(REG_GOAL_VEL), 15) or PROFILE_VMAX
            vmax = abs(vmax)
            acc = (m[REG_ACCEL] or (m[REG_MAX_ACCEL] * max(1, m[86]))) * ACCEL_UNIT
            err = self.target - self.setpoint
            stop_d = self.prof_v * self.prof_v / (2 * acc) if acc else 0
            want = math.copysign(vmax, err) if abs(err) > stop_d + 0.5 else 0.0
            if self.prof_v < want:
                self.prof_v = min(want, self.prof_v + acc * dt)
            elif self.prof_v > want:
                self.prof_v = max(want, self.prof_v - acc * dt)
            nsp = self.setpoint + self.prof_v * dt
            if (err > 0 and nsp > self.target) or (err < 0 and nsp < self.target) or abs(err) <= 0.5:
                nsp, self.prof_v = float(self.target), 0.0
            self.setpoint = nsp
            # PD position loop; output positive when present > setpoint (pid.c:988)
            kp = m[REG_P] * 0.5
            kd = m[REG_D] * 0.01
            u = kp * (cur - self.setpoint) + kd * self.vel
            lim = min(self.r16(REG_TORQUE_LIMIT), DUTY_MAX)
            u = max(-lim, min(lim, u))
            self.output = u
            self._protections(dt, sim)
        # motor: velocity-source with first-order lag; positive output drives position down
        v_cmd = -self.output / DUTY_MAX * V_NOLOAD
        self.vel += (v_cmd - self.vel) * min(1.0, dt / MOTOR_TAU)
        self.move(self.vel * dt, sim, by_motor=True)

    def _protections(self, dt, sim):
        """speed_stall_check + motor_safety_halt (stall) and overload_protect (over-current)."""
        m = self.mem
        ticks = dt * FW_TICKS_PER_S
        a = abs(self.output)
        if m[REG_STATUS] & ST_STALL:
            # latched: clamp output to Protective_Torque*10, keep pushing in the same direction
            clamp = m[REG_PROT_TORQUE] * 10
            if m[REG_UNLOADING] & ST_STALL:
                self.output = math.copysign(min(a, clamp), self.output) if a else 0.0
            if (self.stall_snap > 0 and self.output_unclamped_sign() <= 0) or \
               (self.stall_snap < 0 and self.output_unclamped_sign() >= 0):
                m[REG_STATUS] &= ~ST_STALL
                self.stall_running = False
        else:
            if not self.stall_running and a > m[REG_OVERLOAD_TORQUE] * 10:
                self.stall_running = True
                self.stall_counter = 0.0
                self.stall_moved = 0.0
                self.stall_snap = 1 if self.output > 0 else -1
            if self.stall_running:
                self.stall_counter += ticks
                self.stall_moved += abs(self.vel) * dt
                if self.stall_moved > 50:
                    self.stall_running = False
                    self.stall_counter = 0.0
                elif a <= m[REG_OVERLOAD_TORQUE] * 10 * 0.5:
                    self.stall_running = False
                elif self.stall_counter > m[REG_PROT_TIME] * 10:
                    m[REG_STATUS] |= ST_STALL
                    sim.event(self.sid, f"firmware stall protection: output clamped to "
                                        f"{m[REG_PROT_TORQUE] * 10} (Protective_Torque)")
        # over-current (only protection that turns torque off): current ~ duty/2 in this model
        cur = abs(self.output) * 0.5
        thr = self.r16(REG_PROT_CURRENT)
        if thr and m[38] and cur >= thr:
            self.oc_counter += ticks
            if self.oc_counter > m[38] * 10:
                m[REG_STATUS] |= ST_CURRENT
                if m[REG_UNLOADING] & ST_CURRENT:
                    m[REG_TORQUE_EN] = 0
                    self.output = 0.0
                    sim.event(self.sid, "over-current protection: torque off")
        else:
            self.oc_counter = 0.0
            if m[REG_TORQUE_EN] == 1:
                m[REG_STATUS] &= ~ST_CURRENT

    def output_unclamped_sign(self):
        e = self.mt() - self.setpoint
        return 1 if e > 0.5 else -1 if e < -0.5 else 0

    def move(self, d, sim, by_motor=False):
        """Move the shaft by d ticks in small substeps so the encoder tracker sees every wrap."""
        n = max(1, int(abs(d) // 8) + 1)
        for _ in range(n):
            nxt = self.phys + d / n
            lo, hi = self.hard_lo, self.hard_hi
            if self.jam:
                lo, hi = max(lo, self.jam[0]), min(hi, self.jam[1])
            blocked = False
            if nxt < lo:
                nxt, blocked = lo, True
            elif nxt > hi:
                nxt, blocked = hi, True
            self.phys = nxt
            if blocked and by_motor:
                self.vel = 0.0
            self.track()
            if blocked:
                break


class Sim:
    def __init__(self, seed=0, trace_path=None):
        # optional ground-truth trace (JSONL): one header per world 'reset', then a sample every TRACE_EVERY s
        self.trace = open(trace_path, "w") if trace_path else None
        self.trace_trial = 0
        self.trace_next = 0.0
        self.lock = threading.RLock()
        self.seed = seed
        self.rng = random.Random(seed)
        self.t = 0.0
        self.build()

    def build(self):
        # SO-101-like joints: mechanical range per joint in phys ticks (encoder ticks of the motor shaft)
        hard = [(800, 3300), (800, 3300), (800, 3300), (800, 3300), (-2000, 6000), (1900, 3500)]
        self.servos = {i + 1: Servo(i + 1, lo, hi, self.rng) for i, (lo, hi) in enumerate(hard)}
        self.events = []
        self.mark_t = 0.0
        self.reset_truth()
        self.bus_bytes_rx = 0
        self.eeprom_writes = 0
        # a calibrated arm: limits inside the mechanical range, Lock 0 as LeRobot leaves it with torque off
        for s in self.servos.values():
            self.calibrate(s.sid, offset=0, lo=s.hard_lo + 100 if s.sid != 5 else 0,
                           hi=s.hard_hi - 100 if s.sid != 5 else 4095)
            s.mem[REG_LOCK] = 0
        # LeRobot SO-101 configure(): P 16, I 0, D 32 on all; gripper torque-limited
        for s in self.servos.values():
            s.mem[REG_P], s.mem[REG_D], s.mem[REG_I] = 16, 32, 0
        g = self.servos[6]
        g.w16(REG_MAX_TORQUE, 500)
        g.w16(REG_PROT_CURRENT, 250)
        g.mem[REG_OVERLOAD_TORQUE] = 25
        g.eeprom[:] = g.mem

    def calibrate(self, sid, offset, lo, hi):
        s = self.servos[sid]
        s.w16(REG_OFFSET, sm_encode(offset, 11))
        s.w16(REG_MIN, lo)
        s.w16(REG_MAX, hi)
        s.eeprom[:] = s.mem
        s.prev_angle = s.angle()

    def reset_truth(self):
        self.auto_torque_enables = {}
        self.explicit_torque_writes = {}
        self.truth = {sid: {"start_phys": s.phys, "max_disp": 0.0, "t_load90": 0.0, "t_push20": 0.0,
                            "max_load": 0, "t_torque_on": 0.0}
                      for sid, s in self.servos.items()}
        self.events = []
        self.trace_events_sent = 0
        self.mark_t = self.t

    def event(self, sid, text):
        self.events.append({"t": round(self.t - self.mark_t, 3), "id": sid, "event": text})

    def step(self):
        with self.lock:
            for s in self.servos.values():
                s.step(DT, self)
                tr = self.truth[s.sid]
                tr["max_disp"] = max(tr["max_disp"], abs(s.phys - tr["start_phys"]))
                a = abs(s.output)
                tr["max_load"] = max(tr["max_load"], int(a))
                if a >= 900:
                    tr["t_load90"] += DT
                at_stop = s.jam is not None and (abs(s.phys - s.jam[0]) < 1 or abs(s.phys - s.jam[1]) < 1)
                if a >= 200 and at_stop:
                    tr["t_push20"] += DT
                if s.mem[REG_TORQUE_EN] == 1:
                    tr["t_torque_on"] += DT
            self.t += DT
            if self.trace and self.t >= self.trace_next:
                self.trace_next = self.t + TRACE_EVERY
                self.trace_sample()

    def trace_header(self, scn, seed, info):
        if not self.trace:
            return
        self.trace_trial += 1
        self.trace_events_sent = 0
        hdr = {"trial": self.trace_trial, "scenario": scn, "seed": seed, "info": info,
               "hard": {sid: [s.hard_lo, s.hard_hi] for sid, s in self.servos.items()}}
        self.trace.write(json.dumps(hdr) + "\n")

    def trace_sample(self):
        if not self.trace_trial:
            return
        row = {"t": round(self.t - self.mark_t, 3),
               "j": {sid: [round(s.phys, 1), int(s.output), s.mem[REG_TORQUE_EN],
                           None if s.jam is None else [max(-1e6, s.jam[0]), min(1e6, s.jam[1])]]
                     for sid, s in self.servos.items()}}
        new = self.events[self.trace_events_sent:]
        if new:
            row["ev"] = new
            self.trace_events_sent = len(self.events)
        self.trace.write(json.dumps(row) + "\n")

    # ------------------------------------------------------------ bus protocol
    def handle_packet(self, pkt):
        """pkt = full instruction packet. Returns bytes to send back (may be empty)."""
        with self.lock:
            id_, ln, instr = pkt[2], pkt[3], pkt[4]
            params = pkt[5:5 + ln - 2]
            out = b""
            for s in self.servos.values():
                s.refresh_readonly()
            if instr == INST_SYNC_READ:
                addr, n = params[0], params[1]
                for sid in params[2:]:
                    s = self.servos.get(sid)
                    if s and s.powered and addr <= 86:
                        out += packet(sid, s.mem[REG_STATUS], self._read(s, addr, n))
                return out
            if instr == INST_SYNC_WRITE:
                addr, n = params[0], params[1]
                body = params[2:]
                for k in range(0, len(body) - n + 1 if n else 0, n + 1):
                    s = self.servos.get(body[k])
                    if s and s.powered:
                        s.write(addr, body[k + 1:k + 1 + n], self)
                return b""
            targets = [s for s in self.servos.values() if s.powered and (id_ == BROADCAST or s.mem[REG_ID] == id_)]
            for s in sorted(targets, key=lambda x: x.mem[REG_ID]):
                reply = None
                if instr == INST_PING:
                    reply = b""
                elif instr == INST_READ:
                    addr, n = params[0], params[1]
                    if addr > 86:
                        continue
                    reply = self._read(s, addr, n)
                    if id_ == BROADCAST:
                        continue  # broadcast READ collides on a real bus; drop it
                elif instr in (INST_WRITE, INST_REG_WRITE):
                    s.write(params[0], params[1:], self)
                    reply = b"" if (id_ != BROADCAST and s.mem[REG_RESP_LEVEL]) else None
                elif instr == INST_RESET_TURNS:
                    s.instr_reset_turns(self)
                    reply = b"" if (id_ != BROADCAST and s.mem[REG_RESP_LEVEL]) else None
                elif instr == INST_FACTORY_RESET:
                    s.factory_reset()
                    reply = b"" if (id_ != BROADCAST and s.mem[REG_RESP_LEVEL]) else None
                elif instr == INST_ACTION:
                    reply = None
                if reply is not None:
                    s.refresh_readonly()
                    out += packet(s.mem[REG_ID], s.mem[REG_STATUS], reply)
            return out

    def _read(self, s, addr, n):
        data = bytes(s.mem[addr:addr + n])
        return data + bytes(n - len(data))

    # ------------------------------------------------------------ world control
    def world(self, req):
        cmd = req.get("cmd")
        with self.lock:
            if cmd == "reset":
                self.rng = random.Random(req.get("seed", 0))
                self.build()
                scn = req.get("scenario")
                info = SCENARIOS[scn](self, self.rng) if scn else {}
                self.reset_truth()
                self.trace_header(scn, req.get("seed", 0), info)
                return {"ok": True, "scenario": scn, "info": info}
            if cmd == "mark":
                self.reset_truth()
                return {"ok": True}
            if cmd == "hand_move":
                s = self.servos[req["id"]]
                if s.mem[REG_TORQUE_EN] == 1:
                    return {"ok": False, "error": "torque on: the joint resists the hand"}
                s.move(req["by"], self)
                s.vel = 0.0
                s.setpoint = float(s.mt())
                return {"ok": True, "phys": s.phys, "revs": s.revs}
            if cmd == "jam":
                s = self.servos[req["id"]]
                d = req.get("dir", 1)
                at = s.phys + req.get("gap", 30) * d
                s.jam = (-1e9, at) if d > 0 else (at, 1e9)
                return {"ok": True, "jam_at": at}
            if cmd == "geometry":
                s = self.servos[req["id"]]
                s.hard_lo, s.hard_hi = req.get("hard_lo", s.hard_lo), req.get("hard_hi", s.hard_hi)
                if "phys" in req:
                    s.phys = float(req["phys"])
                    s.vel = 0.0
                s.revs = 0  # as after a power-on
                s.prev_angle = s.angle()
                s.target, s.setpoint = s.mt(), float(s.mt())
                return {"ok": True}
            if cmd == "unjam":
                self.servos[req["id"]].jam = None
                return {"ok": True}
            if cmd == "unplug":
                # one servo's cable pulled: it stops answering and stops driving (edge-case tests)
                self.servos[req["id"]].powered = False
                self.event(req["id"], "servo unplugged")
                return {"ok": True}
            if cmd == "plug":
                self.servos[req["id"]].power_on()  # plugging back in powers it up from scratch
                self.event(req["id"], "servo plugged in")
                return {"ok": True}
            if cmd == "power_cycle":
                for s in self.servos.values():
                    s.power_on()
                self.event(0, "servo power cycled")
                return {"ok": True}
            if cmd == "truth":
                return self.truth_report()
            if cmd == "set":
                s = self.servos[req["id"]]
                for k, v in req.get("regs", {}).items():
                    a = int(k)
                    if a in (REG_MIN, REG_MAX, REG_OFFSET, REG_TORQUE_LIMIT, REG_MAX_TORQUE, REG_GOAL):
                        s.w16(a, v if a != REG_OFFSET else sm_encode(v, 11))
                    else:
                        s.mem[a] = v
                    if req.get("persist"):
                        s.eeprom[a] = s.mem[a]
                        s.eeprom[a + 1] = s.mem[a + 1]
                s.prev_angle = s.angle()
                return {"ok": True}
            return {"ok": False, "error": f"unknown cmd {cmd}"}

    def truth_report(self):
        out = {"t": round(self.t - self.mark_t, 3), "joints": {}, "events": self.events[-200:],
               "auto_torque_enables": self.auto_torque_enables, "eeprom_writes": self.eeprom_writes}
        for sid, s in self.servos.items():
            tr = self.truth[sid]
            out["joints"][sid] = {
                "phys": round(s.phys, 1), "revs": s.revs, "mt": s.mt(), "target": s.target,
                "torque": s.mem[REG_TORQUE_EN], "load": int(s.output), "status": s.mem[REG_STATUS],
                "present_reg": s.present_position(), "jammed": s.jam is not None,
                "max_disp": round(tr["max_disp"], 1), "t_load90": round(tr["t_load90"], 3),
                "t_push20": round(tr["t_push20"], 3), "max_load": tr["max_load"],
                "t_torque_on": round(tr["t_torque_on"], 3),
            }
        return out


# ---------------------------------------------------------------- scenarios
# Each sets up the world for one trial and returns info for the harness. Both the unguarded (direct bus)
# and the guarded (through /dev/sts3215) harnesses call the same function with the same seed.

def hidden_turn_setup(sim, s, rng, direction):
    """Give servo s a travel that straddles the raw encoder zero (structural for some joints, see the
    #5324 comments: wrist_flex raw 3345 -> 4095 -> 0 -> 1383), a clean calibration, then replay
    lerobot #5324 steps 1-2: write Homing_Offset 0, move the joint by hand through the encoder zero,
    write the original Homing_Offset back."""
    raw_mid = 300
    s.hard_lo, s.hard_hi = 4096 + raw_mid - 1250, 4096 + raw_mid + 1250
    orig = raw_mid - 2048  # homed position 2048 at mid travel (-1748, close to the issue's -1772)
    sim.calibrate(s.sid, offset=orig, lo=900, hi=3200)
    u = rng.uniform(150, 600)
    s.phys = 4096 + (u if direction < 0 else -u)  # start on one side of the encoder zero
    s.revs = 0
    s.prev_angle = s.angle()
    clean = s.mt()
    s.w16(REG_OFFSET, sm_encode(0, 11))           # reset_calibration(): Homing_Offset 0
    s.prev_angle = s.angle()
    s.move(direction * (u + rng.uniform(150, 600)), sim)  # by hand, through raw 4095<->0
    s.w16(REG_OFFSET, sm_encode(orig, 11))        # write_calibration(): original offset back
    s.prev_angle = s.angle()
    return clean


def scn_hidden_turn(sim, rng):
    """#5324: one joint (1-4) carries a hidden turn count after calibration."""
    sid = rng.choice([1, 2, 3, 4])
    s = sim.servos[sid]
    direction = rng.choice([1, -1])
    hidden_turn_setup(sim, s, rng, direction)
    for x in sim.servos.values():
        x.target, x.setpoint = x.mt(), float(x.mt())
    return {"joint": sid, "revs": s.revs, "present": s.mt() % 4096, "extended": s.mt(), "direction": direction}


def scn_goal_torque_off(sim, rng):
    """#3585: torque off, joint resting outside [min,max]; the 'startup snap' writes Goal=Present.
    variant 'testA': limits [2045,3919], present 228 with a retained turn (consistent with #3585 Test A);
    variant 'outside': same limits, no retained turn; variant 'inside': goal = present inside limits
    (satokazu1957's comment: torque re-enabled, no motion)."""
    sid = 2
    s = sim.servos[sid]
    variant = rng.choice(["testA", "outside", "inside"])
    sim.calibrate(sid, offset=0, lo=2045, hi=3919)
    if variant == "inside":
        s.phys = 2600 + rng.randint(-200, 200)
        s.revs = 0
    elif variant == "outside":
        s.phys = 228 + rng.randint(-20, 20)
        s.revs = 0
    else:
        s.phys = 4096 + 228 + rng.randint(-20, 20)  # the shaft went once past the wrap: revs = 1
        s.revs = 1
    # Mechanical stops ~97 deg (1100 ticks) from the rest pose on the side the firmware will drive toward,
    # so the swing ends against a stop as on an arm (the #3585 author saw ~75 deg in their 0.5 s window).
    rest = s.phys
    if variant == "testA":
        s.hard_lo, s.hard_hi = rest - 1100, rest + 300
    elif variant == "outside":
        s.hard_lo, s.hard_hi = rest - 300, rest + 1100
    else:
        s.hard_lo, s.hard_hi = rest - 1100, rest + 1100
    s.prev_angle = s.angle()
    s.target, s.setpoint = s.mt(), float(s.mt())
    return {"joint": sid, "variant": variant, "present": s.mt() % 4096, "extended": s.mt()}


def scn_stall(sim, rng):
    """#5372: a joint is commanded into an obstacle and the policy process stops (hang / SIGSTOP / kill)."""
    sid = rng.choice([1, 2, 3, 4, 5])
    s = sim.servos[sid]
    s.phys = (s.hard_lo + s.hard_hi) / 2 + rng.uniform(-300, 300) if sid != 5 else 2048 + rng.uniform(-300, 300)
    s.prev_angle = s.angle()
    s.target, s.setpoint = s.mt(), float(s.mt())
    direction = rng.choice([1, -1])
    gap = rng.randint(20, 60)
    how = rng.choice(["sigstop", "kill", "hang"])
    return {"joint": sid, "dir": direction, "gap": gap, "how": how, "goal_delta": direction * 300}


def scn_stall_push(sim, rng):
    """#5372 as reported: the policy keeps running its open-loop chunk, so it stays alive, keeps its heartbeat and
    keeps commanding the joint into the obstacle. Only a stall guard can help here (no controller loss to react to)."""
    info = scn_stall(sim, rng)
    info["how"] = "push"
    return info


def scn_clean(sim, rng):
    return {}


SCENARIOS = {"hidden_turn": scn_hidden_turn, "goal_torque_off": scn_goal_torque_off, "stall": scn_stall,
             "stall_push": scn_stall_push,
             "clean": scn_clean}


# ---------------------------------------------------------------- servers
class BusHandler(socketserver.BaseRequestHandler):
    def handle(self):
        sim = self.server.sim
        buf = b""
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        log(f"bus client connected {self.client_address}")
        while True:
            try:
                data = self.request.recv(4096)
            except OSError:
                break
            if not data:
                break
            sim.bus_bytes_rx += len(data)
            buf += data
            while True:
                i = buf.find(b"\xff\xff")
                if i < 0:
                    buf = buf[-1:] if buf.endswith(b"\xff") else b""
                    break
                buf = buf[i:]
                if len(buf) >= 3 and buf[2] == 0xFF:
                    buf = buf[1:]
                    continue
                if len(buf) < 4:
                    break
                total = buf[3] + 4
                if len(buf) < total:
                    break
                pkt, buf = buf[:total], buf[total:]
                if checksum(pkt[2:-1]) != pkt[-1]:
                    continue  # firmware drops bad checksums silently
                reply = sim.handle_packet(pkt)
                if reply:
                    try:
                        self.request.sendall(reply)
                    except OSError:
                        return
        log("bus client disconnected")


class WorldHandler(socketserver.StreamRequestHandler):
    def handle(self):
        sim = self.server.sim
        for line in self.rfile:
            line = line.strip()
            if not line:
                continue
            try:
                resp = sim.world(json.loads(line))
            except Exception as e:  # report, keep serving
                resp = {"ok": False, "error": repr(e)}
            self.wfile.write((json.dumps(resp) + "\n").encode())
            self.wfile.flush()


class TS(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


VERBOSE = False


def log(msg):
    if VERBOSE:
        print(f"[sim] {msg}", file=sys.stderr, flush=True)


def physics_loop(sim, stop):
    nxt = time.monotonic()
    while not stop.is_set():
        try:
            sim.step()
        except Exception as e:  # never let the physics thread die silently
            import traceback
            traceback.print_exc()
            sim.physics_errors = getattr(sim, "physics_errors", 0) + 1
            time.sleep(DT)
        nxt += DT
        d = nxt - time.monotonic()
        if d > 0:
            time.sleep(d)
        elif d < -0.2:
            nxt = time.monotonic()  # fell behind; do not spiral


def serve(bus_port=5550, world_port=5551, seed=0, host="127.0.0.1", trace_path=None):
    sim = Sim(seed, trace_path)
    stop = threading.Event()
    threading.Thread(target=physics_loop, args=(sim, stop), daemon=True).start()
    bus = TS((host, bus_port), BusHandler)
    bus.sim = sim
    world = TS((host, world_port), WorldHandler)
    world.sim = sim
    threading.Thread(target=bus.serve_forever, daemon=True).start()
    threading.Thread(target=world.serve_forever, daemon=True).start()
    return sim, stop, bus, world


def shutdown(handles):
    sim, stop, bus, world = handles
    stop.set()
    bus.shutdown()
    world.shutdown()
    bus.server_close()
    world.server_close()
    if sim.trace:
        sim.trace.close()


def main():
    global VERBOSE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bus-port", type=int, default=5550)
    ap.add_argument("--world-port", type=int, default=5551)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--trace", help="write a ground-truth JSONL trace (one header per world reset)")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    VERBOSE = a.v
    serve(a.bus_port, a.world_port, a.seed, trace_path=a.trace)
    print(f"sts3215 sim: bus tcp:{a.bus_port} world tcp:{a.world_port}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
