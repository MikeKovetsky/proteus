# Proteus films

This folder holds the scripts and reproduction commands for four short
demonstration films built from Proteus's trading-floor and swap simulations.

## A Copy of a Copy · 1:00

In [this narration](a-copy-of-a-copy.txt), a cancel and a seller arrive
together at tick 32 on a simulated order: the original exchange buys ten
shares, so how can a copy of a copy end up buying zero?

1. Host software probes the [Mystery Exchange](../../mystery_exchange/)
   through a simulated Proteus receiver and compiles copy A.
2. With the original disconnected, a fresh learner probes copy A strictly
   through its simulated pins (seeing neither A's binary nor earlier
   replies), and the host programs a second Proteus, copy B. Only after B is
   frozen do we test it against the original, matching all 12,888 reply
   bytes across 2,547 sessions, including 960 held-out timing cases.
3. Next, we edit A so cancellation wins the first tie on order 1 (a single
   rule spanning four SRAM rows for order 2's four states, marked in gold in
   the film) and repeat step 2 from scratch. The newly learned B matches a
   separate referee configured with the edited rule on all 12,888 replies.

| Cancel arrives | Original and baseline B | Edited A and new B |
|---|---|---|
| Tick 31 | Cancel 100 | Cancel 100 |
| Tick 32 | Buy 10 | Cancel 100 |
| Tick 33 | Buy 10 | Buy 10 |

Each trial starts from a fresh 100-share order where the first trade is a
partial fill. The learner knows the family bounds and six input symbols, and
each chip runs autonomously once loaded. Chip packages are illustrative,
signals are slowed down for clarity, and everything runs in digital
simulation with no physical chip or real trading account.

### Reproduce the film's results

Run from the repository root with the [learning tools](../../../learn/)
available (note that this film uses its own fixed public card, distinct from
earlier films with different reply counts):

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
work=$(mktemp -d)
PYTHONPATH="$PWD" python3 -B examples/trading-floor/film/lineage.py "$work/run"
node examples/trading-floor/film/lineage.mjs "$work/run" "$work/plates"
```

[lineage.py](lineage.py) saves all three learner transcripts, four binaries,
both comparison reports, and the early, tied, and late traces into
`run/lineage.json`. [lineage.mjs](lineage.mjs) loads those exact binaries
into WebAssembly, verifies 5,589 initial probe replies, compares 2,880
clocks against Verilator and an independent reference (showing the first
bit divergence between the two tied replies at tick 59), and writes animation
data into `plates`.

## The Missing Chip · 1:40

Suppose you have one working spare for a machine that still needs it. While
software can compute a reply ahead of time, something wired to the bus still
has to present every bit when the controller samples it on a rising clock
edge. That is what Proteus does.

[the-missing-chip.txt](the-missing-chip.txt) narrates two digital
simulations (the socket and obsolete package are visual illustrations, and
the learner knows the protocol and family bounds while probing the original
before swap):

* **0:11** In the [blind SPI swap](../../blind_swap/), the controller
  samples six million times per second during a transfer. The blue waveform
  shows a captured reply, while the red trace intentionally delays one edge
  past the sample point to illustrate the timing deadline.
* **0:34** Host software probes the original, discovers the three-command
  unlock sequence, and programs Proteus, so the first unlocked read returns
  `PROTEUS!` and a second read returns padding until unlocked again.
* **0:55** With the host disconnected, the unmodified controller matches
  all 3,606 transactions against Proteus while rejecting an empty socket.
* **1:06** Two Proteus chips run the [Mystery Exchange](../../mystery_exchange/):
  a cancel at tick 32 blocks the second fill, whereas at tick 33 the fill
  completes while a deliberately broken client records only the first fill.

### Reproduce the two experiments

Run from the repository root into fresh directories; [socket.mjs](socket.mjs)
loads the saved program into the simulator, checks bits at the controller's
sampling edges, and verifies both trading outcomes against the accounting
code:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
film=examples/trading-floor/.local/socket
mkdir -p "$film"
python3 -m learn.challenge demo --card examples/blind_swap/example.json --out "$film/spi"
python3 -m learn.challenge replay "$film/spi" --exhaustive
python3 -m examples.mystery_exchange demo --card examples/mystery_exchange/example.json --out "$film/venue"
node examples/trading-floor/film/socket.mjs
```

Both demos write offline `replay.html` files (inspect the first letter's
bits in the SPI replay, or switch **Swap** between **Tie** and one clock
late in the venue replay); the closing QR code links to the [browser
trading demo](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn).

## The Third Confirmation · 1:21

Three fill messages each report 40 shares bought, yet your true position is
80. [third-confirmation.txt](third-confirmation.txt) follows one 100-share
order across two runs of the [Mystery Exchange](../../mystery_exchange/):

* **0:14** Proteus receives serial replies while host software infers the
  venue's rules and loads the replacement back into the same simulated chip.
* **0:38** A second Proteus shifts when the cancel arrives: on a tie, the
  remaining 60 shares cancel; one clock later, the second seller fills 40
  more shares.
* **0:52** The venue retransmits its last confirmation, so the three
  messages describe trades 1, 2, and 2 again: counting every message yields
  120, deduplicating by quantity yields 40, and counting each trade once
  yields 80.
* **1:09** Four two-message sequences expose four planted accounting bugs
  identically on both the original venue and the Proteus replacement.

[confirmations.mjs](confirmations.mjs) verifies all 5,589 probe replies,
loads the 261-row copy, and matches four signals over 960 sampled clocks
against Verilator (the full simulation matched 12,890 event bytes across
2,548 sessions). Both chip and venue are simulated, signals are slowed down,
and narration is synthetic.

To reproduce into a fresh `experiment` directory from the repository root
(or rerun just the Node command on an existing capture):

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -m examples.mystery_exchange demo \
  --card examples/mystery_exchange/example.json \
  --out examples/trading-floor/.local/receipts/experiment
node examples/trading-floor/film/confirmations.mjs
```

Open `experiment/replay.html` offline to compare timings in **Swap** and
inspect the four short counterexamples in **Test**; the closing QR code
opens [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn),
a shorter browser demo with its own probe set.

## Can a chip copy an exchange? · 2:15

[narration.txt](narration.txt) pairs synthetic narration with two browser
simulations rendered on the site's board model with enlarged controls and
slowed-down timing:

| Time | Experiment | What to watch |
|---|---|---|
| 0:00 | [Race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race) | Two Proteus chips run different programs. Both requests arrive on tick 32. Changing the tie rule in row 15 switches the purchase from 100 shares to zero. |
| 0:41 | [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn) | The blue chip receives replies. The browser learns six responses for each of 16 states and loads the receiver with a 261-row program. |
| 1:21 | Replacement | The original goes offline. A second Proteus sends the inputs. The browser compares four signals with the recordings for 240 ticks per test, once per rule. |
| 1:45 | Fault and repair | Try Order 1 with cancellation five ticks late on the default exchange. One bit in row 201 changes 40 shares to 50. The first signal differs at tick 59. Restoring the bit restores the match. |

### Reproduce the measurements

Run `node examples/trading-floor/film/capture.mjs` from the repository root.
[capture.mjs](capture.mjs) uses the local WebAssembly modules (no API keys
or network access) to write samples under
`examples/trading-floor/.local/film/plates/`, verifying both Race policies,
all 96 Learn & Replace tests on the default exchange, and the clean,
faulted, and repaired replies. These checks cover the default exchange and
the signals shown, and the device model and test inputs are limited to this
family (**New rules** can change clip sizes and tie winners). The film uses
no live orders or physical hardware.
