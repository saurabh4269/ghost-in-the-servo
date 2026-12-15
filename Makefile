# Build: make (host tests) | make qnx (x86_64 + aarch64le via the SDP wrapper)
# QNX targets are built inside the SDP container by ../../shared/qnx-env/qnx . 'make qnx-inner'
COMMON = src/common/feetech.c src/common/bus.c src/common/arm.c
PRIV = src/common/privdrop.c
CLIENT = src/client/sts_client.c
CFLAGS_COMMON = -std=gnu11 -Wall -Wextra -O2 -Iinclude
QNX_ARCHES = x86_64 aarch64le
# Python with pytest + the sim's deps (requirements.txt); falls back to python3 on PATH
PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: all host test qnx qnx-inner clean
all: host

host: build/host/sts_hostdrv build/host/test_codec build/host/test_privdrop build/host/test_bus build/host/fuzz_arm build/host/test_devctl

test: host
	build/host/test_codec && build/host/test_privdrop && build/host/test_bus && build/host/test_devctl && $(PY) -m pytest sim tests -q -p no:cacheprovider

# driver core with AddressSanitizer + UndefinedBehaviorSanitizer, driven by tests/test_fuzz.py
build/host/fuzz_arm: $(COMMON) tests/c/fuzz_arm.c
	@mkdir -p $(@D); cc $(CFLAGS_COMMON) -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=undefined -o $@ $^

# devctl size rules (the function the resource manager calls), with ASan + UBSan
build/host/test_devctl: $(COMMON) tests/c/test_devctl.c
	@mkdir -p $(@D); cc $(CFLAGS_COMMON) -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=undefined -o $@ $^

build/host/test_bus: src/common/feetech.c src/common/bus.c tests/c/test_bus.c
	@mkdir -p $(@D); cc $(CFLAGS_COMMON) -o $@ $^ -lpthread

build/host/test_privdrop: $(PRIV) tests/c/test_privdrop.c
	@mkdir -p $(@D); cc $(CFLAGS_COMMON) -o $@ $^

build/host/sts_hostdrv: $(COMMON) src/host/hostdrv.c
	@mkdir -p $(@D); cc $(CFLAGS_COMMON) -o $@ $^

build/host/test_codec: src/common/feetech.c tests/c/test_codec.c
	@mkdir -p $(@D); cc $(CFLAGS_COMMON) -o $@ $^

# QNX_WRAPPER=<script> (called as: script <dir> '<cmd>'), else the hackathon workspace's SDP container,
# else a sourced qnxsdp-env.sh (qcc on PATH)
qnx:
	@if [ -n "$$QNX_WRAPPER" ]; then "$$QNX_WRAPPER" . 'make qnx-inner'; \
	elif [ -x ../../shared/qnx-env/qnx ]; then ../../shared/qnx-env/qnx . 'make qnx-inner'; \
	elif command -v qcc >/dev/null; then $(MAKE) qnx-inner; \
	else echo 'qcc not found: source qnxsdp-env.sh from QNX SDP 8.0 first' >&2; exit 1; fi

qnx-inner: $(foreach a,$(QNX_ARCHES),build/$(a)/sts3215 build/$(a)/sts_demo build/$(a)/ststool build/$(a)/sts_world)

build/x86_64/%: V=gcc_ntox86_64
build/aarch64le/%: V=gcc_ntoaarch64le

build/%/sts3215: $(COMMON) $(PRIV) src/resmgr/main.c include/sts3215.h
	@mkdir -p $(@D); qcc -V$(V) $(CFLAGS_COMMON) -o $@ $(COMMON) $(PRIV) src/resmgr/main.c

RAWBUS = src/common/feetech.c src/common/bus.c

build/%/sts_demo: $(CLIENT) $(RAWBUS) src/tools/sts_demo.c src/tools/worldlink.h include/sts3215.h
	@mkdir -p $(@D); qcc -V$(V) $(CFLAGS_COMMON) -o $@ $(CLIENT) $(RAWBUS) src/tools/sts_demo.c

build/%/ststool: $(CLIENT) $(RAWBUS) src/tools/ststool.c include/sts3215.h
	@mkdir -p $(@D); qcc -V$(V) $(CFLAGS_COMMON) -o $@ $(CLIENT) $(RAWBUS) src/tools/ststool.c

build/%/sts_world: src/tools/sts_world.c src/tools/worldlink.h
	@mkdir -p $(@D); qcc -V$(V) $(CFLAGS_COMMON) -o $@ src/tools/sts_world.c

clean:
	rm -rf build
