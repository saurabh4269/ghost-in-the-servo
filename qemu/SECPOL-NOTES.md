# Security policy for the QEMU image: only sts3215 may reach /dev/ser2

Status: draft, not enabled. `qemu/secpol.txt` compiles; 7 boots (enforcing and generate modes) have not brought it up. Latest results at the end of this file.

## What it enforces

| Process | Type | May connect to |
|---|---|---|
| devc-ser8250 0x3f8 (`/dev/ser1`, console) | `ser1_t` | (own channel only) |
| devc-ser8250 -u2 0x2f8 (`/dev/ser2`, **servo bus**) | `ser2_t` | (own channel only) |
| devc-ser8250 -u3 0x3e8 (`/dev/ser3`, sim world link) | `ser3_t` | (own channel only) |
| pipe | `pipe_t` | (own channel only) |
| sts3215 (via slm) | `sts3215_t` | `ser2_t`, `ser1_t` |
| sts_demo / ststool / sts_world | `client_t` | `sts3215_t`, `ser3_t`, `ser1_t`, `pipe_t` (**not** `ser2_t`) |
| procnto, boot ksh, slm, on, chmod, slay, waitfor, cat | untyped (id 0) | everything (stock root abilities) |

`allow_attach` also makes each server the only one that can register its own name
(`/dev/ser1`, `/dev/ser2`, `/dev/ser3`, `/dev/pipe`, `/dev/sts3215/arm`, `/dev/sts3215/diag`).

Granularity: `channel_connect` works on channel types, and a channel takes the type of the
process that created it. If one devc-ser8250 process served all three UARTs, ser1, ser2 and ser3
would share one type and could not be separated. This image runs three instances, so each one
gets its own type.

The remaining gap: untyped root processes (the boot ksh and anything it runs without `on -T`)
still have the stock root abilities and can open `/dev/ser2`. That covers the boot script, slm
and the test harness. The guarantee is "every process started with a type obeys the policy".
The check that nothing long-lived runs untyped is `pidin -f a_n` (see Verify).

## Changes to `qemu/image.build.in`

1. **procnto flags:** none required. In 8.0, `-bl` is the default: a `procmgr_ability()`
   call on a locked ability does not fail when a policy controls abilities. You can write
   `procnto-smp-instr -v -bl` to make it explicit. Do not use `-b~l`.
2. **Policy binary:** it must live at `/proc/boot/secpol.bin`. Other components
   (libsecpol, slm, on) read it after the push.
   ```
   [perms=0444] secpol.bin=/work/build/qemu/secpol.bin
   ```
3. **Tools:** add `secpolpush`. Optionally add `secpol` (to query the policy) and
   `secpolgenerate` + `libsecpol-gen.so.1` (only for the permissive step below).
   `libsecpol.so.1` is already in the image. `on`, `slm` and `pidin` are already there.
   ```
   secpolpush
   secpol
   ```
4. **Boot script.** Push the policy first, then start every server with its type:
   ```
   [+script] .script = {
    display_msg Booted
    secpolpush
    on -T ser1_t devc-ser8250 -F -b115200 0x3f8,4 &
    waitfor /dev/ser1
    reopen /dev/ser1
    on -T ser2_t devc-ser8250 -u2 -I8192 -b115200 0x2f8,3 &
    on -T ser3_t devc-ser8250 -u3 -I65536 -b115200 0x3e8,5 &
    waitfor /dev/ser2
    waitfor /dev/ser3
    on -T pipe_t pipe &
    waitfor /dev/pipe
    ksh /proc/boot/run.sh
   }
   ```
   `secpolpush` with no argument reads `/proc/boot/secpol.bin`. It needs the `mac_policy`
   ability, which the untyped root boot shell has.
5. **`demo/run_qemu.py` `build_image()`:** compile the policy before `mkifs`, using the same
   wrapper call:
   `secpolcompile -o /work/build/qemu/secpol.bin /work/qemu/secpol.txt && mkifs -r /work ...`

## How sts3215 gets its type: `qemu/slm-sts3215.xml`

