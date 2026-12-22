// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// The whole chip, one clock at a time, for whole_chip.py. The recording is six bytes a clock, as they stand before
// its rising edge: rst_n, ui_in, uio_in, uo_out, uio_out, uio_oe. test/learn/pins.sv replays it on a netlist.
#include <cstdint>
#include <memory>
#include <vector>

#include "Vtt_um_mikekovetsky_proteus.h"
#include "verilated.h"

struct Chip {
  std::unique_ptr<VerilatedContext> ctx{new VerilatedContext};
  std::unique_ptr<Vtt_um_mikekovetsky_proteus> top;
  std::vector<uint8_t> said;
};

extern "C" {
Chip *chip_new(int seed) {
  Chip *c = new Chip;
  c->ctx->randReset(2);  // power-up values are random: nothing may lean on them
  c->ctx->randSeed(seed | 1);
  c->top.reset(new Vtt_um_mikekovetsky_proteus{c->ctx.get()});
  c->top->ena = 1;
  c->top->clk = 0;
  return c;
}
void chip_free(Chip *c) {
  c->top->final();
  delete c;
}
uint32_t chip_clock(Chip *c, uint8_t rst_n, uint8_t ui, uint8_t uio) {
  auto &t = *c->top;
  t.rst_n = rst_n;
  t.ui_in = ui;
  t.uio_in = uio;
  t.eval();
  const uint8_t now[] = {rst_n, ui, uio, t.uo_out, t.uio_out, t.uio_oe};
  c->said.insert(c->said.end(), now, now + sizeof now);
  t.clk = 1;
  t.eval();
  t.clk = 0;
  t.eval();
  return t.uo_out | t.uio_out << 8 | t.uio_oe << 16;
}
size_t chip_said(Chip *c, const uint8_t **at) {
  *at = c->said.data();
  return c->said.size();
}
}
