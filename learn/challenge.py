# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Learn it, become it. Run a fresh blind SPI swap or replay a frozen result.

    python3 -m learn.challenge
    python3 -m learn.challenge demo --general --exhaustive
    python3 -m learn.challenge prepare /private/path --choose
    python3 -m learn.challenge replay RUN
See examples/blind_swap for the separated hardware procedure.
"""

import argparse
import getpass
import hashlib
import json
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from bakeoff.cand_table.entry import parse_image_v2

from . import account
from .lab import board, devices, families, jail, judge, mystery, swap


def say(line):
    print(line, flush=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def document(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def read_card(path):
    card = json.loads(Path(path).read_bytes())
    mystery.validate(card)
    return card


def identify(model):
    """Find reads that first return printable text after a mode change.

    This report uses only the published machine. Group aliases, and give a
    shortest access path plus a second read to show whether it relocks.
    """
    m = account.Machine("spi", model)
    mapper = account.Mapper(m)

    def read(q, x):
        q = m.step(q, account.SELECT)[0]
        q = m.step(q, x)[0]
        data = bytearray()
        for _ in range(10):
            q, value = m.step(q, 0)
            data.append(value)
        return bytes(data), m.step(q, account.DESELECT)[0]

    found = []
    for q in mapper.modes[1:]:
        for _, ops, _ in m.grouped(m.step(q, account.SELECT)[0], range(256)):
            code = ops[0]
            data, after = read(q, code)
            text = data.rstrip(b"\xff")
            if not text or len(text) > 8 or not all(32 <= x < 127 for x in text):
                continue
            # Report only newly exposed data, not a status value differing by mode.
            hidden = [op for op in ops if read(0, op)[0] == b"\xff" * 10]
            if hidden:
                again = read(after, hidden[0])[0]
                path = " | ".join("%02X" % op for op in mapper.reach[q] if op < 256)
                found.append((path, hidden, text.decode(), again))
    return found


def summary(result):
    stats = result["stats"]
    _, _, rules = parse_image_v2(result["image"])
    lines = ["%d queries, %d learned states, %d/512 entries, %d/16 masked rules." %
             (stats["queries"], stats["states"], stats["entries"], len(rules))]
    for path, ops, text, again in identify(result["model"]):
        lines += ["Recovered path     RESET  |  %s  |  %02X + dummy bytes" % (path, ops[0]),
                  "First read         %r" % text,
                  "Repeat the read    %s" % account.hexed(again),
                  "Read aliases (%2d)  %s" % (len(ops), account.ranges(ops))]
    return lines


def freeze(folder, target_hash, host_hash, result):
    if not result["ok"]:
        raise ValueError("learner refused [%s] %s" % (result["code"], result["reason"]))
    if families.digest() != host_hash:
        raise ValueError("host sources changed during the run")
    model = result["model"]
    report = (summary(result) + [""] + account.readable("spi", model) + [""] + result["needs"]
              + result["guarantee"] + result["warnings"] + result["differs"])
    files = {"clone.bin": result["image"], "model.json": document(model),
             "datasheet.txt": ("\n".join(report) + "\n").encode(),
             "states.dot": ("\n".join(account.dot("spi", model)) + "\n").encode()}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    stats = dict(result["stats"], rules=len(parse_image_v2(result["image"])[2]))
    receipt = document(dict(version=1, host=host_hash, commitment=target_hash, settings=result["told"],
                            files={name: digest(data) for name, data in files.items()}, stats=stats))
    (folder / "receipt.json").write_bytes(receipt)
    say("Image frozen       %s" % digest(result["image"]))
    say("Receipt SHA-256    %s" % digest(receipt))
    for line in summary(result):
        say(line)
    return digest(receipt)


def restore(folder, expected=None):
    raw = (folder / "receipt.json").read_bytes()
    if expected is not None and digest(raw) != expected:
        raise ValueError("receipt differs from the recorded digest")
    receipt = json.loads(raw)
    files = {}
    for name in ("clone.bin", "model.json", "datasheet.txt", "states.dot"):
        files[name] = (folder / name).read_bytes()
        if digest(files[name]) != receipt["files"][name]:
            raise ValueError("%s differs from the frozen copy" % name)
    return receipt, json.loads(files["model.json"]), files["clone.bin"]


def scope(folder, card, receipt, result):
    """An offline inspection tool. All line transitions come from the testbench."""
    template = (board.ROOT / "examples/blind_swap/scope.html").read_text()
    sheet = (folder / "datasheet.txt").read_text()
    settings = receipt["settings"]
    data = dict(traces=result["traces"], count=result["transactions"], key=card["key"],
                rate=settings["serve"], clock=settings["clock_khz"], sheet=sheet,
                states=receipt["stats"]["states"], entries=receipt["stats"]["entries"],
                rules=receipt["stats"]["rules"], commitment=receipt["commitment"],
                image=receipt["files"]["clone.bin"], transcript=result["transcript"])
    return template.replace("__CAPTURE__", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c"))


def replay(folder, card, expected, exhaustive, report=None):
    receipt, model, image = restore(folder, expected)
    if mystery.commitment(card) != receipt["commitment"]:
        raise ValueError("the revealed card does not match the commitment")
    settings = receipt["settings"]
    clock, rate = settings["clock_khz"], settings["serve"]
    if clock not in (60000, 27000) or rate != clock // 10:
        raise ValueError("unexpected controller rate in the receipt")
    say("Reveal verified    %r   key %s   read %02X   mask %02X" %
        (card["message"], " | ".join("%02X" % x for x in card["key"]), card["read"], card["mask"]))
    say("RTL replay         Same controller at %d kHz on each target." % rate)
    if exhaustive:
        say("Checking every reachable pair of model and RTL states. This can take a minute.")
    result = swap.verify(card, model, image, rate, exhaustive, clock_khz=clock)
    say("MATCH              %d transactions, including every opcode from each mode." % result["transactions"])
    say("Transcript SHA-256 %s" % result["transcript"])
    say("Model matched      %d reachable state pairs." % result["model_pairs"])
    if exhaustive:
        say("RTL matched        %(pairs)d state pairs, %(steps)d transitions and resets." % result["exhaustive"])
    say("Missing target     Detected.")
    say("One-bit corruption Detected at %s" % result["mutation"])
    if report is not None:
        with report.open("x", encoding="utf-8") as out:
            out.write(scope(folder, card, receipt, result))
        say("Offline pin replay %s" % report.resolve())
    return result


class SerialProbe:
    """A USB transport for the existing isolated load/exchange interface."""
    def __init__(self, port):
        self.port = port
        info = self.call("PING")
        if info.get("spi_probe") != 1 or info.get("clock_hz") != 27000000 or info.get("drive_kill") is not False:
            raise ValueError("expected the SPI probe bridge with UART and kill driver disabled")

    def call(self, text):
        self.port.write((text + "\n").encode("ascii"))
        line = self.port.readline()
        if not line:
            raise ValueError("Pico bridge did not reply")
        reply = json.loads(line)
        if not reply.get("ok"):
            raise ValueError(reply.get("error", "Pico bridge failure"))
        return reply

    def load(self, image):
        return self.call("LOAD " + image.hex())["ok"]

    def exchange(self, data, count):
        reply = self.call("X %d %s" % (count, data.hex()))
        return bytes.fromhex(reply["data"]), b""


@contextmanager
def bridge(port):
    try:
        import serial
    except ImportError:
        raise ValueError("install pyserial for a physical Pico bridge") from None
    with serial.Serial(port, 115200, timeout=10, write_timeout=10) as link:
        yield SerialProbe(link)


def run(args):
    if args.action == "prepare":
        if args.choose:
            message = getpass.getpass("Private message, 1 to 8 ASCII characters: ")
            raw = getpass.getpass("Secret key bytes, read, status, clear, in hex (blank for random): ")
            card = mystery.generate(message, list(bytes.fromhex(raw)) if raw else None)
        else:
            card = mystery.generate()
        args.folder.mkdir(mode=0o700)
        (args.folder / "card.json").write_bytes(mystery.encode(card))
        (args.folder / "challenge.h").write_text(mystery.header(card))
        say("Share only this SHA-256 commitment until freeze")
        say(mystery.commitment(card))
        return
    if args.action == "replay":
        replay(args.folder, read_card(args.card or args.folder / "reveal.json"), args.receipt,
               args.exhaustive, args.report)
        return
    if args.action == "load":
        receipt, _, image = restore(args.folder, args.receipt)
        if receipt["settings"]["clock_khz"] != 27000:
            raise ValueError("a Tang Nano replacement requires the 27 MHz profile")
        with bridge(args.port) as link:
            link.load(image)
        say("Bridge reports RUNNING. Check the independent controller before claiming a swap.")
        return

    host = families.digest()
    say("Learner SHA-256    %s" % host)
    if args.action == "fingerprint":
        return
    if args.out:
        folder = args.out
        folder.mkdir(mode=0o700, parents=True)
    else:
        board.BUILD.mkdir(exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="swap-", dir=str(board.BUILD)))
    say("Run directory      %s" % folder.resolve())
    physical = args.action == "probe"
    if physical:
        target = args.commitment.lower()
        if len(target) != 64 or len(bytes.fromhex(target)) != 32:
            raise ValueError("expected the judge's SHA-256 commitment")
    else:
        say("SIMULATION         Private SPI fixture and Verilated Proteus. No physical board.")
        card = read_card(args.card) if args.card else mystery.generate()
        target = mystery.commitment(card)
    say("Device commitment  %s" % target)
    clock = 27000 if physical or args.tang else 60000
    settings = dict(bus="spi", clock_khz=clock, serve=clock // 10, reset_us=10, boot_us=10)
    if physical or not args.general:
        settings["frame_bytes"] = 8
    if clock == 27000:
        settings["rate"] = 135
    say("Learning           %s via the isolated nibble link." %
        ("SPI read windows" if "frame_bytes" in settings else "General SPI behavior"))
    if physical:
        with bridge(args.port) as link:
            try:
                learned = jail.learn(link, settings)
            finally:
                link.call("STOP")
    else:
        with board.Board("spi") as dut:
            dut.run(5)
            dut.plug(devices.spi_table(mystery.Peripheral(card)))
            learned = jail.learn(dut, settings)
    frozen = freeze(folder, target, host, learned)
    if physical:
        say("Probe stopped. Keep the receipt digest. Power down before disconnecting the target.")
        return
    (folder / "reveal.json").write_bytes(mystery.encode(card))
    evidence = replay(folder, card, frozen, args.exhaustive, folder / "replay.html")
    (folder / "verification.json").write_bytes(document(evidence))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("fingerprint", help="record host and probe sources before a judge chooses a device")
    prepare = commands.add_parser("prepare", help="create the private judge files")
    prepare.add_argument("folder", type=Path)
    prepare.add_argument("--choose", action="store_true", help="choose a message and optionally opcodes privately")
    demo = commands.add_parser("demo", help="new simulated swap, the default")
    demo.add_argument("--general", action="store_true", help="use the full byte learner without a read window")
    demo.add_argument("--tang", action="store_true", help="simulate the 27 MHz board profile")
    check = commands.add_parser("replay", help="test the frozen files in RTL without running the learner")
    check.add_argument("--report", type=Path, help="write a new offline HTML pin replay")
    probe = commands.add_parser("probe", help="learn a disposable target via the physical Pico bridge")
    probe.add_argument("--commitment", required=True)
    load = commands.add_parser("load", help="load the frozen clone after disconnecting the target")
    for p in (demo, check):
        p.add_argument("--card", type=Path)
        p.add_argument("--exhaustive", action="store_true", help="also explore the RTL state product")
    for p in (check, load):
        p.add_argument("folder", type=Path)
        p.add_argument("--receipt", required=p is load, help="SHA-256 recorded at freeze")
    for p in (probe, load):
        p.add_argument("--port", required=True)
    for p in (demo, probe):
        p.add_argument("--out", type=Path, help="new directory for run evidence")
    args = parser.parse_args(argv)
    try:
        run(args if args.action else parser.parse_args(["demo"]))
    except (OSError, KeyError, ValueError, RuntimeError, judge.Fault) as error:
        print("FAILED  %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
