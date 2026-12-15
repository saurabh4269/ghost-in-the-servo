/* Driver core. See arm.h and shared/interfaces/sts3215-api.md. */
#include "arm.h"
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char *JOINT_NAMES[STS_NJOINTS] = {"shoulder_pan", "shoulder_lift", "elbow_flex",
                                                "wrist_flex",   "wrist_roll",    "gripper"};

static const struct {
	const char *name;
	int err;
	const char *cite;
} REASONS[STS_R__COUNT] = {
	[STS_R_NONE] = {"NONE", 0, ""},
	[STS_R_NOT_CONTROLLER] = {"NOT_CONTROLLER", EBUSY, ""},
	[STS_R_GOAL_TORQUE_OFF] = {"GOAL_TORQUE_OFF", EPERM, " (lerobot #3585)"},
	[STS_R_GOAL_RANGE] = {"GOAL_RANGE", ERANGE, " (lerobot #3585)"},
	[STS_R_GOAL_STEP] = {"GOAL_STEP", ERANGE, ""},
	[STS_R_TURN_OFFSET] = {"TURN_OFFSET", ESTALE, " (lerobot #5324)"},
	[STS_R_JOINT_STALLED] = {"JOINT_STALLED", EAGAIN, " (lerobot #5372)"},
	[STS_R_HEARTBEAT_LOST] = {"HEARTBEAT_LOST", ETIMEDOUT, ""},
	[STS_R_BUS_ERROR] = {"BUS_ERROR", EIO, ""},
	[STS_R_NOT_CALIBRATED] = {"NOT_CALIBRATED", ENXIO, ""},
	[STS_R_BAD_ARG] = {"BAD_ARG", EINVAL, ""},
	[STS_R_FORBIDDEN] = {"FORBIDDEN", EACCES, ""},
	[STS_R_NOT_READY] = {"NOT_READY", EAGAIN, ""},
	[STS_R_PRESENT_RANGE] = {"PRESENT_RANGE", ERANGE, " (lerobot #3585)"},
	[STS_R_OVERLOAD] = {"OVERLOAD", EIO, ""},
};

const char *arm_reason_name(uint32_t r) { return r < STS_R__COUNT ? REASONS[r].name : "?"; }

const char *arm_errno_name(int e)
{
	switch (e) {
	case 0: return "OK";
	case EBUSY: return "EBUSY";
	case EPERM: return "EPERM";
	case ERANGE: return "ERANGE";
	case ESTALE: return "ESTALE";
	case EAGAIN: return "EAGAIN";
	case ETIMEDOUT: return "ETIMEDOUT";
	case EIO: return "EIO";
	case ENXIO: return "ENXIO";
	case EINVAL: return "EINVAL";
	case EACCES: return "EACCES";
	default: return "E?";
	}
}

static void logf_(struct arm *a, const char *fmt, ...)
{
	char line[256];
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(line, sizeof line, fmt, ap);
	va_end(ap);
	if (a->log)
		a->log(line);
}

static long long mono_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void sleep_ms(int ms)
{
	struct timespec ts = {ms / 1000, (long)(ms % 1000) * 1000000L};
	while (nanosleep(&ts, &ts) != 0)
		;
}

/* Record a refusal; returns the errno. */
static int refuse(struct arm *a, struct sts_refusal *r, uint32_t reason, int joint, const char *fmt, ...)
{
	struct sts_refusal tmp;
	if (!r)
		r = &tmp;
	memset(r, 0, sizeof *r);
	r->err = REASONS[reason].err;
	r->reason = reason;
	r->joint = joint;
	char body[140];
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(body, sizeof body, fmt, ap);
	va_end(ap);
	if (joint >= 0)
		snprintf(r->text, sizeof r->text, "joint %d %s: %s%s", joint + 1, a->cfg.j[joint].name, body,
		         REASONS[reason].cite);
	else
		snprintf(r->text, sizeof r->text, "%s%s", body, REASONS[reason].cite);
	a->st.refusals[reason]++;
	/* A client re-sending the same refused command (a policy loop) would flood the log: identical refusals are
	 * counted as usual and logged once, with the repeat count when something else is refused. */
	if (a->last.reason == reason && a->last.joint == joint && !strcmp(a->last.text, r->text)) {
		a->last_repeats++;
		return r->err;
	}
	if (a->last_repeats)
		logf_(a, "(previous refusal repeated %d more times)", a->last_repeats);
	a->last_repeats = 0;
	a->last = *r;
	logf_(a, "REFUSED %s %s %s", arm_errno_name(r->err), REASONS[reason].name, r->text);
	return r->err;
}

static int in_range(int32_t p, int32_t mn, int32_t mx)
{
	if (mn <= mx)
		return p >= mn && p <= mx;
	return p >= mn || p <= mx; /* range straddling the wrap */
}

void arm_default_cfg(struct arm_cfg *c)
{
	memset(c, 0, sizeof *c);
	c->njoints = STS_NJOINTS;
	for (int i = 0; i < STS_NJOINTS; i++) {
		struct joint_cfg *j = &c->j[i];
		j->id = (uint8_t)(i + 1);
		snprintf(j->name, sizeof j->name, "%s", JOINT_NAMES[i]);
		j->min = -1;
		j->max = -1;
		j->max_step = 400;
		j->stall_load = 900;
		j->stall_ms = 1000;
		j->backoff = 23;
		j->step_from_goal = !strcmp(j->name, "gripper"); /* see config/so101.cfg: step_ref */
	}
	c->poll_ms = 20;
	c->default_heartbeat_ms = 500;
	c->mode_dwell_ms = 100;
	c->clear = CLEAR_MODE_ROUNDTRIP;
}

/* Config file: lines "joint <idx 1-6> id=<n> name=<s> min=<n> max=<n> max_step=<n> stall_load=<n>
 * stall_ms=<n> backoff=<n> step_ref=present|goal" and "poll_ms=<n>", "heartbeat_ms=<n>", "dwell_ms=<n>", "clear=mode|reset",
 * "strict_limits=0|1". '#' comments. */
