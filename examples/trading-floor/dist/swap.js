// SPDX-License-Identifier: Apache-2.0
// The byte arrays and transcript come from the film's verified capture.
const get = id => document.getElementById(id);
const menu = get('menu');
const nav = get('nav');
function setMenu(open) {
  nav.classList.toggle('open', open);
  menu.setAttribute('aria-expanded', String(open));
  menu.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
}
menu.addEventListener('click', () => setMenu(!nav.classList.contains('open')));
document.addEventListener('click', event => {
  if (!menu.contains(event.target) && nav.classList.contains('open')) setMenu(false);
});

// Project the artwork onto the four corners of the illustrated package lid.
// The lid uses a 1000 × 1000 coordinate space within the 1536px wide photo.
const art = document.querySelector('.art');
const cap = art.querySelector('.cap');
function positionLid() {
  const s = art.getBoundingClientRect().width / 1536;
  if (!s) return;
  const [[x0,y0],[x1,y1],[x2,y2],[x3,y3]] = [[665,72],[1325,232],[1006,679],[279,477]];
  const dx1 = x1-x2, dx2 = x3-x2, dx3 = x0-x1+x2-x3;
  const dy1 = y1-y2, dy2 = y3-y2, dy3 = y0-y1+y2-y3;
  const det = dx1*dy2 - dx2*dy1;
  const g = (dx3*dy2 - dx2*dy3) / det;
  const h = (dx1*dy3 - dx3*dy1) / det;
  const q = s / 1000;
  const matrix = [
    (x1-x0+g*x1)*q, (y1-y0+g*y1)*q, 0, g/1000,
    (x3-x0+h*x3)*q, (y3-y0+h*y3)*q, 0, h/1000,
    0, 0, 1, 0, x0*s, y0*s, 0, 1
  ];
  cap.style.transform = 'matrix3d(' + matrix.join(',') + ')';
  cap.classList.add('ready');
}
positionLid();
new ResizeObserver(positionLid).observe(art);

function addSvg(parent, tag, attrs) {
  const shape = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key,value] of Object.entries(attrs)) shape.setAttribute(key, value);
  parent.append(shape);
}
// Decorative bond wires around the separately rendered routed layout.
function drawBonds() {
  const bonds = get('bonds');
  for (const side of [0, 1]) {
    const y = side ? 960 : 40, end = side ? 654 : 346;
    const x = side ? 960 : 40, edge = side ? 875 : 125;
    for (let i = 0; i < 24; ++i) {
      const position = 60 + i * 880 / 23;
      const colour = i % 3 ? '#e3ac67' : '#fed18a';
      addSvg(bonds, 'rect', {x:position-8, y:y-13, width:16, height:26, fill:colour});
      addSvg(bonds, 'path', {
        d:'M' + position + ' ' + y + ' Q' + position + ' ' + (y+end)/2 + ' ' + (151+i*698/23) + ' ' + end,
        stroke:colour, 'stroke-width':2.5
      });
      if (i % 2) continue;
      addSvg(bonds, 'rect', {x:x-13, y:position, width:26, height:16, fill:colour});
      addSvg(bonds, 'path', {
        d:'M' + x + ' ' + (position+8) + ' L' + edge + ' ' + (368+i*12),
        stroke:colour, 'stroke-width':2.5
      });
    }
  }
}
const layout = 'layout-8f57404.webp';
const inspector = get('inspector');
const imageBox = document.querySelector('.layout-image');
function showDie(enabled) {
  if (enabled && !get('die-small').hasAttribute('src')) {
    drawBonds();
    get('die-small').src = layout;
  }
  document.querySelector('.product').classList.toggle('reveal', enabled);
  cap.setAttribute('aria-label', enabled ? 'Show the package' : 'Reveal the die layout');
  get('package-mode').setAttribute('aria-pressed', String(!enabled));
  get('die-mode').setAttribute('aria-pressed', String(enabled));
}
cap.addEventListener('click', () => showDie(get('die-mode').getAttribute('aria-pressed') !== 'true'));
get('package-mode').addEventListener('click', () => showDie(false));
get('die-mode').addEventListener('click', () => showDie(true));
get('enlarge').addEventListener('click', () => {
  get('layout-full').src = layout;
  inspector.showModal();
});
get('close-layout').addEventListener('click', () => inspector.close());
inspector.addEventListener('click', event => {
  if (event.target === inspector) {
    const rect = inspector.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) inspector.close();
  }
});

// The 3D viewer loads only when asked. It needs far more memory than the page.
function open3D() {
  const view = get('chip-view');
  if (view.classList.contains('live')) return;
  const frame = document.createElement('iframe');
  frame.title = '3D view of the routed Proteus layout';
  frame.src = 'chip.html';
  view.classList.add('live');
  view.replaceChildren(frame);
}
get('load-3d').addEventListener('click', open3D);
get('open-3d').addEventListener('click', open3D);

function setZoom(zoomed, x = .5, y = .5) {
  imageBox.classList.toggle('zoomed', zoomed);
  get('zoom').setAttribute('aria-pressed', String(zoomed));
  get('zoom').textContent = zoomed ? 'Zoom out' : 'Zoom in';
  if (zoomed) {
    imageBox.scrollLeft = imageBox.scrollWidth * x - imageBox.clientWidth / 2;
    imageBox.scrollTop = imageBox.scrollHeight * y - imageBox.clientHeight / 2;
  }
}
get('zoom').addEventListener('click', () => setZoom(!imageBox.classList.contains('zoomed')));
get('layout-full').addEventListener('click', event => {
  const img = event.currentTarget;
  setZoom(!imageBox.classList.contains('zoomed'), event.offsetX/img.width, event.offsetY/img.height);
});
inspector.addEventListener('close', () => setZoom(false));

