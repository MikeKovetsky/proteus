# Proteus films

## A Copy of a Copy · 1:00

The [narration](a-copy-of-a-copy.txt) follows one simulated order. A
request to cancel and a seller's offer arrive at tick 32. The original
exchange buys ten shares. How could a copy of a copy end up buying none?

1. A computer probes the [Mystery Exchange](../../mystery_exchange/).
   A simulated Proteus receiver reads the serial replies. The host
   learns the behavior and compiles a program for the first copy, A.
2. The original goes offline. A fresh learner queries A through its
   simulated pins. It has no access to A's program or previous answers.
   The host programs a second Proteus, B. Only after B is frozen do we
   compare it against the original. All 12,888 reply bytes match across
   2,547 sessions, including a timing sweep with 960 held-out cases.
3. We edit A so cancellation wins the first tie on order 1. This one
   rule occupies four rows because order 2 can be in four states. The
   gold marker in the film identifies that rule. We repeat step 2 from
   scratch with the edited A. The new B matches a separate referee
   configured with the changed rule on all 12,888 replies.

| Cancel arrives | Original and baseline B | Edited A and new B |
|---|---|---|
| Tick 31 | Cancel 100 | Cancel 100 |
| Tick 32 | Buy 10 | Cancel 100 |
| Tick 33 | Buy 10 | Buy 10 |

Each trial starts with a fresh 100-share order. The first sale is a
partial fill. The learner knows the family bounds and six possible inputs.
After programming, each chip responds autonomously. The film illustrates
the packages and slows down the signals. The experiment uses digital
simulation throughout. No physical chip or trading account is involved.

### Reproduce the film's results

Run from the repository root with the [learning tools](../../../learn/)
installed. The film uses its own fixed, public card. The earlier films
use a different card and have different reply counts.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
work=$(mktemp -d)
PYTHONPATH="$PWD" python3 -B examples/trading-floor/film/lineage.py "$work/run"
node examples/trading-floor/film/lineage.mjs "$work/run" "$work/plates"
```

[The experiment](lineage.py) saves the three learner transcripts, four
program images, both comparison reports and the early, tied and late
traces in `run/lineage.json`. [The capture](lineage.mjs) loads the exact
images into the WebAssembly circuit, checks 5,589 initial probe replies
and compares 2,880 clocks against Verilator and an independently simulated
reference. The first differing bit of the two tied replies appears at
tick 59. The `plates` directory contains the data for the animation.

## The Missing Chip · 1:40

Imagine you have one working spare for a machine that still needs it.
The controller reads a wire on each rising edge of its clock. Software can
work out the reply in advance. Something connected to the wire has to
present each bit when the controller samples it. Proteus does that job.

The [narration](the-missing-chip.txt) follows two digital simulations.
The socket and the discontinued part are illustrations. The learner knows
the protocol and the constraints on the device family. It has access to
the original through a probe interface before the swap.

* **0:11** In the [SPI experiment](../../blind_swap/) the controller
  samples six million times per second during a transfer. The blue trace
  shows a captured reply. The red example deliberately moves one transition
  past the sampling edge to explain the deadline.
* **0:34** Host software probes the original, discovers a sequence of three
  commands and programs Proteus. The first unlocked read returns
  `PROTEUS!`. A second read returns padding until the device is unlocked again.
* **0:55** With the host out of the loop, the same controller accepts the
  replacement. All 3,606 transactions match. An empty socket fails.
* **1:06** Two Proteus chips run the [Mystery Exchange](../../mystery_exchange/).
  A cancellation at tick 32 stops the second trade. At tick 33 it goes
  through. The deliberately faulty client only records the first trade.

### Reproduce the two experiments

Run these commands from the repository root with fresh output directories.
The [capture script](socket.mjs) loads the saved program into the circuit
simulator, checks the bits at the controller's sampling edges and verifies
the two trading outcomes against the accounting code.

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

Each experiment writes an offline `replay.html`. Open the SPI replay to
inspect the bits of the first letter. In the trading replay, select **Swap**
and compare **Tie** with one clock late. The closing QR code opens the
[browser trading demo](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn).

## The Third Confirmation · 1:21

Three messages each say you bought 40 shares. Your account shows 80.
The [narration](third-confirmation.txt) follows one 100-share order through
two runs of the [Mystery Exchange](../../mystery_exchange/).

* **0:14** Proteus reads the replies. Host software infers the rules
  and programs the same simulated chip to stand in for the exchange.
* **0:38** A second Proteus controls when the cancellation arrives. On a
  tie, the exchange cancels the remaining 60 shares. One clock later,
  the second seller gets to sell 40 more.
* **0:52** The exchange resends the last confirmation. The three messages
  refer to trades 1, 2 and 2 again. Counting every message gives 120.
  Ignoring repeated quantities gives 40. Counting each trade once gives 80.
* **1:09** Four separate two-message tests expose four deliberate mistakes
  in the trading software. Each fails the same way against the original
  exchange and the replacement.

The [capture script](confirmations.mjs) checks the 5,589 probe replies,
loads the 261-row replacement and compares four signals over 960 sampled
clocks with Verilator. The wider simulation matched 12,890 event bytes
across 2,548 sessions. The film slows down the signals and uses synthetic
narration. Both the chip and exchange are simulated.

To reproduce the measurements from the repository root, use a fresh
`experiment` directory. For an existing run, repeat just the Node command.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -m examples.mystery_exchange demo \
  --card examples/mystery_exchange/example.json \
  --out examples/trading-floor/.local/receipts/experiment
node examples/trading-floor/film/confirmations.mjs
```

Open `experiment/replay.html` offline and select **Swap** to compare the two
timings. **Test** shows the four failing histories. The QR code in the film
opens [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn),
a shorter browser experiment with a separate set of probes.

## Can a chip copy an exchange? · 2:15

The [narration](narration.txt) follows two separate browser simulations.
The film uses the site's board model, with enlarged controls, labels and
slower timing for the explanation. The narration is synthetic.

| Time | Experiment | What to watch |
|---|---|---|
| 0:00 | [Race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race) | Two Proteus chips run different programs. Both requests arrive on tick 32. Changing the tie rule in row 15 switches the purchase from 100 shares to zero. |
| 0:41 | [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn) | The blue chip receives replies. The browser learns six responses for each of 16 states and loads the receiver with a 261-row program. |
| 1:21 | Replacement | The original goes offline. A second Proteus sends the inputs. The browser compares four signals with the recordings for 240 ticks per test, once per rule. |
| 1:45 | Fault and repair | Try Order 1 with cancellation five ticks late on the default exchange. One bit in row 201 changes 40 shares to 50. The first signal differs at tick 59. Restoring the bit restores the match. |

### Reproduce the measurements

From the repository root, run `node examples/trading-floor/film/capture.mjs`.
The [capture script](capture.mjs) uses the local WebAssembly modules and
writes samples under `examples/trading-floor/.local/film/plates/`. It checks
both policies, all 96 cases on the example exchange, and the intact, damaged
and restored replies. It needs no API key or network access.

These checks cover the example exchange and the signals shown. The device
model and test inputs are limited to this family. Selecting **New rules**
can change the quantities and tie decisions. The film uses no live orders
or physical hardware.
