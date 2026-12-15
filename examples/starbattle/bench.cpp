// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// Only top-level ports are visible here. After loading, the host link is idle.
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>

#include "Vtt_um_mikekovetsky_proteus.h"

namespace {
using std::runtime_error;
using std::string;

class Bench {
    Vtt_um_mikekovetsky_proteus chip;
    uint8_t shift = 0, parallel = 0;
    unsigned tick = 0, last_shift = 0;
    unsigned min_margin = ~0u;

    void resolve(uint8_t pins) {
        chip.uio_in = (chip.uio_oe & chip.uio_out) | (~chip.uio_oe & pins);
    }

    void step(uint8_t host, uint8_t pins) {
        chip.ui_in = host;
        resolve(pins);
        chip.clk = 1;
        chip.eval();
        resolve(pins);
        chip.clk = 0;
        chip.eval();
        ++tick;
    }

    void run(unsigned clocks, uint8_t pins) {
        for (unsigned i = 0; i < clocks; ++i) {
            const auto old = chip.uio_out;
            step(0x20, pins);
            if ((chip.uo_out & 0xc0) != 0x40 || chip.uio_oe != 0xf0)
                throw runtime_error("stopped, overflowed or incorrect output enables");
            // Serial-in, parallel-out adapter. No board counters or message decoding.
            if (!(pins & 8)) shift = 0;
            else if (!(old & 32) && (chip.uio_out & 32)) {
                if ((old ^ chip.uio_out) & 16) throw runtime_error("unstable serial data");
                shift = (shift << 1) | ((chip.uio_out >> 4) & 1);
                last_shift = tick;
            }
        }
    }

public:
    explicit Bench(const string& image) {
        chip.ena = 1;
        chip.clk = 0;
        chip.rst_n = 0;
        chip.ui_in = 0x20;
        chip.uio_in = 0;
        chip.eval();
        for (int i = 0; i < 8; ++i) step(0x20, 0);
        chip.rst_n = 1;
        for (int i = 0; i < 8; ++i) step(0x20, 0);
        uint8_t wr = 0;
        for (uint8_t b : image) {
            if (!(chip.uo_out & 16)) throw runtime_error("loader not ready");
            for (int n : {0, 4}) {
                uint8_t ui = 0x20 | ((b >> n) & 15);
                step(ui | wr, 0);
                wr ^= 64;
                for (int i = 0; i < 4; ++i) step(ui | wr, 0);
            }
        }
        if (wr) throw runtime_error("partial byte");
        for (int i = 0; i < 1024; ++i) step(0x20, 0);
        run(32, 0);
    }

    ~Bench() { chip.final(); }

    void frame(const string& bits, unsigned period, unsigned phase) {
        if (bits.size() != 121 || bits.find_first_not_of("01") != string::npos)
            throw runtime_error("expected one 121-bit board per line");
        run(phase, 0);
        for (int cycle = 0; cycle < 156; ++cycle) {
            // Drive on the falling edge. Sample all outputs on the next rise.
            uint8_t pins = cycle < 3 ? 0 : 8;
            if (cycle >= 4 && cycle < 125) pins |= 4 | (bits[cycle-4] - '0');
            run(period / 2, pins);
            parallel = shift;
            if (last_shift) min_margin = std::min(min_margin, tick - last_shift);
            // O[7] grounded. Adapter Q7 is success, Q6:0 are O[6:0].
            std::cout << ((parallel & 128) ? 256 : 0) + (parallel & 127) << ' ';
            run(period - period / 2, pins | 2);
        }
        std::cout << '\n';
    }
    unsigned margin() const { return min_margin; }
};
}

int main(int argc, char** argv) {
    try {
        if (argc != 3) throw runtime_error("usage: bench IMAGE CORE_CLOCKS_PER_PUZZLE_CLOCK");
        std::ifstream file(argv[1], std::ios::binary);
        if (!file) throw runtime_error("missing program");
        string image{std::istreambuf_iterator<char>(file), {}};
        const int period = std::stoi(argv[2]);
        if (period < 2 || period > 10000) throw runtime_error("invalid period");
        Bench bench(image);
        string bits;
        unsigned index = 0;
        while (std::getline(std::cin, bits)) {
            bench.frame(bits, period, index++ % 4);
        }
        if (!index) throw runtime_error("empty test set");
        std::cerr << "frames=" << index << " minimum_shift_margin_ticks=" << bench.margin() << '\n';
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
