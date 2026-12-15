# SpanRail 1

SpanRail gates a line-scan camera and its light over queued spans of conveyor travel so that inspection follows the workpiece as belt speed changes.

The host supplies a sequence of gaps and widths in encoder steps. There are two lanes, A and B, with independent queues. One command can load the same span into both queues atomically. The host can pause new starts, inspect progress, and check for lost commands. Travel can continue during communication.

## Pins and time

One tick is one period of a 60 MHz timebase. The timebase is implicit. All eight interface pins carry single digital signals. Inputs are the levels at the tick being evaluated. A rising edge at tick `t` means low at `t-1` and high at `t`. Falling edges follow the reverse convention. All time differences below are in ticks, with inclusive bounds.

| Pin | Driven by | Meaning |
| --- | --- | --- |
| R | Host | High resets the device |
| S | Host | High selects one transaction |
| C | Host | Serial clock, idle low |
| D | Host | Request data |
| P | Encoder or host | One rising edge per step of forward travel |
| Q | Device | Serial reply, high impedance when released |
| A | Device | Lane A gate, active high |
| B | Device | Lane B gate, active high |

The five inputs are always driven externally. The device must leave all five at high impedance. External drivers leave Q, A and B at high impedance. A and B always drive, even in reset. A driven pin drives either 0 or 1. A released pin is denoted by Z, independent of any level that might be read back.

At tick 0 reset is already established. The device releases Q and drives A and B low. Both waiting queues and both current spans are empty, the feed mask is 3 (both enabled), completion counts and sticky flags are zero, and no serial transaction is in progress. Every subsequent assertion of R restores this entire state on its rising edge. Hold this state while R is high. There is no state retained across reset. The physical timing rule below applies to changes caused by a later reset just as it does to other changes.

### Input contract

These are the complete stimulus restrictions in addition to the file format. Check spacings by subtracting edge times.

* At tick 0 the levels in R S C D P order are `10000`. While R is high the other four inputs stay low. R first falls no earlier than tick 144. Successive R edges are at least 144 apart. At each R edge S, C and P are low. Every S or P edge is at least 144 away from every R edge.
* S edges are at least 144 apart. C is low whenever S is low. Each high pulse of C lies within one selection. Its rising edge is at least 144 after S rises, the pulse is at least 72 wide, and its falling edge is at least 72 before S falls. Within a selection the low time between C pulses is at least 72. A selection may contain zero pulses.
* D may change only on a tick with C low, including the tick of a C falling edge. The most recent D change, if any, must be at least 24 before each C rising edge. These restrictions also apply during readout and ignored clocks.
* Successive P edges, of either polarity, are at least 72 apart. P may rise or fall on a serial event or immediately before or after one. Levels may be held indefinitely within the trace duration. There is no implicit step when the belt stops.
* The final 144 ticks have identical input levels with S, C and P low. Ending in reset is allowed. A trace may consist entirely of reset.

There are no unspecified setup times between P and the bus. Long clock pauses, malformed words, short selections, extra clocks and resource errors within this contract are in scope. Stimuli violating the contract, analog effects and behavior outside a trace are out of scope.

## Travel and persistent state

Lane masks use bit 0 for A and bit 1 for B. A set bit selects the lane. A feed bit of 1 enables loading. Each lane has a FIFO with room for **three waiting spans**, a separate slot for **one current span**, one feed bit, one completion count modulo 1024 and a gate. A span has a gap G from 0 through 31 and a width W from 1 through 32. A current span is in GAP or HIGH. An empty current slot is IDLE. The logical gate is 1 exactly in HIGH.

Each P rising edge performs the following operations in order, once per lane.

1. Advance only the span already current at the start of the step. In GAP with `n` steps to the start, reduce `n` by one. On reaching zero, enter HIGH with W steps to completion. In HIGH with `n` steps to completion, reduce `n` by one. On reaching zero, remove the span and increment the lane's completion count modulo 1024. IDLE has nothing to advance.
2. If the slot is now empty, feed is enabled and the waiting queue is nonempty, remove its oldest entry and make it current. For G greater than zero enter GAP with G steps to the start. For G equal to zero enter HIGH with W steps to completion. Do not advance this new span again on this edge.
3. Use the resulting gate level. Only the final level counts. Adjacent spans with zero intervening gap keep the gate continuously high, even though a completion occurred.

Thus a span loaded on step k starts on step k+G and completes on step k+G+W. The completion step can also load the next span. Time spent waiting for a P edge never consumes any gap or width. Disabling feed prevents new loads. It leaves the queue and the entire current span, including a pending gap, intact. Flushing removes only waiting spans. Other than reset, no operation cuts short a current span. A stopped encoder can leave a gate high.