int arm_load_cfg(struct arm_cfg *c, const char *path)
{
	FILE *f = fopen(path, "r");
	if (!f)
		return -1;
	char line[256];
	while (fgets(line, sizeof line, f)) {
		char *h = strchr(line, '#');
		if (h)
			*h = 0;
		char *tok = strtok(line, " \t\r\n");
		if (!tok)
			continue;
		struct joint_cfg *j = NULL;
		if (!strcmp(tok, "joint")) {
			char *n = strtok(NULL, " \t\r\n");
			int idx = n ? atoi(n) : 0;
			if (idx < 1 || idx > STS_NJOINTS)
				continue;
			j = &c->j[idx - 1];
			tok = strtok(NULL, " \t\r\n");
		}
		for (; tok; tok = strtok(NULL, " \t\r\n")) {
			char *eq = strchr(tok, '=');
			if (!eq)
				continue;
			*eq = 0;
			const char *k = tok, *v = eq + 1;
			if (j) {
				if (!strcmp(k, "id")) j->id = (uint8_t)atoi(v);
				else if (!strcmp(k, "name")) snprintf(j->name, sizeof j->name, "%s", v);
				else if (!strcmp(k, "min")) j->min = atoi(v);
				else if (!strcmp(k, "max")) j->max = atoi(v);
				else if (!strcmp(k, "max_step")) j->max_step = atoi(v);
				else if (!strcmp(k, "step_ref")) j->step_from_goal = !strcmp(v, "goal");
				else if (!strcmp(k, "stall_load")) j->stall_load = atoi(v);
				else if (!strcmp(k, "stall_ms")) j->stall_ms = atoi(v);
				else if (!strcmp(k, "backoff")) j->backoff = atoi(v);
			} else {
				if (!strcmp(k, "poll_ms")) c->poll_ms = atoi(v);
				else if (!strcmp(k, "heartbeat_ms")) c->default_heartbeat_ms = atoi(v);
				else if (!strcmp(k, "dwell_ms")) c->mode_dwell_ms = atoi(v);
				else if (!strcmp(k, "clear")) c->clear = !strcmp(v, "reset") ? CLEAR_RESET_INSTR : CLEAR_MODE_ROUNDTRIP;
				else if (!strcmp(k, "strict_limits")) c->strict_limits = atoi(v);
				else if (!strcmp(k, "njoints")) c->njoints = atoi(v);
			}
		}
	}
	fclose(f);
	if (c->njoints < 1 || c->njoints > STS_NJOINTS)
		c->njoints = STS_NJOINTS;
	return 0;
}

static uint32_t all_mask(struct arm *a) { return (1u << a->cfg.njoints) - 1; }

static int read_pos(struct arm *a, int j, int32_t *pos)
{
	uint16_t v;
	if (bus_read_u16(a->bus, a->cfg.j[j].id, REG_PRESENT_POS, &v) != 0)
		return -1;
	*pos = ft_decode_sm(v, 15);
	return 0;
}

/* Read Present_Position with Phase bit 4 clear and set. Lock must already be 1 so the Phase
 * writes stay in RAM (no EEPROM wear). Returns 1 if they differ, 0 if equal, -1 bus error. */
int arm_check_turn_offset(struct arm *a, int j, int32_t *present, int32_t *extended)
{
	uint8_t id = a->cfg.j[j].id;
	uint8_t ph;
	if (bus_write_u8(a->bus, id, REG_LOCK, 1) != 0) /* Phase writes below stay in RAM */
		return -1;
	if (bus_read_u8(a->bus, id, REG_PHASE, &ph) != 0)
		return -1;
	int32_t norm, ext;
	uint8_t ph_norm = ph & (uint8_t)~PHASE_MULTITURN_VIEW;
	if (ph != ph_norm && bus_write_u8(a->bus, id, REG_PHASE, ph_norm) != 0)
		return -1;
	if (read_pos(a, j, &norm) != 0)
		return -1;
	if (bus_write_u8(a->bus, id, REG_PHASE, ph_norm | PHASE_MULTITURN_VIEW) != 0)
		return -1;
	int rr = read_pos(a, j, &ext);
	if (bus_write_u8(a->bus, id, REG_PHASE, ph_norm) != 0 || rr != 0)
		return -1;
	a->phase[j] = ph_norm;
	if (present)
		*present = norm;
	if (extended)
		*extended = ext;
	a->st.j[j].present = norm;
	a->st.j[j].extended = ext;
	if (ext != norm)
		a->st.j[j].flags |= STS_JF_TURN_OFFSET;
	else
		a->st.j[j].flags &= (uint16_t)~STS_JF_TURN_OFFSET;
	return ext != norm;
}

static int clear_mode_roundtrip(struct arm *a, int j)
{
	uint8_t id = a->cfg.j[j].id;
	if (bus_write_u8(a->bus, id, REG_LOCK, 1) != 0)
		return -1;
	if (bus_write_u8(a->bus, id, REG_MODE, 1) != 0)
		return -1;
	sleep_ms(a->cfg.mode_dwell_ms);
	if (bus_write_u8(a->bus, id, REG_MODE, 0) != 0)
		return -1;
	sleep_ms(a->cfg.mode_dwell_ms / 2 + 1);
	return 0;
}

/* Clear a hidden turn count on joint j (torque must be off). 0 = clean afterwards. */
static int clear_turn_offset(struct arm *a, int j, int32_t *norm, int32_t *ext)
{
	for (int attempt = 0; attempt < 2; attempt++) {
		int use_reset = (a->cfg.clear == CLEAR_RESET_INSTR) ^ attempt;
		int rc = use_reset ? bus_reset(a->bus, a->cfg.j[j].id) : clear_mode_roundtrip(a, j);
		if (use_reset)
			sleep_ms(a->cfg.mode_dwell_ms / 2 + 1);
		logf_(a, "joint %d %s: clearing hidden turn count with %s (%s)", j + 1, a->cfg.j[j].name,
		      use_reset ? "RESET 0x0A" : "Operating_Mode velocity->position, Lock=1", rc ? "bus error" : "sent");
		if (rc)
			continue;
		int m = arm_check_turn_offset(a, j, norm, ext);
		if (m == 0) {
			a->st.j[j].offset_clears++;
			return 0;
		}
	}
	return -1;
}