slm supports per-component types. The binary has the strings `SLM:type`, "No secpol type
specified" and "Unable to set secpol type". mkqnximage's slm snippets emit
`<SLM:type>X_t</SLM:type>`.
```xml
  <SLM:component name="sts3215">
    <SLM:command>/proc/boot/sts3215</SLM:command>
    <SLM:args>-d /dev/ser2 -b 115200 -S</SLM:args>
    <SLM:type>sts3215_t</SLM:type>
    <SLM:waitfor wait="pathname">/dev/sts3215/arm</SLM:waitfor>
    <SLM:repair>restart</SLM:repair>
  </SLM:component>
```
slm itself stays untyped, so it still has the root `settypeid` ability it needs to spawn with
a type. A restart after `slay -s KILL sts3215` respawns sts3215 with the same type.

## Boot-script (`SCRIPT["guarded"]`) changes

Clients run under `on -T client_t`. The `/dev/ser2` probe must run **as root**. With
`chmod 600 /dev/ser2`, a uid 100 client is already refused by plain file permissions, which
proves nothing about secpol.
```sh
echo "== /dev/sts3215 guarded run (secpol)"
chmod 600 /dev/ser2
slm /proc/boot/slm-sts3215.xml &
waitfor /dev/sts3215/arm 15
cat /dev/sts3215/arm
pidin -f a_n                      # every long-lived process should show a type
echo "== can a ROOT client of type client_t reach the raw servo bus?"
on -T client_t sts_demo -m unguarded -u /dev/ser2 -t 1 normal || echo "RAWBUS_DENIED_SECPOL"
echo "== can a uid 100 client reach it? (secpol + file perms)"
on -T client_t -u 100:100 sts_demo -m unguarded -u /dev/ser2 -t 1 normal || echo "RAWBUS_DENIED"
echo "== scenarios as client_t, uid 100"
on -T client_t -u 100:100 sts_demo -m guarded -t {trials} -s {seed} {scenarios}
cat /dev/sts3215/diag
...
on -T client_t sts_world '{"cmd":"reset","scenario":"clean","seed":1}' >/dev/null
```
The remaining `sts_world`, `cat`, `slay` and `(exec 3>/dev/sts3215/arm ...)` lines are test
harness. They can stay untyped, or be prefixed with `on -T client_t` (client_t may use ser3,
sts3215 and pipes), except `slay`, which must stay privileged.

## Verify

- `pidin -f a_n` lists the five server types and `sts3215_t`. procnto and the boot
  shell/slm/on show no type.
- Root probe, expected output:
  `sts_demo: unguarded mode needs -u <raw bus device>: Permission denied`
  followed by `RAWBUS_DENIED_SECPOL`.
  A failed `channel_connect` check surfaces as a failed `ConnectAttach()` inside `open()`.
  I expect `EACCES` ("Permission denied"), but the docs do not say which errno is returned,
  so `EPERM` ("Operation not permitted") is possible. Either one proves the point, because
  the same command without `-T client_t` (untyped root) opens `/dev/ser2` successfully.
- Positive controls: the guarded scenarios run as `client_t` and produce `RESULT` lines.
  `sts3215` logs "bus ready", which shows `sts3215_t` reached `ser2_t`.
- `secpol` (if added) can display the loaded policy.

## Recommended iteration: permissive first

The ability lists for `ser*_t` and `pipe_t` are educated guesses: x86 port I/O, IRQ,
pathspace and similar. A typed root server gets only what the policy grants, so one missing
ability shows up as a driver that does not start. Do one permissive run before the enforcing
boot:

1. Add `secpolgenerate`, `libsecpol-gen.so.1` and `secpol-preload.so` to the image.
2. At the top of the script: `secpolgenerate -t 100 -S /proc/boot/secpol.bin` (starts from
   this policy, unrestricted). Then
   `ln -sPf /proc/boot/libsecpol-gen.so.1 /proc/boot/libsecpol.so.1`, as mkqnximage
   `--secpol=open` does. Then the `on -T ...` lines unchanged, without `secpolpush`.
