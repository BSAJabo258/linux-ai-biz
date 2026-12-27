// The 3D headquarters' floor plan (docs/WORLD.md): rooms, doors, furniture footprints, seats and
// the way between any two seats. No drawing here, so tests/test_world3d.py can walk every route
// and prove nobody passes through a wall or a desk. Metres; x to the east, z to the south; an
// angle of 0 faces south (+z).
export const SIZE = [34, 24], WALL_T = 0.12, DOOR_W = 1.5;
const W = -Math.PI / 2, E = Math.PI / 2, N = Math.PI, S = 0, T3 = 34 / 3;
export const ROOMS = {   // [x, z, width, depth]
  research: [0, 0, 8.5, 7], forge: [8.5, 0, 8.5, 7], testing: [17, 0, 8.5, 7], innovation: [25.5, 0, 8.5, 7],
  repair: [0, 7, 6.5, 10], hq: [6.5, 7, 21, 10], approvals: [27.5, 7, 6.5, 5], delivery: [27.5, 12, 6.5, 5],
  studio: [0, 17, T3, 7], finance: [T3, 17, T3, 7], market: [2 * T3, 17, T3, 7] };
export const TINT = { research: "#3fd6ff", forge: "#ff8c28", testing: "#46f2a4", innovation: "#a98bff", repair: "#ff4d5e",
  hq: "#78a0ff", approvals: "#ffb340", delivery: "#8cc85a", studio: "#ff6ec8", finance: "#ffcf4d", market: "#50dcc8" };
// Every door opens on the atrium: [x, z] on the wall, and the points just inside and outside.
export const DOORS = {
  research: { at: [7.5, 7], in: [7.5, 6.3], out: [7.5, 8.1] }, forge: { at: [12.75, 7], in: [12.75, 6.3], out: [12.75, 8.1] },
  testing: { at: [21.25, 7], in: [21.25, 6.3], out: [21.25, 8.1] }, innovation: { at: [26.5, 7], in: [26.5, 6.3], out: [26.5, 8.1] },
  repair: { at: [6.5, 12], in: [5.7, 12], out: [7.4, 12] },
  approvals: { at: [27.5, 9.5], in: [28.4, 9.5], out: [26.6, 9.5] }, delivery: { at: [27.5, 14.5], in: [28.4, 14.5], out: [26.6, 14.5] },
  studio: { at: [9, 17], in: [9, 18.2], out: [9, 15.9] }, finance: { at: [17, 17], in: [17, 18.2], out: [17, 15.9] },
  market: { at: [25, 17], in: [25, 18.2], out: [25, 15.9] } };
const RING = [7.4, 8.1, 26.6, 15.9];                         // the walkway around the atrium

const seat = (x, z, ry, pose, via, desk = false) => ({ x, z, ry, pose, via, desk });
const SEATS = {}, FURN = {};
const furn = (room, kind, x, z, w, d, ry = 0) => (FURN[room] = FURN[room] || []).push({ kind, x, z, w, d, ry });
const SIDE = 0.64;                                           // she steps in beside the chair, never through its back
function station(room, x, z, ry, via) {                      // a chair, and its desk in front of it
  const dx = Math.sin(ry), dz = Math.cos(ry), wide = 1.7, deep = 0.75, cx = x + dx * 0.72, cz = z + dz * 0.72;
  (SEATS[room] = SEATS[room] || []).push(seat(x, z, ry, "sit", via, true));
  furn(room, "desk", cx, cz, Math.abs(dz) * wide + Math.abs(dx) * deep, Math.abs(dx) * wide + Math.abs(dz) * deep, ry); }
for (const [room, skip] of [["research", 3], ["forge", -1], ["testing", -1], ["innovation", 2]]) {
  const x0 = ROOMS[room][0], ax = x0 + 4.25, first = DOORS[room].in[0] === ax ? [] : [[ax, 6.3]];
  [[2.1, 2.7, W], [6.4, 2.7, E], [2.1, 4.85, W], [6.4, 4.85, E]].forEach(([x, z, ry], i) => {
    if (i !== skip) station(room, x0 + x, z, ry, [...first, [ax, z + SIDE], [x0 + x, z + SIDE]]); });
  for (const z of [5.6, 4.0]) SEATS[room].push(seat(ax, z, S, "stand", first)); }