**Ordering within a tick.** Reset takes priority. Otherwise process travel first, then the serial event at that tick. A command sees the updated lanes, including slots just freed and any completions. An append on an edge cannot feed that same edge. Readouts describe logical state, regardless of physical output delay.

## Serial transaction

S rising starts a new selection. Number C rising edges from 1 within it. Words are most significant bit first. Falling C edges have no protocol effect. The following rules apply until deselection or timeout.

* On edges 1 through 16 accept one D bit per edge. On edge 16 execute the request exactly once, freeze the complete 16-bit reply and start driving its bit 15 on Q, subject to the physical delay below. This is the commit point even if the host never reads Q.
* Edges 17 through 32 sample reply bits 15 through 0 respectively. Each of edges 17 through 31 launches the next reply bit. Edge 32 releases Q. D is ignored throughout readout. Travel and later flags cannot alter the frozen reply.
* A normal S falling edge releases Q and ends the transaction. With fewer than 16 rising clocks, including zero, discard any partial word and set SHORT. With 16 through 32 clocks there is no length error, even for a partial read. The 33rd rising clock sets LONG. Ignore all clocks past 32 for transfers, keep Q released and do not start another word until a new selection.
* While selected with fewer than 32 clocks and no previous timeout in this selection, the deadline is 4096 ticks after S rose or after the most recent C **rising** edge, whichever came last. An S fall or C rise exactly at the deadline wins and is processed normally. Otherwise expire at the deadline, even if C is high or falls then. Set TIME, release Q and discard any partial request. Ignore all further serial clocks and data until S falls, with no LONG error. Travel continues normally. That fall ends the selection without setting SHORT. A committed command stays committed. No timer runs after clock 32.
* Q starts released, stays released until a reply starts and stays released after a release until the next reply. A launch equal to the current symbol, including Z, calls for no transition.

## Words and commands

Bits are numbered from 0 at the least significant end. All fields are unsigned. A request contains opcode `[15:13]`, target T `[12:11]`, argument X `[10:1]` and a parity bit `[0]`. The number of 1 bits in all 16 bits must be even. A span code is `32*G + W - 1`. Its upper five bits give G and its lower five give W minus one.

A reply has no parity bit.

| Bits | Reply field |
| --- | --- |
| 15 through 13 | Result code |
| 12 through 11 | Feed mask after execution |
| 10 | 1 if any sticky flag is set after execution, otherwise 0 |
| 9 through 0 | Body specified below |

The **status body** packs the following five two-bit fields, taken after execution.

| Bits | Field |
| --- | --- |
| 9 through 8 | Mask of lanes with three waiting spans |
| 7 through 6 | Mask of lanes in HIGH |
| 5 through 4 | Mask of lanes with a current span, GAP or HIGH |
| 3 through 2 | Number waiting in B |
| 1 through 0 | Number waiting in A |

A target of 1 names A and a target of 2 names B. A target of 3 names both where permitted. All allowed encodings are listed here. A successful request returns result 0.

| Opcode | Name | Allowed T | Allowed X | Effect and successful reply body |
| --- | --- | --- | --- | --- |
| 0 | STATUS | 0 | 0 | Read the status body. |
| 1 | APPEND | 1, 2, 3 | 0 to 1023 | Append the span to each named FIFO. If any named FIFO is full, reject the whole request with FULL. Return status. |
| 2 | FEED | 0 | 0 to 3 | Replace both feed bits with mask X. Return status. |
| 3 | FLUSH | 1, 2, 3 | 0 | Empty the named waiting queues, even if already empty. Return status. |
| 4 | PEEK | 1, 2 | 0 to 2 | Read the unchanged span code at waiting index X, oldest at 0. Return MISS if absent. |
| 5 | PHASE | 1, 2 | 0 | In GAP return `32*n + W - 1` with n steps to start. In HIGH return `n - 1` with n steps to completion. Return MISS in IDLE. |
| 6 | DONE | 1, 2 | 0, 1 | Return the lane's completion count. If X is 1 also clear that count, returning its value before clearing. |
| 7 | FLAGS | 0 | 0 to 127 | Return all sticky flags before clearing, bits 9 through 7 zero. Clear every flag whose corresponding bit in X is 1. The reply header reflects the remaining flags. |

Check parity first, then the allowed T and X fields, then any resource condition. Use only the first failure. For every rejected word, set its flag, return the specified nonzero result and the status body, and make no other change. A rejected word still has a full reply. Result codes 5 through 7 are unused.