3. Run the demo, then `cat /dev/secpolgenerate/policy` and `/dev/secpolgenerate/errors`
   to the console. `policy` lists rules this draft is missing; `unused` lists rules never
   exercised.
4. Merge the needed rules by hand. Never add `channel_connect: ser2_t` to `client_t`; the
   root probe will make secpolgenerate propose it. Rebuild with `secpolpush` (enforcing).

`secpolcompile -m` (mutable policy) lets you re-push a revised policy without a reboot
while iterating.

## Open questions (not settled by the docs)

- Which errno a refused `channel_connect` returns (EACCES vs EPERM).
- The exact ability set devc-ser8250 needs as a typed root process (`io`, `interrupt` and
  `pathspace` are certain; the rest are a safe superset). The same applies to pipe.
- Whether a child inherits stdout/stderr fds (the console `ser1_t`, `pipe_t`) without its own
  `channel_connect`. The draft grants it to be safe.
- devc-ser8250 and pipe call `secpol_transition_type(NULL,"run")` (seen in their imports).
  The draft has no `derive_type` rules, so the call fails non-fatally and each keeps its start
  type. If you later add `derive_type ser2_t run ser2_run_t`, check that the `/dev/ser2`
  channel keeps type `ser2_t`. Otherwise use `allow_attach ser2_t /dev/ser2 ser2_t;`, or add
  `ser2_run_t` to sts3215's `channel_connect`.
- Hardening left out: sts3215 still runs as root, so a root `client_t` process could signal
  it (same-uid signals need no ability). To close that, run sts3215 non-root
  (`<SLM:user>`) and `chown` /dev/ser2 to that uid instead of `chmod 600` for root.

## Status after three QEMU boots (2026-12-15): parked, not in the default image

`demo/run_qemu.py --secpol` (enforcing) and `--secpol-generate` (permissive) exist. What we saw:
1. Boot 1 (enforcing, draft policy): `on -T` in the boot script could not find bare names. Fixed by using
   `/proc/boot/...` paths. slm stayed untyped and was refused `/dev/slm`, because once a policy is pushed no
   process, untyped included, may attach a path that no `allow_attach` names.
2. Boot 2 (enforcing, `slm_t` added with `settypeid: sts3215_t` + `gain_priv: channel_connect`): the three
   typed devc-ser8250 instances came up (`/dev/ser1..3` OK). Still failing:
   - `pipe: unable to register as pipe handler - Permission denied`: pipe attaches more than `/dev/pipe`
     (probably a `pipe:`-ftype attach). The exact path is unknown.
   - `slm: Error while starting component 'sts3215': Operation not permitted`: slm_t lacks some ability
     for a typed spawn. Unknown which one.
3. Boot 3 (`--secpol-generate`): secpolgenerate started before the console reopen, so its errors were lost,
   and `on -T` said "Not supported", which means no policy was active. It needs to start after
   `reopen /dev/ser1`, probably with `-t <n>`, and possibly with `trace` rights.
Next step when there is time: move secpolgenerate after the console reopen, read
`/dev/secpolgenerate/errors`, add the pipe attach path and slm_t's missing ability, then boot enforcing.
Until then, raw-bus confinement in the image is: `/dev/ser2` mode 0600 (root), clients run as uid 100 and get
EACCES (verified in every guarded run).

