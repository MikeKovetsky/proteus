// SPDX-License-Identifier: Apache-2.0
// Pure two-state simulation. No scene or browser dependencies.
export const files = ['chip.wasm', 'circuit.bin', 'racer.bin', 'fill.bin', 'cancel.bin'];
export const ops = ['AND', 'NAND', 'AND NOT', 'OR', 'NOR', 'OR NOT', 'XOR', 'XNOR', 'NOT', 'MUX'];
export const BEFORE = 814, AFTER = 3126, FRAME_END = 64;

export function parseCircuit(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length);
  let pos = 0;
  function word() { const n = view.getUint32(pos); pos += 4; return n; }
  function array() { return Uint16Array.from({length: word()}, word); }
  const gates = array(), rise = array(), fall = array(), ports = array();
  if (pos !== bytes.length || ports.length !== 216) throw Error('Unsupported circuit.');
  const count = (gates.length + rise.length + fall.length) / 5;
  const outputs = new Uint16Array(count), kinds = new Uint8Array(count);
  let i = 0;
  for (let j = 0; j < gates.length; j += 5) {
    kinds[i] = gates[j]; outputs[i++] = gates[j+1];
  }
  for (const bank of [rise, fall]) for (let j = 0; j < bank.length; j += 5) {
    kinds[i] = bank === rise ? 10 : 11; outputs[i++] = bank[j];
  }
  return {outputs, kinds, ports, count, gateCount: gates.length / 5};
}

export class Chip {
  constructor(net) {
    this.vm = new WebAssembly.Instance(net.module).exports;
    this.w = new Uint8Array(this.vm.memory.buffer, 0, 16384);
    this.w[1] = this.w[42] = 1;
    this.ports = net.ports;
    this.sram = new Uint32Array(1024);
    this.wr = this.levels = 0;
    this.ui = 32;
  }
  read(ports, start, width) {
    let v = 0;
    for (let i = 0; i < width; i++) v |= this.w[ports[start+i]] << i;
    return v;
  }
  ram(base) {
    const p = this.ports, w = this.w;
    if (!w[p[base]]) return;
    const a = this.read(p, base+3, 9) + (base ? 512 : 0);
    if (w[p[base+2]]) {
      const data = this.read(p, base+12, 32), mask = this.read(p, base+44, 32);
      this.sram[a] = (this.sram[a] & ~mask) | (data & mask);
    }
    if (w[p[base+1]]) for (let i = 0; i < 32; i++) w[p[base+76+i]] = (this.sram[a] >>> i) & 1;
  }
  byte(start) {
    let n = 0;
    for (let i = 0; i < 8; i++) n |= this.w[start+i] << i;
    return n;
  }
  drive(start, byte) {
    for (let i = 0; i < 8; i++) this.w[start+i] = (byte >>> i) & 1;
  }
  clock(input) {
    const m = this.vm;
    this.drive(2, this.ui);
    this.drive(18, input | this.levels);
    m.comb();
    m.rise();
    this.ram(0); this.ram(108);
    m.riseCommit();
    m.comb();
    this.oe = this.byte(34);
    this.levels = this.byte(26) & this.oe;
    this.host = this.byte(10);
    this.drive(18, input | this.levels);
    m.fall(); m.fallCommit();
    return this.levels;
  }
  send(byte, mode, pulse) {
    for (let shift = 0; shift < 8; shift += 4) {
      this.ui = this.wr | mode | ((byte >> shift) & 15);
      pulse();
      this.wr ^= 64;
      this.ui ^= 64;
      for (let i = 0; i < 4; i++) pulse();
    }
  }
  load(image, idle=0, progress=null) {
    const pulse = () => this.clock(idle);
    for (const resetN of [0,1]) {
      this.w[44] = resetN;
      for (let i = 0; i < 12; i++) pulse();
    }
    let sent = 0;
    for (const byte of image) {
      this.send(byte, 32, pulse);
      if (progress) progress(++sent);
    }
    for (let i = 0; i < 600; i++) pulse();
    if ((this.host & 192) !== 64) throw Error('Program load failed.');
  }
}

