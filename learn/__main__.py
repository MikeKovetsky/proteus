# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""python3 -m learn: learn it, become it.

  python3 -m learn.challenge   a fresh private SPI device, frozen image and offline pin replay
  python3 -m learn swap        one simulated flash, a controller swap and negative controls
  python3 -m learn shadow      the copy works beside its original, is caught, and is corrected: one device on each
                               bus with a secret that questions do not find. --draw N HASH: N devices of each
                               family instead, seeded from a commit's hash, every one counted.
                               --tang with it: at the FPGA board's 27 MHz, SPI only
  python3 -m learn             the demonstration and the negative controls, in a few minutes, and an account
                               of each device learned, written for a person (--dot DIR: also as Graphviz graphs)
  python3 -m learn evaluate    the 160 devices seeded from the first freeze, every failure counted: the first
                               blind run's, now a development set. --host first runs the first freeze's host
  python3 -m learn baselines   the baselines in full, as long as the questions
  python3 -m learn measure     capacity and memory

It runs two heavy processes at a time. LEARN_JOBS sets another number, which changes the time and no result.
All of it is simulation. It needs Verilator, Icarus and cocotb from the OSS CAD Suite:
    source ~/oss-cad-suite/environment"""

import argparse
import os
import shutil
import sys
import tempfile
import textwrap
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import account
from .lab import board, cases, cloning, devices, families, judge, measure, passive, replace, shadow

SHORT = (1000, 10000)  # transactions recorded, in the demonstration
LONG = (100, 1000, 10000, 100000)
OVER_RATE = 10000  # kHz: twice the rate the SPI controller ships at, past what the flash's copy serves
WIDTH = 118


def say(text=""):
    print(text, flush=True)


def wrapped(text, indent="", hang=None):
    say(textwrap.fill(text, WIDTH, initial_indent=indent, subsequent_indent=indent if hang is None else hang))


def heading(text):
    say()
    say(text)
    say("-" * len(text))


def seconds(ms):
    return "%.1f s" % (ms / 1000.0)


def learned(case):
    return case, cases.run(case)


def learn_all():
    every = cases.DEMONSTRATION + cases.CONTROLS
    done = {}
    with ThreadPoolExecutor(board.jobs()) as pool:
        for future in as_completed([pool.submit(learned, case) for case in every]):
            case, found = future.result()
            done[case.name] = found
            say("  %2d/%d  %-36s %s" % (len(done), len(every), case.name, found[1]["verdict"]))
    return done


def show_learning(done):
    heading("1. Learn it: the host asks through the chip's pins, and writes the chip's program")
    say("%-12s %6s %10s %9s %9s %8s  %s" % ("device", "states", "symbols", "chip", "here", "entries",
                                             "the judge, over every reachable state and symbol"))
    good = True
    for case in cases.DEMONSTRATION:
        result, report = done[case.name]
        good = good and report["expected"]
        if not result["ok"]:
            say("%-12s no program: %s" % (case.name, result["reason"]))
            continue
        stats = result["stats"]
        judged = ", ".join("%s at %d kHz (%d steps)" % ("equal" if found["equal"] and found["complete"] else
                                                      "NOT EQUAL", found["khz"], found["steps"])
                           for found in report["clone"])
        say("%-12s %6d %10d %9s %9s %4d/512  %s: %s" % (
            case.name, stats["states"], stats["symbols"], seconds(result["chip_ms"]),
            "%.0f s" % result["wall_s"], stats["entries"], report["verdict"], judged))
    for case in cases.DEMONSTRATION:
        say("  %s: %s" % (case.name, case.why))
    result = done[cases.DEMONSTRATION[0].name][0]
    for title, key in (("What the host had to be told or given", "needs"), ("What it guarantees", "guarantee"),
                       ("What it warns of", "warnings")):
        say()
        say("%s, for the flash:" % title)
        for i, line in enumerate(result[key], 1):
            wrapped("%d. %s" % (i, line), "  ", "     ")
    return good


def spread(least_most):
    least, most = int(round(least_most[0])), int(round(least_most[1]))
    return "%d" % least if least == most else "%d to %d" % (least, most)


def show_replacement(done, selected=cases.DEMONSTRATION, count=replace.TRAFFIC):
    heading("2. Become it: the device is taken away and the shipped controller faces the clone, on two chips' RTL")
    good = True
    with replace.Pair() as pair:
        for case in selected:
            image = done[case.name][0]["image"]
            if image is None:
                good = False
                say("%s: no program to put in its place" % case.name)
                continue
            found = replace.replacement(pair, case.name, image, count=count)
            good = good and found["replaced"] and not found["problems"]
            say("%s: %s over %d transactions" % (
                case.name, "replaced" if found["replaced"] else "NOT REPLACED", found["transactions"]))
            for key, value in found.items():
                if key.startswith(("test", "same")):
                    say("    %-52s %s" % (key, "yes" if value else "NO"))
                elif key.startswith("at 10 MHz"):
                    say("    outside its rate, %-34s %s" % (key + " that test", "yes" if value else "no"))
            for edge in sorted(found["delays"]["device"]):
                device, clone = (found["delays"][who].get(edge) or [0, 0] for who in ("device", "clone"))
                say("    where timing differs, after %-10s device %s ns, clone %s ns" % (
                    edge, spread(device), spread(clone)))
            for problem in found["problems"]:
                say("    problem: %s" % problem)
    return good


def show_limit(done):
    case = cases.DEMONSTRATION[0]
    image = done[case.name][0]["image"]
    if image is None:
        return False
    table = case.device()
    with board.Board(case.bus) as on:
        found = judge.clone(on, image, judge.Minimal(judge.TRUTH[case.bus](table)), OVER_RATE)
    wrapped("flash at %d kHz, past the rate the host was told it would serve: %s" % (
        OVER_RATE, "the judge finds no difference" if found["equal"] else
        "NOT the device, says the judge. It is too slow there, and a test that passes there doesn't show it."))
    return True


def baseline_row(part, length, learner, row):
    found, of = row["hidden features"]
    say("%-12s %-22s %9s %9s %7.1f%% %7d/%-3d %9s  %s" % (
        part, learner, length, row.get("symbols", ""), 100 * row["normal traffic"], row["device test"][0],
        row["device test"][1], "%d/%d" % (found, of) if of else "none", "exact" if row["exact"] else "no"))


def baseline_header():
    say("%-12s %-22s %9s %9s %8s %11s %10s %s" % ("device", "learner", "recorded", "symbols", "traffic",
                                                  "its test", "hidden", "exact"))


def show_baselines(done, lengths):
    heading("3. What questioning finds that a recording of normal traffic does not")
    baseline_header()
    for case in cases.DEMONSTRATION:
        result = done[case.name][0]
        if not result["model"]:
            continue
        found = passive.compared(case.name, case.device(), result["model"], lengths)
        baseline_row(case.name, "-", "questions (active)", dict(found["active"], symbols=result["stats"]["symbols"]))
        for length in lengths:
            for learner in ("passive", "states told"):
                if (length, learner) in found:
                    baseline_row(case.name, length, learner, found[(length, learner)])
    say("  passive: state merging, helped with the alphabet, the phases and the defaults. states told: a reference")
    say("  that is given the true state at each step. `python3 -m learn baselines` records as much as was asked.")


def show_controls(done):
    heading("4. The negative controls: what it must refuse, and what no test through the pins can find")
    good = True
    for case in cases.CONTROLS:
        result, report = done[case.name]
        good = good and report["expected"]
        say("%-4s %-36s %-15s %s" % ("ok" if report["expected"] else "BAD", case.name, report["verdict"],
                                     "" if result["code"] == "ok" else result["code"]))
        wrapped(case.why, "       ")
    return good


def show_accounts(done, dot, selected=cases.DEMONSTRATION, number=5):
    heading("%d. What was learned from the exported model" % number)
    wrapped("A mode is a state the device rests in between transactions. Bytes that act alike are grouped. Each "
            "account is checked against the one written the same way from the device's own description, which "
            "the host never saw.")
    good = True
    for case in selected:
        result = done[case.name][0]
        if not result["model"]:
            good = False
            say("%s: no model to write out: %s" % (case.name, result["reason"]))
            continue
        lines = account.readable(case.bus, result["model"])
        truth = cloning.generate(case.device(), case.told.get("serve", 400), case.told.get("inputs"))[1]["model"]
        same = lines == account.readable(case.bus, truth)
        good = good and same
        say()
        say("%s (%s): %s" % (case.name, case.why, "the same account as its description gives" if same else
                             "NOT the account its description gives"))
        for line in lines:
            say("  " + line if line else "")
        if dot:
            path = os.path.join(dot, case.name + ".dot")
            with open(path, "w") as out:
                out.write("\n".join(account.dot(case.bus, result["model"], case.name)) + "\n")
            say("  the states as a graph: %s (dot -Tsvg %s, where Graphviz is installed)" % (path, path))
    return good


def swap(dot=None):
    """One device, using the same isolated host and independent checker as the full demo."""
    from bakeoff.cand_table.entry import DEPTH, parse_image_v2

    case = next(c for c in cases.DEMONSTRATION if c.name == "flash")
    heading("1. Learn the simulated flash through the chip pins")
    board.build()
    result, report = cases.run(case)
    if not report["expected"] or not result["ok"]:
        say("Learning failed (%s). %s" % (report["verdict"], result["reason"]))
        return 1
    configs, words, rules = parse_image_v2(result["image"])
    say("%s. %d inferred states, %d machine, %d entries used, %d free, %d TCAM rules, decision depth %d."
        % (report["verdict"], result["stats"]["states"], len(configs), len(words), DEPTH - len(words),
           len(rules), result["stats"]["chain"]))
    for line in result["warnings"]:
        wrapped(line)
    done = {case.name: (result, report)}
    # The fixed transaction script includes identity, a hidden mode and key,
    # plus deliberately corrupted copies. The full demo adds random traffic.
    passed = show_replacement(done, (case,), count=0)
    return 0 if show_accounts(done, dot, (case,), number=3) and passed else 1


def demonstration(dot=None):
    began = time.time()
    say("Learn it, become it. Simulation only: Verilated and Icarus RTL, devices made up for this, no hardware.")
    say("The host writes the program. The chip asks the questions and then runs what was written.")
    say()
    say("Learning %d devices and %d controls, %d at a time (a few minutes in all):"
        % (len(cases.DEMONSTRATION), len(cases.CONTROLS), board.jobs()))
    board.build()
    done = learn_all()
    good = show_learning(done)
    good = show_replacement(done) and good
    good = show_limit(done) and good
    show_baselines(done, SHORT)
    good = show_controls(done) and good
    good = show_accounts(done, dot) and good
    say()
    say("%s in %.0f s" % ("All as it must be," if good else "NOT as it must be,", time.time() - began))
    return 0 if good else 1


def evaluation(out, host):
    with tempfile.TemporaryDirectory(prefix="learn-first-") as kept:
        if host == "first":
            source, which = families.first_host(kept), "first freeze"
        else:
            source, which = families.ROOT / "learn/host", families.which()
        if out:
            with open(out, "w"):
                pass
        began = time.time()
        rows = families.evaluate(out, say=say, source=source)
    if which == "first freeze":
        title = "The host frozen at %s, on devices seeded from that hash: the first blind run" % families.FREEZE[:7]
    else:
        title = ("The host as it is now (%s, digest %s), on the devices seeded from the first freeze: a development "
                 "set, no blind result" % (which or "no freeze", families.digest()[:12]))
    heading(title)
    for line in families.summary(rows):
        say(line)
    say("%.0f s" % (time.time() - began))
    return 1 if any(row["verdict"] in judge.FAILURES for row in rows) else 0


def baselines():
    board.build()
    done = {case.name: cases.run(case) for case in cases.DEMONSTRATION}
    heading("The baselines in full")
    baseline_header()
    for case in cases.DEMONSTRATION:
        result, table = done[case.name][0], case.device()
        if not result["model"]:
            say("%s: no model to compare: %s" % (case.name, result["reason"]))
            return 1
        symbols = result["stats"]["symbols"]
        lengths = sorted(set(LONG + (passive.as_long(case.name, table, symbols),)))
        found = passive.compared(case.name, table, result["model"], lengths)
        baseline_row(case.name, "-", "questions (active)", dict(found["active"], symbols=symbols))
        for length in lengths:
            for learner in ("passive", "states told"):
                if (length, learner) in found:
                    baseline_row(case.name, length, learner, found[(length, learner)])
        for seed in (1, 2, 3):
            with board.Board(case.bus, seed) as on:
                on.plug(table)
                row = passive.questioned_at_random(case.name, table, on, dict(case.told, bus=case.bus, seed=seed),
                                                   symbols)
            if row.get("reason"):
                say("%-12s random questions %d: no model: %s" % (case.name, seed, row["reason"]))
            else:
                baseline_row(case.name, "-", "random questions %d" % seed, row)
    return 0


def shadowing():
    """Two devices of the development set. In each, one part of the manual cannot be found by asking."""
    board.build()
    good = True
    wrapped("The device keeps its place. The copy runs in the chip beside it and answers on P5 only. The chip "
            "compares the bits that the device sends with the copy's. This is RTL simulation, with a controller that "
            "opens the locked part of the manual in %g%% of its turns." % (100 * shadow.RARE))
    for family in ("spi untraced", "i2c untraced"):
        table = families.device(family, 0)
        with board.Board(table.bus, 7) as on:
            on.plug(table)
            heading("%s: learn, run beside, relearn" % table.name)
            seed = families.seed(family, 0)
            result, done, seen = shadow.rounds(on, families.part(family, 0), table, seed)
            for number, row in enumerate(done, 1):
                if "outcome" not in row:
                    say("copy %d: %s. %s" % (number, row["code"], row["reason"]))
                    continue
                say("copy %d: %d states, %d questions. Beside the device at %d kHz: %s" % (
                    number, row["states"], row["queries"], row["khz"],
                    "caught in transaction %d" % row["flagged"] if row["outcome"] == shadow.CAUGHT else
                    "%s for %d transactions" % (row["outcome"], row["transactions"])))
                if row["outcome"] == shadow.CAUGHT:
                    say("    %-34s %-8s %s" % ("the controller", "device", "copy"))
                    for line in shadow.spoken(table.bus, row["said"]):
                        say("    %-34s %-8s %s" % line)
                    say("    The host gives the conversation since the device's last reset back to the learner "
                        "(%s symbols)." % " and ".join("%d" % len(word) for word in row["conversations"]))
            verdict = judge.judge(on, table, result)["verdict"]
            say("The judge, over every reachable state and symbol of the last copy: %s" % verdict)
            rows = [{"rounds": done, "verdict": verdict, "family": family, "i": 0}]
            for name, count in shadow.totals(rows).items():
                say("    %-52s %d" % (name, count))
            good = good and verdict == judge.EXACT and len(done) > 1 and not shadow.failures(rows)

            heading("%s: what it cannot do" % table.name)
            on.plug(table)  # the judge had taken it off the board
            first = shadow.rounds(on, families.part(family, 0), table, seed, rare=0.0, most=1)
            quiet = first[1][0]
            say("A controller that never opens the locked part: %s for %d transactions, and the copy is %s." % (
                quiet["outcome"], quiet["transactions"], "right" if quiet["model_exact"] else "still wrong"))
            good = good and quiet["outcome"] == shadow.QUIET and not quiet["model_exact"]
            coming = shadow.traffic(families.part(family, 0), shadow.random.Random(seed))
            slow = shadow.beside(on, table, first[0], coming, gap=60000)
            say("A host that takes 1 ms over each byte: %s by transaction %d, so nothing is given to the "
                "learner. Wrong answers on the bus: %d." % (
                    "the chip reports a gap" if slow["outcome"] == shadow.LOST else slow["outcome"],
                    slow["transactions"], slow["wrong_answers"]))
            good = good and slow["outcome"] == shadow.LOST and not slow["wrong_answers"]
    say()
    say("All as it must be." if good else "NOT as it must be.")
    return 0 if good else 1


def shadow_draw(count, freeze, out, tang=False):
    began = time.time()
    if out:
        with open(out, "w"):
            pass
    options = {"clock_khz": 27000} if tang else {}  # there the monitors follow SPI only
    chosen = [family for family in families.FAMILIES if family.startswith("spi") or not tang]
    tasks = [(family, i, freeze, options) for i in range(count) for family in chosen]
    rows = shadow.evaluate(tasks, out, say=say)
    heading("%d devices seeded from %s, each learned, run beside and relearned%s" % (
        len(rows), freeze[:7], ", with the board's 27 MHz clock" if tang else ""))
    for line in shadow.summary(rows):
        say(line)
    say("%.0f s" % (time.time() - began))
    bad = shadow.failures(rows)
    for line in bad:
        say("MUST NOT HAPPEN: %s" % line)
    return 1 if bad else 0


def measurements():
    board.build()
    heading("Capacity: the generator alone, every program that fits judged on RTL")
    good = True
    for row in measure.capacity():
        good = good and row["verdict"] not in judge.FAILURES
        each = "" if row["entries"] is None else "%.1f a state" % (row["entries"] / row["states"])
        say("%-32s %-12s %4d states %5s entries %-12s %s" % (
            row["name"], "inputs told" if row["inputs"] else "all bytes", row["states"], row["entries"], each,
            row["verdict"]))
    heading("The host's memory, in CPython")
    for case in cases.DEMONSTRATION:
        found = measure.memory(getattr(devices, case.name)(), case.told)
        good = good and found["ok"]
        say("%-12s %4d kB alive at most, over %d questions (%d kB with garbage not yet collected)" % (
            case.name, found["alive"] // 1000, found["queries"] or 0, found["peak"] // 1000))
    return 0 if good else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m learn", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="?", default="demo", choices=("swap", "demo", "shadow", "evaluate", "baselines", "measure"))
    parser.add_argument("--draw", nargs=2, metavar=("N", "HASH"), help="shadow: N devices of each family, seeded "
                        "from this commit's full hash")
    parser.add_argument("--tang", action="store_true", help="shadow --draw: the SPI families at the 27 MHz of the "
                        "Tang Nano 9K")
    parser.add_argument("--out", help="evaluate, or shadow --draw: also write each device's row to this file, as JSON lines")
    parser.add_argument("--host", choices=("now", "first"), default="now",
                        help="evaluate: the host as it is now, or the first freeze's, from git")
    parser.add_argument("--dot", metavar="DIR", help="demo or swap: also write each learned device as a Graphviz graph here")
    asked = parser.parse_args(argv)
    missing = [tool for tool in ("verilator", "iverilog") if not shutil.which(tool)]
    if missing:
        say("%s not found. Run this first:  source ~/oss-cad-suite/environment" % " and ".join(missing))
        return 2
    if asked.what == "evaluate":
        return evaluation(asked.out, asked.host)
    if asked.what == "shadow":
        return shadow_draw(int(asked.draw[0]), asked.draw[1], asked.out, asked.tang) if asked.draw else shadowing()
    if asked.what == "baselines":
        return baselines()
    if asked.dot and not os.path.isdir(asked.dot):
        say("--dot needs a folder that exists: %s" % asked.dot)
        return 2
    if asked.what == "swap":
        return swap(asked.dot)
    return measurements() if asked.what == "measure" else demonstration(asked.dot)


if __name__ == "__main__":
    sys.exit(main())