// Diagram on the Learn & Replace link.
for (let i = 0; i < 64; i++) {
  const col = i % 8;
  addSvg(get('table'), 'rect', {
    x:194 + col*17, y:8 + Math.floor(i/8)*17, width:13, height:13, rx:2,
    fill:col < 4 ? '#ff873c' : '#76d8ff', opacity:[.29,.94,.5,.15,.75][(i*i+3*i+col)%5]
  });
}

const video = document.querySelector('video');
const play = get('play');
const hero = document.querySelector('.hero');
function closeFilm() {
  video.pause();
  get('film').hidden = true;
  hero.hidden = false;
  play.focus({preventScroll:true});
}
video.addEventListener('error', () => { get('missing').hidden = false; });
play.addEventListener('click', () => {
  hero.hidden = true;
  get('film').hidden = false;
  window.scrollTo({top:0, behavior:'instant'});
  get('exit-film').focus({preventScroll:true});
  video.play().catch(() => { if (video.error) get('missing').hidden = false; });
});
get('exit-film').addEventListener('click', closeFilm);
document.querySelectorAll('a[href="#overview"]').forEach(link => {
  link.addEventListener('click', () => { if (hero.hidden) closeFilm(); });
});
new IntersectionObserver(([entry]) => {
  if (!entry.isIntersecting) video.pause();
}).observe(video);
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape' || inspector.open || document.fullscreenElement) return;
  if (nav.classList.contains('open')) {
    setMenu(false);
    menu.focus();
  } else if (hero.hidden) closeFilm();
});
for (const text of standIn.script) {
  const paragraph = document.createElement('p');
  paragraph.textContent = text;
  get('transcript').append(paragraph);
}

function showMessage(id, bytes) {
  const text = String.fromCharCode(...bytes);
  const field = get(id);
  field.setAttribute('aria-label', text);
  field.replaceChildren(...bytes.map((byte, i) => {
    const letter = document.createElement('span');
    letter.setAttribute('aria-hidden', 'true');
    letter.textContent = text[i];
    if (byte !== standIn.original[i]) letter.className = 'diff';
    return letter;
  }));
}

let changed = false;
const teach = get('teach');
let taught = false;
function showPair() {
  const {rows, flagged, states, quiet} = window.BESIDE;
  const table = document.querySelector('.talk');
  get('talk').replaceChildren(...rows.map(([sent, original, first, second], n) => {
    const copy = taught ? second : first;
    const row = document.createElement('tr');
    row.style.setProperty('--n', n);
    if (n + 1 === flagged) row.className = taught ? 'fixed' : 'wrong';
    const cell = (bytes, mark) => {
      const td = document.createElement('td');
      bytes.forEach((byte, i) => {
        const part = document.createElement(mark(byte, i));
        part.textContent = byte;
        td.append(part, i < bytes.length - 1 ? ' ' : '');
      });
      return td;
    };
    row.append(cell([String(n + 1)], () => 'span'), cell(sent, (byte, i) => i ? 'i' : 'span'),
      cell(original, () => 'span'), cell(copy, (byte, i) => byte === original[i] ? 'span' : 'b'));
    return row;
  }));
  table.classList.remove('run');
  void table.offsetWidth;
  table.classList.add('run');
  get('pair').classList.toggle('taught', taught);
  get('caught').textContent = taught ? 'No difference' : `Caught in transaction ${flagged}`;
  get('lesson').textContent = taught
    ? `The software asked about that conversation and rebuilt the program. It grew from ${states[0]} states to ${states[1]}. The new copy agreed for ${quiet.toLocaleString('en-US')} transactions, and a full check found no state where it differs.`
    : 'Five commands in the right order open a hidden page. The original answers 00 09. The copy would have said FF FF. The controller never saw that, because the copy isn’t on the bus.';
  teach.textContent = taught ? 'Show the first copy' : 'Correct the copy';
}
teach.addEventListener('click', () => { taught = !taught; showPair(); });
showPair();
teach.disabled = false;

const change = get('change');
function selectCapture() {
  const bytes = changed ? standIn.damaged : standIn.clone;
  const pos = bytes.findIndex((byte, i) => byte !== standIn.original[i]);
  const clean = pos === -1;
  showMessage('copy', bytes);
  get('signal').replaceChildren(...Array.from({length:8}, (_, i) => {
    const bit = document.createElement('span');
    const mask = 1 << (7 - i);
    bit.textContent = bytes[0] & mask ? '1' : '0';
    bit.classList.toggle('high', !!(bytes[0] & mask));
    bit.classList.toggle('flipped', !!((bytes[0] ^ standIn.original[0]) & mask));
    return bit;
  }));
  get('try').classList.toggle('changed', !clean);
  get('verdict').textContent = clean
    ? standIn.count.toLocaleString('en-US') + ' transactions matched.'
    : 'The controller caught it on transaction 5.';
  get('reason').textContent = clean
    ? 'The controller sampled every bit on time. Now try the same test with one memory bit flipped.'
    : 'Changing one bit in row 73 turned ' + String.fromCharCode(standIn.original[pos])
      + ' into ' + String.fromCharCode(bytes[pos]) + '. The last bit of that letter went from 0 to 1.';
  get('pins').hash = clean ? '' : 'fault';
  change.textContent = clean ? 'Flip one bit in Proteus' : 'Restore the bit';
}
showMessage('original', standIn.original);
selectCapture();
change.disabled = false;
change.addEventListener('click', () => { changed = !changed; selectCapture(); });
