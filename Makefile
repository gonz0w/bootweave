.PHONY: openbsd native-tools tools hooks check lint test test-stock check-stock-metadata test-ui test-storage test-handoff test-payload test-plan build secrets verify

CC = /usr/bin/cc
DEV_TOOL = sh tools/run-development-tool.sh
PORTABLE_PYTHON ?= python3.14
CFLAGS = -O2 -std=c99 -Wall -Wextra -Werror -pedantic
PLAN_SOURCES = src/main.c src/plan.c src/plan_io.c src/native.c

build: openbsd bin/bootweave

openbsd:
	$(DEV_TOOL) openbsd

native-tools: openbsd
	$(DEV_TOOL) bootstrap

test test-stock test-ui test-storage test-handoff test-payload test-plan: native-tools

bin/bootweave: $(PLAN_SOURCES) src/plan.h src/private_cli.h
	$(DEV_TOOL) openbsd
	mkdir -p bin
	$(CC) $(CFLAGS) -Isrc $(PLAN_SOURCES) -o $@

test-plan:
	$(DEV_TOOL) python -m unittest discover -s tests -v

tools:
	$(DEV_TOOL) bootstrap

hooks:
	git config core.hooksPath .githooks

check:
	sh tools/check-repo.sh

lint:
	$(DEV_TOOL) shellcheck installer/stock/install.site
	$(DEV_TOOL) shellcheck tools/check-repo.sh tools/run-development-tool.sh .githooks/pre-commit .githooks/commit-msg research/ui/native-smoke.sh research/ramdisk/build.sh research/ramdisk/profile research/ramdisk/smoke.sh research/storage/build.sh research/storage/profile research/handoff/build.sh research/handoff/profile research/payload/native_build.sh research/payload/native_run.sh research/payload/auth_native_build.sh research/payload/auth_native_run.sh research/payload/auth_native_cleanup.sh research/payload/placement_build.sh research/payload/placement_run.sh research/payload/review_build.sh research/payload/review_run.sh research/installed/build.sh tests/native_build.sh tests/native_run.sh tests/native_trace_build.sh

test:
	$(DEV_TOOL) python -m unittest discover -s tools/tests -v

test-stock:
	$(DEV_TOOL) python -m unittest tools.tests.test_package_closure tools.tests.test_stock_site -v

check-stock-metadata:
	$(PORTABLE_PYTHON) -B -m unittest -v \
	    tools.tests.test_package_closure.PackageClosureTests \
	    tools.tests.test_stock_site.StockSiteTests.test_measured_deterministic_stock_bootstrap \
	    tools.tests.test_stock_site.StockSiteTests.test_refuses_injection_changed_and_incomplete_inventory \
	    tools.tests.test_stock_site.StockSiteTests.test_assembles_package_with_declared_absolute_regular_rcscript \
	    tools.tests.test_stock_site.StockSiteTests.test_invalid_extension_refuses_before_archive_creation \
	    tools.tests.test_stock_site.StockSiteTests.test_runtime_source_still_fits_approved_review_envelope

test-ui:
	$(DEV_TOOL) python -m unittest discover -s research/ui -v

test-storage:
	$(DEV_TOOL) python -m unittest discover -s research/storage -v

test-handoff:
	$(DEV_TOOL) python -m unittest discover -s research/handoff -v

test-payload:
	$(DEV_TOOL) python -m unittest discover -s research/payload -v

secrets:
	$(DEV_TOOL) gitleaks dir --redact --no-banner --config .gitleaks.toml .

verify: native-tools check lint test test-ui test-storage test-handoff test-payload test-plan secrets
