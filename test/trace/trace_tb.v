// SPDX-License-Identifier: Apache-2.0
// Focused FIFO boundary tests. No internal state access.
`timescale 1ns/1ps
module trace_tb;
  reg clk = 0, rst_n = 0, enable = 1, cmd_valid = 0, rd_pop = 0;
  reg [7:0] pins = 0, cmd_byte = 0;
  wire has_byte;
  wire [7:0] head_byte;
  proteus_trace dut(.*);
  integer i;

  task tick;
    begin #5 clk = 1; #5 clk = 0; end
  endtask

  task command(input [7:0] code);
    begin cmd_valid = 1; cmd_byte = code; tick; cmd_valid = 0; end
  endtask

  task pop(input [7:0] expected);
    begin
      if (has_byte !== 1 || head_byte !== expected)
        $fatal(1, "read %h, wanted %h, has_byte %b", head_byte, expected, has_byte);
      rd_pop = 1; tick; rd_pop = 0;
    end
  endtask

  task empty(input lost);
    begin
      if (has_byte !== 0 || head_byte !== {7'b0, lost})
        $fatal(1, "wanted empty with truncation=%b, got has_byte=%b data=%h", lost, has_byte, head_byte);
    end
  endtask

  task fill;
    begin
      pins = 0; command(2);
      for (i = 1; i <= 32; i = i + 1) begin pins = i; tick; end
    end
  endtask

  initial begin
    tick; rst_n = 1;
    // STOP beats a trigger on the very same clock.
    command(2); pins = 1; command(0); pins = 0; tick; empty(0);

    // The prefix must remain continuous even when we drain during saturation.
    fill;
    for (i = 33; i <= 40; i = i + 1) begin pins = i; tick; end
    pop(1); pop(0); pins = 41; tick;
    for (i = 2; i <= 32; i = i + 1) begin pop(i); pop(1); end
    command(0); empty(1);

    // Simultaneously popping the delta makes room, with no gap.
    fill;
    pop(1); pins = 33; pop(0); command(0);
    for (i = 2; i <= 32; i = i + 1) begin pop(i); pop(1); end
    pop(33); pop(2); empty(0);

    // No pins changed. Even a heartbeat that cannot fit truncates the trace.
    fill;
    repeat (255) tick;
    for (i = 1; i <= 32; i = i + 1) begin pop(i); pop(i == 1 ? 0 : 1); end
    empty(1);
    command(1); empty(0); repeat (255) tick;
    command(0); pop(32); pop(255); empty(0);

    // Arming a new mask must not trigger on an old change to an unobserved pin.
    pins = 0; command(3); command(1); command(2);
    pins = 2; repeat (100) tick;
    command(3); command(2); tick; empty(0);
    pins = 3; tick; empty(0); // P0 is no longer watched.
    pins = 1; tick; command(0); pop(1); pop(0); empty(0);

    // Changing masks while recording preserves the last timestamp and old events.
    pins = 0; command(3); command(1); command(1);
    pins = 1; tick;
    pins = 3; repeat (4) tick;
    command(3); command(2); tick;
    pins = 0; tick; command(0);
    pop(1); pop(1); pop(0); pop(8); empty(0);

    // An edge on the mask payload clock still uses the old mask. Only
    // subsequent edges on the newly watched pin can produce a second event.
    pins = 0; command(3); command(1); command(2);
    command(3); pins = 3; command(2);
    pins = 2; tick; pins = 0; tick; command(0);
    pop(3); pop(0); pop(0); pop(2); empty(0);

    // A heartbeat is due even if the host switches masks on that clock.
    pins = 0; command(1); repeat (253) tick; command(3);
    pins = 1; command(1); tick; command(0);
    pop(1); pop(255); empty(0);
    $display("trace: eight FIFO, timing and live-mask cases PASS");
    $finish;
  end
endmodule
