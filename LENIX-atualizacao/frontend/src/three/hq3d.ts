import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import type { State } from "../lib";
import { BASE, DESKS, FH, OFFICES, OUTLINE, TABLE, floorY, placeFloor, seatAt, type Spot } from "./plan";

export type Quality = "baixa" | "media" | "alta";
const BLUE = 0x2d7dff, ICE = 0x9fd2ff;
const SKIN = [0xf1c9a5, 0xd9a47a, 0xb57a4f, 0x8a5836, 0x5f3a22], HAIR = [0x17110d, 0x2c1c12, 0x4a2f1b, 0x6d4a2a, 0x8b8b92], SUIT = [0x2b3a5e, 0x47546f, 0x7a8799, 0x355f8a, 0x5c4a6e, 0x2f6360, 0x8c99ad, 0x3b3f4d];
const ACTIVE = ["trabalhando", "revisando", "treinando", "reuniao"];

/** Acumula peças simples e as funde em uma malha só por material: poucas chamadas de desenho. */
class Bag {
  g: T.BufferGeometry[] = []; private m = new T.Matrix4(); private q = new T.Quaternion(); private e = new T.Euler();
  add(g: T.BufferGeometry, c: number, x: number, y: number, z: number, ry = 0, rx = 0, rz = 0) {
    if (g.index) g = g.toNonIndexed(); else g = g.clone(); this.m.compose(new T.Vector3(x, y, z), this.q.setFromEuler(this.e.set(rx, ry, rz)), new T.Vector3(1, 1, 1)); g.applyMatrix4(this.m);
    const n = g.attributes.position.count, k = new T.Color(c), a = new Float32Array(n * 3); for (let i = 0; i < n; i++) k.toArray(a, i * 3); g.setAttribute("color", new T.BufferAttribute(a, 3)); g.deleteAttribute("uv"); this.g.push(g); return this;
  }
  box(c: number, w: number, h: number, d: number, x: number, y: number, z: number, ry = 0) { return this.add(new T.BoxGeometry(w, h, d), c, x, y, z, ry); }
  cyl(c: number, r1: number, r2: number, h: number, x: number, y: number, z: number, s = 10) { return this.add(new T.CylinderGeometry(r1, r2, h, s), c, x, y, z); }
  mesh(mat: T.Material) { const m = new T.Mesh(mergeGeometries(this.g), mat); this.g.forEach(g => g.dispose()); return m; }
}