for (const room of ["studio", "finance", "market"]) {
  const x0 = ROOMS[room][0], l = x0 + 3.8, r = x0 + 7.9;
  for (const [x, z, ry, a] of [[2.2, 20.3, W, l], [9.1, 21.6, E, r], [2.2, 22.6, W, l]])
    station(room, x0 + x, z, ry, [[a, 18.2], [a, z - SIDE], [x0 + x, z - SIDE]]);
  for (const x of [5, 6.4]) SEATS[room].push(seat(x0 + x, 18.9, S, "stand", [[x0 + x, 18.2]])); }
SEATS.repair = [10.6, 13.4, 9.4, 14.6].map(z => seat(1.15, z, E, "sit", [[2.6, 12], [2.6, z]]));
SEATS.repair.push(seat(4.2, 10.4, S, "stand", [[4.2, 12]]), seat(4.2, 13.6, N, "stand", [[4.2, 12]]));
for (const [room, z0] of [["approvals", 9.5], ["delivery", 14.5]])
  SEATS[room] = [[30.7, 0], [30.7, -1.2], [30.7, 1.2], [29.4, -1.5], [29.4, 1.5]].map(([x, dz]) => seat(x, z0 + dz, E, "stand", []));
// The atrium: Jarvis's console in front of the core, the lounge, the round table.
export const CORE = [17, 11.4, 1.35];
export const CONSOLE = seat(17, 14.0, S, "stand", [[19.1, 15.9], [19.1, 14.0]], true);
SEATS.hq = [];
for (const [z, via, ry] of [[9.75, 10.65, S], [14.25, 13.35, N]]) for (const x of [10.8, 9.7, 11.9])
  SEATS.hq.push(seat(x, z, ry, "lounge", [[7.4, 12], [8.5, 12], [8.5, via], [x, via]]));
SEATS.hq.push(seat(24.25, 12, W, "lounge", [[26.6, 12]]), seat(22.9, 10.65, S, "lounge", [[22.9, 8.1]]),
  seat(22.9, 13.35, N, "lounge", [[22.9, 15.9]]));
for (const x of [14.2, 15.6, 18.4, 19.8]) SEATS.hq.push(seat(x, 9.2, S, "stand", [[x, 8.1]]));