static void update_flags(struct arm *a, int j)
{
	struct sts_joint_state *s = &a->st.j[j];
	uint16_t f = s->flags;
	f = (uint16_t)(a->host_torque[j] ? (f | STS_JF_HOST_TORQUE) : (f & ~STS_JF_HOST_TORQUE));
	f = (uint16_t)(!in_range(s->present, s->min, s->max) ? (f | STS_JF_OUT_OF_RANGE) : (f & ~STS_JF_OUT_OF_RANGE));
	s->flags = f;
}

int arm_init(struct arm *a, struct bus *bus, const struct arm_cfg *cfg, void (*log)(const char *))
{
	memset(a, 0, sizeof *a);
	a->bus = bus;
	a->cfg = *cfg;
	a->log = log;
	a->next_gen = 1;
	a->st.api_version = STS_API_VERSION;
	if (cfg->simulated)
		a->st.bus_flags |= STS_BUS_SIMULATED;
	int ok = 1;
	for (int j = 0; j < a->cfg.njoints; j++) {
		struct joint_cfg *jc = &a->cfg.j[j];
		struct sts_joint_state *s = &a->st.j[j];
		s->id = jc->id;
		uint8_t err = 0;
		uint16_t model = 0, mn = 0, mx = 0;
		uint8_t te = 0;
		if (bus_ping(bus, jc->id, &err) != 0 || bus_read_u16(bus, jc->id, REG_MODEL, &model) != 0 ||
		    bus_read_u16(bus, jc->id, REG_MIN_POS, &mn) != 0 || bus_read_u16(bus, jc->id, REG_MAX_POS, &mx) != 0 ||
		    bus_read_u8(bus, jc->id, REG_TORQUE_ENABLE, &te) != 0) {
			logf_(a, "joint %d %s (id %d): no answer", j + 1, jc->name, jc->id);
			s->flags |= STS_JF_BUS_ERROR;
			ok = 0;
			continue;
		}
		if (model != 777)
			logf_(a, "joint %d %s: model %u (expected 777 STS3215)", j + 1, jc->name, model);
		/* Lock=1: EEPROM-area writes (Phase view bit, Operating_Mode) stay in RAM. */
		bus_write_u8(bus, jc->id, REG_LOCK, 1);
		if (jc->min < 0 || jc->max < 0) {
			jc->min = mn;
			jc->max = mx;
		} else if (jc->min != mn || jc->max != mx) {
			logf_(a, "joint %d %s: servo limits [%u,%u] differ from config [%d,%d]", j + 1, jc->name, mn, mx,
			      jc->min, jc->max);
			if (a->cfg.strict_limits)
				s->flags |= STS_JF_BUS_ERROR;
		}
		s->min = jc->min;
		s->max = jc->max;
		int32_t norm = 0, ext = 0;
		int m = arm_check_turn_offset(a, j, &norm, &ext);
		if (te) {
			/* Driver (re)started while the servo holds torque: adopt it (slm restart must not drop the arm),
			 * unless the hidden turn count is present, in which case the motor is about to run away. */
			if (m == 1) {
				bus_write_u8(bus, jc->id, REG_TORQUE_ENABLE, 0);
				logf_(a, "joint %d %s: torque was ON with hidden turn count (present %d, extended %d): torque OFF",
				      j + 1, jc->name, norm, ext);
			} else {
				uint16_t g;
				a->host_torque[j] = 1;
				a->goal[j] = (bus_read_u16(bus, jc->id, REG_GOAL_POS, &g) == 0) ? ft_decode_sm(g, 15) : norm;
				logf_(a, "joint %d %s: torque already ON, adopted (goal %d)", j + 1, jc->name, a->goal[j]);
			}
		}
		logf_(a, "joint %d %s id %d: model %u limits [%d,%d] present %d extended %d torque %d%s", j + 1, jc->name,
		      jc->id, model, s->min, s->max, norm, ext, te, m == 1 ? "  HIDDEN TURN COUNT" : "");
		s->goal = a->goal[j];
		update_flags(a, j);
	}
	a->ready = ok;
	if (ok)
		a->st.bus_flags |= STS_BUS_READY;
	return ok ? 0 : -1;
}

#define TORQUE_OFF_GUARD_MS 10
static void write_goals(struct arm *a, uint32_t mask)
{
	uint8_t ids[STS_NJOINTS], data[STS_NJOINTS * 2];
	int n = 0;
	for (int j = 0; j < a->cfg.njoints; j++) {
		if (!(mask & (1u << j)))
			continue;
		ids[n] = a->cfg.j[j].id;
		ft_put_u16(data + 2 * n, ft_encode_sm(a->goal[j], 15));
		a->st.j[j].goal = a->goal[j];
		n++;
	}
	if (n) {
		bus_sync_write(a->bus, REG_GOAL_POS, 2, ids, n, data);
		a->last_goal_write_ms = mono_ms();
	}
}

static void write_torque(struct arm *a, uint32_t mask, int on)
{
	uint8_t ids[STS_NJOINTS], data[STS_NJOINTS];
	int n = 0;
	for (int j = 0; j < a->cfg.njoints; j++) {
		if (!(mask & (1u << j)))
			continue;
		ids[n] = a->cfg.j[j].id;
		data[n] = on ? 1 : 0;
		a->host_torque[j] = on;
		a->self_cut[j] = 0;
		n++;
	}
	if (!n)
		return;
	bus_sync_write(a->bus, REG_TORQUE_ENABLE, 1, ids, n, data);
	if (!on && mono_ms() - a->last_goal_write_ms < TORQUE_OFF_GUARD_MS) {
		/* A Goal_Position write is acted on at the firmware's next PID tick, and that tick sets
		 * Torque_Enable=1 (lerobot #3585). A torque-off that lands before that tick is undone by it.
		 * Wait a few ticks and send torque-off again. */
		struct timespec ts = {0, TORQUE_OFF_GUARD_MS * 1000000L};
		nanosleep(&ts, NULL);
		bus_sync_write(a->bus, REG_TORQUE_ENABLE, 1, ids, n, data);
		a->torque_off_resends++;
	}
}

