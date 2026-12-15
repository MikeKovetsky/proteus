// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
//
// Loop the oldest channel 1 nibble back to channel 0 with high nibble A.
// This fixture starts its write precisely after the 1024 warm-up clocks.
#include <cstdint>

struct Host {
    unsigned t = 0;
    uint8_t step(uint8_t uo) {
        const unsigned i = t++;
        if (i < 1024 || !(uo & 0x20)) return 0;
        if (i < 1029) return (i == 1024 ? 0 : 0x40) | (uo & 15);
        return i == 1029 ? 0x4a : 0x0a;
    }
};