// Sample P7 in the middle of each 8N1 bit. A four-byte event starts with its sequence.
export function decode(pins) {
  const events = [], bytes = [];
  let byteStart, frame = [];
  for (let i = 0; i < pins.length; i++) {
    if ((pins[i] & 128) || (i && !(pins[i-1] & 128))) continue;
    if (pins[i+10] & 128) continue;
    if (!(pins[i+190] & 128)) throw Error('UART framing error.');
    let value = 0;
    for (let k = 0; k < 8; k++) value |= (pins[i+30+20*k] >>> 7) << k;
    if (!frame.length) byteStart = i-BEFORE;
    frame.push(value); bytes.push(value);
    if (frame.length === 4) {
      events.push({seq: frame[0], type: String.fromCharCode(frame[1]), order: frame[2],
        qty: frame[3], at: byteStart, bytes: frame});
      frame = [];
    }
    i += 190;
  }
  if (frame.length || events.length < 2) throw Error('Incomplete data on P7.');
  const seen = new Set(), positions = [0,0,0];
  for (const {seq, order, type, qty} of events) {
    const id = order * 256 + seq;
    if (type !== 'E') continue;
    if (!seen.has(id)) positions[0] += qty;
    if (seq !== 4) positions[1] += qty;
    positions[2] += qty;
    seen.add(id);
  }
  const at = mask => {
    const i = pins.findIndex((v, t) => t >= BEFORE && (v & mask) && !(pins[t-1] & mask));
    return i < 0 ? null : i - BEFORE;
  };
  const fill = at(8), cancel = at(16);
  if ((fill === null) === (cancel === null) || positions[0] !== (fill === null ? 0 : 100))
    throw Error('Event and verdict pins disagree.');
  return {events, bytes, positions, match: at(1), cancel: at(2), decision: fill ?? cancel,
    verdict: fill === null ? 'CANCEL' : 'FILL'};
}

export async function setup([wasm, circuit, racer, fill, cancel]) {
  const module = await WebAssembly.compile(wasm);
  return {...parseCircuit(circuit), module, images: {racer, fill, cancel}};
}

export function simulate(net, {policy, offset, replay}, capture = true) {
  if (!Number.isInteger(offset) || offset < -16 || offset > 16 || !['fill','cancel'].includes(policy)
      || typeof replay !== 'boolean') throw Error('Invalid race settings.');
  const venue = new Chip(net), racer = new Chip(net);
  venue.load(net.images[policy]); racer.load(net.images.racer);
  const samples = new Uint8Array(56+1500+AFTER);
  let n = 0;
  // Capture both settled outputs before applying either to the opposite chip.
  function pulse() {
    const req = racer.levels & 3, armed = venue.levels & 4;
    samples[n++] = venue.clock(req) | racer.clock(armed);
    if (venue.oe !== 156 || racer.oe !== 3 || (venue.host & 192) !== 64 || (racer.host & 192) !== 64)
      throw Error('Unexpected state on the host link.');
  }
  racer.send(offset+16, 0, pulse);
  for (let i = 0; i < 16; i++) pulse();
  for (const byte of [replay ? 82 : 79, 7, 100]) venue.send(byte, 0, pulse);
  do {
    pulse();
    if (n >= 1556) throw Error('Venue did not arm.');
  } while (!(venue.levels & 4));
  const arm = n - 1;
  if (arm < BEFORE) throw Error('Missing trace prefix.');
  const frames = capture ? new Uint8Array((FRAME_END+1)*2*net.count) : null;
  let j = 0;
  for (let t = 0; t <= AFTER; t++) {
    if (t > 0) pulse();
    if (frames && t <= FRAME_END) {
      for (const chip of [racer, venue]) {
        for (const wire of net.outputs) frames[j++] = chip.w[wire];
      }
    }
  }
  const pins = samples.slice(arm-BEFORE, n);
  return {...decode(pins), pins, frames, ram: [racer.sram,venue.sram], policy, offset, replay};
}
