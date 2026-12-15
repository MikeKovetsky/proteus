# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Map a recovered constraint set to the four-machine streaming backend."""

from collections import defaultdict
from ..stream import Schedule


def uniform(fields, keys):
    values = {fields[k] for k in keys}
    if len(values) != 1:
        raise ValueError("nonuniform populations in one counter bank")
    return values.pop()


def group_counts(model):
    """Find a block partition, a strided partition and one arbitrary partition."""
    n = model["width"]
    fields = {tuple(indices): weight for indices, weight in model["counts"]}
    if len(fields) != len(model["counts"]):
        raise ValueError("repeated counter")
    for size in range(2, n):
        if n % size:
            continue
        runs = {tuple(range(i, i + size)) for i in range(0, n, size)}
        lanes = {tuple(range(i, n, size)) for i in range(size)}
        if not (runs | lanes) <= fields.keys():
            continue
        run_count = uniform(fields, runs)
        every = tuple(range(n))
        if every in fields and fields[every] != run_count * len(runs):
            raise ValueError("global count is not implied by block counts")
        rest = fields.keys() - runs - lanes - {every}
        if sorted(i for group in rest for i in group) != list(every):
            raise ValueError("extra counter sets do not form a partition")
        groups = [None] * n
        for k, indices in enumerate(sorted(rest)):
            for i in indices:
                groups[i] = k
        return size, run_count, uniform(fields, lanes), uniform(fields, rest), groups
    raise ValueError("no complete block and lane partition")


def spacing(model, size):
    """Fit every excluded pair, rejecting a wrap pattern the backend cannot express."""
    limits = {
        "any": lambda x: True,
        "skip_first": lambda x: x != 0,
        "skip_last": lambda x: x != size-1,
        "first": lambda x: x == 0,
        "last": lambda x: x == size-1,
    }
    ends = defaultdict(set)
    for a, b in model["excluded"]:
        ends[b-a].add(b)
    lags = {}
    for lag, hits in sorted(ends.items()):
        for name, ok in limits.items():
            if {i for i in range(lag, model["width"]) if ok(i % size)} == hits:
                lags[lag] = name
                break
        else:
            raise ValueError(f"unsupported boundary pattern for delay {lag}")
    return lags


def schedule(model):
    counts = group_counts(model)
    return Schedule(*counts, spacing(model, counts[0]), model["responses"])
