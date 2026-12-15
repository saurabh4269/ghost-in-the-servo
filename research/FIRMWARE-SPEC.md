# STS3215 firmware behavioural spec (from the clean-room reimplementation)

Source: github.com/0o8o0-blip/sts3215-firmware (MIT), files in `research/sts3215-firmware-ref/`.
Citations are `file:line` in that folder. Besides the 10 files given, I also fetched `pid_motor.c`,
`motor.c`, `adc.c`, `vtables.c`, `util.c`, `i2c.c` and `led.c` from `firmware/src/`, because `pid_compute`
(the goal-write and torque-enable logic), the angle clamp, Moving, voltage protection and the vtables live there.

Caveats:
- The repo says it is "functionally equivalent to the factory firmware" (README.md:3). It also deliberately
  adds things the factory firmware lacks: mode 4 (current control), an active current limiter, regs 73-74,
  and forcing Lock=0 at boot. These are marked **[reimpl]** below.
- **The comments and `SR_*` names in `servo_types.h` are often wrong.** Section 0 lists the meaning each
  register actually has, taken from how the code uses it. Wherever a name disagrees with the code, I trust the code.
- "Tick" means one pass of the control step in `main_tick` (main.c:720-794). The code does not give its
  exact rate. The factory loop is nominally about 1 kHz, but that figure is an inference, not something the code states.

---

## 0. Register map: LeRobot's list checked against actual usage

All 16-bit registers are **little-endian** (low byte at the lower address). The firmware reads and writes
them as `*(uint16_t *)(servo_regs_arr + n)` on a little-endian Cortex-M3. Examples: pid_motor.c:174-175, pid.c:434, uart_subsys.c:149.

