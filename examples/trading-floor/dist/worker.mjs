// SPDX-License-Identifier: Apache-2.0
import { files, setup, simulate } from './engine.mjs';

const boot = Promise.all(files.map(async name => {
  const r = await fetch(new URL(name, import.meta.url));
  if (!r.ok) throw Error('Could not load ' + name);
  return new Uint8Array(await r.arrayBuffer());
})).then(setup);
boot.then(net => {
  self.postMessage({model: {kinds: net.kinds, outputs: net.outputs, count: net.count, gateCount: net.gateCount}});
}).catch(e => self.postMessage({error: e.message}));
self.onmessage = async ({data}) => {
  try {
    const net = await boot;
    const r = simulate(net, data);
    self.postMessage({id:data.id, result:r}, [r.frames.buffer,r.pins.buffer,...r.ram.map(bank=>bank.buffer)]);
  } catch (e) { self.postMessage({error:e.message}); }
};
