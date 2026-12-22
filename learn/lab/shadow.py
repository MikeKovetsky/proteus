# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Shadow mode on the bench: the device keeps its place, and its copy is checked against real use.

    learn     the host questions the device and writes the copy, and the same copy with its monitors
    watch     the device goes back to work for a controller that knows its manual. The copy answers on P5, the
              chip compares, and the host reads the conversation through the pins
    relearn   a conversation that broke the copy goes back to the learner as a counterexample

This ends after ENOUGH quiet transactions in a row, at a refusal, or after ROUNDS. Only what the chip sent
decides. The truth is used for two things the host never hears of: whether each answer on the bus was the
device's own, and which transaction should have been flagged. The judge then compares the last copy with the
truth exhaustively, as it does any copy."""

import json
import random
import time
import traceback
from collections import Counter
from multiprocessing import Pool

from ..host.shadow import PREDICT, Watch
from . import board, families, jail, judge

ENOUGH = 1000     # transactions without a mismatch, after which the copy is trusted
SESSION = 100     # transactions between two resets of the device
RARE = 0.025      # of transactions, those that go through the locked part of the manual
ROUNDS = 6
ONLY = 1 << PREDICT
GAP = 100         # clocks with nothing on the bus after each transaction
CAUGHT, QUIET, LOST, UNTAUGHT = "caught", "quiet", "lost", "caught, no recording"


# ---- a controller that knows the manual

def spi_read(op, rng):
    return [judge.SELECT, op] + [rng.randrange(256) for _ in range(rng.randint(1, 4))] + [judge.DESELECT]


def spi_send(*data):
    return [judge.SELECT] + list(data) + [judge.DESELECT]


def i2c_send(address, *data):
    return [judge.START + (address << 1)] + list(data) + [judge.STOP]


def i2c_read(address, rng, *pointer):
    first = [judge.START + (address << 1)] + list(pointer) if pointer else []
    return (first + [judge.START + (address << 1 | 1)] + [judge.READ_ACK] * rng.randint(0, 3) +
            [judge.READ_NACK, judge.STOP])


def manual(part, rng, rare):
    """What the controller does next: some whole transactions. `rare` is the share that opens a locked part."""
    kind = type(part)
    if kind is families.SpiRegisters:
        if part.banks > 1 and rng.random() < 0.15:
            return [spi_send(part.switch, rng.choice(part.picks))]
        return [spi_read(rng.choice(part.ops), rng)]
    if kind is families.SpiModes:
        return [spi_send(rng.choice(part.orders)) if rng.random() < 0.4 else spi_read(rng.choice(part.reads), rng)]
    if kind in (families.SpiTraced, families.SpiUntraced):
        if rng.random() < rare:
            return [spi_send(x) for x in part.key] + [spi_read(part.secret, rng)]
        return [spi_read(rng.choice((part.identity, part.status) if part.traced else (part.identity,)), rng)]
    if kind is families.SpiFields:
        group = part.change if rng.random() < 0.3 else rng.choice(part.reads)
        op = group << part.free | rng.randrange(1 << part.free)
        return [spi_send(op) if group == part.change else spi_read(op, rng)]
    if kind is families.I2cRegisters:
        if rng.random() < 0.2:
            return [i2c_send(part.address, part.pointers[part.control], rng.choice(part.settings))]
        return [i2c_read(part.address, rng, rng.choice(part.pointers))]
    if kind is families.I2cModes:
        return [i2c_send(part.address, rng.choice(part.orders)) if rng.random() < 0.4 else
                i2c_read(part.address, rng)]
    if kind in (families.I2cTraced, families.I2cUntraced):
        if rng.random() < rare:
            return [i2c_send(part.address, x) for x in part.key] + [i2c_read(part.other, rng)]
        return [i2c_read(part.address, rng)]
    address = part.address ^ rng.randrange(1 << part.pins)
    if rng.random() < 0.4:
        return [i2c_send(address, rng.choice(part.groups) << part.free | rng.randrange(1 << part.free))]
    return [i2c_read(address, rng)]


def traffic(part, rng, rare=RARE):
    """Transactions without end, with None where the controller resets the device."""
    while True:
        sent = 0
        while sent < SESSION:
            for transaction in manual(part, rng, rare):
                yield transaction
                sent += 1
        yield None


# ---- one stretch beside the device

class Pair:
    """The truth and the learned model, side by side, to say what each would answer."""

    def __init__(self, table, model):
        self.truth, self.model = judge.TRUTH[table.bus](table), model
        self.rows = [{s: (to, out) for s, to, out in row} for row in model["rows"]]
        self.learned = set(model["alphabet"])
        self.reset()

    def reset(self):
        self.state, self.at = (0, 0), 0

    def step(self, s):
        """(the device's answer, the copy's, or None where the copy is no longer on the same path)."""
        self.state, out = self.truth.step(self.state, s)
        found = None if self.at is None else judge.hypothesis_step(self.truth, self.model, self.rows, self.learned,
                                                                   self.at, s)
        self.at = found[0] if found else None
        return out, found[1] if found else None


def beside(on, table, result, coming, enough=ENOUGH, gap=4, clock_khz=60000):
    """Runs the shadow under `coming` until it has a recording of a mismatch, or `enough` transactions were quiet,
    or `enough` more brought no recording of the one it saw. `gap` is how many clocks the host takes over each
    byte it reads."""
    khz, pair = result["shadow"]["khz"], Pair(table, result["model"])
    if not on.load(result["shadow"]["image"]):
        raise RuntimeError("the shadow does not load")
    control, watch = judge.CONTROLLER[on.bus](on, khz, clock_khz=clock_khz), Watch(on.bus)
    row = {"khz": khz, "outcome": QUIET, "wrong_answers": 0, "should_flag": None, "flagged": None, "faults": []}
    on.listen(True, gap)
    began = on.cycle
    control.reset()
    on.clear()
    count = 0

    def host():
        overflow = bool(on.pins().status & judge.OVERFLOW)
        watch.feed(*on.heard(), overflow)
        return overflow

    try:
        for transaction in coming:
            if transaction is None:
                control.reset()
                pair.reset()
                continue
            said = []
            for s in transaction:
                got = control.op(s)
                out, copy = pair.step(s)
                said.append((s, out, copy))
                if got != out:
                    row["wrong_answers"] += 1
                if on.bus == "i2c" and s < judge.READ_ACK and got:  # not acknowledged: give up
                    control.op(judge.STOP)
                    said.append((judge.STOP,) + pair.step(judge.STOP))
                    break
            if row["should_flag"] is None and any(out != copy for _, out, copy in said):
                row["should_flag"], row["said"] = count + 1, said
            count += 1
            on.run(GAP)
            if host():
                row["outcome"] = LOST
                break
            if watch.mismatched and row["flagged"] is None:
                row["flagged"] = count
            if watch.conversations():
                row["outcome"] = CAUGHT
                break
            if count >= enough + (row["flagged"] or 0):
                break
    except judge.Fault as fault:
        row["faults"].append(str(fault))
    if row["outcome"] == QUIET and row["flagged"]:
        row["outcome"] = UNTAUGHT
    pins = on.pins()
    if pins.drove & ~ONLY:
        row["faults"].append("the chip drove pins %02X" % pins.drove)
    if pins.contention:
        row["faults"].append("two drivers disagreed")
    on.listen(False)
    on.far(0, 0)  # the controller lets go of the bus, so that the host may ask again
    row.update(transactions=count, bus_ms=(on.cycle - began) / float(clock_khz), trapped=watch.trapped,
               conversations=watch.conversations())
    return row


# ---- the loop

def rounds(on, part, table, seed, rare=RARE, enough=ENOUGH, most=ROUNDS, say=None, clock_khz=60000):
    """Learn, run beside, relearn. Returns (the last result, one row a round, the conversations fed back)."""
    coming = traffic(part, random.Random(families.seed("the controller's", seed)), rare)
    seen, done, result = [], [], None
    learner_seed = families.seed("the learner's", seed) % 100000 + 1  # nothing of the device in it
    while len(done) < most:
        told = {"bus": table.bus, "seed": learner_seed, "shadow": 1, "clock_khz": clock_khz}
        if seen:
            told["seen"] = seen
        result = jail.learn(on, told)
        row = {"code": result["code"], "reason": result["reason"], "queries": result["stats"].get("queries"),
               "states": result["stats"].get("states"), "found_by": result["stats"].get("found_by"),
               "learn_ms": result.get("chip_ms"), "entries": result["stats"].get("entries")}
        if result["model"]:
            truth = judge.TRUTH[table.bus](table)
            row["model_exact"] = judge.hypothesis(truth, judge.Minimal(truth), result["model"])["equal"]
        done.append(row)
        if result["ok"] and result["shadow"]["image"] is None:
            row.update(code="no shadow", reason=result["shadow"]["reason"])
        if row["code"] != "ok":
            break
        row["shadow_entries"] = result["shadow"]["entries"]
        row.update(beside(on, table, result, coming, enough, clock_khz=clock_khz))
        if say:
            say("  round %d: %s after %d transactions" % (len(done), row["outcome"], row["transactions"]))
        if row["outcome"] != CAUGHT or row["faults"]:
            break
        seen += [word for word in row["conversations"] if word not in seen]
    return result, done, seen


def one(task):
    """One device through the loop, then judged. Whatever goes wrong is a row, and a failure."""
    family, i, freeze, options = task
    row = {"family": family, "i": i}
    try:
        seed = families.seed(family, i, freeze)
        part, table = families.part(family, i, freeze), families.device(family, i, freeze)
        began = time.time()
        with board.Board(table.bus, seed % 100000 + 1) as on:
            on.plug(table)
            result, done, seen = rounds(on, part, table, seed, **options)
            report = judge.judge(on, table, result)
        for each in done:
            if "conversations" in each:
                each["conversations"] = [len(word) for word in each["conversations"]]
        row.update(rounds=done, verdict=report["verdict"], true_states=report["true_states"],
                   states=report.get("learned_states"), outcome=done[-1].get("outcome", done[-1]["code"]),
                   wall_s=time.time() - began)
    except Exception:
        row.update(rounds=[], verdict=judge.ERROR, outcome="harness", reason=traceback.format_exc())
    return row


def evaluate(tasks, out=None, workers=None, say=print):
    board.library()
    rows = []
    with Pool(workers or board.jobs()) as pool:
        for row in pool.imap_unordered(one, tasks):
            rows.append(row)
            if out:
                with open(str(out), "a") as log:
                    log.write(json.dumps(row, sort_keys=True) + "\n")
            say("%3d/%d  %-14s #%-2d %-18s %s" % (len(rows), len(tasks), row["family"], row["i"], row["verdict"],
                                                 story(row)))
    return rows


def story(row):
    """What happened to one device, in a line."""
    said = []
    for each in row["rounds"]:
        if "outcome" not in each:
            said.append(each["code"])
        elif each["flagged"]:
            said.append("%s at %d" % (each["outcome"], each["flagged"]))
        else:
            said.append("%s for %d" % (each["outcome"], each["transactions"]))
        said += each.get("faults", [])
    return ", ".join(said) or row["outcome"]


def totals(rows):
    """What the shadow promises, counted over every round of every device."""
    each = [one for row in rows for one in row["rounds"] if "outcome" in one]
    return {
        "transactions beside a device": sum(one["transactions"] for one in each),
        "answers on the bus that were not the device's": sum(one["wrong_answers"] for one in each),
        "pins other than P5 driven, or two drivers at odds": sum(len(one["faults"]) for one in each),
        "copies that gave a wrong answer in use": sum(one["should_flag"] is not None for one in each),
        "of those, flagged in that same transaction": sum(
            one["should_flag"] is not None and one["flagged"] == one["should_flag"] for one in each),
        "flags on a copy that had made no mistake": sum(
            one["flagged"] is not None and (one["should_flag"] is None or one["flagged"] < one["should_flag"])
            for one in each),
        "recordings with a gap, or none of the mistake": sum(one["outcome"] in (LOST, UNTAUGHT) for one in each),
    }


def failures(rows):
    """What must not happen whatever the devices are. An unflagged mistake counts, and so does a lost recording."""
    said = totals(rows)
    bad = [name for name in ("answers on the bus that were not the device's",
                             "pins other than P5 driven, or two drivers at odds",
                             "flags on a copy that had made no mistake",
                             "recordings with a gap, or none of the mistake") if said[name]]
    if said["copies that gave a wrong answer in use"] != said["of those, flagged in that same transaction"]:
        bad.append("a wrong answer in use that was not flagged in its transaction")
    bad += ["%s: %s #%d" % (row["verdict"], row["family"], row["i"]) for row in rows
            if row["verdict"] in judge.FAILURES]
    return bad


def summary(rows):
    head = ("family", "devices", "exact at first", "exact at last", "refused", "still wrong", "no room beside")
    lines = ["%-14s %8s %15s %14s %8s %12s %15s" % head]
    for family in list(families.FAMILIES) + ["all"]:
        chosen = [row for row in rows if family in ("all", row["family"])]
        if not chosen:
            continue
        verdicts = Counter(row["verdict"] for row in chosen)
        lines.append("%-14s %8d %15d %14d %8d %12d %15d" % (
            family, len(chosen), sum(bool(row["rounds"]) and bool(row["rounds"][0].get("model_exact")) and
                                     row["rounds"][0]["code"] in ("ok", "no shadow") for row in chosen),
            verdicts[judge.EXACT], verdicts[judge.REFUSED],
            len(chosen) - verdicts[judge.EXACT] - verdicts[judge.REFUSED],
            sum(row["outcome"] == "no shadow" for row in chosen)))
    lines += ["%-52s %d" % item for item in totals(rows).items()]
    for row in rows:
        if row["verdict"] != judge.EXACT:
            lines.append("%s: %s #%d: %s%s" % (row["verdict"], row["family"], row["i"], story(row),
                                               ". " + row["reason"] if row.get("reason") else ""))
    return lines


def spoken(bus, said):
    """One transaction for a person: [(what the controller did, the device's answer, the copy's)]."""
    lines = []
    for s, out, copy in said:
        if bus == "spi":
            if s < 256:
                lines.append(("sent %02X" % s, "%02X" % out, "-" if copy is None else "%02X" % copy))
            continue
        if s == judge.STOP:
            continue
        if s in (judge.READ_ACK, judge.READ_NACK):
            lines.append(("read", "%02X" % out, "-" if copy is None else "%02X" % copy))
            continue
        word = {0: "ACK", 1: "no ACK", None: "-"}
        name = "START, address %02X, %s" % ((s - judge.START) >> 1, "read" if s & 1 else "write")
        lines.append((name if s >= judge.START else "sent %02X" % s, word[out], word[copy]))
    return lines
