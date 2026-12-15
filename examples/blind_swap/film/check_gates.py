# SPDX-License-Identifier: Apache-2.0
"""Replay the film replacement on an IHP netlist, or verify the recorded bus traffic."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from examples.blind_swap.controller import ResponseMismatch, exercise
from learn.lab.mystery import Peripheral

ROUTED_60922CF = "5b52653f5f7622b25feae4bbb13b7a913aced947e75de1081148b1dd3d41cbd6"
CELL_MODELS = {
    "udp.v": "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055",
    "stdcell.v": "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735",
}
PROGRAM = "ab434320cfbcb3b0c44d7767184c8fac6cd0776a71d530d11649b82add98b03d"
RESET, LOAD, FAULT = 0, 254, 255


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Reference:
    """Record the unchanged controller's stimulus against the revealed test card."""

    def __init__(self, card):
        self.dut = Peripheral(card)
        self.commands = []

    def reset(self):
        self.state = self.dut.reset()
        self.commands.append((RESET, b"", b""))

    def transfer(self, tx):
        state = self.dut.select(self.state)
        result = bytearray()
        for byte in tx:
            result.append(self.dut.sends(state))
            state = self.dut.byte(state, byte)
        self.state = self.dut.deselect(state)
        self.commands.append((len(tx), tx, bytes(result)))
        return bytes(result)


class Measured:
    """The second pass sees the actual sampled bytes and verifies each request."""

    def __init__(self, lines):
        self.lines = iter(lines)

    def reset(self):
        require(next(self.lines) == "RESET", "wrong reset position")

    def transfer(self, cmd):
        n, tx, rx = next(self.lines).split()
        require(len(cmd) == int(n) and cmd == int(tx, 16).to_bytes(len(cmd), "big"), "changed request")
        return int(rx, 16).to_bytes(len(cmd), "big")


def vectors_for(card, result, quick):
    target = Reference(card)
    count, digest = exercise(card, target)
    require(count == result["transactions"] == 3606 and digest.hex() == result["transcript"],
            "reference and RTL controller transcripts differ")
    commands = target.commands
    require([op[0] for op in commands[:7]] == [RESET, 11, 1, 1, 1, 11, 11], "opening sequence")
    normal = commands[:7] if quick else commands
    # Reset, locked read, three unlock commands, then the first bad reply.
    fault = commands[:6]
    n, tx, rx = fault[-1]
    require(rx == b"\xffJANE ST.\xff\xff", "unexpected unlocked reply")
    fault[-1] = n, tx, b"\xffKANE ST.\xff\xff"
    return [(LOAD, b"", b""), *normal, (FAULT, b"", b""), *fault]


def check_log(rows, vectors, result, card, quick):
    require(len(rows) == len(vectors), "incomplete or extra controller actions")
    for event, row in zip(vectors, rows):
        n, tx, rx = event
        if n in (LOAD, FAULT, RESET):
            require(row == {LOAD: "LOAD", FAULT: "FAULT", RESET: "RESET"}[n], "load or reset position")
        else:
            require(Measured([row]).transfer(tx) == rx, "incorrect sampled byte")
    split = rows.index("FAULT")
    if not quick:
        count, digest = exercise(card, Measured(rows[1:split]))
        require(count == 3606 and digest.hex() == result["transcript"], "controller mismatch")
        print("Unchanged controller accepted", count, "transactions, SHA-256", digest.hex())
    try:
        exercise(card, Measured(rows[split+1:]))
    except ResponseMismatch as error:
        require(str(error) == result["mutation"], "unexpected discrepancy")
        print("Unchanged controller rejected altered program at", error)
    else:
        raise ValueError("fault escaped detection")


def simulate(vectors, img, models, netlist):
    for name, expected in CELL_MODELS.items():
        require(sha256((models / name).read_bytes()).hexdigest() == expected, f"wrong IHP model {name}")
    digest = sha256(netlist.read_bytes()).hexdigest()
    label = "Routed 60922cf" if digest == ROUTED_60922CF else "Supplied"
    print(label, "functional netlist SHA-256", digest, flush=True)
    changed = bytearray(img)
    # The image ends with 109 pairs of little-endian words. Change bank B, row 73, bit 0.
    changed[len(img) - 109 * 8 + 73 * 8 + 4] ^= 1
    samples = sum(n * 8 for n, _, _ in vectors if 1 <= n <= 11)
    transfers = sum(1 for n, _, _ in vectors if 1 <= n <= 11)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        # One byte of length or control, 11 bytes MOSI, 11 bytes expected MISO.
        (work / "ops.hex").write_text("".join(
            f"{n:02x}{tx.hex():0>22}{rx.hex():0>22}\n" for n, tx, rx in vectors))
        (work / "images.hex").write_text("".join(f"{x:02x}\n" for x in img + changed))
        (work / "replay.sv").write_bytes((HERE / "replay.sv").read_bytes())
        sram = sorted((ROOT / "test/ihp_sram").glob("*.v"))
        subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "film_replay",
                        "-o", "check.vvp", *(models / name for name in CELL_MODELS),
                        *sram, netlist, "replay.sv"], cwd=work, check=True)
        run = subprocess.run(["vvp", "check.vvp", f"+count={len(vectors)}"], cwd=work,
                             text=True, check=True, stdout=subprocess.PIPE)
        print(run.stdout, end="")
        require(f"PASS {samples} SPI samples over {transfers} transactions" in run.stdout,
                "incomplete simulation")
        return (work / "actual.txt").read_text()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="6 MHz film run directory")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--netlist", type=Path, help="functional IHP netlist to simulate")
    source.add_argument("--check-log", type=Path, help="check a previous capture without a simulation")
    parser.add_argument("--models", type=Path, help="folder with IHP udp.v and stdcell.v")
    parser.add_argument("--quick", action="store_true", help="just six good and five fault transactions")
    parser.add_argument("--capture", type=Path, help="save verified reads in a new text file")
    args = parser.parse_args()
    if args.netlist and not args.models:
        parser.error("--netlist requires --models")
    if args.check_log and (args.capture or args.models):
        parser.error("--check-log only accepts --run and optionally --quick")
    if args.capture and args.capture.exists():
        parser.error("choose a new capture path")
    card = json.loads((HERE / "card.json").read_text())
    result = json.loads((args.run / "verification.json").read_text())
    require(json.loads((args.run / "reveal.json").read_text()) == card, "wrong card")
    settings = json.loads((args.run / "receipt.json").read_text())["settings"]
    require((settings["clock_khz"], settings["serve"]) == (60000, 6000), "wrong clock profile")
    img = (args.run / "clone.bin").read_bytes()
    require(len(img) == 901 and sha256(img).hexdigest() == PROGRAM, "wrong program")
    vectors = vectors_for(card, result, args.quick)
    if args.check_log:
        print("Checking a saved transcript. No simulation was run.")
        record = args.check_log.read_text()
    else:
        record = simulate(vectors, img, args.models.resolve(), args.netlist.resolve())
    check_log(record.splitlines(), vectors, result, card, args.quick)
    if args.capture:
        with args.capture.open("x") as output:
            output.write(record)


if __name__ == "__main__":
    main()
