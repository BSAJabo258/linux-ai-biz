// The AI assistants in 3D (docs/WORLD.md): fictional adult women, each with the hair, skin and
// colours of her look in docs/visual/VISUAL_ART_DIRECTION.md, in a fitted suit with lit piping.
// Built from smooth lofts over a small skeleton, so no outside model (or its licence) is needed.
import * as T from "./three.js";

export const LOOKS = {
  jarvis: { skin: "#c68d69", hair: "#0d0c14", style: "long", suit: "#10141d", trim: "#22e6ff", lip: "#a8434a", iris: "#3a2a1c" },
  researcher: { skin: "#8d5d3f", hair: "#1c110c", style: "bun", suit: "#2146c4", trim: "#6aa2ff", lip: "#7d2f35", iris: "#2a1a10", glasses: true },
  producer: { skin: "#eebfa2", hair: "#9c2416", style: "waves", suit: "#a81530", trim: "#ff5a76", lip: "#c22b3c", iris: "#3f6b4a" },
  engineer: { skin: "#e5b490", hair: "#d8ac52", style: "long", suit: "#1b1812", trim: "#ffcf4d", lip: "#b84a50", iris: "#3c6a92", glasses: true },
  coordinator: { skin: "#d6a67e", hair: "#120e16", style: "pony", suit: "#5628aa", trim: "#b59bff", lip: "#a23c58", iris: "#3a2417" },
  analyst: { skin: "#6d432a", hair: "#170d09", style: "curls", suit: "#b57d18", trim: "#ffdf80", lip: "#6e2a2c", iris: "#24150c" },
  architect: { skin: "#f0cab2", hair: "#e6e2ea", style: "waves", suit: "#7f9cba", trim: "#5fe9ff", lip: "#c45a66", iris: "#4b7fa6" } };

const lerp = (a, b, t) => a + (b - a) * t, smooth = (t) => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };
const BONES = [["hips", null, 0, 0.94, 0], ["spine", "hips", 0, 1.08, 0], ["chest", "spine", 0, 1.22, 0], ["neck", "chest", 0, 1.43, -0.01], ["head", "neck", 0, 1.5, 0]];
for (const [s, k] of [["L", 1], ["R", -1]]) BONES.push([`arm${s}`, "chest", 0.17 * k, 1.375, -0.005], [`fore${s}`, `arm${s}`, 0.185 * k, 1.11, -0.005],
  [`hand${s}`, `fore${s}`, 0.19 * k, 0.87, 0], [`leg${s}`, "hips", 0.088 * k, 0.92, 0], [`shin${s}`, `leg${s}`, 0.088 * k, 0.5, 0.004], [`foot${s}`, `shin${s}`, 0.088 * k, 0.085, -0.01]);
const BI = Object.fromEntries(BONES.map((b, i) => [b[0], i])), BP = Object.fromEntries(BONES.map(b => [b[0], b.slice(2)]));

// One tube through rings [y, x, z, radius x, radius z]; `bind(y)` gives [bone, bone, share of the second].
function loft(rings, bind, segs = 20, steps = 5, wave = null) {
  const pos = [], idx = [], si = [], sw = [], uv = [], cr = (a, b, c, d, t) => 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t * t * t);
  const n = (rings.length - 1) * steps;
  for (let i = 0; i <= n; i++) { const s = Math.min(rings.length - 2, Math.floor(i / steps)), t = i / steps - s, R = (k) => rings[Math.min(rings.length - 1, Math.max(0, k))];
    const [y, cx, cz, rx, rz] = [0, 1, 2, 3, 4].map(k => cr(R(s - 1)[k], R(s)[k], R(s + 1)[k], R(s + 2)[k], t));
    const [a, b, w] = bind(y);
    for (let j = 0; j <= segs; j++) { const g = j / segs * Math.PI * 2, m = wave ? wave(g, i / n) : 1;
      pos.push(cx + Math.sin(g) * Math.max(0.0005, rx) * m, y, cz + Math.cos(g) * Math.max(0.0005, rz) * m); uv.push(j / segs, i / n);
      si.push(BI[a], BI[b], 0, 0); sw.push(1 - w, w, 0, 0); } }
  for (let i = 0; i < n; i++) for (let j = 0; j < segs; j++) { const a = i * (segs + 1) + j, b = a + segs + 1;
    rings[0][0] > rings[rings.length - 1][0] ? idx.push(a, b, a + 1, b, b + 1, a + 1) : idx.push(a, a + 1, b, b, a + 1, b + 1); }
  return geo(pos, uv, idx, si, sw); }
