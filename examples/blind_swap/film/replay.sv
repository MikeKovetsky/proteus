// SPDX-License-Identifier: Apache-2.0
// Standalone functional check of the replacement in The Stand-In.
// External clock ratios only. No physical delay model or internal probes.
`timescale 1ps/1ps
module film_replay;
  reg clk = 0, rst_n = 0;
  reg [7:0] ui = 0, bus = 24;
  wire [7:0] status, driven, oe;
  wire [7:0] pins = bus | (driven & oe);
  tt_um_mikekovetsky_proteus dut (
    .clk(clk), .rst_n(rst_n), .ena(1'b1), .ui_in(ui), .uo_out(status),
    .uio_in(pins), .uio_oe(oe), .uio_out(driven));
  reg [7:0] program_bytes [0:1801];
  integer samples = 0, clocks = 0;
  reg [7:0] held_host;
  // 8 control or length bits, up to 88 request bits, then 88 expected reply bits.
  reg [183:0] operations [0:4999];
  integer op_count, cursor, total_reads;
  integer log_fd;

  task automatic step(input integer n);
    repeat(n) begin
      #8333 clk = 1;
      #8334 clk = 0;
      clocks = clocks + 1;
    end
  endtask

  task automatic place(input integer n, input [7:0] value);
    begin
      bus = value;
      repeat(n) begin
        step(1);
        if ((oe & 8'hfb) !== 0 || ui !== held_host || status[7:6] !== 2'b01)
          $fatal(1, "Pin ownership, host or status at clock %0d", clocks);
      end
    end
  endtask

  task automatic send_nibble(input [3:0] nib);
    begin
      ui = {1'b0, ui[6], 2'b10, nib};
      step(1);
      ui[6] = ~ui[6];
      step(4);
    end
  endtask

  task automatic load_image(input integer base);
    integer i;
    begin
      ui = 0;
      bus = 24;
      rst_n = 0;
      step(12);
      rst_n = 1;
      step(12);
      for (i = base; i < base + 901; i = i + 1) begin
        send_nibble(program_bytes[i][3:0]);
        send_nibble(program_bytes[i][7:4]);
      end
      step(600);
      if (status[7:6] !== 2'b01) $fatal(1, "Program did not start");
      held_host = ui;
    end
  endtask

  task automatic transfer(input integer n, input [87:0] tx, input [87:0] expected);
    integer j;
    reg [7:0] level;
    reg [87:0] rx;
    begin
      rx = 0;
      place(10, 16);
      // Mode 0. Sample at the rising edge, as in learn/lab/judge.py.
      for (j = n*8-1; j >= 0; j = j-1) begin
        level = 8'h10 | {6'b0, tx[j], 1'b0};
        place(j % 8 == 7 ? 3 : 5, level);
        if (oe !== 4 || driven[2] !== expected[j])
          $fatal(1, "MISO clock %0d bit %0d expected %b, got %b, oe %h", clocks, j, expected[j], driven[2], oe);
        rx[j] = driven[2];
        samples = samples + 1;
        repeat (5) begin
          place(1, level | 1);
          if (oe !== 4 || driven[2] !== rx[j]) $fatal(1, "MISO hold at clock %0d", clocks);
        end
        if (j % 8 == 0) place(2, 16);
      end
      place(10, 24);
      if (oe !== 0 || rx !== expected) $fatal(1, "Readback or deselection failed");
      $fdisplay(log_fd, "%d %h %h", n, tx, rx);
      total_reads = total_reads + 1;
      if (total_reads % 600 == 0) $display("Completed %0d transactions", total_reads);
      if (n == 11 && total_reads <= 6) $display("Read %h returned %h", tx, rx);
    end
  endtask

  initial begin
    $readmemh("images.hex", program_bytes);
    if (!$value$plusargs("count=%d", op_count) || op_count < 1 || op_count > 5000)
      $fatal(1, "Missing operation count");
    $readmemh("ops.hex", operations, 0, op_count-1);
    total_reads = 0;
    log_fd = $fopen("actual.txt", "w");
    if (log_fd == 0) $fatal(1, "Cannot write log");
    for (cursor = 0; cursor < op_count; cursor = cursor + 1) begin
      case (operations[cursor][183:176])
        0: begin
          place(60, 8);
          place(500, 24);
          $fdisplay(log_fd, "RESET");
        end
        254: begin
          load_image(0);
          $fdisplay(log_fd, "LOAD");
        end
        255: begin
          load_image(901);
          $fdisplay(log_fd, "FAULT");
        end
        default: transfer(operations[cursor][183:176], operations[cursor][175:88], operations[cursor][87:0]);
      endcase
    end
    $fclose(log_fd);
    $display("PASS %0d SPI samples over %0d transactions, %0d clocks", samples, total_reads, clocks);
    $finish;
  end
endmodule
