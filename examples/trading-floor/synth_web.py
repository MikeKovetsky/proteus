# SPDX-License-Identifier: Apache-2.0
"""Compile the existing Proteus generic netlist to small straight-line WebAssembly.
Run from the root with python3 examples/trading-floor/synth_web.py after synthesis.
"""
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from examples.minecraft.export import assets, OPS  # noqa: E402

DIST = Path(__file__).resolve().parent / 'dist'
# Each wire has a byte. The spare area holds next state while RAM sees old Q.
PENDING = 16384
ZERO, ONE = b'\x41\x00', b'\x41\x01'
AND, OR, XOR, SELECT = b'\x71', b'\x72', b'\x73', b'\x1b'


def leb(i):
    """Unsigned LEB128 for section lengths and memory offsets."""
    assert i >= 0
    return bytes([i]) if i < 128 else bytes([128 | (i & 127)]) + leb(i >> 7)


def blob(data):
    return leb(len(data)) + data


def section(tag, data):
    return bytes([tag]) + blob(data)


def load(w):
    return ZERO + b'\x2d\x00' + leb(w)  # i32.load8_u


def store(w, value):
    return ZERO + value + b'\x3a\x00' + leb(w)  # i32.store8


def compile_net(circuit):
    data = iter(struct.unpack('>%dI' % (len(circuit)//4), circuit))

    def array():
        return [next(data) for _ in range(next(data))]

    gates, rising, falling, memory = (array() for _ in range(4))
    assert len(memory) == 216 and not list(data)
    return compile_logic(gates, rising, falling)


def compile_logic(gates, rising, falling):
    """Shared two-state backend for the chip and the independent exchange."""
    comb = bytearray()
    for op, y, a, b, sel in zip(*[iter(gates)]*5):
        assert max(y, a, b, sel) < PENDING
        a, b = load(a), load(b)
        expr = {'AND': a+b+AND, 'NAND': a+b+AND+ONE+XOR, 'ANDNOT': a+b+ONE+XOR+AND,
                'OR': a+b+OR, 'NOR': a+b+OR+ONE+XOR, 'ORNOT': a+b+ONE+XOR+OR,
                'XOR': a+b+XOR, 'XNOR': a+b+XOR+ONE+XOR, 'NOT': a+ONE+XOR,
                'MUX': b+a+load(sel)+SELECT}[OPS[op]]
        comb.extend(store(y, expr))
    functions = {'comb': comb}
    for name, flops in [('rise', rising), ('fall', falling)]:
        sample, commit = bytearray(), bytearray()
        for i, (q, d, rst_n, reset, enable) in enumerate(zip(*[iter(flops)]*5)):
            assert max(q, d, rst_n, enable, i) < PENDING
            value = load(d) if enable == 1 else load(d)+load(q)+load(enable)+SELECT
            sample.extend(store(PENDING+i, value+load(reset)+load(rst_n)+SELECT))
            commit.extend(store(q, load(PENDING+i)))
        functions[name] = sample
        functions[name+'Commit'] = commit
    # Single () -> () type, no imports, one linear memory per chip.
    n = leb(len(functions))
    exports = blob(b'memory') + b'\x02\x00'
    bodies = b''
    for idx, (name, code) in enumerate(functions.items()):
        exports += blob(name.encode()) + b'\x00' + leb(idx)
        bodies += blob(b'\x00' + code + b'\x0b')
    return (b'\0asm\x01\0\0\0' + section(1, b'\x01\x60\0\0') +
            section(3, n + bytes(len(functions))) + section(5, b'\x01\0\x01') +
            section(7, leb(len(functions)+1) + exports) + section(10, n + bodies))


if __name__ == '__main__':
    inputs = assets()
    for key, data in inputs.items():
        (DIST / (key + '.bin')).write_bytes(data)
    wasm = compile_net(inputs['circuit'])
    (DIST / 'chip.wasm').write_bytes(wasm)
    print('Compiled', len(wasm), 'bytes of WebAssembly')
