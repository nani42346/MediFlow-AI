import * as THREE from 'three'

/**
 * The moving agent: a small furry helper with a scrub cap and a stethoscope, drawn from basic shapes.
 * `onMove(px)` receives its distance from the resting place (negative: to the left), so the page can move the canvas.
 */
const SHELLS = 20
const FUR_VERTEX = `
  uniform float uLen; uniform float uTime;
  varying float vT; varying vec3 vP; varying vec3 vN;
  void main() {
    vT = float(gl_InstanceID) / ${(SHELLS - 1).toFixed(1)};
    vP = position;
    vN = normalize(normalMatrix * normal);
    vec3 p = position + normal * uLen * vT;
    p.y -= uLen * 0.5 * vT * vT;
    p.x += sin(uTime * 1.8 + position.y * 3.0) * uLen * 0.14 * vT * vT;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`
const FUR_FRAGMENT = `
  uniform vec3 uRoot; uniform vec3 uTip;
  varying float vT; varying vec3 vP; varying vec3 vN;
  float hash(vec3 p) { p = fract(p * 0.3183 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  void main() {
    // Turned and bent, so the strands never line up in rows.
    vec3 q = mat3(0.36, 0.48, -0.8, -0.8, 0.6, 0.0, 0.48, 0.64, 0.6) * vP * 21.0;
    q += 0.45 * sin(q.yzx * 0.9 + 1.3);
    float h = hash(floor(q));
    if (vT > 0.0 && length(fract(q) - 0.5) > 0.78 * (1.0 - vT / (0.5 + 0.5 * h))) discard;
    vec3 n = normalize(vN);
    float light = 0.72 + 0.36 * max(dot(n, normalize(vec3(-0.45, 0.8, 0.6))), 0.0);
    float rim = pow(1.0 - abs(n.z), 2.5) * 0.22;
    vec3 c = mix(uRoot, uTip, smoothstep(0.0, 0.55, vT)) * (light + 0.07 * (h - 0.5)) + rim * vec3(0.55, 0.45, 1.0);
    gl_FragColor = vec4(c, 1.0);
    #include <colorspace_fragment>
  }`