function geo(pos, uv, idx, si, sw) { const g = new T.BufferGeometry();
  g.setAttribute("position", new T.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new T.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
  g.setAttribute("skinIndex", new T.Uint16BufferAttribute(si, 4)); g.setAttribute("skinWeight", new T.Float32BufferAttribute(sw, 4)); g.computeVertexNormals(); return g; }
function stuck(g, bone, x = 0, y = 0, z = 0, sx = 1, sy = 1, sz = 1, rx = 0, rz = 0) {   // a solid part that follows one bone
  g.applyMatrix4(new T.Matrix4().compose(new T.Vector3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(rx, 0, rz)), new T.Vector3(sx, sy, sz)));
  const n = g.attributes.position.count, si = new Uint16Array(n * 4), sw = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) { si[i * 4] = BI[bone]; sw[i * 4] = 1; }
  g.setAttribute("skinIndex", new T.BufferAttribute(si, 4)); g.setAttribute("skinWeight", new T.BufferAttribute(sw, 4)); return g; }

const HC = [0, 1.605, 0.012];                                // the head's centre
function headShape(v, grow) {                                // a ball made into a head: jaw, chin, flat face, nose
  const { x, y, z } = v; let rx = 0.074, ry = 0.112, rz = 0.092;
  const low = Math.max(0, -y), front = Math.max(0, z); rx *= 1 - 0.42 * Math.pow(low, 1.7); rz *= 1 - 0.16 * low * (z < 0 ? 1.6 : 0.3);
  let px = x * rx, py = y * ry, pz = z * rz * (z > 0 ? 0.97 : 1.04);
  if (!grow) { const nose = Math.exp(-(x * x) / 0.012) * smooth((0.28 - y) / 0.5) * (y > -0.3 ? 1 : 0) * front; pz += nose * 0.016;
    const lips = Math.exp(-(x * x) / 0.05 - (y + 0.52) ** 2 / 0.006) * front; pz += lips * 0.0045;
    const chin = Math.exp(-(x * x) / 0.05 - (y + 0.86) ** 2 / 0.02) * front; pz += chin * 0.007;
    const eyes = Math.exp(-((Math.abs(x) - 0.4) ** 2) / 0.03 - (y - 0.06) ** 2 / 0.02) * front; pz -= eyes * 0.005; }
  return [px * (1 + grow), py * (1 + grow), pz * (1 + grow)]; }
function ball(seg, fn) { const g = new T.SphereGeometry(1, seg, Math.round(seg * 0.7)), p = g.attributes.position, v = new T.Vector3();
  for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); p.setXYZ(i, ...fn(v)); } g.computeVertexNormals(); return g; }

