"""Minimal Feetech protocol-v1 client over TCP (to the simulator), plus a LeRobot-like wrapper that
reproduces what LeRobot's SerialMotorsBus sends today (the *unguarded* path: the client owns the bus).

Used by the simulator's issue-replay tests and the unguarded demo harness. Never used by the driver."""
import json
import socket
import time

REG = {
    "Model_Number": (3, 2), "ID": (5, 1), "Min_Position_Limit": (9, 2), "Max_Position_Limit": (11, 2),
    "Max_Torque_Limit": (16, 2), "Phase": (18, 1), "Homing_Offset": (31, 2), "Operating_Mode": (33, 1),
    "Overload_Torque": (36, 1), "Torque_Enable": (40, 1), "Acceleration": (41, 1), "Goal_Position": (42, 2),
    "Goal_Velocity": (46, 2), "Torque_Limit": (48, 2), "Lock": (55, 1), "Present_Position": (56, 2),
    "Present_Velocity": (58, 2), "Present_Load": (60, 2), "Status": (65, 1),
}
SIGN_BIT = {"Homing_Offset": 11, "Goal_Position": 15, "Goal_Velocity": 15, "Present_Position": 15,
            "Present_Velocity": 15, "Present_Load": 10}


def _chk(body):
    return (~sum(body)) & 0xFF


def _pkt(id_, instr, params=b""):
    body = bytes([id_, len(params) + 2, instr]) + bytes(params)
    return b"\xff\xff" + body + bytes([_chk(body)])


def sm_dec(v, bit):
    m = v & ((1 << bit) - 1)
    return -m if (v >> bit) & 1 else m


def sm_enc(v, bit):
    return (min(-v, (1 << bit) - 1) | (1 << bit)) if v < 0 else min(v, (1 << bit) - 1)


class FtBus:
    def __init__(self, host="127.0.0.1", port=5550, timeout=0.5):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.buf = b""
        self.timeout = timeout

    def close(self):
        self.s.close()

    def _recv_status(self):
        deadline = time.monotonic() + self.timeout
        while True:
            i = self.buf.find(b"\xff\xff")
            if i >= 0 and len(self.buf) >= i + 4:
                total = self.buf[i + 3] + 4
                if len(self.buf) >= i + total:
                    p = self.buf[i:i + total]
                    self.buf = self.buf[i + total:]
                    if _chk(p[2:-1]) != p[-1]:
                        raise IOError("bad checksum")
                    return p[2], p[4], p[5:-1]
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("no status packet")
            self.s.settimeout(left)
            try:
                d = self.s.recv(4096)
            except socket.timeout:  # not a TimeoutError subclass before Python 3.10
                raise TimeoutError("no status packet") from None
            if not d:
                raise IOError("bus closed")
            self.buf += d

    def txrx(self, id_, instr, params=b"", reply=True):
        self.buf = b""
        self.s.sendall(_pkt(id_, instr, params))
        if not reply:
            return None
        return self._recv_status()

    def ping(self, id_):
        return self.txrx(id_, 1)

    def read_raw(self, id_, addr, n):
        _, err, data = self.txrx(id_, 2, bytes([addr, n]))
        return data

    def write_raw(self, id_, addr, data):
        return self.txrx(id_, 3, bytes([addr]) + bytes(data))

    def reset_turns(self, id_):
        return self.txrx(id_, 0x0A)

    def read(self, name, id_):
        a, n = REG[name]
        d = self.read_raw(id_, a, n)
        v = d[0] if n == 1 else d[0] | (d[1] << 8)
        return sm_dec(v, SIGN_BIT[name]) if name in SIGN_BIT else v

    def write(self, name, id_, v):
        a, n = REG[name]
        if name in SIGN_BIT:
            v = sm_enc(v, SIGN_BIT[name])
        data = [v & 0xFF] if n == 1 else [v & 0xFF, (v >> 8) & 0xFF]
        return self.write_raw(id_, a, data)

    def sync_write(self, name, values):
        a, n = REG[name]
        p = bytes([a, n])
        for id_, v in values.items():
            if name in SIGN_BIT:
                v = sm_enc(v, SIGN_BIT[name])
            p += bytes([id_]) + (bytes([v & 0xFF]) if n == 1 else bytes([v & 0xFF, (v >> 8) & 0xFF]))
        self.txrx(0xFE, 0x83, p, reply=False)

    def sync_read(self, name, ids):
        a, n = REG[name]
        self.buf = b""
        self.s.sendall(_pkt(0xFE, 0x82, bytes([a, n] + list(ids))))
        out = {}
        for _ in ids:
            id_, err, d = self._recv_status()
            v = d[0] if n == 1 else d[0] | (d[1] << 8)
            out[id_] = sm_dec(v, SIGN_BIT[name]) if name in SIGN_BIT else v
        return out

    def present_extended(self, id_):
        """(normal, extended) Present_Position: Phase bit 4 clear / set, as in lerobot #5324."""
        ph = self.read("Phase", id_)
        self.write("Phase", id_, ph & ~0x10)
        norm = self.read("Present_Position", id_)
        self.write("Phase", id_, ph | 0x10)
        ext = self.read("Present_Position", id_)
        self.write("Phase", id_, ph)
        return norm, ext


class LeRobotLike:
    """What LeRobot's SerialMotorsBus does on the wire for the calls the issues use (unguarded)."""

    IDS = [1, 2, 3, 4, 5, 6]

    def __init__(self, bus):
        self.bus = bus

    def disable_torque(self, ids=None):
        for i in ids or self.IDS:
            self.bus.write("Torque_Enable", i, 0)
            self.bus.write("Lock", i, 0)

    def enable_torque(self, ids=None):
        for i in ids or self.IDS:
            self.bus.write("Torque_Enable", i, 1)
            self.bus.write("Lock", i, 1)

    def sync_read_present(self):
        return self.bus.sync_read("Present_Position", self.IDS)

    def send_goals(self, goals):
        self.bus.sync_write("Goal_Position", goals)


class World:
    """Client for the simulator's world-control port (hand, obstacles, power, ground truth)."""

    def __init__(self, host="127.0.0.1", port=5551):
        self.s = socket.create_connection((host, port), timeout=10)
        self.f = self.s.makefile("rwb")

    def __call__(self, **req):
        self.f.write((json.dumps(req) + "\n").encode())
        self.f.flush()
        return json.loads(self.f.readline())

    def close(self):
        self.s.close()
