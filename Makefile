.PHONY: openbsd native-tools tools hooks check lint test test-stock check-stock-metadata test-ui test-storage test-handoff test-payload test-plan test-sanitizer-ubsan test-sanitizer-asan build secrets verify verify-stock

CC = /usr/bin/cc
DEV_TOOL = sh tools/run-development-tool.sh
PORTABLE_PYTHON ?= python3.14
CFLAGS = -O2 -std=c99 -Wall -Wextra -Werror -pedantic
PLAN_SOURCES = src/main.c src/plan.c src/plan_io.c src/native.c
SANITIZER_TESTS = test_authenticated test_content test_entry_ownership test_install test_native_entry test_policy test_reserved_capture test_start_lifetime test_trusted_start

build: openbsd bin/bootweave

.PHONY: stock-supervisor
stock-supervisor: openbsd
	$(DEV_TOOL) python tools/storage-preflight.py
	mkdir -p bin
	$(CC) $(CFLAGS) -static -s src/stock_supervisor.c src/stock_target.c src/stock_media.c -o bin/stock-supervisor

.PHONY: stock-relay
stock-relay: openbsd
	$(DEV_TOOL) python tools/storage-preflight.py
	mkdir -p bin
	$(CC) $(CFLAGS) -DBW_LAUNCH_RELAY -static -s src/stock_supervisor.c src/stock_target.c src/stock_media.c -o bin/stock-relay

openbsd:
	$(DEV_TOOL) openbsd

native-tools: openbsd
	$(DEV_TOOL) bootstrap

test test-stock test-ui test-storage test-handoff test-payload test-plan test-sanitizer-ubsan: native-tools

bin/bootweave: $(PLAN_SOURCES) src/plan.h src/private_cli.h
	$(DEV_TOOL) openbsd
	$(DEV_TOOL) python tools/storage-preflight.py
	mkdir -p bin
	$(CC) $(CFLAGS) -Isrc $(PLAN_SOURCES) -o $@

test-plan:
	$(DEV_TOOL) python tools/temper/run_retained.py test-plan -- $(DEV_TOOL) python -m unittest discover -s tests -v

test-sanitizer-ubsan:
	cd tests && /usr/local/bin/python3.14 -B ../tools/temper/run_retained.py test-sanitizer-ubsan -- /usr/local/bin/python3.14 -B -m unittest $(SANITIZER_TESTS) -v

test-sanitizer-asan:
	@test "$$(/usr/bin/uname -s)" = Darwin || { echo 'Use the admitted Darwin ASan guest' >&2; exit 77; }
	$(PORTABLE_PYTHON) -B tools/storage-preflight.py
	cd tests && BOOTWEAVE_SANITIZER_LANE=asan python3.14 -B ../tools/temper/run_retained.py test-sanitizer-asan -- python3.14 -B -m unittest $(SANITIZER_TESTS) -v

tools:
	$(DEV_TOOL) bootstrap

hooks:
	git config core.hooksPath .githooks

check:
	sh tools/check-repo.sh

lint:
	$(DEV_TOOL) shellcheck installer/stock/install.site tools/stock-media-check.sh
	$(DEV_TOOL) shellcheck tools/check-repo.sh tools/run-development-tool.sh .githooks/pre-commit .githooks/commit-msg research/ui/native-smoke.sh research/ramdisk/build.sh research/ramdisk/profile research/ramdisk/smoke.sh research/storage/build.sh research/storage/profile research/handoff/build.sh research/handoff/profile research/payload/native_build.sh research/payload/native_run.sh research/payload/auth_native_build.sh research/payload/auth_native_run.sh research/payload/auth_native_cleanup.sh research/payload/placement_build.sh research/payload/placement_run.sh research/payload/review_build.sh research/payload/review_run.sh research/installed/build.sh tests/native_build.sh tests/native_run.sh tests/native_trace_build.sh

test:
	$(DEV_TOOL) python tools/temper/run_retained.py test -- $(DEV_TOOL) python -m unittest discover -s tools/tests -v

test-stock:
	$(DEV_TOOL) python tools/temper/run_retained.py test-stock -- $(DEV_TOOL) python -m unittest tools.tests.test_package_closure tools.tests.test_stock_site tools.tests.test_stock_example tools.tests.test_stock_media tools.tests.test_ramdisk_phase -v

check-stock-metadata:
	$(PORTABLE_PYTHON) -B tools/temper/run_retained.py check-stock-metadata -- $(PORTABLE_PYTHON) -B -m unittest -v \
	    tools.tests.test_stock_example.ExampleMetadataTests \
	    tools.tests.test_package_closure.PackageClosureTests \
	    tools.tests.test_stock_site.StockSiteTests.test_separately_pinned_consumer_public_key \
	    tools.tests.test_stock_site.StockSiteTests.test_measured_deterministic_stock_bootstrap \
	    tools.tests.test_stock_site.StockSiteTests.test_refuses_injection_changed_and_incomplete_inventory \
	    tools.tests.test_stock_site.StockSiteTests.test_assembles_package_with_declared_absolute_regular_rcscript \
	    tools.tests.test_stock_site.StockSiteTests.test_invalid_extension_refuses_before_archive_creation \
	    tools.tests.test_stock_site.StockSiteTests.test_setup_must_match_selected_package_member \
	    tools.tests.test_stock_site.StockSiteTests.test_runtime_source_still_fits_approved_review_envelope

test-ui:
	$(DEV_TOOL) python tools/temper/run_retained.py test-ui -- $(DEV_TOOL) python -m unittest discover -s research/ui -v

test-storage:
	$(DEV_TOOL) python tools/temper/run_retained.py test-storage -- $(DEV_TOOL) python -m unittest discover -s research/storage -v

test-handoff:
	$(DEV_TOOL) python tools/temper/run_retained.py test-handoff -- $(DEV_TOOL) python -m unittest discover -s research/handoff -v

test-payload:
	$(DEV_TOOL) python tools/temper/run_retained.py test-payload -- $(DEV_TOOL) python -m unittest discover -s research/payload -v

secrets:
	$(DEV_TOOL) gitleaks dir --redact --no-banner --config .gitleaks.toml .

verify: native-tools check lint stock-supervisor stock-relay test test-ui test-storage test-handoff test-payload test-plan secrets

verify-stock: native-tools check lint stock-supervisor stock-relay test-stock secrets

.PHONY: storage-preflight
storage-preflight:
	$(PORTABLE_PYTHON) -B tools/storage-preflight.py