function faceTexture(L) {                                    // skin, eyes, brows, lips, painted once
  const c = document.createElement("canvas"); c.width = c.height = 512; const x = c.getContext("2d"), X = (u) => 256 + u * 256, Y = (v) => 256 - v * 256;
  x.fillStyle = L.skin; x.fillRect(0, 0, 512, 512);
  const blot = (u, v, r, col, a) => { const g = x.createRadialGradient(X(u), Y(v), 0, X(u), Y(v), r); g.addColorStop(0, col + a); g.addColorStop(1, col + "00"); x.fillStyle = g; x.fillRect(0, 0, 512, 512); };
  for (const s of [-1, 1]) { blot(0.55 * s, -0.25, 85, L.lip, "38"); blot(0.4 * s, 0.1, 62, "#20101a", "50"); }
  blot(0, -0.36, 26, "#30140c", "40"); blot(0, -0.72, 34, "#30140c", "28");
  for (const s of [-1, 1]) { const ex = X(0.4 * s), ey = Y(0.05); x.save(); x.translate(ex, ey); x.scale(s, 1);
    x.beginPath(); x.moveTo(-37, 5); x.quadraticCurveTo(-6, -27, 41, -7); x.quadraticCurveTo(8, 21, -37, 5); x.closePath(); x.fillStyle = "#f3eff0"; x.fill(); x.save(); x.clip();
    x.fillStyle = L.iris; x.beginPath(); x.arc(1, -4, 16, 0, 7); x.fill(); x.fillStyle = "#06040a"; x.beginPath(); x.arc(1, -4, 7.5, 0, 7); x.fill();
    x.fillStyle = "rgba(0,0,0,.28)"; x.fillRect(-45, -30, 100, 15); x.fillStyle = "#fff"; x.beginPath(); x.arc(6 * s, -10, 4, 0, 7); x.fill(); x.restore();
    x.strokeStyle = "#0a0508"; x.lineWidth = 7; x.lineCap = "round"; x.beginPath(); x.moveTo(-37, 4); x.quadraticCurveTo(-6, -28, 47, -13); x.stroke();
    x.lineWidth = 2; x.beginPath(); x.moveTo(-32, 8); x.quadraticCurveTo(6, 22, 40, -5); x.stroke();
    x.strokeStyle = L.style === "waves" || L.hair[1] > "9" ? "#6d4a30" : L.hair; x.lineWidth = 9; x.beginPath(); x.moveTo(-38, -39); x.quadraticCurveTo(2, -62, 48, -40); x.stroke(); x.restore(); }
  const ly = Y(-0.5); x.fillStyle = L.lip; x.beginPath(); x.moveTo(212, ly); x.quadraticCurveTo(240, ly - 17, 256, ly - 10); x.quadraticCurveTo(272, ly - 17, 300, ly);
  x.quadraticCurveTo(256, ly + 30, 212, ly); x.fill(); x.strokeStyle = "rgba(40,5,12,.65)"; x.lineWidth = 3; x.beginPath(); x.moveTo(212, ly - 1); x.quadraticCurveTo(256, ly + 7, 300, ly - 1); x.stroke();
  x.fillStyle = "rgba(255,255,255,.22)"; x.beginPath(); x.ellipse(256, ly + 11, 17, 4, 0, 0, 7); x.fill();
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t; }

function head(L) {
  const skull = ball(44, v => headShape(v, 0)), p = skull.attributes.position, uv = skull.attributes.uv;
  for (let i = 0; i < p.count; i++) uv.setXY(i, p.getZ(i) > -0.01 ? 0.5 + p.getX(i) / 0.074 / 2 : 0.02, 0.5 + p.getY(i) / 0.112 / 2);
  return stuck(skull, "head", ...HC); }
