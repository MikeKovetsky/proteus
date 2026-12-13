# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Learn an unknown exchange, replace it with Proteus, then challenge trading clients."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from . import challenge, referee, viewer

BUILD = challenge.HERE / "build"


def latest():
    marker = BUILD / "latest.txt"
    if not marker.exists():
        raise ValueError("run the demo first or specify a run folder")
    name = marker.read_text().strip()
    if not name.startswith("run-") or Path(name).name != name:
        raise ValueError("invalid saved run name")
    return BUILD / name


def summary(report):
    receipt = report["receipt"]
    for i, (clips, ties) in enumerate(zip(receipt["rules"]["clips"], receipt["rules"]["ties"]), 1):
        print("Order %d            %s shares, tie priorities %s" % (i, clips, ties))
    print("Program            %(entries)d/512 entries, %(tcam)d TCAM rules, %(bytes)d bytes" % receipt["stats"])
    print("Comparison         %(events)d matching UART events over %(sessions)d sessions" % report)
    print("Timing sweep       %(races)d races, including %(held_out)d at held-out offsets" % report["matrix"])
    print("One-bit control    SRAM row %(row)d changed event %(expected)02X to %(observed)02X" % report["mutation"])
    print("Gateway search     %d captured histories. Shortest failures on the clone" % len(report["corpus"]))
    for name, w in sorted(report["witnesses"].items()):
        print("  %-17s %s  correct %d, client %d" %
              (name, bytes(w["events"]).hex(" "), w["expected"], w["actual"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    prepare = commands.add_parser("prepare", help="generate a private venue card and print its commitment")
    prepare.add_argument("file", type=Path)
    demo = commands.add_parser("demo", help="record a fresh experiment")
    demo.add_argument("--card", type=Path, help="use a supplied private or public card")
    demo.add_argument("--out", type=Path, help="write to a new directory")
    for action in ("replay", "qubx"):
        check = commands.add_parser(action, help="reproduce recorded evidence" if action == "replay"
                                    else "pass recorded histories through the offline Qubx adapter")
        check.add_argument("folder", type=Path, nargs="?")
        if action == "replay":
            check.add_argument("--receipt", help="expected SHA-256 retained before reveal")
    args = parser.parse_args()
    if not args.action:
        args = parser.parse_args(["demo"])
    try:
        if args.action == "prepare":
            card = referee.generate()
            with args.file.open("xb") as out:
                out.write(referee.encode(card))
            print("Venue commitment   " + referee.commitment(card))
            return
        if args.action == "demo":
            card = json.loads(args.card.read_bytes()) if args.card else referee.generate()
            referee.validate(card)
            if args.out is not None:
                folder = args.out.resolve()
                folder.mkdir(mode=0o700, parents=True)
            else:
                BUILD.mkdir(exist_ok=True)
                folder = Path(tempfile.mkdtemp(dir=BUILD, prefix="run-"))
            print("RTL simulation     " + str(folder), flush=True)
            report = challenge.record(folder, card, say=lambda line: print(line, flush=True))
            viewer.render(folder, report)
            if args.out is None:
                (BUILD / "latest.txt").write_text(folder.name + "\n")
        else:
            folder = args.folder or latest()
            if args.action == "qubx":
                report, results = challenge.accounts_replay(folder)
                viewer.render(folder, report, results)
                print("Qubx %s offline. All positions and deal counts matched." % results["version"])
                for run in results["runs"]:
                    print("  %-25s %d/%d histories changed status on replay" %
                          ("Rejection before fill" if run["rejection_first"] else "Fill before rejection",
                           len(run["changes"]), run["histories"]))
                print(folder / "replay.html")
                return
            report = challenge.replay(folder, args.receipt)
            print("Fresh RTL run reproduced the complete report.")
        summary(report)
        print(folder / "replay.html")
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.SubprocessError,
            KeyError, TypeError, IndexError) as error:
        parser.exit(1, "Exchange challenge failed: %s\n" % error)


if __name__ == "__main__":
    main()
