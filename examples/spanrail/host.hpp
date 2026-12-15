// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
//
// Synchronous companion for SpanRail. This boundary has no access to the
// stimulus, response, core registers, or protocol pads. Its only input is
// the eight host output pins just before the next rising clock.
#ifndef SPANRAIL_HOST_HPP
#define SPANRAIL_HOST_HPP

#include <algorithm>
#include <cstdint>
#include <stdexcept>
#include "lanes.hpp"

class Host {
    static constexpr int SERIAL = 0, GATES = 1, TRACE = 3;
    static constexpr uint8_t HAS = 32, ROOM = 16, RD = 128, WR = 64;
    static constexpr uint8_t RESET = 1, STEP = 16;

    Lanes lanes;
    int tick = -1, clockBase = 0;
    uint8_t last = RESET;
    uint16_t request = 0, reply = 0;
    bool parityError = false, resetEvent = false;
    int travelAt = -1, commitAt = -1;
    int traceThrough = -1, serialThrough = -1;
    int gateWrite = -1, highWrite = -1;
    int lowWrite = -1;

    // At most one pending event per source. The two readers can see
    // simultaneous edges in either order. Only retire an event once the
    // other stream has accounted for every potential predecessor.
    void retire() {
        if (travelAt >= 0 && travelAt <= serialThrough &&
            (commitAt < 0 || travelAt <= commitAt)) {
            const auto before = lanes.gates();
            if (resetEvent) lanes = Lanes{};
            else lanes.travel();
            if (before != lanes.gates()) {
                if (gateWrite >= 0) throw std::runtime_error("gate update overrun");
                gateWrite = travelAt;
            }
            travelAt = -1;
        }
        // Leave time to drain a heartbeat and the step right behind it
        // before occupying the host port for the first reply byte.
        if (commitAt >= 0 && commitAt + 12 <= traceThrough) {
            if (highWrite >= 0 || lowWrite >= 0) throw std::runtime_error("reply overrun");
            reply = lanes.execute(request, parityError);
            highWrite = commitAt;
            commitAt = -1;
        }
    }

    // Only R and P are exported from the trace sampler. Mask out even
    // the data present incidentally in its snapshots. In particular no
    // host operation reconstructs serial traffic from the pin log.
    void trace(uint8_t pins, uint8_t delta) {
        clockBase += delta;
        if (clockBase > tick - 3 || !delta) throw std::runtime_error("invalid trace clock");
        pins &= RESET | STEP;
        auto rising = pins & ~last;
        // Distinct encoder edges are separated by 72 clocks. A reset
        // edge is isolated by 144. A heartbeat cannot extend this bound.
        traceThrough = clockBase + (pins != last ? 71 : 0);
        last = pins;
        if (!rising) return;
        if (travelAt >= 0) throw std::runtime_error("travel overrun");
        travelAt = clockBase;
        resetEvent = rising & RESET;
    }

    void serial(uint8_t type, uint8_t payload) {
        switch (type) {
        case 8: request = unsigned(payload) << 8; break;
        case 15: request |= (payload & 0x7f) << 1; break;
        case 16: case 17:
            if (commitAt >= 0) throw std::runtime_error("commit overrun");
            // The program steps for the first time on host cycle 1.
            // Stamp at input+2 synchronizers+6 turns, with N=tick-1.
            // The low byte uniquely identifies a tick in the last 256.
            commitAt = tick - uint8_t(tick - (payload - 7));
            if (tick - commitAt >= 96) throw std::runtime_error("stale commit timestamp");
            serialThrough = commitAt + 143;
            parityError = type == 17;
            break;
        case 32: case 33: case 34: lanes.flag(16u << (type - 32)); break;
        default: throw std::runtime_error("unknown wire event");
        }
    }

    // Host PHY. Each read nibble lasts four clocks. Writes set up
    // data for one clock, strobe for four, then do the next nibble.
    // The port number can change after the last read strobe has been
    // sampled. The next read always waits four clocks after a change.
    uint8_t ui = 0x20, tag = 0, data = 0, outgoing = 0;
    int ready = 0, initializing = 0;
    enum Phase { Poll, ReadHigh, ReadPayload, ReadLast, StrobeLow, SetHigh, StrobeHigh };
    Phase phase = Poll;

    int port() const { return (ui >> 4) & 3; }

    void select(int dest) {
        ui = (ui & 0xcf) | (dest << 4);
        ready = tick + 4;
    }

    void write(uint8_t value, uint8_t status) {
        if (!(status & ROOM)) throw std::runtime_error("host backpressure");
        outgoing = value;
        ui = (ui & 0xf0) | (value & 15);
        phase = StrobeLow;
        ready = tick + 1;
    }

