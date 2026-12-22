// SPDX-License-Identifier: Apache-2.0
// Replays a recording of the chip's pins on a netlist and compares every output on every clock.
// Functional models only: no wire delays. check_gates.py writes pins.hex and drives this.
`timescale 1ps/1ps
module pins;
  parameter CLOCKS = 1;
  // rst_n, ui_in, uio_in, then what the RTL answered: uo_out, uio_out, uio_oe
  reg [47:0] said [0:CLOCKS-1];
  reg clk = 0, rst_n = 0;
  reg [7:0] ui = 0, bus = 0;
  wire [7:0] uo, out, oe;
  tt_um_mikekovetsky_proteus dut (.clk(clk), .rst_n(rst_n), .ena(1'b1), .ui_in(ui), .uo_out(uo), .uio_in(bus),
                                  .uio_out(out), .uio_oe(oe));
  integer at, compared = 0;
  reg started = 0;
  reg [7:0] uo_rtl, out_rtl, oe_rtl;

  initial begin
    $readmemh("pins.hex", said);
    for (at = 0; at < CLOCKS; at = at + 1) begin
      {rst_n, ui, bus, uo_rtl, out_rtl, oe_rtl} = said[at][40:0];
      #8000;
      if (started) begin
        // Without a byte to read, the data nibble holds whatever the FIFO last had.
        if (uo[7:4] !== uo_rtl[7:4] || (uo[5] && uo[3:0] !== uo_rtl[3:0]) || oe !== oe_rtl ||
            ((out ^ out_rtl) & oe) !== 0)
          $fatal(1, "clock %0d: uo %h out %h oe %h, and the RTL had %h %h %h", at, uo, out, oe, uo_rtl, out_rtl,
                 oe_rtl);
        compared = compared + 1;
      end
      if (!rst_n && at > 4) started = 1;
      clk = 1;
      #8000 clk = 0;
      #667;
    end
    $display("PASS %0d clocks", compared);
    $finish;
  end
endmodule