| Reg | LeRobot name | What the code does with it | Header name (servo_types.h) | Verdict |
|---|---|---|---|---|
| 0-3 | FW ver / Model | Forced to 3,10,0,9 at every load or save (servo_regs.c:153-168, 219-222). Read-only (main.c:52) | FW_VERSION | OK. **Model_Number (3-4) = 9 + reg4<<8. Reg 4 is never forced, and its blank-EEPROM default is 0** (main.c:214), so a blank-EEPROM servo reports model 9, not 777 |
| 5 | ID | **Servo ID**. The parser matches against `servo_regs_arr[5]` (uart_protocol.c:115). Factory reset preserves it (servo_regs.c:204,223) | `SR_RETURN_DELAY 5` | Header wrong; LeRobot correct |
| 6 | Baud_Rate | Baud index 0-7, clamped >7→0 (uart_subsys.c:914-925, util.c:43-50). Used at USART init (motor.c:418) | `SR_SERVO_ID 6` / `SR_BAUD_RATE 6` | LeRobot correct |
| 7 | Return_Delay_Time | **Never used as a delay.** The reimpl reads it as a *baud index* for the sync-read stagger timer (uart_subsys.c:249, 407). This looks like a reimpl inconsistency | RESERVED_07 | See §1 |
| 8 | Response_Status_Level | Gates the status reply for non-read instructions (uart_protocol.c:490) | `SR_ALARM_LED` | LeRobot correct |
| 9 / 11 | Min / Max_Position_Limit | Goal clamp `pid_clamp_angle` (pid_motor.c:169-189) | CW/CCW_ANGLE | OK |
| 13/14/15 | Max temp / Max V / Min V | Used by motion.c:388 and motor.c:144-167 | | OK |
| 16 | Max_Torque_Limit | Copied into reg 48 at init and factory reset only (uart_subsys.c:149) | MAX_TORQUE | OK |
| 18 | Phase | Bit flags (see §3 and §8): b0 invert motor drive (motor.c:282), b2 units scale (pid.c:207, 109, 153), b3 "speed 0 = max" (pid.c:96, motion.c:357), b4 multi-turn position reporting (pid.c:440), b5 I2C-encoder board / no current sense (adc.c:101, motor.c:381), b6 dead-time (motor.c:394), b7 encoder direction reversal (encoder.c:257) | CONFIG | OK. The header's bit comment is wrong |
| 19 | Unloading_Condition | Protection-action mask (motion.c:445, motor.c:313, i2c.c:327) | ALARM_SHUTDOWN | OK |
| 20 | LED_Alarm_Condition | LED blink mask (led.c:113-164) | ALARM_CONFIG | OK |
| 21/22/23 | P / D / I | Position PID gains (pid.c:1067, 1077, 1039) | | OK |
| 24 | Minimum_Startup_Force | Added to the PID output, signed (pid.c:1139-1148) | PUNCH_MIN | OK |
| 26/27 | CW/CCW dead zone | Error dead band (pid.c:983-1006) | | OK |
| 28-29 | Protection_Current | Over-current threshold (motion.c:421) **[reimpl]**, also used by the active limiter (pid.c:53) | MAX_CURRENT | OK |
| 30 | Angular_Resolution | Goal and position multiplier/divisor (pid_motor.c:228-240, pid.c:426) | PUNCH_DIVISOR | OK |
| 31-32 | Homing_Offset | Sign-magnitude, bit 11 (servo_regs.c:431-452) | GOAL_OFFSET | OK |
| 33 | Operating_Mode | | | OK |
| 34 | Protective_Torque | Output cap during a stall, ×10 (motor.c:353-359) | `SR_MAX_SPEED` | LeRobot correct; header wrong |
| 35 | Protection_Time | Stall time threshold, ×10 ticks (pid.c:263) | `SR_ACCEL_LO` | LeRobot correct |
| 36 | Overload_Torque | Output level that arms stall detection, ×10 (pid.c:265) | `SR_ACCEL_HI` | LeRobot correct |
| 37 | Velocity P | Speed-loop P (pid.c:755) | KI_SPEED | OK |
| 38 | Over_Current_Protection_Time | Over-current time, ×10 ticks (motion.c:418) | RESERVED_26 | OK |
| 39 | Velocity I | Speed-loop I (pid.c:767) | OVERLOAD_RATIO | OK |
| 40 | Torque_Enable | 1 = on. Any other value counts as "not on" in the control loops. **128 = calibrate the current position to 2048** (§4) | | OK |
| 41 | Acceleration | Profile acceleration (pid_motor.c:192-213) | | OK |
| 42-43 | Goal_Position | Sign-magnitude, **bit 15** (pid_motor.c:222-225) | | OK |
| 44-45 | Goal_Time | **No time semantics found.** This is the mode-2 PWM goal and the mode-4 current goal, sign-magnitude **bit 10** (motor.c:195-204, pid.c:862-868) | PWM_GOAL | LeRobot name does not match what the code does |
| 46-47 | Goal_Velocity | Sign-magnitude, bit 15 (pid.c:88-91, 147-150) | GOAL_SPEED | OK |
| 48-49 | Torque_Limit | ±clamp on the PID/PWM output in every mode (pid.c:1151-1168, 821-836, motor.c:209-214) | MAX_OUTPUT | OK |
| 50-53 | — | **[reimpl]** Mode-4 current Kp/Ki, EEPROM-backed (main.c:62) | | |
| 55 | Lock | EEPROM-persist gate only (§6) | | OK |
| 56-57 | Present_Position | pid.c:421-458 | | OK |
| 58-59 | Present_Velocity | **Velocity** (measured encoder delta), sign bit 15 (pid.c:388-404) | `SR_PRESENT_LOAD` | **LeRobot correct; header and pid.c comment are wrong** |
| 60-61 | Present_Load | **PWM output duty**, sign bit 10 (pid.c:406-414) | `SR_PRESENT_SPD` | **LeRobot correct; header wrong** |
| 62 | Voltage | ADC/16, which works out to 0.1 V units (adc.c:84-90; README "0.1V units") | | OK |
| 63 | Temperature | °C via a lookup table (adc.c:73-81, 207-238) | | OK |
| 64 | — | REG_WRITE "action pending" flag (uart_protocol.c:429-433) | ACTION_PENDING | |
| 65 | Status | Error/alarm bits, also returned as the status-packet error byte (§10) | ERROR_FLAGS | OK |
| 66 | Moving | adc.c:129-153 | `SR_RESERVED_42` | LeRobot correct |
| 67-68 | — | Present profiled setpoint (pid.c:473-520) | PRESENT_GOAL | |
| 69-70 | Present_Current | **Motor current** `PWM_CURRENT_SENSE` (ADC delta from baseline), sign bit 15 (pid.c:460-471; source is pwm_ctrl+0x14, adc.c via main.c:758) | `SR_PRESENT_VEL` | **LeRobot correct; header wrong** |
| 71-72 | — | Profile speed (pid.c:522-535) | PRESENT_OUT | |
| 73-74 | — | **[reimpl]** Raw ON-phase current ADC (main.c:764) | | |
| 78-86 | — | Extended EEPROM config: 80 speed dead zone, 81 velocity-sample count, 82 internal scale divisor, 83/84 min/max profile speed, 85 accel cap, 86 speed multiplier (main.c:262-268) | | |

