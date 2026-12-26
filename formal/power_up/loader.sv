// Part 1: the machines start only after every byte of the state table has been written since reset.
// K is one byte position, picked once and never known, so what is proved for K holds for all 4,096.
// The core's registers start with any value; nothing is assumed about the image or its timing.
module loader (input wire clk, rst_n, ld_valid, h_push0, h_push3, h_pop1, h_pop2,
               input wire [7:0] ld_byte, h_data0, h_data3, pins, pins_half, input wire [63:0] rdata);
  wire running, men, wen;
  wire [8:0]  addr;
  wire [63:0] bm;
  wire [3:0]  st;
  wire [12:0] pos;
  wire [9:0]  cnt;
  proteus_core dut (
      .clk, .rst_n, .pins, .pins_half, .ld_valid, .ld_byte, .running,
      .h_push0, .h_data0, .h_push3, .h_data3, .h_pop1, .h_pop2,
      .\table_ram.ram_a.A_DOUT (rdata[31:0]), .\table_ram.ram_b.A_DOUT (rdata[63:32]),
      .\table_ram.ram_a.A_MEN (men), .\table_ram.ram_a.A_WEN (wen), .\table_ram.ram_a.A_ADDR (addr),
      .\table_ram.ram_a.A_BM (bm[31:0]), .\table_ram.ram_b.A_BM (bm[63:32]),
      .ld_st(st), .ld_pos(pos), .ld_cnt(cnt));

  (* anyconst *) reg [11:0] K;
  wire [7:0] whole = {&bm[63:56], &bm[55:48], &bm[47:40], &bm[39:32],   // byte lanes the mask writes
                      &bm[31:24], &bm[23:16], &bm[15:8],  &bm[7:0]};
  reg written;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) written <= 1'b0;
    else if (men && wen && addr == K[11:3] && whole[K[2:0]]) written <= 1'b1;

  reg started = 1'b0;
  always @(posedge clk) started <= 1'b1;
  always @(*) if (!started) assume (!rst_n);

  wire ahead = {1'b0, K} >= pos;  // the loader has not reached byte K
  always @(posedge clk) if (started) begin
    all_written: assert (!running || written);
    // what the loader keeps true on the way there; with these the induction closes
    state_done:  assert (st <= 4'd8 && running == (st == 4'd8));
    state_sent:  assert (st != 4'd6 || (cnt != 0 && cnt <= 10'd512 && pos < {cnt, 3'b000} && (written || ahead)));
    state_zeros: assert (st != 4'd7 || (pos[2:0] == 0 && pos <= 13'd4096 && (written || ahead)));
  end
endmodule
