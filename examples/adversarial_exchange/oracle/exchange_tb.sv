// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// Black-box oracle. Only the Tiny Tapeout pads connect to the chip.
`timescale 1ps/1ps
`default_nettype none
module exchange_tb;
    reg clk = 0, rst_n = 0;
    reg [7:0] ui = 0;
    reg [1:0] requests = 0; // {cancel, match}
    wire [7:0] host, pins, oe;
    wire [7:0] external_pins = {6'd0, requests};
    wire armed = pins[2], tx = pins[7];
    wire [1:0] verdict = pins[4:3];
    localparam [1:0] FILLED = 1, CANCELED = 2;

    tt_um_mikekovetsky_proteus dut (
        .clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in(ui), .uo_out(host), .uio_out(pins), .uio_oe(oe),
        .uio_in((external_pins & ~oe) | (pins & oe))
    );

    integer cycle = 0, match_at, cancel_at, first_at, decided_at, races = 0;
    reg active = 0, may_arm = 0, racing = 0;
    reg [1:0] wanted;

    task step;
        begin
            if (racing && cycle == match_at) requests[0] = 1;
            if (racing && cycle == cancel_at) requests[1] = 1;
            #8333 clk = 1;
            #8333 clk = 0;
            cycle = cycle + 1;
            if (cycle > 600000) $fatal(1, "timeout at clock %0d", cycle);
            if (active) begin
                if (host[7:6] !== 2'b01 || oe !== 8'h9c || ^{tx, armed, verdict} === 1'bx)
                    $fatal(1, "bad host, pin direction or X at %0d: host=%h oe=%h pins=%h", cycle, host, oe, pins);
                if (armed && !may_arm) $fatal(1, "premature ARMED at %0d", cycle);
                if (!racing && verdict != 0) $fatal(1, "unsolicited verdict at %0d", cycle);
                if (racing) begin
                    if (verdict != 0 && verdict !== wanted)
                        $fatal(1, "wrong winner at %0d, offset=%0d expected=%b got=%b",
                               cycle, cancel_at - match_at, wanted, verdict);
                    if (verdict != 0 && decided_at < 0) begin
                        decided_at = cycle;
                        // Two input samples, branch, then the output action.
                        // Requests are set half a cycle before the first sample.
                        if (cycle - first_at != 4)
                            $fatal(1, "verdict at sample %0d, expected 4", cycle - first_at);
                    end
                    if (decided_at < 0 && (cycle >= first_at + 4 || !armed))
                        $fatal(1, "missing decision or early disarm at %0d", cycle);
                    if (decided_at >= 0 && (armed || (requests != 0 && verdict == 0)))
                        $fatal(1, "decision not latched while requests held at %0d", cycle);
                end
            end
        end
    endtask

    task quiet(input integer clocks);
        repeat (clocks) begin
            if (tx !== 1) $fatal(1, "unexpected UART activity at %0d", cycle);
            step;
        end
    endtask

    task send(input [7:0] value);
        begin
            while (host[4] !== 1) step;
            ui[3:0] = value[3:0]; step;
            ui[6] = ~ui[6]; repeat (4) step;
            ui[3:0] = value[7:4]; step;
            ui[6] = ~ui[6]; repeat (4) step;
        end
    endtask

    task reset_chip;
        begin
            active = 0; racing = 0; may_arm = 0;
            rst_n = 0; ui = 0; requests = 0;
            repeat (10) step;
            if (oe !== 0 || host[7:6] !== 0) $fatal(1, "reset retained state or driven pins");
            rst_n = 1;
            repeat (6) step;
        end
    endtask

    task load_image(input string name);
        integer fd, value;
        begin
            reset_chip;
            fd = $fopen(name, "rb");
            if (!fd) $fatal(1, "cannot open %s", name);
            ui[5:4] = 2; repeat (4) step;
            value = $fgetc(fd);
            while (value >= 0) begin
                send(value[7:0]);
                value = $fgetc(fd);
            end
            $fclose(fd);
            while (host[6] !== 1) step;
            ui[5:4] = 0; repeat (10) step;
            active = 1;
            quiet(16);
        end
    endtask

    // All twenty chip clocks of each 8N1 symbol must agree. Gaps between
    // bytes may vary. This also checks the start and stop bits in full.
    task uart_byte(input [7:0] value);
        integer n, start;
        reg [9:0] bits;
        begin
            start = cycle;
            while (tx === 1) begin
                if (cycle - start > 128) $fatal(1, "missing UART byte %h at %0d", value, cycle);
                step;
            end
            bits = {1'b1, value, 1'b0};
            for (n=0; n<200; n=n+1) begin
                if (tx !== bits[n/20])
                    $fatal(1, "UART byte %h differs at clock %0d of 200, chip clock %0d", value, n, cycle);
                step;
            end
        end
    endtask

    task frame(input [7:0] seq, kind, id, qty);
        begin
            uart_byte(seq); uart_byte(kind); uart_byte(id); uart_byte(qty);
        end
    endtask

    task reject(input [7:0] op, id, qty);
        begin
            send(op); send(id); send(qty);
            frame(3, 8'h4a, id, 0);
            quiet(192);
        end
    endtask

    task accept(input replay, stale, input [7:0] id, qty);
        begin
            if (stale) requests = 3;
            send(replay ? 8'h52 : 8'h4f);
            send(id);
            quiet(128); // incomplete host command must not start a session
            send(qty);
            frame(3, 8'h41, id, qty);
            if (stale) begin
                quiet(64);
                requests = 2; quiet(64);
                requests = 0;
            end
            may_arm = 1;
            while (armed !== 1) quiet(1);
        end
    endtask

    task race(input fill_first, replay, stale, input integer offset, input [7:0] id, qty);
        reg [7:0] kind;
        begin
            accept(replay, stale, id, qty);
            match_at = cycle + 32;
            cancel_at = match_at + offset;
            first_at = offset < 0 ? cancel_at : match_at;
            wanted = (offset > 0 || (offset == 0 && fill_first)) ? FILLED : CANCELED;
            kind = wanted == FILLED ? 8'h45 : 8'h43;
            racing = 1; decided_at = -1;
            while (decided_at < 0) quiet(1);
            frame(4, kind, id, qty);
            if (wanted == FILLED) begin
                // A late cancel after the fill has been transmitted must not
                // be acknowledged until it actually asserts on P1.
                while (cycle < cancel_at) quiet(1);
                frame(5, 8'h49, id, 0);
            end
            if (replay) frame(4, kind, id, qty);
            if (requests !== 3) $fatal(1, "incomplete race stimulus");
            quiet(128);
            requests = wanted == FILLED ? 2 : 1;
            quiet(64); // holding either request prevents rearming
            requests = 0;
            quiet(64);
            if (verdict !== 0) $fatal(1, "did not drain");
            racing = 0; may_arm = 0;
            races = races + 1;
        end
    endtask

    task suite(input fill_first);
        integer dt;
        begin
            reject(8'h00, 1, 100);
            reject(8'h4f, 0, 100);
            reject(8'h52, 255, 0);
            for (dt = -16; dt <= 16; dt = dt+1) begin
                race(fill_first, 0, 0, dt, 1, 100);
                if (dt == -16) race(fill_first, 1, 1, dt, 128, 1);
                else if (dt == 16) race(fill_first, 1, 1, dt, 82, 79);
                else race(fill_first, 1, 0, dt, 255, 255);
            end
            race(fill_first, 1, 0, 1400, 79, 128);
        end
    endtask

    initial begin
        load_image("fill.bin");
        if ($test$plusargs("wrong_tie")) begin
            // Negative control. The checker must reject an incorrect policy.
            race(0, 0, 0, 0, 1, 100);
            $fatal(1, "wrong tie policy escaped");
        end
        suite(1);
        // Cut a replay session off mid-ACCEPT. Physically reset and reload
        // the alternate policy on this very same DUT.
        send(8'h52); send(123); send(99);
        while (tx !== 0) step;
        repeat (45) step;
        load_image("cancel.bin");
        suite(0);
        $display("EXCHANGE PASS: %0d races, 6 rejects, reset and reload", races);
        $finish;
    end
endmodule