Access rights, from `reg_permissions` (main.c:46-73; bit0 R, bit1 W, bit2 EEPROM):
- 0-3: read-only and EEPROM-backed
- 4-39: read/write and EEPROM-backed
- 40-49: read/write, RAM only
- 50-53: read/write and EEPROM-backed **[reimpl]**
- 54-55: read/write, RAM only (so **Lock itself is not EEPROM-backed**)
- 56-77: read-only
- 78-86: read/write and EEPROM-backed
- 87: no access

The table is 87 bytes (0..86); see `reg_read`/`reg_write` (main.c:440-488).

---

## 1. Packet framing and protocol

**Request format.** `FF FF ID LEN INST PARAMS... CHK`, where `LEN = nparams + 2` and
`CHK = ~(ID + LEN + INST + sum(params)) & 0xFF`.
- Parser: `uart_packet_parse`, uart_protocol.c:89-184.
- Checksum line (uart_protocol.c:170-173): `expected = ~(s[UART_PKT_ID] + 2 + s[UART_PKT_INST] + s[UART_PARAMS_LEFT] + s[UART_PKT_CHECKSUM]);` (PARAMS_LEFT = LEN-2).
- Sync detection uses a 3-byte history. **Any two consecutive 0xFF bytes re-enter state 1, even mid-packet** (uart_protocol.c:109-111).
- ID: accepted if equal to reg 5 or 0xFE, otherwise the packet is ignored (uart_protocol.c:115-121).
- LEN < 2 drops the packet (uart_protocol.c:125-126).
- More than 0x80 params drops the packet, except SYNC_WRITE (uart_protocol.c:135).

**Bad checksum.** The packet is dropped silently and no reply is sent (uart_protocol.c:175-180).

**Instruction dispatch** (`uart_dispatch`, uart_protocol.c:398-495; vtable is `motor_calibrate_vtable`, vtables.c:177-188):

| Code | What it does | Reply? |
|---|---|---|
| 0x01 PING | — | Always, even to broadcast and even with reg8=0 (uart_protocol.c:465-472). For a broadcast ping the reply is delayed by ID × (6+3) byte-times (uart_protocol.c:466-467, uart_subsys.c:395-411). |
| 0x02 READ | params `[addr][len]`; must be exactly 2 params (uart_protocol.c:279) | Always, **including to broadcast**. Broadcast replies are not staggered (`UART_ERROR=0`, uart_protocol.c:293), so all servos answer at once. |
| 0x03 WRITE | `handle_write` (uart_subsys.c:567-585) → `reg_write` → side effects | If unicast and reg8≠0 |
| 0x04 REG_WRITE | Copies the params to a pending buffer and sets reg64=1 (uart_protocol.c:423-430) | If unicast and reg8≠0 |
| 0x05 ACTION | If reg64 is set: clears it and runs the buffered write (uart_protocol.c:431-435). If nothing is pending it skips straight to the reply | If unicast and reg8≠0 |
| 0x06 FACTORY_RESET | `factory_reset_handler` (uart_subsys.c:472-479): restores the backup ("factory") copy of the EEPROM regs **but keeps the ID** (servo_regs.c:199-232), saves to flash, re-runs runtime init (Torque_Enable=0, Goal=0, Torque_Limit=Max_Torque, Lock=1; see §7), and resets the turn count to 0 | If unicast and reg8≠0 |
| 0x08 BOOTLOADER | Jumps to the bootloader at 0x08007800 (uart_protocol.c:407-419) | — |
| 0x09 | `eeprom_header_write_wrap` → saves the current regs as the backup/"factory" copy (servo_regs.c:235-259) | If unicast and reg8≠0 |
| **0x0A** | `encoder_home_reset` (encoder.c:278-286): **resets the turn count to 0** (`encoder_set_initial(...,0)`), copies the position into the control loop, and **sets Torque_Enable=0** | If unicast and reg8≠0 |
| 0x0B | `position_offset_set(state, 0x800)` with no params, or `(state, int16 param)` with 2 params (uart_protocol.c:448-459): rewrites Homing_Offset so that the current position reads 2048 (or the given value) | If unicast and reg8≠0 |
| 0x82 SYNC_READ | §2 | Per servo |
| 0x83 SYNC_WRITE | params `[addr][len][id][data×len]...`; len ≤ 0x7D (uart_subsys.c:519-559, 593-610) | Never (ID is 0xFE) |
| Other | No action | Falls through to the default reply if unicast and reg8≠0 |