function hair(L) { const out = [], on = (y) => ["chest", "head", smooth((y - 1.36) / 0.14)];
  const strands = (g) => 1 + 0.022 * Math.sin(g * 23) + 0.014 * Math.sin(g * 41 + 1);
  const cap = ball(64, v => { const [x, y, z] = headShape(v, 0.13), line = 0.56 - 0.75 * Math.pow(Math.abs(v.x), 2.2) + 0.1 * v.x;   // the hairline, a side parting
    const face = smooth((line - v.y) / 0.13) * smooth((v.z + 0.12) / 0.22), nape = smooth((-0.55 - v.y) / 0.25), k = 1 - 0.26 * Math.max(face, nape), r = strands(Math.atan2(v.x, v.z) + v.y * 0.6);
    return [x * k * r, y * k * (1 + 0.03 * (v.y > 0)), z * k * r]; });
  out.push(stuck(cap, "head", ...HC));
  if (L.style === "long" || L.style === "waves") { const w = L.style === "waves" ? (g, t) => strands(g) * (1 + 0.1 * Math.sin(t * 24 + Math.sin(g) * 2)) : (g) => strands(g);
    out.push(loft([[1.68, 0, -0.045, 0.05, 0.03], [1.6, 0, -0.062, 0.087, 0.05], [1.5, 0, -0.07, 0.1, 0.045], [1.38, 0, -0.095, 0.118, 0.034], [1.25, 0, -0.112, 0.112, 0.028], [1.14, 0, -0.108, 0.078, 0.02], [1.09, 0, -0.105, 0.03, 0.008]], on, 40, 6, w));
    for (const s of [-1, 1]) out.push(loft([[1.67, 0.055 * s, 0.03, 0.014, 0.03], [1.6, 0.083 * s, 0.018, 0.013, 0.032], [1.5, 0.09 * s, 0.012, 0.02, 0.03], [1.38, 0.098 * s, 0.062, 0.028, 0.02], [1.27, 0.092 * s, 0.108, 0.024, 0.014], [1.2, 0.085 * s, 0.112, 0.006, 0.005]], on, 16, 6, w)); }
  if (L.style === "bun") out.push(stuck(ball(32, v => { const r = 0.05 * (1 + 0.07 * Math.sin(Math.atan2(v.x, v.z) * 3 + v.y * 9)); return [v.x * r, v.y * r * 0.88, v.z * r]; }), "head", 0, 1.725, -0.062));
  if (L.style === "pony") { out.push(stuck(new T.TorusGeometry(0.02, 0.01, 8, 18), "head", 0, 1.665, -0.1));
    out.push(loft([[1.68, 0, -0.095, 0.014, 0.014], [1.69, 0, -0.125, 0.032, 0.026], [1.6, 0, -0.162, 0.045, 0.036], [1.44, 0, -0.158, 0.046, 0.034], [1.28, 0, -0.142, 0.036, 0.026], [1.17, 0, -0.132, 0.006, 0.005]], on, 24, 6, (g) => strands(g))); }
  if (L.style === "curls") { let s = 11; const r = () => (s = (s * 9301 + 49297) % 233280) / 233280;
    for (let i = 0; i < 120; i++) { const a = i * 2.39996, y = 1 - 2 * (i + 0.5) / 120, q = Math.sqrt(1 - y * y), x = Math.sin(a) * q, z = Math.cos(a) * q;
      if ((z > 0.1 && y < 0.5 - 0.25 * Math.abs(x)) || (z > -0.25 && y < -0.65)) continue; const b = 0.028 + 0.014 * r();
      out.push(stuck(new T.IcosahedronGeometry(b, 2), "head", x * 0.115, HC[1] + 0.01 + y * 0.128, HC[2] - 0.02 + z * 0.115)); } }
  return out; }

