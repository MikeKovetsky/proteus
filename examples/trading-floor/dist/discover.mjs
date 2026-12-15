// SPDX-License-Identifier: Apache-2.0
// This is the entire interface to discovery: reset, apply an input, read a byte.
// No order decoder, venue parameters, program layout or expected replies.
const alphabet = [0,1,2,3,4,5];

export function discover(query, onState=()=>{}) {
  const paths = [], signatures = [], ids = new Map(), rows = [];
  function identify(prefix) {
    // For this particular family the next six replies distinguish every state.
    // A more general device can require longer distinguishing suffixes.
    const signature = alphabet.map(a => query([...prefix,a]));
    const key = signature.join(',');
    if (!ids.has(key)) {
      if (ids.size >= 16) throw Error('This exchange needs more than 16 states.');
      ids.set(key,paths.length);
      signatures.push(signature);
      paths.push(prefix);
    }
    return ids.get(key);
  }
  identify([]);
  for (let q=0; q<paths.length; q++) {
    const row = alphabet.map(a => [identify([...paths[q],a]), signatures[q][a]]);
    rows.push(row);
    onState(q, paths[q], row);
  }
  if (rows.length !== 16) throw Error('The probe could not distinguish all 16 states.');
  return {rows, paths};
}

export function assemble(layout,rows) {
  if (rows.length!==16 || rows.some(row=>row.length!==6)) throw Error('Incomplete learning result.');
  const image = Uint8Array.from(layout.program.match(/../g), b=>parseInt(b,16));
  const view = new DataView(image.buffer);
  if(layout.header+layout.rows*8!==image.length)throw Error('Bad program template.');
  rows.flat().forEach(([next,reply],index)=>{
    const pos=layout.header+8*layout.slots[index];
    if(!Number.isInteger(next)||next<0||next>=16||!Number.isInteger(reply)||reply<0||reply>255||
       (view.getUint16(pos,true)&511)||view.getUint16(pos+4,true))
      throw Error('Invalid transition or occupied program slot.');
    view.setUint16(pos,view.getUint16(pos,true)|layout.destinations[next],true);
    view.setUint16(pos+4,reply,true);
  });
  return image;
}