**Status packet.** `FF FF ID 02 ERR CHK`, with `CHK = ~(ID + 2 + ERR)` (`uart_send_response`, uart_protocol.c:187-254).
READ reply: `FF FF ID (n+2) ERR data[n] CHK` (uart_protocol.c:293-310).

**Error byte = reg 65 (Status) copied verbatim** (uart_protocol.c:230, 298, 368). The firmware never sets instruction, range or checksum error bits. Status bits are listed in §10.

**Broadcast (0xFE).** Write-type instructions and unknown instructions get no reply (uart_protocol.c:490). PING, READ and SYNC_READ do reply (see the table above).

**Address and length handling** (main.c:440-488):
- READ with `addr > 0x56` → `reg_read` returns -1 → **no reply**.
- READ length is truncated to `0x57-addr`; the reply LEN reflects the truncated count.
- WRITE with `addr >= 0x57` → returns -1. No register changes, but **a status reply is still sent** (the result is ignored, uart_protocol.c:404-406, 488-494).
- Bytes written to read-only registers are skipped silently (main.c:452).
- Max read: 87 bytes from addr 0; the TX buffer is 128 bytes.

**Response_Status_Level (reg 8).** If 0, only PING, READ and SYNC_READ reply. Any non-zero value means everything replies when unicast. Only the zero/non-zero distinction is tested (uart_protocol.c:490: `if (state[UART_PKT_ID] != 0xFE && servo_regs_arr[8] != 0)`).

**Return_Delay_Time (reg 7).** Not found: no code uses it as a reply delay. Replies start on the USART idle-line interrupt with no added delay (uart_subsys.c:376-394). The only delays are the sync-read and broadcast-ping stagger.

**Baud change.** Writing reg 6 only clamps the value (uart_subsys.c:914-925). `baud_rate_change` (uart_subsys.c:619) is never called, so the new rate takes effect at the next reboot. Baud table: 0=1M, 1=500k, 2=250k, 3=128k, 4=115.2k, 5=76.8k, 6=57.6k, 7=38.4k (vtables.c:206-215).

## 2. SYNC_READ

- **Request:** `FF FF FE LEN 82 addr len id0 id1 ... idN CHK` (uart_protocol.c:316-328).
- **Who replies:** each servo searches the ID list for its own ID. If it is absent, it does not reply (uart_protocol.c:338-349).
- **Reply:** each servo sends **its own standard status packet**, `FF FF ID (len+2) ERR data CHK` (uart_protocol.c:363-390).
- **Ordering:** the servo's index in the list is stored as a delay multiplier (uart_protocol.c:352: `state[UART_ERROR] = (uint8_t)id_index;`).
  - Index 0 replies immediately.
  - Index k starts a timer of `k × (reply_bytes + 3) × bit_time × 10` bits, i.e. about k × (reply length + 3) byte-times (uart_subsys.c:395-411, 347-352), then transmits from the TIMER16 ISR (motor.c:72-82).
- **Net result:** replies arrive in list order, each back-to-back with about a 3-byte gap. This is a purely time-slotted scheme: a servo does not listen for the previous servo's reply.

## 3. Multi-turn tracking and Present_Position

**Raw angle.** The AS5600 12-bit value. If Phase bit 7 is set it is reversed to `4095 - val` (encoder.c:254-260). It is stored at encoder+0x14.

**Homing offset applied** (`encoder_get_raw_angle`, encoder.c:293-304):
```
delta = raw - ref;  if (delta >= 4096) delta -= 4096; else if (delta < 0) delta += 4096;
```
- `ref = position_delinearize(Homing_Offset)` (uart_subsys.c:177-178, 881-883).
- Decoding is sign-magnitude with bit 11: 0..2047 → +v; 2048 → 0; 2049..4095 → -(v-2048) (servo_regs.c:431-452).
- So **the angle seen by the tracker is (raw − offset) mod 4096**. The offset is applied *before* the turn count.

