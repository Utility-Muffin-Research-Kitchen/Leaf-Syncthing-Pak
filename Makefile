PYTHON ?= python3
GO ?= go
CC ?= cc
PLATFORM ?= mlp1
WORKSPACE_ROOT ?= $(abspath ..)
CATASTROPHE_DIR ?= $(WORKSPACE_ROOT)/Catastrophe
LEAF_DOCS_DIR ?= $(WORKSPACE_ROOT)/leaf-docs
MLP1_TOOLCHAIN_IMAGE ?= ghcr.io/utility-muffin-research-kitchen/mlp1-toolchain:local
XYLEM_IMAGE ?= ghcr.io/utility-muffin-research-kitchen/xylem-toolchain@sha256:060271ce8aa5d90043ed1b753da5c76e459d2fbd28628a4bfa96e0ae7eff40e7
XYLEM_CATASTROPHE_REF := ecc90d27c0e1552dbb08b477fbbb658441b4e21f
XYLEM_CAT_FETCHED := $(CURDIR)/build/deps/Catastrophe
XYLEM_CATASTROPHE_DIR ?= $(XYLEM_CAT_FETCHED)
XYLEM_CATASTROPHE_DIR := $(abspath $(XYLEM_CATASTROPHE_DIR))
ifeq ($(XYLEM_CATASTROPHE_DIR),$(XYLEM_CAT_FETCHED))
XYLEM_CAT_READY := $(XYLEM_CAT_FETCHED)/.leaf-ref-$(XYLEM_CATASTROPHE_REF)
else
XYLEM_CAT_READY := $(XYLEM_CATASTROPHE_DIR)/include/catastrophe.h
endif
MLP1_CONTAINER_REPO ?= /workspace/$(notdir $(CURDIR))
MLP1_UI := build/mlp1/bin/leaf-syncthing-ui
MLP1_FLOOR_UI := build/mlp1/bin/leaf-syncthing-floor
GO_SRCS := $(shell find cmd/leaf-syncthing internal -type f -name '*.go' 2>/dev/null) go.mod go.sum
PAK_VERSION ?= $(shell $(PYTHON) -c 'import json; print(json.load(open("release-lock.json"))["pak_version"])')
FLOOR_PAK_VERSION ?= $(shell $(PYTHON) -c 'import json; print(json.load(open("release-lock.json"))["floor_version"])')
MIN_LEAF_VERSION ?= $(shell $(PYTHON) -c 'import json; print(json.load(open("release-lock.json"))["min_leaf_version"])')
B4B_REAL_VERSION ?= 0.0.2
B4B_MIN_LEAF_VERSION ?= 99.99.99

.PHONY: verify-upstream gateway-mlp1 controller-mlp1 controller-xylem ui-mlp1 ui-mlp1-xylem ui-rgdsplus-xylem package-platform package-mlp1 package-mlp1-xylem package-rgdsplus-xylem package-floor-mlp1 dist-pakrat b4b-fixture b4b-local-smoke b4b-device-floor-smoke b4b-device-pre-gating-smoke b4b-device-transition-smoke release-metadata-check release-catalog-candidate test test-ui-control-c test-ui-client-c test-service-view-c test-version-gate clean

ifeq ($(XYLEM_CATASTROPHE_DIR),$(XYLEM_CAT_FETCHED))
$(XYLEM_CAT_READY):
	rm -rf "$(XYLEM_CAT_FETCHED)"
	@mkdir -p "$(XYLEM_CAT_FETCHED)"
	git -C "$(XYLEM_CAT_FETCHED)" init --quiet
	git -C "$(XYLEM_CAT_FETCHED)" fetch --quiet --depth=1 https://github.com/Utility-Muffin-Research-Kitchen/Catastrophe.git $(XYLEM_CATASTROPHE_REF)
	git -C "$(XYLEM_CAT_FETCHED)" checkout --quiet --detach FETCH_HEAD
	@touch "$@"
else
$(XYLEM_CAT_READY):
	@echo "Catastrophe was not found at $(XYLEM_CATASTROPHE_DIR)" >&2; exit 1
endif