## Retry (watchdog time-box: 2 more boots), 2026-12-15: still not working, stopped
- Boot 4 (`--secpol-generate`, secpolgenerate started after the console reopen, `libsecpol.so.1` replaced in the
  image by `libsecpol-gen.so.1`): secpolgenerate refused that setup ("Unable to connect to secpolgenerate. Perhaps
  you shouldn't be overriding libsecpol.so.1 with libsecpol-gen.so.1"). `on -T` then reported "Not supported".
- Boot 5 (real `libsecpol.so.1` in the image, `ln -sPf libsecpol-gen.so.1 libsecpol.so.1` after
  `waitfor /dev/secpolgenerate`, as mkqnximage does): secpolgenerate started silently, but every `on -T <type>` still
  failed with "Not supported", so no server came up.
- Our reading: in generate mode, typed spawns need more than starting the daemon. Likely candidates are the `-t`
  option (type creation) or a procnto/trace setting that mkqnximage `--secpol=open` applies. The fastest way forward
  is to build a reference image with `mkqnximage --secpol=open` and copy its startup lines; that is a separate,
  longer task.
- Not claimed anywhere: README, API doc and codelab describe secpol only as "drafted, not enabled".

## Retry 2 (watchdog: copy the `mkqnximage --secpol=open` start-up, at most 2 boots), 2026-12-15

### What the reference does (`host/common/mkqnximage/opt_scripts/opt_secpol`, SDP 8.0)
- Starts `secpolgenerate -vl -t 100 -S <base secpol.bin> -c <config> -s <saved-state>` (it backgrounds itself),
  **then** `ln -sPf <ifs>/libsecpol-gen.so.1 <ifs>/libsecpol.so.1`, **then** sets `LD_PRELOAD=secpol-preload.so`
  for everything the boot script starts afterwards.
- Puts `secpolgenerate`, `libsecpol-gen.so.1`, `lib/dll/secpol-preload.so` and **libtracelog** in the IFS.
- `--secpol=open` writes a config with `option unrestricted` (plus `type console_t unrestricted`); `develop`
  comments that line out.
- Options, from the binary's own usage text: `-S` base policy (default `/proc/boot/secpol.bin`), `-t n` allow n extra
  types beyond the base policy, `-u` unrestricted behaviour, `-c` config file, `-v` errors to stderr, `-l` errors to
  slog2.

### What our boots 3-5 were missing
No `-t` (so `on -T` of a type unknown to the base policy is refused), no `-u`/`option unrestricted`, no
`secpol-preload.so` preload, and no `libtracelog.so.1` in the image. `demo/run_qemu.py --secpol-generate` now builds
exactly the reference's set: `secpolgenerate -v -u -t 100 -c /proc/boot/secpolgen.cfg -S /proc/boot/secpol.bin`
after the console reopen, `waitfor /dev/secpolgenerate`, `procmgr_symlink libsecpol-gen.so.1 -> libsecpol.so.1`,
`LD_PRELOAD=secpol-preload.so`, with `libtracelog.so.1`, `secpol-preload.so` and a `secpolgen.cfg` holding
`option unrestricted` in the IFS.

### Boot 6 (`--secpol-generate`, the reference start-up as above): still failing
secpolgenerate started (`waitfor /dev/secpolgenerate` passed, no message with `-v`), but every `on -T <type>` still
said `on: Not supported`. Cause, from the reference: there, `libsecpol.so.1` lives on `/system` (it is in
`inputs/solist.standard`, not in the IFS), so `ln -sPf` at the IFS path is the first match in `LD_LIBRARY_PATH`.
In our image the real `libsecpol.so.1` is an IFS file at the same path as the procmgr symlink, and the IFS file
won, so `on` loaded the real library with no policy pushed.

### Boot 7 (real library moved to `/proc/boot/real/`, `LD_LIBRARY_PATH=/proc/boot:/proc/boot/real`): one step further, still failing
The swap now works: `on` loads `libsecpol-gen.so.1`, which prints
`Unable to connect to secpolgenerate / Perhaps you shouldn't be overriding libsecpol.so.1 with libsecpol-gen.so.1`,
then `on: Not supported` for every typed start, so no typed server came up (ser2, ser3, pipe, slm). The daemon had
created `/dev/secpolgenerate` but was not reachable by the preloaded clients (it printed nothing with `-v`).

### Stopped (time-box used: boots 6 and 7)
Untested candidates, in the order we would try them: (1) start `slogger2` first and use `-vl` exactly as the
reference does (it starts slogger2 before secpolgenerate; ours has no slogger2 in the image); (2) drop `-S` and
start from `-N` (new policy) in case the draft base policy is rejected; (3) check that secpolgenerate is still
alive after start (`pidin | grep secpol` before the first `on -T`). Each needs a boot.
Nothing about secpol is claimed anywhere. Raw-bus confinement in the image is still file mode 0600 (root) + the
driver running as uid 99 + clients as uid 100, verified in every guarded run.