// Furniture beside the desks: kind, centre, footprint. scene.js draws exactly these.
furn("research", "bookcase", 4.25, 0.35, 7.6, 0.5); furn("research", "globe", 7.7, 1.2, 0.7, 0.7);
furn("forge", "racks", 11.6, 0.55, 3.0, 0.8); furn("forge", "taskboard", 15.0, 0.4, 2.6, 0.3);
furn("testing", "chamber", 21.25, 1.3, 1.5, 1.5); furn("testing", "labshelf", 18.6, 0.4, 2.4, 0.5); furn("testing", "labshelf", 23.9, 0.4, 2.4, 0.5);
furn("innovation", "prototype", 29.75, 1.4, 1.6, 1.6); furn("innovation", "printer", 27.0, 0.6, 1.1, 0.8); furn("innovation", "bench", 32.4, 0.6, 2.0, 0.8);
furn("repair", "sofa", 0.75, 12, 0.9, 6.4, E); furn("repair", "gantry", 3.2, 8.3, 2.4, 1.6); furn("repair", "cart", 3.2, 15.9, 1.6, 0.8);
furn("approvals", "ownerdesk", 32.0, 9.5, 0.9, 2.4, W); furn("approvals", "plant", 33.4, 7.6, 0.6, 0.6); furn("approvals", "plant", 33.4, 11.4, 0.6, 0.6);
furn("delivery", "counter", 31.8, 14.5, 0.8, 3.2, W); furn("delivery", "parcels", 33.5, 14.5, 0.6, 4.4, W);
furn("studio", "cyclorama", 5.85, 22.4, 2.8, 2.4); furn("studio", "softbox", 7.0, 20.4, 0.5, 0.5); furn("studio", "softbox", 4.75, 20.4, 0.5, 0.5); furn("studio", "camera", 5.85, 20.1, 0.6, 0.7);
furn("finance", "vault", T3 + 10.6, 19.45, 1.2, 2.1); furn("finance", "podium", T3 + 5.85, 21.4, 1.0, 1.0); furn("finance", "plant", T3 + 10.7, 23.4, 0.6, 0.6);
furn("market", "shopshelf", 2 * T3 + 10.95, 19.3, 0.6, 2.9); furn("market", "podium", 2 * T3 + 5.85, 21.3, 1.0, 1.0); furn("market", "plant", 2 * T3 + 10.7, 23.4, 0.6, 0.6);
furn("hq", "sofa", 10.8, 9.45, 3.7, 0.95, S); furn("hq", "sofa", 10.8, 14.55, 3.7, 0.95, N); furn("hq", "lowtable", 10.8, 12, 2.2, 1.1);
furn("hq", "core", CORE[0], CORE[1], 2 * CORE[2], 2 * CORE[2]); furn("hq", "console", 17, 14.8, 2.8, 0.7);
furn("hq", "roundtable", 22.9, 12, 1.5, 1.5); furn("hq", "plant", 13.6, 14.6, 0.6, 0.6); furn("hq", "plant", 20.7, 14.7, 0.6, 0.6);
furn("hq", "plant", 13.6, 10.4, 0.6, 0.6); furn("hq", "plant", 25.2, 9.3, 0.6, 0.6); furn("hq", "plant", 25.2, 14.7, 0.6, 0.6);
export { SEATS, FURN };

// Where she goes: Jarvis at her console in Headquarters, anyone else in the room's next free seat.
export function seatOf(name, room, i) {
  if (name === "jarvis" && room === "hq") return CONSOLE;
  const list = SEATS[room] || SEATS.hq;
  if (i < list.length) return list[i];
  const b = list[list.length - 1], k = i - list.length + 1;  // more than the room seats: beside the last
  return { ...b, x: b.x + 0.35 * (k % 3), z: b.z + 0.35 * (k % 2) }; }

function ringAt([x, z]) {                                    // how far along the walkway a point is
  const [a, b, c, d] = RING, w = c - a, h = d - b;
  if (z === b) return x - a; if (x === c) return w + z - b; if (z === d) return w + h + c - x; return 2 * w + h + d - z; }
function ring(p, q) {                                        // the corners on the shorter way round
  const [a, b, c, d] = RING, w = c - a, h = d - b, L = 2 * (w + h), s = ringAt(p), f = (ringAt(q) - s + L) % L;
  const corners = [[0, [a, b]], [w, [c, b]], [w + h, [c, d]], [2 * w + h, [a, d]]], fwd = f <= L / 2, len = fwd ? f : L - f;
  return corners.map(([at, pt]) => [fwd ? (at - s + L) % L : (s - at + L) % L, pt]).filter(([k]) => k > 0 && k < len)
    .sort((m, n) => m[0] - n[0]).map(k => k[1]); }
export function route(roomA, a, roomB, b) {                  // the points from seat a to seat b
  const same = (p, q) => p[0] === q[0] && p[1] === q[1];
  const up = a.via.slice(), down = b.via.slice(); let out;
  if (roomA === roomB && roomA !== "hq") {
    let i = 0; while (i < up.length && i < down.length && same(up[i], down[i])) i++;
    const turn = i ? up[i - 1] : DOORS[roomA].in;            // where the two ways part
    out = [...up.slice(i).reverse(), turn, ...down.slice(i)];
  } else {
    const da = DOORS[roomA], db = DOORS[roomB], from = da ? da.out : up[0], to = db ? db.out : down[0];
    out = [...up.reverse(), ...(da ? [da.in, da.at, da.out] : []), ...ring(from, to), ...(db ? [db.out, db.at, db.in] : []), ...down]; }
  return [...out, [b.x, b.z]].filter((p, i, l) => !i || !same(p, l[i - 1])); }