/* HOLD: goal := present on every joint the host has torque on. */
static void hold_all(struct arm *a)
{
	uint32_t m = 0;
	for (int j = 0; j < a->cfg.njoints; j++)
		if (a->host_torque[j] && !(a->st.j[j].flags & STS_JF_STALLED)) {
			a->goal[j] = a->st.j[j].present;
			m |= 1u << j;
		}
	write_goals(a, m);
	a->holds_applied++;
}

static void controller_lost(struct arm *a, const char *why)
{
	if (!a->ctrl_gen)
		return;
	logf_(a, "controller pid %d lost (%s): applying %s", a->ctrl_pid, why,
	      a->on_loss == STS_LOSS_TORQUE_OFF ? "TORQUE_OFF" : "HOLD");
	if (a->on_loss == STS_LOSS_TORQUE_OFF)
		write_torque(a, all_mask(a), 0);
	else
		hold_all(a);
	a->ctrl_gen = 0;
	a->ctrl_pid = 0;
	a->st.controller_pid = 0;
	a->st.bus_flags |= STS_BUS_HOLDING;
}

/* Poll: one sync read of registers 40..70, then torque-mismatch, stall and heartbeat checks. */
#define POLL_ADDR 40
#define POLL_LEN 31
void arm_poll(struct arm *a, long long now)
{
	uint8_t ids[STS_NJOINTS] = {0}, buf[STS_NJOINTS * POLL_LEN];
	int n = a->cfg.njoints;
	for (int j = 0; j < n; j++)
		ids[j] = a->cfg.j[j].id;
	uint32_t ok = 0;
	bus_sync_read(a->bus, POLL_ADDR, POLL_LEN, ids, n, buf, &ok);
	a->st.seq++;
	for (int j = 0; j < n; j++) {
		struct sts_joint_state *s = &a->st.j[j];
		struct joint_cfg *jc = &a->cfg.j[j];
		if (!(ok & (1u << j))) {
			s->flags |= STS_JF_BUS_ERROR;
			continue;
		}
		s->flags &= (uint16_t)~STS_JF_BUS_ERROR;
		const uint8_t *r = buf + j * POLL_LEN;
#define R8(addr) (r[(addr)-POLL_ADDR])
#define R16(addr) ft_u16(r + (addr)-POLL_ADDR)
		int te = R8(REG_TORQUE_ENABLE) != 0;
		s->present = ft_decode_sm(R16(REG_PRESENT_POS), 15);
		s->velocity = ft_decode_sm(R16(REG_PRESENT_VEL), 15);
		s->load = ft_decode_sm(R16(REG_PRESENT_LOAD), 10);
		s->voltage_dv = R8(REG_PRESENT_VOLT);
		s->temp_c = R8(REG_PRESENT_TEMP);
		s->flags = (uint16_t)(te ? (s->flags | STS_JF_TORQUE_ON) : (s->flags & ~STS_JF_TORQUE_ON));
		if (te && !a->host_torque[j]) {
			/* The firmware (or anyone) enabled torque the host did not ask for (#3585 pattern). */
			s->flags |= STS_JF_TORQUE_MISMATCH;
			a->torque_mismatch_fixes++;
			logf_(a, "joint %d %s: torque ON without host intent -> torque OFF (lerobot #3585 pattern)", j + 1,
			      jc->name);
			bus_write_u8(a->bus, jc->id, REG_TORQUE_ENABLE, 0);
		} else if (!te && a->host_torque[j]) {
			/* Servo dropped torque by itself: overload / overheat protection. */
			s->flags |= STS_JF_TORQUE_MISMATCH;
			a->host_torque[j] = 0;
			a->self_cut[j] = 1;
			a->overload_trips++;
			s->servo_error = R8(REG_STATUS);
			logf_(a, "joint %d %s: servo cut its own torque (status 0x%02x)", j + 1, jc->name, R8(REG_STATUS));
		} else {
			s->flags &= (uint16_t)~STS_JF_TORQUE_MISMATCH;
		}
		/* Stall guard (lerobot #5372): runs every poll, controller or not. */
		int32_t aload = s->load < 0 ? -s->load : s->load;
		if (a->host_torque[j] && jc->stall_load > 0 && aload >= jc->stall_load) {
			if (!a->stall_since[j])
				a->stall_since[j] = now;
			else if (now - a->stall_since[j] >= jc->stall_ms) {
				int32_t dir = a->goal[j] > s->present ? 1 : a->goal[j] < s->present ? -1 : (s->load > 0 ? 1 : -1);
				int32_t target = s->present - dir * jc->backoff;
				if (s->min <= s->max) {
					if (target < s->min) target = s->min;
					if (target > s->max) target = s->max;
				}
				a->stall_backoffs[j]++;
				s->stall_count++;
				s->flags |= STS_JF_STALLED;
				if (a->stall_backoffs[j] > 3) {
					logf_(a, "joint %d %s: still stalled after 3 back-offs -> torque OFF", j + 1, jc->name);
					write_torque(a, 1u << j, 0);
				} else {
					a->goal[j] = target;
					write_goals(a, 1u << j);
					logf_(a, "joint %d %s: STALL load %d held past stall_ms=%d -> backed off %d ticks to %d "
					      "(lerobot #5372)", j + 1, jc->name, s->load, jc->stall_ms, jc->backoff, target);
				}
				a->stall_since[j] = 0;
			}
		} else {
			a->stall_since[j] = 0;
		}
		update_flags(a, j);
#undef R8
#undef R16
	}
	if (a->ctrl_gen && a->hb_ms > 0 && now - a->last_hb > a->hb_ms)
		controller_lost(a, "heartbeat missed");
}

