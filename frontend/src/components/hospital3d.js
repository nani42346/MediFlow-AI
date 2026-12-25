/** The 3D ward on the landing and sign-in pages. Every part is a loose piece that can fly in or out. */
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'

const FOV = 20
const TAN = Math.tan(THREE.MathUtils.degToRad(FOV / 2))
const C = {
  wall: '#dedad6', wallTop: '#efece9', floor: '#dcdcdc', floor2: '#d3d4d5', stripe: '#86a9ae', base: '#c3c2c4', navy: '#22416b', teal: '#1d7a70', tealDark: '#155f58', mint: '#79bfae', mintDark: '#5fa595', white: '#f4f3f0', grey: '#a9adb3', steel: '#8b929b',
  orange: '#f07f24', wood: '#d7d2cb', dark: '#1c2b40', leaf: '#3f8f46', leaf2: '#5aab55', skin: '#eab593', skin2: '#c98f6c', hair: '#33241f', silver: '#cfcac4', scrubs: '#3b78b8', scrubs2: '#2f639c', screen: '#5fe0cf',
}
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const smooth = (t) => t * t * (3 - 2 * t)
const settle = (t) => 1 - (1 - t) ** 3

/** Same "random" numbers on every visit, so the ward always comes together the same way. */
function random(seed) {
  let s = seed
  return () => { s = (s * 16807) % 2147483647; return s / 2147483647 }
}

// ---------- shapes. Each part carries its own colour, so one material can draw them all.
function paint(geometry, hex) {
  const g = geometry.index ? geometry.toNonIndexed() : geometry
  g.deleteAttribute('uv')
  const c = new THREE.Color(hex)
  const n = g.attributes.position.count
  const colors = new Float32Array(n * 3)
  for (let i = 0; i < n; i += 1) colors.set([c.r, c.g, c.b], i * 3)
  g.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  return g
}
const box = (hex, w, h, d, x = 0, y = 0, z = 0) => paint(new THREE.BoxGeometry(w, h, d).translate(x, y, z), hex)
const soft = (hex, w, h, d, x = 0, y = 0, z = 0, r = 0.06) => paint(new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2.1, h / 2.1, d / 2.1)).translate(x, y, z), hex)
const rod = (hex, r, h, x = 0, y = 0, z = 0, sides = 10, r2 = r) => paint(new THREE.CylinderGeometry(r2, r, h, sides).translate(x, y, z), hex)
const ball = (hex, r, x, y, z, sx = 1, sy = 1, sz = 1) => paint(new THREE.SphereGeometry(r, 16, 12).scale(sx, sy, sz).translate(x, y, z), hex)
const limb = (hex, r, from, to) => {
  const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to)
  const g = new THREE.CapsuleGeometry(r, a.distanceTo(b), 4, 10)
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize()))
  return paint(g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2), hex)
}
const wheel = (r, x, y, z) => paint(new THREE.CylinderGeometry(r, r, 0.07, 12).rotateZ(Math.PI / 2).translate(x, y, z), C.steel)
const merge = (parts) => mergeGeometries(parts)
const solid = (...parts) => ({ mat: 'solid', geo: merge(parts) })
const glass = (...parts) => ({ mat: 'glass', geo: merge(parts) })
const glow = (...parts) => ({ mat: 'glow', geo: merge(parts) })
const corners = (x, z, make) => [[-x, -z], [x, -z], [-x, z], [x, z]].map(([a, b]) => make(a, b))
const leaves = (count, size, y, spread, droop = 0) => Array.from({ length: count }, (_, i) => {
  const a = i * 2.4, up = 0.35 + ((i * 7) % 5) * 0.16
  const g = new THREE.SphereGeometry(size, 7, 5).scale(0.42, 1.25, 0.12).translate(0, size * 1.1, 0).rotateX(spread * (0.55 + ((i * 3) % 4) * 0.2)).rotateY(a)
  return paint(g.translate(Math.sin(a) * size * 0.35, y + up * size - droop * ((i * 5) % 7) * 0.16, Math.cos(a) * size * 0.35), i % 3 ? C.leaf : C.leaf2)
})

