// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// The probe observes only ready, ARMED and TX. The card is loaded once over
// a private pipe before queries begin. One output per non-reset command,
// the complete 10-bit 8N1 symbol sampled on TX, encoded as three hex digits.
`timescale 1ps/1ps
`default_nettype none
module probe;
    localparam STDIN = 32'h8000_0000;
    reg clk = 0, rst_n = 0, valid = 0, match = 0, cancel = 0;
    reg [1:0] command = 0;
    reg [23:0] clips;
    reg [5:0] ties;
    wire ready, armed, tx;
    venue dut (.*);

    task tick;
        begin
            #8333 clk = 1;
            #8333 clk = 0;
        end
    endtask

    task action(input [1:0] cmd, input integer offset);
        integer age, decision, start, bit_no, i;
        reg [9:0] frame;
        begin
            if ({ready, armed, tx} !== 3'b101) $fatal(1, "venue was not idle");
            command = cmd;
            valid = 1;
            tick;
            valid = 0;
            if (cmd != 0) begin
                decision = (cmd == 3) ? 0 : 36 + (offset < 0 ? offset : 0);
                start = decision + 3;
                for (age = 0; age < start; age = age + 1) begin
                    if (armed !== (age < decision) || tx !== 1 || ready !== 0)
                        $fatal(1, "wrong decision latency or early UART output");
                    if (cmd != 3) begin
                        if (age == 32) match = 1;
                        if (age == 32 + offset) cancel = 1;
                    end
                    tick;
                end
                // Even a losing request must arrive. It can rise during
                // transmission, after the venue has made its decision.
                for (bit_no = 0; bit_no < 10; bit_no = bit_no + 1) begin
                    frame[bit_no] = tx;
                    for (i = 0; i < 20; i = i + 1) begin
                        if (cmd != 3) begin
                            if (age == 32) match = 1;
                            if (age == 32 + offset) cancel = 1;
                        end
                        if (tx !== frame[bit_no] || armed !== 0 || ready !== 0)
                            $fatal(1, "unstable UART bit or unexpected arm");
                        tick;
                        age = age + 1;
                    end
                end
                if (frame[0] !== 0 || frame[9] !== 1 || ^frame === 1'bx)
                    $fatal(1, "invalid UART frame");
                if (cmd != 3 && {match, cancel} !== 2'b11) $fatal(1, "missing request");
                match = 0;
                cancel = 0;
                repeat (4) tick;
                $write("%03x", frame);
            end
            if ({ready, armed, tx} !== 3'b101) $fatal(1, "venue did not return to idle");
        end
    endtask

    integer rc, ch;
    initial begin
        rc = $fscanf(STDIN, "%h %h", clips, ties);
        ch = $fgetc(STDIN);
        if (rc != 2 || ch != 10) $fatal(1, "bad card");
        repeat (4) tick;
        rst_n = 1;
        tick;
        $display("READY");
        $fflush();
        forever begin
            ch = $fgetc(STDIN);
            if (ch == -1) $finish(0);
            else if (ch == 10) begin
                $write("\n");
                $fflush();
            end else if (ch == 33) action(0, 0);
            else if (ch >= 34 && ch <= 66) action(1, ch - 50);
            else if (ch >= 67 && ch <= 99) action(2, ch - 83);
            else if (ch == 100) action(3, 0);
            else $fatal(1, "unknown action");
        end
    end
endmodule
`default_nettype wire
