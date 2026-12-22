// SPDX-License-Identifier: Apache-2.0
// Draws the boxes in chip-data.js with WebGL 2. Redraws only when the view changes.
"use strict";
const GROUPS = {
  sram:  { label: "Memory",         color: "#8f7fd6" },
  regs:  { label: "Registers",      color: "#f0b35a" },
  logic: { label: "Logic cells",    color: "#cf6b5c" },
  bufs:  { label: "Buffers", color: "#7f9a6a" },
  m2:    { label: "Metal 2 wires", color: "#4f86e0" },
  m3:    { label: "Metal 3 wires", color: "#7fd0d8" },
  m4:    { label: "Metal 4 wires", color: "#ececef" },
  power: { label: "Power lines",    color: "#b59a74", hidden: true },
  base:  { label: "", color: "#26262a" }
};
// Counts only where one box is one part. A wire can be several boxes.
const COUNTED = { sram: 2, regs: 0, logic: 0, bufs: 0 };
const $ = id => document.getElementById(id);
const canvas = $("view"), statusEl = $("status");
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const HOME = { yaw: -0.5, pitch: 0.85 };
const cam = { x: 862, y: 355, dist: 2400, yaw: HOME.yaw, pitch: HOME.pitch };
const FOV = 0.6;
let gl, prog, loc, layers = [], queued = false, anim = 0;

const VS = `#version 300 es
precision highp float;
layout(location=0) in vec4 box;          // x, y, width, height in layout steps
uniform mat4 mvp; uniform vec3 eye; uniform vec2 z; uniform vec3 color, ground;
uniform float um, pixel;                 // microns per step, screen size of a pixel at distance 1
out vec3 shade;
const vec2 Q[6] = vec2[6](vec2(0,0), vec2(1,0), vec2(1,1), vec2(0,0), vec2(1,1), vec2(0,1));
void main() {
  vec2 lo = box.xy * um, size = box.zw * um, mid = lo + size * .5;
  float px = pixel * distance(eye, vec3(mid, z.y));
  // Wires thinner than a pixel are drawn one pixel wide and faded to match.
  vec2 wide = max(size, vec2(px));
  float cover = clamp((size.x / wide.x) * (size.y / wide.y), 0., 1.);
  lo = mid - wide * .5;
  int face = gl_VertexID / 6; vec2 q = Q[gl_VertexID % 6]; vec3 p; float light;
  if (face == 0)      { p = vec3(q, 1.); light = 1.; }
  else if (face == 1) { p = vec3(eye.x > mid.x ? 1. : 0., q); light = .62; }
  else                { p = vec3(q.x, eye.y > mid.y ? 1. : 0., q.y); light = .44; }
  shade = mix(ground, color * light, .62 + .38 * cover);
  gl_Position = mvp * vec4(lo + p.xy * wide, mix(z.x, z.y, p.z), 1.);
}`;
const FS = `#version 300 es
precision mediump float; in vec3 shade; out vec4 o; void main() { o = vec4(shade, 1.); }`;

function setup() {
  gl = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "low-power" });
  if (!gl) throw new Error("This browser has no WebGL 2, which the 3D view needs.");
  const shader = (type, src) => {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || "The 3D view could not start.");
    return s;
  };
  prog = gl.createProgram();
  gl.attachShader(prog, shader(gl.VERTEX_SHADER, VS));
  gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, FS));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  loc = {};
  for (const n of ["mvp", "eye", "z", "color", "ground", "um", "pixel"]) loc[n] = gl.getUniformLocation(prog, n);
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(...rgb("#070708"), 1);
}

function addLayer(rec) {
  const raw = atob(rec.boxes), bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, bytes, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 4, gl.UNSIGNED_SHORT, false, 8, 0);
  gl.vertexAttribDivisor(0, 1);
  layers.push({ vao, group: rec.group, count: rec.count, z0: rec.z0, z1: rec.z1, um: rec.um, color: rgb(GROUPS[rec.group].color) });
}