function bodyParts(L) { const p = { skin: [], face: [head(L)], suit: [], dark: [], hair: hair(L), trim: [], glass: [] };
  const spine = (y) => y < 1.08 ? ["hips", "spine", smooth((y - 0.98) / 0.12)] : y < 1.3 ? ["spine", "chest", smooth((y - 1.13) / 0.13)] : ["chest", "neck", smooth((y - 1.4) / 0.05)];
  p.suit.push(loft([[0.79, 0, -0.004, 0.02, 0.03], [0.82, 0, -0.004, 0.115, 0.08], [0.87, 0, -0.008, 0.161, 0.102], [0.95, 0, -0.012, 0.168, 0.112], [1.03, 0, -0.002, 0.139, 0.093], [1.1, 0, 0.002, 0.117, 0.08], [1.18, 0, 0.005, 0.127, 0.088],
    [1.26, 0, 0.018, 0.144, 0.106], [1.31, 0, 0.012, 0.153, 0.098], [1.36, 0, -0.004, 0.163, 0.08], [1.4, 0, -0.01, 0.135, 0.062], [1.43, 0, -0.01, 0.058, 0.05]], spine, 32));
  p.skin.push(loft([[1.4, 0, -0.012, 0.05, 0.046], [1.45, 0, -0.008, 0.041, 0.042], [1.5, 0, -0.002, 0.041, 0.043], [1.55, 0, 0.002, 0.043, 0.045]], y => ["neck", "head", smooth((y - 1.46) / 0.05)], 18, 4));
  p.trim.push(loft([[1.418, 0, -0.01, 0.066, 0.056], [1.427, 0, -0.01, 0.066, 0.056], [1.434, 0, -0.01, 0.058, 0.05]], () => ["chest", "chest", 0], 28, 2));
  p.trim.push(loft([[1.092, 0, 0.002, 0.121, 0.0845], [1.099, 0, 0.002, 0.122, 0.0855], [1.106, 0, 0.002, 0.121, 0.0845]], () => ["spine", "spine", 0], 32, 2));
  for (const [s, k] of [["L", 1], ["R", -1]]) {
    p.suit.push(loft([[1.398, 0.14 * k, -0.005, 0.015, 0.02], [1.38, 0.157 * k, -0.005, 0.038, 0.043], [1.34, 0.171 * k, -0.005, 0.042, 0.046], [1.24, 0.179 * k, -0.005, 0.038, 0.041], [1.14, 0.185 * k, -0.005, 0.036, 0.038], [1.09, 0.186 * k, -0.005, 0.035, 0.037], [1.0, 0.188 * k, -0.002, 0.034, 0.035], [0.9, 0.19 * k, 0, 0.026, 0.027]],
      y => y > 1.2 ? ["chest", `arm${s}`, smooth((1.42 - y) / 0.06)] : [`arm${s}`, `fore${s}`, smooth((1.15 - y) / 0.08)], 18));
    p.trim.push(loft([[0.912, 0.19 * k, 0, 0.0285, 0.0295], [0.898, 0.19 * k, 0, 0.0285, 0.0295]], () => [`fore${s}`, `fore${s}`, 0], 18, 2));
    p.skin.push(loft([[0.905, 0.19 * k, 0, 0.021, 0.02], [0.87, 0.19 * k, 0.001, 0.019, 0.022], [0.83, 0.189 * k, 0.004, 0.015, 0.037], [0.79, 0.186 * k, 0.006, 0.013, 0.037], [0.745, 0.18 * k, 0.008, 0.011, 0.03], [0.715, 0.176 * k, 0.009, 0.004, 0.014]], () => [`hand${s}`, `hand${s}`, 0], 14, 4));
    p.skin.push(stuck(new T.CapsuleGeometry(0.0085, 0.038, 4, 8), `hand${s}`, 0.182 * k, 0.812, 0.046, 1, 1, 1, -0.45));
    p.suit.push(loft([[0.94, 0.07 * k, -0.006, 0.03, 0.05], [0.89, 0.085 * k, -0.007, 0.08, 0.098], [0.8, 0.09 * k, -0.002, 0.081, 0.09], [0.66, 0.089 * k, 0.002, 0.064, 0.068], [0.53, 0.088 * k, 0.004, 0.05, 0.053], [0.47, 0.088 * k, 0.002, 0.047, 0.05], [0.4, 0.088 * k, -0.006, 0.048, 0.054]],
      y => y > 0.7 ? ["hips", `leg${s}`, smooth((0.97 - y) / 0.12)] : [`leg${s}`, `shin${s}`, smooth((0.555 - y) / 0.11)], 22));
    p.dark.push(loft([[0.425, 0.088 * k, -0.005, 0.054, 0.06], [0.34, 0.088 * k, -0.012, 0.052, 0.059], [0.2, 0.088 * k, -0.01, 0.037, 0.041], [0.11, 0.088 * k, -0.01, 0.034, 0.038], [0.06, 0.088 * k, -0.008, 0.036, 0.042], [0.03, 0.088 * k, -0.008, 0.03, 0.036]], y => [`shin${s}`, `foot${s}`, smooth((0.13 - y) / 0.06)], 18));
    p.trim.push(loft([[0.43, 0.088 * k, -0.005, 0.056, 0.062], [0.418, 0.088 * k, -0.005, 0.0565, 0.0625]], () => [`shin${s}`, `shin${s}`, 0], 22, 2));
    p.dark.push(stuck(ball(20, v => [v.x * 0.039 * (1 - 0.2 * Math.max(0, v.z)), Math.max(-0.032, v.y * 0.04 * (1 - 0.35 * Math.max(0, v.z))), v.z * 0.118]), `foot${s}`, 0.088 * k, 0.035, 0.046));
    if (L.glasses) p.glass.push(stuck(new T.TorusGeometry(0.0225, 0.0024, 6, 24), "head", 0.031 * k, HC[1] + 0.005, HC[2] + 0.092, 1.1, 0.86, 1)); }
  if (L.glasses) p.glass.push(stuck(new T.CapsuleGeometry(0.002, 0.012, 3, 6), "head", 0, HC[1] + 0.008, HC[2] + 0.096, 1, 1, 1, 0, Math.PI / 2));
  return p; }

