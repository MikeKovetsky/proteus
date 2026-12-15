# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
.PHONY: test sample
export LEARN_JOBS ?= 2
test:
	cd ../.. && python3 -m unittest examples.spanrail.test_public examples.spanrail.test_stress \
		examples.spanrail.test_limits examples.spanrail.rtl.test_bridge examples.spanrail.test_system

sample:
	@cd ../.. && python3 -m examples.spanrail