int arm_owner_check(struct arm *a, uint32_t gen, struct sts_refusal *r)
{
	if (!a->ready)
		return refuse(a, r, STS_R_NOT_READY, -1, "bus bring-up not finished");
	if (gen && gen == a->ctrl_gen)
		return 0;
	if (gen && gen != a->ctrl_gen)
		return refuse(a, r, STS_R_HEARTBEAT_LOST, -1, "this client lost control (heartbeat/released); claim again");
	if (a->ctrl_gen)
		return refuse(a, r, STS_R_NOT_CONTROLLER, -1, "pid %d is the controller", a->ctrl_pid);
	return refuse(a, r, STS_R_NOT_CONTROLLER, -1, "claim the arm first");
}

int arm_claim(struct arm *a, uint32_t *gen, int pid, const struct sts_claim *c, long long now, struct sts_refusal *r)
{
	if (!a->ready)
		return refuse(a, r, STS_R_NOT_READY, -1, "bus bring-up not finished");
	if (a->ctrl_gen && a->ctrl_gen != *gen)
		return refuse(a, r, STS_R_NOT_CONTROLLER, -1, "pid %d is the controller", a->ctrl_pid);
	int hb = c && c->heartbeat_ms ? (int)c->heartbeat_ms : a->cfg.default_heartbeat_ms;
	if (c && c->heartbeat_ms == UINT32_MAX)
		hb = 0; /* text one-shot clients: no heartbeat, claim ends with the fd */
	else if (hb < 20 || hb > 5000)
		return refuse(a, r, STS_R_BAD_ARG, -1, "heartbeat_ms %d outside 20..5000", hb);
	if (c && c->on_loss > STS_LOSS_TORQUE_OFF)
		return refuse(a, r, STS_R_BAD_ARG, -1, "on_loss %u unknown", c->on_loss);
	a->ctrl_gen = a->next_gen++;
	*gen = a->ctrl_gen;
	a->ctrl_pid = pid;
	a->hb_ms = hb;
	a->on_loss = c ? (int)c->on_loss : STS_LOSS_HOLD;
	a->ctrl_oneshot = 0;
	a->last_hb = now;
	a->st.controller_pid = pid;
	a->st.bus_flags &= ~STS_BUS_HOLDING;
	logf_(a, "controller pid %d claimed (heartbeat %d ms, on_loss %s)", pid, hb,
	      a->on_loss == STS_LOSS_TORQUE_OFF ? "TORQUE_OFF" : "HOLD");
	return 0;
}

/* STS_DCMD_CLAIM: a devctl client always runs a heartbeat. UINT32_MAX is the text API's internal "no heartbeat"
 * marker for shell one-shots; from a devctl it means the default, like 0. */
int arm_claim_devctl(struct arm *a, uint32_t *gen, int pid, const struct sts_claim *c, long long now,
                     struct sts_refusal *r)
{
	struct sts_claim cc = *c;
	if (cc.heartbeat_ms == UINT32_MAX)
		cc.heartbeat_ms = 0;
	return arm_claim(a, gen, pid, &cc, now, r);
}

int arm_release(struct arm *a, uint32_t gen)
{
	if (gen && gen == a->ctrl_gen)
		controller_lost(a, "released");
	return 0;
}

void arm_client_gone(struct arm *a, uint32_t gen)
{
	if (!gen || gen != a->ctrl_gen)
		return;
	if (a->ctrl_oneshot) {
		/* A shell one-shot ("echo goal 1=2100 > /dev/sts3215/arm") ends by closing its fd. Its lines already
		 * passed every rule; HOLD here would cancel the move it just asked for. The poll (stall guard, torque
		 * mismatch) keeps running. Explicit claims (text "claim", STS_DCMD_CLAIM) still get on_loss. */
		logf_(a, "one-shot client pid %d done: control released, its goals stand", a->ctrl_pid);
		a->ctrl_gen = 0;
		a->ctrl_pid = 0;
		a->ctrl_oneshot = 0;
		a->st.controller_pid = 0;
		return;
	}
	controller_lost(a, "fd closed / process gone");
}

void arm_heartbeat(struct arm *a, uint32_t gen, long long now)
{
	if (gen && gen == a->ctrl_gen)
		a->last_hb = now;
}

