// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// Test-only wrapper for the pinned third-party extraction. Keep four-state
// output and both fixed interpretations of the floating input separate.
`timescale 1ps/1ps
module reference;
    reg clk = 0;
    reg rst_n, enable, data;
    reg [120:0] bitmap;
    integer fd, cycle;
    supply0 gnd;
    supply1 vdd;
    wire [8:0] lo, hi, raw;
    puzzle a(clk, rst_n, enable, data, lo[7:0], lo[8], gnd, vdd);
    puzzle b(clk, rst_n, enable, data, hi[7:0], hi[8], gnd, vdd);
    puzzle c(clk, rst_n, enable, data, raw[7:0], raw[8], gnd, vdd);

    initial begin
        force a.n806 = 1'b0;
        force b.n806 = 1'b1;
        fd = $fopen("boards.txt", "r");
        if (!fd) $fatal(1, "no boards");
        while ($fscanf(fd, "%b", bitmap) == 1) begin
            for (cycle = 0; cycle < 156; cycle = cycle + 1) begin
                rst_n = cycle >= 3;
                enable = cycle >= 4 && cycle < 125;
                data = enable ? bitmap[124-cycle] : 0;
                #5000 clk = 1;
                #1 $write("%b%b%b ", lo, hi, raw);
                #4999 clk = 0;
            end
            $display("");
        end
        $finish(0);
    end
endmodule
