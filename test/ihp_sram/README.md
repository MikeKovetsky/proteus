# IHP SRAM model · What the simulation exercises

Every Proteus program depends on two synchronous memories. The
[table wrapper](../../src/proteus_table.v) feeds both macros the same
address and writes one byte lane at a time during loading. Simulating with
IHP's own Verilog models lets the [pin suite](../README.md#the-pin-tests)
exercise the registered reads, masked writes, and macro pin requirements.

## Run the functional model

The test Makefile defines `FUNCTIONAL` for both Icarus and Verilator, which
selects the behavioral core without timing checks (the standalone Verilator
model also works with `--no-timing`). Each macro latches the address on a
rising clock edge and holds its output data until the next read.

Both instances must tie `A_DLY` high. Because the vendor model calls `$stop`
on a bad tie, and an unattended simulator can continue past `$stop`, [our
structural pin test](../test.py) checks those ties explicitly. For setup,
hold, and routed path margins, see the [physical design results](../../WRITEUP.md#4-verification).

## Vendor provenance

Both files were copied verbatim on 2026-11-16 from [IHP's open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/main/ihp-sg13g2/libs.ref/sg13g2_sram/verilog)
(the CMOS5L SRAM directory points to the same sources), keeping their
original Apache 2.0 license headers:

| File | Last change in the PDK at import |
|---|---|
| [512×32 macro](RM_IHPSG13_1P_512x32_c2_bm_bist.v) | `700c6c7` on 2026-08-11 |
| [Behavioral core](RM_IHPSG13_1P_core_behavioral_bm_bist.v) | `9bda069` on 2026-08-11 |
