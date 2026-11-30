/* re:VIVE — the HTC Vive pen (tracker + holder + marker, from rinho/end-efector.3dm) drawn like
   Rhino 8's "Technical" display mode: flat fill, thin crease lines, heavier silhouette lines,
   hidden lines removed.  Rendered with three.js into one shared offscreen WebGL canvas, using
   the same oblique projection as the 2D board in app.js, then composited into the player canvas.
   Exposes window.Pen3D and fires a "pen3d" event on window once the model is loaded. */
import * as THREE from "three";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";

const CREASE_DEG = 32, DEPTH_RANGE = 5000;
const cssVar = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

function buildPart(part) {
  const P = new Float32Array(part.pos), I = part.idx, nT = I.length / 3;
  const fn = new Float32Array(nT * 3);                       // face normals (model space)
  for (let t = 0; t < nT; t++) {
    const a = I[3 * t] * 3, b = I[3 * t + 1] * 3, c = I[3 * t + 2] * 3;
    const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2];
    const vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
    let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const l = Math.hypot(nx, ny, nz) || 1; fn[3 * t] = nx / l; fn[3 * t + 1] = ny / l; fn[3 * t + 2] = nz / l;
  }
  const edges = new Map();                                    // "a,b" -> [a, b, f1, f2]
  for (let t = 0; t < nT; t++) for (let k = 0; k < 3; k++) {
    let a = I[3 * t + k], b = I[3 * t + (k + 1) % 3]; if (a > b) [a, b] = [b, a];
    const key = a * 65536 + b, e = edges.get(key);
    if (e) e[3] = t; else edges.set(key, [a, b, t, -1]);
  }
  const cos = Math.cos(CREASE_DEG * Math.PI / 180), crease = [], smooth = [];
  for (const e of edges.values()) {
    if (e[3] < 0) { crease.push(e[0], e[1]); continue; }
    const f1 = 3 * e[2], f2 = 3 * e[3];
    const d = fn[f1] * fn[f2] + fn[f1 + 1] * fn[f2 + 1] + fn[f1 + 2] * fn[f2 + 2];
    if (d < cos) crease.push(e[0], e[1]); else smooth.push(e[0], e[1], e[2], e[3]);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(P, 3)); g.setIndex(I);
  return { P, fn, crease: Int32Array.from(crease), smooth: Int32Array.from(smooth), geom: g };
}

function segGeometry(maxSegs) {
  const g = new LineSegmentsGeometry(); g.setPositions(new Float32Array(maxSegs * 6));
  g.instanceCount = 0; return g;
}