/* Camera: looks at (x, y) on the chip from dist, z up. */
function pose() {
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch), cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw);
  const back = [sy * cp, -cy * cp, sp], right = [cy, sy, 0], up = [-sy * sp, cy * sp, cp];
  return { back, right, up, eye: [cam.x + back[0] * cam.dist, cam.y + back[1] * cam.dist, back[2] * cam.dist] };
}
function matrix(p, aspect) {
  const f = 1 / Math.tan(FOV / 2), near = cam.dist * 0.05, far = cam.dist + 4000;
  const dot = v => -(v[0] * p.eye[0] + v[1] * p.eye[1] + v[2] * p.eye[2]);
  const a = (far + near) / (near - far), b = 2 * far * near / (near - far), m = new Float32Array(16);
  for (let i = 0; i < 3; i++) {
    m[i * 4] = p.right[i] * f / aspect; m[i * 4 + 1] = p.up[i] * f; m[i * 4 + 2] = p.back[i] * a; m[i * 4 + 3] = -p.back[i];
  }
  m[12] = dot(p.right) * f / aspect; m[13] = dot(p.up) * f; m[14] = dot(p.back) * a + b; m[15] = -dot(p.back);
  return m;
}
function draw() {
  queued = false;
  if (!gl || gl.isContextLost()) return;
  const dpr = Math.min(devicePixelRatio || 1, 2);
  const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  gl.viewport(0, 0, w, h);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const p = pose(), k = +$("height").value;
  gl.uniformMatrix4fv(loc.mvp, false, matrix(p, w / h));
  gl.uniform3fv(loc.eye, p.eye);
  gl.uniform3fv(loc.ground, rgb("#19191b"));
  gl.uniform1f(loc.pixel, 2 * Math.tan(FOV / 2) / h);
  for (const l of layers) {
    if (GROUPS[l.group].hidden) continue;
    gl.bindVertexArray(l.vao);
    gl.uniform1f(loc.um, l.um);
    gl.uniform2f(loc.z, l.z0 * k, l.z1 * k);
    gl.uniform3fv(loc.color, l.color);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 18, l.count);
  }
}
function redraw() { if (!queued) { queued = true; requestAnimationFrame(draw); } }

/* Distance at which the whole die fits the current screen shape. */
function fit(pitch, yaw) {
  const aspect = canvas.clientWidth / Math.max(1, canvas.clientHeight), t = Math.tan(FOV / 2);
  const c = Math.abs(Math.cos(yaw)), s = Math.abs(Math.sin(yaw)), w = 1724 * c + 711 * s, d = 1724 * s + 711 * c;
  const depth = d * Math.cos(pitch) * .5;
  return Math.max(w / (2 * t * aspect), d * Math.sin(pitch) / (2 * t)) * (pitch > 1.5 ? 1.12 : .98) + depth * .6;
}
function views(name) {
  const tall = canvas.clientHeight > canvas.clientWidth;
  if (name === "close") return { x: 770, y: 345, dist: 75, yaw: -0.6, pitch: 0.7 };
  const yaw = name === "top" ? (tall ? -Math.PI / 2 : 0) : (tall ? -1.05 : HOME.yaw), pitch = name === "top" ? 1.55 : HOME.pitch;
  // Aim in front of the middle, since perspective makes the near edge larger.
  const lead = 120 * Math.cos(pitch);
  return { x: 862 + lead * Math.sin(yaw), y: 355 - lead * Math.cos(yaw), yaw, pitch, dist: fit(pitch, yaw) };
}
function go(to) {
  cancelAnimationFrame(anim);
  const from = { ...cam };
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { Object.assign(cam, to); redraw(); return; }
  const start = performance.now();
  const step = now => {
    const t = Math.min(1, (now - start) / 650), e = t * t * (3 - 2 * t);
    for (const k in to) cam[k] = k === "dist" ? from[k] * Math.pow(to[k] / from[k], e) : from[k] + (to[k] - from[k]) * e;
    draw();
    if (t < 1) anim = requestAnimationFrame(step);
  };
  anim = requestAnimationFrame(step);
}

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
function rotate(dx, dy) { cam.yaw -= dx * .006; cam.pitch = clamp(cam.pitch + dy * .006, .12, 1.55); redraw(); }
function pan(dx, dy) {
  const s = 2 * Math.tan(FOV / 2) * cam.dist / canvas.clientHeight, cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), f = 1 / Math.max(.35, Math.sin(cam.pitch));
  cam.x = clamp(cam.x - (dx * cy + dy * f * sy) * s, 0, 1724);
  cam.y = clamp(cam.y - (dx * sy - dy * f * cy) * s, 0, 711);
  redraw();
}
function zoom(f) { cam.dist = clamp(cam.dist * f, 25, 9000); redraw(); }

