# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0

MODULE := examples.adversarial_exchange
export LEARN_JOBS ?= 2
QUBX_PYTHON ?= python3
.PHONY: demo test replay gate qubx

demo: gate
	cd ../.. && python3 -m $(MODULE) demo --gate

gate:
	$(MAKE) -C ../qubx_risk_gate sim

replay: gate
	cd ../.. && python3 -m $(MODULE) replay

test: gate
	cd ../.. && python3 -m unittest discover -s examples/adversarial_exchange -t .

qubx:
	cd ../.. && "$(QUBX_PYTHON)" -m unittest $(MODULE).qubx_check
	cd ../.. && "$(QUBX_PYTHON)" -m $(MODULE) qubx
