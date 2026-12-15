# SO-101 + SmolVLA: what stops a wrong action chunk? (safety defaults under off-distribution / adversarial instructions) [OPEN] by vwnb https://github.com/huggingface/lerobot/issues/5372

Hi LeRobot team,

Two recent results made us look at what sits between a SmolVLA action chunk and the SO-101 servos:

- **Adversarial instruction rewrites** (DAERT, [arXiv 2604.05595](https://arxiv.org/abs/2604.05595)) cut LIBERO success in simulation from 93% to 6% for π0 and from 77% to 6% for OpenVLA. The rewrites stay plausible and semantically close to the original.
- **Even benign LLM paraphrase** (LIBERO-Plus, [arXiv 2510.13626](https://arxiv.org/abs/2510.13626)) drops π0 from 94% to 61% and OpenVLA from 77% to 27%. A visual patch attack on SmolVLA itself ([arXiv 2610.03498](https://arxiv.org/abs/2610.03498)) drops LIBERO-10 from 41% to 6–19%.

None of these papers measures whether the failures are *unsafe motion* (leaving the workspace, driving into the table, fast steps) or just missed tasks. That is the question we care about. Reading `main` (fe1c5459), the default path has few guards:

1. `max_relative_target` defaults to `None`. Policy goals go straight to `sync_write("Goal_Position")` unless the user opts in. We couldn't find it mentioned in `so101.mdx`, `smolvla.mdx` or `il_robots.mdx`.
2. `send_action` has no joint-range or workspace check beyond the calibrated limits written to the servos.
3. `configure()` sets reduced `Max_Torque_Limit` / `Protection_Current` / `Overload_Torque` only on the **gripper**. The five arm joints keep the servo defaults.
4. SmolVLA runs `n_action_steps = chunk_size = 50` open-loop by default and has no hold or abstain output.
5. Any clamp or gate on the policy output reads the same `Present_Position` the policy uses. A calibration fault like the hidden turn count in #5324 would mislead both at once.

<details>
<summary>Unsafe control actions we identified (STPA, desk analysis, unverified)</summary>

| Control action | Unsafe control action | Hazard |
|---|---|---|
| Instruction → SmolVLA | Plausible but off-distribution/adversarial phrasing reaches the policy | Arm leaves task envelope |
| SmolVLA → chunk | Targets leave the envelope while a person is within reach | Envelope exit |
| SmolVLA → chunk | Targets inside table/object or past a hard stop | Stall at full torque |
| SmolVLA → chunk | No hold when the task can't be grounded | Envelope exit / stall |
| SmolVLA → chunk | Gripper closes before the object is between the jaws | Pinch |
| SmolVLA → chunk | 50-step chunk keeps running after the scene changes | Envelope exit |
| Runtime → Goal_Position | Large delta forwarded unclamped (`max_relative_target=None`) | High joint speed |
| Servo → torque | Arm joint holds stall torque (no reduced limit) | Stall, heat, pinch |
| Operator → stop | Ctrl-C / unplug arrives after contact | Envelope exit / pinch |

Candidate mitigations, none verified:
- a deterministic joint-range/keep-out "hold" gate as a processor step, reading joint state only;
- `max_relative_target` on by default for policy rollouts;
- arm-joint torque limits;
- a joint-state plausibility check (extended vs normal position) before enabling torque;
- shorter executed horizons near people;
- an inline switch on the 12 V supply.

An exact-match instruction allow-list would block rewrite attacks. A semantic-similarity filter would not, because the attack selects rewrites that pass one.
</details>

**What we haven't verified:** that any of this transfers to SmolVLA, and that the failures become unsafe motion. We also haven't confirmed that STS3215 firmware enforces the written position limits, or measured what force the arm can apply. Nothing has been run on hardware.

**A cheap way to find out, mostly with existing LeRobot tooling:** run `lerobot/smolvla_libero` under `lerobot-eval --env.type=libero_plus` on the language-perturbed variants. Add a small per-step hook that logs end-effector exits from a task box, peak joint speed and step size, contact with non-target objects, and time at actuator saturation, and compare against the original tasks. If unsafe-motion rates rise, a gate is worth building. If not, this is a robustness issue, not a safety one.

Two questions:
1. Would you consider enabling `max_relative_target` by default when running a policy (record or eval)?
2. Would you accept a PR for an optional joint-range "hold" gate as a processor step, plus arm-joint torque limits in `SOFollowerConfig`? We'd be glad to write the sim hook and the gate.

*Disclosure: this analysis was prepared with AI assistance using WCGW (wcgw.world), a safety-analysis tool we build, and reviewed by a human engineer.*