export function createAgent(host, { onMove, still }) {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.domElement.style.cssText = 'display:block;width:100%;height:100%'
  host.appendChild(renderer.domElement)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(26, 1, 0.1, 30)
  camera.position.set(0, 0.75, 8.2)
  camera.lookAt(0, 0.42, 0)
  scene.add(new THREE.HemisphereLight('#ffffff', '#b9a8f0', 2.1))
  const sun = new THREE.DirectionalLight('#ffffff', 1.9)
  sun.position.set(-3, 5, 5)
  scene.add(sun)

  // ---------- Body parts
  const time = { value: 0 }
  const fur = (length) => new THREE.ShaderMaterial({
    vertexShader: FUR_VERTEX, fragmentShader: FUR_FRAGMENT,
    uniforms: { uLen: { value: length }, uTime: time, uRoot: { value: new THREE.Color('#c3b5ee') }, uTip: { value: new THREE.Color('#fbf8ff') } },
  })
  const furry = (geometry, length, parent) => {
    const mesh = new THREE.InstancedMesh(geometry, fur(length), SHELLS)
    for (let i = 0; i < SHELLS; i += 1) mesh.setMatrixAt(i, new THREE.Matrix4())
    mesh.frustumCulled = false
    parent.add(mesh)
    return mesh
  }
  const smooth = (color, roughness = 0.6) => new THREE.MeshStandardMaterial({ color, roughness })
  const part = (geometry, material, parent, x = 0, y = 0, z = 0) => {
    const mesh = new THREE.Mesh(geometry, material)
    mesh.position.set(x, y, z)
    parent.add(mesh)
    return mesh
  }

  const root = new THREE.Group()       // turns and jumps
  const body = new THREE.Group()       // leans and breathes
  root.add(body)
  scene.add(root)

  const outline = new THREE.SplineCurve([[0, -0.95], [0.5, -0.92], [0.8, -0.6], [0.84, -0.2], [0.73, 0.2], [0.63, 0.42], [0.69, 0.7], [0.68, 1], [0.48, 1.34], [0, 1.48]].map(([x, y]) => new THREE.Vector2(x, y)))
  furry(new THREE.LatheGeometry(outline.getPoints(48).map((p) => new THREE.Vector2(Math.max(p.x, 0), p.y)), 48), 0.17, body)

  const limb = (x, y, parent) => { const g = new THREE.Group(); g.position.set(x, y, 0); parent.add(g); return g }
  const arms = [-1, 1].map((side) => {
    const g = limb(side * 0.68, 0.24, body)
    furry(new THREE.CapsuleGeometry(0.17, 0.5, 8, 20).translate(0, -0.34, 0), 0.12, g)
    return g
  })
  const feet = [-1, 1].map((side) => {
    const g = limb(side * 0.36, -0.85, root)
    furry(new THREE.SphereGeometry(0.25, 24, 16).scale(1, 0.72, 1.25).translate(0, -0.17, 0.12), 0.09, g)
    return g
  })

  // ---------- Face
  const FACE = { y: 0.82, z: 0.42, a: 0.5, b: 0.4, c: 0.52 }
  part(new THREE.SphereGeometry(1, 40, 28).scale(FACE.a, FACE.b, FACE.c), smooth('#ffe9df', 0.75), body, 0, FACE.y, FACE.z)
  const onFace = (x, y) => FACE.z + FACE.c * Math.sqrt(1 - (x / FACE.a) ** 2 - (y / FACE.b) ** 2)
  const dark = smooth('#1f1659', 0.25)
  const face = new THREE.Group()
  body.add(face)
  const eyes = [-0.19, 0.19].map((x) => {
    const eye = new THREE.Group()
    eye.position.set(x, FACE.y + 0.06, onFace(x, 0.06))
    part(new THREE.SphereGeometry(0.062, 20, 16).scale(1, 1.25, 0.5), dark, eye)
    part(new THREE.SphereGeometry(0.02, 10, 8), new THREE.MeshBasicMaterial({ color: '#ffffff' }), eye, 0.02, 0.03, 0.03)
    face.add(eye)
    return eye
  })
  const pink = new THREE.MeshBasicMaterial({ color: '#ff9fb2', transparent: true, opacity: 0.6 })
  ;[-0.31, 0.31].forEach((x) => { part(new THREE.CircleGeometry(0.068, 20), pink, body, x, FACE.y - 0.07, onFace(x, -0.07) + 0.012).rotation.y = x * 2 })
  const mouthShape = (r, arc) => new THREE.TorusGeometry(r, 0.016, 8, 20, arc).rotateZ(Math.PI + (Math.PI - arc) / 2)
  const smile = part(mouthShape(0.075, 2.4), dark, face, 0, FACE.y - 0.06, onFace(0, -0.1) + 0.005)
  const laugh = part(new THREE.CircleGeometry(0.085, 24, Math.PI, Math.PI), new THREE.MeshBasicMaterial({ color: '#8c2350' }), face, 0, FACE.y - 0.07, onFace(0, -0.1) + 0.02)
  const frown = part(mouthShape(0.075, 2).rotateZ(Math.PI), dark, face, 0, FACE.y - 0.18, onFace(0, -0.14) + 0.005)

  // ---------- Scrub cap with a cross, and a stethoscope
  const indigo = smooth('#3b2e92', 0.85)
  const lime = smooth('#d5f35b', 0.5)
  const cap = new THREE.Group()
  cap.position.set(0, 1.0, -0.04)
  cap.rotation.x = -0.14
  body.add(cap)
  part(new THREE.SphereGeometry(0.78, 40, 20, 0, Math.PI * 2, 0, 1.13), indigo, cap)
  part(new THREE.TorusGeometry(0.7, 0.035, 12, 48).rotateX(Math.PI / 2), smooth('#2c2173', 0.8), cap, 0, 0.33, 0)
  const cross = limb(0, 0.47, cap)
  cross.position.z = 0.635
  cross.rotation.x = -0.62
  part(new THREE.BoxGeometry(0.24, 0.08, 0.05), lime, cross)
  part(new THREE.BoxGeometry(0.08, 0.24, 0.05), lime, cross)
  const tube = new THREE.CatmullRomCurve3([[0, -0.08, 1.02], [-0.34, 0.1, 0.9], [-0.68, 0.38, 0.52], [-0.72, 0.5, -0.3], [0, 0.56, -0.82], [0.72, 0.5, -0.3], [0.68, 0.38, 0.52], [0.34, 0.1, 0.9]].map((p) => new THREE.Vector3(...p)), true)
  part(new THREE.TubeGeometry(tube, 80, 0.035, 8, true), dark, body)
  part(new THREE.CylinderGeometry(0.03, 0.03, 0.24, 8), dark, body, 0, -0.2, 1.03)
  part(new THREE.CylinderGeometry(0.12, 0.12, 0.06, 28).rotateX(Math.PI / 2), smooth('#d9dcec', 0.25), body, 0, -0.36, 1.05)
  part(new THREE.CylinderGeometry(0.075, 0.075, 0.07, 24).rotateX(Math.PI / 2), lime, body, 0, -0.36, 1.055)

  // ---------- Behaviour
  let mood = 'idle'
  let act = null                       // a short action: { name, until }
  let x = still ? 0 : -Math.min(window.innerWidth * 0.5, 640)
  let target = 0
  let next = 0                         // when to choose the next idle action
  let blink = 2
  let clock = 0
  let stride = 0
  const cursor = { x: 0, y: 0 }
  // Every joint eases towards its goal, so changes of action never jump.
  const pose = { turn: 0, lift: 0, lean: 0, tilt: 0, squash: 0, armL: -0.25, armR: 0.25, forward: 0, reach: 0, lookX: 0, lookY: 0 }

  const play = (name, seconds) => { act = { name, until: clock + seconds } }
  const pickIdle = () => {
    next = clock + 7 + Math.random() * 6
    const choice = Math.random()
    if (choice < 0.3) target = target ? 0 : -110
    else if (choice < 0.55) play('wave', 2)
    else if (choice < 0.8) play('hop', 0.9)
    else play('look', 2.6)
  }

  function step(dt) {
    clock += dt
    time.value = clock
    if (act && clock > act.until) { act = null; if (mood === 'idle') target = 0 }
    const gap = target - x
    const walking = Math.abs(gap) > 1
    if (walking) {
      const speed = Math.abs(gap) > 200 ? 210 : mood === 'work' ? 95 : 85
      x += Math.sign(gap) * Math.min(Math.abs(gap), speed * dt)
      stride += dt * (speed > 100 ? 13 : 9)
    } else {
      x = target
      if (mood === 'work') { if (clock > next) { target = target ? 0 : -150; next = clock + 2.4 } }
      else if (mood === 'idle' && !act) { if (!next) next = clock + 6; else if (clock > next) pickIdle() }
    }

    const swing = walking ? Math.sin(stride) : 0
    const beat = Math.sin(clock * 2.2)
    const goal = { turn: cursor.x * 0.35, lift: 0, lean: 0, tilt: 0, squash: beat * 0.012, armL: -0.25, armR: 0.25, forward: 0, reach: 0, lookX: cursor.x, lookY: cursor.y }
    if (walking) Object.assign(goal, { turn: Math.sign(gap) * 1.05, lift: Math.abs(Math.cos(stride)) * 0.07, tilt: swing * 0.07, forward: swing * 0.7, lookX: 0, lookY: 0 })
    else if (act?.name === 'wave') Object.assign(goal, { armR: 2.55 + Math.sin(clock * 13) * 0.32, tilt: 0.08 })
    else if (act?.name === 'cheer') { const j = Math.abs(Math.sin(clock * 7)); Object.assign(goal, { lift: j * 0.42, armL: -2.6 + j * 0.3, armR: 2.6 - j * 0.3, squash: (j - 0.4) * 0.07 }) }
    else if (act?.name === 'hop') goal.lift = Math.abs(Math.sin((act.until - clock) / 0.9 * Math.PI * 2)) * 0.26
    else if (act?.name === 'look') Object.assign(goal, { turn: Math.sin(clock * 2.4) * 0.6, lookX: Math.sin(clock * 2.4), lookY: 0 })
    else if (mood === 'think') Object.assign(goal, { tilt: -0.12 + beat * 0.03, reach: 1.9, armR: -0.42, lookX: 0.7, lookY: 0.8, turn: -0.15 })
    else if (mood === 'work') Object.assign(goal, { reach: 1.1 + Math.sin(clock * 11) * 0.16, turn: Math.sin(clock * 1.5) * 0.3, lookY: -0.6 })
    else if (mood === 'failed') Object.assign(goal, { lean: 0.16, armL: -0.08, armR: 0.08, lookX: 0, lookY: -0.9 })
    const ease = 1 - Math.exp(-dt * 11)
    for (const k of Object.keys(pose)) pose[k] += (goal[k] - pose[k]) * ease

    root.rotation.y = pose.turn
    root.position.y = pose.lift
    body.rotation.set(pose.lean, 0, pose.tilt)
    body.scale.set(1 - pose.squash, 1 + pose.squash, 1 - pose.squash)
    arms[0].rotation.set(pose.forward, 0, pose.armL)
    arms[1].rotation.set(-pose.forward - pose.reach, 0, pose.armR)
    feet.forEach((f, i) => {
      const phase = walking ? Math.sin(stride + i * Math.PI) : 0
      f.rotation.x += (-phase * 0.55 - f.rotation.x) * ease
      f.position.y = -0.85 + (walking ? Math.max(Math.cos(stride + i * Math.PI), 0) * 0.12 : 0)
    })
    face.position.set(pose.lookX * 0.035, pose.lookY * 0.03, 0)
    if (clock > blink + 0.14) blink = clock + 2 + Math.random() * 3
    const happy = act?.name === 'cheer' || act?.name === 'wave' || act?.name === 'hop'
    const open = clock > blink ? 0.1 : 1
    eyes.forEach((e) => { e.scale.y = open })
    laugh.visible = happy
    frown.visible = !happy && mood === 'failed'
    smile.visible = !happy && mood !== 'failed'
    onMove(x, pose.lift)
  }

  const size = () => {
    const { clientWidth: w, clientHeight: h } = host
    if (!w || !h) return
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    if (still) renderer.render(scene, camera)
  }
  const resize = new ResizeObserver(size)
  resize.observe(host)
  size()

  const onPointer = (e) => {
    const box = host.getBoundingClientRect()
    const near = (d) => Math.max(-1, Math.min(1, d / 420))
    cursor.x = near(e.clientX - box.left - box.width / 2)
    cursor.y = -near(e.clientY - box.top - box.height / 2)
  }
  let frame
  let before = performance.now()
  const loop = (now) => {
    step(Math.min((now - before) / 1000, 0.6))
    before = now
    renderer.render(scene, camera)
    frame = requestAnimationFrame(loop)
  }
  // With "reduce motion" on, the agent only changes its pose.
  const settle = () => { for (let i = 0; i < 40; i += 1) step(0.05); renderer.render(scene, camera) }
  if (still) { next = Infinity; settle() } else { window.addEventListener('pointermove', onPointer, { passive: true }); frame = requestAnimationFrame(loop) }

  return {
    setMood(value) {
      const celebrate = value === 'done' || value === 'check'
      mood = celebrate ? 'idle' : value
      act = null
      if (still) { next = Infinity; target = 0; settle(); return }
      next = clock + (value === 'work' ? 0 : 7)
      // Act out the result on the spot, then walk back to the corner.
      if (value !== 'work') target = (celebrate || value === 'failed') && x > -200 ? x : 0
      if (celebrate) play(value === 'done' ? 'cheer' : 'wave', 3.2)
    },
    wave() { if (!still) play('wave', 2) },
    dispose() {
      cancelAnimationFrame(frame)
      resize.disconnect()
      window.removeEventListener('pointermove', onPointer)
      scene.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); if (o.isInstancedMesh) o.dispose() })
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
    },
  }
}
