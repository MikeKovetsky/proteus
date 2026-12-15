# Experiments you can open offline

Download an HTML file and open it locally. Each contains its own data,
styles and scripts. No installation, server or trading connection is needed.
The controls select pre-recorded runs. To test a different device or timing
policy, use the experiment guides.

| Open a capture | Try this first | Reproduce it |
|---|---|---|
| [The Stand-In](../../examples/trading-floor/dist/swap-pins.html) | Choose **After unlock** to see `JANE ST.`, then flip a bit to change the first letter. | [Film card and test](../../examples/blind_swap/film/) |
| [Mystery Exchange](mystery-exchange.html) | In **Swap**, press **Tie**. In **Test**, compare two fills with a replay. In **Qubx**, reverse the notification order. | [Experiment and private cards](../../examples/mystery_exchange/) |
| [Blind SPI swap](blind-swap.html) | Choose **After unlock**, select a byte, then **Flip 1 SRAM bit**. Look for the first differing sample. | [Experiment and independent controller](../../examples/blind_swap/) |

## How these copies were made

The film has its own [capture and comparison steps](../../examples/blind_swap/film/#check-the-experiment).
The remaining two files are public-card RTL captures from 2026-12-12. To rebuild them
in fresh directories, run from the repository root with the OSS CAD Suite.
The exchange account panel additionally needs the [separate Qubx 5.9.0
environment](../../examples/mystery_exchange/#offline-qubx), which defines
`qubx_env`. Omit the final command for a replay without that panel.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
run=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/example.json --exhaustive --out "$run/spi"
python3 -m examples.mystery_exchange demo --card examples/mystery_exchange/example.json --out "$run/venue"
python3 -m examples.mystery_exchange replay "$run/venue"
"$qubx_env/venv/bin/python" -m examples.mystery_exchange qubx "$run/venue"
```

Inspect `"$run/spi/replay.html"` and `"$run/venue/replay.html"`. For this
revision the SPI program SHA-256 starts with `fba48a75e908` and the exchange
receipt SHA-256 starts with `742c6ba6bc35`. The full digests appear in the
run output. Each run directory also contains the binary, learned model,
revealed settings and evidence for a fresh comparison. A saved visualization
alone cannot authenticate a run.