function sign(draw: (c: CanvasRenderingContext2D, w: number, h: number) => void, w: number, h: number) { const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d")!, w, h); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t; }
function mark(c: CanvasRenderingContext2D, x: number, y: number, s: number) {
  c.save(); c.translate(x, y); c.scale(s / 48, s / 48); c.translate(-8, -8); const g = c.createLinearGradient(12, 12, 46, 52); g.addColorStop(0, "#c4e6ff"); g.addColorStop(1, "#2d7dff");
  c.fillStyle = g; c.fill(new Path2D("M19 12h9l-4 25c-.6 4 1 6 5 6h13l-1.500 9H25c-9 0-13-5-11.600-13.500Z")); c.fillStyle = "#3b86ff"; c.fill(new Path2D("M36 18h9l-2.600 16h9L50 41H32.400Z")); c.restore();
}
const FONT = (w: number, s: number) => `${w} ${s}px "Saira Variable", sans-serif`;

export class Hq3D {
  r: T.WebGLRenderer; scene = new T.Scene(); cam = new T.PerspectiveCamera(42, 1, .1, 700); ctl: OrbitControls; composer?: EffectComposer; bloom?: UnrealBloomPass;
  floors: { n: number; g: T.Group; glass: T.Object3D; lite: T.Mesh; led: T.Mesh }[] = []; crown = new T.Group(); outside = new T.Group(); detail?: T.Group; cabin!: T.Mesh; shaft = new T.Group();
  q: Quality; sel: number | null = null; walk = false; state?: State; spots = new Map<number, Spot & { floor: number }>(); people: { pose: "pe" | "sentado"; part: string; m: T.InstancedMesh }[] = []; lamps?: T.InstancedMesh; order: State["agentes"] = [];
  labels: { id: number; el: HTMLElement; p: T.Vector3 }[] = []; onAgent: (id: number) => void = () => {}; onFloor: (n: number) => void = () => {}; keys = new Set<string>(); yaw = Math.PI; pitch = 0;
  private tw?: { t: number; d: number; a: T.Vector3; b: T.Vector3; ta: T.Vector3; tb: T.Vector3 }; private raf = 0; private last = performance.now(); private time = 0; private ro: ResizeObserver; private off: (() => void)[] = []; private acc = 0; private cabY = 0; private top = 12; private dirty = true; private reduce = matchMedia("(prefers-reduced-motion: reduce)").matches; private water: T.Object3D[] = []; private rotor?: T.Object3D;
  mats = { metal: new T.MeshStandardMaterial({ color: 0x0c1428, metalness: .85, roughness: .34 }), dark: new T.MeshStandardMaterial({ color: 0x070c19, metalness: .6, roughness: .5 }), led: new T.MeshBasicMaterial({ color: 0x5aa8ff }), lit: new T.MeshBasicMaterial({ vertexColors: true }), room: new T.MeshStandardMaterial({ vertexColors: true, roughness: .72, metalness: .05 }), glow: new T.MeshBasicMaterial({ vertexColors: true }),
    glass: new T.MeshPhysicalMaterial({ color: 0x6fa8ff, metalness: .1, roughness: .06, transparent: true, opacity: .13, depthWrite: false, side: T.DoubleSide }), pane: new T.MeshPhysicalMaterial({ color: 0x9cc9ff, roughness: .1, transparent: true, opacity: .2, depthWrite: false, side: T.DoubleSide }) };

  constructor(public canvas: HTMLCanvasElement, public layer: HTMLElement, q: Quality) {
    this.q = q; this.r = new T.WebGLRenderer({ canvas, antialias: q !== "baixa", powerPreference: q === "alta" ? "high-performance" : "default" }); this.r.toneMapping = T.ACESFilmicToneMapping; this.r.toneMappingExposure = 1.15;
    this.scene.background = this.sky(); this.scene.fog = new T.Fog(0x0a1a48, 95, 340); const pm = new T.PMREMGenerator(this.r); this.scene.environment = pm.fromScene(new RoomEnvironment(), .04).texture; this.scene.environmentIntensity = .28; pm.dispose();
    this.scene.add(new T.HemisphereLight(0x9cc2ff, 0x0a1230, 1.5)); const d = new T.DirectionalLight(0xcfe2ff, 1.6); d.position.set(20, 60, 40); this.scene.add(d);
    this.ctl = new OrbitControls(this.cam, canvas); this.ctl.enableDamping = true; this.ctl.maxPolarAngle = 1.52; this.ctl.minDistance = 5; this.ctl.maxDistance = 130; this.ctl.zoomToCursor = true;
    this.build(); this.events(); this.setQuality(q); this.ro = new ResizeObserver(() => this.resize()); this.ro.observe(canvas.parentElement!); this.resize(); this.home(0); this.loop();
  }

  private sky() { return sign((c, w, h) => { const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, "#020615"); g.addColorStop(.5, "#081a4d"); g.addColorStop(.72, "#1b479e"); g.addColorStop(1, "#071233"); c.fillStyle = g; c.fillRect(0, 0, w, h); c.fillStyle = "#cfe2ff"; for (let i = 0; i < 60; i++) { c.globalAlpha = .15 + Math.random() * .5; c.fillRect(Math.random() * w, Math.random() * h * .45, 1, 1); } }, 256, 512); }

  // ---------- construção ----------
  private shape(s = 1, hole?: number) { const f = (k: number, P: T.Path) => { OUTLINE.forEach(([x, z], i) => i ? P.lineTo(x * k, -z * k) : P.moveTo(x * k, -z * k)); P.closePath(); return P; }; const a = f(s, new T.Shape()) as T.Shape; if (hole) a.holes.push(f(hole, new T.Path())); return a; }
  private slab(h: number, s = 1, hole?: number) { const g = new T.ExtrudeGeometry(this.shape(s, hole), { depth: h, bevelEnabled: false }); g.rotateX(-Math.PI / 2); return g; }

  /** Fita de LED: uma barra por aresta (um anel recortado se cruza no recuo do elevador). */
  private strip(k: number, h = .09) { const b = new Bag(); OUTLINE.forEach(([x, z], i) => { const [a, c] = OUTLINE[(i + 1) % OUTLINE.length]; b.box(0, Math.hypot(a - x, c - z) * k + .04, h, .07, (x + a) / 2 * k, h / 2, (z + c) / 2 * k, -Math.atan2(c - z, a - x)); }); return mergeGeometries(b.g); }

  private build() {
    const M = this.mats, slab = this.slab(.46, 1.02), led = this.strip(1.026), gl = new Bag(), mu = new Bag(), lite = new Bag();
    OUTLINE.forEach(([x, z], i) => { const [a, b] = OUTLINE[(i + 1) % OUTLINE.length], w = Math.hypot(a - x, b - z), ry = -Math.atan2(b - z, a - x), n = Math.max(1, Math.round(w / 2.4)); gl.add(new T.PlaneGeometry(w, FH - .46), 0xffffff, (x + a) / 2, .46 + (FH - .46) / 2, (z + b) / 2, ry); for (let k = 0; k <= n; k++) mu.box(0xffffff, .07, FH - .46, .11, x + (a - x) * k / n, .46 + (FH - .46) / 2, z + (b - z) * k / n, ry); });
    const glassG = mergeGeometries(gl.g), mulG = mergeGeometries(mu.g);
    // interior visto de longe: luz, móveis e telas em uma malha única
    lite.add(this.slab(.04, .985), 0x8e9cc0, 0, .47, 0); lite.box(0xb9c6e4, 29.4, 2.9, .1, 0, 1.95, -7.3); for (const x of [-14.6, 14.6]) lite.box(0x9fb0d6, .1, 2.9, 9.8, x, 1.95, -2.2);
    for (const z of [-4.6, .1, 2.6, 5]) for (let x = -12.6; x <= 12.7; x += 3.15) if (Math.abs(x) > 3 || z < 1) lite.box(z < 0 ? 0xfff3dc : 0xffffff, 2.1, .05, .22, x, FH - .12, z); lite.add(this.slab(.05, .985), 0x2a3556, 0, FH - .07, 0);
    for (const s of DESKS) lite.box(0x3b4a70, 1.7, .08, .8, s.x, 1.22, s.z - .55).box(0x6bb5ff, .72, .42, .04, s.x, 1.55, s.z - .72).box(0x1b2440, .5, .5, .5, s.x, .75, s.z + .1);
    for (const [x, z] of OFFICES) lite.box(0x5a4a3a, 2, .08, .9, x, 1.22, z + .4).box(0x7a8bb5, .06, 2.9, 4.4, x - Math.sign(x) * 2.3, 1.95, z); for (const x of [-13.6, 13.6, -3.7, 3.7]) lite.cyl(0x1d6b45, .42, .28, 1.1, x, 1.5, 6.2 - (Math.abs(x) > 10 ? 3.6 : 0), 7);
    const liteG = mergeGeometries(lite.g);
    const addFloor = (n: number) => { const g = new T.Group(); g.position.y = floorY(n); g.add(new T.Mesh(slab, M.metal)); const l = new T.Mesh(led, M.led); l.position.y = .2; g.add(l); const glass = new T.Group(); glass.add(new T.Mesh(glassG, M.glass), new T.Mesh(mulG, M.metal)); g.add(glass); const li = new T.Mesh(liteG, (M.lit as T.MeshBasicMaterial).clone()); g.add(li); g.userData.n = n; this.scene.add(g); this.floors.push({ n, g, glass, lite: li, led: l }); };
    this.mkFloor = addFloor; for (let i = 1; i <= 12; i++) addFloor(i); this.ground(); this.scene.add(this.shaft, this.crown, this.outside); this.buildTop(); this.buildShaft(); this.surroundings();
  }
  private mkFloor!: (n: number) => void;

  private ground() {
    const M = this.mats, g = new T.Group(), b = new Bag(), w = new Bag(); for (let i = 0; i < OUTLINE.length; i++) { const [x, z] = OUTLINE[i], [a, c] = OUTLINE[(i + 1) % OUTLINE.length], L = Math.hypot(a - x, c - z), ry = -Math.atan2(c - z, a - x); if (z > 6 && c > 6 && Math.abs(x) < 4) continue; w.add(new T.PlaneGeometry(L, BASE - .4), 0xffffff, (x + a) / 2, BASE / 2, (z + c) / 2, ry); const n = Math.round(L / 3); for (let k = 0; k <= n; k++) b.box(0, .16, BASE - .3, .2, x + (a - x) * k / Math.max(1, n), BASE / 2, z + (c - z) * k / Math.max(1, n), ry); }
    g.add(b.mesh(M.metal), w.mesh(M.glass)); const l = new Bag(); l.add(this.slab(.05, .985), 0x93a5cf, 0, .4, 0).box(0xa9bbe3, 29, 4.600, .1, 0, 2.700, -7.2); for (const z of [-4, 0, 4.200]) for (let x = -12; x <= 12; x += 4) l.box(0xfff1d6, 2.600, .05, .25, x, BASE - .15, z); l.box(0x24345f, 5, 1.100, 1, 0, 1, -1.500).box(0x5aa8ff, 5.1, .06, 1.060, 0, 1.580, -1.500); for (const x of [-9, -6, 6, 9]) l.box(0x344a80, 2.200, .7, 1, x, .8, 2); g.add(l.mesh(M.lit));
    // pórtico hexagonal da entrada
    const arch = (k: number, d: number) => { const s = new T.Shape(), p = [[-7, 0], [-7, 3.200], [-3.800, 7.4], [3.800, 7.4], [7, 3.200], [7, 0]], h = [[5.2, 0], [5.2, 2.700], [3, 5.7], [-3, 5.7], [-5.2, 2.700], [-5.2, 0]]; [...p.map(([x, y]) => [x * k, y * k]), ...h.map(([x, y]) => [x * (k > 1 ? 1.320 : 1), y * (k > 1 ? 1.270 : 1)])].forEach(([x, y], i) => i ? s.lineTo(x, y) : s.moveTo(x, y)); return new T.ExtrudeGeometry(s, { depth: d, bevelEnabled: false }); };
    const a = new T.Mesh(arch(1, 4), M.metal); a.position.set(0, .2, 7); g.add(a); const e = new T.Mesh(arch(1.02, .12), M.led); e.position.set(0, .2, 11); g.add(e);
    const s = new T.Mesh(new T.PlaneGeometry(1.700, 1.700), new T.MeshBasicMaterial({ map: sign((c, W) => mark(c, 14, 14, W - 28), 128, 128), transparent: true })); s.position.set(0, 6.750, 11.200); g.add(s); for (let i = 0; i < 5; i++) { const st = new T.Mesh(new T.BoxGeometry(13 + i * 1.4, .12, 1.100), M.dark); st.position.set(0, .4 - i * .09, 11.6 + i * 1); g.add(st); }
    this.scene.add(g);
  }

  private buildTop() {
    const M = this.mats, y = floorY(this.top + 1), g = this.crown; g.clear(); const cap = new T.Mesh(this.slab(.7, 1.03), M.metal); cap.position.y = y; const l = new T.Mesh(this.strip(1.036, .12), M.led); l.position.y = y + .5; g.add(cap, l);
    const up = new T.Mesh(this.slab(4.200, .76), M.dark); up.position.set(0, y + .7, -1.200); const ul = new T.Mesh(this.strip(.765, .12), M.led); ul.position.set(0, y + 4.800, -1.200); g.add(up, ul);
    const bl = new T.Mesh(new T.BoxGeometry(13.6, 8.600, 2.400), M.dark); bl.position.set(0, y + 4.600, 6.2); g.add(bl); const edge = new Bag(); for (const x of [-6.86, 6.86]) edge.box(0xffffff, .12, 8.700, .12, x, y + 4.600, 7.440); for (const k of [.26, 8.95]) edge.box(0xffffff, 13.8, .12, .12, 0, y + k, 7.440); g.add(edge.mesh(M.led));
    const t = sign((c, w, h) => { c.fillStyle = "#040a1a"; c.fillRect(0, 0, w, h); mark(c, w / 2 - 88, 34, 176); c.textAlign = "center"; c.fillStyle = "#f2f8ff"; c.font = FONT(700, 158); (c as any).fontStretch = "expanded"; (c as any).letterSpacing = "10px"; c.fillText("LENIX", w / 2, 400); c.font = FONT(500, 41); (c as any).letterSpacing = "3px"; c.fillStyle = "#bfe0ff"; c.fillText("AI MARKETING CORPORATION", w / 2, 478); }, 840, 530);
    const sg = new T.Mesh(new T.PlaneGeometry(13.2, 8.330), new T.MeshBasicMaterial({ map: t })); sg.position.set(0, y + 4.600, 7.420); g.add(sg);
    // heliponto
    const hp = new T.Group(), disc = new T.Mesh(new T.CylinderGeometry(6.4, 5, .9, 40), M.metal), ring = new T.Mesh(new T.TorusGeometry(6.440, .09, 8, 64), M.led); ring.rotation.x = Math.PI / 2; ring.position.y = .45; const H = new T.Mesh(new T.CircleGeometry(5.2, 40), new T.MeshBasicMaterial({ map: sign((c, w) => { c.fillStyle = "#0a1430"; c.fillRect(0, 0, w, w); c.strokeStyle = "#4f9bff"; c.lineWidth = 9; c.beginPath(); c.arc(w / 2, w / 2, w * .36, 0, 7); c.stroke(); c.fillStyle = "#dcecff"; c.font = FONT(700, 120); c.textAlign = "center"; c.fillText("H", w / 2, w / 2 + 42); }, 256, 256) })); H.rotation.x = -Math.PI / 2; H.position.y = .47; hp.add(disc, ring, H);
    const st = new Bag(); st.box(0, 8, .7, 1.200, -6, -.8, 0).box(0, .6, 5, .6, -3, -3, 0); hp.add(st.mesh(M.metal)); const he = new Bag(); he.add(new T.SphereGeometry(1, 14, 10).scale(1.700, .9, .85), 0x141d33, 0, 1.800, 0).add(new T.SphereGeometry(.8, 12, 8).scale(1.1, .8, .86), 0x3a6ab8, 1, 1.900, 0).box(0x141d33, 3.400, .28, .28, -2.700, 2, 0).box(0x141d33, .5, 1.100, .12, -4.300, 2.500, 0).box(0x2a3a63, 2.600, .08, .08, 0, .62, .7).box(0x2a3a63, 2.600, .08, .08, 0, .62, -.7).cyl(0x2a3a63, .08, .08, .7, 0, 2.900, 0); hp.add(he.mesh(M.room)); const ro = new Bag(); ro.box(0x33477a, 7, .05, .22, 0, 0, 0).box(0x33477a, .22, .05, 7, 0, 0, 0); const rm = ro.mesh(M.room); rm.position.y = 3.200; hp.add(rm); this.rotor = rm; hp.position.set(21.500, y + .2, -1.500); hp.rotation.y = -.5; g.add(hp);
    // painel lateral
    const bt = sign((c, w, h) => { const gr = c.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, "#071233"); gr.addColorStop(1, "#0f3a94"); c.fillStyle = gr; c.fillRect(0, 0, w, h); mark(c, 40, 80, 110); c.fillStyle = "#fff"; c.font = FONT(700, 66); c.fillText("LENIX", 40, 270); c.font = FONT(500, 27); c.fillText("AI MARKETING", 40, 312); c.fillText("CORPORATION", 40, 346); c.font = FONT(400, 33); c.fillStyle = "#cfe6ff"; ["Inovação.", "Estratégia.", "Resultados."].forEach((s, i) => c.fillText(s, 40, 500 + i * 44)); c.strokeStyle = "#4f9bff"; c.globalAlpha = .5; for (let i = 0; i < 22; i++) { c.beginPath(); for (let x = 0; x <= w; x += 8) c.lineTo(x, h - 150 + Math.sin(x / 60 + i * .16) * (20 + i * 3) + i * 4); c.stroke(); } }, 300, 900);
    const bh = Math.min(30, this.top * FH - 8), bn = new T.Mesh(new T.PlaneGeometry(bh / 3, bh), new T.MeshBasicMaterial({ map: bt })); bn.rotation.y = Math.PI / 2; bn.position.set(15.5, BASE + 2 + bh / 2, -2.200); bn.userData.side = true; g.add(bn);
  }

  private buildShaft() {
    const h = this.top * FH + BASE, M = this.mats, g = this.shaft; g.clear(); const gl = new T.Mesh(new T.CylinderGeometry(2.300, 2.300, h, 28, 1, true), new T.MeshBasicMaterial({ color: 0x1f66ff, transparent: true, opacity: .085, side: T.DoubleSide, depthWrite: false, blending: T.AdditiveBlending })); gl.position.set(0, h / 2, 5); g.add(gl);
    const r = new Bag(); for (let i = 0; i <= this.top; i++) r.add(new T.TorusGeometry(2.320, .05, 6, 40), 0xffffff, 0, floorY(i + 1) + .25, 5, 0, Math.PI / 2); for (const a of [.5, 1.1, 2.05, 2.65]) r.box(0xffffff, .05, h, .05, Math.cos(a) * 2.300, h / 2, 5 + Math.sin(a) * 2.300); g.add(r.mesh(M.led));
    const c = new Bag(); c.cyl(0xe8f4ff, 1.5, 1.5, .12, 0, 0, 0, 20).cyl(0x9fd2ff, 1.5, 1.5, .12, 0, 2.600, 0, 20); for (let i = 0; i < 8; i++) c.box(0x6db6ff, .06, 2.500, .06, Math.cos(i * .785) * 1.45, 1.300, Math.sin(i * .785) * 1.45); this.cabin = c.mesh(M.glow); this.cabin.position.set(0, .4, 5); g.add(this.cabin);
  }

  private surroundings() {
    const M = this.mats, g = this.outside, pl = new T.Mesh(new T.CircleGeometry(230, 64), new T.MeshStandardMaterial({ color: 0x081436, metalness: .35, roughness: .42, envMapIntensity: .12 })); pl.rotation.x = -Math.PI / 2; g.add(pl);
    const halo = new T.Mesh(new T.PlaneGeometry(92, 70), new T.MeshBasicMaterial({ transparent: true, depthWrite: false, blending: T.AdditiveBlending, map: sign((c, w) => { const r = c.createRadialGradient(w / 2, w / 2, 8, w / 2, w / 2, w / 2); r.addColorStop(0, "#2f74ffcc"); r.addColorStop(.45, "#12388f66"); r.addColorStop(1, "#00000000"); c.fillStyle = r; c.fillRect(0, 0, w, w); }, 256, 256) })); halo.rotation.x = -Math.PI / 2; halo.position.set(0, .06, 12); g.add(halo);
    const b = new Bag(), l = new Bag(); for (const s of [-1, 1]) { b.box(0x13203f, 10, .7, 5, s * 15, .35, 17).box(0x12402f, 9.400, .5, 4.400, s * 15, .85, 17); l.box(0x5aa8ff, 10.1, .07, .07, s * 15, .66, 19.550); b.cyl(0x15244a, 3, 3.300, .6, s * 11, .3, 25, 28).cyl(0x2b6fd8, 2.800, 2.800, .06, s * 11, .62, 25, 28); for (const [x, z] of [[19, 16], [12, 18.500], [23, 8], [26, 20], [18, 28], [30, 0]]) { const X = s * x, h = 4.300 + (x % 3); b.cyl(0x4a3a2c, .13, .22, h, X, h / 2 + .4, z, 7); for (let i = 0; i < 9; i++) { const a = i * .7; b.add(new T.ConeGeometry(.3, 3, 4).scale(1, 1, .22), i % 2 ? 0x1f6a48 : 0x2c8058, X + Math.cos(a) * 1.200, h + .35, z + Math.sin(a) * 1.200, -a, 0, -1.900); } l.box(0xffd9a0, .3, .06, .3, X + .5, .2, z + .5); } }
    for (let z = 14; z < 60; z += 5) for (const s of [-1, 1]) l.box(0x4c9bff, .12, .05, 2.600, s * 6.5, .06, z); for (const z of [21, 34]) l.box(0x4c9bff, 44, .05, .1, 0, .06, z);
    b.box(0x0b1226, 8.400, 5.2, 1.400, 25, 2.600, 27, -.28); g.add(b.mesh(M.room), l.mesh(M.glow)); const tt = new T.Mesh(new T.PlaneGeometry(7.600, 4.500), new T.MeshBasicMaterial({ map: sign((c, w, h) => { c.fillStyle = "#060c1d"; c.fillRect(0, 0, w, h); mark(c, w / 2 - 55, 30, 110); c.fillStyle = "#fff"; c.textAlign = "center"; c.font = FONT(700, 76); (c as any).letterSpacing = "5px"; c.fillText("LENIX", w / 2, 232); }, 440, 260) })); tt.position.set(24.800, 2.650, 27.720); tt.rotation.y = -.28; g.add(tt);
    const wm = new T.MeshBasicMaterial({ color: 0xa9dcff, transparent: true, opacity: .42, depthWrite: false, blending: T.AdditiveBlending }); for (const s of [-1, 1]) for (const [x, z, h] of [[0, 0, 6.5], [.9, .4, 4], [-.9, .4, 4], [0, -.9, 4.500]]) { const w = new T.Mesh(new T.ConeGeometry(.36, h, 9, 1, true), wm); w.position.set(s * 11 + x, .6 + h / 2, 25 + z); w.userData.h = h; g.add(w); this.water.push(w); }
    // cidade ao fundo
    const wt = sign((c, w, h) => { c.fillStyle = "#060d22"; c.fillRect(0, 0, w, h); for (let y = 4; y < h; y += 8) for (let x = 3; x < w; x += 7) { if (Math.random() < .42) { c.fillStyle = ["#ffd9a1", "#bfe0ff", "#6fa9ff"][Math.random() * 3 | 0]; c.globalAlpha = .25 + Math.random() * .65; c.fillRect(x, y, 4, 4); } } }, 64, 256); wt.wrapS = wt.wrapT = T.RepeatWrapping; const bx = new T.BoxGeometry(1, 1, 1); bx.translate(0, .5, 0); const N = 95, im = new T.InstancedMesh(bx, new T.MeshBasicMaterial({ map: wt }), N), m = new T.Matrix4(); let k = 0, sd = 7; const rn = () => (sd = (sd * 16807) % 2147483647) / 2147483647; for (let i = 0; i < N; i++) { const a = Math.PI * (.93 + 1.140 * rn()), R = 78 + rn() * 85, h = 14 + rn() * rn() * 74; m.compose(new T.Vector3(Math.cos(a) * R * 1.250, 0, Math.sin(a) * R - 6), new T.Quaternion().setFromEuler(new T.Euler(0, rn(), 0)), new T.Vector3(8 + rn() * 9, h, 8 + rn() * 9)); im.setMatrixAt(k++, m); } im.userData.city = true; g.add(im);
    const pl1 = new T.PointLight(0x3f8bff, 320, 60); pl1.position.set(0, 9, 20); g.add(pl1); const pl2 = new T.PointLight(0x3f8bff, 700, 70); pl2.position.set(24, 30, 18); g.add(pl2);
  }

  // ---------- interior do andar selecionado ----------
  private buildDetail(n: number) {
    this.dropDetail(); const M = this.mats, g = new T.Group(), b = new Bag(), l = new Bag(), p = new Bag(), y0 = .5; g.position.y = floorY(n); const fl = new T.Mesh(this.slab(.05, .995), new T.MeshStandardMaterial({ color: 0x1b2a52, roughness: .42, metalness: .25 })); fl.position.y = .46; g.add(fl);
    b.box(0x2c4179, 28.500, .02, 2.200, 0, .525, -.8); for (const s of [-1, 1]) { b.box(0x22335f, 9.800, .02, 5.2, s * 8.2, .525, 3.900); l.box(0x4b98ff, 12, .03, .05, s * 8.600, .54, .35).box(0x4b98ff, 12, .03, .05, s * 8.600, .54, -1.950); }
    b.box(0x24365f, 29.700, 1.300, .16, 0, y0 + .65, -7.400); for (const x of [-14.85, 14.85]) b.box(0x24365f, .16, 1.300, 10.600, x, y0 + .65, -2.150); l.box(0x5aa8ff, 29.700, .05, .18, 0, y0 + 1.330, -7.400);
    const desk = (x: number, z: number, ry: number, big = false) => { const c = Math.cos(ry), s = Math.sin(ry), R = (dx: number, dz: number): [number, number] => [x + dx * c + dz * s, z - dx * s + dz * c], w = big ? 2.200 : 1.700, [tx, tz] = R(0, .78); b.box(big ? 0x6a4d36 : 0xc4cfe6, w, .07, .8, tx, y0 + .74, tz, ry); for (const k of [-1, 1]) { const [a, d] = R(k * (w / 2 - .08), .78); b.box(0x1a2442, .07, .72, .7, a, y0 + .36, d, ry); } const [kx, kz] = R(0, .58); b.box(0x141c33, .5, .02, .16, kx, y0 + .79, kz, ry); const [mx, mz] = R(0, 1); b.box(0x10182c, .76, .46, .04, mx, y0 + 1.100, mz, ry).box(0x10182c, .07, .2, .07, mx, y0 + .85, mz, ry); const [ax, az] = R(0, -.22); b.box(0x1d2a4d, .5, .08, .48, ax, y0 + .44, az, ry).cyl(0x39496f, .04, .04, .4, ax, y0 + .22, az, 6).cyl(0x39496f, .26, .26, .04, ax, y0 + .03, az, 10); const [bx, bz] = R(0, -.46); b.box(0x1d2a4d, .48, .56, .07, bx, y0 + .78, bz, ry); };
    const plant = (x: number, z: number, h = 1) => { b.cyl(0xdfe7f5, .2, .15, .4, x, y0 + .2, z, 10); for (let i = 0; i < 6; i++) b.add(new T.ConeGeometry(.14, .9 * h, 5), i % 2 ? 0x2f8f5e : 0x257a4e, x + Math.cos(i * 1.050) * .14, y0 + .4 + .4 * h, z + Math.sin(i * 1.050) * .14, 0, Math.sin(i * 1.050) * .4, -Math.cos(i * 1.050) * .4); };
    for (const s of DESKS) desk(s.x, s.z, s.ry); OFFICES.forEach(([x, z]) => { desk(x, z - .55, 0, true); p.box(0xffffff, 4.500, 1.900, .05, x, y0 + .95, -2.200); for (const e of [-2.300, 2.300]) p.box(0xffffff, .05, 1.900, 5, x + e, y0 + .95, -4.800); b.box(0x33477a, 1.600, 1.100, .3, x - 1, y0 + .55, -7.100).box(0x8a5a33, 1.600, .05, .32, x - 1, y0 + 1.130, -7.100); plant(x + 1.800, -6.800, 1.100); b.box(0x2c3f70, .55, .42, .55, x - .6, y0 + .21, z + 1.700).box(0x2c3f70, .55, .42, .55, x + .6, y0 + .21, z + 1.700); });
    // sala de reunião
    b.box(0xd5deef, 5.2, .09, 1.500, TABLE.x, y0 + .74, TABLE.z - .02).box(0x1a2442, .4, .7, .9, -1.700, y0 + .35, TABLE.z).box(0x1a2442, .4, .7, .9, 1.700, y0 + .35, TABLE.z); for (let i = 0; i < 5; i++) { const s = seatAt(i), k = s.ry ? 1 : -1; b.box(0x2d4a8f, .5, .08, .48, s.x, y0 + .44, s.z + k * .25).box(0x2d4a8f, .48, .5, .07, s.x, y0 + .74, s.z + k * .5).cyl(0x39496f, .04, .2, .4, s.x, y0 + .2, s.z + k * .25, 8); } b.box(0x0d1528, 3.200, 1.500, .08, 0, y0 + 1.350, -7.280); l.box(0x3f86f0, 3, 1.320, .02, 0, y0 + 1.350, -7.230); for (const s of [-1, 1]) p.box(0xffffff, 2.200, 1.900, .05, s * 2.900, y0 + .95, -2.200);
    // elevador, espera, café
    p.add(new T.CylinderGeometry(2.350, 2.350, 2, 28, 1, true), 0xffffff, 0, y0 + 1, 5); l.add(new T.TorusGeometry(2.350, .05, 6, 40), 0x5aa8ff, 0, y0 + 2, 5, 0, Math.PI / 2); b.cyl(0x27407c, 2.200, 2.200, .04, 0, .54, 5, 28); for (const s of [-1, 1]) { plant(s * 3.300, 1.800); plant(s * 13.900, 2.400, 1.300); b.box(0x2d4a8f, 2.200, .42, .8, s * 12.400, y0 + .21, .95).box(0x2d4a8f, 2.200, .5, .2, s * 12.400, y0 + .6, 1.300); }
    b.box(0x33477a, 2, .9, .6, 13.3, y0 + .45, -1.300).box(0x10182c, .5, .5, .4, 13.500, y0 + 1.150, -1.300); g.add(b.mesh(M.room), l.mesh(M.glow), p.mesh(M.pane));
    // telas: acesas só para quem está em atividade de verdade
    this.detail = g; this.scene.add(g); this.screens();
  }
  private scr?: T.InstancedMesh;
  private screens() {
    if (!this.detail || this.sel == null) return; this.scr?.removeFromParent(); this.scr?.dispose(); const L = this.order.filter(a => this.spots.get(a.id)?.floor === this.sel), im = new T.InstancedMesh(new T.PlaneGeometry(.7, .4), new T.MeshBasicMaterial(), Math.max(1, L.length)), o = new T.Object3D(); L.forEach((a, i) => { const s = this.spots.get(a.id)!, z = .975; o.position.set(s.x + Math.sin(s.ry) * z, 1.6, s.z + Math.cos(s.ry) * z); o.rotation.y = s.ry + Math.PI; o.updateMatrix(); im.setMatrixAt(i, o.matrix); im.setColorAt(i, new T.Color(ACTIVE.includes(a.estado) ? 0x8fd0ff : a.estado === "bloqueado" ? 0x9a6a1c : 0x1c3567)); }); if (!L.length) im.visible = false; this.scr = im; this.detail.add(im);
  }
  private dropDetail() { if (!this.detail) return; this.detail.traverse(o => { (o as T.Mesh).geometry?.dispose(); }); this.detail.removeFromParent(); this.detail = undefined; this.scr = undefined; }

  // ---------- funcionários ----------
  private buildPeople(n: number) {
    this.people.forEach(p => { p.m.removeFromParent(); p.m.dispose(); }); this.people = []; this.lamps?.removeFromParent(); const mk = (pose: "pe" | "sentado", part: string, f: (b: Bag) => void) => { const b = new Bag(); f(b); const g = mergeGeometries(b.g); g.deleteAttribute("color"); const m = new T.InstancedMesh(g, new T.MeshStandardMaterial({ roughness: .75 }), n); m.frustumCulled = false; this.scene.add(m); this.people.push({ pose, part, m }); };
    const head = (b: Bag, y: number) => b.add(new T.SphereGeometry(.135, 14, 12).scale(.92, 1.120, 1), 0, 0, y, .01).cyl(0, .055, .06, .12, 0, y - .17, 0, 8), hair = (b: Bag, y: number) => b.add(new T.SphereGeometry(.148, 14, 10, 0, Math.PI * 2, 0, 1.750).scale(.96, 1.100, 1.04), 0, 0, y + .025, -.018);
    mk("pe", "calca", b => { for (const s of [-1, 1]) b.cyl(0, .085, .065, .82, s * .095, .41, 0, 8).box(0, .1, .07, .24, s * .095, .035, .04); }); mk("pe", "terno", b => { b.add(new T.CylinderGeometry(.215, .165, .6, 12).scale(1, 1, .62), 0, 0, 1.100, 0); b.add(new T.SphereGeometry(.2, 12, 8).scale(1.080, .42, .64), 0, 0, 1.390, 0); for (const s of [-1, 1]) b.add(new T.CylinderGeometry(.058, .048, .56, 8), 0, s * .255, 1.110, 0, 0, 0, s * .1); }); mk("pe", "pele", b => { head(b, 1.630); for (const s of [-1, 1]) b.add(new T.SphereGeometry(.052, 8, 6), 0, s * .285, .800, 0); }); mk("pe", "cabelo", b => hair(b, 1.630));
    mk("sentado", "calca", b => { for (const s of [-1, 1]) b.add(new T.CylinderGeometry(.085, .075, .46, 8), 0, s * .1, .53, .2, 0, Math.PI / 2).cyl(0, .068, .06, .46, s * .1, .26, .42, 8).box(0, .1, .07, .24, s * .1, .035, .48); }); mk("sentado", "terno", b => { b.add(new T.CylinderGeometry(.215, .17, .58, 12).scale(1, 1, .62), 0, 0, .8, -.01); b.add(new T.SphereGeometry(.2, 12, 8).scale(1.080, .42, .64), 0, 0, 1.080, 0); for (const s of [-1, 1]) b.add(new T.CylinderGeometry(.055, .05, .3, 8), 0, s * .25, .95, .06, 0, -.5).add(new T.CylinderGeometry(.048, .042, .34, 8), 0, s * .2, .83, .28, 0, Math.PI / 2 - .08); }); mk("sentado", "pele", b => { head(b, 1.320); for (const s of [-1, 1]) b.add(new T.SphereGeometry(.05, 8, 6), 0, s * .18, .84, .47); }); mk("sentado", "cabelo", b => hair(b, 1.320));
    this.lamps = new T.InstancedMesh(new T.OctahedronGeometry(.12), new T.MeshBasicMaterial(), n); this.lamps.frustumCulled = false; this.scene.add(this.lamps);
  }

  setState(s: State) {
    const first = !this.state, key = (x?: State) => x?.agentes.map(a => a.id + a.unidade).join(), top = Math.max(12, ...s.unidades.map(u => u.floor)); this.state = s; if (top !== this.top) { this.top = top; while (this.floors.length < top) this.mkFloor(this.floors.length + 1); this.buildTop(); this.buildShaft(); this.visibility(); if (this.sel == null && !first) this.home(); }
    if (key(s) !== this.order.map(a => a.id + a.unidade).join()) { this.spots.clear(); const ags = s.agentes; for (let f = 1; f <= top; f++) { const us = s.unidades.filter(u => u.floor === f), m = placeFloor(us, ags.filter(a => us.some(u => u.slug === a.unidade))); m.forEach((v, k) => this.spots.set(k, { ...v, floor: f })); } this.buildPeople(ags.length); this.order = s.agentes; this.paint(); if (this.sel) this.mkLabels(); }
    this.order = s.agentes; const up = new Set(s.agentes.filter(a => ACTIVE.includes(a.estado)).map(a => this.spots.get(a.id)?.floor)); this.up = up as Set<number>; this.shade(); this.screens(); this.labels.forEach(l => { const a = s.agentes.find(x => x.id === l.id); if (a) l.el.dataset.s = a.estado; }); this.dirty = true;
  }
  private up = new Set<number>();
  /** Andar com trabalho em execução fica mais claro; ao entrar em um andar, os de baixo escurecem. */
  private shade() { this.floors.forEach(f => (f.lite.material as T.MeshBasicMaterial).color.setScalar(this.sel != null ? .1 : this.up.has(f.n) ? 1.150 : .62)); }
  private paint() { const c = new T.Color(); this.order.forEach((a, i) => { const h = (a.id * 2654435761) >>> 0; for (const p of this.people) { const v = p.part === "pele" ? SKIN[h % 5] : p.part === "cabelo" ? HAIR[(h >> 5) % 5] : p.part === "terno" ? (a.diretor ? 0x2d6fe0 : SUIT[(h >> 9) % 8]) : a.diretor ? 0x1a2a55 : 0x232c44; p.m.setColorAt(i, c.set(v)); } }); this.people.forEach(p => { if (p.m.instanceColor) p.m.instanceColor.needsUpdate = true; }); }

  private o = new T.Object3D();
  /** Posição e pose seguem o estado registrado: em pé = livre; sentado = fila ou trabalho; mesa de reunião = em reunião. */
  private pose(t: number) {
    if (!this.lamps) return; let mt = 0; const c = new T.Color(), hid = new T.Matrix4().makeScale(0, 0, 0); this.order.forEach((a, i) => {
      const s = this.spots.get(a.id); if (!s) return; const vis = this.sel == null || s.floor === this.sel, act = ACTIVE.includes(a.estado), sit = a.estado !== "livre"; let x = s.x, z = s.z, ry = s.ry; if (a.estado === "reuniao") { const q = seatAt(mt++); x = q.x; z = q.z + (q.ry ? .25 : -.25); ry = q.ry; } else if (sit) { x -= Math.sin(ry) * .2; z -= Math.cos(ry) * .2; } else { x += Math.cos(ry) * 1.150; z -= Math.sin(ry) * 1.150; ry += Math.PI * .86; }
      const y = floorY(s.floor) + .5, w = this.reduce ? 0 : act ? Math.sin(t * 5 + i) * .022 : Math.sin(t * 1.3 + i * 2) * .008; this.o.position.set(x, y, z); this.o.rotation.set(act && sit ? w + .05 : 0, ry + (act ? 0 : w * 5), 0); this.o.scale.setScalar(1.100); this.o.updateMatrix(); const want = sit ? "sentado" : "pe"; for (const p of this.people) p.m.setMatrixAt(i, vis && p.pose === want ? this.o.matrix : hid);
      const ly = y + (sit ? 1.900 : 2.200); this.o.position.set(x, ly + (act && !this.reduce ? Math.sin(t * 3 + i) * .05 : 0), z); this.o.rotation.set(0, t, 0); this.o.scale.setScalar(this.sel == null ? (a.estado === "livre" ? 0 : 1.5) : 1); this.o.updateMatrix(); this.lamps!.setMatrixAt(i, vis ? this.o.matrix : hid); this.lamps!.setColorAt(i, c.set(act ? 0x46f0b4 : a.estado === "bloqueado" ? 0xffb020 : a.estado === "fila" ? 0x7cc0ff : 0x52659a)); const L = this.labels.find(l => l.id === a.id); if (L) L.p.set(x, ly + .28, z);
    }); this.people.forEach(p => (p.m.instanceMatrix.needsUpdate = true)); this.lamps.instanceMatrix.needsUpdate = true; if (this.lamps.instanceColor) this.lamps.instanceColor.needsUpdate = true;
  }

  private mkLabels() { this.layer.replaceChildren(); this.labels = []; if (this.sel == null) return; for (const a of this.order) { if (this.spots.get(a.id)?.floor !== this.sel) continue; const el = document.createElement("button"); el.className = "etq"; el.dataset.s = a.estado; el.textContent = a.nome.split(" ")[0]; el.title = `${a.nome}, ${a.cargo}`; el.onclick = () => this.onAgent(a.id); this.layer.append(el); this.labels.push({ id: a.id, el, p: new T.Vector3() }); } }

  // ---------- câmera ----------
  private fly(pos: T.Vector3, tgt: T.Vector3, d = 1.500) { if (this.reduce || d === 0) { this.cam.position.copy(pos); this.ctl.target.copy(tgt); this.tw = undefined; } else this.tw = { t: 0, d, a: this.cam.position.clone(), b: pos, ta: this.ctl.target.clone(), tb: tgt }; this.dirty = true; }
  home(d = 1.600) { const a = this.cam.aspect, H = floorY(this.top + 1), k = a < 1 ? 1.28 / Math.max(a, .5) * .80 : a < 1.5 ? 1.200 : 1.170; this.fly(new T.Vector3(a > 1.2 ? 15 * k : 10, 13, 78 * k), new T.Vector3(a > 1.2 ? -8 : 1.5, H * .5 + 3.500, 0), d); }
  select(n: number | null) {
    if (this.walk) this.setWalk(false); this.sel = n; if (n == null) { this.dropDetail(); this.visibility(); this.mkLabels(); this.home(); return; } this.buildDetail(n); this.visibility(); this.mkLabels(); const y = floorY(n), a = this.cam.aspect, W = this.canvas.clientWidth;
    if (a < .85) { const D = 17.5 / (.768 * a); this.fly(new T.Vector3(D * .5, y + D * .866, .2), new T.Vector3(.8, y, .2)); return; }      // celular em pé: o andar é visto no sentido do comprimento
    const panel = W > 860 ? 340 : 0, D = 32 / (.768 * a * (1 - panel / W)), off = -(panel / 2) / W * .768 * a * D; this.fly(new T.Vector3(off, y + D * .74, D * .673), new T.Vector3(off, y, -.6));
  }
  private visibility() { const s = this.sel; this.floors.forEach(f => { f.g.visible = s == null || f.n <= s; const on = f.n === s; f.glass.visible = !on; f.lite.visible = !on; }); this.shade(); this.crown.visible = s == null; this.shaft.children.forEach(c => { if (c !== this.cabin) c.visible = s == null; }); this.dirty = true; }
  setWalk(on: boolean) { if (this.sel == null) return; this.walk = on; this.ctl.enabled = !on; if (on) { this.tw = undefined; this.cam.position.set(0, floorY(this.sel) + 2.250, .3); this.yaw = Math.PI * 1.500; this.pitch = -.06; this.cam.fov = 62; } else { this.cam.fov = 42; this.select(this.sel); } this.cam.updateProjectionMatrix(); this.dirty = true; }
  step(k: string, on: boolean) { on ? this.keys.add(k) : this.keys.delete(k); }
  private walkStep(dt: number) { const f = (this.keys.has("w") ? 1 : 0) - (this.keys.has("s") ? 1 : 0), s = (this.keys.has("d") ? 1 : 0) - (this.keys.has("a") ? 1 : 0), v = 3.4 * dt, p = this.cam.position, nx = p.x + (Math.sin(this.yaw) * f - Math.cos(this.yaw) * s) * v, nz = p.z + (Math.cos(this.yaw) * f + Math.sin(this.yaw) * s) * v; p.x = T.MathUtils.clamp(nx, -14.200, 14.200); p.z = T.MathUtils.clamp(nz, -6.800, Math.abs(p.x) > 10.5 ? 3 : 6.300); this.cam.lookAt(p.x + Math.sin(this.yaw) * Math.cos(this.pitch), p.y + Math.sin(this.pitch), p.z + Math.cos(this.yaw) * Math.cos(this.pitch)); }

  // ---------- interação ----------
  private events() {
    const c = this.canvas, on = <K extends keyof HTMLElementEventMap>(t: EventTarget, k: K | string, f: any, o?: any) => { t.addEventListener(k, f, o); this.off.push(() => t.removeEventListener(k, f, o)); }; let dx = 0, dy = 0, drag = false;
    on(c, "pointerdown", (e: PointerEvent) => { dx = e.clientX; dy = e.clientY; drag = true; this.tw = undefined; if (this.walk) c.setPointerCapture(e.pointerId); }); on(c, "pointermove", (e: PointerEvent) => { if (this.walk && drag) { this.yaw -= e.movementX * .005; this.pitch = T.MathUtils.clamp(this.pitch - e.movementY * .004, -1, .8); } }); on(c, "pointerup", (e: PointerEvent) => { drag = false; if (Math.hypot(e.clientX - dx, e.clientY - dy) < 6) this.click(e); }); on(c, "wheel", () => (this.tw = undefined), { passive: true });
    const K: Record<string, string> = { w: "w", a: "a", s: "s", d: "d", arrowup: "w", arrowdown: "s", arrowleft: "a", arrowright: "d" }; on(window, "keydown", (e: KeyboardEvent) => { const k = K[e.key.toLowerCase()]; if (k && this.walk && !(e.target as HTMLElement).matches?.("input,textarea,select")) { e.preventDefault(); this.keys.add(k); } }); on(window, "keyup", (e: KeyboardEvent) => this.keys.delete(K[e.key.toLowerCase()])); on(window, "blur", () => this.keys.clear());
  }
  private click(e: PointerEvent) {
    const b = this.canvas.getBoundingClientRect(), ray = new T.Raycaster(); ray.setFromCamera(new T.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), this.cam);
    if (this.sel != null) { let best = .9, id = 0; const v = new T.Vector3(); for (const l of this.labels) { ray.ray.closestPointToPoint(v.copy(l.p).setY(l.p.y - .9), v); const d = v.distanceTo(new T.Vector3(l.p.x, l.p.y - .9, l.p.z)); if (d < best) { best = d; id = l.id; } } if (id) this.onAgent(id); return; }
    const h = ray.intersectObjects(this.floors.map(f => f.g), true)[0]; if (h) { let o: T.Object3D | null = h.object; while (o && o.userData.n == null) o = o.parent; if (o) this.onFloor(o.userData.n); }
  }

  // ---------- qualidade e laço ----------
  setQuality(q: Quality) {
    this.q = q; this.r.setPixelRatio(Math.min(devicePixelRatio, { baixa: 1, media: 1.5, alta: 2 }[q])); this.composer?.dispose(); this.composer = undefined;  if (q === "alta") { const c = new EffectComposer(this.r, new T.WebGLRenderTarget(1, 1, { type: T.HalfFloatType, samples: 4 })); c.addPass(new RenderPass(this.scene, this.cam)); this.bloom = new UnrealBloomPass(new T.Vector2(1, 1), .42, .55, .72); c.addPass(this.bloom); c.addPass(new OutputPass()); this.composer = c; } this.resize();
  }
  resize() { const p = this.canvas.parentElement!; const w = p.clientWidth, h = p.clientHeight; if (!w || !h) return; const was = this.cam.aspect; this.r.setSize(w, h, false); this.composer?.setPixelRatio(this.r.getPixelRatio()); this.composer?.setSize(w, h); this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); if (Math.abs(was - w / h) > .25 && !this.walk) this.sel == null ? this.home(0) : this.select(this.sel); this.dirty = true; }
  private loop = () => { this.raf = requestAnimationFrame(this.loop); if (document.hidden) { this.last = performance.now(); return; } const nw = performance.now(), dt = Math.min(.25, (nw - this.last) / 1000); this.last = nw; this.time += dt; this.acc += dt; const step = this.q === "baixa" ? 1 / 24 : 0; if (this.acc < step) return; this.frame(Math.min(this.acc, .1)); this.acc = 0; };
  frame(dt: number) {
    const t = this.time; if (this.tw) { const w = this.tw; w.t = Math.min(1, w.t + dt / w.d); const e = w.t < .5 ? 4 * w.t ** 3 : 1 - (-2 * w.t + 2) ** 3 / 2; this.cam.position.lerpVectors(w.a, w.b, e); this.ctl.target.lerpVectors(w.ta, w.tb, e); if (w.t === 1) this.tw = undefined; }
    if (this.walk) this.walkStep(dt); else this.ctl.update(); this.cabY += ((this.sel ? floorY(this.sel) + .5 : .4) - this.cabY) * Math.min(1, dt * 2.200); this.cabin.position.y = this.cabY; if (!this.reduce && this.sel == null && this.q !== "baixa") { this.water.forEach((w, i) => w.scale.setScalar(1 + Math.sin(t * 6 + i) * .05)); if (this.rotor) this.rotor.rotation.y = t * .6; }
    this.pose(t); this.composer ? this.composer.render(dt) : this.r.render(this.scene, this.cam); if (this.labels.length) { const W = this.canvas.clientWidth, H = this.canvas.clientHeight, v = new T.Vector3(); for (const l of this.labels) { v.copy(l.p).project(this.cam); const ok = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05; l.el.style.display = ok ? "" : "none"; if (ok) l.el.style.transform = `translate(-50%,-100%) translate(${((v.x + 1) / 2 * W).toFixed(1)}px,${((1 - v.y) / 2 * H).toFixed(1)}px)`; } } this.dirty = false;
  }
  dispose() { cancelAnimationFrame(this.raf); this.ro.disconnect(); this.off.forEach(f => f()); this.ctl.dispose(); this.layer.replaceChildren(); this.composer?.dispose(); this.scene.traverse(o => { const m = o as T.Mesh; m.geometry?.dispose(); const a = m.material; (Array.isArray(a) ? a : a ? [a] : []).forEach(x => { (x as any).map?.dispose(); x.dispose(); }); }); this.scene.environment?.dispose(); (this.scene.background as T.Texture)?.dispose(); this.r.dispose(); }
}
export const webgl = () => { try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2")); } catch { return false; } };