const fingers = new Map();
const spread = () => { const [a, b] = [...fingers.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1 }; };
canvas.addEventListener("pointerdown", e => { cancelAnimationFrame(anim); canvas.setPointerCapture(e.pointerId); fingers.set(e.pointerId, { x: e.clientX, y: e.clientY }); });
canvas.addEventListener("pointermove", e => {
  const f = fingers.get(e.pointerId);
  if (!f) return;
  const dx = e.clientX - f.x, dy = e.clientY - f.y;
  if (fingers.size === 2) {
    const a = spread(); f.x = e.clientX; f.y = e.clientY; const b = spread();
    zoom(a.d / b.d); pan(b.x - a.x, b.y - a.y);
  } else {
    f.x = e.clientX; f.y = e.clientY;
    if (fingers.size === 1) (e.shiftKey || e.buttons === 2 ? pan : rotate)(dx, dy);
  }
});
for (const n of ["pointerup", "pointercancel"]) canvas.addEventListener(n, e => fingers.delete(e.pointerId));
canvas.addEventListener("contextmenu", e => e.preventDefault());
canvas.addEventListener("wheel", e => { e.preventDefault(); cancelAnimationFrame(anim); zoom(Math.exp(clamp(e.deltaY, -120, 120) * .002)); }, { passive: false });
canvas.addEventListener("keydown", e => {
  const act = { ArrowLeft: () => rotate(-18, 0), ArrowRight: () => rotate(18, 0), ArrowUp: () => rotate(0, 18), ArrowDown: () => rotate(0, -18), "+": () => zoom(.85), "=": () => zoom(.85), "-": () => zoom(1.18) }[e.key];
  if (act) { e.preventDefault(); act(); }
});
canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); statusEl.textContent = "The browser reclaimed the 3D view’s memory. Reload the page to continue."; });

function setHeight(v) { if (v) $("height").value = v; $("heightOut").textContent = $("height").value + "× real"; redraw(); }
$("height").addEventListener("input", () => setHeight());
$("viewWhole").addEventListener("click", () => { setHeight(16); go(views("whole")); });
$("viewClose").addEventListener("click", () => { setHeight(3); go(views("close")); });
$("viewTop").addEventListener("click", () => go(views("top")));
new ResizeObserver(redraw).observe(canvas);

function legend() {
  for (const [id, g] of Object.entries(GROUPS)) {
    if (!g.label) continue;
    const b = document.createElement("button");
    b.type = "button"; b.id = "layer-" + id; b.style.setProperty("--c", g.color); b.setAttribute("aria-pressed", String(!g.hidden));
    const name = document.createElement("span");
    name.textContent = g.label;
    b.append(document.createElement("i"), name);
    if (id in COUNTED) {
      const count = document.createElement("b");
      count.textContent = (COUNTED[id] || layers.find(l => l.group === id).count).toLocaleString("en-US");
      b.append(count);
    }
    b.addEventListener("click", () => { g.hidden = !g.hidden; b.setAttribute("aria-pressed", String(!g.hidden)); redraw(); });
    $("layers").append(b);
  }
}

// The landing page embeds this one, under its own heading.
if (window.parent !== window) document.documentElement.classList.add("embed");
try {
  setup();
  chipLayout.forEach(addLayer);
  legend();
  statusEl.textContent = "";
  Object.assign(cam, views("whole"));
  redraw();
} catch (err) {
  statusEl.textContent = err.message;
}
