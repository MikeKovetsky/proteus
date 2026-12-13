// SPDX-FileCopyrightText: © 2026 Mike Kovetsky
// SPDX-License-Identifier: Apache-2.0
// Independent two-order reference venue. Configuration straps are private to
// the referee. Each nibble holds a clip in 10-share lots, order 1 first, LSB
// first. A set tie bit gives the corresponding clip priority over cancel.
`timescale 1ps/1ps
`default_nettype none
module venue (
    input wire clk, rst_n,
    input wire [23:0] clips,
    input wire [5:0] ties,
    input wire [1:0] command,
    input wire valid, match, cancel,
    output wire ready, armed, tx
);
    localparam IDLE = 2'd0, MATCHING = 2'd1, SENDING = 2'd2;
    reg [1:0] state;
    reg [2:0] match_pipe, cancel_pipe;
    reg book;
    reg [1:0] stage_a, stage_b;
    reg [3:0] lots_a, lots_b;
    reg [7:0] previous;
    reg [9:0] data;
    reg [1:0] gap;
    reg [3:0] bits;
    reg [4:0] count;

    assign ready = (state == IDLE);
    assign armed = (state == MATCHING);
    assign tx = (state == SENDING && gap == 0) ? data[0] : 1'b1;

    wire [1:0] stage = book ? stage_b : stage_a;
    wire [3:0] open_lots = book ? lots_b : lots_a;
    wire [2:0] index = (stage == 3) ? 3'd0 : (book ? 3'd3 : 3'd0) + stage;
    wire [3:0] shares = clips[index*4 +: 4];
    wire fill = match_pipe[2] && (!cancel_pipe[2] || ties[index]);
    wire [7:0] response = stage == 3 ? {book, 7'b0} :
                          {book, stage + 2'd1, !fill, (fill ? shares : open_lots)};
    wire [1:0] advance = (fill && stage != 3) ? stage + 2'd1 : 2'd3;
    wire [3:0] balance = (fill && stage != 3) ? open_lots - shares : 4'd0;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            match_pipe <= 0;
            cancel_pipe <= 0;
            book <= 0;
            stage_a <= 0;
            stage_b <= 0;
            lots_a <= 10;
            lots_b <= 10;
            previous <= 0;
            data <= 0;
            gap <= 0;
            bits <= 0;
            count <= 0;
        end else begin
            match_pipe <= {match_pipe[1:0], match};
            cancel_pipe <= {cancel_pipe[1:0], cancel};
            case (state)
                IDLE: if (valid) begin
                    case (command)
                        0: begin
                            stage_a <= 0;
                            stage_b <= 0;
                            lots_a <= 10;
                            lots_b <= 10;
                            previous <= 0;
                        end
                        1, 2: begin
                            book <= command[1];
                            state <= MATCHING;
                        end
                        3: begin
                            data <= {1'b1, previous, 1'b0};
                            gap <= 3;
                            bits <= 10;
                            count <= 19;
                            state <= SENDING;
                        end
                    endcase
                end
                MATCHING: if (match_pipe[2] || cancel_pipe[2]) begin
                    if (book) begin
                        stage_b <= advance;
                        lots_b <= balance;
                    end else begin
                        stage_a <= advance;
                        lots_a <= balance;
                    end
                    previous <= response;
                    data <= {1'b1, response, 1'b0};
                    gap <= 3;
                    bits <= 10;
                    count <= 19;
                    state <= SENDING;
                end
                SENDING: if (gap != 0) begin
                    gap <= gap - 1;
                end else if (count != 0) begin
                    count <= count - 1;
                end else begin
                    data <= {1'b1, data[9:1]};
                    count <= 19;
                    bits <= bits - 1;
                    if (bits == 1)
                        state <= IDLE;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
`default_nettype wire