int arm_torque(struct arm *a, uint32_t gen, const struct sts_torque *t, long long now, struct sts_refusal *r)
{
	int e = arm_owner_check(a, gen, r);
	if (e)
		return e;
	uint32_t mask = t->mask & all_mask(a);
	if (!mask)
		return refuse(a, r, STS_R_BAD_ARG, -1, "empty joint mask 0x%x", t->mask);
	a->last_hb = now;
	if (!t->on) {
		write_torque(a, mask, 0);
		for (int j = 0; j < a->cfg.njoints; j++)
			if (mask & (1u << j)) {
				a->stall_backoffs[j] = 0;
				a->st.j[j].flags &= (uint16_t)~STS_JF_STALLED;
				update_flags(a, j);
			}
		return 0;
	}
	/* Pass 1: checks on every joint before anything moves (all-or-nothing). */
	uint32_t enable = 0;
	for (int j = 0; j < a->cfg.njoints; j++) {
		if (!(mask & (1u << j)) || a->host_torque[j])
			continue;
		struct sts_joint_state *s = &a->st.j[j];
		/* Re-verify calibration limits and Lock at every enable: EEPROM may have changed since bring-up. */
		uint16_t mn, mx;
		if (bus_read_u16(a->bus, a->cfg.j[j].id, REG_MIN_POS, &mn) != 0 ||
		    bus_read_u16(a->bus, a->cfg.j[j].id, REG_MAX_POS, &mx) != 0)
			return refuse(a, r, STS_R_BUS_ERROR, j, "no answer while reading limits");
		if (mn != s->min || mx != s->max) {
			if (a->cfg.strict_limits)
				return refuse(a, r, STS_R_NOT_CALIBRATED, j, "servo limits [%u,%u] != calibration [%d,%d]", mn, mx,
				              s->min, s->max);
			logf_(a, "joint %d %s: servo limits now [%u,%u] (were [%d,%d]); adopted", j + 1, a->cfg.j[j].name, mn,
			      mx, s->min, s->max);
			s->min = mn;
			s->max = mx;
		}
		int32_t norm, ext;
		int m = arm_check_turn_offset(a, j, &norm, &ext);
		if (m < 0)
			return refuse(a, r, STS_R_BUS_ERROR, j, "no answer while checking position");
		if (m == 1) {
			logf_(a, "joint %d %s: hidden turn count: present %d, extended %d (diff %d)", j + 1,
			      a->cfg.j[j].name, norm, ext, ext - norm);
			if (clear_turn_offset(a, j, &norm, &ext) != 0)
				return refuse(a, r, STS_R_TURN_OFFSET, j, "extended %d != present %d and clearing failed", ext,
				              norm);
			logf_(a, "joint %d %s: turn count cleared: present %d, extended %d", j + 1, a->cfg.j[j].name, norm,
			      ext);
		}
		if (!in_range(norm, s->min, s->max))
			return refuse(a, r, STS_R_PRESENT_RANGE, j, "rests at %d outside [%d,%d]; torque would drive it to the edge",
			              norm, s->min, s->max);
		a->goal[j] = norm;
		enable |= 1u << j;
	}
	/* Pass 2: goal := present, then torque on. */
	write_goals(a, enable);
	write_torque(a, enable, 1);
	for (int j = 0; j < a->cfg.njoints; j++)
		if (enable & (1u << j)) {
			a->stall_backoffs[j] = 0;
			a->st.j[j].flags &= (uint16_t)~STS_JF_STALLED;
			update_flags(a, j);
		}
	return 0;
}

int arm_goals(struct arm *a, uint32_t gen, const struct sts_goals *g, long long now, struct sts_refusal *r)
{
	int e = arm_owner_check(a, gen, r);
	if (e)
		return e;
	uint32_t mask = g->mask & all_mask(a);
	if (!mask)
		return refuse(a, r, STS_R_BAD_ARG, -1, "empty joint mask 0x%x", g->mask);
	a->last_hb = now;
	for (int j = 0; j < a->cfg.njoints; j++) {
		if (!(mask & (1u << j)))
			continue;
		struct sts_joint_state *s = &a->st.j[j];
		int32_t v = g->goal[j];
		if (!a->host_torque[j] && a->self_cut[j]) /* the host never asked for torque off: say what happened */
			return refuse(a, r, STS_R_OVERLOAD, j,
			              "servo cut its own torque (status 0x%02x: overload, overheat or power loss); torque on "
			              "again to retry; goal %d not sent", s->servo_error, v);
		if (!a->host_torque[j])
			return refuse(a, r, STS_R_GOAL_TORQUE_OFF, j,
			              "torque is off by host intent; goal %d would re-enable it in firmware", v);
		/* A servo that missed the last poll would not get the goal either: say so instead of answering OK for a
		 * write that goes nowhere (all-or-nothing, like torque-on). The flag clears on the next good poll. */
		if (s->flags & STS_JF_BUS_ERROR)
			return refuse(a, r, STS_R_BUS_ERROR, j, "no answer on the last poll; goal %d not sent", v);
		if (s->flags & STS_JF_STALLED)
			return refuse(a, r, STS_R_JOINT_STALLED, j, "stall guard is holding this joint; clear fault first");
		if (!in_range(v, s->min, s->max))
			return refuse(a, r, STS_R_GOAL_RANGE, j, "goal %d outside [%d,%d]", v, s->min, s->max);
		/* The previous goal is always defined while torque is on: torque-on sets it to present, HOLD and the
		 * stall guard set it too. */
		int from_goal = a->cfg.j[j].step_from_goal;
		int32_t step = v - (from_goal ? a->goal[j] : s->present);
		if (step < 0)
			step = -step;
		if (a->cfg.j[j].max_step > 0 && step > a->cfg.j[j].max_step)
			return refuse(a, r, STS_R_GOAL_STEP, j, "step %d > max_step %d (from %s)", step, a->cfg.j[j].max_step,
			              from_goal ? "previous goal" : "present");
	}
	for (int j = 0; j < a->cfg.njoints; j++)
		if (mask & (1u << j))
			a->goal[j] = g->goal[j];
	write_goals(a, mask);
	return 0;
}

int arm_clear_fault(struct arm *a, uint32_t gen, uint32_t mask, long long now, struct sts_refusal *r)
{
	int e = arm_owner_check(a, gen, r);
	if (e)
		return e;
	a->last_hb = now;
	for (int j = 0; j < a->cfg.njoints; j++)
		if (mask & (1u << j)) {
			a->st.j[j].flags &= (uint16_t)~(STS_JF_STALLED | STS_JF_TORQUE_MISMATCH);
			a->stall_backoffs[j] = 0;
		}
	return 0;
}

/* ---------------- text ---------------- */