    void read(uint8_t status, Phase next) {
        if (!(status & HAS)) throw std::runtime_error("short host packet");
        data = next == ReadHigh || next == ReadLast ? status & 15
                                                   : data | ((status & 15) << 4);
        ui ^= RD;
        phase = next;
        ready = tick + 4;
    }

    // Once a packet is complete allow a port switch on the following
    // clock, but no access until the pop is visible.
    int popped = -4;
    void finish() {
        if (port() == TRACE) trace(tag, data);
        else serial(tag, data);
        retire();
        phase = Poll;
        popped = tick;
        ready = tick + 1;
    }

public:
    uint8_t step(uint8_t uo) {
        ++tick;
        if (tick < ready) return ui;
        switch (phase) {
        case StrobeLow:
            ui ^= WR;
            ready = tick + 4;
            phase = SetHigh;
            return ui;
        case SetHigh:
            ui = (ui & 0xf0) | (outgoing >> 4);
            ready = tick + 1;
            phase = StrobeHigh;
            return ui;
        case StrobeHigh:
            ui ^= WR;
            ready = tick + 4;
            if (initializing == 3) {
                // CLEAR and protocol inputs both cross two flops.
                clockBase = tick;
                initializing = 4;
            }
            phase = Poll;
            return ui;
        case ReadHigh:
            read(uo, ReadPayload);
            tag = data;
            if (port() == SERIAL && tag >= 32) finish();
            return ui;
        case ReadPayload:
            read(uo, ReadLast);
            return ui;
        case ReadLast:
            read(uo, Poll);
            finish();
            return ui;
        case Poll:
            break;
        }
        if (initializing < 3) {
            constexpr uint8_t commands[] = {3, RESET | STEP, 1};
            if (port() != TRACE) select(TRACE);
            else write(commands[initializing++], uo);
            return ui;
        }

        retire();
        // Application outputs are queued only on travel/reset and commit.
        // Each source produces at most one urgent byte per 144 clocks.
        int dest;
        // The low reply byte is not needed until C23. Do not let
        // its transfer block a step immediately after C16, even when
        // a trace heartbeat occupied the head of the recorder.
        const bool sendLow = lowWrite >= 0 && traceThrough >= lowWrite + 24;
        if (gateWrite >= 0) dest = GATES;
        else if (highWrite >= 0 || sendLow) dest = SERIAL;
        else if (lowWrite >= 0) dest = TRACE;
        else if (commitAt >= 0) dest = TRACE;
        else if (travelAt >= 0) dest = SERIAL;
        else dest = port() == TRACE ? SERIAL : TRACE;
        if (tick == popped + 1 || port() == GATES || lowWrite >= 0) {
            if (dest != port()) { select(dest); return ui; }
        }
        if (tick < popped + 4) return ui;

        // From write setup, budget nine clocks for the high strobe
        // and FIFO visibility. A gate needs another poll and two
        // drive instructions. The first reply pop is at C16+90.
        // Reserve the low byte even for a deselect at C16+144.
        if (gateWrite >= 0 || highWrite >= 0 || sendLow) {
            if (port() != dest) { select(dest); return ui; }
            if (dest == GATES) {
                if (tick - gateWrite > 69) throw std::runtime_error("late gate");
                const auto mask = lanes.gates();
                write(((mask & 1) << 7) | ((mask & 2) << 5), uo);
                gateWrite = -1;
            } else if (highWrite >= 0) {
                if (tick - highWrite > 81) throw std::runtime_error("late reply");
                write(reply >> 8, uo);
                lowWrite = highWrite;
                highWrite = -1;
            } else {
                if (tick - lowWrite > 133) throw std::runtime_error("late low byte");
                write(reply & 0xff, uo);
                lowWrite = -1;
            }
            return ui;
        }

        if (uo & HAS) {
            read(uo, ReadHigh);
        } else {
            if (port() == TRACE) {
                if (uo & 1) throw std::runtime_error("trace truncated");
                // A trace event is visible on uo after two synchronizer
                // stages and one recorder write.
                traceThrough = std::max(traceThrough, tick - 3);
            } else {
                // The commit tag appears five turns after sampling C16.
                serialThrough = std::max(serialThrough, tick - 8);
            }
            retire();
            // Reconsider outputs after consuming the absence of an event.
            if (gateWrite >= 0) select(GATES);
            else if (highWrite >= 0) {
                if (port() != SERIAL) select(SERIAL);
            } else select(port() == TRACE ? SERIAL : TRACE);
        }
        return ui;
    }
};
#endif