const CACHE = {};
export function person(lookName, lit) {                      // lit(material): the rooms' light falls on her too
  const L = LOOKS[lookName] || LOOKS.engineer;
  const kit = CACHE[lookName] = CACHE[lookName] || (() => { const m = {}, parts = bodyParts(L);
    const std = (o) => lit(new T.MeshStandardMaterial(o));
    const mats = { skin: std({ color: L.skin, roughness: 0.52 }), face: std({ map: faceTexture(L), roughness: 0.5 }), suit: std({ color: L.suit, roughness: 0.38, metalness: 0.12 }), dark: std({ color: "#0b0c11", roughness: 0.25, metalness: 0.2 }),
      hair: std({ color: L.hair, roughness: 0.42, metalness: 0.1, side: T.DoubleSide }), trim: new T.MeshBasicMaterial({ color: new T.Color(L.trim).multiplyScalar(1.5) }), glass: std({ color: "#101015", roughness: 0.2, metalness: 0.6 }) };
    for (const [k, list] of Object.entries(parts)) if (list.length) m[k] = [T.mergeGeometries(list.map(g => g.index ? g.toNonIndexed() : g)), mats[k]];
    return m; })();
  const bones = BONES.map(() => new T.Bone()), g = new T.Group();
  BONES.forEach(([n, par, x, y, z], i) => { const b = bones[i]; b.name = n; const q = par ? BP[par] : [0, 0, 0]; b.position.set(x - q[0], y - q[1], z - q[2]); if (par) bones[BI[par]].add(b); else g.add(b); });
  g.updateMatrixWorld(true); const sk = new T.Skeleton(bones);
  for (const [k, [ge, mat]] of Object.entries(kit)) { const m = new T.SkinnedMesh(ge, mat); m.frustumCulled = false; m.castShadow = k !== "trim" && k !== "glass"; m.receiveShadow = true; g.add(m); m.bind(sk, new T.Matrix4()); }
  const B = Object.fromEntries(bones.map(b => [b.name, b]));
  const tab = new T.Group(), slab = new T.Mesh(new T.RoundedBoxGeometry(0.2, 0.28, 0.012, 2, 0.006), lit(new T.MeshStandardMaterial({ color: "#14161c", roughness: 0.3, metalness: 0.5 }))),
    glow = new T.Mesh(new T.PlaneGeometry(0.18, 0.26), new T.MeshBasicMaterial({ color: L.trim })); glow.position.z = 0.0068; tab.add(slab, glow); tab.position.set(-0.05, -0.1, 0.06); tab.rotation.set(-0.35, 0, 0.1); tab.visible = false; B.handL.add(tab);
  g.scale.setScalar(1.06); return { g, B, tab, glow, pose: {}, trim: L.trim }; }

