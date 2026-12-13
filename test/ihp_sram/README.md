# IHP SRAM model · What the simulation exercises

Every program depends on two synchronous memories. The
[table wrapper](../../src/proteus_table.v) drives both with the same
address and writes one byte lane at a time while loading. Using IHP’s
own model exercises the registered read, masked writes and macro pin
requirements in the [pin suite](../README.md#the-pin-tests).

## Run the functional model

The test Makefile defines `FUNCTIONAL` for Icarus and Verilator. This
selects the behavioral core and omits timing checks. The standalone
Verilator model also works with `--no-timing`. An address is latched
on a rising edge. The data holds until the next read.

Tie `A_DLY` high on both instances. The model invokes `$stop` on a bad
tie and an unattended simulator can continue past it. [The structural
check](../test.py) inspects the ties explicitly. Use the
[physical design results](../../WRITEUP.md#4-verification) for setup,
hold and routed path evidence.

## Vendor provenance

These two files were copied unchanged on 2026-11-16 from
[IHP’s open PDK](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/main/ihp-sg13g2/libs.ref/sg13g2_sram/verilog).
The CMOS5L SRAM directory points to the same sources. Each file retains
its Apache 2.0 license header.

| File | Last change in the PDK at import |
|---|---|
| [512×32 macro](RM_IHPSG13_1P_512x32_c2_bm_bist.v) | `700c6c7` on 2026-08-11 |
| [Behavioral core](RM_IHPSG13_1P_core_behavioral_bm_bist.v) | `9bda069` on 2026-08-11 |
