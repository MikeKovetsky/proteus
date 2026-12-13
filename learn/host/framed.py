# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Fast, opt-in SPI learning for a one-byte command followed by a read window.

A command may change the persistent mode. Extra MOSI bytes only clock out the
response. Discover distinguishing reads at reset and use their answers as mode
identifiers. No opcode, mode count, transition, data value or access sequence
is supplied. Devices with operands or unobservable intermediate modes need the
general learner. This profile does not make its Wp claims.
"""

from .bus import Refused
from .model import Model
from .spi import SELECT, DESELECT

BATCH = 8
MAX_READS = 4
MAX_MODES = 8


def commonest(values):
    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return max(counts, key=lambda value: counts[value])


class Scanner:
    def __init__(self, bus, link, told, stats):
        self.bus, self.link = bus, link
        self.width = told["frame_bytes"]
        self.budget = told["budget"]
        self.idle = None
        self.stats = stats
        stats.update(queries=0, symbols=0, batches=0)

    def batch(self, words):
        data = bytearray()
        count = 0
        for word in words:
            data.extend(self.bus.encode(word))
            count += len(word)
        self.stats["queries"] += len(words)
        self.stats["symbols"] += count + 2 * len(words)
        self.stats["batches"] += 1
        if self.stats["symbols"] > self.budget:
            raise Refused("budget", "the SPI scan ran out of bus symbols")
        raw, err = self.link.exchange(bytes(data), count)
        if err or raw is None or len(raw) != count:
            raise Refused("link", "missing or invalid SPI probe answers")
        replies = []
        pos = 0
        for word in words:
            frames = []
            for s in word:
                value = raw[pos]
                pos += 1
                if s >= 256 and value:
                    raise Refused("link", "bad select or deselect acknowledgement")
                if s == SELECT:
                    frame = bytearray()
                elif s == DESELECT:
                    if self.idle is None:
                        self.idle = frame[0]
                    if frame[0] != self.idle:
                        raise Refused("unsupported", "first MISO byte changed")
                    if len(frame) > 1 and frame[-2] != frame[-1]:
                        raise Refused("unsupported", "response extends beyond the read window")
                    frames.append(bytes(frame[1:-1]))
                else:
                    frame.append(value)
            replies.append(frames)
        return replies

    def scan(self, path, read=None, fill=0):
        # Each question starts with its own physical reset. Read the response
        # and its effect separately for every identifying opcode. Reads need
        # not be side-effect free. A short command clocks no response at all.
        prefix = ()
        for op in path:
            prefix += (SELECT, op, DESELECT)
        padding = () if fill is None else (fill,) * (self.width + 2)
        follow = () if read is None else (SELECT, read) + (0,) * (self.width + 2) + (DESELECT,)
        rows = []
        for start in range(0, 256, BATCH):
            words = [prefix + (SELECT, x) + padding + (DESELECT,) + follow for x in range(start, start + BATCH)]
            for answers in self.batch(words):
                rows.append(answers[len(path):])
        return rows


def discover(bus, link, told, result):
    stats = result["stats"]
    scanner = Scanner(bus, link, told, stats)
    initial = [row[0] for row in scanner.scan(())]
    usual = commonest(initial)
    reads = [x for x in range(256) if initial[x] != usual]
    if not reads:
        raise Refused("nothing", "no distinguishing read at reset, including an empty or constant bus")
    if len(reads) > MAX_READS:
        raise Refused("unsupported", "more than four exceptional read opcodes at reset")
    signatures = [tuple(initial[x] for x in reads)]
    paths = [()]
    modes = []
    while len(modes) < len(paths):
        q = len(modes)
        path = paths[q]
        replies = initial if q == 0 else None
        after = []
        for read in reads:
            long = scanner.scan(path, read)
            if replies is None:
                replies = [row[0] for row in long]
            if [row[0] for row in long] != replies:
                raise Refused("nondeterministic", "a command changed its response after reset and replay")
            if scanner.scan(path, read, 0xA5) != long:
                raise Refused("unsupported", "response or effect changed with dummy bytes or repeated probing")
            check = scanner.scan(path, read, None)
            if any(check[x][1] != long[x][1] for x in range(256)):
                raise Refused("unsupported", "short and long transactions have different effects")
            after.append([row[1] for row in long])
        if tuple(replies[x] for x in reads) != signatures[q]:
            raise Refused("nondeterministic", "a mode could not be reached again")
        row = []
        for x in range(256):
            sig = tuple(column[x] for column in after)
            if sig not in signatures:
                if len(paths) >= MAX_MODES:
                    raise Refused("states", "more than eight distinguishable SPI modes")
                paths.append(path + (x,))
                signatures.append(sig)
            row.append((signatures.index(sig), replies[x]))
        modes.append(row)

    model = machine(bus, scanner.idle, modes, told)
    stats.update(states=model.n, modes=len(paths), paths=paths, reads=reads, alphabet=len(model.alphabet))
    result["needs"].append("One opcode per CS, constant first MISO byte, at most %d response bytes then constant "
                           "padding. Empty selections do nothing. Extra clocks and MOSI data do not affect the "
                           "next mode. At most eight modes, distinguished by one to four exceptional read opcodes "
                           "visible at reset." % scanner.width)
    result["guarantee"] = [
        "Every opcode was tested from every discovered mode with short and padded transactions. Under the read "
        "window contract the table is complete if reset is repeatable and the discovered reads distinguish every "
        "reachable mode."]
    result["warnings"] = [
        "Two hidden modes with identical identifying replies can be merged. Operands, delayed effects, timing, "
        "partial bytes and behavior beyond the read window are outside this profile."]
    return model


def machine(bus, idle, modes, told):
    """Expand the transaction graph into the same byte model as the general learner.
    Share identical response tails only if deselect also goes to the same mode.
    """
    columns = [tuple(row[x] for row in modes) for x in range(256)]
    usual = commonest(columns)
    default = columns.index(usual)
    data = [default] + [x for x in range(256) if columns[x] != usual]
    alphabet = [SELECT, DESELECT] + data
    if len(alphabet) > told["limit_alphabet"]:
        raise Refused("alphabet", "too many distinct command exceptions")
    n = len(modes)
    rows = [{SELECT: (q + n, 0)} for q in range(n)] + [{DESELECT: (q, 0)} for q in range(n)]
    tails = {}

    def tail(q, reply):
        while len(reply) > 1 and reply[-1] == reply[-2]:
            reply = reply[:-1]
        key = q, reply
        if key not in tails:
            here = tails[key] = len(rows)
            rows.append({DESELECT: (q, 0)})
            to = here if len(reply) == 1 else tail(q, reply[1:])
            for x in data:
                rows[here][x] = (to, reply[0])
        return tails[key]

    for q in range(n):
        for x in data:
            rows[q + n][x] = (tail(*modes[q][x]), idle)
    if len(rows) > told["limit_states"]:
        raise Refused("states", "too many SPI response states")
    access, answers = [None] * len(rows), [None] * len(rows)
    access[0] = answers[0] = ()
    todo = [0]
    for q in todo:
        for s in rows[q]:
            to, out = rows[q][s]
            if access[to] is None:
                access[to] = access[q] + (s,)
                answers[to] = answers[q] + (out,)
                todo.append(to)
    return Model(bus, [0] * n + [1] * (len(rows) - n), rows, alphabet, [default], access, answers)