// ---- how she holds herself: every pose is a set of joint angles, and she eases from one to the next
const P = { hipY: 0, hipZ: 0, lean: 0, spine: 0, sway: 0, headX: 0, headY: 0, legL: 0, legR: 0, shinL: 0, shinR: 0, footL: 0, footR: 0, spread: 0.03, armL: 0.06, armR: 0.06, outL: 0.1, outR: 0.1, foreL: -0.22, foreR: -0.22, inL: 0, inR: 0, handL: 0, handR: 0 };
const SIT = { hipY: -0.4, legL: -1.5, legR: -1.5, shinL: 1.5, shinR: 1.5, spread: 0.06 };
export function poseOf(what, t, seed) { const s = Math.sin, br = s(t * 1.7 + seed) * 0.012, q = { ...P, spine: br };
  if (what === "walk") { const w = t * 6.4, a = s(w), up = (k) => Math.max(0, s(w + k)); return { ...q, hipY: -0.018 + 0.014 * Math.cos(2 * w), lean: 0.05, sway: a * 0.05, legL: -a * 0.48, legR: a * 0.48, shinL: 0.1 + 0.85 * up(-1.1 + Math.PI / 2), shinR: 0.1 + 0.85 * up(-1.1 - Math.PI / 2), footL: a * 0.15, footR: -a * 0.15, armL: a * 0.42, armR: -a * 0.42, foreL: -0.35 - 0.2 * Math.max(0, -a), foreR: -0.35 - 0.2 * Math.max(0, a) }; }
  if (what === "type") { const k = (o) => 0.045 * s(t * 9 + o) * (s(t * 0.9 + seed) > -0.6 ? 1 : 0); return { ...q, ...SIT, lean: 0.1, headX: 0.1 + 0.03 * s(t * 0.6 + seed), headY: 0.18 * s(t * 0.35 + seed), armL: -0.62, armR: -0.62, foreL: -0.98 + k(0), foreR: -0.98 + k(2), inL: 0.2, inR: 0.2, handL: 0.05 + 2 * k(1), handR: 0.05 + 2 * k(3) }; }
  if (what === "console") { const k = 0.1 * s(t * 1.1 + seed); return { ...q, lean: 0.07, headX: 0.18, headY: 0.2 * s(t * 0.4), armL: -0.5 + k, armR: -0.5 - k, foreL: -0.75, foreR: -0.75, handL: 0.1, handR: 0.1 }; }
  if (what === "lounge") return { ...q, ...SIT, lean: -0.13, shinL: 1.42, legR: -1.58, shinR: 1.25, headY: 0.3 * s(t * 0.25 + seed), headX: 0.06, armL: -0.42, armR: -0.42, foreL: -0.72, foreR: -0.72, inL: 0.4, inR: 0.4 };
  if (what === "wait") { const w = 0.22 * s(t * 4.2); return { ...q, sway: 0.03, headX: -0.06, armR: -2.75, outR: 0.3 + w * 0.4, foreR: -0.45, inR: -w, armL: 0.02, outL: 0.13, foreL: -0.3 }; }
  if (what === "present") return { ...q, armL: -0.55, foreL: -1.25, inL: 0.35, headX: 0.12, armR: -0.35, foreR: -1.45, inR: 0.6 };
  if (what === "down") return { ...q, ...SIT, lean: 0.3, headX: 0.5, armL: -0.75, armR: -0.75, foreL: -0.8, foreR: -0.8, inL: 0.35, inR: 0.35 };
  if (what === "downstand") return { ...q, headX: 0.45, armL: 0, armR: 0, spine: 0.08 };
  return { ...q, sway: 0.035 * s(t * 0.5 + seed), headY: 0.35 * s(t * 0.3 + seed), headX: 0.03 }; }
export function applyPose(p, want, k) { const c = p.pose, B = p.B; for (const n in P) c[n] = c[n] === undefined ? want[n] : lerp(c[n], want[n], k);
  B.hips.position.y = 0.94 + c.hipY; B.hips.position.z = c.hipZ; B.hips.rotation.set(c.lean, c.sway * 0.8, c.sway);
  B.spine.rotation.set(c.spine + c.lean * 0.4, -c.sway, -c.sway * 0.8); B.chest.rotation.set(c.spine, -c.sway, 0); B.head.rotation.set(c.headX - c.lean * 1.2, c.headY, 0);
  for (const [s, m] of [["L", 1], ["R", -1]]) { B[`leg${s}`].rotation.set(c[`leg${s}`] - c.lean, 0, c.spread * m); B[`shin${s}`].rotation.x = c[`shin${s}`]; B[`foot${s}`].rotation.x = c[`foot${s}`];
    B[`arm${s}`].rotation.set(c[`arm${s}`] - c.lean * 1.4, 0, c[`out${s}`] * m); B[`fore${s}`].rotation.set(c[`fore${s}`], 0, -c[`in${s}`] * m, "ZXY"); B[`hand${s}`].rotation.x = c[`hand${s}`]; } }
