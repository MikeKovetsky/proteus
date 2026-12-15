# SPDX-License-Identifier: Apache-2.0
"""Build a single-file WebGL film and 3D simulator from the measured take."""
import base64
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[1] / 'trading-floor' / 'dist'


def source(name):
    return (HERE / name).read_text()


def encoded(path):
    return base64.b64encode(path.read_bytes()).decode()


def bundle(work, output):
    demo = (HERE.parent / 'demo/index.html').read_text()

    def tag(name):
        return demo.split(f'id="{name}">', 1)[1].split('</script>', 1)[0]

    parts = json.loads(tag('parts'))
    worker, end, _ = tag('worker').partition('// Rendering and simulation')
    if not end:
        raise ValueError('Expected the Star Battle worker entry point.')
    sim = worker + source('live.js')
    data = dict(shots=json.loads((work/'shots.json').read_text()), timing=json.loads((work/'timing.json').read_text()),
                mark=encoded(WEB/'mark.svg'), activity=encoded(work/'activity.gz'), mix=encoded(work/'mix.m4a'),
                modules=[encoded(WEB/'lib'/('three.'+key+'.min.js')) for key in ('core','module')],
                fonts=[encoded(WEB/'lib'/(key+'.woff2')) for key in ('geist','geist-mono')],
                payload=parts, worker=sim)
    for file in ('packages','film'):
        data[file]=source(file+'.mjs')
    if len(data['shots']['outputs']) != 8425:
        raise ValueError('Capture the netlist outputs before making the player.')
    if data['shots']['program'] != parts['program']['digest']:
        raise ValueError('The film and live player use different programs.')
    licenses='\n'.join((WEB/'lib'/(key+'-LICENSE.txt')).read_text() for key in ('three','geist','geist-mono'))
    html = source('player.html').replace('@@licenses@@',licenses)
    html = html.replace('@@data@@',json.dumps(data,separators=(',',':')).replace('</','<\\/'))
    output.write_text(html)
    print('Offline player',len(html),'characters')


if __name__=='__main__':
    bundle(Path(sys.argv[1]),Path(sys.argv[2]))
