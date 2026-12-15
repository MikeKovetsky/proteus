# SPDX-License-Identifier: Apache-2.0
"""Compare the actual web module to fresh paired RTL runs, including a fault injection."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from examples.minecraft.verify import CASES, reference
from examples.minecraft.export import assets
from bakeoff.cand_table.entry import parse_image_v2
from synth_web import compile_net

JS = """
import {readFileSync} from 'node:fs'
import {setup, simulate, files, decode} from './dist/engine.mjs'
import {scenarios, lessonResult, explainRace, describeReplies} from './dist/lessons.mjs'
import assert from 'node:assert/strict'
const net = await setup(files.map(name=>readFileSync('dist/'+name)))
// Each lesson changes one input. Check the displayed numbers against the same
// simulation that gets compared with the RTL pair below.
assert.deepEqual(scenarios.map(s => [s.policy,s.offset,s.replay]), [
  ['fill',0,false], ['cancel',0,false], ['cancel',1,false], ['cancel',1,true]
])
const seen = new Set()
for (const policy of ['fill','cancel']) {
  for (let offset=-16;offset<=16;offset++) for (const replay of [false,true]) {
    const data = simulate(net, {policy, offset, replay},offset===0)
    const {pins,match,cancel,decision,verdict,bytes,positions,ram,frames}=data
    assert.equal(decision, Math.min(match,cancel)+4)
    assert.equal(cancel-match, offset)
    const replies = describeReplies(data.events)
    assert.equal(replies[1], verdict==='FILL'?'You bought 100 shares.':'Order canceled. You bought 0 shares.')
    assert.equal(replies.filter(msg=>msg.startsWith('Copy of #4.')).length, Number(replay))
    if (replay) assert.deepEqual(data.events.at(-1).bytes, data.events[1].bytes)
    const why = explainRace(data)
    assert.ok(why.includes(offset===0?'tick '+match:Math.abs(offset)+' tick'))
    if (offset) assert.ok(why.includes(offset<0?'before':'after'))
    const step = scenarios.findIndex(s=>s.policy===policy && s.offset===offset && s.replay===replay)+1
    if (step) {
      seen.add(step)
      const [title,copy] = lessonResult(step,data)
      if (step<4) {
        assert.ok(copy.includes('tick '+match))
        if (step===1) assert.ok(copy.includes('tick '+decision))
        if (step===3) assert.ok(copy.includes('tick '+cancel))
        if (step===2) assert.equal(verdict,'CANCEL')
        else assert.equal(verdict,'FILL')
        assert.ok((title+' '+copy).includes(positions[0]+' shares'))
      } else {
        assert.deepEqual(positions,[100,0,200])
        assert.equal(data.events.filter(e=>e.seq===4 && e.type==='E').length,2)
        assert.ok(copy.includes('2 copies') && copy.includes('100 shares'))
      }
    }
    const summary=[match,cancel,decision,verdict,Buffer.from(bytes).toString('hex'), ...positions].join(' ')
    console.log(JSON.stringify([policy,offset,replay,Buffer.from(pins).toString('base64'),summary]))
    if (offset===0 && replay) {
      assert.equal(frames.length,65*2*8425)
      assert.notDeepEqual(frames.subarray(0,16850),frames.subarray(32*16850,33*16850))
      console.log(JSON.stringify(ram.map(bank=>Array.from(bank))))
      const broken=pins.slice()
      broken[190] &= 127
      assert.throws(()=>decode(broken),/framing/)
    }
  }
}
assert.equal(seen.size,4)
assert.throws(()=>simulate(net, {policy:'fill',offset:17,replay:false}))
net.images.fill=net.images.cancel
const swapped = simulate(net, {policy:'fill',offset:0,replay:false})
console.log(JSON.stringify(Buffer.from(swapped.pins).toString('base64')))
"""


def verify():
    import base64
    inputs = assets()
    for name, data in inputs.items():
        assert data == (HERE / 'dist' / (name + '.bin')).read_bytes(), 'Stale web input ' + name
    assert compile_net(inputs['circuit']) == (HERE / 'dist/chip.wasm').read_bytes()
    pins, reports = reference(inputs)
    rows = iter(subprocess.check_output(['node', '--input-type=module', '-e', JS], cwd=HERE).splitlines())
    sram = samples = 0
    for case in CASES:
        *settings, mask, report = json.loads(next(rows))
        assert tuple(settings) == case
        assert pins[case] == base64.b64decode(mask), case
        assert reports[case] == report, (case, reports[case], report)
        samples += len(pins[case])
        if case[1:] == (0, True):
            for bank, program in zip(json.loads(next(rows)), ('racer', case[0])):
                for i, (lo, hi) in enumerate(parse_image_v2(inputs[program])[1]):
                    assert (bank[i], bank[512+i]) == (lo, hi)
                    sram += 1
    bad = base64.b64decode(json.loads(next(rows)))
    assert bad == pins['cancel', 0, False]
    assert next(i for i, (a,b) in enumerate(zip(bad, pins['fill', 0, False])) if a!=b) - 814 == 36
    assert not list(rows)
    print(f'PASS {len(CASES)} schedules, {samples} pin masks, {3 * len(CASES)} positions, {sram} SRAM rows')
    print('PASS 4 guided lessons, reply descriptions, timing explanations and decision latency for every schedule')
    print('PASS incorrect venue image at +36, malformed UART stop bit and out-of-range offset detected')


if __name__ == '__main__':
    verify()
