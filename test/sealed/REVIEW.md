# Independent review, 2026-12-21

SEALED. This file describes the benches. The stranger, and anyone who edits the public docs, must not read it.

The reviewer read SCENARIOS.md first, then the benches, and had not seen the author's reasoning. No Proteus program was
written for any scenario.

## Defects fixed

| # | Kind | Defect | Fix | Self-test |
|---|---|---|---|---|
| 1 | Bench too lax | `can_tx*`: a pulse of 1 to 3 cycles beside an edge of CAN_TX rounded to zero bits and was accepted | `split_frames` counts at least one bit between two edges, so the pulse fails the 120-cycle rule | "the wrong level for 1 / 3 cycles beside an edge" |
| 2 | Bench wrong | `can_tx*`: the same kind of pulse in the recessive tail raised StopIteration in `check_sent`. `run.py` would have reported "error" and no reason | Same change as 1 | "one dominant cycle in the end of frame" |
| 3 | Bench too lax | `jtag_scan`: the sheet promises instruction registers of 2 to 8 bits, the shortest one tried had 4 | Run D: a device with a 2-bit register | "an IR scan of at least three bits" |
| 4 | Sheet unclear | CAN edges a "whole number" of bits apart: zero is a whole number | "one or more whole bits", shorter pulses named | as 1 |
| 5 | Sheet unclear | Data must hold "to 6 cycles after" the edge: a change in cycle 6 itself could be read either way. The bench refuses it | Author's choice kept, written out as R − 6 to R + 6 | "the clock, data and delay limits" |
| 6 | Sheet unclear | A device delay of 0 cycles did not say whether the old or the new level shows in the edge's own cycle. Reading there gives wrong bits in the runs with delay 0 | Author's choice kept (the new level), written out | the same |
| 7 | Sheet unclear | "Bit k after the falling edge that follows the k-th shift" is not true when a scan pauses after shift k | One sentence on TDO during a pause | existing pause cases |
| 8 | Sheet unclear | `jtag_idcode`: a reset made in advance after the last scan ends in Run-Test/Idle, but the bench refuses it | "the TAP stays there until the next command" | none, it is the author's rule |
| 9 | Sheet unclear | `can_rx`: the unused bits of the report's first and DLC bytes were not defined | "are 0" | existing report cases |
| 10 | Record | `run.py` claimed to tie a result to what judged it, but did not record the benches | `benches` in the JSON: SHA-256 of `run.py` and `sealed/*.py` | in the `run.py` check |

A self-test was also added for a legal path nobody had tried: Update-IR straight to Select-DR-Scan. No bench was found
that refuses something the sheet allows.

## Left as it is

All four are lenient. None can fail a program that follows the sheet.

1. `jtag_scan`: with commands queued, a TAP that goes from Update-DR straight to the next scan passes, although the sheet
   sends it through Run-Test/Idle. The end of the run is checked.
2. SWD: the clock may pause among the eight idle clocks. They are counted up to the next start bit.
3. `swd_dpidr`: select sequences are counted over the run, not placed per command. Two idle clocks between the select
   sequence and the second line reset pass, and so does a clock with SWDIO high before the next line reset.
4. `jtag_idcode`: a reset made before the first command counts for it.

## Checked independently

1. CAN: CRC-15 by polynomial division, stuffing by text search, 20,000 random frames equal to `codec.py`. The captured
   frame at blog.qartis.com/can-bus agrees from SOF to end of frame, ACK bit included. The CRC check value is 0x059E.
2. SWD: all 16 requests against the construction in OpenOCD's `swd_cmd`, 0xA5 for DPIDR, and `9e e7` for the select
   sequence. The order of request, turnaround, ACK and data against a summary of Arm's CMSIS-DAP source, SW_DP.c. The
   text of IHI 0031 itself was not at hand.
3. JTAG: 32 TMS paths through the state diagram, every state and both exits.
4. Measured on the bench: the chip's own bits come back after 9 cycles, ACKs fall 10, 23 and 36 cycles into the slot and
   last 120, as the sheet says.
5. Nothing in the sheet is impossible by construction. The latencies, FIFO depth, pin directions and host pace match
   `bakeoff/README.md`, `docs/isa.md` and the golden model.

## Planted faults

The reviewer's own behavioural hosts share no code with `fakes.py`. All 88 legal variations pass and all 154 planted
faults fail. Before the fixes, ten of the 154 were not caught properly: six passed and four crashed the bench. Random
short inversions of single pins (about 2,000) turned up no other gap: each one accepted was a clock or CAN edge moved
within its limits, data changing where the device does not sample, or after the end of the run.
