# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0

MODULE := examples.mystery_exchange
export LEARN_JOBS ?= 2
QUBX_PYTHON ?= python3
.PHONY: demo random replay test qubx

demo:
	cd ../.. && python3 -m $(MODULE) demo --card examples/mystery_exchange/example.json

random:
	cd ../.. && python3 -m $(MODULE) demo

replay:
	cd ../.. && python3 -m $(MODULE) replay

test:
	cd ../.. && python3 -m unittest discover -s examples/mystery_exchange -t .

qubx:
	cd ../.. && "$(QUBX_PYTHON)" -m unittest $(MODULE).accounts_check
	cd ../.. && "$(QUBX_PYTHON)" -m $(MODULE) qubx