const mattress = [soft(C.white, 1.3, 0.24, 2.7, 0, 0.82, 0, 0.1)]
const SHAPES = {
  block: () => [solid(box('#ffffff', 1, 1, 1))],
  bed: () => [solid(
    soft('#e6e3de', 1.36, 0.16, 2.8, 0, 0.62, 0), ...mattress, soft('#ffffff', 0.95, 0.2, 0.55, 0, 1.02, -0.98, 0.1),
    soft(C.white, 1.44, 1, 0.12, 0, 0.98, -1.45), soft(C.white, 1.44, 0.62, 0.12, 0, 0.76, 1.45), soft(C.grey, 0.8, 0.12, 0.13, 0, 1.28, -1.46),
    ...[-0.71, 0.71].flatMap((x) => [soft(C.white, 0.07, 0.34, 0.95, x, 1.08, -0.62), soft(C.white, 0.07, 0.26, 0.8, x, 1.02, 0.5)]),
    box(C.steel, 0.9, 0.12, 1.9, 0, 0.42, 0), ...corners(0.52, 1.15, (x, z) => rod(C.steel, 0.05, 0.4, x, 0.36, z)), ...corners(0.52, 1.15, (x, z) => wheel(0.14, x, 0.14, z)),
  )],
  sheet: () => [solid(soft('#eceaf0', 1.34, 0.08, 1.8, 0, 0.96, 0.42, 0.04), soft('#dcdae4', 1.36, 0.1, 0.35, 0, 0.98, -0.42, 0.05))],
  ...Object.fromEntries([['patient', C.hair, C.skin], ['elder', C.silver, C.skin2]].map(([name, hair, skin]) => [name, () => [solid(
    ball(skin, 0.21, 0, 1.24, -0.95, 0.9, 1, 1.05), ball(hair, 0.23, 0, 1.24, -1.05, 1.02, 1.02, 0.95), limb('#b9d3e6', 0.27, [0, 1.06, -0.5], [0, 1.03, 0.1]),
    limb('#b9d3e6', 0.09, [-0.36, 1.12, -0.52], [-0.4, 1.1, -0.1]), limb(skin, 0.07, [-0.4, 1.12, 0], [-0.16, 1.24, 0.22]), limb('#b9d3e6', 0.09, [0.36, 1.12, -0.52], [0.4, 1.1, -0.1]), limb(skin, 0.07, [0.4, 1.12, 0], [0.16, 1.24, 0.22]),
    soft(C.white, 1.36, 0.2, 0.42, 0, 1.03, 0.16, 0.1), soft(C.mint, 1.4, 0.16, 0.95, 0, 0.99, 0.82, 0.07), ball(C.mint, 0.42, 0, 1.0, 0.7, 1.05, 0.55, 1.35), box(C.mint, 1.42, 0.4, 0.95, 0, 0.8, 0.82),
  )]])),
  headwall: () => [solid(soft('#f1efec', 2.7, 0.42, 0.12, 0, 0, 0.06), ...[-1, -0.6, -0.2, 0.2, 0.6].map((x, i) => box(i === 2 ? C.mint : C.grey, 0.2, 0.2, 0.05, x, 0, 0.14)), soft(C.grey, 1.3, 0.09, 0.2, 0, 0.72, 0.1)), glow(soft('#fff3d6', 1.24, 0.13, 0.18, 0, 0.62, 0.13))],
  monitor: () => [solid(soft(C.dark, 0.62, 0.52, 0.1, 0, 0, 0.18), box(C.steel, 0.1, 0.1, 0.2, 0, 0, 0.06)), glow(box(C.screen, 0.42, 0.03, 0.02, 0, 0.1, 0.24), box('#ffd27a', 0.34, 0.03, 0.02, -0.03, 0, 0.24), box(C.screen, 0.22, 0.03, 0.02, -0.08, -0.1, 0.24))],
  drip: () => [solid(rod(C.steel, 0.035, 2.6, 0, 1.3, 0), box(C.steel, 0.5, 0.04, 0.04, 0, 2.58, 0), soft('#dff0f7', 0.2, 0.42, 0.1, 0.2, 2.3, 0), soft('#dff0f7', 0.18, 0.36, 0.1, -0.2, 2.33, 0), soft(C.white, 0.24, 0.32, 0.2, 0, 1.5, 0.06), box(C.steel, 0.6, 0.05, 0.07, 0, 0.06, 0), box(C.steel, 0.07, 0.05, 0.6, 0, 0.06, 0))],
  ...Object.fromEntries([['cabinet', C.mint], ['cabinetOrange', C.orange]].map(([name, hex]) => [name, () => [solid(soft(C.white, 0.86, 1.05, 0.78, 0, 0.6, 0), soft(C.white, 0.94, 0.07, 0.86, 0, 1.15, 0), ...[0.88, 0.56, 0.25].map((y) => soft(hex, 0.72, 0.26, 0.06, 0, y, 0.39, 0.03)), ...[0.88, 0.56, 0.25].map((y) => box(C.white, 0.24, 0.04, 0.05, 0, y, 0.44)))]])),
  flowers: () => [solid(rod(C.white, 0.1, 0.2, 0, 0.1, 0, 12, 0.13), ...Array.from({ length: 9 }, (_, i) => ball(i % 3 ? C.orange : '#ff9d4a', 0.1, Math.sin(i * 2.4) * 0.15 * (i ? 1 : 0), 0.34 + (i % 3) * 0.07, Math.cos(i * 2.4) * 0.15 * (i ? 1 : 0))), ...leaves(5, 0.12, 0.16, 1.2))],
  plant: () => [solid(rod(C.white, 0.17, 0.32, 0, 0.16, 0, 16, 0.22), ...leaves(16, 0.26, 0.28, 0.9))],
  hanging: () => [solid(soft(C.white, 0.5, 0.34, 0.4, 0, 0.16, 0), ...leaves(18, 0.27, 0.3, 1.1), ...leaves(20, 0.22, 0.1, 1.7, 1))],
  bigPlant: () => [solid(rod(C.orange, 0.3, 0.72, 0, 0.36, 0, 20, 0.38), rod('#4a3326', 0.34, 0.04, 0, 0.72, 0, 20), ...leaves(18, 0.5, 0.7, 0.75))],
  curtain: () => {
    const shape = new THREE.Shape()
    const wave = (t) => Math.sin(t * Math.PI * 14) * 0.085
    for (let i = 0; i <= 84; i += 1) shape[i ? 'lineTo' : 'moveTo']((i / 84) * 2 - 1, wave(i / 84) + 0.03)
    for (let i = 84; i >= 0; i -= 1) shape.lineTo((i / 84) * 2 - 1, wave(i / 84) - 0.03)
    const sheet = (h, y, hex) => paint(new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false }).rotateX(-Math.PI / 2).translate(0, y, 0), hex)
    return [solid(sheet(2.15, 0.12, C.mint), sheet(0.42, 2.27, '#e9f1ee'), limb(C.steel, 0.035, [-1.1, 2.76, 0], [1.1, 2.76, 0]))]
  },
  pantry: () => [solid(
    soft(C.mintDark, 0.95, 1.2, 3.4, 0, 0.62, 0), soft(C.white, 1.05, 0.09, 3.5, 0.02, 1.27, 0), ...[-1.1, 0, 1.1].map((z) => soft(C.mint, 0.05, 0.95, 1, 0.49, 0.66, z)), ...[-1.1, 0, 1.1].map((z) => box(C.white, 0.05, 0.04, 0.35, 0.53, 1.02, z)),
    soft(C.steel, 0.6, 0.06, 0.85, 0.05, 1.31, 0.5), box('#6c747d', 0.46, 0.05, 0.7, 0.05, 1.33, 0.5), limb(C.steel, 0.035, [-0.28, 1.3, 0.5], [-0.28, 1.75, 0.5]), limb(C.steel, 0.03, [-0.28, 1.75, 0.5], [0, 1.7, 0.5]),
    soft(C.mint, 0.6, 1, 3.4, -0.2, 2.85, 0), ...[-1.1, 0, 1.1].map((z) => soft(C.mintDark, 0.04, 0.9, 1.02, 0.11, 2.85, z)),
  ), glow(box('#ffe9bf', 0.3, 0.04, 3, -0.1, 2.32, 0))],
  bin: () => [solid(rod(C.steel, 0.24, 0.8, 0, 0.4, 0, 18), rod(C.orange, 0.26, 0.1, 0, 0.84, 0, 18))],
  dispenser: () => [solid(soft(C.white, 0.34, 0.5, 0.2, 0, 0, 0.1), box(C.grey, 0.2, 0.06, 0.06, 0, -0.14, 0.2))],
  rack: () => [solid(...corners(0.62, 0.26, (x, z) => rod(C.steel, 0.03, 2.2, x, 1.1, z, 6)), ...[0.2, 0.85, 1.5, 2.12].map((y) => soft(C.grey, 1.3, 0.05, 0.58, 0, y, 0)),
    ...[[-0.3, 0.42, C.orange], [0.28, 0.42, C.white], [-0.32, 1.05, C.white], [0.3, 1.05, C.mint], [-0.28, 1.7, '#cfd8e2'], [0.3, 1.7, C.orange]].map(([x, y, hex]) => soft(hex, 0.48, 0.34, 0.42, x, y, 0, 0.04)))],
  cart: () => [solid(
    soft(C.steel, 1.35, 0.1, 0.8, 0, 0.34, 0), ...corners(0.55, 0.3, (x, z) => wheel(0.13, x, 0.14, z)), ...corners(0.6, 0.34, (x, z) => rod(C.dark, 0.03, 1.05, x, 0.86, z, 6)), soft(C.dark, 1.3, 0.07, 0.76, 0, 1.36, 0),
    rod(C.orange, 0.27, 0.55, -0.95, 0.4, 0.05, 18, 0.34), limb(C.orange, 0.03, [-0.95, 0.5, 0.05], [-0.6, 2.5, -0.1]), soft('#dfe7ea', 0.5, 0.75, 0.6, 0.32, 0.8, 0.12), soft(C.mint, 0.24, 0.34, 0.2, -0.2, 1.58, 0), soft('#5a9bd4', 0.2, 0.4, 0.2, 0.12, 1.6, 0.05), soft(C.white, 0.2, 0.3, 0.2, 0.42, 1.55, 0),
  )],
  nurse: () => [solid(
    limb(C.scrubs2, 0.15, [-0.14, 0.25, 0], [-0.14, 1.05, 0]), limb(C.scrubs2, 0.15, [0.14, 0.25, 0], [0.14, 1.05, 0]), soft(C.white, 0.22, 0.14, 0.4, -0.14, 0.08, 0.06), soft(C.white, 0.22, 0.14, 0.4, 0.14, 0.08, 0.06),
    limb(C.scrubs, 0.29, [0, 1.2, 0], [0, 1.72, 0]), limb(C.scrubs, 0.11, [-0.34, 1.82, 0], [-0.42, 1.45, 0.08]), limb(C.skin, 0.08, [-0.42, 1.4, 0.1], [-0.14, 1.5, 0.46]), limb(C.scrubs, 0.11, [0.34, 1.82, 0], [0.42, 1.45, 0.08]), limb(C.skin, 0.08, [0.42, 1.4, 0.1], [0.14, 1.5, 0.46]),
    soft(C.white, 0.5, 0.05, 0.62, 0, 1.56, 0.6, 0.02), rod(C.skin, 0.09, 0.2, 0, 2.06, 0), ball(C.skin, 0.22, 0, 2.3, 0.02), ball(C.hair, 0.245, 0, 2.35, -0.06, 1, 1, 0.95), ball(C.hair, 0.12, 0, 2.6, -0.12),
  )],
  seated: () => [solid(
    limb(C.scrubs2, 0.15, [-0.16, 0.92, 0.05], [-0.16, 0.92, 0.6]), limb(C.scrubs2, 0.15, [0.16, 0.92, 0.05], [0.16, 0.92, 0.6]), limb(C.scrubs, 0.29, [0, 1.15, 0], [0, 1.62, 0]), limb(C.scrubs, 0.11, [-0.34, 1.7, 0], [-0.38, 1.38, 0.2]), limb(C.skin2, 0.08, [-0.38, 1.36, 0.24], [-0.2, 1.42, 0.68]), limb(C.scrubs, 0.11, [0.34, 1.7, 0], [0.38, 1.38, 0.2]), limb(C.skin2, 0.08, [0.38, 1.36, 0.24], [0.2, 1.42, 0.68]),
    rod(C.skin2, 0.09, 0.2, 0, 1.96, 0), ball(C.skin2, 0.22, 0, 2.2, 0.02), ball(C.hair, 0.24, 0, 2.27, -0.05),
  )],
  chair: () => [solid(soft(C.teal, 0.8, 0.16, 0.78, 0, 0.72, 0.05), soft(C.teal, 0.78, 0.95, 0.14, 0, 1.3, -0.38), rod(C.steel, 0.06, 0.5, 0, 0.42, 0), box(C.dark, 0.8, 0.07, 0.1, 0, 0.14, 0), box(C.dark, 0.1, 0.07, 0.8, 0, 0.14, 0), ...corners(0.36, 0.02, (x) => wheel(0.07, x, 0.07, 0)))],
  computer: () => [solid(soft(C.dark, 1, 0.62, 0.07, 0, 0.55, 0, 0.03), box(C.dark, 0.1, 0.26, 0.08, 0, 0.18, -0.04), soft(C.dark, 0.42, 0.05, 0.26, 0, 0.03, 0), soft(C.white, 0.7, 0.04, 0.24, 0, 0.03, 0.4, 0.02))],
  binders: () => [solid(...Array.from({ length: 7 }, (_, i) => soft([C.orange, C.white, C.grey, C.orange, '#6d8fb5', C.grey, C.orange][i], 0.12, 0.44 + (i % 2) * 0.05, 0.36, -0.42 + i * 0.14, 0.24, 0, 0.02)), box(C.grey, 1.08, 0.05, 0.42, 0, 0.02, 0))],
  files: () => [solid(soft(C.white, 1.9, 1.5, 0.75, 0, 0.76, 0), soft(C.mintDark, 2, 0.09, 0.85, 0, 1.55, 0), ...[-0.62, 0, 0.62].flatMap((x, i) => [0.35, 0.78, 1.2].map((y) => soft(i === 1 && y < 1 ? C.orange : '#dadde0', 0.54, 0.36, 0.05, x, y, 0.38, 0.03))))],
  papers: () => [solid(soft(C.white, 0.5, 0.05, 0.36, 0, 0.03, 0, 0.02), soft(C.orange, 0.36, 0.1, 0.28, 0.36, 0.06, 0.1, 0.03))],
  door: () => [solid(...[-1.8, 0, 1.8].map((x) => box(C.navy, x ? 0.2 : 0.16, 3.1, 0.2, x, 1.55, 0)), box(C.navy, 3.8, 0.24, 0.22, 0, 3.12, 0), ...[-0.9, 0.9].flatMap((x) => [box(C.navy, 1.62, 0.2, 0.14, x, 0.1, 0), box(C.navy, 0.12, 2.9, 0.14, x - 0.76, 1.5, 0), box(C.navy, 0.12, 2.9, 0.14, x + 0.76, 1.5, 0)]), ...[-0.2, 0.2].map((x) => limb('#e8d5b0', 0.035, [x, 1.1, 0.16], [x, 1.9, 0.16]))), glass(box('#a9cfcb', 1.5, 2.8, 0.05, -0.9, 1.6, 0), box('#a9cfcb', 1.5, 2.8, 0.05, 0.9, 1.6, 0))],
}
/** Navy-framed glass panel of any size, for example "glass 2.3 1.5 2" (width, height, panes). */
function glassPanel(w, h, panes) {
  const t = 0.1
  const posts = Array.from({ length: panes + 1 }, (_, i) => box(C.navy, t, h, t, -w / 2 + (i * w) / panes, h / 2, 0))
  return [solid(...posts, box(C.navy, w + t, t, t + 0.02, 0, h, 0), box(C.navy, w + t, t, t + 0.02, 0, 0.06, 0)), glass(box('#9fc9c6', w, h - 0.1, 0.04, 0, h / 2, 0))]
}
/** The nurse station: a rounded ring cut into pieces, with a worktop and a light along the floor. */
const DESK = { x: 3.35, z: 2.5, r: 1.75, cuts: 12 }
function deskPiece(i) {
  const outline = (grow) => {
    const x = DESK.x + grow, z = DESK.z + grow, r = Math.max(0.3, DESK.r + grow)
    const s = new THREE.Shape()
    s.moveTo(x, -z + r); s.lineTo(x, z - r); s.absarc(x - r, z - r, r, 0, Math.PI / 2); s.lineTo(-x + r, z); s.absarc(-x + r, z - r, r, Math.PI / 2, Math.PI); s.lineTo(-x, -z + r); s.absarc(-x + r, -z + r, r, Math.PI, Math.PI * 1.5); s.lineTo(x - r, -z); s.absarc(x - r, -z + r, r, Math.PI * 1.5, Math.PI * 2)
    return new THREE.Path(s.getSpacedPoints(DESK.cuts * 8)).getSpacedPoints(DESK.cuts * 8)
  }
  const slab = (out, inn, h, y, hex, gap = 0) => {
    const a = outline(out).slice(i * 8, i * 8 + 9), b = outline(inn).slice(i * 8, i * 8 + 9)
    if (gap) { a[8] = a[8].clone().lerp(a[7], gap); b[8] = b[8].clone().lerp(b[7], gap) }
    const s = new THREE.Shape([...a, ...b.reverse()])
    return paint(new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: false }).rotateX(-Math.PI / 2).translate(0, y, 0), hex)
  }
  return [solid(slab(0, -0.18, 1.3, 0.12, C.teal, 0.12), slab(-0.03, -0.17, 1.3, 0.12, C.tealDark), slab(0.1, -0.85, 0.12, 1.42, C.white)), glow(slab(0.04, -0.1, 0.07, 0.02, '#ffdf9e'))]
}

