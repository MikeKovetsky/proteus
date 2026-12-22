# Experiments you can open offline

These self-contained HTML files let you inspect three recorded Proteus
experiments. Download a file and open it locally in a browser. No
installation, web server, or trading connection is needed, because each file
bundles its own data, styles, and scripts. The controls switch between pre-recorded runs; if you
want to test a different device or timing policy, follow the experiment
guides linked in the table.

| Open a capture | Try this first | Reproduce it |
|---|---|---|
| [The Stand-In](../../examples/trading-floor/dist/swap-pins.html) | Choose **After unlock** to see `JANE ST.`, then flip a bit to change the first letter. | [Film card and test](../../examples/blind_swap/film/) |
| [Mystery Exchange](mystery-exchange.html) | In **Swap**, press **Tie**. In **Test**, compare two fills with a replay. In **Qubx**, reverse the notification order. | [Experiment and private cards](../../examples/mystery_exchange/) |
| [Blind SPI swap](blind-swap.html) | Choose **After unlock**, select a byte, then **Flip 1 SRAM bit**. Look for the first differing sample. | [Experiment and independent controller](../../examples/blind_swap/) |

## How these copies were made

The Stand-In film has its own [capture and comparison steps](../../examples/blind_swap/film/#check-the-experiment).
The other two files are public-card RTL captures recorded on 2026-12-12. You
can regenerate them into fresh directories from the repository root with the
OSS CAD Suite active; note that the Mystery Exchange Qubx panel also needs
the [separate Qubx 5.9.0 environment](../../examples/mystery_exchange/#offline-qubx)
that sets `qubx_env` (skip the last command if you only want the replay
without that panel):

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
run=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/example.json --exhaustive --out "$run/spi"
python3 -m examples.mystery_exchange demo --card examples/mystery_exchange/example.json --out "$run/venue"
python3 -m examples.mystery_exchange replay "$run/venue"
"$qubx_env/venv/bin/python" -m examples.mystery_exchange qubx "$run/venue"
```

Open `"$run/spi/replay.html"` and `"$run/venue/replay.html"` to inspect the
fresh captures. For this revision, the SPI program SHA-256 begins with
`fba48a75e908` and the exchange receipt SHA-256 begins with `742c6ba6bc35`
(the full digests appear in the command output). Each output folder also
saves the compiled binary, learned model, revealed settings, and evidence for
a fresh comparison. A saved HTML visualization on its own cannot
authenticate a run.
