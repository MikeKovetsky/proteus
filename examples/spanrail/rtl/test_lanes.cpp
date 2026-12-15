// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
//
// c++ -std=c++17 -O2 examples/spanrail/rtl/test_lanes.cpp -o /tmp/test_lanes && /tmp/test_lanes

#include "../lanes.hpp"
#include <array>
#include <cassert>
#include <cstdio>

#ifdef NDEBUG
#error "These tests require assertions"
#endif

// The 15 payload bits and the separate on-chip parity verdict cover all
// 65,536 input words. Enumerate legal encodings by their bases and strides.
static void decode() {
    std::array<uint16_t, 32768> expected;
    expected.fill(0x5c00);  // FIELD on a fresh instance.
    expected[0] = 0x1800;
    for (unsigned x = 0; x < 1024; ++x) {
        expected[0x1400 + x] = 0x1801;
        expected[0x1800 + x] = 0x1804;
        expected[0x1c00 + x] = 0x1805;
    }
    for (unsigned x = 0; x < 4; ++x) expected[0x2000 + x] = x << 11;
    for (unsigned t : {0x400, 0x800, 0xc00}) expected[0x3000 + t] = 0x1800;
    for (unsigned t : {0x400, 0x800}) {
        for (unsigned x = 0; x < 3; ++x) expected[0x4000 + t + x] = 0x9c00;
        expected[0x5000 + t] = 0x9c00;  // MISS with no current span.
        expected[0x6000 + t] = expected[0x6001 + t] = 0x1800;
    }
    for (unsigned x = 0; x < 128; ++x) expected[0x7000 + x] = 0x1800;
    for (unsigned bits = 0; bits < expected.size(); ++bits) {
        assert(Lanes{}.execute(bits << 1, false) == expected[bits]);
        assert(Lanes{}.execute(bits << 1, true) == 0x3c00);
    }
}

// Check every span against an absolute step interval, including maximum
// width and zero gap. Disabling feed must not disturb the current span.
static void intervals() {
    for (unsigned gap = 0; gap <= 31; ++gap) {
        for (unsigned width = 1; width <= 32; ++width) {
            Lanes device;
            unsigned span = 32 * gap + width - 1;
            assert(device.execute(0x3800 + 2 * span, false) == 0x1805);
            for (unsigned k = 0; k < gap + width; ++k) {
                device.travel();
                if (k == 0) device.execute(0x4000, false);  // FEED neither.
                assert(device.gates() == (k < gap ? 0 : 3));
                unsigned phase = k < gap ? span - 32 * k : gap + width - k - 1;
                assert(device.execute(0xa800, false) == phase);
                assert(device.execute(0xb000, false) == phase);
            }
            device.travel();
            assert(device.gates() == 0);
            assert(device.execute(0xc800, false) == 1);
            assert(device.execute(0xd000, false) == 1);
        }
    }
}

static void queues_and_errors() {
    Lanes device;
    assert(device.execute(0x4002, false) == 0x0800);  // Feed only A.
    for (unsigned x : {0, 9, 17}) device.execute(0x3800 + 2 * x, false);
    assert(device.execute(0, false) == 0x0b0f);
    device.travel();
    assert(device.execute(0, false) == 0x0a5e);
    // B is full. Reject a two-lane append with no change to either queue.
    assert(device.execute(0x383e, false) == 0x6e5e);
    assert(device.execute(0x8800, false) == 0x0c09);
    assert(device.execute(0x8802, false) == 0x0c11);
    assert(device.execute(0x8804, false) == 0x8e5e);  // valid index, absent
    assert(device.execute(0x8806, false) == 0x4e5e);  // invalid index
    assert(device.execute(0x9004, false) == 0x0c11);
    assert(device.execute(0xe0fe, false) == 0x080e);
    device.travel();  // A completes then loads width 10 with no intervening low.
    assert(device.gates() == 1);
    assert(device.execute(0x7800, false) == 0x0850);  // FLUSH keeps current.
    assert(device.execute(0xa800, false) == 0x0809);
    device.flag(0x10);
    assert(device.execute(0x4000, true) == 0x2c50);  // parity wins
    assert(device.execute(0xe002, false) == 0x0c11);
    assert(device.execute(0xe020, false) == 0x0810);
    device.flag(0x60);
    device = Lanes{};
    assert(device.execute(0xe000, false) == 0x1800);
    assert(device.execute(0, false) == 0x1800);
    assert(device.gates() == 0);
}

static void counter_wrap() {
    Lanes device;
    for (unsigned n = 0; n <= 1025; ++n) {
        device.execute(0x3800, false);
        device.travel();
        assert(device.gates() == 3);
        assert(device.execute(0xc800, false) == 0x1800 + n % 1024);
    }
    assert(device.execute(0xc802, false) == 0x1801);
    assert(device.execute(0xc800, false) == 0x1800);
    assert(device.execute(0xd000, false) == 0x1801);
}

int main() {
    decode();
    intervals();
    queues_and_errors();
    counter_wrap();
    std::puts("Lanes: 4/4 groups passed, including 65536 request cases and 1024 span intervals.");
}