/** Decide where everything stands. `at` (0 to 1) is when the piece arrives while the ward is being built. */
function plan() {
  const pieces = []
  const add = (kind, x, y, z, at, turn = 0, extra = {}) => { pieces.push({ kind, x, y, z, at, turn, scale: [1, 1, 1], ...extra }) }
  const block = (hex, w, h, d, x, y, z, at) => add('block', x, y + h / 2, z, at, 0, { scale: [w, h, d], color: hex })
  /** A wall from one point to another, in short lengths, with a light cap on top. */
  const wall = (x0, z0, x1, z1, h, at, thick = 0.34) => {
    const along = Math.abs(x1 - x0) > Math.abs(z1 - z0)
    const length = along ? x1 - x0 : z1 - z0
    const n = Math.max(1, Math.round(length / 2.4))
    for (let i = 0; i < n; i += 1) {
      const m = ((i + 0.5) * length) / n, s = length / n
      const [w, d, x, z] = along ? [s, thick, x0 + m, z0] : [thick, s, x0, z0 + m]
      block(C.wall, w, h, d, x, -0.02, z, at + i * 0.018); block(C.wallTop, w + 0.02, 0.07, d + 0.03, x, h - 0.02, z, at + i * 0.018 + 0.02)
    }
  }
  const pane = (x0, z0, x1, z1, h, panes, at, y = 0) => {
    const along = Math.abs(x1 - x0) > Math.abs(z1 - z0)
    const w = Math.round((along ? x1 - x0 : z1 - z0) * 100) / 100
    add(`glass ${w} ${h} ${panes}`, (x0 + x1) / 2, y, (z0 + z1) / 2, at, along ? 0 : Math.PI / 2)
  }

  // Floor: a base and tiles, laid from the back corner forward
  const floors = [[-9.2, -9.2, 4.7, 8.1], [4.7, -7, 9.6, 6.4], [-6.4, 8.1, -1.4, 10.4], [-0.2, 8.1, 4.7, 9.7]]
  floors.forEach(([x0, z0, x1, z1], k) => {
    block(C.base, x1 - x0 + 0.3, 0.4, z1 - z0 + 0.3, (x0 + x1) / 2, -0.62, (z0 + z1) / 2, k * 0.02)
    const nx = Math.round((x1 - x0) / 2.3), nz = Math.max(1, Math.round((z1 - z0) / 2.3))
    const w = (x1 - x0) / nx, d = (z1 - z0) / nz
    for (let i = 0; i < nx; i += 1) for (let j = 0; j < nz; j += 1) { const x = x0 + (i + 0.5) * w, z = z0 + (j + 0.5) * d; block((i + j) % 2 ? C.floor : C.floor2, w - 0.015, 0.2, d - 0.015, x, -0.21, z, 0.03 + ((x + z + 18) / 38) * 0.15) }
  })
  block(C.stripe, 0.55, 0.02, 11.6, -4.25, 0, 0.2, 0.24); block(C.stripe, 9.2, 0.02, 0.55, 0.1, 0, -4.4, 0.25); block(C.stripe, 0.4, 0.02, 3, 0.1, 0, 8.1, 0.26); block(C.stripe, 0.4, 0.02, 3, 4.2, 0, 8.1, 0.26)

  // Walls
  wall(-9.2, -9.2, -9.2, 5.9, 3.5, 0.18); wall(-9.2, -9.2, -4.6, -9.2, 3.5, 0.16); wall(-0.7, -9.2, 4.7, -9.2, 3.5, 0.2); wall(4.7, -9.2, 4.7, -4.7, 3.5, 0.24)
  wall(4.9, -7, 9.6, -7, 3.3, 0.27); wall(9.6, -7, 9.6, -2.1, 0.75, 0.3); wall(4.9, 1, 9.6, 1, 3.1, 0.31); wall(9.6, 1, 9.6, 6.4, 0.75, 0.33); wall(4.7, 6.4, 9.6, 6.4, 0.75, 0.35)
  wall(-6.4, 5.9, -6.4, 10.4, 2.6, 0.29); wall(-6.4, 10.4, -1.4, 10.4, 0.75, 0.34); wall(-1.4, 8.1, -1.4, 10.4, 1.5, 0.33); wall(-9.2, 5.9, -6.4, 5.9, 0.75, 0.3)
  wall(-9, -3.9, -7, -3.9, 3.1, 0.26); wall(-9, 1.1, -7.2, 1.1, 3.1, 0.28); wall(-0.2, -9, -0.2, -7.4, 3.1, 0.26); wall(4.7, 6.6, 4.7, 9.7, 0.75, 0.35); wall(-1.4, 8, -0.3, 8, 1.5, 0.34)
  block(C.orange, 0.2, 0.4, 2.2, -9.45, 0.5, 4.2, 0.45)

  // Glass panels and doors
  pane(-6.9, -3.9, -4.6, -3.9, 1.6, 2, 0.4); pane(-7.1, 1.1, -4.6, 1.1, 1.6, 2, 0.41); pane(-4.6, 4.1, -4.6, 5.9, 1.5, 2, 0.42); pane(-6.3, 5.9, -1.4, 5.9, 2.2, 3, 0.43)
  pane(-0.2, -7.3, -0.2, -5, 1.8, 2, 0.4); pane(4.9, -4.4, 4.9, -2.2, 1.5, 2, 0.42); pane(9.6, -6.7, 9.6, -2.3, 1, 4, 0.44, 0.75); pane(4.8, 1.3, 4.8, 3.6, 1.9, 2, 0.43); pane(9.6, 1.4, 9.6, 6.2, 0.95, 4, 0.45, 0.75); pane(5, 6.4, 9.4, 6.4, 0.95, 4, 0.46, 0.75); pane(-6.1, 10.4, -1.7, 10.4, 0.75, 3, 0.46, 0.75)
  add('door', 2.2, 0, 8, 0.48); add('door', -2.65, 0, -9.2, 0.4)
  block('#c9c7c8', 4, 3.1, 0.2, -2.65, 0, -11, 0.2); block(C.base, 4.2, 0.4, 2, -2.65, -0.42, -10.1, 0.12); add('rack', -3.4, 0, -10.4, 0.5); add('rack', -1.9, 0, -10.4, 0.52)

  /** One patient room, seen from its head wall: `turn` points the bed away from that wall. */
  const room = (x, z, turn, at, { who, side = 1, orange, green, cloth = -1 }) => {
    const put = (kind, lx, y, lz, t, spin = 0) => add(kind, x + lx * Math.cos(turn) + lz * Math.sin(turn), y, z - lx * Math.sin(turn) + lz * Math.cos(turn), t, turn + spin)
    put('headwall', 0, 1.95, 0.18, at); put('monitor', 1.55 * side, 1.95, 0.18, at + 0.02)
    put('bed', 0, 0, 1.9, at + 0.05)
    put(orange ? 'cabinetOrange' : 'cabinet', 1.42 * side, 0, 0.72, at + 0.08); put(green ? 'plant' : 'flowers', 1.42 * side, 1.18, 0.72, at + 0.1)
    put('drip', -1.12 * side, 0, 0.75, at + 0.1); put('curtain', 2 * cloth, 0, 1.35, at + 0.07, Math.PI / 2)
    put(who ?? 'sheet', 0, 0, 1.9, who ? 0.77 : at + 0.1)
  }
  room(-9, 3.6, Math.PI / 2, 0.5, { who: 'elder', side: -1, cloth: 1 }); room(-9, -1.4, Math.PI / 2, 0.52, { who: 'patient', side: -1, cloth: 1, orange: true, green: true })
  room(2.3, -9, 0, 0.55, { who: 'elder' }); room(7.4, -6.8, 0, 0.58, { side: -1, cloth: 1 }); room(7.2, 1.2, 0, 0.6, { who: 'patient' }); room(-3.7, 6, 0, 0.62, { side: -1, cloth: 1, green: true })

  // Pantry corner, equipment and plants
  add('pantry', -8.5, 0, -6.6, 0.54); add('hanging', -8.6, 3.4, -5.4, 0.7); add('bin', -5.1, 0, -8.6, 0.66); add('dispenser', -5.6, 1.9, -9, 0.64)
  add('cart', 3.7, 0, -3, 0.73, 0.5); add('rack', 4, 0, 7.4, 0.7, Math.PI / 2, { scale: [0.8, 0.8, 0.8] }); add('bigPlant', -0.6, 0, 8.9, 0.72)

  // Nurse station
  for (let i = 0; i < DESK.cuts; i += 1) add(`desk ${i}`, 0.2, 0, 0.3, 0.42 + i * 0.012)
  add('files', 0, 0, -1, 0.6, Math.PI * 0.02); add('binders', -2.55, 1.54, 0.3, 0.66, Math.PI / 2); add('binders', 0.1, 1.6, -1.05, 0.67)
  add('computer', -1.35, 1.54, 2.3, 0.65, Math.PI); add('computer', 3, 1.54, 0.8, 0.66, -Math.PI / 2); add('computer', 1.4, 1.54, 2.35, 0.67, Math.PI); add('papers', 0.1, 1.54, 2.35, 0.7, 0.3); add('papers', 3.05, 1.54, -0.7, 0.7, 1.2)
  add('plant', -0.75, 1.54, 2.5, 0.7); add('hanging', -2.4, 1.5, 1.9, 0.71, 0.8, { scale: [0.8, 0.8, 0.8] })
  add('chair', 1.4, 0, 1.05, 0.68); add('seated', 1.4, 0, 1.08, 0.79); add('nurse', -1.35, 0, 0.6, 0.78, 0.9)

  // Spare parts only exist while things are in the air, and for the closing picture
  const loose = ['bed', 'cabinet', 'plant', 'monitor', 'drip', 'curtain', 'rack', 'chair', 'cabinetOrange', 'flowers', 'computer', 'binders', 'bin', 'bigPlant', 'cart', 'nurse', 'glass 2.3 1.6 2', 'papers']
  for (let i = 0; i < 126; i += 1) add(loose[(i * 5 + Math.floor(i / 18)) % loose.length], 0, 0, 0, 0.1 + ((i * 7) % 60) / 100, 0, { spare: true })
  return pieces
}