**Turn count** (`encoder_multiturn_track`, encoder.c:187-207; threshold `ENCODER_WRAP_THRESH 4076`, servo_types.h:455):
```
delta = raw - prev;
if (delta > 4076) revs--; else if (delta < -4076) revs++;
prev = raw; accum = raw + revs*4096;
```
A wrap is detected only when one sample jumps by more than 4076, i.e. the angle moves less than about 20 counts per sample across the 4095↔0 boundary.

The result then passes through an IIR filter: `out = (new*8 + prev*2)/10` (encoder.c:130-140, 159-161).

`main.c:582 encoder_track_multiturn` is an unused, TODO-marked variant; the vtable uses the encoder.c version (vtables.c:129).

**Modes that run the tracker** (`encoder_read`, encoder.c:143-169):
- **Modes 0 and 3 only.**
- In modes 1, 2 and 4 the function returns the raw angle at encoder+0x14. This value is **not homing-offset-corrected and not multi-turn**, and the init flag is cleared:
  ```
  if (mode == 0 || mode == 3) { ... multiturn + IIR ... } else { result = param[5]; init_flag = 0; }
  ```

**What clears the turn count (revs = 0):**
- Power-on: the first read in mode 0/3 calls `encoder_set_initial(...,0)` (encoder.c:150-157, 172-184).
- Returning to mode 0/3 from another mode: the init flag was cleared, so the first read re-initialises.
- Changing the mode register (uart_subsys.c:895-911).
- Instruction 0x0A (encoder.c:278-286).
- FACTORY_RESET (uart_subsys.c:476).
- Position calibration via Torque_Enable=128 or instruction 0x0B (uart_subsys.c:770).

Writing Homing_Offset directly does **not** reset the turn count (uart_subsys.c:877-889 calls `encoder_update_position`).

**The position PID uses the multi-turn value.**
- `PWM_ENCODER_POS = encoder_read(...)` (main.c:743-744).
- Error = `PWM_ENCODER_POS - PWM_GOAL_POS` (pid.c:986-988).
- In mode 0 the goal is absolute: `reg30 × signed(Goal_Position)` (pid_motor.c:234-235).
- Consequence: if the arm is rotated past 4095→0 while torque is off (revs=1), a goal of 100 drives the servo back a full turn, even though Present_Position (with bit 4 clear) reads a wrapped value.

**What Present_Position reports** (`pid_output_apply`, pid.c:421-458; p[2] = PWM_ENCODER_POS, p[0] = clamped goal):
- **Mode 3:** `(goal − position) / reg30`, clamped to ±32766, sign-magnitude bit 15 (pid.c:423-437). In step mode it therefore reports *remaining distance*, not position. That is what the code does; I could not verify against the factory firmware.
- **Modes 0/1/2/4 with Phase bit 4 clear:** `position_to_12bit` gives the true modulo (val mod 4096, range 0..4095), including for negative values (pid.c:216-227, 442).
- **Phase bit 4 set:** `position / reg30`, sign-magnitude **bit 15**, truncated to 16 bits with no clamp (pid.c:443-457).

## 4. Goal_Position write side effects

**Goal write auto-enables torque.**
- A WRITE, SYNC_WRITE or ACTION touching regs 42-43 sets `pid_state_arr[0]`:
  - from `uart_parse_byte` (uart_subsys.c:856-859), which runs for every write via vtable[1] (uart_subsys.c:579-582, 603-607);
  - and also from `reg_write_side_effects` when Lock=0 (servo_regs.c:337-340).
- The trigger is any address overlap with 42-43, even if the value is unchanged.
- On the next control tick `pid_compute` handles it (pid_motor.c:342-384):
  ```
  goal = pid_goal_compute(); goal = pid_clamp_angle(state, goal); *(uint32_t *)pwm_ctrl_arr = goal; ...
  if (servo_regs_arr[SR_OPERATING_MODE] == 0) { servo_regs_arr[SR_TORQUE_ENABLE] = 1; }
  else if (servo_regs_arr[SR_OPERATING_MODE] == 3) { servo_regs_arr[SR_TORQUE_ENABLE] = 1; }
  ```