int arm_format_status(struct arm *a, char *buf, int cap)
{
	int n = snprintf(buf, (size_t)cap, "sts3215 api=%d ready=%d holding=%d simulated=%d controller=%d seq=%u\n",
	                 STS_API_VERSION, a->ready, !!(a->st.bus_flags & STS_BUS_HOLDING),
	                 !!(a->st.bus_flags & STS_BUS_SIMULATED), a->ctrl_pid, a->st.seq);
	n += snprintf(buf + n, (size_t)(cap - n),
	              "j id name           present extended  goal   min   max  load torque host flags\n");
	for (int j = 0; j < a->cfg.njoints && n < cap; j++) {
		struct sts_joint_state *s = &a->st.j[j];
		char fl[64] = "";
		if (s->flags & STS_JF_TURN_OFFSET) strcat(fl, "TURN_OFFSET,");
		if (s->flags & STS_JF_STALLED) strcat(fl, "STALLED,");
		if (s->flags & STS_JF_OUT_OF_RANGE) strcat(fl, "OUT_OF_RANGE,");
		if (s->flags & STS_JF_BUS_ERROR) strcat(fl, "BUS_ERROR,");
		if (s->flags & STS_JF_TORQUE_MISMATCH) strcat(fl, "TORQUE_MISMATCH,");
		if (!fl[0]) strcpy(fl, "-");
		else fl[strlen(fl) - 1] = 0;
		n += snprintf(buf + n, (size_t)(cap - n), "%d %2d %-14s %7d %8d %5d %5d %5d %5d %6d %4d %s\n", j + 1, s->id,
		              a->cfg.j[j].name, s->present, s->extended, s->goal, s->min, s->max, s->load,
		              !!(s->flags & STS_JF_TORQUE_ON), a->host_torque[j], fl);
	}
	if (n < cap) {
		if (a->last.reason)
			n += snprintf(buf + n, (size_t)(cap - n), "last_refusal: %s %s %s\n", arm_errno_name(a->last.err),
			              arm_reason_name(a->last.reason), a->last.text);
		else
			n += snprintf(buf + n, (size_t)(cap - n), "last_refusal: none\n");
	}
	return n < cap ? n : cap - 1;
}

int arm_format_diag(struct arm *a, char *buf, int cap)
{
	int n = arm_format_status(a, buf, cap);
	n += snprintf(buf + n, (size_t)(cap - n), "refusals:");
	for (int i = 1; i < STS_R__COUNT && n < cap; i++)
		n += snprintf(buf + n, (size_t)(cap - n), " %s=%u", arm_reason_name((uint32_t)i), a->st.refusals[i]);
	if (n < cap)
		n += snprintf(buf + n, (size_t)(cap - n), "\nstall_backoffs:");
	for (int j = 0; j < a->cfg.njoints && n < cap; j++)
		n += snprintf(buf + n, (size_t)(cap - n), " %u", a->st.j[j].stall_count);
	if (n < cap)
		n += snprintf(buf + n, (size_t)(cap - n), "\nturn_count_clears:");
	for (int j = 0; j < a->cfg.njoints && n < cap; j++)
		n += snprintf(buf + n, (size_t)(cap - n), " %u", a->st.j[j].offset_clears);
	if (n < cap)
		n += snprintf(buf + n, (size_t)(cap - n),
		              "\ntorque_mismatch_fixes=%u torque_off_resends=%u overload_trips=%u holds_applied=%u\n"
		              "bus: tx=%u rx=%u timeouts=%u bad_checksums=%u servo_errors=%u\n",
		              a->torque_mismatch_fixes, a->torque_off_resends, a->overload_trips, a->holds_applied, a->bus->tx_pkts, a->bus->rx_pkts,
		              a->bus->timeouts, a->bus->bad_checksums, a->bus->servo_errors);
	return n < cap ? n : cap - 1;
}

/* Strict number parsing for the text API: the whole token must be a number in range (no trailing bytes, no
 * overflow). atoi/strtol casts silently turned "2=4294969396" into 2100 (found by tests/c/fuzz_arm.c). */
static int parse_long(const char *s, long lo, long hi, long *out)
{
	if (!s || !*s)
		return -1;
	char *end;
	errno = 0;
	long v = strtol(s, &end, 10);
	if (errno || *end || v < lo || v > hi)
		return -1;
	*out = v;
	return 0;
}

static int parse_deg(const char *s, double *out)
{
	if (!s || !*s || s[strspn(s, "+-.0123456789eE")]) /* plain decimal only: strtod also reads "0x10" and "inf" */
		return -1;
	char *end;
	errno = 0;
	double d = strtod(s, &end);
	if (errno || *end || !(d >= -360.0 && d <= 360.0)) /* also rejects NaN */
		return -1;
	*out = d;
	return 0;
}

static int joint_index(struct arm *a, const char *s)
{
	for (int j = 0; j < a->cfg.njoints; j++)
		if (!strcmp(s, a->cfg.j[j].name))
			return j;
	char *end;
	long v = strtol(s, &end, 10);
	if (*end || v < 1 || v > a->cfg.njoints)
		return -1;
	return (int)v - 1;
}

static int parse_mask(struct arm *a, const char *s, uint32_t *mask)
{
	if (!s || !strcmp(s, "all")) {
		*mask = all_mask(a);
		return 0;
	}
	char tmp[128];
	snprintf(tmp, sizeof tmp, "%s", s);
	*mask = 0;
	for (char *t = strtok(tmp, ","); t; t = strtok(NULL, ",")) {
		int j = joint_index(a, t);
		if (j < 0)
			return -1;
		*mask |= 1u << j;
	}
	return *mask ? 0 : -1; /* "," or ",,": a list that names no joint */
}

int arm_devctl_size_check(unsigned dcmd, size_t nbytes, size_t in_avail, size_t reply_cap)
{
	size_t need = 0, out = 0;
	switch (dcmd) {
	case STS_DCMD_CLAIM: need = sizeof(struct sts_claim); break;
	case STS_DCMD_TORQUE: need = sizeof(struct sts_torque); break;
	case STS_DCMD_GOALS: need = sizeof(struct sts_goals); break;
	case STS_DCMD_CLEAR_FAULT: need = sizeof(struct sts_mask); break;
	case STS_DCMD_STATE: out = sizeof(struct sts_state); break;
	case STS_DCMD_LAST_REFUSAL: out = sizeof(struct sts_refusal); break;
	case STS_DCMD_RELEASE:
	case STS_DCMD_HEARTBEAT: break;
	default: return ENOSYS;
	}
	if (need && (nbytes < need || in_avail < need))
		return EINVAL; /* a short devctl would otherwise be decoded from stale buffer bytes */
	if (out && (nbytes < out || out > reply_cap))
		return EINVAL; /* the client's buffer must hold the whole reply */
	return 0;
}