/**
 * Build the scene inside `holder`. Returns the controls the page uses:
 * `target` { built, orbit, ring } follow the scroll, `dispose` cleans up.
 */
export function createHospital(holder, { labels = new Map(), reduced = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFShadowMap
  holder.append(renderer.domElement)

  const scene = new THREE.Scene()
  scene.add(new THREE.HemisphereLight('#ffffff', '#8fa3bd', 1.7))
  const sun = new THREE.DirectionalLight('#fff4e3', 2)
  sun.position.set(-7, 30, 17)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow.camera, { left: -17, right: 17, top: 17, bottom: -17, near: 1, far: 80 })
  sun.shadow.normalBias = 0.04
  sun.shadow.radius = 3
  scene.add(sun)
  const camera = new THREE.PerspectiveCamera(FOV, 1, 1, 900)

  // One instanced mesh per shape keeps hundreds of pieces cheap to draw
  const materials = {
    solid: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.72 }),
    glass: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.15, transparent: true, opacity: 0.38, depthWrite: false }),
    glow: new THREE.MeshBasicMaterial({ vertexColors: true }),
  }
  const rand = random(20261224)
  const kinds = {}
  for (const p of plan()) (kinds[p.kind] ??= { items: [] }).items.push(p)
  const make = (name) => {
    const [word, ...n] = name.split(' ')
    return word === 'glass' ? glassPanel(...n.map(Number)) : word === 'desk' ? deskPiece(Number(n[0])) : SHAPES[name]()
  }
  for (const [name, kind] of Object.entries(kinds)) {
    kind.parts = make(name).map(({ geo, mat }) => {
      const mesh = new THREE.InstancedMesh(geo, materials[mat], kind.items.length)
      mesh.castShadow = mat === 'solid'; mesh.receiveShadow = mat === 'solid'; mesh.frustumCulled = false
      scene.add(mesh)
      return mesh
    })
    const g = kind.parts[0].geometry
    g.computeBoundingSphere()
    kind.radius = g.boundingSphere.radius
    kind.middle = g.boundingSphere.center
    kind.items.forEach((p, i) => {
      p.index = i
      p.home = new THREE.Vector3(p.x, p.y, p.z)
      p.homeTurn = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), p.turn)
      p.size = new THREE.Vector3(...p.scale)
      const big = Math.max(...p.scale)
      p.chip = big > 1.6 ? 1.6 / big : 0.8                       // walls and floor shrink to chips in the air
      const a = rand() * Math.PI * 2
      const r = 9 + rand() * 20
      p.away = new THREE.Vector3(Math.cos(a) * r * 1.2, -7 + rand() * 20, Math.sin(a) * r * 1.2)
      if (p.spare) p.home.copy(p.away).multiplyScalar(0.6)
      p.axis = new THREE.Vector3(rand() - 0.5, rand() - 0.5, rand() - 0.5).normalize()
      p.spin = 1 + rand() * 4
      p.speed = 0.08 + rand() * 0.2
      if (p.color) kind.parts[0].setColorAt(i, new THREE.Color(p.color))
    })
  }
  const parade = Object.values(kinds).flatMap((k) => k.items.filter((p) => p.spare).map((p, i) => [i, p])).sort((a, b) => a[0] - b[0]).map(([, p]) => p)

  const now = { built: reduced ? 1 : 0, orbit: 0, ring: 0, px: 0, py: 0 }
  const target = { built: 1, orbit: 0, ring: 0, px: 0, py: 0 }
  const view = { w: 1, h: 1 }
  let intro = reduced ? 1 : 0
  let clock = performance.now()
  let time = 0
  let frame = 0
  let dirty = true
  const spots = { a: [-9, 3.6, 3.6], b: [-9, 3.6, -1.4], c: [2.3, 3.6, -9], d: [7.4, 3.4, -7], e: [7.2, 3.2, 1], f: [-3.7, 2.4, 5.9], desk: [-1.2, 2.9, -1] }

  const pose = { pos: new THREE.Vector3(), look: new THREE.Vector3() }
  const v = new THREE.Vector3(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), s = new THREE.Vector3(), m = new THREE.Matrix4(), spot = new THREE.Vector3(), one = new THREE.Vector3()

  function resize() {
    view.w = holder.clientWidth || 1; view.h = holder.clientHeight || 1
    renderer.setSize(view.w, view.h)
    camera.aspect = view.w / view.h
    camera.updateProjectionMatrix()
    layoutSlots()
    dirty = true
  }
  /** Places for the closing picture: a frame of small items around the text. */
  function layoutSlots() {
    const H = 2 * 40 * TAN
    const W = H * camera.aspect
    const head = (H * 84) / view.h                            // leave the page header and footer free
    const rows = 8
    const cell = (H - 2 * head) / rows
    const cols = Math.max(4, Math.floor(W / cell))
    const deep = camera.aspect > 1 ? Math.min(4, Math.floor(cols / 4.5)) : 0
    const slots = []
    for (let r = 0; r < rows; r += 1) for (let c = 0; c < cols; c += 1) {
      const edge = r === 0 || r >= rows - (camera.aspect > 1 ? 1 : 2)
      if (edge || c < deep || c >= cols - deep) slots.push([((c + 0.5) / cols - 0.5) * W, H / 2 - head - (r + 0.5) * cell, cell])
    }
    parade.forEach((p, i) => { p.slot = slots[i] ?? null })
  }
  function placeCamera() {
    const wide = camera.aspect > 1.1
    const k = smooth(clamp(now.orbit * 12)) * (1 - smooth(now.ring))
    const mix = (a, b) => a + (b - a) * k
    const width = wide ? mix(48, 44) : 29
    const height = wide ? mix(25.5, 28.5) : 34
    const d = Math.max(width / camera.aspect, height) / (2 * TAN)
    const yaw = Math.PI / 4 + k * (0.42 - now.orbit * 0.5) + now.px * 0.09
    const lift = 0.72 + now.py * 0.05                       // how far the camera looks down, in radians
    // Slide sideways so the text has room: the ward stands to the right of the headline
    const W = 2 * d * TAN * camera.aspect
    const slide = wide ? mix(-0.2, -0.015) * W : 0
    pose.look.set(0.2 + Math.cos(yaw) * slide, wide ? 0.6 : mix(5.2, 1), 0.4 - Math.sin(yaw) * slide)
    pose.pos.set(Math.sin(yaw) * Math.cos(lift), Math.sin(lift), Math.cos(yaw) * Math.cos(lift)).multiplyScalar(d).add(pose.look)
    camera.position.copy(pose.pos)
    camera.lookAt(pose.look)
    camera.updateMatrixWorld()
  }
  function placePieces() {
    const c = smooth(clamp(now.ring))
    for (const kind of Object.values(kinds)) {
      for (const p of kind.items) {
        const e = settle(clamp((now.built - p.at) / 0.21))
        v.lerpVectors(p.away, p.home, e)
        v.y += Math.sin(time * p.speed * 2 + p.spin) * 0.5 * (1 - e)
        q.setFromAxisAngle(p.axis, (p.spin + time * p.speed) * (1 - e)).multiply(p.homeTurn)
        s.copy(p.size).multiplyScalar(p.spare ? 0.8 * (1 - e) : p.chip + (1 - p.chip) * e)
        if (c > 0) {
          if (p.slot) {
            const [x, y, cell] = p.slot
            const scale = (cell * 0.4) / kind.radius
            q2.setFromEuler(new THREE.Euler(0.45, p.spin * 1.7 + Math.sin(time * p.speed + p.spin) * 0.5, 0)).premultiply(camera.quaternion)
            spot.copy(kind.middle).multiplyScalar(-scale).applyQuaternion(q2).add(one.set(x, y, -40).applyMatrix4(camera.matrixWorld))
            v.lerp(spot, c); q.slerp(q2, c); s.lerp(one.set(scale, scale, scale), c)
          } else s.multiplyScalar(1 - clamp(c * 1.6))
        }
        m.compose(v, q, s)
        for (const mesh of kind.parts) mesh.setMatrixAt(p.index, m)
      }
      for (const mesh of kind.parts) mesh.instanceMatrix.needsUpdate = true
    }
  }
  function placeLabels() {
    const show = clamp((now.built - 0.9) * 12) * (1 - clamp(now.ring * 4))
    for (const [id, at] of Object.entries(spots)) {
      const el = labels.get(id)
      if (!el) continue
      v.set(...at).project(camera)
      el.style.opacity = show
      el.style.transform = `translate(-50%, -100%) translate(${((v.x + 1) / 2) * view.w}px, ${((1 - v.y) / 2) * view.h}px)`
    }
  }
  function tick(t) {
    frame = requestAnimationFrame(tick)
    const dt = Math.min(0.7, Math.max(0, (t - clock) / 1000))      // real time, so a slow device still finishes on time
    clock = t
    if (intro < 1) intro = Math.min(1, intro + dt / 4.4)
    const goal = { ...target, built: Math.min(target.built, intro) }
    let moving = dirty
    for (const key of Object.keys(now)) {
      const gap = goal[key] - now[key]
      if (Math.abs(gap) > 0.0004) { now[key] += key === 'built' && intro < 1 ? gap : gap * (1 - Math.exp(-dt * 7)); moving = true } else now[key] = goal[key]
    }
    const loose = !reduced && (now.built < 0.99 || now.ring > 0)
    if (!moving && !loose) return
    if (loose) time += dt
    placeCamera()
    placePieces()
    placeLabels()
    renderer.render(scene, camera)
    dirty = false
  }

  const onMove = (e) => { if (e.pointerType === 'mouse' && !reduced) { target.px = e.clientX / window.innerWidth - 0.5; target.py = e.clientY / window.innerHeight - 0.5 } }
  window.addEventListener('pointermove', onMove)
  const watcher = new ResizeObserver(resize)
  watcher.observe(holder)
  resize()
  frame = requestAnimationFrame(tick)

  return {
    target,
    dispose() {
      cancelAnimationFrame(frame)
      watcher.disconnect()
      window.removeEventListener('pointermove', onMove)
      for (const kind of Object.values(kinds)) for (const mesh of kind.parts) { mesh.geometry.dispose(); mesh.dispose() }
      for (const x of Object.values(materials)) x.dispose()
      sun.shadow.map?.dispose()
      renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove()
    },
  }
}