- **Mode 0 or 3: Torque_Enable becomes 1 unconditionally.** This happens whatever its previous value (0, 2, or 0 after an overload shutdown) and regardless of Status bits.
- In other modes a goal write does not enable torque.

**The same pattern applies to other goal registers** (pid_motor.c:386-411):
- Goal_Velocity (46-47): Torque_Enable=1 in **mode 1** and **mode 4**. In modes 0/3 it only updates the profile speed (`position_pid`).
- Regs 44-45: Torque_Enable=1 in **mode 2**.
- Acceleration (41): updates the accel limit; see the note under §9.

**Writing Torque_Enable=1 directly** has no side-effect handler for value 1 (uart_subsys.c:927-942 only checks 0x80).
- Effectively the goal becomes the present position: while torque ≠ 1, `motor_output_apply` calls `position_pid_reset` every tick (pid.c:689-692).
- `position_pid_reset` copies `PWM_ENCODER_POS` into the internal goal (`pwm_ctrl[0]`), `PWM_GOAL_POS`, and the 64-bit integrator/target (pid.c:629-652).
- So enabling torque holds the current position. **Register 42 is not updated** and keeps its old value (0 after power-on: uart_subsys.c:147).
- In **mode 3** the next relative step therefore starts from the current position.

**Torque_Enable = 128 (0x80)** calls `position_offset_set(…, 0x800)` and then sets Torque_Enable=0 (uart_subsys.c:932-940). `position_offset_set` (uart_subsys.c:754-803) does the following:
- resets the turn count to 0;
- computes `Homing_Offset = linearize(raw − 2048)` (sign-magnitude bit 11) and **writes it to flash regardless of Lock** (uart_subsys.c:783-787);
- sets the goal, setpoint and position to the new current position.

## 5. Position limit clamping

`pid_clamp_angle` (pid_motor.c:169-189) is applied in pid_compute to the computed goal. In mode 0 that goal is `reg30 × signed goal`; in mode 3 it is `previous_goal + reg30 × signed goal`.
```
if (cw_u == ccw_u) return position;                       // equal limits (incl. both 0) -> NO clamp
if ((int32_t)position < (int32_t)cw_limit)  return min;
if ((int32_t)position > (int32_t)ccw_limit) return max;
```
- The comparison is a plain signed compare. It is **not wrap-aware**, and it is done in the homed frame.
- **min == max (e.g. both 0): no clamping** (multi-turn / step usage).
- **min > max:** every goal becomes either `min` (if goal < min) or `max` (otherwise).
- There is also an absolute clamp of ±8388607 (pid_motor.c:244-250).
- Negative goals (bit 15) are possible and clamp to min when min is 0.

## 6. Lock (55) and EEPROM

**Lock gates flash persistence only, not write permission.**
- `reg_write` always updates RAM for writable bytes (main.c:449-457).
- Then `reg_write_side_effects` (servo_regs.c:309-341) runs:
  ```
  if (sr[SR_LOCK] != 0) return;
  ... if ((reg_permissions[idx] & 4) && (reg_permissions[idx] & 2)) { byte_write(eeprom_ctrl_arr, mapped, regs[idx]); any_saved = 1; }
  if (any_saved) eeprom_save_byte_internal(eeprom_ctrl_arr);
  ```
- **Lock=0:** writes to EEPROM-backed writable regs (4-39, 50-53, 78-86) are flashed immediately, once per packet.
- **Lock≠0:** RAM only, lost at power-off.
- Exception: position calibration (Torque_Enable=128 / 0x0B) saves Homing_Offset to flash even when locked.
- Lock itself is RAM (main.c:63-64).

**Power-on value of Lock:**
- The factory-equivalent init sets **Lock=1** (uart_subsys.c:150: `sr[SR_LOCK] = 1;`, "matches factory init").
- **[reimpl]** main.c then forces **Lock=0** after init (main.c:952-956).
- For a simulator of the *factory* servo, use Lock=1 at power-on.
- FACTORY_RESET also sets Lock=1, via `usart1_baud_init`.