/* implicit one-shot claim for shell users when nobody holds the arm; called only once a line has parsed */
static int oneshot_claim(struct arm *a, uint32_t *gen, int pid, long long now, struct sts_refusal *r)
{
	if (*gen || a->ctrl_gen)
		return 0;
	struct sts_claim c = {UINT32_MAX, STS_LOSS_HOLD};
	int e = arm_claim(a, gen, pid, &c, now, r);
	if (!e)
		a->ctrl_oneshot = 1;
	return e;
}

/* One line of the text API. */
int arm_text_command(struct arm *a, uint32_t *gen, int pid, const char *line, long long now, struct sts_refusal *r)
{
	char buf[512]; /* io_write accepts lines up to 511 bytes */
	if (strlen(line) >= sizeof buf)
		/* never execute a cut-off line (a 256-byte buffer once turned "2=2060" into "2=206") */
		return refuse(a, r, STS_R_BAD_ARG, -1, "line longer than %zu bytes", sizeof buf - 1);
	snprintf(buf, sizeof buf, "%s", line);
	char *save = NULL;
	char *cmd = strtok_r(buf, " \t\r\n", &save);
	if (!cmd)
		return 0;
	char *arg1 = strtok_r(NULL, " \t\r\n", &save);
	if (!strcmp(cmd, "claim")) {
		struct sts_claim c = {UINT32_MAX, STS_LOSS_HOLD};
		long hb = 0;
		if (arg1 && parse_long(arg1, 0, 5000, &hb))
			return refuse(a, r, STS_R_BAD_ARG, -1, "usage: claim [heartbeat_ms 0|20..5000] [hold|off]");
		if (arg1 && hb)
			c.heartbeat_ms = (uint32_t)hb;
		char *arg2 = strtok_r(NULL, " \t\r\n", &save);
		if (arg2 && !strcmp(arg2, "off"))
			c.on_loss = STS_LOSS_TORQUE_OFF;
		else if ((arg2 && strcmp(arg2, "hold")) || strtok_r(NULL, " \t\r\n", &save))
			return refuse(a, r, STS_R_BAD_ARG, -1, "usage: claim [heartbeat_ms 0|20..5000] [hold|off]");
		return arm_claim(a, gen, pid, &c, now, r);
	}
	/* Each command is parsed in full before it can take control: a malformed line is refused with EINVAL
	 * and changes nothing, whoever holds the arm (it used to take the one-shot claim first). */
	int e;
	if (!strcmp(cmd, "release"))
		return arm_release(a, *gen);
	if (!strcmp(cmd, "hb")) {
		if ((e = oneshot_claim(a, gen, pid, now, r)))
			return e;
		if (!(e = arm_owner_check(a, *gen, r)))
			arm_heartbeat(a, *gen, now);
		return e;
	}
	if (!strcmp(cmd, "torque")) {
		struct sts_torque t = {0, 0};
		if (!arg1 || (strcmp(arg1, "on") && strcmp(arg1, "off")))
			return refuse(a, r, STS_R_BAD_ARG, -1, "usage: torque on|off [all|j,j]");
		t.on = !strcmp(arg1, "on");
		if (parse_mask(a, strtok_r(NULL, " \t\r\n", &save), &t.mask))
			return refuse(a, r, STS_R_BAD_ARG, -1, "bad joint list");
		if (strtok_r(NULL, " \t\r\n", &save))
			return refuse(a, r, STS_R_BAD_ARG, -1, "usage: torque on|off [all|j,j]");
		if ((e = oneshot_claim(a, gen, pid, now, r)))
			return e;
		return arm_torque(a, *gen, &t, now, r);
	}
	if (!strcmp(cmd, "clear")) {
		uint32_t m;
		if (parse_mask(a, arg1, &m) || strtok_r(NULL, " \t\r\n", &save))
			return refuse(a, r, STS_R_BAD_ARG, -1, "bad joint list");
		if ((e = oneshot_claim(a, gen, pid, now, r)))
			return e;
		return arm_clear_fault(a, *gen, m, now, r);
	}
	if (!strcmp(cmd, "goal") || !strcmp(cmd, "goaldeg")) {
		int deg = !strcmp(cmd, "goaldeg");
		struct sts_goals g;
		memset(&g, 0, sizeof g);
		for (char *t = arg1; t; t = strtok_r(NULL, " \t\r\n", &save)) {
			char *eq = strchr(t, '=');
			if (!eq)
				return refuse(a, r, STS_R_BAD_ARG, -1, "usage: goal <joint>=<ticks> ...");
			*eq = 0;
			int j = joint_index(a, t);
			if (j < 0)
				return refuse(a, r, STS_R_BAD_ARG, -1, "unknown joint '%s'", t);
			g.mask |= 1u << j;
			if (deg) {
				double d;
				if (parse_deg(eq + 1, &d))
					return refuse(a, r, STS_R_BAD_ARG, j, "bad angle '%s' (degrees, -360..360)", eq + 1);
				int32_t mid = (a->st.j[j].min + a->st.j[j].max) / 2;
				g.goal[j] = mid + (int32_t)(d * STS_TICKS_PER_TURN / 360.0 + (d >= 0 ? 0.5 : -0.5));
			} else {
				long v;
				if (parse_long(eq + 1, INT32_MIN, INT32_MAX, &v))
					return refuse(a, r, STS_R_BAD_ARG, j, "bad goal '%s' (integer ticks)", eq + 1);
				g.goal[j] = (int32_t)v;
			}
		}
		if (!g.mask)
			return refuse(a, r, STS_R_BAD_ARG, -1, "usage: goal <joint>=<ticks> ...");
		if ((e = oneshot_claim(a, gen, pid, now, r)))
			return e;
		return arm_goals(a, *gen, &g, now, r);
	}
	return refuse(a, r, STS_R_BAD_ARG, -1, "unknown command '%s'", cmd);
}

/* unused helper kept for host tools */
long long arm_now_ms(void) { return mono_ms(); }