verify-upstream:
	$(PYTHON) scripts/verify_upstream.py \
		--lock upstream/syncthing-v2.1.3.lock.json \
		--output workdir/upstream/v2.1.3

gateway-mlp1:
	@mkdir -p build/mlp1/bin
	CGO_ENABLED=0 GOOS=linux GOARCH=arm64 $(GO) build \
		-trimpath -buildvcs=false -ldflags='-s -w -buildid=' \
		-o build/mlp1/bin/b0a-gateway-spike ./cmd/b0a-gateway-spike

controller-mlp1:
	@mkdir -p build/mlp1/bin
	CGO_ENABLED=0 GOOS=linux GOARCH=arm64 $(GO) build \
		-trimpath -buildvcs=false -ldflags='-s -w -buildid=' \
		-o build/mlp1/bin/leaf-syncthing ./cmd/leaf-syncthing

build/xylem/bin/leaf-syncthing: $(GO_SRCS)
	@mkdir -p "$(@D)"
	CGO_ENABLED=0 GOOS=linux GOARCH=arm64 $(GO) build \
		-trimpath -buildvcs=false -ldflags='-s -w -buildid=' \
		-o "$@" ./cmd/leaf-syncthing

controller-xylem: build/xylem/bin/leaf-syncthing

ui-mlp1:
	docker run --rm \
		-v "$(WORKSPACE_ROOT):/workspace" \
		-w "$(MLP1_CONTAINER_REPO)" \
		"$(MLP1_TOOLCHAIN_IMAGE)" \
		make -f ports/mlp1/Makefile BUILD_DIR=build/mlp1 CATASTROPHE_DIR=/workspace/Catastrophe

ui-mlp1-xylem: $(XYLEM_CAT_READY)
	@# made here, not by the container, which on Linux would own it as root
	@mkdir -p build/mlp1-xylem
	docker run --rm \
		-v "$(CURDIR):/src" \
		-v "$(XYLEM_CATASTROPHE_DIR):/catastrophe:ro" \
		-w /src \
		"$(XYLEM_IMAGE)" \
		bash -ec 'make -f ports/mlp1/Makefile BUILD_DIR=build/mlp1-xylem CATASTROPHE_DIR=/catastrophe PLATFORM_DEFINE=PLATFORM_MLP1 EXTRA_LDFLAGS=-pthread'

ui-rgdsplus-xylem: $(XYLEM_CAT_READY)
	@# made here, not by the container, which on Linux would own it as root
	@mkdir -p build/rgdsplus-xylem
	docker run --rm \
		-v "$(CURDIR):/src" \
		-v "$(XYLEM_CATASTROPHE_DIR):/catastrophe:ro" \
		-w /src \
		"$(XYLEM_IMAGE)" \
		bash -ec 'make -f ports/mlp1/Makefile BUILD_DIR=build/rgdsplus-xylem CATASTROPHE_DIR=/catastrophe PLATFORM_DEFINE=PLATFORM_RGDSPLUS EXTRA_LDFLAGS=-pthread'

package-platform:
	@case "$(PLATFORM)" in \
		mlp1) $(MAKE) package-mlp1 ;; \
		mlp1-xylem) $(MAKE) package-mlp1-xylem ;; \
		rgdsplus-xylem) $(MAKE) package-rgdsplus-xylem ;; \
		*) echo "unsupported Leaf-Syncthing-Pak platform: $(PLATFORM)" >&2; exit 1 ;; \
	esac

package-mlp1: verify-upstream controller-mlp1 ui-mlp1
	$(PYTHON) scripts/package_mlp1.py \
		--pak-version "$(PAK_VERSION)" \
		--min-leaf-version "$(MIN_LEAF_VERSION)"

package-mlp1-xylem: verify-upstream controller-xylem ui-mlp1-xylem
	$(PYTHON) scripts/package_mlp1.py \
		--platform mlp1-xylem \
		--pak-version "$(PAK_VERSION)"

package-rgdsplus-xylem: verify-upstream controller-xylem ui-rgdsplus-xylem
	$(PYTHON) scripts/package_mlp1.py \
		--platform rgdsplus-xylem \
		--pak-version "$(PAK_VERSION)"

