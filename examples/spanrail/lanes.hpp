// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
//
// SpanRail 1 application state in the companion controller. The caller
// supplies one travel() per encoder rise, before any same-tick command.

#ifndef SPANRAIL_LANES_HPP
#define SPANRAIL_LANES_HPP

#include <cstdint>

class Lanes {
    struct Lane {
        uint16_t queue[3]{};
        uint16_t done = 0;
        uint8_t waiting = 0;
        // Width zero means idle. During a gap the full width is still due.
        uint8_t gap = 0;
        uint8_t width = 0;

        bool high() const { return width && !gap; }

        void advance(bool feed) {
            if (gap) --gap;
            else if (width && --width == 0) done = (done + 1) & 1023;

            // Completion may reload on this same edge. Observe the gate only
            // after reloading so adjacent zero-gap spans have no low glitch.
            if (!width && feed && waiting) {
                gap = queue[0] >> 5;
                width = (queue[0] & 31) + 1;
                queue[0] = queue[1];
                queue[1] = queue[2];
                --waiting;
            }
        }
    };

    Lane lane[2]{};
    uint8_t feed = 3;
    uint8_t sticky = 0;

    uint8_t full() const {
        return (lane[0].waiting == 3) | ((lane[1].waiting == 3) << 1);
    }

    uint16_t status() const {
        unsigned current = (lane[0].width != 0) | ((lane[1].width != 0) << 1);
        return (full() << 8) | (gates() << 6) | (current << 4) |
               (lane[1].waiting << 2) | lane[0].waiting;
    }

    uint16_t reply(uint16_t body) const {
        return (feed << 11) | ((sticky != 0) << 10) | body;
    }

    enum Error { Parity = 1, Field = 2, Full = 3, Miss = 4 };
    uint16_t reject(Error error) {
        flag(1u << (error - 1));
        return (error << 13) | reply(status());
    }

public:
    uint8_t gates() const { return lane[0].high() | (lane[1].high() << 1); }

    void travel() {
        lane[0].advance(feed & 1);
        lane[1].advance(feed & 2);
    }

    void flag(uint8_t mask) { sticky |= mask & 0x7f; }

    uint16_t execute(uint16_t word, bool bad_parity) {
        // The chip supplies the parity verdict. Bit zero here is a placeholder.
        if (bad_parity) return reject(Parity);
        const unsigned t = (word >> 11) & 3;
        const unsigned x = (word >> 1) & 1023;
        const bool single = t == 1 || t == 2;
        switch (word >> 13) {
        case 0:  // STATUS
            if (t || x) return reject(Field);
            break;
        case 1:  // APPEND checks both targets before writing either.
            if (!t) return reject(Field);
            if (t & full()) return reject(Full);
            for (unsigned i = 0; i < 2; ++i) {
                if (t & (1u << i)) lane[i].queue[lane[i].waiting++] = x;
            }
            break;
        case 2:  // FEED
            if (t || x > 3) return reject(Field);
            feed = x;
            break;
        case 3:  // FLUSH
            if (!t || x) return reject(Field);
            if (t & 1) lane[0].waiting = 0;
            if (t & 2) lane[1].waiting = 0;
            break;
        case 4:  // PEEK
            if (!single || x > 2) return reject(Field);
            if (x >= lane[t - 1].waiting) return reject(Miss);
            return reply(lane[t - 1].queue[x]);
        case 5: {  // PHASE
            if (!single || x) return reject(Field);
            const Lane& selected = lane[t - 1];
            if (!selected.width) return reject(Miss);
            return reply((selected.gap << 5) | (selected.width - 1));
        }
        case 6: {  // DONE
            if (!single || x > 1) return reject(Field);
            uint16_t count = lane[t - 1].done;
            if (x) lane[t - 1].done = 0;
            return reply(count);
        }
        case 7: {  // FLAGS returns the old bits with the new header.
            if (t || x > 127) return reject(Field);
            uint8_t flags = sticky;
            sticky &= ~x;
            return reply(flags);
        }
        }
        return reply(status());
    }
};

#endif
