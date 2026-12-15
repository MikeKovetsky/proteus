# SPDX-License-Identifier: Apache-2.0
"""Bundle the renderer, licensed fonts and gate activity for offline capture."""
import base64
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WEB=HERE.parents[1]/'trading-floor/dist'
COMMON=HERE.parents[1]/'starbattle/film'


def enc(path):
    return base64.b64encode(path.read_bytes()).decode('ascii')


def bundle(work):
    def load(text):
        return json.loads((work/text).read_text())
    inputs=dict(shots=load('shots.json'),cues=load('cues.json'),capture=enc(work/'die.gz'),
                mark=enc(WEB/'mark.svg'),
                fonts=[enc(WEB/'lib'/(name+'.woff2')) for name in ('geist','geist-mono')],
                modules=[enc(WEB/'lib'/name) for name in ('three.core.min.js','three.module.min.js')],
                source=[enc(COMMON/'packages.mjs'),enc(HERE/'bench.mjs'),enc(HERE/'film.mjs')])
    html=(HERE/'renderer.html').read_text()
    licenses='\n'.join((WEB/'lib'/(key+'-LICENSE.txt')).read_text() for key in ('three','geist','geist-mono'))
    html=html.replace('@@licenses@@',licenses)
    html=html.replace('@@inputs@@',json.dumps(inputs,separators=(',',':')).replace('</','<\\/'))
    (work/'render.html').write_text(html)


if __name__=='__main__':
    bundle(Path(sys.argv[1]))