class Pen3DRenderer {
  constructor(model) {
    this.length = model.length_mm;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(1); this.renderer.setClearColor(0x000000, 0);
    this.scene = new THREE.Scene();
    this.camera = new THREE.OrthographicCamera(); this.camera.matrixAutoUpdate = false; this.camera.matrixWorldAutoUpdate = false;
    this.pen = new THREE.Group(); this.pen.matrixAutoUpdate = false; this.scene.add(this.pen);
    this.fillMat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2 });
    this.creaseMat = new LineMaterial({ linewidth: 1, worldUnits: false });
    this.silMat = new LineMaterial({ linewidth: 2, worldUnits: false });
    this.parts = model.parts.map(buildPart);
    let nCrease = 0, nSmooth = 0;
    for (const p of this.parts) {
      const mesh = new THREE.Mesh(p.geom, this.fillMat); mesh.frustumCulled = false; this.pen.add(mesh);
      nCrease += p.crease.length / 2; nSmooth += p.smooth.length / 4;
    }
    // creases never change: build once.  silhouettes: recomputed every frame from the view direction.
    const cg = segGeometry(nCrease), ca = cg.attributes.instanceStart.data.array; let o = 0;
    for (const p of this.parts) for (let i = 0; i < p.crease.length; i++) { const v = 3 * p.crease[i]; ca[o++] = p.P[v]; ca[o++] = p.P[v + 1]; ca[o++] = p.P[v + 2]; }
    cg.instanceCount = nCrease;
    this.silGeom = segGeometry(nSmooth);
    for (const [g, m] of [[cg, this.creaseMat], [this.silGeom, this.silMat]]) {
      const l = new LineSegments2(g, m); l.frustumCulled = false; this.pen.add(l);
    }
    this.M = new THREE.Matrix4();
  }
  updateSilhouettes(dm) {                                     // dm = view direction in model space
    const arr = this.silGeom.attributes.instanceStart.data.array; let o = 0;
    for (const p of this.parts) {
      const S = p.smooth, fn = p.fn, P = p.P;
      for (let i = 0; i < S.length; i += 4) {
        const f1 = 3 * S[i + 2], f2 = 3 * S[i + 3];
        const s1 = fn[f1] * dm[0] + fn[f1 + 1] * dm[1] + fn[f1 + 2] * dm[2];
        const s2 = fn[f2] * dm[0] + fn[f2 + 1] * dm[1] + fn[f2 + 2] * dm[2];
        if (s1 * s2 >= 0) continue;
        const a = 3 * S[i], b = 3 * S[i + 1];
        arr[o++] = P[a]; arr[o++] = P[a + 1]; arr[o++] = P[a + 2]; arr[o++] = P[b]; arr[o++] = P[b + 1]; arr[o++] = P[b + 2];
      }
    }
    this.silGeom.attributes.instanceStart.data.needsUpdate = true;
    this.silGeom.instanceCount = o / 6;
  }
  /* ctx: 2D context (CSS-pixel transform), W/H: CSS size, T: board->screen map {X, Y, sc}, hk: screen px per mm of height,
     pose: {x, y, z (already lifted), a: unit pen axis tip->tracker, r: tracker x axis or null}  (board coordinates) */
  draw(ctx, W, H, T, hk, pose) {
    const dpr = window.devicePixelRatio || 1, w = Math.max(1, Math.round(W * dpr)), h = Math.max(1, Math.round(H * dpr));
    const size = this.renderer.getSize(new THREE.Vector2());
    if (size.x !== w || size.y !== h) this.renderer.setSize(w, h, false);
    for (const m of [this.creaseMat, this.silMat]) m.resolution.set(w, h);
    this.creaseMat.linewidth = 0.9 * dpr; this.silMat.linewidth = 1.9 * dpr;
    const ink = new THREE.Color(cssVar("--tech-line") || "#111"), fill = new THREE.Color(cssVar("--tech-fill") || "#fff");
    this.creaseMat.color = ink; this.silMat.color = ink; this.fillMat.color = fill;
    // oblique projection identical to app.js: sx = X0 + sc*x, sy = Y0 - sc*y - hk*z
    const sc = T.sc, X0 = T.X(0), Y0 = T.Y(0);
    const cl = Math.hypot(hk, sc), cy = -hk / cl, cz = sc / cl;      // unit vector towards the viewer
    const Pm = this.camera.projectionMatrix;
    Pm.set(2 * sc / W, 0, 0, 2 * X0 / W - 1,
           0, 2 * sc / H, 2 * hk / H, 1 - 2 * Y0 / H,
           0, -cy / DEPTH_RANGE, -cz / DEPTH_RANGE, 0,
           0, 0, 0, 1);
    this.camera.projectionMatrixInverse.copy(Pm).invert();
    // pen frame: z = axis, x = tracker x projected off the axis
    const a = pose.a; let r = pose.r && Math.hypot(...pose.r) > 0.1 ? pose.r : (Math.abs(a[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]);
    const ra = r[0] * a[0] + r[1] * a[1] + r[2] * a[2];
    let x = [r[0] - ra * a[0], r[1] - ra * a[1], r[2] - ra * a[2]]; const xl = Math.hypot(...x) || 1; x = x.map(v => v / xl);
    const y = [a[1] * x[2] - a[2] * x[1], a[2] * x[0] - a[0] * x[2], a[0] * x[1] - a[1] * x[0]];
    this.M.set(x[0], y[0], a[0], pose.x, x[1], y[1], a[1], pose.y, x[2], y[2], a[2], pose.z, 0, 0, 0, 1);
    this.pen.matrix.copy(this.M); this.pen.matrixWorldNeedsUpdate = true;
    this.updateSilhouettes([x[1] * cy + x[2] * cz, y[1] * cy + y[2] * cz, a[1] * cy + a[2] * cz]);
    this.renderer.render(this.scene, this.camera);
    ctx.drawImage(this.renderer.domElement, 0, 0, W, H);
  }
}

fetch("pen_model.json").then(r => r.json()).then(model => {
  window.Pen3D = new Pen3DRenderer(model);
  window.dispatchEvent(new Event("pen3d"));
}).catch(e => console.warn("pen3d: falling back to the 2D pen", e));
