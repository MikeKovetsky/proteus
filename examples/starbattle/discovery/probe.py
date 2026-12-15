# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""A bounded pin-only experiment. Query selection sees just the frame length."""

import random
from collections import Counter


def inputs(width):
    rng = random.Random(0x5EED)
    bits = (1 << width) - 1
    queries = [0, bits]
    for i in range(width):
        queries.extend([1 << i, bits ^ (1 << i)])
    queries.extend(rng.getrandbits(width) for _ in range(1024))
    for weight in range(2, width - 1):
        for _ in range(8):
            queries.append(sum(1 << i for i in rng.sample(range(width), weight)))
    return list(dict.fromkeys(f"{q:0{width}b}" for q in queries))


def summarize(lines, size):
    """The three reference instances share input pins. Read one response only."""
    counts = Counter()
    successes = 0
    for line in lines:
        samples = tuple(int(word[:9], 2) for word in line.split())
        if len(samples) != size:
            raise ValueError("reference did not complete the frame")
        counts[samples] += 1
        successes += any(x & 256 for x in samples)
    return dict(queries=sum(counts.values()), successes=successes,
                replies=[dict(count=n, message=bytes(x & 255 for x in s).strip(b"\0").decode("latin1"))
                         for s, n in counts.most_common()])
