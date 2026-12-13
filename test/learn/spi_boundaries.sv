// SPDX-License-Identifier: Apache-2.0
// Load a generated image through port 2, then check back-to-back frames.
`timescale 1ps/1ps
module spi_boundaries;
  reg clk = 0, rst_n = 0, ena = 1;
  reg [7:0] ui_in = 8'h20, uio_in = 8'h18;
  wire [7:0] uo_out, uio_out, uio_oe;
  tt_um_mikekovetsky_proteus dut(.*);

  integer half_ps, period, low, high, gap, lead, trail, length;
  integer i, phase, split;
  reg [7:0] image[0:8191];
  reg [23:0] want;

  initial begin
    if (!$value$plusargs("half_ps=%d", half_ps)) $fatal(1, "missing clock");
    forever #(half_ps) clk = ~clk;
  end

  task nibble(input [3:0] value);
    begin
      ui_in[3:0] = value;
      @(negedge clk);
      ui_in[6] = ~ui_in[6];
      repeat (4) @(negedge clk);
    end
  endtask

  task frame(input integer bits, input [15:0] tx, input [15:0] expected);
    integer bitno;
    begin
      if (uio_oe[2] !== 1'b0) $fatal(1, "failure to release MISO before select");
      uio_in[3] = 0;
      for (bitno = bits - 1; bitno >= 0; bitno = bitno - 1) begin
        uio_in[1] = tx[bitno];
        #(2 * half_ps * (bitno == bits - 1 ? lead : low));
        if (uio_oe[2] !== 1'b1 || uio_out[2] !== expected[bitno])
          $fatal(1, "phase %0d split %0d TX %h bit %0d expected %b got %b OE %b",
                 phase, split, tx, bitno, expected[bitno], uio_out[2], uio_oe[2]);
        uio_in[0] = 1;
        #(2 * half_ps * high);
        if (uio_oe[2] !== 1'b1 || uio_out[2] !== expected[bitno])
          $fatal(1, "MISO changed during SCK high");
        uio_in[0] = 0;
      end
      #(2 * half_ps * trail);
      uio_in[3] = 1;
      #(2 * half_ps * gap);
    end
  endtask

  initial begin
    if (!$value$plusargs("length=%d", length) || !$value$plusargs("want=%h", want) ||
        !$value$plusargs("period=%d", period) || !$value$plusargs("gap=%d", gap) ||
        !$value$plusargs("lead=%d", lead) || !$value$plusargs("trail=%d", trail))
      $fatal(1, "missing vector");
    $readmemh("image.hex", image, 0, length - 1);
    repeat (5) @(negedge clk);
    rst_n = 1;
    repeat (8) @(negedge clk);
    for (i = 0; i < length; i = i + 1) begin
      if (uo_out[4] !== 1'b1) $fatal(1, "no room in loader");
      nibble(image[i][3:0]);
      nibble(image[i][7:4]);
    end
    repeat (550) @(negedge clk);
    if (uo_out[6] !== 1'b1) $fatal(1, "image did not start");
    for (split = 0; split <= period % 2; split = split + 1) begin
      low = period / 2 + split;
      high = period - low;
      for (phase = 0; phase < 8; phase = phase + 1) begin
        uio_in = 8'h08;  // P4 low with CS high
        repeat (60) @(posedge clk);
        #(1 + (2 * phase * half_ps) / 8);
        uio_in[4] = 1;
        #(2 * half_ps * 100);
        frame(8, 16'h00, want[23:16]);
        frame(16, 16'h2b00, want[15:0]);
      end
    end
    $display("PASS all phases");
    $finish;
  end
endmodule