| Flag bit | Name | Result if rejecting a word | Cause |
| --- | --- | --- | --- |
| 0 | PARITY | 1 | Odd number of 1 bits |
| 1 | FIELD | 2 | Disallowed T or X |
| 2 | FULL | 3 | Insufficient waiting space for APPEND |
| 3 | MISS | 4 | Absent PEEK entry or IDLE on PHASE |
| 4 | SHORT | — | End before commit without timeout |
| 5 | TIME | — | Inactivity deadline expired |
| 6 | LONG | — | Extra clock after readout |

Flags accumulate by bitwise OR and persist until explicitly cleared or reset. Length and timeout events have no reply of their own. New selections work normally despite any flags.

### Logical examples

* From the reset state after R falls, enqueue (G=0, W=2) and (G=0, W=1) for A before any travel. At consecutive steps 1, 2, 3, 4 the gate is high, high, high, low. The count is 0, 0, 1, 2. PHASE bodies after steps 1, 2 and 3 are 1, 0 and 0.
* Suppose only SHORT and PARITY are set, with feed mask 3. FLAGS with X=1 returns `0x1C11` and leaves SHORT set. FLAGS with X=16 then returns `0x1810` and clears the last flag.
* If a selection starts at tick 500 and has no clocks, ending at 4596 sets SHORT. Ending at 4597 instead encounters TIME at 4596 and sets no SHORT.

## Output timing and conformance

Apply the protocol above to obtain the logical symbol of each pin at every tick. The initial symbols must be present at tick 0. For **each change** of a pin's logical symbol at tick t, its physical drive must change once to that symbol on **any integer tick from t+16 through t+96 inclusive**. Until that transition retain the preceding physical symbol. This applies to drive enables, data and gates, including release on deselection or timeout. Inputs always have device symbol Z.

Score the sequence of physical transitions independently on every pin. The sequence must have the same length, order and destination symbols as the logical transitions and the corresponding ticks must meet the windows. Different pins and different transitions may choose different delays, including for simultaneous logical changes. Timing choices never feed back into the state machine. There are no extra transitions, glitches, momentary releases or unobserved intervals. The input spacings keep the windows on each pin separate. In particular a reply bit is valid at its sampling edge. A trace passes only if all pins match throughout.

## Trace interchange

One stimulus describes one independent run. For a batch, the stimulus directory contains one regular file per run, named `<id>.stim`. An id is 1 through 64 ASCII letters, digits, underscores or hyphens. Supply a separate response directory with exactly one regular file `<id>.resp` for each such id. Names are case sensitive. The response directory must be an ordinary directory. Missing files, extra entries, symbolic links, hard-linked files, malformed files or mismatched lengths fail conformance. A batch passes only if every run passes.

Files are ASCII with LF line endings, including one LF after the final row. Use exactly one ASCII space between fields, no other whitespace, no blank lines, comments or byte order mark. All integers are unsigned decimal without leading zeros except for the single digit 0. The first line is `SR1 IN N` for stimulus or `SR1 OUT N` for response, replacing N with the same number of ticks in both files. N is from 144 through 60000000. Ticks run from 0 through N−1.

Each remaining line is `tick symbols` giving the entire vector effective **at** that tick. The first row is at tick 0. Subsequent ticks strictly increase. Include exactly one row for each tick where the vector changes. Consecutive identical vectors are forbidden. A change on multiple pins at one tick must occupy one row. The last vector holds through N−1.

* Stimulus symbols are five consecutive characters, each 0 or 1, in R S C D P order.
* Response symbols are eight consecutive characters in R S C D P Q A B order describing **only the device's drive**. A character Z means drive disabled. The characters 0 and 1 mean drive enabled with that value. Thus the initial row is `0 ZZZZZZ00`. Report physical drive including any chosen delays.

## Worked trace

The pair [sample.stim](sample.stim) and [sample.resp](sample.resp) is a complete run. The example chooses a 48-tick delay for every transition.

Reset falls at 160. S rises at 320. C rises every 160 ticks from 480 through 5440. The host sends `0x3843`, APPEND to both lanes with G=1 and W=2. At tick 2880 the first P rising edge sees empty queues, then clock 16 commits. Each lane now has one waiting span. The reply is `0x1805`, with both feed bits set and no flags. Q begins driving 0 at 2928. The subsequent P rises have these effects on both lanes.

| Tick | State after travel |
| --- | --- |
| 3200 | Load, one step to start |
| 3520 | HIGH, two steps to completion |
| 3840 | HIGH, one step to completion |
| 4160 | IDLE, one completion |

Both physical gates rise at 3568 and fall at 4208. The reply retains the original waiting counts throughout. Q returns to Z at 5488 following clock 32.