package-floor-mlp1: ui-mlp1
	$(PYTHON) scripts/package_floor.py \
		--pak-version "$(FLOOR_PAK_VERSION)" \
		--min-leaf-version "$(MIN_LEAF_VERSION)"

dist-pakrat: package-mlp1 package-mlp1-xylem package-rgdsplus-xylem
	@mkdir -p dist
	@cp build/mlp1/Syncthing.mlp1.pak.zip dist/Syncthing.mlp1.pak.zip
	@$(PYTHON) -c 'import hashlib, pathlib, sys; [print(f"{hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()}  {p}") for p in sys.argv[1:]]' \
		dist/Syncthing.mlp1.pak.zip \
		dist/Syncthing.mlp1-xylem.pak.zip \
		dist/Syncthing.rgdsplus-xylem.pak.zip

b4b-fixture:
	$(PYTHON) scripts/build_b4b_fixture.py \
		--floor-version "0.0.1" \
		--real-version "$(B4B_REAL_VERSION)" \
		--min-leaf-version "$(B4B_MIN_LEAF_VERSION)"

b4b-local-smoke:
	bash scripts/b4b-local-smoke.sh

b4b-device-floor-smoke: b4b-fixture
	bash scripts/adb-mlp1-b4b-floor-smoke.sh

b4b-device-pre-gating-smoke: b4b-fixture
	bash scripts/adb-mlp1-b4b-pre-gating-smoke.sh

b4b-device-transition-smoke:
	bash scripts/adb-mlp1-b4b-transition-smoke.sh

release-metadata-check:
	$(PYTHON) scripts/release-metadata-check.py

release-catalog-candidate:
	$(PYTHON) scripts/release-catalog-candidate.py \
		--catalog "$(LEAF_DOCS_DIR)/public/pakrat/v1/storefront.json" \
		--real build/mlp1/Syncthing.mlp1.pak.zip \
		--floor build/mlp1/floor/Syncthing.mlp1.pak.zip \
		--output build/release-catalog/pakrat/v1/storefront.json
	node "$(LEAF_DOCS_DIR)/scripts/validate-pakrat-catalog.mjs" \
		--catalog build/release-catalog/pakrat/v1/storefront.json \
		--previous-catalog "$(LEAF_DOCS_DIR)/public/pakrat/v1/storefront.json"

test: release-metadata-check
	$(GO) test ./...
	$(MAKE) test-ui-control-c
	$(MAKE) test-ui-client-c
	$(MAKE) test-service-view-c
	$(MAKE) test-version-gate

test-version-gate:
	bash scripts/leaf-version-gate-test.sh

test-ui-control-c:
	@mkdir -p build/tests
	$(CC) -std=c11 -Wall -Wextra -Werror \
		-DUI_CONTROL_FIXTURES_ROOT='"$(CURDIR)/tests/fixtures/ui-control-v1"' \
		-o build/tests/ui-control-v1 tests/ui_control_v1_test.c
	build/tests/ui-control-v1

test-ui-client-c:
	@mkdir -p build/tests
	$(CC) -std=c11 -Wall -Wextra -Werror \
		-Iinclude -I"$(CATASTROPHE_DIR)/include/cjson" \
		-DUI_CONTROL_FIXTURES_ROOT='"$(CURDIR)/tests/fixtures/ui-control-v1"' \
		-o build/tests/ui-control-client tests/ui_control_client_test.c \
		src/ui_control.c src/framed_socket.c "$(CATASTROPHE_DIR)/include/cjson/cJSON.c"
	build/tests/ui-control-client

test-service-view-c:
	@mkdir -p build/tests
	$(CC) -std=c11 -Wall -Wextra -Werror \
		-Iinclude -I"$(CATASTROPHE_DIR)/include/cjson" \
		-o build/tests/service-view tests/service_view_test.c \
		src/ctl1.c src/framed_socket.c "$(CATASTROPHE_DIR)/include/cjson/cJSON.c"
	build/tests/service-view

clean:
	rm -rf build dist workdir
