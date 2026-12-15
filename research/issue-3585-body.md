# Lerobot allows writing goal positions outside of min / max [OPEN] by 0o8o0-blip https://github.com/huggingface/lerobot/issues/3585

### Ticket Type

🐛 Bug Report (Something isn't working)

### Environment & System Info

```Shell
Lerobot latest, pi , ubuntu
```

### Description

# `MotorsBus.write("Goal_Position", ...)` accepts values outside the calibrated `[Min, Max]` and silently drives the motor

## Summary

Lerobot's write path does not check `Goal_Position` against the motor's calibrated `[range_min, range_max]`. Host code can write any value, including values that are within the encoder's full 12-bit range `[0, 4095]` but outside the calibrated band — for example, when `Present_Position` itself sits outside `[Min, Max]` and a "snap Goal to Present" call writes that out-of-range Present value.

The Feetech STS3215 firmware responds to such writes by:
- internally clamping the goal to the nearest edge of `[Min_Position_Limit, Max_Position_Limit]` (wrap-aware) and using that as the PID target,
- setting `Torque_Enable = 1` on the next PID tick regardless of the host's previous `disable_torque` call,
- driving the motor toward the clamped target.

Net effect: a Goal write can put a motor into motion immediately, with a target the host did not specify, and with torque on even though the host had disabled it. The `Goal_Position` register itself is left at the value the host wrote — there is no register-level indication that the firmware substituted a different target — so the substitution is invisible above the bus.

## Affected code

`MotorsBus.write` and protocol-specific `_write` implementations:

https://github.com/huggingface/lerobot/blob/main/src/lerobot/motors/motors_bus.py

No check on the Goal value against `self.calibration[motor].range_min` / `range_max`, and no check on the motor's current `Present_Position`.

## Reproduction

Setup: SO-101 follower, `shoulder_lift` motor, calibration `[Min_Position_Limit=2045, Max_Position_Limit=3919]`, joint resting at a `Present_Position` outside that band (most naturally arises from the companion calibration-wrap issue, but can be set up manually with narrow Min/Max).


## Why this hasn't been seen until now

In normal operation the host writes a Goal that's close to Present (planner tracking, or a "snap Goal=Present" before enabling torque). Goal is in range, the clamp is a no-op, the auto-enable is harmless because the motor is already at the target. The behavior only becomes visible as a slam when Present itself is outside `[Min, Max]`, which requires either the companion calibration-wrap bug or manually-narrowed Min/Max.

## Related

- #1296 — original "calibration fails with Magnitude N exceeds 2047" (closed; partial fix in #3373).
- #3373 — forced single-turn mode at `configure_motors`. Necessary precondition for predictable `Present_Position`, but does not address this issue.
- Companion issue: `record_ranges_of_motion` is wrap-blind — the upstream cause that puts a motor's `Present_Position` outside `[Min, Max]` in the first place, setting up the conditions reproduced in Test A above.

## Impact

When the companion calibration-wrap issue produces a calibration whose `[Min, Max]` excludes a legal joint rest position, lerobot's first `Goal_Position` write — typically the startup snap — slams the motor. Symptom is identical to a hardware fault (encoder slip, motor moved while powered off), and the visible registers after the fact (`Goal_Position` matches what was written, `Torque_Enable=1`, `Present_Position` somewhere unexpected) make it very hard to root-cause.


### Context & Reproduction

### Test A — write Goal=Present (matches lerobot's startup snap pattern)

```python
bus.disable_torque(motor)
present = bus.read("Present_Position", motor, normalize=False)   # 228 — outside [2045, 3919]
bus.write("Goal_Position", motor, present, normalize=False)      # writes 228
time.sleep(0.5)
print(bus.read("Present_Position", motor, normalize=False))      # ~3472 — motor moved a lot
print(bus.read("Goal_Position", motor, normalize=False))         # 228 — unchanged on the bus
print(bus.read("Torque_Enable", motor, normalize=False))         # 1 — firmware set it
```

Motor moved ~3244 ticks in Present-space (~75° of physical rotation, motion crossed the encoder seam). Host never called `enable_torque`.

### Test B — skip the Goal write, set Torque_Enable directly

```python
bus.disable_torque(motor)
# (no Goal write)
bus.write("Torque_Enable", motor, 1)
time.sleep(0.5)
print(bus.read("Present_Position", motor, normalize=False))      # 227 — no motion
```

Motor sits still. Writing `Torque_Enable` directly is not what triggers the slam — the Goal write is.


### Relevant logs or stack trace

```Shell

```

### Checklist

- [x] I have searched existing tickets to ensure this isn't a duplicate.
- [x] I am using the latest version of the `main` branch.
- [x] I have verified this is not an environment-specific problem.

### Additional Info / Workarounds

_No response_
