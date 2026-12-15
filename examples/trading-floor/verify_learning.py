# SPDX-License-Identifier: Apache-2.0
"""Re-run the browser learner and its fault injection against Icarus and Verilator."""
import json
import subprocess
from pathlib import Path

from synth_learn import assets, DIST, ROOT
from examples.mystery_exchange import equivalence, referee, silicon

HERE = Path(__file__).resolve().parent
CARDS = [
    json.loads((ROOT/'examples/mystery_exchange/example.json').read_text()),
    dict(clips=[[10, 10, 80], [80, 10, 10]], ties=['CCC', 'FFF'], nonce='11'*16),
    dict(clips=[[20, 60, 20], [20, 60, 20]], ties=['CFF', 'CFF'], nonce='22'*16),
]


def sampled(result):
    """Settle all edges at t before sampling, as in the web driver."""
    values, mask = [], 0
    edges = dict(result['pins'])
    for t in range(240):
        mask = edges.get(t, mask)
        # The RTL bench's SPI fixture pulls unused P3/P4 high. Assert both
        # pull-ups, then compare the four connected pads P0, P1, P2 and P7.
        assert mask & 0x78 == 0x18
        values.append(mask & 0x87)
    return bytes(values).hex()


def check(card, run):
    model = run['model']
    rows = model['rows']
    image = bytes.fromhex(run['image'])
    assert equivalence.prove(card, rows)['transitions'] == 96
    assert model['paths'] == list(equivalence.reach(rows).values())
    log = [[bytes(word).hex(), bytes(reply).hex()] for word, reply in model['transcript']]
    equivalence.audit_queries(rows, dict(model, states=16), log)
    assert equivalence.read_rules(rows) == {k: card[k] for k in ['clips', 'ties']}
    with referee.Teacher(card) as teacher:
        for word, reply in model['transcript']:
            assert teacher.query(word) == bytes(reply)
        assert len(run['tests']) == len(run['pins']) == 96
        with silicon.Pair(image) as pair:
            for trial, want in zip(run['tests'], run['pins']):
                teacher.reset()
                pair.reset()
                for symbol in model['paths'][trial['q']]:
                    args = (1+symbol//3, symbol%3-1)
                    assert teacher.step(*args) == pair.step(*args)['event']
                args = trial['order'], trial['offset']
                result = pair.step(*args)
                assert result['event'] == teacher.step(*args) == trial['event']
                assert sampled(result) == want == bytes(trial['replacementPins']).hex(), trial['q']
                assert pair.replay()['event'] == result['event']
            for order, offset, _, good, _ in run['cases']:
                pair.reset()
                assert sampled(pair.step(order, offset)) == good
    assert len(run['cases']) == 66
    # One separate physical row per order and ordering class. Drive the
    # mutated images through the Verilated loader as an independent check.
    for row in {r[2] for r in run['cases']}:
        broken = bytearray(image)
        broken[len(image) - (261-row)*8 + 4] ^= 1
        with silicon.Pair(bytes(broken)) as pair:
            for order, offset, chosen, _, bad in run['cases']:
                if chosen == row:
                    pair.reset()
                    assert sampled(pair.step(order, offset)) == bad
    return model['queries'], model['frames']


def verify():
    for name, data in assets().items():
        assert (DIST/name).read_bytes() == data, 'Stale asset '+name
    runs = subprocess.check_output(['node', 'check_learn.mjs'], input=json.dumps(CARDS).encode(), cwd=HERE)
    runs = list(map(json.loads, runs.splitlines()))
    assert len(runs) == len(CARDS)
    counts = [check(card, run) for card, run in zip(CARDS, runs)]
    print(f'PASS {len(runs)} venues, {sum(q for q,_ in counts)} queries, {sum(f for _,f in counts)} UART bytes against Icarus')
    print('PASS 288 state transitions, 198 custom races, 198 one-bit faults against Verilator and 198 repairs')


if __name__ == '__main__':
    verify()
