# Power-up state

The chip behaves the same after a reset whatever its flip-flops and SRAMs held at power-up. The
argument has two parts.

**The flip-flops.** All 2,110 register bits are functions of the inputs alone once reset has been
held for ten clocks, whatever they held before. From then on two chips with the same inputs stay in
the same state for ever. [powerup-check](https://github.com/matthiasgoergens/powerup-check) shows
this from `info.yaml`, with the SRAMs' read data taken to be the same in both chips:

```
python3 powerup_check.py --tt-project . --work /tmp/power-up
```

**The SRAMs.** Their contents are arbitrary at power-up, and reset does not touch them. `loader.sby`
proves that the machines start only after every one of the 4,096 bytes of the state table has been
written since the last reset, for every image, every timing of the loader's bytes and every state
at power-up. The proof has no depth limit: it is one-step induction on the four assertions in
`loader.sv`. The machines ignore the SRAM outputs until `q_valid`, which rises with the first entry
read after loading, so nothing an SRAM held at power-up is ever used.

Three faults planted in the loader each make the proof fail: zeros that stop one entry early, an
empty image that skips the zeros, and a byte mask in the wrong place.

What this does not cover: the netlist (it is about the RTL), and an SRAM or flip-flop that misbehaves.
