// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// Referee's RP2040 peripheral. The only input from the judge is challenge.h.
// Compile exactly the same edge handler on the desktop for pin-level tests.
#include <stdint.h>
#include "challenge.h"

enum {
    SCK = 1u << 2, MOSI = 1u << 3, MISO = 1u << 4, CS = 1u << 5, NRST = 1u << 6,
    DRIVE = 1u << 7
};

// Return DRIVE and MISO, or zero for high impedance. SPI mode 0. Advance
// the command only on rising edge eight. Never change MISO on a rising edge.
uint32_t sample_pins(uint32_t pins) {
    static uint8_t mode, bits, opcode, outgoing, remaining, command;
    static const uint8_t *response;
    static uint32_t high;
    if (!(pins & NRST) || (pins & CS)) {
        if (!(pins & NRST)) mode = 0;
        bits = opcode = remaining = high = 0;
        command = 1;
        outgoing = 0xff;
        return 0;
    }
    if (high != (pins & SCK)) {
        high = pins & SCK;
        if (high) {
            if (command) opcode = (uint8_t)((opcode << 1) | !!(pins & MOSI));
            if (++bits == 8 && command) {
                command = 0;
                if (opcode == STATUS) {
                    response = &labels[mode];
                    remaining = 1;
                } else if (opcode == CLEAR) {
                    mode = 0;
                } else if (mode < sizeof(key)) {
                    if (key[mode] == opcode) ++mode;
                } else if ((opcode & MASK) == (READ & MASK)) {
                    response = message;
                    remaining = sizeof(message);
                    mode = 0;
                }
            }
        } else {
            if (bits == 8) {
                if (remaining) {
                    outgoing = *response++;
                    --remaining;
                } else {
                    outgoing = 0xff;
                }
                bits = 0;
            } else {
                outgoing = (uint8_t)(outgoing << 1);
            }
        }
    }
    return DRIVE | ((outgoing & 0x80) ? MISO : 0);
}

#ifndef DESKTOP_TEST
#include "pico/stdlib.h"
#include "hardware/sync.h"

int main(void) {
    gpio_init_mask(SCK | MOSI | MISO | CS | NRST);
    gpio_pull_up(5);
    gpio_pull_up(6);
    gpio_pull_down(2);
    sample_pins(CS);
    save_and_disable_interrupts();
    for (;;) {
        uint32_t out = sample_pins(gpio_get_all());
        gpio_put(4, (out & MISO) != 0);
        gpio_set_dir(4, (out & DRIVE) != 0);
    }
}
#endif
