// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
//
// c++ -std=c++17 -O3 examples/spanrail/rtl/test_schedule.cpp -o /tmp/schedule && /tmp/schedule
// /tmp/schedule --extended   # Sweep the gap between heartbeat and step too.
// Sweep the companion scheduler at its actual nibble interface. This unit
// synthesizes the two event streams. The Verilator tests cover their producers.

#include "../host.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <stdexcept>
#include <string_view>

namespace {
void check(bool pass, const char *why) {
    if (!pass) throw std::runtime_error(why);
}

struct Byte {
    int tick;
    uint8_t data;
};

struct Pipe {
    std::array<Byte, 8> items{};
    unsigned head = 0, count = 0;
    void push(int t, uint8_t x) {
        check(count < items.size(), "event backlog");
        items[(head + count++) % items.size()] = {t, x};
    }
    bool has(int t) const { return count && items[head % items.size()].tick <= t; }
    uint8_t nibble(bool high) const {
        return (items[head % items.size()].data >> (high ? 4 : 0)) & 15;
    }
    Byte pop() {
        check(count != 0, "unexpected byte");
        --count;
        return items[head++ % items.size()];
    }
};

struct Case {
    int release, commit, offset, period, spacing;
    bool preset;

    void print(FILE *out) const {
        std::fprintf(out, "R=%d C16=%d P-C16=%d P period=%d C16-C15=%d preset=%d\n",
                     release, commit, offset, period, spacing, preset);
    }
};

struct Stats {
    int setup = 0, strobe = 0;
    Case worst{};
    void observe(int a, int b, const Case& test) {
        if (a > setup || b > strobe) {
            setup = std::max(a, setup);
            strobe = std::max(b, strobe);
            worst = test;
        }
    }
    void print(const char *label) const {
        std::printf("%s max setup +%d, final strobe +%d at ", label, setup, strobe);
        worst.print(stdout);
    }
};

Stats gate, high, low;

struct Link {
    Host host{};
    int tick = 0, heartbeat = -1, init = 0;
    uint8_t pins = 1, prev = 0x20, prev2 = 0x20;
    int readAt = -1, readPort = -1, writePort = -1, writeSetup = -1;
    int lastSelect = -4, lastWrite = -4;
    uint8_t lo = 0;
    bool readHigh = false;
    Pipe trace, serial, expected;
    int commit = -1, replyBytes = 0;
    uint16_t reply = 0;
    Case test{};

    void write(int port, uint8_t value) {
        if (port == 3) {
            constexpr uint8_t commands[] = {3, 0x11, 1};
            check(init < 3 && commands[init] == value, "wrong trace initialization");
            if (++init == 3) heartbeat = tick;
            return;
        }
        bool gates = port == 1;
        bool first = !gates && replyBytes == 2;
        int origin = commit;
        if (gates) {
            Byte event = expected.pop();
            check(event.data == value, "wrong gate mask");
            origin = event.tick;
        } else {
            check(port == 0 && replyBytes > 0, "unexpected serial write");
            check(value == uint8_t(first ? reply >> 8 : reply), "wrong reply");
            --replyBytes;
        }
        int a = writeSetup - origin, b = tick - origin;
        int deadline = gates ? 69 : first ? 81 : 133;
        check(a >= 0 && a <= deadline && b <= deadline + 6, "missed output deadline");
        if (test.commit) (gates ? gate : first ? high : low).observe(a, b, test);
    }

    // ui[t-2] selects the port visible before rising edge t. A read strobe
    // on ui[t-3] changes the visible nibble or pops the byte at that point.
    void cycle() {
        if (tick == readAt) {
            if (readHigh) (readPort == 3 ? trace : serial).pop();
            readHigh = !readHigh;
        }
        if (heartbeat >= 0 && tick == heartbeat + 255) event(pins);
        int port = (prev2 >> 4) & 3;
        // Channel 0 gets at most one two-byte response per transaction,
        // and gate writes are always drained before the next encoder rise.
        uint8_t uo = port == 2 ? 0x40 : 0x50;
        Pipe& source = port == 3 ? trace : serial;
        if ((port == 3 || port == 0) && source.has(tick))
            uo |= 0x20 | source.nibble(readHigh);
        uint8_t ui = host.step(uo);
        int selected = (ui >> 4) & 3;
        int changed = prev ^ ui;
        if (changed & 0x30) lastSelect = tick;
        check(tick >= lastWrite + 4 || !(changed & 0x7f), "write hold violation");
        if (changed & 128) {
            check((uo & 32) && selected == port && tick >= lastSelect + 4 && tick > readAt &&
                  (!readHigh || readPort == selected), "invalid nibble read");
            readAt = tick + 3;
            readPort = selected;
        }
        if (changed & 64) {
            check(!(changed & 63) && port == selected && (uo & 16) &&
                  tick >= lastSelect + 5, "invalid write setup");
            lastWrite = tick;
            if (writePort < 0) {
                writePort = selected;
                lo = ui & 15;
                writeSetup = tick - 1;
            } else {
                check(selected == writePort && tick == writeSetup + 6, "split write");
                write(selected, lo | (ui << 4));
                writePort = -1;
            }
        }
        prev2 = prev;
        prev = ui;
        ++tick;
    }

