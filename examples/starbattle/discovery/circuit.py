# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Unroll a fixed serial frame from a Yosys gate graph. No protocol semantics."""

import subprocess


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Graph:
    """Hash-consed AND/inverter graph. Negative literals negate, 1 means true."""

    def __init__(self, inputs):
        self.inputs = list(range(2, inputs + 2))
        self.ops = [None, None] + [None] * inputs
        self.support = [0, 0] + [1 << i for i in range(inputs)]
        self.cache = {}
        self.outputs = []

    def both(self, x, y):
        if x == y or y == 1:
            return x
        if x == 1:
            return y
        if x == -1 or y == -1 or x == -y:
            return -1
        key = (x, y) if x < y else (y, x)
        if key not in self.cache:
            self.cache[key] = len(self.ops)
            self.ops.append(key)
            self.support.append(self.support[abs(x)] | self.support[abs(y)])
        return self.cache[key]

    def conjunction(self, terms):
        result = 1
        for term in terms:
            result = self.both(result, term)
        return result

    def factors(self, root):
        """Split a required conjunction into smaller equivalent requirements.

        For example, if both A and !(A & B) are required, require !B.
        A can itself be a conjunction already present as smaller factors.
        """
        def leaves(x):
            if x < 0 or self.ops[x] is None:
                return {x}
            a, b = self.ops[x]
            return leaves(a) | leaves(b)

        required = leaves(root)
        while True:
            for n in sorted(required):
                if n >= 0 or not self.ops[-n]:
                    continue
                a, b = self.ops[-n]
                if leaves(-a) <= required or leaves(-b) <= required:
                    required.remove(n)
                    break
                if leaves(a) <= required or leaves(b) <= required:
                    other = b if leaves(a) <= required else a
                    required.remove(n)
                    required.update(leaves(-other))
                    break
            else:
                return sorted(required)

    def outputs_for(self, bits):
        values = [False, True, *bits]

        def at(n):
            return values[abs(n)] == (n > 0)

        for a, b in self.ops[len(values):]:
            values.append(at(a) and at(b))
        return [sum(int(at(n)) << i for i, n in enumerate(row)) for row in self.outputs]

    def witness(self, required, clauses=()):
        """A satisfying primary input, or None only on explicit UNSAT."""
        clauses = [*clauses, *((r,) for r in required)]
        used = {abs(x) for clause in clauses for x in clause}
        clauses.append((1,))
        for z in range(len(self.ops) - 1, len(self.inputs) + 1, -1):
            if z in used:
                a, b = self.ops[z]
                used.update((abs(a), abs(b)))
                clauses.extend([(-z, a), (-z, b), (z, -a, -b)])
        dimacs = f"p cnf {len(self.ops)-1} {len(clauses)}\n"
        dimacs += "".join(" ".join(map(str, clause)) + " 0\n" for clause in clauses)
        result = subprocess.run(["z3", "-dimacs", "-in"], text=True, input=dimacs,
                                capture_output=True, check=True, timeout=90)
        tokens = result.stdout.split()
        if tokens[:2] == ["s", "UNSATISFIABLE"]:
            return None
        require(tokens[:2] == ["s", "SATISFIABLE"], "solver returned no decision")
        assignment = {int(x) for x in tokens[2:] if x != "v"}
        require(all(any(n in assignment for n in c) for c in clauses), "bad solver witness")
        return [i in assignment for i in self.inputs]

    def differs(self, reply):
        """One clause demanding a difference anywhere in the complete reply."""
        require(len(reply) == len(self.outputs), "wrong frame length")
        return sorted({-n if word >> i & 1 else n for row, word in zip(self.outputs, reply)
                       for i, n in enumerate(row)})


def unroll(module, width, tail, floating):
    """Known harness: reset for three clocks, one idle, a request, then readout."""
    pins = {k: d["bits"][0] for k, d in module["ports"].items()}
    registers, gates = {}, {}
    for cell in module["cells"].values():
        kind = cell["type"]
        if kind == "$scopeinfo" or "output" not in cell["port_directions"].values():
            continue
        require(all(len(b) == 1 for b in cell["connections"].values()), "expected scalar gates")
        wires = {k: b[0] for k, b in cell["connections"].items()}
        if kind in ("$_DFF_P_", "$_DFF_PN0_", "$_DFF_PN1_", "$_DFFE_PN0P_"):
            require(wires["C"] == pins["clk"] and wires.get("R", pins["rst_n"]) == pins["rst_n"],
                    "unexpected clock or reset")
            registers[wires["Q"]] = (kind, wires)
        else:
            require(kind in ("$_NOT_", "$_AND_"), f"unsupported gate {kind}")
            gates[wires["Y"]] = (wires["A"], wires.get("B"))

    # Initially unconstrained flops get their own symbolic inputs. Refuse a
    # circuit if any external observation could depend on power-up values.
    free = [q for q, (_, w) in registers.items() if "R" not in w]
    graph = Graph(width + len(free))
    both = graph.both
    state = {q: 1 if k == "$_DFF_PN1_" else -1 for q, (k, _) in registers.items()}
    state.update(zip(free, graph.inputs[width:]))
    dangling = set()
    for tick in range(-4, width + tail):
        active = 0 <= tick < width
        values = {**state, "0": -1, "1": 1, pins["VGND"]: -1, pins["VPWR"]: 1,
                  pins["clk"]: 1, pins["rst_n"]: -1 if tick < -1 else 1,
                  pins["enable"]: 1 if active else -1,
                  pins["I"]: graph.inputs[tick] if active else -1}

        def read(wire):
            if wire not in values:
                if wire not in gates:
                    require(isinstance(wire, int), "unexpected X or Z cell input")
                    dangling.add(wire)
                    return 1 if floating else -1
                a, b = gates[wire]
                values[wire] = -read(a) if b is None else both(read(a), read(b))
            return values[wire]

        next_state = {}
        for q, (kind, w) in registers.items():
            if tick < -1 and "R" in w:
                value = 1 if kind == "$_DFF_PN1_" else -1
            else:
                value = read(w["D"])
                if "E" in w:
                    enable = read(w["E"])
                    value = -both(-both(enable, value), -both(-enable, state[q]))
            next_state[q] = value
        state = next_state
        # Re-evaluate the output cone with all flops updated together.
        values = {w: x for w, x in values.items() if w not in gates}
        values.update(state)
        row = tuple(read(w) for w in [*module["ports"]["O"]["bits"], pins["success"]])
        require(all(graph.support[abs(n)] >> width == 0 for n in row), "uninitialized output")
        graph.outputs.append(row)
    require(len(dangling) <= 1, "more than one undriven wire")
    return graph
