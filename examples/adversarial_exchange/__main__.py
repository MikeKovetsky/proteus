# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Run the adversarial exchange or replay its saved evidence."""

import argparse
from pathlib import Path

from . import lab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["demo", "replay", "qubx"], nargs="?", default="demo")
    parser.add_argument("folder", type=Path, nargs="?", default=lab.DEFAULT)
    parser.add_argument("--gate", action="store_true", help="include the simulated pre-trade gate in the demo")
    args = parser.parse_args()
    if args.gate and args.action != "demo":
        parser.error("--gate is only used when recording a demo")
    try:
        if args.action == "qubx":
            result = lab.check_account(args.folder)
            sessions = result["sessions"]
            print("Qubx %s matched all %d sessions (%d events, %d fills) offline." %
                  (result["version"], len(sessions), sum(len(s["events"]) for s in sessions),
                   sum(s["deals"] for s in sessions)))
            print(args.folder / "qubx.json")
            return
        if args.action == "replay":
            report = lab.replay(args.folder)
            print("Reproduced every saved event, pin transition, position and witness.")
        else:
            report = lab.record(args.folder, args.gate)
    except (ImportError, OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        parser.exit(1, "Exchange check failed: %s\n" % error)

    print("Two Proteus RTL chips at %g MHz. Only SRAM row %d changes." %
          (report["clock_hz"] / 1e6, report["tie_row"]))
    for profile in report["profiles"].values():
        print("Observed %s priority on ties" % profile["inferred"])
        for name, result in profile["results"].items():
            detail = ""
            if result["witness"]:
                w = result["witness"]
                detail = "   reproduced at %+d clock(s), replay %s   venue %d / client %d" % (
                    w["offset"], "on" if w["replay"] else "off", w["expected"], w["actual"])
            print("  %-10s %2d/%d mismatches%s" % (name, result["failures"], result["trials"], detail))
    if "exposure" in report:
        print(report["exposure"]["summary"])
    if args.action == "demo":
        print(args.folder / "replay.html")


if __name__ == "__main__":
    main()
