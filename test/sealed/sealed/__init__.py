"""The sealed test's benches. See ../SCENARIOS.md for what each scenario asks of the chip.

They run on the project's own harness (bakeoff/harness) and golden model (bakeoff/cand_table), which are imported
from the Proteus repository: PROTEUS_REPO when it is set, otherwise ../proteus beside this folder. Nothing is
written there, bytecode included.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = Path(os.environ.get("PROTEUS_REPO") or HERE.parent / "proteus").resolve()

sys.dont_write_bytecode = True
if not (REPO / "bakeoff" / "cand_table" / "chip.py").exists():
    raise SystemExit("no Proteus repository at %s: set PROTEUS_REPO" % REPO)
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
