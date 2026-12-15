// SPDX-License-Identifier: Apache-2.0
// The byte arrays and transcript come from the film's verified capture.
const get = id => document.getElementById(id);
const video = document.querySelector('video');
const play = get('play');
play.hidden = false;
video.controls = false;
function begin() {
  play.hidden = true;
  video.controls = true;
}
function unavailable() {
  get('missing').hidden = false;
  begin();
}
video.addEventListener('play', begin);
video.addEventListener('error', unavailable);
play.addEventListener('click', () => {
  begin();
  video.play().catch(() => { if (video.error) unavailable(); });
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
const change = get('change');
function selectCapture() {
  const bytes = changed ? standIn.damaged : standIn.clone;
  const pos = bytes.findIndex((byte, i) => byte !== standIn.original[i]);
  const clean = pos === -1;
  showMessage('copy', bytes);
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