    void until(int t) {
        check(tick <= t, "backwards time");
        while (tick < t) cycle();
    }

    void event(uint8_t value) {
        check(heartbeat >= 0 && tick > heartbeat && tick <= heartbeat + 255, "invalid trace delta");
        // Both bytes of the trace FIFO entry become readable together.
        trace.push(tick + 3, value);
        trace.push(tick + 3, tick - heartbeat);
        pins = value;
        heartbeat = tick;
    }

    void command(int c, uint16_t request, uint16_t expectedReply, int spacing = 144) {
        check(!replyBytes, "previous reply outstanding");
        // FIRST, REST and GOOD in spanrail.fsm. Every bit before the last
        // takes 144 clocks. The second push is one turn after the tag.
        int rest = c - spacing;
        int first = rest - 7 * 144;
        serial.push(first + 8, 8);
        serial.push(first + 9, request >> 8);
        serial.push(rest + 8, 15);
        serial.push(rest + 9, request >> 1);
        serial.push(c + 8, 16);
        serial.push(c + 9, c + 7);
        commit = c;
        reply = expectedReply;
        replyBytes = 2;
    }
};

unsigned schedules = 0;

void run(Link trial, const Case& test) {
    trial.test = test;
    int c = test.commit, p = c + test.offset, period = test.period;
    const int last = p + 2 * period;
    try {
        if (test.preset) {
            // A rise on the commit tick must be visible in STATUS.
            trial.reply = p > c ? 0x1805 : p + period > c ? 0x1870 :
                          last > c ? 0x18a0 : 0x1800;
            trial.expected.push(p, 0x80);
            trial.expected.push(p + period, 0x40);
            trial.expected.push(last, 0);
        } else {
            // With no previous commands, only a rise strictly AFTER
            // the APPEND commit can feed the two waiting spans.
            bool on = false;
            for (int k = p; k <= last; k += period) {
                if (k <= c) continue;
                trial.expected.push(k, on ? 0 : 0xc0);
                if (on) break;
                on = true;
            }
        }
        for (int k = p; k <= last; k += period) {
            trial.until(k);
            trial.event(16);
            trial.until(k + 72);
            trial.event(0);
        }
        trial.until(std::max(c + 288, last + 216));
        check(!trial.replyBytes && !trial.expected.count && !trial.serial.count &&
              trial.writePort < 0, "missing output or unread packet");
        ++schedules;
    } catch (...) {
        std::fprintf(stderr, "host tick %d, ", trial.tick);
        test.print(stderr);
        throw;
    }
}

void sweep(bool preset, int from, int to, int phases, int release = 1168,
           int period = 144, int spacing = 144) {
    Link base;
    base.until(release);   // 1024 warmup clocks, then at least 144 in reset
    base.event(0);
    if (preset) {
        // Queue a one-step span in A and the same span after a one-step gap
        // in B. Three consecutive rises must produce A, B, neither.
        base.command(4096, 0x2800, 0x1801);
        base.until(6144);
        base.command(8192, 0x3040, 0x1805);
    }
    for (int phase = 0; phase < phases; ++phase) {
        int c = 12288 + phase;
        // Clone only the common history preceding all varying inputs.
        base.until(c + std::min(from, -7 * 144 - spacing));
        Link prefix = base;
        prefix.command(c, preset ? 0 : 0x3800, 0x1805, spacing);
        prefix.until(c + from);
        for (int d = from; d <= to; ++d)
            run(prefix, {release, c, d, period, spacing, preset});
    }
}
}  // namespace

int main(int argc, char **argv) {
    try {
        bool extended = argc == 2 && std::string_view(argv[1]) == "--extended";
        check(argc == 1 || extended, "usage: schedule [--extended]");
        for (bool preset : {true, false}) {
            // Two heartbeat intervals cover C15, C16 and every wrapped Nlo.
            sweep(preset, -384, 96, 510);
            // Walk all eight idle poll phases, shifting C15 independently.
            for (int i = 0; i < 8; ++i) {
                sweep(preset, -32, 48, 255, 1168 + i, 144, 145 + i);
                // A 256-clock low pulse puts a heartbeat exactly one clock
                // before the second and third rises, including at commit.
                sweep(preset, -384, -272, 16, 1168 + i, 328, 144 + i);
                if (extended) {
                    for (int gap = 0; gap <= 48; ++gap) {
                        int period = 72 + 255 + gap;
                        sweep(preset, -period - 64, -period + 96, 16,
                              1168 + i, period, 144 + ((i + gap) & 7));
                    }
                }
            }
        }
        // Force gate traffic to coincide with the first serial packet too.
        sweep(true, -1152 - 48, -1152 + 48, 255);
        gate.print("gate");
        high.print("reply high");
        low.print("reply low");
        std::printf("%u schedules passed\n", schedules);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "Scheduler failure: %s\n", e.what());
        return 1;
    }
}