**EEPROM load at boot** (`pwm_composite_init`, i2c.c:455-460, which calls `servo_regs_load_eeprom`, `eeprom_page_load_defaults` and `usart1_baud_init`):
- If the version bytes are not {3,…,9}, factory defaults load (servo_regs.c:153-163; defaults at main.c:211-269).
- Defaults:
  - ID: reg5=1
  - Position limits: 0 / 4095
  - Max_Torque: 1000
  - Phase: 0x0C
  - Unloading: 0x2C
  - LED alarm: 0x2F
  - P/D/I: 32/32/0
  - Punch: 16
  - Dead zones: 1/1
  - Protection current: 310
  - reg30: 1
  - Homing: 85
  - Mode: 0
  - Regs 34/35/36: 20/200/80
  - Speed P/I: 10/200
  - Reg 38: 200
- The blank-EEPROM defaults set **reg6=1** (500k) and **reg4=0**. These look like a reimpl slip, because the README says the default baud is 0 (1 Mbps).

## 7. Torque_Limit (48) vs Max_Torque_Limit (16)

- **Power-on:** `usart1_baud_init` (uart_subsys.c:140-186) sets Torque_Limit = Max_Torque_Limit.
  - Line 149: `*(uint16_t *)(sr + SR_MAX_OUTPUT_LO) = *(uint16_t *)(sr + SR_MAX_TORQUE_LO);`
  - The same function also sets Torque_Enable=0, Acceleration=0, Goal_Position=0, Goal_Velocity=0, Lock=1, reg64=0, Status=0, Moving=0, and regs 67-68=0 (lines 145-156).
- **Also reset by:** FACTORY_RESET (uart_subsys.c:475).
- **Not reset by:** torque disable, mode change, or writing reg 16. Writing reg 16 does not propagate to 48 until reboot or factory reset, and nothing enforces 48 ≤ 16.
- **What it limits:** reg 48 is the ±clamp on the output in modes 0/1/3 (pid.c:1151-1168, 821-836), mode 2 (motor.c:209-214) and mode 4 (pid.c:951-963).
- **Hardware duty clamp:** separately, the duty is clamped to the PWM period of **970** (motor.c:274, pid_motor.c:102-106; `PWM_MAX_DUTY 0x3CA`).

## 8. Present_Load and protections

**Present_Load (60)** = the signed PWM output command `PWM_OUTPUT` (pwm_ctrl+6), sign-magnitude **bit 10** (pid.c:406-414):
```
if (spd_raw < 0) speed = ((uint16_t)(-spd_raw)) | PWM_GOAL_SIGN_BIT; else speed = (uint16_t)spd_raw;
```
- **Units:** PWM duty counts. Full scale is 970 (the hardware period), further capped by Torque_Limit, so it is about 0.1 % duty. It is *not* measured current.
- **Sign** is taken before the Phase bit-0 direction inversion (motor.c:279-285).
- The position-loop error is `present − goal` (pid.c:988), so the raw output is positive when present > goal.
- It is forced to 0 while torque ≠ 1 (pid.c:647, 660).

**Present_Velocity (58)** = the encoder delta over `1000/reg82` samples (default reg82=50, i.e. a 20-sample window), wrap-corrected (adc.c:25-70).
- It is multiplied by 50 when Phase bit 2 is set (pid.c:203-213, 390-404). Sign is bit 15.
- With Phase bit 2 set, Goal_Velocity and Present_Velocity end up in the same unit.
- Speeds below reg80 (default 2) read as 0 (adc.c:64-68).

**Present_Current (69)** = (ADC>>2) minus the power-on baseline, sign bit 15 (adc.c:98-126, pid.c:460-471). It is 0 if Phase bit 5 is set.

**Protections** (these are output-path actions; only the over-current protection changes Torque_Enable):

| Status bit | Trigger | Action |
|---|---|---|
| bit3 over-current | `|current| ≥ reg28-29` for more than reg38×10 ticks (`overload_protect`, motion.c:416-452). If reg28 or reg38 is 0 the bit is cleared. It clears when the current drops below the threshold *and* Torque_Enable==1 | **If Unloading (19) bit3 is set: Torque_Enable=0** (motion.c:445-450). This is the only protection that turns torque off |
| bit5 stall / "overload" | When \|output\| > **Overload_Torque(36)×10** the servo is "running". A counter then increments each tick. The counter resets if the accumulated speed exceeds 50. If counter > **Protection_Time(35)×10**, bit 5 is set (`speed_stall_check`, pid.c:256-382) | If reg19 bit5 is set: the **output is clamped to ±Protective_Torque(34)×10**, keeping its sign (`motor_safety_halt` action 2, motor.c:347-361). The servo keeps pushing at the reduced level. Bit 5 auto-clears when the output falls under reg34×10 in the stall direction (pid.c:350-381) or when torque ≠ 1 (pid.c:277-289) |
| bit2 over-temp | Temp > reg13 for more than 50 ticks; clears when temp + 5 < reg13 (motion.c:382-409) | If reg19 bit2 is set: output = 0 and the setpoint resets to the current position (`force_stop`, motor.c:364-370). Torque_Enable is unchanged |
| bit0 voltage | V < reg15 immediately, or V > reg14 for more than 51 ticks (motor.c:141-168) | If reg19 bit0 is set: same as over-temp (output 0) |
| bit1 encoder/I2C | I2C error or value > 4095; clears on a good read (encoder.c:238-266) | If reg19 bit1 is set: output 0 in modes other than 2 (i2c.c:324-333) |

- Defaults: reg19 = 0x2C (over-temp, over-current and stall enabled).
- **[reimpl]** extra: `current_limit_apply` proportionally ramps the output ceiling down when the on-phase ADC exceeds reg28 (pid.c:51-76).
- Integration of the position I-term is paused while `Status & Unloading` is non-zero (pid.c:1049-1054).

## 9. Operating modes (reg 33)

| Mode | Behaviour |
|---|---|
| 0 position | Absolute goal = reg30 × goal (bit-15 sign), clamped to the limits. Trapezoidal profile: Goal_Velocity is the max speed, Acceleration is the step size (pid.c:548-588, motion.c). PID on the multi-turn position (pid.c:1116-1170). |
| 1 velocity | Goal_Velocity (bit-15 sign) is ramped by Acceleration; PI control with reg37 and reg39, plus punch, clamped ±reg48 (pid.c:598-626, 789-838). **No multi-turn; Present_Position is the raw angle with no homing offset** (encoder.c:163-167). |
| 2 PWM | Open loop: output = reg44 (bit-10 sign), clamped ±reg48, zero if torque ≠ 1 (motor.c:181-235). |
| 3 step | **Relative:** `goal = previous_goal + reg30 × goal_reg` (pid_motor.c:236-241). Limits still apply unless min == max. Multi-turn tracker active. Present_Position = remaining distance (§3). README calls this "Multi-turn … without angle limits" (README.md:247); the code shows step semantics. |
| 4 | **[reimpl]** Current PI on reg44 (pid.c:885-968). Not in the factory firmware. |

**Changing the mode register to a different value** (uart_subsys.c:891-912):
- resets the turn count to 0 (`encoder_set_initial(...,0)`);
- sets Goal_Velocity=0, Acceleration=0 and **Torque_Enable=0**;
- re-initialises the profile and the velocity sampler.

Writing the same mode value does nothing. Mode is EEPROM-backed, so it persists if Lock=0.

**Acceleration note:** a write to reg 41 runs `pid_update_speed`. If reg85 (default 100) is non-zero and smaller than the written value, **reg 41 is rewritten to reg85**, so 254 reads back as 100. Acceleration 0 means reg86×reg85, the maximum (pid_motor.c:192-213).

## 10. Status (65) and Moving (66)

**Status bits:**
- bit0 voltage
- bit1 encoder/I2C
- bit2 over-temperature
- bit3 over-current
- bit5 stall/overload
- Bits 4, 6 and 7: not found (never set).

Reset to 0 at power-on and factory reset (uart_subsys.c:152). Sent verbatim as the error byte of every status packet. The LED blinks per the reg20 mask (led.c:113-164).

**Moving (66)** (`adc_overload_check`, adc.c:129-153, run on each encoder sample):
- Modes 1, 2, 4: `Moving = (|measured speed| ≥ reg80)` (adc.c:59-69, 133-137).
- Modes 0, 3:
  - Moving = 1 if the motion profile has not reached its target (`pid_state[4]`, set by pid.c:577-587);
  - otherwise Moving = 0 once the measured speed is also below reg80;
  - otherwise the previous value is kept.
- The profile flag is cleared while torque is off (pid.c:651).
